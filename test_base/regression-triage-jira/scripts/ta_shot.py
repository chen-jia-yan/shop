"""自动看图（不用 AI）：只用本机识别出的截图文字（带位置）和画面特征（识别截图.bat 生成），给失败截图写一条“自动看图”记录。

- 画面状态：白屏 / 黑屏 / 纯色 / 一直在加载 / 锁屏（远程桌面断开）
- 弹窗：按文字位置找“确定 / OK / Cancel”这类按钮，取出按钮上方成块的文字（标题 + 正文）
- 和正常截图对比：同一用例通过时（或人工指定）的截图，算画面相似度，找出失败时新出现的文字
- 同类截图：同一批次里弹窗文字相同、画面状态相同或画面几乎一样的失败用例归成一组

这些只是线索。怎么用来分类见 ta_engine.classify：截图证据明确（文字来自弹窗本身、锁屏黑屏）且和日志不矛盾才直接定结论，其余“待复核”。
"""
from __future__ import annotations

import difflib
import re

import ta_engine as E

SAME_SIM = 0.95     # 和正常截图的相似度达到这个值，算“画面基本一致”
DIFF_CELL = 4       # 灰度网格（0–15）相差这么多，算这一格变了
GROUP_BITS = 4      # 画面指纹相差不超过这么多位，算同一个画面


def _norm(t) -> str:
    return re.sub(r"[^0-9a-z㐀-鿿]+", "", str(t or "").lower())


def lines_of(o) -> list:
    return [l for l in E.ocr_lines(o) if (l.get("t") or "").strip() and l.get("b")]


def _size(o):
    ls = lines_of(o)
    w = (o or {}).get("w") or max([l["b"][0] + l["b"][2] for l in ls] or [1])
    h = (o or {}).get("h") or max([l["b"][1] + l["b"][3] for l in ls] or [1])
    return w, h


def grid(px):
    g = (px or {}).get("g") or ""
    if not g or len(g) != (px.get("gw") or 0) * (px.get("gh") or 0):
        return None
    try:
        return [int(ch, 16) for ch in g]
    except ValueError:
        return None


# ---------------------------------------------------------------- 画面状态
def screen_state(o, px, rules):
    """返回 (状态, 说明)。状态：normal / white / black / solid / loading / lock。"""
    ls = lines_of(o)
    txt = "\n".join(l["t"] for l in ls)
    lock = E.find_any(txt, rules.get("shot_lock_marks"))
    if lock:
        return "lock", "截图上的文字“" + lock["hit"] + "”是锁屏或远程桌面断开的画面"
    if px and px.get("dom") is not None and px["dom"] >= 0.9 and px.get("std", 99) <= 12 and len(ls) <= 2:
        pct = str(int(round(px["dom"] * 100))) + "%"
        if px.get("mean", 128) <= 40:
            return "black", "截图几乎全黑（同一种颜色占 " + pct + "）"
        if px.get("mean", 128) >= 215:
            return "white", "截图几乎全白（同一种颜色占 " + pct + "），页面没有显示出内容"
        return "solid", "截图几乎是同一种颜色（占 " + pct + "），页面没有显示出内容"
    load = E.find_any(txt, rules.get("shot_loading_marks"))
    if load and len(ls) <= 12:
        return "loading", "截图上文字很少，其中有“" + load["hit"] + "”，页面还在加载"
    return "normal", ""


# ---------------------------------------------------------------- 弹窗
def _is_btn(t, B):
    toks = [x for x in re.split(r"[\s|/]+", t) if x]
    return 0 < len(toks) <= 4 and all(_norm(re.sub(r"\(&?\w\)|&", "", x)) in B for x in toks)


def _join_rows(ls):
    rows = []
    for l in sorted(ls, key=lambda l: (l["b"][1], l["b"][0])):
        if rows and abs(rows[-1][-1]["b"][1] - l["b"][1]) <= max(6, l["b"][3] * 0.6):
            rows[-1].append(l)
        else:
            rows.append([l])
    return [" ".join(x["t"].strip() for x in sorted(r, key=lambda l: l["b"][0])) for r in rows]


