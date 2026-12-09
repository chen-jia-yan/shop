"""读取执行结果：网页报告（.html / .mhtml，含内嵌截图）、JSON（平台导出、SDK 接口、Allure）、JUnit XML、CSV / 制表符表格。

只用 Python 自带的库。返回统一的“表格”：{kind, tables: [{path, rows: [{列名: 值}]}], images: {"img#1": (mime, bytes)}}，
再按字段对应（mapping）变成用例（ta_engine.to_cases）。
截图：网页里直接嵌入的截图（data:image）和 MHTML 里的截图取出来单独保存，表格里只留编号 img#k；网络地址、文件路径保留原样。
"""
from __future__ import annotations

import base64
import binascii
import json
import os
import quopri
import re
import html as html_mod
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path

# ---------------------------------------------------------------- 字段

FIELDS = [
    {"key": "id", "name": "用例编号", "req": True, "guess": ["caseid", "case_id", "case id", "标识", "用例编号", "用例id", "案例编号", "案例id", "testcaseid", "casenum", "casenumber", "casecode", "编号", "id", "historyid", "methodname", "testmethod"]},
    {"key": "name", "name": "用例名称", "guess": ["casename", "testcasedescription", "casedesc", "用例名称", "案例名称", "用例标题", "案例标题", "用例描述", "案例描述", "description", "名称", "testname", "name", "title", "标题", "fullname", "scenario", "场景", "用例", "案例"]},
    {"key": "result", "name": "执行结果", "req": True, "guess": ["result", "caseresult", "testresult", "executeresult", "runresult", "casestatus", "结果", "status", "状态", "执行结果", "outcome"]},
    {"key": "error", "name": "报错信息", "guess": ["message", "errormessage", "error", "失败原因", "错误信息", "报错", "异常信息", "reason", "statusdetails.message", "failure"]},
    {"key": "stack", "name": "堆栈/日志", "guess": ["trace", "stacktrace", "stack", "堆栈", "详细日志", "日志", "log", "statusdetails.trace", "system-out", "detail"]},
    {"key": "exceptionRaw", "name": "异常类型", "guess": ["exception", "exceptiontype", "异常类型", "type", "errortype"]},
    {"key": "pageText", "name": "页面/弹窗文字", "guess": ["pagetext", "alerttext", "弹窗", "页面提示", "dialog", "popup", "toast"]},
    {"key": "screenshot", "name": "截图", "guess": ["截图", "screenshot", "attachments", "image", "picture", "img"]},
    {"key": "start", "name": "开始时间", "guess": ["casestarttime", "starttime", "start", "开始时间", "执行时间", "time", "date"]},
    {"key": "duration", "name": "耗时", "guess": ["duration", "耗时", "time(s)", "duration(ms)", "elapsed", "spendtime"]},
    {"key": "module", "name": "模块/套件", "guess": ["module", "testclass", "模块", "suite", "套件", "feature", "classname", "目录", "path"]},
    {"key": "device", "name": "执行设备", "guess": ["device", "设备", "执行设备", "browser", "浏览器", "platform"]},
]
CN_WORD = re.compile(r"^[一-鿿]{2,}$")


def _norm(s: str) -> str:
    return re.sub(r"[\s_\-]", "", str(s).lower())


def guess_mapping(cols: list[str], saved: dict | None = None) -> dict:
    """按列名猜字段对应；上次导入时确认过的对应优先。"""
    m = {}
    for f in FIELDS:
        if saved and saved.get(f["key"]) in cols:
            m[f["key"]] = saved[f["key"]]
            continue
        for g in f["guess"]:
            cn, n = bool(CN_WORD.match(g)), len(_norm(g))
            hit = next((c for c in cols if _norm(c) == _norm(g)), None) \
                or next((c for c in cols if _norm(c).endswith(_norm(g)) and (n > 3 or (cn and n >= 2 and len(_norm(c)) <= 6))), None) \
                or next((c for c in cols if _norm(g) in _norm(c) and (n > 4 or (cn and n >= 3))), None)
            if hit and hit not in m.values():
                m[f["key"]] = hit
                break
    return m


def columns_of(rows: list[dict]) -> list[str]:
    out = []
    for r in rows[:200]:
        for k in r:
            if k not in out:
                out.append(k)
    return out


# ---------------------------------------------------------------- 文字编码