def find_dialog(o, rules):
    """按钮（确定 / OK / Cancel…）上方成块的文字就是对话框。返回 {title, text, buttons, box} 或 None。"""
    ls = lines_of(o)
    if not ls:
        return None
    W, H = _size(o)
    B = {_norm(x) for x in rules.get("shot_buttons") or []}
    btn = [l for l in ls if _is_btn(l["t"], B) and l["b"][1] > 0.12 * H]
    rows = []
    for l in sorted(btn, key=lambda l: l["b"][1]):
        if rows and abs(rows[-1][0]["b"][1] - l["b"][1]) <= max(10, l["b"][3]):
            rows[-1].append(l)
        else:
            rows.append([l])
    best = None
    for row in rows:
        x1, x2 = min(b["b"][0] for b in row), max(b["b"][0] + b["b"][2] for b in row)
        y = min(b["b"][1] for b in row)
        cx, half = (x1 + x2) / 2, max((x2 - x1) / 2, 0.12 * W)
        lo, hi = cx - half * 2.2, cx + half * 2.2
        cand = sorted([l for l in ls if l not in row and l["b"][1] + l["b"][3] <= y + 2 and y - l["b"][1] <= 0.45 * H
                       and l["b"][0] + l["b"][2] >= lo and l["b"][0] <= hi and not _is_btn(l["t"], B)], key=lambda l: -l["b"][1])
        body, prev = [], y
        for l in cand:   # 从按钮往上，行距突然变大就是对话框的上边
            if prev - (l["b"][1] + l["b"][3]) > 3.2 * max(l["b"][3], 8):
                break
            body.append(l)
            prev = l["b"][1]
        if not body or len(body) > 12:
            continue
        bx1 = min([l["b"][0] for l in body] + [x1])
        bx2 = max([l["b"][0] + l["b"][2] for l in body] + [x2])
        if bx2 - bx1 > 0.85 * W:   # 和整个屏幕一样宽，多半是页面本身，不是对话框
            continue
        texts = _join_rows(body)
        d = {"title": texts[0] if len(texts) > 1 else "", "text": " ".join(texts[1:] if len(texts) > 1 else texts),
             "buttons": [b["t"].strip() for b in sorted(row, key=lambda l: l["b"][0])],
             "box": [bx1, min(l["b"][1] for l in body), bx2 - bx1, max(b["b"][1] + b["b"][3] for b in row) - min(l["b"][1] for l in body)], "W": W, "H": H}
        score = abs(cx - W / 2) / W
        if best is None or score < best[0]:
            best = (score, d)
    return best[1] if best else None


# ---------------------------------------------------------------- 和正常截图对比
def compare(o, px, bo, bpx) -> dict:
    res = {}
    a, b = grid(px), grid(bpx)
    if a and b and len(a) == len(b):
        d = [abs(x - y) for x, y in zip(a, b)]
        gw = px["gw"]
        res.update(sim=round(1 - sum(d) / (15.0 * len(d)), 3), gw=gw, gh=px["gh"],
                   cells=[[i % gw, i // gw] for i, v in enumerate(d) if v >= DIFF_CELL][:300])
    if o and bo:
        have = [_norm(l["t"]) for l in lines_of(bo)][:400]
        hs, joined = set(have), " ".join(have)
        new = []
        for l in lines_of(o):
            n = _norm(l["t"])
            if len(n) < 4 or n in hs or n in joined:
                continue
            if any(abs(len(h) - len(n)) < 6 and difflib.SequenceMatcher(None, n, h).ratio() > 0.85 for h in have):
                continue
            new.append(l["t"].strip())
        res["newText"] = new[:10]
    return res


# ---------------------------------------------------------------- 一个用例的自动看图
def observe(shots, base, rules):
    """shots：[(识别结果, 画面特征, {"i": 第几张, "src", "name"})]，按截图顺序；base：同样格式的正常截图或 None。
    返回 {by, kind, text, strong, state, stateWhy, dialog, base, summary, shot, w, h}，没有可用的识别结果时返回 None。"""
    shots = [s for s in shots if s[0] or s[1]]
    if not shots:
        return None
    seen = {"by": "自动"}
    for o, px, meta in reversed(shots):
        d = find_dialog(o, rules) if o else None
        if d:
            seen["dialog"] = dict(d, shot=meta.get("i"))
            break
    o, px, meta = shots[-1]
    st, why = screen_state(o, px, rules)
    w, h = _size(o) if o else (None, None)
    seen.update(state=st, stateWhy=why, shot=meta.get("i"), w=w, h=h, fp=fingerprint(px))
    if base and (base[0] or base[1]):
        seen["base"] = dict({k: base[2].get(k) for k in ("src", "name", "from")}, **compare(o, px, base[0], base[1]))
    d, bs = seen.get("dialog"), seen.get("base") or {}
    kind, text = None, ""
    if st in ("black", "lock"):
        kind = "desktop"
    elif st in ("white", "solid", "loading"):
        kind = "blank"
    elif d:
        kind, text = "popup", (d["title"] + "：" if d["title"] else "") + d["text"]
    elif bs.get("sim") is not None and bs["sim"] >= SAME_SIM and not bs.get("newText"):
        kind = "normal"
    if not kind and bs.get("newText"):
        text = "；".join(bs["newText"][:5])
    seen.update(kind=kind, text=text.strip(), strong=kind == "desktop" or kind == "popup")
    parts = []
    if st != "normal":
        parts.append(why)
    if d:
        parts.append("找到弹窗" + ("“" + d["title"] + "”" if d["title"] else "") + "：" + d["text"][:200] + "（按钮：" + " / ".join(d["buttons"]) + "）")
    if bs.get("sim") is not None:
        parts.append("和" + (bs.get("from") or "正常") + "截图相比，画面相似度 " + str(int(round(bs["sim"] * 100))) + "%")
    if bs.get("newText"):
        parts.append("失败时新出现的文字：" + "；".join(bs["newText"][:6]))
    elif "newText" in bs:
        parts.append("没有新出现的文字")
    if not parts:
        parts.append("画面正常，没有找到弹窗" + ("" if base else "；没有正常截图可对比"))
    seen["summary"] = "；".join(parts)
    return seen


# ---------------------------------------------------------------- 同类截图分组
def fingerprint(px):
    """画面指纹：灰度网格缩成 8×6，每格比中位数亮记 1。"""
    g = grid(px)
    if not g or px["gw"] != 32 or px["gh"] != 18:
        return None
    cells = [sum(g[(by * 3 + y) * 32 + bx * 4 + x] for y in range(3) for x in range(4)) for by in range(6) for bx in range(8)]
    med = sorted(cells)[len(cells) // 2]
    return sum(1 << i for i, v in enumerate(cells) if v > med)


STATE_NAME = {"white": "白屏", "black": "黑屏", "solid": "页面没显示内容", "loading": "一直在加载", "lock": "锁屏 / 远程桌面断开"}


def groups(cases):
    """同一批次里截图现象相同的失败用例（≥2 条）归成一组，写到 c["shotGroup"] = {id, n, label}。"""
    by_run = {}
    for c in cases:
        if c.get("failed") and not c.get("parent") and c.get("seen"):
            by_run.setdefault(c.get("run"), []).append(c)
    for rid, lst in by_run.items():
        gs = []   # [key, label, fp, [cases]]
        for c in lst:
            s = c["seen"]
            if s.get("dialog") or (s.get("text") and s.get("kind") is None):
                key, label, fp = "t:" + E.signature(s["text"], 80), ("弹窗“" if s.get("dialog") else "新出现的文字“") + s["text"][:50] + "”", None
            elif s.get("state") in STATE_NAME:
                key, label, fp = "s:" + s["state"], "截图：" + STATE_NAME[s["state"]], None
            else:
                fp = s.get("fp")
                if fp is None:
                    continue
                key, label = None, "截图画面几乎相同"
            g = next((g for g in gs if (key and g[0] == key) or (not key and g[0] is None and bin(g[2] ^ fp).count("1") <= GROUP_BITS)), None)
            if g:
                g[3].append(c)
            else:
                gs.append([key, label, fp, [c]])
        n = 0
        for key, label, fp, cs in sorted(gs, key=lambda g: -len(g[3])):
            if len(cs) < 2:
                continue
            n += 1
            for c in cs:
                c["shotGroup"] = {"id": rid + "-S" + str(n), "n": len(cs), "label": label}
    return cases