def decode_text(data: bytes) -> str:
    for enc in ("utf-8-sig", "gb18030"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("latin-1")


# ---------------------------------------------------------------- 表格文字（CSV / 制表符）

def parse_delimited(text: str) -> list[dict]:
    text = text.lstrip("﻿")
    first = text.split("\n", 1)[0].rstrip("\r")
    delim = "\t" if first.count("\t") > first.count(",") else (";" if first.count(";") > first.count(",") else ",")
    rows, row, cell, q, i, n = [], [], [], False, 0, len(text)
    while i < n:
        ch = text[i]
        if q:
            if ch == '"':
                if i + 1 < n and text[i + 1] == '"':
                    cell.append('"')
                    i += 1
                else:
                    q = False
            else:
                cell.append(ch)
        elif ch == '"' and not cell:
            q = True
        elif ch == delim:
            row.append("".join(cell))
            cell = []
        elif ch in "\r\n":
            if ch == "\r" and i + 1 < n and text[i + 1] == "\n":
                i += 1
            row.append("".join(cell))
            rows.append(row)
            row, cell = [], []
        else:
            cell.append(ch)
        i += 1
    if cell or row:
        row.append("".join(cell))
        rows.append(row)
    rows = [r for r in rows if any(x.strip() for x in r)]
    if len(rows) < 2:
        return []
    head = [h.strip() or "列" + str(i + 1) for i, h in enumerate(rows[0])]
    return [{h: (r[i] if i < len(r) else "").strip() for i, h in enumerate(head)} for r in rows[1:]]


# ---------------------------------------------------------------- JSON / Allure

def flatten(obj, pre="", out=None) -> dict:
    out = {} if out is None else out
    if obj is None:
        return out
    if isinstance(obj, list):
        if all(x is None or not isinstance(x, (dict, list)) for x in obj):
            out[pre] = "; ".join("" if x is None else _js_str(x) for x in obj)
        elif re.search(r"attach|screenshot|截图|image", pre, re.I):
            out[pre] = "; ".join(_js_str(x.get("source") or x.get("path") or x.get("url") or x.get("name") or "") for x in obj if isinstance(x, dict) and (x.get("source") or x.get("path") or x.get("url") or x.get("name")))
        elif 0 < len(obj) <= 5:
            for i, x in enumerate(obj):
                flatten(x, pre + "[" + str(i) + "]", out)
        else:
            out[pre] = "[" + str(len(obj)) + " 项]"
        return out
    if isinstance(obj, dict):
        for k, v in obj.items():
            flatten(v, pre + "." + k if pre else k, out)
        return out
    out[pre] = _js_str(obj)
    return out


def _js_str(x) -> str:
    if isinstance(x, bool):
        return "true" if x else "false"
    if isinstance(x, float) and x.is_integer():
        return str(int(x))
    return str(x)


def find_arrays(obj, path="", acc=None) -> list:
    acc = [] if acc is None else acc
    if isinstance(obj, list):
        if obj and all(isinstance(x, dict) for x in obj):
            acc.append({"path": path or "(根)", "arr": obj})
        for i, x in enumerate(obj[:50]):
            if isinstance(x, (dict, list)):
                find_arrays(x, path + "[" + str(i) + "]", acc)
    elif isinstance(obj, dict):
        for k, v in obj.items():
            find_arrays(v, path + "." + k if path else k, acc)
    return acc


def is_allure(o) -> bool:
    return isinstance(o, dict) and "status" in o and ("uuid" in o or "historyId" in o) and "name" in o


def allure_row(o) -> dict:
    sd = o.get("statusDetails") or {}
    labels = {}
    for l in o.get("labels") or []:
        labels[l.get("name")] = (labels[l["name"]] + "," if l.get("name") in labels else "") + _js_str(l.get("value", ""))
    atts = []

    def walk(s):
        for a in s.get("attachments") or []:
            atts.append(a.get("source") or a.get("name") or "")
        for st in s.get("steps") or []:
            walk(st)
    walk(o)
    iso = lambda ms: datetime.fromtimestamp(ms / 1000, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.") + "%03dZ" % (ms % 1000) if ms else ""
    return {
        "name": o.get("name") or "", "fullName": o.get("fullName") or "", "testCaseId": o.get("testCaseId") or o.get("historyId") or "",
        "status": o.get("status") or "", "message": sd.get("message") or "", "trace": sd.get("trace") or "",
        "start": iso(o["start"]) if o.get("start") else "", "duration(ms)": str(o["stop"] - o["start"]) if o.get("start") and o.get("stop") else "",
        "suite": labels.get("suite") or labels.get("parentSuite") or "", "feature": labels.get("feature") or "", "attachments": "; ".join(a for a in atts if a),
    }


# ---------------------------------------------------------------- JUnit XML

def parse_junit(text: str) -> list[dict]:
    try:
        root = ET.fromstring(text.lstrip("﻿").encode("utf-8"))
    except ET.ParseError as e:
        raise ValueError("XML 格式不正确（" + str(e) + "）")
    parent = {ch: p for p in root.iter() for ch in p}
    rows = []
    for tc in root.iter("testcase"):
        f = tc.find("failure")
        if f is None:
            f = tc.find("error")
        sk, out = tc.find("skipped"), tc.find("system-out")
        suite = parent.get(tc)
        rows.append({
            "name": tc.get("name") or "", "classname": tc.get("classname") or "", "suite": (suite.get("name") if suite is not None else "") or "",
            "status": ("error" if f.tag == "error" else "failed") if f is not None else ("skipped" if sk is not None else "passed"),
            "message": (f.get("message") or "") if f is not None else "", "type": (f.get("type") or "") if f is not None else "",
            "trace": "".join(f.itertext()).strip() if f is not None else "", "time(s)": tc.get("time") or "",
            "system-out": "".join(out.itertext()).strip()[:4000] if out is not None else "",
        })
    return rows


# ---------------------------------------------------------------- MHTML

def parse_mhtml(text: str):
    bm = re.search(r'boundary="?([^";\r\n]+)"?', text, re.I)
    if not bm:
        raise ValueError("MHTML 文件格式不正确（没有找到分段标记）")
    html, res = "", {}
    for p in text.split("--" + bm.group(1))[1:]:
        sp = re.search(r"\r?\n\r?\n", p)
        if not sp:
            continue
        head, body = p[:sp.start()], p[sp.end():]
        h = lambda k: (re.search(r"^" + k + r":\s*(.+)$", head, re.I | re.M) or [None, ""])[1]
        typ = h("Content-Type").split(";")[0].strip().lower()
        enc = h("Content-Transfer-Encoding").strip().lower()
        loc, cid = h("Content-Location").strip(), h("Content-ID").replace("<", "").replace(">", "").strip()
        if typ == "text/html" and not html:
            if enc == "quoted-printable":
                html = quopri.decodestring(body.encode("latin-1", "replace")).decode("utf-8", "replace")
            elif enc == "base64":
                html = base64.b64decode(re.sub(r"\s+", "", body)).decode("utf-8", "replace")
            else:
                html = body
        elif typ.startswith("image/") and enc == "base64":
            try:
                img = (typ, base64.b64decode(re.sub(r"\s+", "", body)))
            except (binascii.Error, ValueError):
                continue
            if loc:
                res[loc] = img
            if cid:
                res["cid:" + cid] = img
    if not html:
        raise ValueError("MHTML 文件里没有找到网页内容")
    return html, res


# ---------------------------------------------------------------- HTML（简单的文档树，够解析表格用）

VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}
BLOCK = {"p", "div", "li", "pre", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "table"}
# 遇到这些开始标签时，自动结束同一层还没结束的同类标签（HTML 允许省略结束标签）
AUTO_CLOSE = {"td": ({"td", "th"}, {"tr", "table"}), "th": ({"td", "th"}, {"tr", "table"}),
              "tr": ({"tr", "td", "th"}, {"table", "tbody", "thead", "tfoot"}),
              "tbody": ({"tbody", "thead", "tfoot", "tr", "td", "th"}, {"table"}), "thead": ({"tbody", "thead", "tfoot", "tr", "td", "th"}, {"table"}),
              "tfoot": ({"tbody", "thead", "tfoot", "tr", "td", "th"}, {"table"}), "li": ({"li"}, {"ul", "ol"}), "p": ({"p"}, {"div", "td", "th", "li", "body"})}


class Node:
    __slots__ = ("tag", "attrs", "children", "parent", "text")

    def __init__(self, tag, attrs=None, parent=None, text=None):
        self.tag, self.attrs, self.children, self.parent, self.text = tag, attrs or {}, [], parent, text

    def iter(self, tag=None):
        for ch in self.children:
            if ch.tag is None:
                continue
            if tag is None or ch.tag == tag:
                yield ch
            yield from ch.iter(tag)


class _Tree(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Node("#root")
        self.stack = [self.root]

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        if tag in AUTO_CLOSE:
            same, stop = AUTO_CLOSE[tag]
            for i in range(len(self.stack) - 1, 0, -1):
                t = self.stack[i].tag
                if t in stop:
                    break
                if t in same:
                    del self.stack[i:]
                    break
        n = Node(tag, {k.lower(): (v or "") for k, v in attrs}, self.stack[-1])
        self.stack[-1].children.append(n)
        if tag not in VOID:
            self.stack.append(n)

    def handle_startendtag(self, tag, attrs):
        tag = tag.lower()
        n = Node(tag, {k.lower(): (v or "") for k, v in attrs}, self.stack[-1])
        self.stack[-1].children.append(n)

    def handle_endtag(self, tag):
        tag = tag.lower()
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i].tag == tag:
                del self.stack[i:]
                return
            if tag in ("tr", "td", "th") and self.stack[i].tag == "table":
                return  # 不越过所在表格去结束外层的行或单元格

    def handle_data(self, data):
        self.stack[-1].children.append(Node(None, None, self.stack[-1], data))


def cell_text(el: Node) -> str:
    """单元格文字，保留换行（日志、Traceback 需要按行解析）。"""
    parts = []

    def walk(n):
        for ch in n.children:
            if ch.tag is None:
                parts.append(ch.text)
            elif ch.tag in ("script", "style"):
                continue
            elif ch.tag == "br":
                parts.append("\n")
            else:
                walk(ch)
                if ch.tag in BLOCK:
                    parts.append("\n")
    walk(el)
    lines = [re.sub(r"[ \t ]+", " ", l).rstrip() for l in "".join(parts).split("\n")]
    return "\n".join(l for l in lines if l.strip()).strip()


def _rows_of(tb: Node) -> list[Node]:
    out = []

    def walk(n):
        for ch in n.children:
            if ch.tag is None or ch.tag == "table":
                continue
            if ch.tag == "tr":
                out.append(ch)
            walk(ch)
    walk(tb)
    return out


IMG_LINK = re.compile(r"\.(png|jpe?g|bmp|gif)(\?|$)", re.I)
DATA_URI = re.compile(r"^data:(image/[\w.+-]+);base64,(.*)$", re.I | re.S)


def parse_html(text: str, res: dict | None = None) -> dict:
    p = _Tree()
    p.feed(text)
    p.close()
    images, counter = {}, [0]

    def img_refs(el):
        refs = []
        for img in el.iter("img"):
            src = img.attrs.get("src", "")
            if res and src in res:
                counter[0] += 1
                k = "img#" + str(counter[0])
                images[k] = res[src]
                refs.append(k)
                continue
            m = DATA_URI.match(src.strip())
            if m:
                try:
                    data = base64.b64decode(re.sub(r"\s+", "", m.group(2)))
                except (binascii.Error, ValueError):
                    continue
                counter[0] += 1
                k = "img#" + str(counter[0])
                images[k] = (m.group(1).lower(), data)
                refs.append(k)
            elif src:
                refs.append(src)
        for a in el.iter("a"):
            h = a.attrs.get("href", "")
            if h and IMG_LINK.search(h):
                refs.append(h)
        return refs

    tables = []
    for ti, tb in enumerate(p.root.iter("table")):
        trs = _rows_of(tb)
        if len(trs) < 2:
            continue
        cells_of = lambda tr: [ch for ch in tr.children if ch.tag in ("td", "th")]
        hi = next((i for i, r in enumerate(trs) if any(True for _ in r.iter("th"))), -1)
        h0 = hi if 0 <= hi < 3 else 0
        head = [(cell_text(c).split("\n")[0] or "列" + str(i + 1)) for i, c in enumerate(cells_of(trs[h0]))]
        if len(head) < 2:
            continue
        rows = []
        for tr in trs[h0 + 1:]:
            cells = cells_of(tr)
            # 只有一两个单元格的行（通常是展开后的详细日志）并到上一行
            if rows and (len(cells) == 1 or (len(head) >= 4 and len(cells) <= 2)):
                prev = rows[-1]
                t = "\n".join(x for x in (cell_text(c) for c in cells) if x)
                im = [r for c in cells for r in img_refs(c)]
                if t:
                    prev["详细日志"] = (prev["详细日志"] + "\n" if prev.get("详细日志") else "") + t
                if im:
                    prev["截图"] = (prev["截图"] + ";" if prev.get("截图") else "") + ";".join(im)
                continue
            if len(cells) < 2:
                continue
            # 表头在表格中间重复出现（分页、吸顶表头）时跳过
            same = sum(1 for i, c in enumerate(cells) if i < len(head) and head[i] and cell_text(c).split("\n")[0] == head[i])
            if same >= max(2, -(-len(cells) // 2)):
                continue
            o, im = {}, []
            for i, c in enumerate(cells):
                o[head[i] if i < len(head) and head[i] else "列" + str(i + 1)] = cell_text(c)
                im += img_refs(c)
            if im:
                o["截图"] = (o["截图"] + ";" if o.get("截图") else "") + ";".join(im)
            if any(v for v in o.values()):
                rows.append(o)
        if rows:
            tables.append({"path": "表格 " + str(ti + 1) + "（" + "、".join(head[:4]) + ("…" if len(head) > 4 else "") + "）", "rows": rows})
    if not tables:
        raise ValueError("网页里没有找到表格。请确认报告页面已经显示出用例列表后再保存或复制")
    return {"kind": "网页（MHTML）" if res is not None else "网页（HTML）", "tables": tables, "images": images}




# ---------------------------------------------------------------- 报告链接、脚本里的数据、链接形式的截图
# 很多报告（例如 BeautifulReport）把用例和截图放在页面脚本里，点开用例才显示。浏览器另存为 MHTML 会去掉脚本，截图就丢了。
# 所以：可以直接给报告链接（由本机下载原始网页），或另存为“网页，仅 HTML”；两种都能读到脚本里的数据和截图。

SCRIPT_RE = re.compile(r"<script\b[^>]*>(.*?)</script>", re.I | re.S)
ASSIGN_RE = re.compile(r"(?:\b(?:var|let|const)\s+|\bwindow\.|(?<![\w$.]))([A-Za-z_$][\w$]*)\s*=\s*(?=[\[{])")
B64_IMG = re.compile(r"data:(image/[\w.+-]+);base64,([A-Za-z0-9+/=\s]{80,})")
SRC_IN_TEXT = re.compile(r"""<img\b[^>]*?\bsrc\s*=\s*["']([^"']+)["']""", re.I)
RAW_B64 = re.compile(r"^(iVBORw0KGgo|/9j/|R0lGOD|Qk)[A-Za-z0-9+/=\s]{200,}$")   # 没有 data: 前缀的 png / jpg / gif / bmp
IMG_KEY = re.compile(r"attach|screenshot|screen_shot|截图|image|img|picture|photo", re.I)
MAX_FETCH, MAX_IMG = 800, 10 * 2 ** 20


def _balanced(s, i):
    """s[i] 是 [ 或 {，返回配对的结束位置（跳过字符串里的括号）。"""
    depth, q, esc = 0, None, False
    for j in range(i, len(s)):
        ch = s[j]
        if q:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == q:
                q = None
        elif ch in "\"'`":
            q = ch
        elif ch in "[{":
            depth += 1
        elif ch in "]}":
            depth -= 1
            if depth == 0:
                return j + 1
    return -1


JS_ESC = {"n": "\n", "t": "\t", "r": "\r", "b": "\b", "f": "\f", "v": "\v", "0": "\0"}


def _js_string(s, i):
    """s[i] 是引号，返回 (字符串内容, 结束位置)。"""
    q, out, j = s[i], [], i + 1
    while j < len(s):
        ch = s[j]
        if ch == "\\" and j + 1 < len(s):
            n = s[j + 1]
            if n == "u" and re.match(r"[0-9a-fA-F]{4}", s[j + 2:j + 6]):
                out.append(chr(int(s[j + 2:j + 6], 16)))
                j += 6
                continue
            if n == "x" and re.match(r"[0-9a-fA-F]{2}", s[j + 2:j + 4]):
                out.append(chr(int(s[j + 2:j + 4], 16)))
                j += 4
                continue
            out.append(JS_ESC.get(n, "" if n == "\n" else n))
            j += 2
            continue
        if ch == q:
            return "".join(out), j + 1
        out.append(ch)
        j += 1
    raise ValueError("字符串没有结束")


def js_to_json(s):
    """把 JS 的对象写法（单引号、键不带引号、末尾多逗号、注释、undefined）转成 JSON 再解析。转不了返回 None。"""
    out, i, n = [], 0, len(s)
    try:
        while i < n:
            ch = s[i]
            if ch in "\"'`":
                v, i = _js_string(s, i)
                out.append(json.dumps(v, ensure_ascii=False))
            elif s.startswith("//", i):
                e = s.find("\n", i)
                i = n if e < 0 else e
            elif s.startswith("/*", i):
                e = s.find("*/", i + 2)
                i = n if e < 0 else e + 2
            elif ch.isalpha() or ch in "_$":
                m = re.match(r"[A-Za-z_$][\w$]*", s[i:])
                w = m.group(0)
                i += len(w)
                k = i
                while k < n and s[k] in " \t\r\n":
                    k += 1
                if k < n and s[k] == ":" and out and out[-1] in ("{", ","):
                    out.append(json.dumps(w))
                elif w in ("true", "false", "null"):
                    out.append(w)
                elif w in ("undefined", "NaN", "Infinity"):
                    out.append("null")
                else:
                    return None    # 变量、函数调用：不是纯数据
            elif ch in "}]":
                while out and out[-1] == ",":
                    out.pop()
                out.append(ch)
                i += 1
            elif ch in " \t\r\n":
                i += 1
            else:
                m = re.match(r"-?(0x[0-9a-fA-F]+|\d+\.?\d*(e[+-]?\d+)?|\.\d+)", s[i:], re.I)
                if m and ch not in "{[,:":
                    v = m.group(0)
                    out.append(str(int(v, 16)) if "x" in v.lower() else ("0" + v if v.startswith(".") else v.rstrip(".")))
                    i += len(v)
                else:
                    out.append(ch)
                    i += 1
        return json.loads("".join(out))
    except (ValueError, IndexError):
        return None


def _load_obj(src):
    try:
        return json.loads(src)
    except ValueError:
        return js_to_json(src) if len(src) < 60 * 2 ** 20 else None


JSON_PARSE_RE = re.compile(r"(?:\b(?:var|let|const)\s+|\bwindow\.)?([A-Za-z_$][\w$]*)\s*=\s*JSON\.parse\(\s*(?=[\"'`])")


def script_data(text):
    """页面脚本里的数据：var x = {...} / [...]（JSON 或 JS 对象写法）、x = JSON.parse('...')。"""
    out = []
    for sc in SCRIPT_RE.findall(text):
        if len(sc) < 40:
            continue
        for m in ASSIGN_RE.finditer(sc):
            i = m.end()
            e = _balanced(sc, i)
            if e < 0:
                continue
            obj = _load_obj(sc[i:e])
            if obj is not None:
                out.append((m.group(1), obj))
        for m in JSON_PARSE_RE.finditer(sc):
            try:
                v, _ = _js_string(sc, m.end())
                out.append((m.group(1), json.loads(v)))
            except ValueError:
                continue
    return out


def _next_key(images):
    n = max([int(m.group(1)) for k in images for m in [re.match(r"img#(\d+)$", k)] if m] or [0])
    return "img#" + str(n + 1)


def pull_images(rows, images):
    """把字段里的 data:image、<img src>、裸 base64 截图取出来，换成 img#编号，记到“截图”列。"""
    for r in rows:
        refs = []
        for k, v in list(r.items()):
            if not isinstance(v, str) or not v.strip():
                continue
            if IMG_KEY.search(k) and RAW_B64.match(v.strip()):
                try:
                    data = base64.b64decode(re.sub(r"\s+", "", v))
                except (binascii.Error, ValueError):
                    continue
                key = _next_key(images)
                images[key] = ("image/png" if v.startswith("iVBOR") else "image/jpeg" if v.startswith("/9j/") else "image/gif" if v.startswith("R0l") else "image/bmp", data)
                refs.append(key)
                r[k] = key
                continue
            if "data:image" not in v and "<img" not in v.lower() and "<" not in v:
                if IMG_KEY.search(k) and IMG_LINK.search(v.strip()):
                    refs += [x.strip() for x in re.split(r"[;,\n]", v) if IMG_LINK.search(x.strip())]
                continue

            def sub(m):
                try:
                    data = base64.b64decode(re.sub(r"\s+", "", m.group(2)))
                except (binascii.Error, ValueError):
                    return ""
                key = _next_key(images)
                images[key] = (m.group(1).lower(), data)
                refs.append(key)
                return key
            v2 = B64_IMG.sub(sub, v)
            refs += [s for s in SRC_IN_TEXT.findall(v2) if not s.startswith("img#")]
            if "<" in v2:   # 日志里的 html 标签去掉，只留文字
                v2 = html_mod.unescape(re.sub(r"<br\s*/?>|</(p|div|li|tr)>", "\n", v2, flags=re.I))
                v2 = re.sub(r"<[^>]+>", " ", v2)
                v2 = re.sub(r"[ \t]+", " ", v2).strip()
            r[k] = v2
        refs = [x for i, x in enumerate(refs) if x and x not in refs[:i]]
        if refs:
            old = r.get("截图") or ""
            r["截图"] = ";".join([x for x in old.split(";") if x] + [x for x in refs if x not in old.split(";")])
    return rows


def script_tables(text, images):
    """脚本数据里的用例列表（对象数组，至少 2 条、每条至少 3 个字段）。"""
    tables = []
    for name, obj in script_data(text):
        for a in find_arrays(obj, name):
            arr = [x for x in a["arr"] if isinstance(x, dict)]
            if len(arr) < 2 or sum(len(x) for x in arr) / len(arr) < 3:
                continue
            rows = pull_images([allure_row(x) if is_allure(x) else flatten(x) for x in arr], images)
            tables.append({"path": "脚本数据 " + a["path"] + "（" + str(len(rows)) + " 条）", "rows": rows, "script": True})
    return tables


def _load_ref(ref, base):
    """按报告位置读取链接形式的截图：网址就下载，本机文件就读取。"""
    if ref.startswith("data:"):
        return None
    if base and re.match(r"^https?://", base, re.I) or re.match(r"^https?://", ref, re.I):
        url = urllib.parse.urljoin(base or "", ref)
        data, ctype, _ = fetch(url, limit=MAX_IMG, timeout=15)
        if not (ctype.startswith("image/") or IMG_LINK.search(url)):
            return None
        return (ctype.split(";")[0] if ctype.startswith("image/") else "image/" + IMG_LINK.search(url).group(1).lower().replace("jpg", "jpeg"), data)
    if base:
        p = Path(base) / urllib.parse.unquote(ref.replace("file:///", "").replace("\\", "/"))
        if not p.is_file():
            p = Path(urllib.parse.unquote(ref.replace("file:///", "")))
        if p.is_file() and p.stat().st_size <= MAX_IMG and IMG_LINK.search(p.name):
            return ("image/" + IMG_LINK.search(p.name).group(1).lower().replace("jpg", "jpeg"), p.read_bytes())
    return None


def resolve_refs(p, base):
    """表格“截图”里还是链接或路径的，下载 / 读取后换成 img#编号。返回 (取到几张, 几张取不到)，同一张图只算一次。"""
    cache, ok, bad, n = {}, set(), set(), 0
    for t in p["tables"]:
        for r in t["rows"]:
            for col, v in list(r.items()):
                if not isinstance(v, str) or not (col == "截图" or IMG_KEY.search(col)):
                    continue
                parts = [x for x in re.split(r"[;\n]", v) if x.strip()]
                if not any(not x.strip().startswith("img#") and (IMG_LINK.search(x) or x.strip().startswith(("http", "/", "./", "../"))) for x in parts):
                    continue
                new = []
                for x in parts:
                    x = x.strip()
                    if x.startswith("img#") or not (IMG_LINK.search(x) or x.startswith("http")):
                        new.append(x)
                        continue
                    if x not in cache and n < MAX_FETCH:
                        n += 1
                        try:
                            cache[x] = _load_ref(x, base)
                        except (OSError, ValueError):
                            cache[x] = None
                    got = cache.get(x)
                    if got:
                        key = next((k for k, im in p["images"].items() if im is got), None) or _next_key(p["images"])
                        p["images"][key] = got
                        new.append(key)
                        ok.add(x)
                    else:
                        new.append(x)
                        bad.add(x)
                r[col] = ";".join(new)
    return len(ok), len(bad)


# 从 cURL 带来的请求头（登录凭证等），按网站记在内存里，同一网站的截图也带上；不写进任何文件
HOST_HEADERS: dict = {}
KEEP_HEADERS = re.compile(r"^(cookie|authorization|x-[\w-]+|token|access-token|saasid|tenant[\w-]*|referer|origin|accept-language|timezone)$", re.I)


def fetch(url, limit=200 * 2 ** 20, timeout=40, method=None, headers=None, body=None):
    """本机直接下载（只用 Python 自带的库）。返回 (内容, 类型, 最终地址)。"""
    hd = {"User-Agent": "Mozilla/5.0 (TestAnalysisAssistant)"}
    if os.environ.get("TA_REPORT_COOKIE"):   # 报告平台要登录时：从浏览器复制 Cookie 放进环境变量（只在本机用，不写进文件）
        hd["Cookie"] = os.environ["TA_REPORT_COOKIE"].strip()
    hd.update(HOST_HEADERS.get(urllib.parse.urlparse(url).netloc, {}))
    hd.update(headers or {})
    req = urllib.request.Request(url, headers=hd, data=body.encode("utf-8") if isinstance(body, str) else body, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = r.read(limit + 1)
            ctype, final = r.headers.get("Content-Type") or "", r.geturl()
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            raise ValueError("这个链接需要登录（HTTP " + str(e.code) + "），工具拿不到。请在浏览器里打开报告，另存为“网页，仅 HTML”后再导入")
        raise ValueError("打不开链接（HTTP " + str(e.code) + "）：" + url)
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise ValueError("打不开链接（" + str(getattr(e, "reason", e))[:80] + "）：" + url + "。如果要在公司网络或 VPN 里才能打开，请先连上；也可以另存为“网页，仅 HTML”后导入")
    if len(data) > limit:
        raise ValueError("文件太大（超过 " + str(limit // 2 ** 20) + " MB）：" + url)
    return data, ctype, final


# ---- 接口导入：浏览器开发者工具里“复制为 cURL”，粘贴进来就能按同样的方式向平台要用例数据
def _shell_words(s):
    """按 bash 或 Windows cmd 的写法拆开 cURL 命令。"""
    s = re.sub(r"\\\r?\n|\^\r?\n|`\r?\n", " ", s.strip())     # 续行符
    if re.search(r'\^"', s):                                 # cmd 版：^" ^\ ^^ ^% 等转义
        s = re.sub(r"\^(.)", r"\1", s)
    out, cur, i, q = [], [], 0, None
    has = False
    while i < len(s):
        ch = s[i]
        if q == "'":
            if ch == "'":
                q = None
            else:
                cur.append(ch)
        elif q == '"':
            if ch == "\\" and i + 1 < len(s) and s[i + 1] in '"\\$`':
                cur.append(s[i + 1])
                i += 1
            elif ch == '"':
                q = None
            else:
                cur.append(ch)
        elif ch == "$" and s[i + 1:i + 2] == "'":                 # $'...'（带转义）
            j, buf = i + 2, []
            while j < len(s) and s[j] != "'":
                if s[j] == "\\" and j + 1 < len(s):
                    buf.append({"n": "\n", "t": "\t", "r": "\r"}.get(s[j + 1], s[j + 1]))
                    j += 2
                    continue
                buf.append(s[j])
                j += 1
            cur.append("".join(buf))
            has, i = True, j
        elif ch in "'\"":
            q, has = ch, True
        elif ch.isspace():
            if cur or has:
                out.append("".join(cur))
                cur, has = [], False
        elif ch == "\\" and i + 1 < len(s):
            cur.append(s[i + 1])
            i += 1
        else:
            cur.append(ch)
        i += 1
    if cur or has:
        out.append("".join(cur))
    return out


def parse_curl(text):
    """cURL 命令 → {url, method, headers, body}。看不懂返回 None。"""
    w = _shell_words(text)
    if not w or not re.match(r"^curl(\.exe)?$", w[0], re.I):
        return None
    url, method, headers, body = None, None, {}, None
    i = 1
    while i < len(w):
        a = w[i]
        nxt = w[i + 1] if i + 1 < len(w) else ""
        if a in ("-H", "--header"):
            k, _, v = nxt.partition(":")
            headers[k.strip()] = v.strip()
            i += 2
        elif a in ("-b", "--cookie"):
            headers["Cookie"] = nxt
            i += 2
        elif a in ("-X", "--request"):
            method = nxt.upper()
            i += 2
        elif a in ("-d", "--data", "--data-raw", "--data-binary", "--data-ascii", "--data-urlencode"):
            body = nxt if body is None else body + "&" + nxt
            i += 2
        elif a in ("-u", "--user", "-A", "--user-agent", "-e", "--referer", "-o", "--output", "--max-time", "-m", "--connect-timeout"):
            if a in ("-e", "--referer"):
                headers["Referer"] = nxt
            i += 2
        elif a.startswith("-"):
            i += 1                                              # --compressed、-k、--insecure 等
        else:
            url = url or a
            i += 1
    if not url or not re.match(r"https?://", url, re.I):
        return None
    return {"url": url, "method": method or ("POST" if body is not None else "GET"),
            "headers": {k: v for k, v in headers.items() if k.lower() not in ("content-length", "accept-encoding", "host", "connection")}, "body": body}


def curl_items(text):
    """用 cURL 命令向平台要数据。登录凭证只放在内存里，截图也带着同样的凭证去取。"""
    c = parse_curl(text)
    if not c:
        raise ValueError("看不懂这段 cURL。请在开发者工具里右键这个请求 → 复制 → 复制为 cURL (bash)，整段粘贴")
    host = urllib.parse.urlparse(c["url"]).netloc
    HOST_HEADERS[host] = {k: v for k, v in c["headers"].items() if KEEP_HEADERS.match(k)}
    data, ctype, final = fetch(c["url"], method=c["method"], headers=c["headers"], body=c["body"])
    text2 = decode_text(data)
    if not re.match(r"^\s*[\[{]", text2):
        if _login_page(text2) or "<html" in text2[:500].lower():
            raise ValueError("接口返回的是网页不是数据，多半是登录已过期：在浏览器里刷新报告页，重新复制 cURL")
        raise ValueError("接口返回的不是 JSON（" + (ctype.split(";")[0] or "未知类型") + "）")
    return [(_url_name(final).rsplit(".", 1)[0] + ".json", data, final)]


def parse_url(url):
    """只取一个链接本身（不跟进）。返回 (名称, 内容, 最终地址)。"""
    data, ctype, final = fetch(url)
    text = decode_text(data)
    if _login_page(text):
        raise ValueError(LOGIN_MSG)
    return _url_name(final, ctype), data, final


# ---- 链接里没有直接写着用例时，到报告常放数据的地方去找
FRAME_RE = re.compile(r"""<i?frame\b[^>]*?\bsrc\s*=\s*["']([^"'#]+)["']""", re.I)
EXT_JS_RE = re.compile(r"""<script\b[^>]*?\bsrc\s*=\s*["']([^"']+)["']""", re.I)
JSON_REF_RE = re.compile(r"""["'`]([^"'`\s<>()]+?\.json)(?:\?[^"'`\s]*)?["'`]""")
LIB_JS = re.compile(r"jquery|bootstrap|vue|react|angular|echarts|highcharts|chart\.?js|lodash|moment|axios|polyfill|layui|element|"
                    r"font|analytics|gtag|baidu|vendor|runtime|chunk-vendors|webpack|require\.js|d3\.|prism|highlight|clipboard", re.I)
ALLURE_D = re.compile(r"""\bd\(\s*['"]([^'"]+)['"]\s*,\s*['"]([A-Za-z0-9+/=]+)['"]\s*\)""")   # allure --single-file 把数据写成 d('路径','base64')
CURL_HELP = ("这类平台是打开页面后才向服务器要用例数据的，请用“接口导入”：在浏览器打开报告 → F12 → 网络（Network）→ 选 Fetch/XHR → 刷新页面 → "
             "找到返回用例列表的那个请求 → 右键 → 复制 → 复制为 cURL (bash) → 粘贴到助手“数据导入”的“报告链接”框（或粘贴框），点读取")
LOGIN_MSG = ("链接打开的是登录页，工具拿不到报告（工具不带浏览器的登录状态）。可以：① 设置环境变量 TA_REPORT_COOKIE 后再试（见 README）；"
             "② 在浏览器里打开报告，另存为“网页，仅 HTML”后导入")


def _login_page(text):
    t = text[:200000]
    return bool(re.search(r"<input[^>]+type=[\"']?password", t, re.I)) and "<table" not in t.lower() and not script_data(t)


def _url_name(final, ctype=""):
    name = urllib.parse.unquote(Path(urllib.parse.urlparse(final).path).name) or "report"
    if "html" in ctype and not re.search(r"\.(html?|mhtml?)$", name, re.I):
        name += ".html"
    return name


def _dir(final):
    """报告所在的“文件夹”网址：…/report（没有扩展名、也没有 / 结尾）当作文件夹。"""
    u = urllib.parse.urlparse(final)
    if u.query:
        return final
    last = u.path.rsplit("/", 1)[-1]
    return final if final.endswith("/") or "." in last else final + "/"


def _has_rows(name, data):
    try:
        ts = [t for t in _parse_file(name, data)["tables"] if len(t["rows"]) >= 1]
    except ValueError:
        return False
    return any(case_like(t["rows"]) for t in ts)


ROUTE_KEYS = {"permission", "permissions", "component", "path", "url", "api", "icon", "meta", "redirect", "router", "route", "menu", "auth", "hidden"}
RESULT_WORD = re.compile(r"pass|fail|error|skip|broken|success|succeed|ok|timeout|block|通过|失败|成功|跳过|异常|错误|阻塞|超时", re.I)


def case_like(rows) -> bool:
    """像不像用例列表：认得出用例编号和执行结果，执行结果的值像“通过 / 失败”，还有名称或报错等字段；前端的菜单、路由配置不算。"""
    if not rows:
        return False
    cols = columns_of(rows)
    m = guess_mapping(cols)
    if not (m.get("id") and m.get("result")):
        return False
    if len({c.lower().split(".")[-1] for c in cols} & ROUTE_KEYS) >= 2:
        return False
    if not any(m.get(k) for k in ("error", "stack", "name", "duration", "start", "screenshot")):
        return False
    vals = [str(r.get(m["result"]) or "") for r in rows[:200]]
    return sum(1 for v in vals if RESULT_WORD.search(v)) >= max(1, len(vals) // 2)


def allure_rows(get):
    """Allure 生成的报告（index.html + data/ 文件夹）。get(相对路径) → bytes 或 None。截图写成 data/attachments/… 留给后面读取。"""
    raw = get("data/suites.json") or get("data/behaviors.json")
    if not raw:
        return None
    try:
        tree = json.loads(decode_text(raw))
    except ValueError:
        return None
    uids = []

    def walk(n):
        if isinstance(n, dict):
            if n.get("uid") and not n.get("children"):
                uids.append(n["uid"])
            for ch in n.get("children") or []:
                walk(ch)
    walk(tree)
    rows = []
    for uid in list(dict.fromkeys(uids))[:MAX_FETCH]:
        try:
            tc = json.loads(decode_text(get("data/test-cases/" + uid + ".json") or b"{}"))
        except ValueError:
            continue
        if not tc:
            continue
        atts = []

        def stage(s):
            for a in (s or {}).get("attachments") or []:
                if a.get("source") and (str(a.get("type", "")).startswith("image/") or IMG_LINK.search(a["source"])):
                    atts.append("data/attachments/" + a["source"])
            for st in (s or {}).get("steps") or []:
                stage(st)
        for k in ("beforeStages", "afterStages"):
            for s in tc.get(k) or []:
                stage(s)
        stage(tc.get("testStage"))
        labels = {l.get("name"): l.get("value") for l in tc.get("labels") or []}
        rows.append({"name": tc.get("name") or "", "fullName": tc.get("fullName") or "", "testCaseId": tc.get("historyId") or uid,
                     "status": tc.get("status") or "", "message": tc.get("statusMessage") or "", "trace": tc.get("statusTrace") or "",
                     "duration(ms)": str((tc.get("time") or {}).get("duration") or ""), "suite": labels.get("suite") or labels.get("parentSuite") or "",
                     "feature": labels.get("feature") or "", "attachments": "; ".join(atts)})
    return rows or None


def _allure_single(text):
    m = {k: v for k, v in ALLURE_D.findall(text)} if "d(" in text else {}
    if "data/suites.json" not in m and "data/behaviors.json" not in m:
        return None
    get = lambda p: base64.b64decode(m[p]) if p in m else None
    rows = allure_rows(get)
    if rows:   # 截图也在文件里
        imgs = {}
        for r in rows:
            refs = []
            for x in [x.strip() for x in r["attachments"].split(";") if x.strip()]:
                if x in m:
                    key = _next_key(imgs)
                    imgs[key] = ("image/" + (IMG_LINK.search(x).group(1).lower().replace("jpg", "jpeg") if IMG_LINK.search(x) else "png"), base64.b64decode(m[x]))
                    refs.append(key)
                else:
                    refs.append(x)
            r["attachments"] = ";".join(refs)
        return rows, imgs
    return None


def describe(text, url=""):
    """页面结构的统计（不含用例内容），说明为什么没读到用例。"""
    low = text.lower()
    title = re.search(r"<title[^>]*>(.*?)</title>", text, re.I | re.S)
    ext = [s for s in EXT_JS_RE.findall(text)]
    data = script_data(text)
    arrs = [(name, a) for name, obj in data for a in find_arrays(obj, name)]
    parts = ["网页 " + str(max(1, len(text) // 1024)) + " KB",
             "标题“" + html_mod.unescape(re.sub(r"\s+", " ", title.group(1))).strip()[:40] + "”" if title else "没有标题",
             "表格 " + str(low.count("<table")) + " 个、数据行约 " + str(max(0, low.count("<tr") - low.count("<table"))) + " 行",
             "页面脚本 " + str(len(SCRIPT_RE.findall(text))) + " 段" + ("，其中数据 " + "、".join(n + "（" + ("数组 " + str(len(a["arr"])) + " 条，字段 " + ", ".join(list(a["arr"][0])[:8]) if a["arr"] else "") + "）" for n, a in arrs[:4]) if arrs else "，没有找到数据"),
             "外部脚本 " + str(len(ext)) + " 个（" + str(len([s for s in ext if not LIB_JS.search(s)])) + " 个不是常见库）",
             "框架页 " + str(len(FRAME_RE.findall(text))) + " 个"]
    hint = []
    if re.search(r"login|signin|sso|cas/|登录|登入", low[:100000]) and not arrs:
        hint.append("页面里有“登录”字样，可能跳到了登录页（工具不带浏览器的登录状态）")
    if len(text) < 20000 and ext and not arrs and "<tr" not in low:
        hint.append("这是个空壳页面：用例是浏览器打开后再向服务器要的，工具直接下载只能拿到空壳")
    return "；".join(parts) + ("。" + "；".join(hint) if hint else "")


def url_items(url, depth=0, seen=None):
    """报告链接 → [(名称, 内容, 所在网址)]。页面本身没有用例时，依次到这些地方找：
    Allure 报告的 data/ 文件夹、框架页（iframe）、页面引用的脚本文件和 .json 文件。都没有就报错，并说明页面里有什么。"""
    seen = seen if seen is not None else set()
    seen.add(url)
    data, ctype, final = fetch(url)
    seen.add(final)
    final = _dir(final) if not re.search(r"\.(html?|mhtml?|json|js|xml|csv)$", urllib.parse.urlparse(final).path, re.I) else final
    text = decode_text(data)
    name = _url_name(final, ctype)
    if not ("html" in ctype or re.search(r"\.(html?|mhtml?)$", name, re.I) or re.match(r"^\s*<", text)):
        return [(name, data, final)]          # json / csv / xml，直接读
    if _has_rows(name, data):
        return [(name, data, final)]
    if _login_page(text):
        raise ValueError(LOGIN_MSG)

    def get(rel):
        u = urllib.parse.urljoin(final, rel)
        try:
            return fetch(u, timeout=20)[0]
        except ValueError:
            return None
    found = []
    if re.search(r"allure", text, re.I):
        rows = allure_rows(get)
        if rows:
            return [("Allure 报告.json", json.dumps(rows, ensure_ascii=False).encode("utf-8"), final)]
    if depth < 2:
        for src in FRAME_RE.findall(text)[:6]:
            u = urllib.parse.urljoin(final, html_mod.unescape(src))
            if u in seen or not u.startswith("http"):
                continue
            try:
                found += url_items(u, depth + 1, seen)
            except ValueError:
                continue
    if found:
        return found
    refs = [s for s in EXT_JS_RE.findall(text) if not LIB_JS.search(s)][:15] + JSON_REF_RE.findall(text)[:10]
    for src in dict.fromkeys(refs):
        u = urllib.parse.urljoin(final, html_mod.unescape(src))
        if u in seen or not u.startswith("http"):
            continue
        seen.add(u)
        try:
            d2, ct2, f2 = fetch(u, timeout=20)
        except ValueError:
            continue
        n2 = _url_name(f2, ct2)
        if "json" in ct2 or n2.lower().endswith(".json"):
            item = (n2, d2, final)
        else:   # 脚本文件：当作页面脚本来找数据
            item = (n2 + ".html", ("<html><script>\n" + decode_text(d2) + "\n</script></html>").encode("utf-8"), final)
        if _has_rows(item[0], item[1]):
            found.append(item)
    if found:
        return found
    try:   # 别处也没有，但页面上有表格：交给用户自己选字段对应
        if any(t["rows"] and (not t.get("script") or case_like(t["rows"])) for t in _parse_file(name, data)["tables"]):
            return [(name, data, final)]
    except ValueError:
        pass
    raise ValueError("链接里没有读到用例。" + describe(text, final) + "。" + CURL_HELP)


# ---------------------------------------------------------------- 入口

def _html_with_scripts(text: str, res, kind: str) -> dict:
    """页面上的表格 + 脚本里的用例数据（截图常在脚本里）。两者都没有才报错。"""
    err = None
    try:
        p = parse_html(text, res)
    except ValueError as e:
        p, err = {"kind": kind, "tables": [], "images": {}}, e
    st = script_tables(text, p["images"])
    if not any(t["rows"] for t in p["tables"] + st):
        al = _allure_single(text)
        if al:   # allure generate --single-file：数据和截图都编码在页面里
            return {"kind": "Allure 报告（单文件）", "tables": [{"path": "Allure 用例（" + str(len(al[0])) + " 条）", "rows": al[0], "script": True}], "images": al[1]}
        raise ValueError("网页里没有读到用例。" + describe(text))
    p["tables"] = st + p["tables"]
    if st:
        p["kind"] = kind + " + 脚本数据"
    return p


def parse_file(name: str, data: bytes | str, base: str | None = None) -> dict:
    """返回 {kind, tables: [{path, rows}], images, notes}。base 是报告所在的网址或文件夹，用来读取链接形式的截图。"""
    p = _parse_file(name, data)
    head = data[:4000] if isinstance(data, str) else data[:4000].decode("latin-1")
    # MHTML 记着报告原来的网址；浏览器另存的网页开头有 <!-- saved from url=(0042)https://… -->。链接形式的截图可以照着去取
    m = re.search(r"^Snapshot-Content-Location:\s*(https?://\S+)", head, re.M) or re.search(r"saved from url=\(\d+\)(https?://[^\s>]+?)\s*-->", head, re.I)
    remote = m.group(1) if m else None
    p.setdefault("notes", [])
    ok = bad = 0
    for b in [x for x in (base, remote) if x]:
        ok2, bad = resolve_refs(p, b)
        ok += ok2
        if not bad:
            break
    if ok or bad:
        p["notes"].append(name + "：链接形式的截图取到 " + str(ok) + " 张" + ("，" + str(bad) + " 张取不到（可能要登录或已被删除）" if bad else ""))
    if p["kind"].startswith("网页（MHTML）") and not p["images"]:
        p["notes"].append(name + "：MHTML 里没有截图。报告的截图多半在页面脚本里，另存为 MHTML 时被去掉了。请改用“报告链接”导入，或在浏览器里另存为“网页，仅 HTML”")
    return p


def _parse_file(name: str, data: bytes | str) -> dict:
    """按文件类型读取。"""
    text = data if isinstance(data, str) else decode_text(data)
    n = name.lower()
    head = text[:1000]
    if re.search(r"\.(mhtml|mht)$", n) or re.match(r"^\s*(From:|MIME-Version:)[\s\S]{0,800}multipart/related", head, re.I):
        html, res = parse_mhtml(text)
        return _html_with_scripts(html, res, "网页（MHTML）")
    if re.search(r"\.(html?|xhtml)$", n) or re.match(r"^\s*(<!doctype html|<html|<meta|<table|<div|<body)", head, re.I):
        return _html_with_scripts(text, None, "网页（HTML）")
    if n.endswith(".xml") or re.match(r"^\s*<\?xml|^\s*<testsuites?[\s>]", head):
        return {"kind": "JUnit XML", "tables": [{"path": "testcase", "rows": parse_junit(text)}], "images": {}}
    if n.endswith(".json") or re.match(r"^\s*[\[{]", head):
        try:
            obj = json.loads(text.lstrip("﻿"))
        except json.JSONDecodeError as e:
            raise ValueError("JSON 格式不正确（第 " + str(e.lineno) + " 行）")
        if is_allure(obj):
            return {"kind": "Allure 结果", "tables": [{"path": "allure", "rows": [allure_row(obj)]}], "images": {}}
        obj = unwrap_json(obj)   # 接口把列表包成字符串返回（Response<String>）时先拆开
        arrs = find_arrays(obj)
        if not arrs and isinstance(obj, dict):
            return {"kind": "JSON", "tables": [{"path": "(根)", "rows": [flatten(obj)]}], "images": {}}
        imgs = {}
        return {"kind": "JSON", "tables": [{"path": a["path"], "rows": pull_images([allure_row(x) if is_allure(x) else flatten(x) for x in a["arr"]], imgs)} for a in arrs], "images": imgs}
    kind = "表格（制表符）" if n.endswith(".tsv") or "\t" in text else "CSV"
    return {"kind": kind, "tables": [{"path": "表格", "rows": parse_delimited(text)}], "images": {}}


def unwrap_json(obj, depth=0):
    """字符串里装着 JSON（例如 {"code":0,"data":"[{...}]"}）时解析出来，最多拆 3 层。"""
    if depth > 3:
        return obj
    if isinstance(obj, str):
        s = obj.strip()
        if len(s) > 1 and s[0] in "[{" and s[-1] in "]}":
            try:
                return unwrap_json(json.loads(s), depth + 1)
            except ValueError:
                return obj
        return obj
    if isinstance(obj, list):
        return [unwrap_json(x, depth) for x in obj]
    if isinstance(obj, dict):
        return {k: unwrap_json(v, depth) for k, v in obj.items()}
    return obj


# ---- TAP 接口：按执行记录的 logId 直接取用例结果
# 配置（config/tap.json，只在本机）照着浏览器 F12 里那条请求抄：地址、请求方式、请求体（logId 的位置用 {{logId}} 占位）、
# 固定请求头（workspace / project / SaaS id 这类编号）。登录凭证（x-Auth-Token、Csrf-Token、Cookie……）只记“放在哪个环境变量”，值不进文件。
# 最省事的配法：python scripts/ta.py tap setup（读剪贴板里的 cURL，自动拆好、试一次、写配置、存环境变量）。
TAP_PATH = "/api/task/automation/test/result/list"
TAP_OK = {"0", "200", "0000", "00000", "success", "ok", "true"}
TAP_SECRET_H = re.compile(r"cookie|token|auth|csrf|xsrf|session|passw|secret|ticket|jwt|sign", re.I)
TAP_DROP_H = re.compile(r"^(user-agent|accept-encoding|accept-language|content-length|host|connection|sec-[\w-]+|pragma|cache-control|priority|dnt|"
                        r"upgrade-insecure-requests|if-none-match|if-modified-since)$", re.I)
TAP_LOG_KEY = re.compile(r"^log_?ids?(_?list)?$|^log_?id_?arr(ay)?$|^task_?log_?ids?(_?list)?$", re.I)
TAP_ID_KEY = re.compile(r"^ids?(_?list)?$", re.I)
TAP_DEFAULT_BODY = {"logIdList": ["{{logId:int}}"]}


def tap_url(base: str, exact: bool = False) -> str:
    """配置里填 TAP 网址（http://tap.xxx）、报告分享链接或接口完整地址都可以；exact=True（tap setup 写的）时原样用。"""
    b = (base or os.environ.get("TA_TAP_URL") or "").strip().rstrip("/")
    if not b:
        raise ValueError("还没有配置 TAP 接口：运行 python scripts/ta.py tap setup（或把 config/tap.example.json 复制成 config/tap.json 填 url）")
    if not re.match(r"https?://", b, re.I):
        raise ValueError("TAP 接口地址要以 http:// 或 https:// 开头：" + b)
    if exact:
        return b
    u = urllib.parse.urlparse(b)
    if "/api/" in u.path + "/":
        return b                                   # 填的是接口完整地址，原样用
    # 填的是 TAP 网址（哪怕是报告分享链接 …/task/share/automation-task-report?reportId=…）：只取协议和域名，接上接口路径
    return u.scheme + "://" + u.netloc + TAP_PATH


def tap_env_name(header: str, used=()) -> str:
    """登录凭证请求头 → 放它的环境变量名。"""
    h = header.lower()
    name = ("TA_TAP_COOKIE" if h == "cookie" else "TA_TAP_CSRF" if ("csrf" in h or "xsrf" in h)
            else "TA_TAP_TOKEN" if re.search(r"auth|token", h) else "")
    if not name or name in used:
        name = "TA_TAP_H_" + re.sub(r"[^A-Z0-9]+", "_", header.upper()).strip("_")
    return name


def _id_val(x, typ):
    x = str(x).strip()
    return int(x) if typ == "int" and re.fullmatch(r"\d{1,15}", x) else x


def _tap_fill(o, ids, one):
    """把请求体模板里的 {{logId}} 换成真实值：["{{logId}}"] → 全部 logId；"{{logId}}" → 当前这一个。"""
    if isinstance(o, list) and len(o) == 1 and isinstance(o[0], str) and re.fullmatch(r"\{\{logId(:int)?\}\}", o[0]):
        typ = "int" if o[0].endswith(":int}}") else "str"
        return [_id_val(x, typ) for x in ids]
    if isinstance(o, str) and re.fullmatch(r"\{\{logId(:int)?\}\}", o):
        return _id_val(one, "int" if o.endswith(":int}}") else "str")
    if isinstance(o, str) and "{{logId}}" in o:
        return o.replace("{{logId}}", str(one))
    if isinstance(o, dict):
        return {k: _tap_fill(v, ids, one) for k, v in o.items()}
    if isinstance(o, list):
        return [_tap_fill(v, ids, one) for v in o]
    return o


def _tap_has(o, list_form):
    s = json.dumps(o, ensure_ascii=False)
    return bool(re.search(r'\["\{\{logId(:int)?\}\}"\]', s)) if list_form else "{{logId" in s


def tap_plan(cfg: dict, ids) -> dict:
    """按配置拼出要发的请求（还不发）。返回 {url, method, headers, bodies:[(请求体, 本次的 logId)], missing:[(请求头, 环境变量)], secret:[请求头]}。"""
    cfg = cfg or {}
    url = tap_url(cfg.get("url") or "", bool(cfg.get("exact")))
    method = str(cfg.get("method") or "POST").upper()
    body = cfg["body"] if "body" in cfg else TAP_DEFAULT_BODY
    hd = {"Accept": "application/json, text/plain, */*"}
    if body is not None:
        hd["Content-Type"] = "application/json"
    hd.update({str(k): str(v) for k, v in (cfg.get("headers") or {}).items()})
    secrets = {str(k): str(v) for k, v in (cfg.get("secretHeaders") or {}).items()}
    # 以前的写法：TA_TAP_TOKEN 放进 tokenHeader 请求头；Cookie 也可以放 TA_TAP_COOKIE
    if os.environ.get("TA_TAP_TOKEN") and "TA_TAP_TOKEN" not in secrets.values():
        secrets[str(cfg.get("tokenHeader") or "Authorization")] = "TA_TAP_TOKEN"
    if os.environ.get("TA_TAP_COOKIE") and "TA_TAP_COOKIE" not in secrets.values():
        secrets["Cookie"] = "TA_TAP_COOKIE"
    missing = []
    for h, env in secrets.items():
        v = os.environ.get(env, "").strip()
        if v:
            hd[h] = v
        else:
            missing.append((h, env))
    if body is not None and _tap_has(body, True):
        bodies = [(_tap_fill(body, ids, ids[0]), ids)]
    elif (body is not None and _tap_has(body, False)) or "{{logId}}" in url:
        bodies = [(_tap_fill(body, [x], x), [x]) for x in ids]      # 一次只能查一个 logId：逐个查再合并
    else:
        bodies = [(body, ids)]
    return {"url": url, "method": method, "headers": hd, "bodies": bodies, "missing": missing, "secret": list(secrets)}


def tap_fetch(cfg: dict, log_ids, timeout=40) -> dict:
    """发请求、拆返回。返回 {rows, arr, url, bytes, ctype, code, message, requests}；出错抛 ValueError（说清楚是哪一步）。"""
    ids = [str(x).strip() for x in (log_ids if isinstance(log_ids, (list, tuple)) else re.split(r"[\s,，;；]+", str(log_ids or ""))) if str(x).strip()]
    if not ids:
        raise ValueError("请填写执行记录的 logId（多个用逗号或换行隔开）")
    plan = tap_plan(cfg, ids)
    miss = "、".join(env for _, env in plan["missing"])
    arrs, first, total, last = [], None, 0, {}
    for body, one in plan["bodies"]:
        url = plan["url"].replace("{{logId}}", urllib.parse.quote(str(one[0])))
        try:
            data, ctype, final = fetch(url, method=plan["method"], headers=plan["headers"],
                                       body=None if body is None else json.dumps(body, ensure_ascii=False), timeout=timeout)
        except ValueError as e:
            m = str(e)
            if "需要登录" in m:
                raise ValueError("TAP 接口要登录（" + re.sub(r".*(HTTP \d+).*", r"\1", m) + "）：" +
                                 ("环境变量 " + miss + " 还没设置" if miss else "登录凭证过期了") + "。运行 python scripts/ta.py tap setup 重新从浏览器取一次")
            raise
        total += len(data)
        text = decode_text(data)
        try:
            obj = unwrap_json(json.loads(text.lstrip("﻿")))
        except ValueError:
            if _login_page(text) or "<html" in text[:500].lower():
                raise ValueError("TAP 接口返回的是网页不是数据，多半是登录凭证没带上或已过期" + ("（环境变量 " + miss + " 没设置）" if miss else "") +
                                 "。运行 python scripts/ta.py tap setup 重新取一次")
            raise ValueError("TAP 接口返回的不是 JSON（" + (ctype.split(";")[0] or "未知类型") + "）")
        rows = obj.get("data") if isinstance(obj, dict) and "data" in obj else obj
        if isinstance(obj, dict) and "code" in obj and str(obj.get("code")).strip().lower() not in TAP_OK and not find_arrays(rows):
            raise ValueError("TAP 接口返回失败：code=" + str(obj.get("code")) + "，" + str(obj.get("message") or obj.get("msg") or "") +
                             (("（tid " + str(obj["tid"]) + "）") if obj.get("tid") else "") +
                             ("。常见原因：logId 不对，或凭证 / workspace、project、SaaS id 不对" if not miss else "。环境变量 " + miss + " 还没设置"))
        found = find_arrays(rows)
        arr = max((a["arr"] for a in found), key=len) if found else (rows if isinstance(rows, list) else [])   # 取最长的那个列表（分页返回里常有 columns 之类的短列表）
        arrs.append(arr)
        if first is None:
            first, last = rows, (obj if isinstance(obj, dict) else {})
        last_final, last_ctype = final, ctype
    merged = first if len(arrs) == 1 else [x for a in arrs for x in a]
    arr = arrs[0] if len(arrs) == 1 else merged
    if not arr:
        raise ValueError("TAP 接口没有返回用例（logId：" + "、".join(ids[:5]) + "）。请确认 logId 是“执行记录”的编号（F12 里这条请求的载荷 / Payload 里那个值）")
    return {"rows": merged, "arr": arr, "url": last_final, "bytes": total, "ctype": last_ctype, "code": last.get("code"),
            "message": last.get("message") or last.get("msg"), "requests": len(plan["bodies"]), "missing": plan["missing"], "ids": ids}


def tap_items(cfg, log_ids):
    """取用例 → 导入用的 [(文件名, 内容, 地址)] 和提醒。登录凭证只从环境变量读、只在内存里用。"""
    if isinstance(cfg, str):
        cfg = {"url": cfg}
    r = tap_fetch(cfg, log_ids)
    ids = r["ids"]
    name = "TAP 执行记录 " + "、".join(ids[:3]) + ("…" if len(ids) > 3 else "")
    cols = columns_of([flatten(x) for x in r["arr"][:50] if isinstance(x, dict)])
    m = guess_mapping(cols)
    notes = ["TAP 接口：取到 " + str(len(r["arr"])) + " 条用例，字段：" + "、".join(cols[:20])]
    if not m.get("result"):
        notes.append("TAP 接口返回里没认出“执行结果”字段（通过 / 失败）。如果接口有这个字段，在下面字段对应里选上；如果确实没有，需要接口补上，否则分不出哪些失败")
    if not m.get("error") and not m.get("stack"):
        notes.append("TAP 接口返回里没认出“报错 / 日志”字段，分析只能靠截图；建议接口补上失败原因和日志")
    return [(name + ".json", json.dumps(r["arr"], ensure_ascii=False).encode("utf-8"), r["url"])], notes


def _tap_find_id(o, pat, path=()):
    """在请求体里找放 logId 的键：返回 (键路径, 原值)。"""
    if isinstance(o, dict):
        for k, v in o.items():
            if pat.match(str(k)) and (isinstance(v, (str, int)) and not isinstance(v, bool) or
                                      (isinstance(v, list) and v and all(isinstance(x, (str, int)) for x in v))):
                return list(path) + [k], v
        for k, v in o.items():
            r = _tap_find_id(v, pat, list(path) + [k])
            if r:
                return r
    return None


def tap_from_curl(text: str) -> dict:
    """浏览器 F12 里“复制为 cURL”的那条请求 → 配置。返回 {cfg, secrets(环境变量名→值，只在内存), sample(这次的 logId), notes}。"""
    c = parse_curl(text)
    if not c:
        raise ValueError("看不懂这段 cURL。请在 F12 → Network 里右键那条请求 → Copy → Copy as cURL (cmd) 或 (bash)，整段复制")
    cfg = {"url": c["url"], "exact": True, "method": c["method"], "headers": {}, "secretHeaders": {}}
    secrets, notes, sample = {}, [], []
    for k, v in c["headers"].items():
        if TAP_DROP_H.match(k) or k.lower() in ("content-type", "accept"):
            continue
        if TAP_SECRET_H.search(k):
            env = tap_env_name(k, secrets)
            cfg["secretHeaders"][k] = env
            secrets[env] = v
        else:
            cfg["headers"][k] = v
    if c["body"]:
        try:
            body = json.loads(c["body"])
        except ValueError:
            raise ValueError("这条请求的请求体不是 JSON，不像是取用例的接口。请换成载荷（Payload）里有 logId 的那条请求")
        hit = _tap_find_id(body, TAP_LOG_KEY) or _tap_find_id(body, TAP_ID_KEY)
        if hit:
            path, v = hit
            one = v[0] if isinstance(v, list) else v
            ph = "{{logId:int}}" if isinstance(one, int) else "{{logId}}"
            sample = [str(x) for x in v] if isinstance(v, list) else [str(v)]
            o = body
            for k in path[:-1]:
                o = o[k]
            o[path[-1]] = [ph] if isinstance(v, list) else ph
            notes.append("logId 放在请求体的 " + ".".join(map(str, path)) + (" 里（列表，一次可以查多个）" if isinstance(v, list) else "（一次查一个，多个会逐个查）"))
        else:
            notes.append("请求体里没认出放 logId 的字段（键名：" + "、".join(map(str, body.keys() if isinstance(body, dict) else []))[:120] +
                         "），以后每次都按这次的请求体发。需要换 logId 时，在 config/tap.json 的 body 里把那个值改成 {{logId}}")
        for k in ("pageSize", "size", "limit", "rows", "pageNum"):
            if isinstance(body, dict) and isinstance(body.get(k), int) and k != "pageNum" and body[k] < 1000:
                notes.append("请求体里有 " + k + "=" + str(body[k]) + "：一次最多取这么多条。用例更多时把 config/tap.json 里的 " + k + " 改大（比如 2000）")
        cfg["body"] = body
    else:
        cfg["body"] = None
        q = urllib.parse.parse_qsl(urllib.parse.urlparse(c["url"]).query, keep_blank_values=True)
        for k, v in q:
            if TAP_LOG_KEY.match(k) or TAP_ID_KEY.match(k):
                sample = [v]
                cfg["url"] = c["url"].replace(k + "=" + v, k + "={{logId}}", 1)
                notes.append("logId 放在地址的 " + k + " 参数里")
                break
    return {"cfg": cfg, "secrets": secrets, "sample": sample, "notes": notes}


def parse_many(files: list[tuple], urls: list[str] | tuple = (), tap: dict | None = None) -> dict:
    """多个文件 / 报告链接一起导入：每个文件只有一张表时合并成一张。
    files 里每项是 (文件名, 内容) 或 (文件名, 内容, 所在文件夹)。返回 {kind, files, tables, images, errors, notes}。"""
    tables, kinds, errors, images, notes = [], [], [], {}, []
    items = list(files)
    if tap and tap.get("logIds"):
        try:
            got, tn = tap_items({k: v for k, v in tap.items() if k != "logIds"}, tap["logIds"])
            items += got
            notes += tn
        except ValueError as e:
            errors.append("TAP 接口：" + str(e))
    for u in urls or ():
        u = u.strip()
        if not u:
            continue
        try:
            items += curl_items(u) if re.match(r"^\s*curl(\.exe)?\s", u, re.I) else url_items(u)
        except ValueError as e:
            errors.append(("cURL" if re.match(r"^\s*curl", u, re.I) else u) + "：" + str(e))
    for fi, it in enumerate(items, 1):
        name, data, base = it[0], it[1], (it[2] if len(it) > 2 else None)
        try:
            p = parse_file(name, data, base)
        except ValueError as e:
            errors.append(name + "：" + str(e))
            continue
        notes += p.get("notes", [])
        if p["kind"] not in kinds:
            kinds.append(p["kind"])
        # 多个网页一起导入时，图片编号加上文件序号，避免重复
        if p["images"] and len(items) > 1:
            pre = "f" + str(fi) + "-"
            ren = {k: k.replace("img#", "img#" + pre) for k in p["images"]}
            for t in p["tables"]:
                for r in t["rows"]:
                    for col, v in r.items():
                        if "img#" in v:
                            r[col] = re.sub(r"img#(\d+)", lambda m: "img#" + pre + m.group(1), v)
            p["images"] = {ren[k]: v for k, v in p["images"].items()}
        images.update(p["images"])
        for t in p["tables"]:
            tables.append(dict(t, file=name))
    if len(items) > 1 and len(tables) == len(items):
        tables = [{"file": str(len(items)) + " 个文件", "path": "合并", "rows": [r for t in tables for r in t["rows"]]}]
    has_img = lambda t: any("img#" in str(r.get("截图") or "") for r in t["rows"][:50])
    tables = sorted([t for t in tables if t["rows"]], key=lambda t: (not case_like(t["rows"]), -len(t["rows"]), not has_img(t), not t.get("script")))
    return {"kind": "、".join(kinds), "files": [f[0] for f in items], "tables": tables, "images": images, "errors": errors, "notes": notes}
