---
name: policy-diff-summary
description: 保单附表（Policy Schedule）回归对比结果汇总。读取多个 different_after_ignore.html，回到新旧 PDF 里复核位置偏移，过滤噪音（位置偏移、日期、姓名、空格断行），按类别（版本号、字段值、格式、条款内容、新增、缺少）归并成 Difference，截新旧对照图，经 AI 归纳后固定产出 差异汇总.html + 交付文档.docx + 交付文档.xlsx。用户说“整理/汇总对比结果”“出交付文档”“看下这批 difference”时使用。
metadata:
  version: "3.3.0"
---

# 保单附表差异汇总

同事的对比脚本按“行的位置”比较新旧 PDF，内容挪了位置（分页、空白页、整段后移）也会被标成差异。本技能读完所有 `…(different_after_ignore).html`，**回到新旧两份完整 PDF 里复核**，去掉噪音和位置偏移，按类别把同一类变化合并成一个 Difference（自动列出 Sample case），截新旧对照图，由 AI 归纳汇总后写好交付文档。

**每次都必须得到这三份文件，而且必须是 AI 汇总后的最终版，否则就是没完成：**

| 产物 | 给谁 |
|---|---|
| `差异汇总.html` | 自己核对：Difference 列表（新旧对照截图）、对比原文（直接打开他原本的 after_ignore 文件）、已过滤、文件。双击打开 |
| `交付文档.docx` | 发给开发：Difference N + Sample case + 旧版 / 新版截图 + 说明 |
| `交付文档.xlsx` | 与 Word 内容一致 |

位置固定：`<对比结果文件夹>\差异汇总\<运行名>\`。中间数据都在旁边隐藏的 `.diffsum\` 里，不用管。

## 第 0 步：准备工具（每次开始都做，一条命令）

把本文件末尾的代码写到 `~/.diffsum/diffsum.py`（把路径换成本文件的实际路径）。**原样复制这条命令，不要自己改写提取方式**：

```bash
python -c "import pathlib,sys;t=pathlib.Path(sys.argv[1]).read_text(encoding='utf-8-sig');b='# ==== DIFFSUM_'+'TOOL_BEGIN ====';e='# ==== DIFFSUM_'+'TOOL_END ====';s=t.rsplit(b,1)[-1].split(e,1)[0].lstrip('\r\n');ok=b in t and len(s)>50000 and 'def main' in s;p=pathlib.Path.home()/'.diffsum'/'diffsum.py';p.parent.mkdir(exist_ok=True);ok and p.write_text(s,encoding='utf-8');print(('OK '+str(p)+' '+str(len(s))+' 字符') if ok else '提取失败：没找到完整的工具代码（取到 '+str(len(s))+' 字符），请确认路径是这份 SKILL.md');sys.exit(0 if ok else 1)" "<本 SKILL.md 的路径>"
```

必须看到 `OK … 字符`（10 万字符以上）才算成功。显示“提取失败”，或者后面 `diffsum` 命令一点输出都没有，就是工具文件没写对：重新原样运行上面这条命令。

直接进入第 1 步。`start` 提示缺少 Python 库时，征得用户同意后运行 `pip install pymupdf python-docx openpyxl pillow`，再重新运行 `start`。（`selftest` 是给技能维护人用的，正常使用不要跑。）

下面的命令都写成 `diffsum <命令>`，实际是 `python ~/.diffsum/diffsum.py <命令>`（Mac / Linux 上 `python` 不存在时用 `python3`，第 0 步同理）。

## 第 1 步：汇总（不用用户复制路径）

| 用户怎么说 | 运行 |
|---|---|
| 没说用哪些文件 | `diffsum start`（第一次会弹窗选对比结果文件夹并记住；以后自动用最新一次运行） |
| “用最近 3 次” | `diffsum start --latest 3` |
| “换个文件夹” | `diffsum start --pick` |
| “我自己选文件” | `diffsum start --pick-files`（弹窗多选） |
| 拖进来一个文件夹或文件（终端里出现路径） | `diffsum start --files "<路径>" ["<路径2>" …]` |

**新旧 PDF 文件夹每次位置可能不一样**：`start` 会依次弹出两个窗口，先选【旧版 / 基线】PDF 文件夹，再选【新版】PDF 文件夹。用户在话里给了路径的，加上 `--old "<旧版文件夹>" --new "<新版文件夹>"`，就不弹窗。新版文件名多了前缀（如 `Base2_`）也能自动配对。

把输出里的“这次汇总：…”“PDF 复核：N / M 个文件配上了新旧 PDF”告诉用户。配不上的文件不能判断位置偏移，会有假差异。工具按内容配 PDF：先找同一个 Case 的文件，再看对比页里新版那一边的文字能不能在 PDF 里找到，选最吻合的，所以新版文件夹里混着旧版副本也不会配错。输出里有 **“⚠ 旧版和新版配到的是同一份 PDF”** 或 **“可能配错了文件”** 时，必须先告诉用户，请他确认新版 PDF 文件夹后重新运行 `start`，不要接着做第 2 步：这种情况下位置偏移的判断和截图都不可靠。

## 第 2 步：AI 核对 + 归纳汇总（必须做，做完才是最终版）

读 `.diffsum\for_ai.json`（start 输出的最后一行有路径）。

**先核对每一条是不是真变化。** 工具已经把每处差异放回两份完整 PDF 里对齐过：`pdf_checked` 写着“两份 PDF 对齐后确认”的，`old` / `new` 是 PDF 里的原文（含前后几个词），基本可信；写着“PDF 里没对上”的，只按对比页判断，要重点看。逐条比较 `old` 和 `new`：
- 去掉空格、换行后文字完全一样（例如旧版行尾是 “which sets”，新版 “sets” 在下一行开头），或者只是同样的文字换了位置 → 不是真变化；
- 只要有一个词、数字、标点真的不同 → 是真变化，不能标。

不是真变化的，写进 `suspect`，并写明原因。它会移出交付文档，页面上标“AI 认为不是真变化”，用户可以加回来。拿不准的不要标。

**再归纳一遍**，让 Difference 尽量少、每条都说得清。工具已经按规则分好类（`category`）：

| 类别 | AI 怎么处理 |
|---|---|
| 版本号不同 | 工具已合成一条。标题如 “Version code is different”；desc 写清楚“这些差异都是版本号不同导致的”，并列出 `version_pairs` 里每种表格的旧 → 新，例如 `LBE EWP2: V082024H → V112026I` |
| 字段值不同 | 同一字段在各用例里值不同，已合成一条。desc 举 2–3 个 `variants` 的旧 → 新 |
| 格式不同 | 只是写法不同（HK$→HKD、千分位、大小写）。同一种格式变化分散成几条的，合并 |
| 内容不同 / 新版新增 / 新版缺少 | 同一条款（`section` 相同）里、同一原因的几条变化合并成一条；不同条款、不同原因的分开 |

在 `.diffsum` 文件夹里写一个 `ai.json`，然后运行 `diffsum edit ai.json`：

```json
{"by": "AI", "changes": {
  "suspect": {"D6": "old and new are the same text; only the line break moved (\"which sets\" / \"which\" + \"sets\")"},
  "merge": [["D4", "D7", "D9"]],
  "title": {"D1": "Version code is different", "D2": "Annual premium is different"},
  "desc":  {"D1": "These differences are caused by the version code change: LBE EWP2 V082024H → V112026I. Other content is the same."},
  "restore_no": [12]
}}
```

- **suspect**：先单独跑一次只有 suspect 的 edit（编号会重排），再做 merge。
- **merge**：每组里第一个保留，其余并进来，Sample case 会自动合并。合并后编号会重排，所以**先单独跑一次只有 merge 的 edit**，再按新的 for_ai.json 写 title / desc。拿不准是不是同一原因的，不合并。
- **title**：每个放进交付的 Difference 都要写，英文短句，和同事现有写法一致（“X is different / X is missing in new version / X is added”）。
- **desc**：一两句，写清旧 → 新、在哪个条款、请开发确认什么。只写 for_ai.json 里看得到的内容，不推测原因。
- **restore_no**：看 `filtered_to_review`。日期过滤把金额一起吞掉的、把产品名或条款名当成姓名的，把它的 `no` 写进来。
- 除了 `suspect`，不要排除（exclude）任何 Difference，放不放进交付由用户决定。

## 第 3 步：确认产物，交给用户

运行 `diffsum check`。必须看到 `✓ 产物齐全，已是 AI 汇总后的最终版`；如果看到“还不是最终版”，回到第 2 步补完。通过后，把三个路径原样告诉用户，再用两三句话说明：
- 一共几个 Difference，各属于哪几类；AI 标了哪几条“不是真变化”（各一句原因），用户觉得不对可以说“D… 加回来”；
- Word 打开后如果是两页并排、灰底、图片排乱，那是 Word 的“阅读视图”（从邮件、聊天软件打开时常见），点上方“视图 → 页面视图”，每页就是一个 Difference、新旧截图左右并排；
- 哪几个截图要核对（一边没精确定位），哪几个没有截图（详情里写了去哪个文件、第几行、找什么文字）；
- 数字怎么对上：原始差异处 = 再过滤 + 剩余变化；剩余变化里同样的变化（同一段文字、同一字段、同一种格式、版本号）合并成一个 Difference，AI 再合并一部分。照输出里“原始差异 … = 再过滤 … + 剩余 …”那一行说；
- 过滤了多少处，其中位置偏移多少（页面“已过滤”里可查）。

`check` 没通过就按提示处理，再重新运行 `start` 或 `edit`，直到通过。不能跳过，也不能用别的文件代替。

## 用户在终端里要改

用户看完页面后可能会说下面这些话。照着在 `.diffsum` 文件夹里写一个 JSON，运行 `diffsum edit <文件>`，再运行 `diffsum check`：

| 用户说 | changes 里写 |
|---|---|
| “D3 不要” | `"exclude": ["D3"]` |
| “D3 加回来” | `"include": ["D3"]` |
| “D2 标题改成 …”“说明改成 …” | `"title": {"D2": "…"}` / `"desc": {"D2": "…"}`，并且 `"by": "人工"` |
| “D1 截图用 Case 11” | `"rep": {"D1": 11}` |
| “已过滤第 12 条放回来” | `"restore_no": [12]` |
| “D4 和 D7 是一个问题” | `"merge": [["D4", "D7"]]` |
| “这种变化以后都过滤掉” | `"ignore": ["D5"]` |

## 规则

1. **只有三份产物。** 不另外生成 md、txt、截图文件夹或其他文档，也不要手工改这三份文件。所有修改都通过 `diffsum edit` 完成，否则下次重新生成时会丢失。
2. **过滤以工具为准。** 日期、姓名、位置变化、断行由工具判断。AI 只能用 `restore_no` 把误过滤的放回来，用 `suspect` 标出核对后确实不是真变化的（必须写原因，并告诉用户），不能直接删差异。
3. **不编造。** 标题和说明只依据 for_ai.json 里的内容。
4. **截图失败不跳过。** 文档里会写“需手动截图”，告诉用户是哪几个。
5. **用户的修改优先。** 用户改过的标题或说明，AI 不覆盖（for_ai.json 里 `title_src` 为“人工”的，不要再写 title）。
6. **出问题先诊断。** 结果和预期不符时，运行 `diffsum diag`。它只输出统计数字，不含保单内容。
7. **设置在哪。** `diffsum where` 列出设置、修改记录、姓名名单（`names.txt`，一行一个，补充工具认不出的姓名）的位置。

## 工具代码

```python
# ==== DIFFSUM_TOOL_BEGIN ====
# -*- coding: utf-8 -*-
"""保单附表差异汇总：读取多个 different_after_ignore.html，过滤噪音，按变化内容归并成 Difference，
固定产出 差异汇总.html + 交付文档.docx + 交付文档.xlsx。只在本机运行，不联网。"""
import base64, datetime as _dt, difflib, hashlib, html, json, os, re, sys, tempfile, zipfile
from html.parser import HTMLParser
from pathlib import Path

VERSION = "3.3.0"
HOME = Path.home() / ".diffsum"
CFG_F, MEM_F, NAMES_F = HOME / "config.json", HOME / "memory.json", HOME / "names.txt"
OUT_DIR_NAME = "差异汇总"
PRODUCTS = ("差异汇总.html", "交付文档.docx", "交付文档.xlsx")
HTML_PAT = re.compile(r"after[_ ]?ignore.*\.html?$", re.I)


class UserError(Exception):
    pass


def out(*a):
    print(*a, flush=True)


def now():
    return _dt.datetime.now().strftime("%Y-%m-%d %H:%M")


def read_json(p, default):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def write_json(p, data):
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, p)


def cfg():
    c = read_json(CFG_F, {})
    c.setdefault("root", "")          # 对比结果的上层文件夹，例如 C:\PolicySchedule_Compare\Different
    c.setdefault("pdf_dirs", [])      # 新版 PDF 所在文件夹（可多个）
    c.setdefault("mask_policy_no", False)
    return c


def save_cfg(c):
    write_json(CFG_F, c)


def h8(s):
    return hashlib.sha1(s.encode("utf-8")).hexdigest()[:10]


# ------------------------------------------------------------------ 选文件
def pick_dir(title):
    """弹出系统的选文件夹窗口；没有图形界面时返回空。"""
    try:
        import tkinter as tk
        from tkinter import filedialog
        r = tk.Tk()
        r.withdraw()
        r.attributes("-topmost", True)
        p = filedialog.askdirectory(title=title, mustexist=True)
        r.destroy()
        return p or ""
    except Exception:
        return ""


def pick_files(title):
    try:
        import tkinter as tk
        from tkinter import filedialog
        r = tk.Tk()
        r.withdraw()
        r.attributes("-topmost", True)
        ps = filedialog.askopenfilenames(title=title, filetypes=[("对比结果", "*.html *.htm"), ("全部", "*.*")])
        r.destroy()
        return list(ps or [])
    except Exception:
        return []


def find_html(folder):
    folder = Path(folder)
    if folder.is_file():
        return [folder] if HTML_PAT.search(folder.name) else []
    res = []
    for p in folder.rglob("*"):
        if OUT_DIR_NAME in p.parts or ".diffsum" in p.parts:
            continue
        if p.is_file() and HTML_PAT.search(p.name):
            res.append(p)
    return sorted(res)


def run_folders(root):
    """root 下含有对比结果的子文件夹，按修改时间从新到旧。"""
    root = Path(root)
    seen = {}
    for f in find_html(root):
        rel = f.relative_to(root).parts
        top = root / rel[0] if len(rel) > 1 else root
        seen.setdefault(top, []).append(f)
    return sorted(seen.items(), key=lambda kv: max(x.stat().st_mtime for x in kv[1]), reverse=True)


def choose_inputs(a, c):
    """决定这次要汇总哪些文件。返回 (文件列表, 说明, 产物目录)。"""
    if a.files:
        fs = []
        for x in a.files:
            fs += find_html(x)
        if not fs:
            raise UserError("给的路径里没有 *after_ignore*.html 文件：" + "；".join(a.files))
        base = Path(a.files[0])
        base = base if base.is_dir() else base.parent
        return fs, "指定的 " + str(len(a.files)) + " 个路径", base / OUT_DIR_NAME
    if a.pick_files:
        fs = [Path(x) for x in pick_files("选择要汇总的对比结果（可多选）")]
        if not fs:
            raise UserError("没有选文件（或电脑上不能弹出选择窗口，请把文件夹拖进终端，或用 --files 路径）")
        return fs, "手动选的 " + str(len(fs)) + " 个文件", fs[0].parent / OUT_DIR_NAME
    if a.pick or not c["root"] or not Path(c["root"]).exists():
        p = pick_dir("选择对比结果所在的文件夹（例如 PolicySchedule_Compare\\Different）")
        if not p:
            raise UserError("还没有设置对比结果所在的文件夹。请把文件夹拖进终端，或运行 start --files <路径>")
        c["root"] = p
        save_cfg(c)
    runs = run_folders(c["root"])
    if not runs:
        raise UserError("文件夹里没有找到 *after_ignore*.html：" + c["root"] + "（换文件夹用 start --pick）")
    n = max(1, a.latest or 1)
    use = runs[:n]
    fs = sorted(f for _, x in use for f in x)
    names = [p.name for p, _ in use]
    others = ["  " + p.name + "（" + str(len(x)) + " 个文件）" for p, x in runs[n:n + 5]]
    note = "最新 " + str(n) + " 次运行：" + "、".join(names) + (("\n其他可选：\n" + "\n".join(others)) if others else "")
    outdir = Path(c["root"]) / OUT_DIR_NAME / (names[0] if n == 1 else names[0] + "_等" + str(n) + "次")
    return fs, note, outdir


# ------------------------------------------------------------------ 读取对比页（Python difflib.HtmlDiff 格式）
class _DiffHTML(HTMLParser):
    """把并排对比表读成行：[(左行号, 左片段, 右行号, 右片段)]，片段是 [(文字, 标记)]，标记为 add/chg/sub/None。"""
    MARKS = {"diff_add": "add", "diff_chg": "chg", "diff_sub": "sub"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rows, self.tables, self.anchor = [], 0, None
        self.in_t = self.skip_t = False
        self.tr = None
        self.td = None
        self.marks = []

    def handle_starttag(self, tag, at):
        a = dict(at)
        if tag == "table":
            self.in_t = True
            self.skip_t = "summary" in a or "diff" not in (a.get("class") or "").split()
            self.tables += 0 if self.skip_t else 1
        elif not self.in_t or self.skip_t:
            return
        elif tag == "tr":
            self.tr = []
        elif tag == "td" and self.tr is not None:
            self.td = {"cls": a.get("class") or "", "segs": []}
            m = re.match(r"(?:from|to)(\d+)_\d+$", a.get("id") or "")
            if m and self.anchor is None:
                self.anchor = m.group(1)
            self.marks = []
        elif tag == "span" and self.td is not None:
            self.marks.append(self.MARKS.get((a.get("class") or "").strip()))
        elif tag == "br" and self.td is not None:
            self.td["segs"].append(("\n", self.marks[-1] if self.marks else None))

    def handle_endtag(self, tag):
        if tag == "table":
            self.in_t = self.skip_t = False
        elif not self.in_t or self.skip_t:
            return
        elif tag == "span" and self.marks:
            self.marks.pop()
        elif tag == "td" and self.td is not None and self.tr is not None:
            self.tr.append(self.td)
            self.td = None
        elif tag == "tr" and self.tr is not None:
            self._row(self.tr)
            self.tr = None

    def handle_data(self, d):
        if self.td is not None and d:
            m = next((x for x in reversed(self.marks) if x), None)
            self.td["segs"].append((d.replace("\xa0", " "), m))

    def _row(self, tds):
        heads = [i for i, t in enumerate(tds) if "diff_header" in t["cls"]]
        if len(heads) < 2:
            return
        side = []
        for i in heads[:2]:
            no = "".join(s for s, _ in tds[i]["segs"]).strip()
            txt = tds[i + 1]["segs"] if i + 1 < len(tds) else []
            side.append((no, txt))
        (ln, lt), (rn, rt) = side
        # 换行续接（行号显示为 >）：接到上一行
        if self.rows and (ln == ">" or rn == ">"):
            p = self.rows[-1]
            if ln == ">":
                p[1].extend([(" ", None)] + lt)
            if rn == ">":
                p[3].extend([(" ", None)] + rt)
            return
        self.rows.append([int(ln) if ln.isdigit() else None, list(lt), int(rn) if rn.isdigit() else None, list(rt)])


def parse_diff_html(path):
    raw = Path(path).read_bytes()
    txt = None
    for enc in ("utf-8-sig", "gb18030", "latin-1"):
        try:
            txt = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    p = _DiffHTML()
    p.feed(txt)
    p.close()
    if not p.tables:
        raise UserError("不是 difflib 对比页（没有找到 class=diff 的表格）：" + Path(path).name)
    return p.rows, p.anchor


def seg_text(segs):
    return "".join(s for s, _ in segs)


def seg_marked(segs):
    return any(m for _, m in segs)


CASE_PAT = re.compile(r"case[ _-]?(\d+)", re.I)


def case_of(path):
    m = CASE_PAT.search(Path(path).name)
    return int(m.group(1)) if m else None


def pdf_stem(path):
    """对比页文件名去掉 after_ignore 之类的后缀，得到对应 PDF 的文件名。"""
    s = Path(path).stem
    s = re.sub(r"[ _\-]*\(?\s*diff(erent|erence)?[ _]*after[ _]*ignore\s*\)?$", "", s, flags=re.I)
    s = re.sub(r"[ _\-]*\(?\s*after[ _]*ignore\s*\)?$", "", s, flags=re.I)
    return s.strip(" _-")


# ------------------------------------------------------------------ 噪音识别（只替换那一个词，不删整行）
_MON = r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|June?|July?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)"
_Y, _M, _D = r"(?:19|20)\d{2}", r"(?:0?[1-9]|1[0-2])", r"(?:0?[1-9]|[12]\d|3[01])"
_S = r"(?:[./\-]|\s{1,3})"
_L, _R = r"(?<![\d,.])", r"(?![\d,]|\.\d)"          # 左右不能紧挨数字、逗号、小数点：金额不会被当成日期
DATE_RES = [re.compile(x, re.I) for x in (
    _L + _Y + _S + _M + _S + _D + _R,                        # 2026 11 06 / 2026-11-06 / 2026/11/06
    _L + _D + _S + _M + _S + _Y + _R,                        # 06/11/2026 / 06 11 2026
    _L + _D + r"[\s\-]{0,2}" + _MON + r"\.?[\s\-,]{1,3}" + _Y + _R,   # 06 Nov 2026 / 06-Nov-2026
    r"(?<![A-Za-z])" + _MON + r"\.?\s{1,2}" + _D + r",?\s{1,2}" + _Y + _R,  # November 6, 2026
    _Y + r"\s*年\s*" + _M + r"\s*月\s*" + _D + r"\s*日",       # 2026年11月6日
    r"(?<!\d)(?:19|20)\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])(?:[01]\d|2[0-3])[0-5]\d[0-5]\d(?!\d)",  # 20261020195841
    r"(?<![\d:])(?:[01]?\d|2[0-3]):[0-5]\d(?::[0-5]\d)?(?![\d:])",  # 19:58:41（打印时间）
)]
NAME_LABEL = re.compile(
    r"(?:Name\s+of\s+(?:the\s+)?(?:Life\s+)?(?:Insured|Policy\s*Owner|Policyholder|Assured|Beneficiary|Proposer)|Life\s+Insured|Insured(?:\s+Person)?|"
    r"Policy\s*Owner|Policyholder|Proposer|Applicant|Assured|Beneficiary|Payor|Payer|(?<![A-Za-z]\s)(?<![A-Za-z])Name|Dear\s+(?:Mr|Mrs|Ms|Miss|Dr)\.?)"
    r"\s*[:：]?\s{0,3}([A-Z][A-Za-z'’.\-]*(?:,?\s[A-Z][A-Za-z'’.\-]*){1,5})")
NAME_LABEL_ZH = re.compile(r"(?:姓名|被保人|受保人|投保人|保单持有人|保單持有人|持有人)\s*[:：]?\s*([一-鿿]{2,4})")
NAME_STOP = {"age", "sex", "male", "female", "plan", "policy", "benefit", "date", "no", "number", "not", "applicable", "same", "as", "above",
             "insured", "owner", "schedule", "hkd", "usd", "rmb", "mop", "the", "of", "and", "issue", "effective", "premium", "currency", "class",
             "occupation", "relationship", "self", "spouse", "child", "smoker", "non", "standard", "address", "id", "hkid", "passport", "tel", "phone"}
POLNO = re.compile(r"(?:Policy|Certificate|Contract)\s*(?:No\.?|Number|#)\s*[:：]?\s*([A-Z0-9][A-Z0-9\-]{5,})|保[单單]號?[号碼码]+\s*[:：]?\s*([A-Z0-9][A-Z0-9\-]{5,})", re.I)
PH = {"dt": "⟨日期⟩", "nm": "⟨姓名⟩", "pn": "⟨保单号⟩"}
WHY = {"sh": "位置偏移（PDF 复核）", "mv": "位置变化", "dt": "仅日期不同", "nm": "仅姓名不同", "pn": "仅保单号不同", "ws": "仅空格/断行不同", "rule": "按过滤规则"}


def global_names():
    try:
        return [x.strip() for x in NAMES_F.read_text(encoding="utf-8-sig").splitlines() if x.strip() and not x.startswith("#")]
    except OSError:
        return []


def names_in(texts):
    """只认标签后面的名字（同一份文件内）。"""
    found = set()
    for t in texts:
        for m in NAME_LABEL.finditer(t):
            toks = re.split(r",?\s", m.group(1).strip())
            keep = []
            for k in toks:
                if k.lower().strip(".") in NAME_STOP:
                    break
                keep.append(k)
            if 2 <= len(keep) <= 5 and not any(ch.isdigit() for ch in "".join(keep)):
                found.add(" ".join(keep))
        for m in NAME_LABEL_ZH.finditer(t):
            found.add(m.group(1))
    return found


def polnos_in(texts):
    return {g for t in texts for m in POLNO.finditer(t) for g in m.groups() if g}


def mask(text, names, polnos):
    """返回 (替换后的文字, 用到的替换种类)。"""
    kinds = set()
    s = text
    for n in sorted(names, key=len, reverse=True):
        pat = r"(?<![A-Za-z])" + r",?\s+".join(re.escape(p) for p in n.split()) + r"(?![A-Za-z])"
        s, k = re.subn(pat, PH["nm"], s, flags=re.I)
        if k:
            kinds.add("nm")
    for p in polnos:
        s, k = re.subn(r"(?<![A-Za-z0-9])" + re.escape(p) + r"(?![A-Za-z0-9])", PH["pn"], s)
        if k:
            kinds.add("pn")
    for r in DATE_RES:
        s, k = r.subn(PH["dt"], s)
        if k:
            kinds.add("dt")
    return s, kinds


def norm(s):
    return re.sub(r"\s+", " ", s).strip()


def nows(s):
    return re.sub(r"\s+", "", s)


def word_diff(a, b):
    """词级对比，返回 (旧 html, 新 html)，变化部分用 <del>/<ins>。"""
    ta, tb = re.split(r"(\s+)", a), re.split(r"(\s+)", b)
    sm = difflib.SequenceMatcher(None, ta, tb, autojunk=False)
    oa, ob = [], []
    e = lambda xs: html.escape("".join(xs))
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == "equal":
            oa.append(e(ta[i1:i2]))
            ob.append(e(tb[j1:j2]))
        else:
            if i2 > i1:
                oa.append("<del>" + e(ta[i1:i2]) + "</del>")
            if j2 > j1:
                ob.append("<ins>" + e(tb[j1:j2]) + "</ins>")
    ph = lambda s: re.sub("⟨(日期|姓名|保单号)⟩", r'<span class="mask">\1</span>', s)
    return ph("".join(oa)), ph("".join(ob))


# ------------------------------------------------------------------ 归类：版本号、格式、字段值、内容
VER_RE = re.compile(r"(?<![A-Za-z0-9])V\d{6}[A-Z](?![A-Za-z0-9])")      # 页脚版本号，例如 LBE EWP2 V082024H
HEAD_RE = re.compile(r"^\s*(\d{1,2}(?:\.\d{1,2})*)\.?\s+([A-Z][A-Za-z ,&/()'\-]{2,70}?)\s*(?:\.{3,}.*)?$")
CUR = [(r"HK\$", "HKD"), (r"US\$", "USD"), (r"RMB¥|¥", "RMB"), (r"\$", "")]
CAT_NAME = {"ver": "版本号不同", "fmt": "格式不同", "field": "字段值不同", "content": "内容不同", "add": "新版新增", "del": "新版缺少"}


def canon(s):
    for a, b in CUR:
        s = re.sub(a, b, s)
    return re.sub(r"[^0-9A-Za-z一-鿿]", "", s).lower()


def changed_words(a, b):
    ta, tb = a.split(), b.split()
    sm = difflib.SequenceMatcher(None, ta, tb, autojunk=False)
    rem, add = [], []
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op != "equal":
            rem += ta[i1:i2]
            add += tb[j1:j2]
    return " ".join(rem), " ".join(add)


def field_label(mo, mn):
    """同一字段、值不同：共同的开头（标签）有字母，变化的部分两边都含数字。"""
    ta, tb = mo.split(), mn.split()
    k = 0
    while k < min(len(ta), len(tb)) and ta[k] == tb[k]:
        k += 1
    lab = [w for w in ta[:k] if not w.startswith("⟨")]
    ra, rb = " ".join(ta[k:]), " ".join(tb[k:])
    if lab and re.search(r"[A-Za-z一-鿿]", " ".join(lab)) and re.search(r"\d", ra) and re.search(r"\d", rb):
        return " ".join(lab).rstrip(":：")
    return None


def in_pdf(s, ft):
    """这段文字在整份 PDF 里（忽略分页、空格、换行、日期）能不能找到。太短的不判断。"""
    if not ft:
        return None
    a = nows(s).lower()
    if len(a) < 12:
        return None
    return a in ft[0] or nows(_mask_dates(s)).lower() in ft[1]


def _mask_dates(s):
    for r in DATE_RES:
        s = r.sub(PH["dt"], s)
    return s


# ------------------------------------------------------------------ 单个文件：找出真变化
def _near(T, i, step, n=3):
    """第 i 行上面（step=-1）或下面（step=1）最近的 n 行非空文字，截图时用来确认位置。"""
    res, k = [], i + step
    while 0 <= k < len(T) and len(res) < n:
        if T[k]:
            res.append(T[k][:120])
        k += step
    return res


def analyze_file(path, run, mem, c, ft_old=None, ft_new=None, parsed=None, al=None):
    rows, anchor = parsed or parse_diff_html(path)
    case = case_of(path)
    allt = [seg_text(r[1]) for r in rows] + [seg_text(r[3]) for r in rows]
    names = names_in(allt) | set(global_names())
    polnos = polnos_in(allt) if c.get("mask_policy_no") else set()
    restore, ignore = set(mem.get("restore", [])), set(mem.get("ignore", []))
    LT, RT = [norm(seg_text(r[1])) for r in rows], [norm(seg_text(r[3])) for r in rows]
    items, prev_r, prev_l, head = [], "", "", ""   # prev_r / prev_l：两边各自的上一行，用来给“缺少的内容”定位；head：所在条款标题
    for i, (ln, lt, rn, rt) in enumerate(rows):
        lx, rx = seg_text(lt), seg_text(rt)
        m = HEAD_RE.match(rx) or HEAD_RE.match(lx)
        if m:
            head = m.group(1) + ". " + m.group(2).strip()
        lm, rm = seg_marked(lt), seg_marked(rt)
        if lm or rm:
            kind = "chg" if lx.strip() and rx.strip() else "del" if lx.strip() else "add" if rx.strip() else None
            if kind:
                items.append({"i": i, "kind": kind, "l": ln, "r": rn, "old": lx if kind != "add" else "", "new": rx if kind != "del" else "",
                              "ctx": prev_r, "ctxo": prev_l, "head": head, "pos": round(i / max(1, len(rows)), 4),
                              "cx": {"bo": _near(LT, i, -1), "ao": _near(LT, i, 1), "bn": _near(RT, i, -1), "an": _near(RT, i, 1)}})
        if rx.strip() and not rm:
            prev_r = rx
        if lx.strip() and not lm:
            prev_l = lx
    done = {}
    # 1) 连续几行合起来只差空格/断行
    blk = []
    for it in items + [None]:
        if blk and (it is None or it["i"] != blk[-1]["i"] + 1):
            if len(blk) > 1 and nows("".join(x["old"] for x in blk)) == nows("".join(x["new"] for x in blk)):
                for x in blk:
                    done[x["i"]] = ("ws", "第 " + str(blk[0]["i"] + 1) + "–" + str(blk[-1]["i"] + 1) + " 行合起来内容相同，只是断行不同")
            blk = []
        if it is not None:
            blk.append(it)
    # 2) 位置变化（对比页内）：旧版删掉的内容在新版另一处出现
    mk = lambda s: nows(mask(s, names, polnos)[0])
    dels = [x for x in items if x["kind"] == "del" and x["i"] not in done]
    adds = [x for x in items if x["kind"] == "add" and x["i"] not in done]
    pool_new = "".join(mk(x["new"]) for x in adds)
    pool_old = "".join(mk(x["old"]) for x in dels)
    for x, pool, side in [(x, pool_new, "old") for x in dels] + [(x, pool_old, "new") for x in adds]:
        k = mk(x[side])
        if len(k) >= 6 and k in pool:
            where = "旧版第 " + str(x["l"]) + " 行" if side == "old" else "新版第 " + str(x["r"]) + " 行"
            done[x["i"]] = ("mv", where + "的内容在" + ("新版" if side == "old" else "旧版") + "另一处出现")
    # 2b) 短文字（编号“13”“(3)”之类）：同一文件里一处删掉、另一处多出同样的文字，也是挪了位置
    short = lambda s: 0 < len(nows(s)) < 6
    pool = {}
    for x in items:
        if x["i"] not in done and x["kind"] == "add" and short(x["new"]):
            pool.setdefault(nows(x["new"]).lower(), []).append(x)
    for x in items:
        if x["i"] in done or x["kind"] != "del" or not short(x["old"]) or not pool.get(nows(x["old"]).lower()):
            continue
        y = pool[nows(x["old"]).lower()].pop(0)
        done[x["i"]] = ("mv", "旧版第 " + str(x["l"]) + " 行的“" + nows(x["old"]) + "”在新版第 " + str(y["r"]) + " 行出现（编号等短文字挪了位置）")
        done[y["i"]] = ("mv", "新版第 " + str(y["r"]) + " 行的“" + nows(y["new"]) + "”在旧版第 " + str(x["l"]) + " 行出现（编号等短文字挪了位置）")
    # 3) 到两份完整 PDF 里复核：对比脚本按位置一行一行比，内容挪了位置（分页、空白页、整段后移）、换了断行也会被标出来。
    #    有对齐结果时：把这处差异放回两份 PDF，看它落在“内容相同”的地方，还是 PDF 里真正的一处变化；落在同一处变化上的几行算一处。
    #    对不上的（PDF 里找不到这段文字），再用“这段文字在对方 PDF 里能不能找到”判断。
    for x in items:
        if x["i"] in done:
            continue
        if x["kind"] == "chg" and (nows(x["old"]) == nows(x["new"]) or norm(mask(x["old"], names, polnos)[0]) == norm(mask(x["new"], names, polnos)[0])):
            continue   # 只差空格/日期/姓名的，交给下一步标原因
        v = pdf_verdict(al, x) if al else None
        if v and v[0] == "eq":
            done[x["i"]] = ("sh", v[1])
            continue
        if v:
            us = [al["units"][k] for k in v[1]]
            x["u"], x["us"] = [al["key"], v[1][0]], v[1]
            side = lambda f: " … ".join(norm(u["pre"] + " " + u[f] + " " + u["post"]) for u in us if u[f] or u["pre"] or u["post"])
            x.update(old=side("to"), new=side("tn"))
            ko = "add" if not x["old"] else "del" if not x["new"] else "chg"   # 一行里只多了几个词的，两边都有文字，算“内容不同”
            x["kind"] = ko
            x["pdfv"] = True
            continue
        o_in_new = in_pdf(x["old"], ft_new) if x["old"].strip() else None
        n_in_old = in_pdf(x["new"], ft_old) if x["new"].strip() else None
        if x["kind"] == "chg":
            if o_in_new and n_in_old:
                done[x["i"]] = ("sh", "两段文字在对方 PDF 里都能找到，只是位置不同")
            elif o_in_new:      # 旧版这段新版里还在：真正的变化是新版多了这段（旧版截图框在这行下面）
                x["cx"]["bo"] = [norm(x["old"])[:120]] + x["cx"]["bo"][:2]
                x.update(kind="add", old="", ctxo=x["old"])
            elif n_in_old:      # 新版这段旧版里本来就有：真正的变化是旧版这段没了
                x["cx"]["bn"] = [norm(x["new"])[:120]] + x["cx"]["bn"][:2]
                x.update(kind="del", new="", ctx=x["new"])
        elif x["kind"] == "del" and o_in_new:
            done[x["i"]] = ("sh", "这段文字在新版 PDF 里能找到，只是位置不同")
        elif x["kind"] == "add" and n_in_old:
            done[x["i"]] = ("sh", "这段文字在旧版 PDF 里能找到，只是位置不同")
    # 4) 逐行：只差日期/姓名/保单号/空格 → 过滤；其余归类。对应到 PDF 里同一处变化的几行，只算一个
    found, filtered, seen_u = {}, [], {}
    for x in items:
        mo, ko = mask(x["old"], names, polnos)
        mn, kn = mask(x["new"], names, polnos)
        mo, mn = norm(mo), norm(mn)
        key = x["kind"] + "|" + mo + "→" + mn
        fid = h8(key)
        why = done.get(x["i"])
        rec = {"case": case, "file": Path(path).name, "run": run, "l": x["l"], "r": x["r"], "old": x["old"].strip(), "new": x["new"].strip(),
               "ctx": x["ctx"].strip(), "ctxo": x["ctxo"].strip(), "head": x["head"], "fid": fid, "kind": x["kind"], "pos": x["pos"],
               "u": x.get("u"), "pdfv": bool(x.get("pdfv"))}
        uks = [(x["u"][0], k) for k in x.get("us") or [x["u"][1]]] if x.get("u") else []     # 这一行对应的 PDF 变化
        uk = next((k for k in uks if k in seen_u), None)
        if not why and uk:
            t = seen_u[uk]
            if t[0] == "f":
                filtered.append(dict(rec, why=t[1][0], detail=t[1][1] + "（和上一行是 PDF 里同一处，一起过滤）"))
            else:
                found[t[1]]["count"] += 1
            continue
        if not why and x["kind"] == "chg":
            if nows(x["old"]) == nows(x["new"]):
                why = ("ws", "只差空格")
            elif mo == mn:
                ks = (ko | kn)
                k1 = "dt" if ks == {"dt"} else "nm" if ks == {"nm"} else "pn" if ks == {"pn"} else "dt" if "dt" in ks else "nm"
                why = (k1, "替换" + "、".join(WHY[k][1:3] for k in sorted(ks)) + "后内容相同")
        if not why and fid in ignore:
            why = ("rule", "之前标为“以后也过滤”")
        if why and fid in restore:
            why = None
        if why:
            filtered.append(dict(rec, why=why[0], detail=why[1]))
            for k in uks:
                seen_u[k] = ("f", why)
            continue
        rec["cx"] = x["cx"]
        cat, gkey, extra = x["kind"] if x["kind"] != "chg" else "content", key, {}
        if x["kind"] == "chg":
            vo, vn = VER_RE.sub("⟨版本号⟩", mo), VER_RE.sub("⟨版本号⟩", mn)
            lab = field_label(mo, mn)
            if VER_RE.search(mo) and vo == vn:
                code = norm(VER_RE.split(mo)[0])[-30:].strip(" -:")
                cat, gkey, extra = "ver", "ver", {"pair": [code, " ".join(VER_RE.findall(mo)), " ".join(VER_RE.findall(mn))]}
            elif canon(mo) == canon(mn):
                a, b = changed_words(mo, mn)
                cat, gkey = "fmt", "fmt|" + a + "→" + b
            elif lab:
                cat, gkey = "field", "field|" + lab
        for k in uks:
            seen_u[k] = ("k", gkey)
        if gkey in found:
            found[gkey]["count"] += 1
            found[gkey]["variants"].setdefault(mo + "→" + mn, [mo, mn])
            continue
        ho, hn = word_diff(mo, mn)
        found[gkey] = dict(rec, key=gkey, kind=x["kind"], cat=cat, mold=mo, mnew=mn, hold=ho, hnew=hn, count=1,
                           variants={mo + "→" + mn: [mo, mn]}, **extra)
    stat = {"file": Path(path).name, "path": str(path), "case": case, "run": run, "pdf_stem": pdf_stem(path),
            "raw": len(items), "kept": sum(v["count"] for v in found.values()), "names": len(names), "rows": len(rows),
            "anchor": anchor, "pdf_checked": bool(al or (ft_old and ft_new)), "pdf_aligned": bool(al),
            "pdf_units": sum(1 for x in items if x.get("u"))}
    return list(found.values()), filtered, stat


# ------------------------------------------------------------------ 所有文件：归并成 Difference
def analyze_all(files, root, mem, c, pdfs=None):
    """pdfs = {"old": 旧版索引, "new": 新版索引}；给了就到 PDF 里复核位置偏移。"""
    groups, filtered, stats, errors = {}, [], [], []
    for f in files:
        f = Path(f)
        try:
            rel = f.relative_to(root)
            run = rel.parts[0] if len(rel.parts) > 1 else Path(root).name
        except (ValueError, TypeError):
            run = f.parent.name
        ft_old = ft_new = al = None
        try:
            parsed = parse_diff_html(f)
        except UserError as e:
            errors.append(str(e))
            continue
        except Exception as e:  # 单个文件坏了不影响其他文件
            errors.append(f.name + "：读取失败（" + type(e).__name__ + ": " + str(e)[:120] + "）")
            continue
        pair = {}
        if pdfs:
            st0 = {"pdf_stem": pdf_stem(f), "case": case_of(f)}
            for side in ("old", "new"):
                pair[side] = pair_pdf(st0, pdfs.get(side) or {}, _marked_lines(parsed[0], side))
            po, pn = pair["old"][0], pair["new"][0]
            fo, fn = pdf_fulltext(po), pdf_fulltext(pn)
            same = bool(po and pn and (po.resolve() == pn.resolve() or (fo and fo == fn)))
            ft_old, ft_new = (None, None) if same else (fo, fn)
            al = align(po, pn) if (po and pn and not same) else None
        try:
            found, filt, st = analyze_file(f, run, mem, c, ft_old, ft_new, parsed, al)
        except Exception as e:  # 单个文件坏了不影响其他文件
            errors.append(f.name + "：读取失败（" + type(e).__name__ + ": " + str(e)[:120] + "）")
            continue
        if pdfs:
            low = [n for side, n in (("old", "旧版"), ("new", "新版")) if pair[side][0] and pair[side][1] is not None and pair[side][2] >= 5 and pair[side][1] < 0.3]
            st.update(po=str(po or ""), pn=str(pn or ""), fit_old=pair["old"][1], fit_new=pair["new"][1], same_pdf=same,
                      pdf_warn=("旧版和新版配到的是同一份 PDF" if same else "、".join(low) + " PDF 和对比页里这一边的文字大多对不上，可能配错了文件" if low else ""))
        stats.append(st)
        filtered += filt
        for x in found:
            g = groups.setdefault(x["key"], {"id": h8(x["key"]), "key": x["key"], "kind": x["kind"], "cat": x["cat"], "mold": x["mold"], "mnew": x["mnew"],
                                             "hold": x["hold"], "hnew": x["hnew"], "occ": [], "variants": {}, "pairs": {}, "heads": {}})
            g["occ"].append({k: x.get(k) for k in ("case", "file", "run", "l", "r", "old", "new", "ctx", "ctxo", "head", "count", "kind", "pos", "cx", "u", "pdfv")})
            for k, v in x["variants"].items():
                g["variants"].setdefault(k, {"old": v[0], "new": v[1], "cases": []})["cases"].append(x["case"])
            if x.get("pair"):
                p = x["pair"]
                g["pairs"].setdefault(p[0] + "|" + p[1] + "|" + p[2], {"code": p[0], "old": p[1], "new": p[2], "cases": []})["cases"].append(x["case"])
            if x["head"]:
                g["heads"][x["head"]] = g["heads"].get(x["head"], 0) + 1
    diffs = []
    for g in groups.values():
        g["cases"] = sorted({o["case"] for o in g["occ"] if o["case"] is not None})
        g["hits"] = sum(o["count"] for o in g["occ"])
        g["pdfv"] = any(o.get("pdfv") for o in g["occ"])     # 在两份 PDF 里对齐确认过是真变化
        g["variants"] = sorted(g["variants"].values(), key=lambda v: -len(v["cases"]))[:30]
        g["pairs"] = list(g["pairs"].values())
        g["head"] = max(g["heads"], key=g["heads"].get) if g["heads"] else ""
        diffs.append(g)
    diffs.sort(key=lambda g: (g["cat"] != "ver", -len(g["occ"]), g["cases"][0] if g["cases"] else 10 ** 9, g["key"]))
    return diffs, filtered, stats, errors


# ------------------------------------------------------------------ 新旧 PDF：配对、全文、定位、截图（旧版、新版各一张）
RED = (0.89, 0.29, 0.28)
_FT = {}


def pdf_index(dirs):
    idx = {}
    for r in dirs or []:
        r = Path(r)
        if r.is_file() and r.suffix.lower() == ".pdf":
            idx.setdefault(r.stem.lower(), r)
            continue
        if not r.exists():
            continue
        for p in r.rglob("*.pdf"):
            if OUT_DIR_NAME not in p.parts:
                idx.setdefault(p.stem.lower(), p)
    return idx


def _skey(s):
    """去掉 Case 前面的前缀（例如新版文件名多了 Base2_）。"""
    s = s.lower()
    m = re.search(r"case[ _-]?\d+", s)
    return s[m.start():] if m else s


def find_pdf(stat, idx):
    if not idx:
        return None
    s = _skey(stat.get("pdf_stem") or "")
    for k, p in idx.items():
        if _skey(k) == s:
            return p
    cand = [k for k in idx if s and (_skey(k).startswith(s) or s.startswith(_skey(k)))]
    if not cand and stat.get("case") is not None:
        cand = [k for k in idx if CASE_PAT.search(k) and int(CASE_PAT.search(k).group(1)) == stat["case"]]
    if not cand:
        return None
    # 同一个 Case 有几种文档时，按文档代码（如 PolS-M-LPOLSCD-CovE）最像的那个
    return idx[max(cand, key=lambda k: difflib.SequenceMatcher(None, re.sub(r"\d+", "", _skey(k)), re.sub(r"\d+", "", s)).ratio())]


def _marked_lines(rows, side):
    """对比页里这一边被标出来的较长的行（只在这一边有），用来确认 PDF 配对对不对。"""
    k = 1 if side == "old" else 3
    return [norm(seg_text(r[k])) for r in rows if seg_marked(r[k]) and len(nows(seg_text(r[k]))) >= 15]


def _fit(lines, ft):
    if not ft or not lines:
        return None
    return sum(1 for s in lines if nows(s).lower() in ft[0] or nows(_mask_dates(s)).lower() in ft[1]) / len(lines)


def pair_pdf(st, idx, lines):
    """先按文件名找同一个 Case 的 PDF，再看对比页里这一边的文字有几成能在 PDF 里找到，选最吻合的。
    新版文件名里的保单号、日期常和旧版不同，只看文件名容易配到旧版的副本。返回 (PDF, 吻合度, 用来比的行数)。"""
    first = find_pdf(st, idx) if idx else None
    cand = {first} if first else set()
    if idx and st.get("case") is not None:
        for k, p in idx.items():
            m = CASE_PAT.search(_skey(k))
            if m and int(m.group(1)) == st["case"]:
                cand.add(p)
    if not cand:
        return None, None, 0
    sample = lines[::max(1, len(lines) // 30)][:30]
    scored = [((_fit(sample, pdf_fulltext(p)) or 0), p == first, p) for p in cand]
    best = max(scored, key=lambda x: (x[0], x[1]))
    return best[2], (best[0] if sample else None), len(sample)


def pdf_fulltext(pdf):
    """整份 PDF 的文字连成一串（去掉空格换行、转小写），另存一份把日期替换掉的。"""
    if not pdf:
        return None
    if pdf in _FT:
        return _FT[pdf]
    try:
        import fitz
        doc = fitz.open(str(pdf))
        t = "".join(doc[i].get_text("text") for i in range(doc.page_count))
        doc.close()
    except Exception:
        _FT[pdf] = None
        return None
    _FT[pdf] = (nows(t).lower(), nows(_mask_dates(t)).lower())
    return _FT[pdf]


def _pdf_lines(page):
    """PDF 一页里的每一行：(文字, 位置, 单词列表[(词, 位置)])。用单词坐标拼行，不受空格、字体拆分影响；
    同一高度上分开的几段（表格的几格）合成一行，和对比脚本读出来的行一致。坐标是未旋转页面的坐标。"""
    import fitz
    segs = {}
    for w in page.get_text("words"):
        segs.setdefault((w[5], w[6]), []).append((w[0], w[4], fitz.Rect(w[:4])))
    rows = []
    for ws in sorted(segs.values(), key=lambda ws: ((ws[0][2].y0 + ws[0][2].y1) / 2, ws[0][0])):
        c = (ws[0][2].y0 + ws[0][2].y1) / 2
        if rows and abs(c - rows[-1][0]) < 2.0 and not any(abs(x[2].x0 - y[2].x0) < 1 for x in ws for y in rows[-1][1]):
            rows[-1][1].extend(ws)
        else:
            rows.append([c, list(ws)])
    res = []
    for _, ws in rows:
        ws.sort(key=lambda x: x[0])
        r = fitz.Rect(ws[0][2])
        for x in ws[1:]:
            r |= x[2]
        res.append((" ".join(x[1] for x in ws), r, [(x[1], x[2]) for x in ws]))
    return res


_DL = {}


def _doc_lines(pdf, doc=None):
    """整份 PDF 按阅读顺序的所有行：(文字, 去空格小写, 页码, 位置, 单词列表)。"""
    k = str(pdf)
    if k not in _DL:
        import fitz
        d = doc or fitz.open(k)
        try:
            _DL[k] = [(t, nows(t).lower(), pno, r, ws) for pno in range(d.page_count) for t, r, ws in _pdf_lines(d[pno])]
        finally:
            if doc is None:
                d.close()
    return _DL[k]


def _sim(a, b):
    """a（要找的文字，已去空格小写）和 PDF 里一行 b 有多像。"""
    if not a or not b:
        return 0
    if a in b:
        return 1.0 if len(a) >= 4 or len(b) <= len(a) + 2 else 0.5   # “13”这种短文字，整行差不多就是它才算对上，不算“16133912”
    if b in a and len(b) >= 8:
        return 0.6 + 0.4 * len(b) / len(a)
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    return sm.ratio() if sm.real_quick_ratio() > 0.5 and sm.quick_ratio() > 0.5 else 0


def _grams(s):
    return {s[i:i + 4] for i in range(max(1, len(s) - 3))}


_PK, _GR = {}, {}


def _cands(L, t):
    """整份 PDF 里所有可能是 t 的行（一行或相邻两行）：[(行号, 像的程度, 占几行)]。先找包含关系，找不到再找相近的（4 字片段重合多的）。"""
    res = []
    n = len(L)
    if id(L) not in _PK:
        _PK[id(L)] = [L[j][1] + L[j + 1][1] if j + 1 < n and L[j + 1][2] == L[j][2] else "" for j in range(n)]
    pk = _PK[id(L)]
    for j in range(n):
        b = L[j][1]
        if t in b:
            res.append((j, _sim(t, b), 1))
        elif len(b) >= 8 and len(b) * 2 >= len(t) and b in t:
            res.append((j, _sim(t, b), 1))
        elif len(t) >= 8 and t in pk[j]:
            res.append((j, 1.0, 2))
    if res or len(t) < 8:
        return res
    if id(L) not in _GR:
        _GR[id(L)] = [_grams(x[1]) for x in L]
    gr, g = _GR[id(L)], _grams(t)
    for j in range(n):
        b = L[j][1]
        if 0.6 * len(t) <= len(b) <= 1.7 * len(t) and len(g & gr[j]) >= 0.5 * len(g):
            s = _sim(t, b)
            if s >= 0.6:
                res.append((j, s, 1))
    return res


def _ctx(L, jb, ja, bef, aft):
    """上下文对得上的程度（0~1）：bef 应该在第 jb 行上面（近的在前），aft 在第 ja 行下面。没有上下文返回 None。"""
    ss = []
    for lst, k, step in ((bef, jb, -1), (aft, ja, 1)):
        for t in (lst or [])[:3]:
            a = nows(t).lower()
            best, bk = 0, None
            for m in range(1, 5):
                q = k + step * m
                if 0 <= q < len(L):
                    s = _sim(a, L[q][1])
                    if s > best:
                        best, bk = s, q
            ss.append(best)
            if bk is not None and best >= 0.6:
                k = bk
    return sum(ss) / len(ss) if ss else None


def locate(L, needle, bef, aft, hint):
    """在整份 PDF 的行里找 needle：先列出所有可能的位置，再用它上下几行逐个核对，选上下文最吻合的。
    短文字、重复出现的文字只靠自己会对到别处去。返回 (分数, 行号, 占几行)。hint 是它在对比页里的大致位置（0~1）。"""
    t = nows(needle or "").lower()
    best = (0, None, 1)
    if not t:
        return best
    n = len(L)
    for j, s1, span in _cands(L, t):
        if s1 < 0.5:
            continue
        c = _ctx(L, j, j + span - 1, bef, aft)
        if c is None:
            s = s1 if len(t) >= 8 else s1 * 0.7
        else:
            s = 0.55 * s1 + 0.45 * c if len(t) >= 8 else 0.35 * s1 + 0.65 * c
        s -= 0.15 * abs(j / max(1, n) - hint)   # 同样像时，选离对比页里位置近的
        if s > best[0]:
            best = (s, j, span)
    return best


# ---- 新旧两份 PDF 整体对齐：先按行对齐，没对上的段落再按单词对齐。只是换行、分页、挪位置的不算变化；
#      真正的变化（变化单元）记下两边各自的单词和位置，截图时两边截的就是同一处。
_AL = {}
GAP = 6          # 两处变化之间相同的词不超过这么多，算同一处变化
CTXW = 8         # 变化前后各带几个相同的词，方便看出在哪


def _lkey(t):
    return nows(_mask_dates(t)).lower()


def _wkey(w):
    return w.lower()


def _anchor(W, a1, L, i1):
    """这一边少了内容时，标在哪：变化前一个词的后面；前面没有词就标在后一个词前面；整段都没有就用上一行 / 下一行。返回 ((行号, 第几个词), 是否标在它后面)。"""
    if a1 > 0:
        return W[a1 - 1], True
    if a1 < len(W):
        return W[a1], False
    if 0 < i1 <= len(L) and L[i1 - 1][4]:
        return (i1 - 1, len(L[i1 - 1][4]) - 1), True
    if i1 < len(L) and L[i1][4]:
        return (i1, 0), False
    return None, True


def align(po, pn):
    """返回对齐结果（同一对 PDF 只算一次），打不开返回 None。"""
    key = str(po) + "|" + str(pn)
    if key in _AL:
        return _AL[key]
    try:
        Lo, Ln = _doc_lines(po), _doc_lines(pn)
    except Exception:
        _AL[key] = None
        return None
    eo, en = [True] * len(Lo), [True] * len(Ln)      # 这一行没有任何变化的词
    uo, un, units = {}, {}, []
    sm = difflib.SequenceMatcher(None, [_lkey(x[0]) for x in Lo], [_lkey(x[0]) for x in Ln], autojunk=False)
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == "equal":
            continue
        WO = [(i, k) for i in range(i1, i2) for k in range(len(Lo[i][4]))]
        WN = [(j, k) for j in range(j1, j2) for k in range(len(Ln[j][4]))]
        ka = [_wkey(Lo[i][4][k][0]) for i, k in WO]
        kb = [_wkey(Ln[j][4][k][0]) for j, k in WN]
        big = len(ka) * len(kb) > 4 * 10 ** 7            # 两边差别很大的一大段：用快一些的比法，免得卡住
        ops = [o for o in difflib.SequenceMatcher(None, ka, kb, autojunk=big).get_opcodes() if o[0] != "equal"]
        cl = []
        for _, a1, a2, b1, b2 in ops:
            if cl and a1 - cl[-1][1] <= GAP and b1 - cl[-1][3] <= GAP:
                cl[-1] = [cl[-1][0], a2, cl[-1][2], b2]
            else:
                cl.append([a1, a2, b1, b2])
        for a1, a2, b1, b2 in cl:
            if nows("".join(ka[a1:a2])) == nows("".join(kb[b1:b2])):
                continue                      # 只是空格、断词不同
            ao, aftero = _anchor(WO, a1, Lo, i1)
            an, aftern = _anchor(WN, b1, Ln, j1)
            wtxt = lambda L, refs: " ".join(L[i][4][k][0] for i, k in refs)
            u = {"o": WO[a1:a2], "n": WN[b1:b2], "ao": ao, "an": an, "aftero": aftero, "aftern": aftern,
                 "lineo": not WO, "linen": not WN,                     # 这一边整行都没有（插入/删除的是整行）
                 "pre": wtxt(Lo, WO[max(0, a1 - CTXW):a1]), "post": wtxt(Lo, WO[a2:a2 + CTXW]),   # 前后相同的词（两边一样）
                 "to": wtxt(Lo, WO[a1:a2]), "tn": wtxt(Ln, WN[b1:b2])}
            ui = len(units)
            units.append(u)
            for i, _ in u["o"]:
                eo[i] = False
                uo.setdefault(i, [])
                if ui not in uo[i]:
                    uo[i].append(ui)
            for j, _ in u["n"]:
                en[j] = False
                un.setdefault(j, [])
                if ui not in un[j]:
                    un[j].append(ui)
            if not u["o"] and u["ao"]:          # 旧版这里少了内容：旧版插入点所在的行也算碰到这处变化
                uo.setdefault(u["ao"][0], []).append(ui)
            if not u["n"] and u["an"]:
                un.setdefault(u["an"][0], []).append(ui)
    _AL[key] = {"key": key, "po": str(po), "pn": str(pn), "Lo": Lo, "Ln": Ln, "eo": eo, "en": en, "uo": uo, "un": un, "units": units}
    return _AL[key]


def pdf_verdict(al, x):
    """把对比页里的一处差异放回两份 PDF 里核对。返回：
    ("eq", 说明)   两边对齐后这几行内容相同（只是位置、分页、断行不同）；
    ("unit", [序号…]) 对应到 PDF 里真正的变化（一行里可能有几处）；
    None           在 PDF 里没找到，不能判断。"""
    cx = x.get("cx") or {}
    hit, eq_sides = set(), []
    tried = 0
    for side, L, U, E, txt, bef, aft in (("old", al["Lo"], al["uo"], al["eo"], x["old"], cx.get("bo"), cx.get("ao")),
                                         ("new", al["Ln"], al["un"], al["en"], x["new"], cx.get("bn"), cx.get("an"))):
        if not txt.strip():
            continue
        tried += 1
        s, j, span = locate(L, norm(txt), bef, aft, x.get("pos", 0.5))
        if j is None or s < 0.6:
            continue
        us = list(U.get(j, [])) + (list(U.get(j + 1, [])) if span == 2 else [])
        if us:
            hit.update(us)
        elif all(E[j:j + span]):
            eq_sides.append((side, L[j][2] + 1))
    if hit:
        return ("unit", sorted(hit))
    if tried and len(eq_sides) == tried:
        where = "、".join(("旧版第 " if s == "old" else "新版第 ") + str(p) + " 页" for s, p in eq_sides)
        return ("eq", "放回两份 PDF 里对齐后，这段文字（" + where + "）在另一份里内容相同，只是位置、分页或断行不同")
    return None


CLIP_H = 600     # 截图高度（PDF 单位，A4 一页约 842）：截得多一些，方便看出在哪一段


def _render(page, boxes, png):
    """在一页上画红框（boxes 是未旋转页面的坐标），截框周围一大块（整页宽、约 3/4 页高）。
    页面旋转过的（横向表格页）要先换算到显示坐标再截，否则会截到页面外面，得到空白图。"""
    import fitz
    for b in boxes:
        page.draw_rect(b, color=RED, width=1.4)
    pr = page.rect                              # 显示坐标
    if boxes:
        u = fitz.Rect(boxes[0])
        for b in boxes[1:]:
            u |= b
        u = u * page.rotation_matrix
        u.normalize()
        h = max(CLIP_H, u.height + 60)
        y0 = max(pr.y0, min((u.y0 + u.y1) / 2 - h / 2, pr.y1 - h))
        clip = fitz.Rect(pr.x0 + 8, y0, pr.x1 - 8, min(pr.y1, y0 + h))
    else:
        clip = pr
    pix = page.get_pixmap(matrix=fitz.Matrix(2.2, 2.2) if boxes else fitz.Matrix(1.4, 1.4), clip=clip)
    Path(png).parent.mkdir(parents=True, exist_ok=True)
    pix.save(str(png))


def _word_boxes(L, refs):
    """一组单词（行号, 第几个词）→ 它们所在页和每行一个框（只框变化的词，不框整行）。跨页时取词最多的那页。"""
    import fitz
    by_page = {}
    for i, k in refs:
        by_page.setdefault(L[i][2], {}).setdefault(i, []).append(L[i][4][k][1])
    pno = max(by_page, key=lambda p: sum(len(v) for v in by_page[p]))
    boxes = []
    for i in sorted(by_page[pno]):
        r = fitz.Rect(by_page[pno][i][0])
        for x in by_page[pno][i][1:]:
            r |= x
        boxes.append(fitz.Rect(r.x0 - 2, r.y0 - 1.5, r.x1 + 2, r.y1 + 1.5))
    return pno, boxes, len(by_page) > 1


def shoot_unit(al, ui, side, png):
    """按对齐结果截一边：有变化的词就框这些词；这一边少了内容就在插入点画一个小框。两边用的是同一处变化，所以截的是同一段。"""
    import fitz
    u = al["units"][ui]
    L, refs, anc, after, whole, pdf = ((al["Lo"], u["o"], u["ao"], u["aftero"], u.get("lineo"), al["po"]) if side == "old" else
                                       (al["Ln"], u["n"], u["an"], u["aftern"], u.get("linen"), al["pn"]))
    doc = fitz.open(pdf)
    try:
        note = None
        if refs:
            pno, boxes, multi = _word_boxes(L, refs)
            if multi:
                note = "这处变化跨页，截的是第 " + str(pno + 1) + " 页那部分"
        elif anc:
            i, k = anc
            pno = L[i][2]
            if whole:      # 这一边少了整行：在上一行下面（或下一行上面）画一条框
                r = L[i][3]
                boxes = [fitz.Rect(r.x0 - 2, r.y1 + 1, max(r.x1, r.x0 + 200) + 2, r.y1 + 9) if after else fitz.Rect(r.x0 - 2, r.y0 - 9, max(r.x1, r.x0 + 200) + 2, r.y0 - 1)]
            else:          # 少了几个词：在插入点画一个小框
                r = L[i][4][k][1]
                boxes = [fitz.Rect(r.x1 + 0.5, r.y0 - 2, r.x1 + 12, r.y1 + 2) if after else fitz.Rect(r.x0 - 12, r.y0 - 2, r.x0 - 0.5, r.y1 + 2)]
        else:
            return None
        page = doc[pno]
        _render(page, boxes, png)
        return {"page": pno + 1, "exact": True, "note": note}
    finally:
        doc.close()


def shoot_side(pdf, needle, missing, png, hint, bef=None, aft=None):
    """（没有对齐结果时用）在一份 PDF 里定位并截图，旧版、新版用各自的上下文定位。
    missing=True 表示这一边少了这段：找到它上一行，在下面画框。定位不到就截估算的整页，不留空。返回 {page, exact, note}。"""
    import fitz
    doc = fitz.open(str(pdf))
    try:
        L = _doc_lines(pdf, doc)
        bef, aft = list(bef or []), list(aft or [])
        below = True
        if not missing:
            s, j, span = locate(L, norm(needle or ""), bef, aft, hint)
        elif bef:
            s, j, span = locate(L, bef[0], bef[1:], aft, hint)
        elif aft:
            (s, j, span), below = locate(L, aft[0], [], aft[1:], hint), False
        else:
            s, j, span = locate(L, needle, [], [], hint)
        page = box = None
        if j is not None and s >= 0.6:
            page = doc[L[j][2]]
            r = L[j][3] if span == 1 else L[j][3] | L[j + 1][3]
            pr = page.cropbox
            if not missing:
                box = fitz.Rect(r.x0 - 3, r.y0 - 2, r.x1 + 3, r.y1 + 2)
            elif below:
                box = fitz.Rect(pr.x0 + 30, r.y1 + 1, pr.x1 - 30, r.y1 + 14)
            else:
                box = fitz.Rect(pr.x0 + 30, r.y0 - 14, pr.x1 - 30, r.y0 - 1)
        exact = box is not None
        if not exact:
            page = doc[min(doc.page_count - 1, max(0, int(hint * doc.page_count)))]
        _render(page, [box] if exact else [], png)
        return {"page": page.number + 1, "exact": exact, "note": None if exact else "没定位到这段文字，截了估算的第 " + str(page.number + 1) + " 页整页"}
    finally:
        doc.close()


def make_shots(diffs, stats, pdfs, outdir, log):
    """每个 Difference 截旧版、新版各一张（同一处画红框）。代表用例找不到就换同组其他用例；都没有才写明去哪截。"""
    by_file = {s["file"]: s for s in stats}
    sd = outdir / ".diffsum" / "shots"
    try:
        import fitz  # noqa: F401
        has = True
    except ImportError:
        has = False
    idx = {k: (pdfs or {}).get(k) or {} for k in ("old", "new")}
    for g in diffs:
        g.update(shot_old=None, shot_new=None, shot_err=None, shot_note=None, shot_exact=None)
        order = sorted(g["occ"], key=lambda o: (o["case"] != g.get("rep"), o["case"] if o["case"] is not None else 10 ** 9))
        if g.get("rep_fixed"):
            order = order[:1]
        rep = order[0]
        st0 = by_file.get(rep["file"], {})
        where = ("Case " + str(rep["case"]) + "（对比文件 " + rep["file"] + "），旧第 " + str(rep.get("l") or "-") + " 行 / 新第 " + str(rep.get("r") or "-") +
                 " 行附近，找这段文字：“" + norm(rep["new"] or rep["old"] or rep.get("ctx") or "")[:80] + "”")
        if not has:
            g.update(rep=rep["case"], shot_err="没有安装 PyMuPDF，不能截图（pip install pymupdf）。请手动截：" + where)
            continue
        best = None
        for oi, o in enumerate(order[:6]):
            st = by_file.get(o["file"], {"case": o["case"], "pdf_stem": ""})
            po = (Path(st["po"]) if st["po"] else None) if "po" in st else find_pdf(st, idx["old"])
            pn = (Path(st["pn"]) if st["pn"] else None) if "pn" in st else find_pdf(st, idx["new"])
            if st.get("same_pdf"):
                pn = None      # 旧版、新版是同一份文件，两边截出来一样，没有意义
            if not (po or pn):
                continue
            hint = o.get("pos") if o.get("pos") is not None else min(1.0, (o.get("r") or o.get("l") or 1) / max(1, st.get("rows") or 1))
            kind, cx = o.get("kind") or g["kind"], o.get("cx") or {}
            res = {}
            al = align(*o["u"][0].split("|", 1)) if o.get("u") else None
            for side, pdf, needle, missing, bef, aft in (("old", po, o["old"] or o.get("ctxo"), kind == "add", cx.get("bo"), cx.get("ao")),
                                                         ("new", pn, o["new"] or o.get("ctx"), kind == "del", cx.get("bn"), cx.get("an"))):
                if not pdf:
                    continue
                png = sd / (g["id"] + "_" + side + "_" + str(oi) + ".png")   # 每次尝试单独存，最后用得分最高的那次
                try:
                    r = shoot_unit(al, o["u"][1], side, png) if al and o["u"][1] < len(al["units"]) else None
                    if r is None:      # 没有对齐结果：两边各自按文字和上下文定位
                        r = shoot_side(pdf, needle, missing, png, hint, bef, aft)
                    res[side] = dict(r, pdf=pdf.name, png=str(png))
                except Exception as e:
                    res[side] = {"err": type(e).__name__ + " " + str(e)[:80]}
            ok_sides = [k for k in res if "page" in res[k]]
            score = sum(2 if res[k].get("exact") else 1 for k in ok_sides)
            if best is None or score > best[0]:
                best = (score, o, res)
            if score == 4:
                break
        if not best or not best[0]:
            g.update(rep=rep["case"], shot_err="没找到这个用例的新旧 PDF。请手动截：" + where)
            continue
        _, o, res = best
        notes = []
        for side, name in (("old", "旧版"), ("new", "新版")):
            r = res.get(side) or {}
            if "page" in r:
                g["shot_" + side] = r["png"]
                g[side + "_page"], g[side + "_pdf"] = r["page"], r["pdf"]
                if r.get("note"):
                    notes.append(name + r["note"])
            else:
                same = side == "new" and by_file.get(o["file"], {}).get("same_pdf")
                notes.append(name + ("截图出错：" + r["err"] if r.get("err") else "没截：配到的新版 PDF 和旧版是同一份，请重新选新版文件夹" if same else "PDF 没找到"))
        g.update(rep=o["case"], shot_exact=all((res.get(k) or {}).get("exact") for k in ("old", "new")), shot_note="；".join(notes) or None)
    full = sum(1 for g in diffs if g.get("shot_exact"))
    log("截图：" + str(full) + " / " + str(len(diffs)) + " 个 Difference 新旧两边都精确定位" +
        ("" if full == len(diffs) else "；其余的在页面和文档里写了哪边没定位到、去哪截"))


# ------------------------------------------------------------------ 修改记录（标题、说明、合并…）按变化内容记住，下次同样的变化自动带上
def load_mem():
    m = read_json(MEM_F, {})
    for k, d in (("diff", {}), ("ignore", []), ("restore", []), ("merge", [])):
        m.setdefault(k, d)
    return m


def auto_title(g):
    cut = lambda s, n=48: (s[:n] + "…") if len(s) > n else s
    if g["cat"] == "ver":
        return "Version code is different"
    if g["cat"] == "field":
        return g["key"].split("|", 1)[1] + " is different"
    if g["cat"] == "fmt":
        return "Format is different: " + cut(g["key"].split("|", 1)[1], 40)
    if g["kind"] == "add":
        return "Added in new version: " + cut(g["mnew"])
    if g["kind"] == "del":
        return "Missing in new version: " + cut(g["mold"])
    return "“" + cut(g["mold"], 30) + "” → “" + cut(g["mnew"], 30) + "”"


def auto_desc(g):
    if g["cat"] == "ver":
        ps = "; ".join(p["code"] + ": " + p["old"] + " → " + p["new"] for p in g.get("pairs", [])[:8])
        return "These differences are caused by the version code change (" + ps + "). Other content is the same."
    if g["cat"] == "field" and len(g.get("variants", [])) > 1:
        return "Values differ in " + str(len(g["cases"])) + " cases, e.g. " + "; ".join(v["old"] + " → " + v["new"] for v in g["variants"][:3]) + "."
    return ""


def apply_mem(diffs, mem):
    by = {g["id"]: g for g in diffs}
    for grp in mem.get("merge", []):           # AI / 人工合并的几个 Difference
        gs = [by[i] for i in grp if i in by]
        if len(gs) < 2:
            continue
        t = gs[0]
        for g in gs[1:]:
            t["occ"] += g["occ"]
            t["variants"] = (t.get("variants") or []) + [v for v in g.get("variants") or [] if v not in (t.get("variants") or [])]
            t["pairs"] = (t.get("pairs") or []) + (g.get("pairs") or [])
            t["pdfv"] = t.get("pdfv") or g.get("pdfv")
            t.setdefault("merged", []).append({"id": g["id"], "mold": g["mold"], "mnew": g["mnew"]})
            diffs.remove(g)
            by.pop(g["id"])
        t["cases"] = sorted({o["case"] for o in t["occ"] if o["case"] is not None})
        t["hits"] = sum(o["count"] for o in t["occ"])
    for g in diffs:
        e = mem["diff"].get(g["id"], {})
        g["title"] = e.get("title") or auto_title(g)
        g["title_src"] = e.get("title_src") or ("" if e.get("title") else "自动")
        g["desc"] = e.get("desc") or auto_desc(g)
        g["include"] = not e.get("exclude")
        g["suspect"] = e.get("suspect") if e.get("exclude") else None
        if e.get("rep") in g["cases"]:
            g["rep"], g["rep_fixed"] = e["rep"], True
    diffs.sort(key=lambda g: (g["cat"] != "ver", -len(g["occ"]), g["cases"][0] if g["cases"] else 10 ** 9, g["key"]))
    n = 0
    for g in diffs:
        if g["include"]:
            n += 1
            g["no"] = n
        else:
            g["no"] = None
    return diffs


def cases_txt(g):
    return ",".join(str(x) for x in g["cases"]) or "、".join(sorted({o["file"] for o in g["occ"]}))


def ai_done(data):
    return all(g["title_src"] in ("AI", "人工") for g in data["diffs"] if g["include"])


def _side_cap(g, side):
    name = "Old (baseline)" if side == "old" else "New"
    if g.get("shot_" + side):
        return name + " · " + str(g.get(side + "_pdf") or "") + " p." + str(g.get(side + "_page") or "")
    return name


def same_cases(inc):
    """所有 Difference 涉及的用例都一样（例如这次只比了一个 Case）：Sample case 每条都一样，只在开头写一次。"""
    return bool(inc) and len({tuple(g["cases"]) for g in inc}) == 1 and bool(inc[0]["cases"])


def _png_size(p):
    b = Path(p).read_bytes()[16:24]
    return int.from_bytes(b[:4], "big"), int.from_bytes(b[4:], "big")


def _docx_print_view(d):
    """打开时用“页面视图”。Word 的“阅读视图”会把两页并排显示、把表格里的图重新排，看起来像一页有两个 Difference、截图缺一边。"""
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    s = d.settings.element
    for old in s.findall(qn("w:view")):
        s.remove(old)
    v = OxmlElement("w:view")
    v.set(qn("w:val"), "print")
    first = s[0] if len(s) else None
    if first is not None and first.tag == qn("w:writeProtection"):
        first.addnext(v)
    else:
        s.insert(0, v)


# ------------------------------------------------------------------ 交付文档：Word（横版，每个 Difference 一页：标题、Sample case、旧版 | 新版截图左右并排、说明）
def write_docx(path, data, bid):
    from docx import Document
    from docx.enum.section import WD_ORIENT
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Cm, Pt, RGBColor
    inc = [g for g in data["diffs"] if g["include"]]
    one = same_cases(inc)
    d = Document()
    _docx_print_view(d)
    st = d.styles["Normal"]
    st.font.name, st.font.size = "Calibri", Pt(8)
    st.paragraph_format.space_after = Pt(2)
    for name, size in (("Heading 1", 12), ("Heading 2", 10)):
        d.styles[name].font.size = Pt(size)
        d.styles[name].paragraph_format.space_before, d.styles[name].paragraph_format.space_after = Pt(0), Pt(3)
    sec = d.sections[0]
    sec.orientation = WD_ORIENT.LANDSCAPE
    sec.page_width, sec.page_height = Cm(29.7), Cm(21)
    sec.left_margin = sec.right_margin = Cm(1.0)
    sec.top_margin = sec.bottom_margin = Cm(0.8)
    W, H = 13.5, 14.5          # 横版 A4 可用宽 27.7 cm，左右各一张最宽 13.5 cm，最高 14.5 cm：截图加标题、说明正好一页
    d.core_properties.title = "Policy Schedule Comparison Result"
    d.core_properties.comments = "diffsum:" + bid
    d.add_heading("Policy Schedule Regression — Comparison Result", level=1)
    m = d.add_paragraph(data["runs"] + " · " + str(len(data["stats"])) + " files compared · " + str(len(inc)) + " differences" +
                        (" · Sample case: " + cases_txt(inc[0]) if one else "") + " · " + data["at"])
    m.runs[0].font.size, m.runs[0].font.color.rgb = Pt(7.5), RGBColor(0x80, 0x86, 0x90)
    if not inc:
        d.add_paragraph("No difference to report: all differences were filtered as noise or excluded.")
    for k, g in enumerate(inc):
        h = d.add_heading("Difference " + str(g["no"]) + ": " + g["title"], level=2)
        h.paragraph_format.page_break_before = k > 0
        h.paragraph_format.keep_with_next = True
        if not one:
            p = d.add_paragraph("Sample case : " + cases_txt(g))
            p.paragraph_format.keep_with_next = True
        t = d.add_table(rows=2, cols=2)
        t.style = "Table Grid"
        t.autofit = False
        for row in t.rows:            # 一行不拆到两页
            tr = row._tr.get_or_add_trPr()
            cs = OxmlElement("w:cantSplit")
            tr.append(cs)
        for j, side in enumerate(("old", "new")):
            for row in (0, 1):
                t.cell(row, j).width = Cm(13.85)
            r = t.cell(0, j).paragraphs[0].add_run(_side_cap(g, side))
            r.bold, r.font.size, r.font.color.rgb = True, Pt(7.5), RGBColor(0x59, 0x60, 0x6B)
            t.cell(0, j).paragraphs[0].paragraph_format.keep_with_next = True
            cell = t.cell(1, j)
            cell.paragraphs[0].paragraph_format.space_after = Pt(0)
            p = g.get("shot_" + side)
            if p and Path(p).exists():
                pw, ph = _png_size(p)
                cell.paragraphs[0].add_run().add_picture(p, width=Cm(min(W, H * pw / max(1, ph))))
            else:
                r = cell.paragraphs[0].add_run("［需手动截图：" + (g.get("shot_err") or g.get("shot_note") or "没有截图") + "］")
                r.font.color.rgb, r.font.size = RGBColor(0xC4, 0x30, 0x2B), Pt(8)
        if g.get("shot_note") and (g.get("shot_old") or g.get("shot_new")):
            p = d.add_paragraph().add_run("（" + g["shot_note"] + "）")
            p.font.size, p.font.color.rgb = Pt(7.5), RGBColor(0xB2, 0x6A, 0x00)
        if g["desc"]:
            d.add_paragraph(g["desc"])
    d.save(str(path))


# ------------------------------------------------------------------ 交付文档：Excel（内容与 Word 一致）
def write_xlsx(path, data, bid):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    inc = [g for g in data["diffs"] if g["include"]]
    one = same_cases(inc)
    wb = Workbook()
    ws = wb.active
    ws.title = "Differences"
    wb.properties.keywords = "diffsum:" + bid
    head = ["No.", "Difference"] + ([] if one else ["Sample case", "Cases"]) + ["Description", "Old (baseline)", "New"]
    cols = "ABCDEFG"[:len(head)]
    ws.append(head)
    for c in ws[1]:
        c.font, c.fill = Font(bold=True), PatternFill("solid", fgColor="DDE7F5")
    for k, w in zip(cols, [6, 34] + ([] if one else [26, 7]) + [44, 58, 58]):
        ws.column_dimensions[k].width = w
    try:
        from openpyxl.drawing.image import Image as XImg
        import PIL  # noqa: F401  openpyxl 插图需要 Pillow
    except ImportError:
        XImg = None
    if not inc:
        ws.append(["", "No difference to report"])
    for i, g in enumerate(inc, start=2):
        ws.append([g["no"], g["title"]] + ([] if one else [cases_txt(g), len(g["cases"]) or len(g["occ"])]) +
                  [g["desc"] + ("\n（" + g["shot_note"] + "）" if g.get("shot_note") else ""), "", ""])
        for c in ws[i]:
            c.alignment = Alignment(wrap_text=True, vertical="top")
        h = 48
        for col, side in ((cols[-2], "old"), (cols[-1], "new")):
            p = g.get("shot_" + side)
            if p and Path(p).exists() and XImg:
                im = XImg(p)
                sc = min(1.0, 400 / max(1, im.width))
                im.width, im.height = int(im.width * sc), int(im.height * sc)
                ws.add_image(im, col + str(i))
                h = max(h, im.height * 0.75 + 6)
            else:
                ws[col + str(i)].value = "［需手动截图：" + (g.get("shot_err") or g.get("shot_note") or ("没有安装 Pillow，Excel 不能插图，见 Word" if p else "没有截图")) + "］"
        ws.row_dimensions[i].height = h
    wb.save(str(path))


# ------------------------------------------------------------------ 产出并校验：三份产物每次都写；AI 汇总没做完不算完成
def build(data, outdir, log):
    outdir.mkdir(parents=True, exist_ok=True)
    bid = h8(now() + str(len(data["diffs"])) + str(os.getpid()) + str(_dt.datetime.now().timestamp()))
    data["bid"] = bid
    write_json(outdir / ".diffsum" / "data.json", data)
    writers = {"差异汇总.html": lambda p: p.write_text(render_html(data, bid), encoding="utf-8"),
               "交付文档.docx": lambda p: write_docx(p, data, bid),
               "交付文档.xlsx": lambda p: write_xlsx(p, data, bid)}
    for name in PRODUCTS:
        final = outdir / name
        tmp = outdir / ".diffsum" / ("tmp_" + h8(name) + Path(name).suffix)
        try:
            writers[name](tmp)
        except ImportError as e:
            raise UserError("缺少 Python 库，" + name + " 没生成：" + str(e) + "\n请运行：pip install pymupdf python-docx openpyxl pillow")
        try:
            os.replace(tmp, final)
        except PermissionError:
            raise UserError(name + " 正在被打开（Word / Excel / 浏览器占用），请关闭后重新运行")
    write_json(outdir / ".diffsum" / "manifest.json", {"bid": bid, "at": now(), "version": VERSION, "ai_done": ai_done(data),
                                                        "n_diff": sum(1 for g in data["diffs"] if g["include"]),
                                                        "auto_left": sum(1 for g in data["diffs"] if g["include"] and g["title_src"] not in ("AI", "人工"))})
    return verify(outdir, log)


def verify(outdir, log=out):
    """检查三份产物都在、是这次生成的、能打开，并且 AI 已经汇总过。返回 True/False 并打印结果。"""
    man = read_json(outdir / ".diffsum" / "manifest.json", {})
    bid, bad = man.get("bid"), []
    for name in PRODUCTS:
        p = outdir / name
        if not p.exists() or p.stat().st_size == 0:
            bad.append(name + "：不存在")
            continue
        try:
            if name.endswith(".html"):
                ok = ("diffsum-build:" + str(bid)) in p.read_text(encoding="utf-8", errors="ignore")
            else:
                with zipfile.ZipFile(p) as z:
                    ok = ("diffsum:" + str(bid)) in z.read("docProps/core.xml").decode("utf-8", "ignore")
        except (zipfile.BadZipFile, KeyError, OSError):
            ok = False
        if not ok:
            bad.append(name + "：不是这次生成的或文件损坏")
    log("")
    if bad or not bid:
        log("✗ 产物不完整：" + "；".join(bad or ["还没有生成过"]))
        return False
    if not man.get("ai_done"):
        log("✗ 还不是最终版：有 " + str(man.get("auto_left")) + " 个 Difference 还没经过 AI 汇总（标题是自动的）。请完成第 2 步（合并、起标题、写说明）后再 check")
        return False
    log("✓ 产物齐全，已是 AI 汇总后的最终版（" + str(man.get("n_diff")) + " 个 Difference，生成于 " + man.get("at", "") + "）")
    for name in PRODUCTS:
        log("  " + str(outdir / name))
    return True


# ------------------------------------------------------------------ 差异汇总.html（单个文件，双击打开；截图嵌在页面里）
def _b64(p):
    try:
        return "data:image/png;base64," + base64.b64encode(Path(p).read_bytes()).decode()
    except OSError:
        return ""


def _links(s, outdir):
    """页面里用 iframe 直接打开原始对比文件：相对路径（整个文件夹搬走也能用）+ 绝对地址（备用）。"""
    p = Path(s["path"])
    try:
        rel = os.path.relpath(p, outdir).replace("\\", "/")
    except ValueError:   # Windows 上不在同一个盘
        rel = ""
    return dict({k: v for k, v in s.items() if k != "view"}, rel=rel, uri=p.resolve().as_uri() if p.exists() else "")


def render_html(data, bid):
    slim = {"bid": bid, "at": data["at"], "runs": data["runs"], "root": data.get("root", ""), "version": VERSION,
            "stats": [_links(s, Path(data["outdir"])) for s in data["stats"]], "errors": data["errors"], "filtered": data["filtered"],
            "diffs": [dict({k: g.get(k) for k in ("id", "no", "kind", "cat", "head", "variants", "pairs", "title", "title_src", "desc", "include", "cases", "hits", "hold", "hnew",
                                               "mold", "mnew", "rep", "shot_err", "shot_note", "shot_exact", "old_page", "old_pdf", "new_page", "new_pdf", "merged", "pdfv", "suspect")},
                           occ=[{k: v for k, v in o.items() if k not in ("cx", "u")} for o in g["occ"][:300]], img_old=_b64(g["shot_old"]) if g.get("shot_old") else "", img_new=_b64(g["shot_new"]) if g.get("shot_new") else "") for g in data["diffs"]]}
    js = json.dumps(slim, ensure_ascii=False).replace("</", "<\\/")
    return PAGE.replace("__BID__", bid).replace("__DATA__", js)


PAGE = r"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<!-- diffsum-build:__BID__ -->
<title>保单附表差异汇总</title>
<style>
:root{--bg:#f4f6f9;--line:#e3e8ef;--line2:#eef1f5;--ink:#1d2533;--ink2:#4c5667;--mu:#8b94a3;--acc:#2a6fd6;--accb:#eaf2fd;--bad:#c4302b;
--mono:"Cascadia Mono",Consolas,"SF Mono",Menlo,monospace;--sans:"Microsoft YaHei","PingFang SC","Segoe UI",sans-serif}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:12.5px/1.55 var(--sans)}
header{display:flex;align-items:center;gap:12px;padding:10px 18px;background:#fff;border-bottom:1px solid var(--line);position:sticky;top:0;z-index:5}
header h1{font-size:15px;margin:0;font-weight:600}.sp{flex:1}.hint{color:var(--mu)}
.btn{font:inherit;border:1px solid var(--line);background:#fff;border-radius:4px;padding:4px 10px;color:var(--ink2);cursor:pointer}
.btn:hover{border-color:var(--acc);color:var(--acc)}.btn.pri{background:var(--acc);border-color:var(--acc);color:#fff}.btn.sm{padding:1px 8px;font-size:11.5px}
.btn[disabled]{opacity:.5;cursor:default}
.stats{display:flex;margin:12px 18px;background:#fff;border:1px solid var(--line);border-radius:6px;flex-wrap:wrap}
.st{padding:8px 16px;border-right:1px solid var(--line2)}.st:last-child{border-right:0}
.st b{display:block;font-size:18px;font-family:var(--mono);font-weight:600}.st span{color:var(--mu)}.st .sub{font-size:11px;color:var(--mu)}
.warn{margin:0 18px 10px;background:#fdf6ec;border:1px solid #faecd8;color:#8a5a00;border-radius:4px;padding:6px 10px}
.tabs{display:flex;gap:2px;margin:0 18px;border-bottom:1px solid var(--line)}
.tab{padding:7px 14px;cursor:pointer;color:var(--ink2);border-bottom:2px solid transparent;margin-bottom:-1px}
.tab.on{color:var(--acc);border-color:var(--acc);font-weight:600}.tab i{font-style:normal;font-family:var(--mono);background:var(--line2);border-radius:8px;padding:0 6px;margin-left:4px;font-size:11px}
.view{margin:12px 18px 60px}.hide{display:none!important}
.main{display:grid;grid-template-columns:minmax(200px,17fr) minmax(0,83fr);gap:12px}
.panel{background:#fff;border:1px solid var(--line);border-radius:6px;min-width:0}
.ph{display:flex;align-items:center;gap:8px;padding:8px 12px;border-bottom:1px solid var(--line2)}
.chips{display:flex;gap:6px;padding:8px 12px;border-bottom:1px solid var(--line2);flex-wrap:wrap;align-items:center}
.chip{border:1px solid var(--line);border-radius:12px;padding:1px 9px;cursor:pointer;color:var(--ink2);background:#fff;font-size:11.5px}
.chip.on{background:var(--accb);border-color:#b9d3f6;color:var(--acc)}
.list{max-height:calc(100vh - 260px);overflow:auto}
.ty{padding:8px 12px;border-bottom:1px solid var(--line2);cursor:pointer;border-left:3px solid transparent}
.ty:hover{background:#f8fafd}.ty.on{background:var(--accb);border-left-color:var(--acc)}.ty.off{opacity:.55}
.ty-h{display:flex;align-items:center;gap:4px 6px}.ty-h .no{font-family:var(--mono);color:var(--mu);font-size:11px;width:30px;flex:none}
.ty-h{flex-wrap:wrap;row-gap:2px}.ty-h .t{font-weight:600;order:9;flex-basis:100%;min-width:0;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}.ty-h .n{font-family:var(--mono);font-size:11px;color:var(--ink2);flex:none}
.ty .ex,.ty .cs{margin:2px 0 0 4px;font-size:11px;color:var(--mu);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.ty .ex{font-family:var(--mono);color:var(--ink2)}
.tag{font-size:10px;border:1px solid var(--line);border-radius:3px;padding:0 4px;color:var(--mu);flex:none}.tag.ai{color:#6b4fd0;border-color:#d9cff7;background:#f6f3ff}
.tag.ed{color:#b26a00;border-color:#f2d9a8;background:#fff8ea}.tag.er{color:var(--bad);border-color:#f1c4c2;background:#fdf2f1}
.det{padding:12px 14px}.det input.ti{font:600 14px var(--sans);border:1px solid transparent;border-radius:4px;padding:3px 6px;width:100%;color:var(--ink)}
.det input.ti:hover,.det input.ti:focus,.det textarea:focus{border-color:var(--line);outline:0}
.det textarea{width:100%;font:inherit;border:1px solid var(--line);border-radius:4px;padding:5px 8px;resize:vertical}
.row{display:flex;gap:12px;align-items:center;margin:6px 0 10px;flex-wrap:wrap}
.sec{margin-top:12px}.sec h4{margin:0 0 6px;font-size:12px;color:var(--ink2);font-weight:600}
.cmp{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);border:1px solid var(--line);border-radius:4px;overflow:hidden}
.cmp>div{padding:6px 10px;font-family:var(--mono);font-size:12px;white-space:pre-wrap;word-break:break-word}
.cmp .hd{background:#f6f8fb;color:var(--mu);font-family:var(--sans);font-size:11px;padding:3px 10px;border-bottom:1px solid var(--line2)}.cmp .o{border-right:1px solid var(--line2)}
del{background:#f8c9c9;text-decoration:none;color:#b4232a;border-radius:2px}ins{background:#bfe6c9;text-decoration:none;color:#1e7b3c;border-radius:2px}
.mask{font-family:var(--sans);font-size:10.5px;background:#eef1f5;color:var(--mu);border:1px dashed #cdd4de;border-radius:3px;padding:0 4px}
.cases{display:flex;flex-wrap:wrap;gap:4px}.cc{font-family:var(--mono);font-size:11.5px;border:1px solid var(--line);border-radius:3px;padding:1px 7px;cursor:pointer;background:#fff}
.cc.on{background:var(--ink);color:#fff;border-color:var(--ink)}.cc.rep::after{content:" ★";color:#e3a21a}
.shot{border:1px solid var(--line);border-radius:4px;overflow:hidden;min-width:0}.shot img{display:block;max-width:100%}
.shots2{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:8px}
.vt{width:100%;border-collapse:collapse;font-size:11.5px}.vt td{border-top:1px solid var(--line2);padding:3px 6px;font-family:var(--mono);vertical-align:top}
.shot .cap{padding:3px 8px;background:#f6f8fb;font-size:11px;color:var(--mu);border-bottom:1px solid var(--line2)}
.noshot{padding:16px;color:var(--bad);background:#fdf2f1}
table.t{width:100%;border-collapse:collapse;background:#fff;border:1px solid var(--line)}
table.t th,table.t td{border-bottom:1px solid var(--line2);padding:5px 8px;text-align:left;vertical-align:top}
table.t th{background:#f6f8fb;color:var(--ink2);font-weight:500;position:sticky;top:44px}table.t td.m{font-family:var(--mono);font-size:11.5px;word-break:break-word}
tr.rs td{background:#f1f8f3}
.why{font-size:11px;border-radius:3px;padding:0 6px;white-space:nowrap;background:#eef1f5;color:var(--ink2)}
.why.mv{background:#eaf2fd;color:var(--acc)}.why.dt{background:#fff4d6;color:#8a5a00}.why.nm{background:#f3eefe;color:#6b4fd0}
.a4{width:min(794px,100%);margin:0 auto;background:#fff;border:1px solid var(--line);box-shadow:0 6px 24px -14px #0003;padding:48px 60px;font:13px/1.6 Calibri,"Segoe UI","Microsoft YaHei",sans-serif;color:#222}
.a4 h2{font-size:19px;margin:0 0 12px}.a4 table{border-collapse:collapse;width:100%;margin-bottom:14px;font-size:12px}
.a4 td,.a4 th{border:1px solid #c9ced6;padding:3px 8px;text-align:left}.a4 th{background:#f1f3f6}
.a4 h3{font-size:15px;color:#1f3864;margin:22px 0 2px}.a4 img{max-width:100%;border:1px solid #c9ced6}
.src{display:grid;grid-template-columns:minmax(200px,17fr) minmax(0,83fr);gap:12px}
.ofr{display:block;width:100%;height:calc(100vh - 250px);border:0;border-top:1px solid var(--line2);background:#fff}
.fl{max-height:calc(100vh - 250px);overflow:auto}
.fi{padding:6px 10px;border-bottom:1px solid var(--line2);cursor:pointer;border-left:3px solid transparent}
.fi:hover{background:#f8fafd}.fi.on{background:var(--accb);border-left-color:var(--acc)}
.fi .c{font-family:var(--mono);font-size:11.5px;word-break:break-all}.fi .f{font-size:11px;color:var(--mu);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.fi .b{display:flex;gap:4px;margin-top:2px}.fg{padding:4px 10px;background:#f6f8fb;color:var(--ink2);font-size:11px;border-bottom:1px solid var(--line2);position:sticky;top:0}
.sinp{width:100%;font:inherit;border:1px solid var(--line);border-radius:4px;padding:3px 8px}
.dl{font-family:var(--mono);color:var(--acc);cursor:pointer;text-decoration:underline}
@media(max-width:800px){.main,.src{grid-template-columns:minmax(0,1fr)}}
@media print{header,.stats,.tabs,.warn,#v-list,#v-filt,#v-files{display:none!important}#v-doc{display:block!important}.a4{border:0;box-shadow:none;padding:0}}
</style></head><body>
<header><h1>保单附表差异汇总</h1><span class="hint" id="meta"></span><span class="sp"></span></header>
<div class="stats" id="stats"></div><div id="warns"></div>
<div class="tabs" id="tabs"></div>
<div class="view" id="v-list"><div class="main"><div class="panel"><div class="chips" id="lf"></div><div class="list" id="list"></div></div><div class="panel det" id="det"></div></div></div>
<div class="view hide" id="v-filt"></div>
<div class="view hide" id="v-files"></div>
<div class="view hide" id="v-src"></div>
<script>
const D=__DATA__;
const $=s=>document.querySelector(s),esc=s=>String(s==null?"":s).replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"})[c]);
const WHY={sh:"位置偏移",mv:"位置变化",dt:"仅日期",nm:"仅姓名",pn:"仅保单号",ws:"空格/断行",rule:"过滤规则"};
const INC=D.diffs.filter(g=>g.include);
const NO={};D.diffs.forEach(g=>{NO[g.id]=g;(g.merged||[]).forEach(m=>NO[m.id]=g)});   // 行状态里的 id → Difference（含被合并的）
let tab="list",cur=(INC[0]||D.diffs[0]||{}).id,curCase=null,ff="all",fpage=1,sf=0,sq="",sonly=true,sjump=null;
const G=id=>D.diffs.find(g=>g.id===id);
const cases=g=>g.cases.length?g.cases.join(","):[...new Set(g.occ.map(o=>o.file))].join("、");
function head(){
  const cnt={};D.filtered.forEach(f=>cnt[f.why]=(cnt[f.why]||0)+1);
  const kept=D.stats.reduce((a,s)=>a+s.kept,0),mg=D.diffs.reduce((a,g)=>a+(g.merged||[]).length,0),out=D.diffs.length-INC.length;
  $("#meta").textContent=D.runs+" · 生成于 "+D.at;
  $("#stats").innerHTML=`<div class="st"><b>${D.stats.length}</b><span>对比文件</span><div class="sub">${new Set(D.stats.map(s=>s.case)).size} 个用例</div></div>
   <div class="st"><b>${D.stats.reduce((a,s)=>a+s.raw,0)}</b><span>原始差异处</span><div class="sub">= 再过滤 + 剩余变化</div></div>
   <div class="st"><b>${D.filtered.length}</b><span>再过滤</span><div class="sub">${Object.entries(cnt).map(([k,v])=>WHY[k]+" "+v).join(" · ")||"无"}</div></div>
   <div class="st"><b>${kept}</b><span>剩余变化（处）</span><div class="sub">同样的变化、同一字段合并成 ${D.diffs.length+mg} 个</div></div>
   <div class="st"><b>${INC.length}</b><span>Difference</span><div class="sub">${[mg?"AI 又合并了 "+mg+" 个":"",out?out+" 个没放进交付":""].filter(Boolean).join(" · ")||"已写进交付文档"}</div></div>`;
  const w=[];if(D.errors.length)w.push("有 "+D.errors.length+" 个文件没读出来，见“文件”页");
  const pw=D.stats.filter(s=>s.pdf_warn);if(pw.length)w.push(pw.length+" 个文件的 PDF 可能配错了（"+[...new Set(pw.map(s=>s.pdf_warn))].join("；")+"）：这些文件的位置偏移判断和截图不可靠，请重新运行并确认新旧 PDF 文件夹。见“文件”页");
  const ns=INC.filter(g=>!g.img_old&&!g.img_new).length,na=INC.filter(g=>(g.img_old||g.img_new)&&!g.shot_exact).length;
  if(ns)w.push(ns+" 个 Difference 没有截图（找不到新旧 PDF），详情里写了去哪截");
  if(na)w.push(na+" 个 Difference 有一边没精确定位（截了估算的整页或缺一边），请核对");
  if(D.stats.length&&!D.stats.some(s=>s.pdf_checked))w.push("这次没有到新旧 PDF 里复核位置偏移（没选 PDF 文件夹或没配上），可能有假差异");
  $("#warns").innerHTML=w.map(x=>`<div class="warn">${esc(x)}</div>`).join("");
  $("#tabs").innerHTML=[["list","Difference 列表",INC.length],["src","对比原文",D.stats.length],["filt","已过滤",D.filtered.length],["files","文件",D.stats.length]].map(([k,n,c])=>`<div class="tab ${k===tab?"on":""}" data-t="${k}">${n}<i>${c}</i></div>`).join("");
  document.querySelectorAll(".tab").forEach(e=>e.onclick=()=>{tab=e.dataset.t;render()});
}
function list(){
  const out=D.diffs.length-INC.length;
  $("#lf").innerHTML=`<span class="hint">按涉及用例数排序${out?" · 另有 "+out+" 个按你的要求没放进交付":""}</span>`;
  const CN={ver:"版本号",fmt:"格式",field:"字段值",content:"内容",add:"新增",del:"缺少"};
  $("#list").innerHTML=D.diffs.map(g=>`<div class="ty ${g.id===cur?"on":""} ${g.include?"":"off"}" data-id="${g.id}"><div class="ty-h"><span class="no">${g.no?"D"+g.no:"—"}</span><span class="tag">${CN[g.cat]||""}</span><span class="t">${esc(g.title)}</span>${g.suspect?'<span class="tag er">AI 认为不是真变化</span>':""}${g.pdfv?"":'<span class="tag ed">PDF 未对上</span>'}${(g.img_old||g.img_new)?(g.shot_exact?"":'<span class="tag ed">待核对</span>'):'<span class="tag er">无截图</span>'}<span class="n">${g.cases.length||g.occ.length} 个用例</span></div>
   <div class="ex">${esc(g.mold||"（无）")} → ${esc(g.mnew||"（无）")}</div><div class="cs">Case ${esc(cases(g))}</div></div>`).join("")||'<div class="hint" style="padding:16px">没有</div>';
  document.querySelectorAll(".ty").forEach(e=>e.onclick=()=>{cur=e.dataset.id;curCase=null;render()});
}
function goSrc(file,side,line){const i=D.stats.findIndex(s=>s.file===file);if(i<0)return;sf=i;sq="";sonly=false;sjump=line?{side,line}:null;tab="src";render()}
function det(){
  const g=G(cur);if(!g){$("#det").innerHTML='<div class="hint" style="padding:20px">没有需要交付的差异：所有变化都被过滤了，或者对比结果里没有差异。可在“已过滤”“对比原文”里检查。</div>';return}
  const c=curCase!=null?curCase:g.rep,o=g.occ.find(x=>x.case===c)||g.occ[0];
  $("#det").innerHTML=`<div class="hint" style="font-family:var(--mono)">${g.no?"Difference "+g.no:"没放进交付"} · ${g.hits} 处 · ${g.cases.length||g.occ.length} 个用例 · ${g.pdfv?"两份 PDF 对齐后确认是真变化":"PDF 里没对上，只按对比页判断，请重点核对"}</div>${g.suspect?`<div class="warn" style="margin-top:6px">AI 核对后认为不是真变化，已移出交付：${esc(g.suspect)}（要放回，在终端说“D… 加回来”）</div>`:""}
  <div style="font-size:14px;font-weight:600;margin:2px 0 8px">${esc(g.title)}</div>
  <div class="sec"><h4>变化内容</h4><div class="cmp"><div class="hd o">旧版（基线）</div><div class="hd">新版</div><div class="o">${g.hold||'<span class="hint">（旧版没有）</span>'}</div><div>${g.hnew||'<span class="hint">（新版没有这段）</span>'}</div></div>
   ${g.merged?`<div class="hint" style="margin-top:4px">已合并 ${g.merged.length} 个相似的变化：${g.merged.map(m=>esc(m.mold+" → "+m.mnew)).join("；")}</div>`:""}</div>
  ${g.desc?`<div class="sec"><h4>说明</h4><div>${esc(g.desc)}</div></div>`:""}
  <div class="sec"><h4>Sample case <span class="hint" style="font-weight:400">点一个看它的原文；★ 是交付用的截图</span></h4><div class="cases">${g.occ.map(x=>x.case).filter((x,i,a)=>a.indexOf(x)===i).map(x=>`<span class="cc ${x===c?"on":""} ${x===g.rep?"rep":""}" data-c="${x}">${x==null?"?":x}</span>`).join("")}</div></div>
  <div class="sec"><h4>Case ${esc(o.case)} 的原文 <span class="hint" style="font-weight:400">旧第 ${o.l||"-"} 行 / 新第 ${o.r||"-"} 行${o.count>1?" · 本文件出现 "+o.count+" 次":""}</span>
   <button class="btn sm" id="toSrc" style="margin-left:8px">在原文件中查看</button></h4>
   <div class="cmp"><div class="o">${esc(o.old)||'<span class="hint">（无）</span>'}</div><div>${esc(o.new)||'<span class="hint">（无）</span>'}</div></div></div>
  ${(g.pairs&&g.pairs.length)?`<div class="sec"><h4>版本号变化</h4><table class="vt">${g.pairs.map(p=>`<tr><td>${esc(p.code)}</td><td>${esc(p.old)} → ${esc(p.new)}</td><td class="hint">Case ${esc([...new Set(p.cases)].join(","))}</td></tr>`).join("")}</table></div>`:""}
  ${(g.variants&&g.variants.length>1)?`<div class="sec"><h4>各用例的不同写法（${g.variants.length} 种）</h4><table class="vt">${g.variants.map(v=>`<tr><td>${esc(v.old)}</td><td>${esc(v.new)}</td><td class="hint">Case ${esc([...new Set(v.cases)].join(","))}</td></tr>`).join("")}</table></div>`:""}
  <div class="sec"><h4>交付截图：旧版 | 新版（Case ${esc(g.rep)}）${g.shot_note?' <span style="color:#b26a00;font-weight:400">'+esc(g.shot_note)+"</span>":""}</h4>
   ${(g.img_old||g.img_new)?`<div class="shots2">${[["old","旧版（基线）"],["new","新版"]].map(([k,n])=>g["img_"+k]?`<div class="shot"><div class="cap">${n} · ${esc(g[k+"_pdf"]||"")} · 第 ${g[k+"_page"]} 页</div><img src="${g["img_"+k]}" alt="${n}截图"></div>`:`<div class="shot noshot">${n}没有截图</div>`).join("")}</div>`:`<div class="shot noshot">${esc(g.shot_err||"没有截图")}</div>`}</div>`;
  document.querySelectorAll(".cc").forEach(b=>b.onclick=()=>{curCase=b.dataset.c==="null"?null:+b.dataset.c;det()});
  $("#toSrc").onclick=()=>goSrc(o.file,o.l?"l":"r",o.l||o.r);
}
// 对比原文：左边是真实文件名（可搜索、按运行分组），右边直接打开他原本的 difference_after_ignore.html
function src(){
  const q=sq.trim().toLowerCase(),runs=[...new Set(D.stats.map(s=>s.run))];
  const L=D.stats.map((s,i)=>[s,i]).filter(([s])=>(!sonly||s.kept)&&(!q||s.file.toLowerCase().includes(q)));
  if(!L.some(([,i])=>i===sf)&&L.length)sf=L[0][1];
  const s=D.stats[sf],pos=L.findIndex(([,i])=>i===sf);
  let fl="";runs.forEach(r=>{const xs=L.filter(([x])=>x.run===r);if(!xs.length)return;if(runs.length>1)fl+=`<div class="fg">${esc(r)} · ${xs.length} 个</div>`;
    fl+=xs.map(([x,i])=>`<div class="fi ${i===sf?"on":""}" data-i="${i}" title="${esc(x.file)}"><div class="c">${esc(x.file)}</div><div class="b">${x.kept?`<span class="tag ai">${x.kept} 处差异</span>`:'<span class="tag">无差异</span>'}</div></div>`).join("")});
  let url="";
  if(s){const a=s.anchor!=null&&sjump?("#"+(sjump.side==="r"?"to":"from")+s.anchor+"_"+sjump.line):"";url=(s.rel||s.uri)+a}
  $("#v-src").innerHTML=`<div class="src"><div class="panel"><div class="chips"><input class="sinp" id="sq" placeholder="搜文件名" value="${esc(sq)}"><label style="font-size:11.5px"><input type="checkbox" id="so" ${sonly?"checked":""}> 只看有差异的</label><span class="hint">${L.length} / ${D.stats.length}</span></div><div class="fl">${fl||'<div class="hint" style="padding:14px">没有匹配的文件</div>'}</div></div>
   <div class="panel">${s?`<div class="ph"><b style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap" title="${esc(s.file)}">${esc(s.file)}</b><span class="sp"></span>
     <button class="btn sm" id="sp" ${pos<=0?"disabled":""}>‹ 上一个</button><button class="btn sm" id="sn" ${pos<0||pos>=L.length-1?"disabled":""}>下一个 ›</button></div>
     <iframe class="ofr" src="${esc(url)}" title="${esc(s.file)}"></iframe>
     <div class="hint" style="padding:4px 10px">显示不出来？原文件可能被移动或删除了：<span class="m">${esc(s.path)}</span></div>`:""}</div></div>`;
  const si=$("#sq");si.oninput=e=>{sq=e.target.value;const p=si.selectionStart;src();const n=$("#sq");n.focus();n.setSelectionRange(p,p)};
  $("#so").onchange=e=>{sonly=e.target.checked;src()};
  document.querySelectorAll(".fi").forEach(e=>e.onclick=()=>{sf=+e.dataset.i;sjump=null;src()});
  if($("#sp"))$("#sp").onclick=()=>{sf=L[pos-1][1];sjump=null;src()};
  if($("#sn"))$("#sn").onclick=()=>{sf=L[pos+1][1];sjump=null;src()};
  const fo=document.querySelector(".fi.on");if(fo)fo.scrollIntoView({block:"nearest"});
}
document.addEventListener("keydown",e=>{if(tab!=="src"||e.target.tagName==="INPUT")return;if(e.key==="ArrowDown"&&$("#sn")&&!$("#sn").disabled){e.preventDefault();$("#sn").click()}if(e.key==="ArrowUp"&&$("#sp")&&!$("#sp").disabled){e.preventDefault();$("#sp").click()}});
function filt(){
  const cnt={};D.filtered.forEach(f=>cnt[f.why]=(cnt[f.why]||0)+1);
  const L=D.filtered.filter(f=>ff==="all"||f.why===ff),P=200,show=L.slice(0,fpage*P);
  $("#v-filt").innerHTML=`<div class="chips" style="background:#fff;border:1px solid var(--line);border-bottom:0;border-radius:6px 6px 0 0">${[["all","全部 "+D.filtered.length]].concat(Object.entries(cnt).map(([k,v])=>[k,WHY[k]+" "+v])).map(([k,n])=>`<span class="chip ${ff===k?"on":""}" data-f="${k}">${n}</span>`).join("")}
   <span class="sp"></span><span class="hint">过滤错了，在终端里告诉 AI 第几条要放回来</span></div>
  <table class="t"><thead><tr><th style="width:44px">#</th><th style="width:90px">原因</th><th style="width:56px">用例</th><th>旧版</th><th>新版</th><th style="width:240px">判断依据</th></tr></thead><tbody>
  ${show.map(f=>`<tr><td class="m">${D.filtered.indexOf(f)+1}</td><td><span class="why ${f.why}">${WHY[f.why]||f.why}</span></td><td class="m">${esc(f.case)}</td><td class="m">${esc(f.old)}</td><td class="m">${esc(f.new)}</td><td class="hint">${esc(f.detail)}<br>${esc(f.file)} · 行 ${f.l||"-"}/${f.r||"-"}</td></tr>`).join("")}
  ${L.length>show.length?`<tr><td colspan="6"><button class="btn" id="more">再显示 ${Math.min(P,L.length-show.length)} 条（共 ${L.length}）</button></td></tr>`:""}${!L.length?'<tr><td colspan="6" class="hint">没有</td></tr>':""}</tbody></table>`;
  document.querySelectorAll("#v-filt .chip").forEach(e=>e.onclick=()=>{ff=e.dataset.f;fpage=1;filt()});
  if($("#more"))$("#more").onclick=()=>{fpage++;filt()};
}
function files(){
  $("#v-files").innerHTML=(D.errors.length?`<div class="warn" style="margin:0 0 10px">${D.errors.map(esc).join("<br>")}</div>`:"")+
  `<table class="t"><thead><tr><th>文件</th><th>用例</th><th>运行</th><th>原始差异</th><th>剩余变化</th><th>认出的姓名</th><th>配到的旧版 / 新版 PDF</th></tr></thead><tbody>${D.stats.map(s=>`<tr><td class="m">${esc(s.file)}</td><td class="m">${esc(s.case)}</td><td class="m">${esc(s.run)}</td><td class="m">${s.raw}</td><td class="m">${s.kept}</td><td class="m">${s.names}</td>
   <td class="m">${s.po||s.pn?esc((s.po||"（没配上）").split(/[\\/]/).pop())+(s.fit_old!=null?" · 吻合 "+Math.round(s.fit_old*100)+"%":"")+"<br>"+esc((s.pn||"（没配上）").split(/[\\/]/).pop())+(s.fit_new!=null?" · 吻合 "+Math.round(s.fit_new*100)+"%":""):'<span class="hint">没选 PDF</span>'}${s.pdf_warn?`<br><span style="color:var(--bad)">${esc(s.pdf_warn)}</span>`:""}</td></tr>`).join("")}</tbody></table>`;
}
function render(){head();["list","src","filt","files"].forEach(k=>$("#v-"+k).classList.toggle("hide",k!==tab));if(tab==="list"){list();det()}if(tab==="src")src();if(tab==="filt")filt();if(tab==="files")files();if(tab!=="src")sjump=null}
render();
</script></body></html>"""


# ------------------------------------------------------------------ 流程：读取 → PDF 复核 → 过滤归类 → 截图（新旧各一张）→ 产出三份文件
def pipeline(files, root, outdir, note, dirs, log=out):
    """dirs = {"old": 旧版 PDF 文件夹, "new": 新版 PDF 文件夹}，可以为空（不复核、不截图）。"""
    c, mem = cfg(), load_mem()
    pdfs = {k: pdf_index([dirs[k]]) if dirs.get(k) else {} for k in ("old", "new")}
    log("读取 " + str(len(files)) + " 个对比文件；旧版 PDF " + str(len(pdfs["old"])) + " 个，新版 PDF " + str(len(pdfs["new"])) + " 个…")
    diffs, filtered, stats, errors = analyze_all(files, root, mem, c, pdfs if pdfs["old"] and pdfs["new"] else None)
    if not stats:
        raise UserError("一个对比文件都没读出来：" + "；".join(errors[:3]))
    chk = sum(1 for s in stats if s.get("pdf_checked"))
    log("PDF 复核：" + str(chk) + " / " + str(len(stats)) + " 个文件配上了新旧 PDF" + ("" if chk == len(stats) else "（没配上的不能判断位置偏移）"))
    sh = sum(1 for f in filtered if f["why"] == "sh")
    log("PDF 对齐：" + str(sum(1 for s in stats if s.get("pdf_aligned"))) + " 个文件把新旧 PDF 整体对齐；位置偏移、换了断行的 " + str(sh) + " 处已过滤，"
        + str(sum(s.get("pdf_units", 0) for s in stats)) + " 处对应到 PDF 里的真变化（两边截图截同一处）")
    same = sum(1 for s in stats if s.get("same_pdf"))
    if same:
        log("⚠ " + str(same) + " 个文件的旧版和新版配到的是同一份 PDF（多半是两次选了同一个文件夹，或新版文件夹里放的是旧版的副本）。"
            "这些文件没做 PDF 复核，也只截了旧版。请确认新版 PDF 文件夹后重新运行 start")
    low = sum(1 for s in stats if s.get("pdf_warn") and not s.get("same_pdf"))
    if low:
        log("⚠ " + str(low) + " 个文件配到的 PDF 和对比页里的文字大多对不上，可能配错了文件，截图可能截错地方（页面“文件”页里能看到配的是哪份）")
    apply_mem(diffs, mem)
    make_shots(diffs, stats, pdfs, outdir, log)
    runs = sorted({s["run"] for s in stats})
    data = {"at": now(), "runs": "、".join(runs[:3]) + ("等 " + str(len(runs)) + " 次运行" if len(runs) > 3 else ""), "note": note,
            "root": str(root or ""), "inputs": [str(f) for f in files], "outdir": str(outdir), "dirs": dirs,
            "diffs": diffs, "filtered": filtered, "stats": stats, "errors": errors}
    ok = build(data, outdir, log)
    c = cfg()
    c["last_out"] = str(outdir)
    save_cfg(c)
    for_ai(data, outdir, log)
    return ok


def for_ai(data, outdir, log):
    """给 AI 的摘要：每个 Difference 的类别、内容、各用例的写法，和需要复查的过滤。"""
    amt = re.compile(r"\d{1,3}(,\d{3})+(\.\d+)?|\d+\.\d{2}\b")
    sus = [f for f in data["filtered"] if (f["why"] == "dt" and (amt.search(f["old"]) or amt.search(f["new"]))) or f["why"] in ("nm", "rule")]
    js = {"outdir": str(outdir), "products": [str(outdir / p) for p in PRODUCTS],
          "differences": [{"no": g["no"], "id": g["id"], "include": g["include"], "category": CAT_NAME.get(g["cat"], g["cat"]), "section": g.get("head"),
                           "title": g["title"], "title_src": g["title_src"], "desc": g["desc"], "cases": g["cases"], "hits": g["hits"],
                           "old": g["mold"], "new": g["mnew"], "variants": [{"old": v["old"], "new": v["new"], "cases": sorted(set(c for c in v["cases"] if c is not None))} for v in g.get("variants", [])[:8]],
                           "version_pairs": g.get("pairs") or None,
                           "pdf_checked": "两份 PDF 对齐后确认是这一处变化（old/new 是 PDF 里的原文，含前后几个词）" if g.get("pdfv") else "PDF 里没对上，只按对比页判断，可能是断行、位置不同造成的假差异，要重点核对",
                           "suspect": g.get("suspect"),
                           "screenshot": "ok" if g.get("shot_exact") else (g.get("shot_note") or g.get("shot_err"))} for g in data["diffs"]],
          "filtered_count": {WHY[k]: sum(1 for f in data["filtered"] if f["why"] == k) for k in WHY},
          "filtered_to_review": [{"no": data["filtered"].index(f) + 1, "why": WHY[f["why"]], "case": f["case"], "old": f["old"], "new": f["new"]} for f in sus[:40]],
          "pdf_checked_files": sum(1 for s in data["stats"] if s.get("pdf_checked")), "files": len(data["stats"]),
          "errors": data["errors"]}
    p = outdir / ".diffsum" / "for_ai.json"
    write_json(p, js)
    log("")
    kept, mg = sum(s["kept"] for s in data["stats"]), sum(len(g.get("merged") or []) for g in data["diffs"])
    log("原始差异 " + str(sum(s["raw"] for s in data["stats"])) + " 处 = 再过滤 " + str(len(data["filtered"])) + " 处 + 剩余 " + str(kept) + " 处；剩余的按“同样的变化、同一字段”合并成 "
        + str(len(data["diffs"]) + mg) + " 个" + ("，AI 又合并了 " + str(mg) + " 个" if mg else ""))
    log("共 " + str(len(data["diffs"])) + " 个 Difference（放进交付 " + str(sum(1 for g in data["diffs"] if g["include"])) + " 个），"
        + str(sum(1 for g in data["diffs"] if g["include"] and g["title_src"] not in ("AI", "人工"))) + " 个还没经过 AI 汇总")
    log("给 AI 的摘要：" + str(p))


def pick_pdf_dirs(a, prev=None):
    """新旧 PDF 文件夹：命令里给了就用，没给就弹窗各选一次（每次位置可能不一样）。"""
    prev = prev or {}
    d = {"old": a.old or "", "new": a.new or ""}
    for k, title in (("old", "选择【旧版 / 基线】PDF 所在的文件夹"), ("new", "选择【新版】PDF 所在的文件夹")):
        if not d[k]:
            d[k] = pick_dir(title) or ""
        if d[k] and not Path(d[k]).exists():
            raise UserError(("旧版" if k == "old" else "新版") + " PDF 文件夹不存在：" + d[k])
    if not (d["old"] and d["new"]):
        out("⚠ 没有选" + ("旧版" if not d["old"] else "新版") + " PDF 文件夹：这次不能到 PDF 里复核位置偏移，截图也会缺一边")
    return d


def cmd_start(a):
    c = cfg()
    files, note, outdir = choose_inputs(a, c)
    out("这次汇总：" + note)
    dirs = pick_pdf_dirs(a)
    out("旧版 PDF：" + (dirs["old"] or "（没选）") + "\n新版 PDF：" + (dirs["new"] or "（没选）"))
    root = cfg()["root"] if not (a.files or a.pick_files) else None
    ok = pipeline(files, root, Path(a.out) if a.out else outdir, note, dirs)
    sys.exit(0 if ok else 1)


def _resolve(ids, data):
    by_no = {"D" + str(g["no"]): g["id"] for g in data["diffs"] if g.get("no")}
    by_id = {g["id"] for g in data["diffs"]}
    res = []
    for x in ids:
        x = str(x).strip()
        k = by_no.get(x.upper(), x)
        if k not in by_id:
            raise UserError("没有这个 Difference：" + x + "（用 for_ai.json 里的 id，或 D1、D2 这样的编号）")
        res.append(k)
    return res


def cmd_edit(a):
    c = cfg()
    outdir = Path(a.out or c.get("last_out") or "")
    data = read_json(outdir / ".diffsum" / "data.json", None)
    if not data:
        raise UserError("还没有汇总过，先运行 start")
    raw = sys.stdin.read() if a.file == "-" else Path(a.file).read_text(encoding="utf-8-sig")
    m = re.search(r"\{.*\}", raw, re.S)
    if not m:
        raise UserError("没有读到修改内容（要一段 JSON）")
    js = json.loads(m.group(0))
    ch, by = js.get("changes", js), js.get("by", "人工")
    mem = load_mem()
    ent = lambda i: mem["diff"].setdefault(i, {})
    n = 0
    for i in _resolve(ch.get("exclude", []), data):
        ent(i)["exclude"] = True
        n += 1
    for i in _resolve(ch.get("include", []), data):
        ent(i).pop("exclude", None)
        ent(i).pop("suspect", None)
        n += 1
    for k, v in (ch.get("suspect") or {}).items():   # AI 核对后认为不是真变化：移出交付，写明原因，用户可以加回
        e = ent(_resolve([k], data)[0])
        e.update(exclude=True, suspect=str(v).strip() or "AI 认为不是真变化")
        n += 1
    for k, v in (ch.get("title") or {}).items():
        e = ent(_resolve([k], data)[0])
        if by == "AI" and e.get("title_src") == "人工":
            out("  跳过 " + k + "：标题是用户改的，AI 不覆盖")
            continue
        e.update(title=str(v).strip(), title_src=by, at=now())
        n += 1
    for k, v in (ch.get("desc") or {}).items():
        e = ent(_resolve([k], data)[0])
        if by == "AI" and e.get("desc_src") == "人工":
            continue
        e.update(desc=str(v).strip(), desc_src=by)
        n += 1
    for k, v in (ch.get("rep") or {}).items():
        ent(_resolve([k], data)[0])["rep"] = int(v)
        n += 1
    fl = data["filtered"]
    for k in ch.get("restore_no", []):   # 页面“已过滤”里的序号
        if not 1 <= int(k) <= len(fl):
            raise UserError("已过滤里没有第 " + str(k) + " 条（共 " + str(len(fl)) + " 条）")
        ch.setdefault("restore", []).append(fl[int(k) - 1]["fid"])
    for f in ch.get("restore", []):
        if f not in mem["restore"]:
            mem["restore"].append(f)
        mem["ignore"] = [x for x in mem["ignore"] if x != f]
        n += 1
    for i in _resolve(ch.get("ignore", []), data):
        if i not in mem["ignore"]:
            mem["ignore"].append(i)
        ent(i)["exclude"] = True
        n += 1
    for grp in ch.get("merge", []):
        ids = _resolve(grp, data)
        if len(ids) >= 2:
            mem["merge"] = [g for g in mem["merge"] if not set(g) & set(ids)] + [ids]
            n += 1
    for i in _resolve(ch.get("unmerge", []), data):
        mem["merge"] = [g for g in mem["merge"] if i not in g]
        n += 1
    write_json(MEM_F, mem)
    out("已记录 " + str(n) + " 项修改，重新生成…")
    ok = pipeline([Path(x) for x in data["inputs"]], data.get("root") or None, outdir, data.get("note", ""), data.get("dirs") or {})
    sys.exit(0 if ok else 1)


def cmd_check(a):
    c = cfg()
    p = a.out or c.get("last_out")
    if not p:
        out("✗ 还没有生成过产物，先运行 start")
        sys.exit(1)
    sys.exit(0 if verify(Path(p)) else 1)


def cmd_diag(a):
    """只输出统计数字，不输出任何保单内容，可以放心发给别人看。"""
    data = read_json(Path(a.out or cfg().get("last_out") or "") / ".diffsum" / "data.json", None)
    if not data:
        raise UserError("还没有汇总过，先运行 start")
    out("diffsum " + VERSION + " · Python " + sys.version.split()[0])
    for mod in ("fitz", "docx", "openpyxl", "PIL", "tkinter"):
        try:
            __import__(mod)
            out("  " + mod + "：有")
        except ImportError:
            out("  " + mod + "：没有")
    out("文件 " + str(len(data["stats"])) + " 个，读不出 " + str(len(data["errors"])) + " 个")
    out("原始差异 " + str(sum(s["raw"] for s in data["stats"])) + " 处，剩余 " + str(sum(s["kept"] for s in data["stats"])) + " 处")
    out("再过滤：" + "，".join(WHY[k] + " " + str(sum(1 for f in data["filtered"] if f["why"] == k)) for k in WHY))
    out("Difference " + str(len(data["diffs"])) + " 个：新增 " + str(sum(1 for g in data["diffs"] if g["kind"] == "add")) + "，缺少 " +
        str(sum(1 for g in data["diffs"] if g["kind"] == "del")) + "，改变 " + str(sum(1 for g in data["diffs"] if g["kind"] == "chg")))
    out("截图：新旧两边都精确定位 " + str(sum(1 for g in data["diffs"] if g.get("shot_exact"))) + " 个，缺图或待核对 " + str(sum(1 for g in data["diffs"] if not g.get("shot_exact"))) + " 个；原因：" +
        "；".join(sorted({(g.get("shot_note") or g.get("shot_err") or "").split("。请手动截")[0][:40] for g in data["diffs"] if not g.get("shot_exact")})))
    out("PDF 复核：" + str(sum(1 for s in data["stats"] if s.get("pdf_checked"))) + " / " + str(len(data["stats"])) + " 个文件配上了新旧 PDF；旧版新版是同一份 " +
        str(sum(1 for s in data["stats"] if s.get("same_pdf"))) + " 个，可能配错 " + str(sum(1 for s in data["stats"] if s.get("pdf_warn") and not s.get("same_pdf"))) + " 个")
    out("Difference 类别：" + "，".join(CAT_NAME[k] + " " + str(sum(1 for g in data["diffs"] if g["cat"] == k)) for k in CAT_NAME))
    out("PDF 对齐确认的 Difference " + str(sum(1 for g in data["diffs"] if g.get("pdfv"))) + " / " + str(len(data["diffs"])) + "；AI 认为不是真变化、移出交付的 " +
        str(sum(1 for g in data["diffs"] if g.get("suspect"))))
    pct = lambda v: "-" if v is None else str(round(v * 100)) + "%"
    out("每个文件（原始 / 剩余 / 认出姓名数 / 旧版吻合 / 新版吻合 / 对上 PDF 真变化）：")
    for s in data["stats"][:200]:
        out("  case " + str(s["case"]) + " · " + str(s["raw"]) + " / " + str(s["kept"]) + " / " + str(s["names"]) + " / " + pct(s.get("fit_old")) + " / " + pct(s.get("fit_new")) +
            " / " + (str(s.get("pdf_units", 0)) if s.get("pdf_aligned") else "没对齐") + (" · 同一份 PDF" if s.get("same_pdf") else ""))
    for e in data["errors"]:
        out("  读不出：" + re.sub(r"[^\s：（）]+\.html?", "<文件>", e)[:160])


# ------------------------------------------------------------------ 自检：造一批模拟对比文件和新旧 PDF，验证过滤、复核、归类、截图和三份产物
def _fake_pdf(lines, path):
    import fitz
    doc, y, page = fitz.open(), 800, None
    for line in lines:
        if y > 780:
            page, y = doc.new_page(), 50
        page.insert_text((50, y), line, fontsize=10)
        y += 16
    doc.save(str(path))
    doc.close()


def _shift_html(old, new):
    """模拟同事的脚本：按位置逐行比（内容整体后移一行，每一行都会被标成差异）。"""
    rows = []
    for k in range(max(len(old), len(new))):
        o, n = (old[k] if k < len(old) else ""), (new[k] if k < len(new) else "")
        cell = lambda side, no, t: ('<td class="diff_next"></td><td class="diff_header" id="' + side + "0_" + str(no) + '">' + (str(no) if t else "") +
                                    '</td><td nowrap="nowrap">' + ('<span class="diff_chg">' + html.escape(t) + "</span>" if t else "") + "</td>")
        rows.append("<tr>" + cell("from", k + 1, o) + cell("to", k + 1, n) + "</tr>")
    return '<html><body><table class="diff" id="difflib_chg_to0__top"><tbody>' + "".join(rows) + "</tbody></table></body></html>"


def cmd_selftest(a):
    global HOME, CFG_F, MEM_F, NAMES_F
    tmp = Path(tempfile.mkdtemp(prefix="diffsum_test_"))
    HOME = tmp / "home"
    CFG_F, MEM_F, NAMES_F = HOME / "config.json", HOME / "memory.json", HOME / "names.txt"
    fill = ["Clause " + str(i) + ": the benefit described in this section is payable as stated." for i in range(1, 9)]
    prov_o, prov_n = "Extended Benefit - LBE VHIS-FPC V042024H", "Extended Benefit - LBE VHIS-FPC V112026H"
    note = "Important Notes to Policy Owner please read carefully before signing"
    C = {
        1: (["POLICY SCHEDULE", "Policy Owner: CHAN TAI MAN", "Issue Date  2026 11 06", note] + fill[:2] + [prov_o] + fill[2:4] + [prov_o] + fill[4:6] + [prov_o] +
            ["Hospital  Cash   Benefit"] + fill[6:7] + ["Premium Due 06/11/2026 HKD 1,250.00"] + fill[7:] +
            ["This policy is issued subject to the terms and conditions of the", "policy contract.", "End of schedule"],
            ["POLICY SCHEDULE", "Policy Owner: WONG SIU MING", "Issue Date  2026 11 20"] + fill[:2] + [prov_n] + fill[2:4] + [prov_n] + fill[4:6] + [prov_n] +
            ["Hospital Cash Benefit"] + fill[6:7] + ["Premium Due 20/11/2026 HKD 1,250.00"] + fill[7:] +
            ["This policy is issued subject to the terms and", "conditions of the policy contract.", "End of schedule", note]),
        2: (["POLICY SCHEDULE", "Plan Name: VHIS Flexi Plan"] + fill[:3] + [prov_o] + fill[3:6] + ["Premium Due 06/11/2026 HKD 1,250.00"] + fill[6:],
            ["POLICY SCHEDULE", "Plan Name: VHIS Flexi Plus"] + fill[:3] + [prov_n] + fill[3:6] + ["Premium Due 20/11/2026 HKD 1,350.00"] + fill[6:]),
        3: (["POLICY SCHEDULE", "Dear Mr CHAN TAI MAN,"] + fill[:4] + ["Hospital Cash Rider (HCR2)"] + fill[4:],
            ["POLICY SCHEDULE", "Dear Mr LEE KA HO,"] + fill[:4] + fill[4:]),
    }
    shift_o, shift_n = fill[:6], ["Hospital Cash Rider (HCR3) is added to this plan"] + fill[:6]   # Case 4：新版多一行，后面整体后移
    name = lambda n: "Case" + str(n) + "_PolSchedule-82600_1613391" + str(n) + "_20261125101010"
    run = tmp / "Different" / "2026-11-25_101010" / "report"
    run.mkdir(parents=True)
    for n, (o, w) in C.items():
        (run / (name(n) + "(different_after_ignore).html")).write_text(difflib.HtmlDiff(wrapcolumn=58).make_file(o, w, "old", "new"), encoding="utf-8")
    res = []
    ok = lambda nm, cond, detail="": res.append((bool(cond), nm, detail))
    files = find_html(tmp / "Different")
    ok("找到 3 个对比文件", len(files) == 3, len(files))
    diffs, filt, stats, errs = analyze_all(files, tmp / "Different", load_mem(), cfg())
    ok("没有读取错误", not errs, errs)
    W = lambda case, why, fl=None: [f for f in (fl or filt) if f["case"] == case and f["why"] == why]
    pv = next((g for g in diffs if g["cat"] == "ver"), None)
    ok("版本号变化归成一个 Difference，Sample case 1,2", pv and pv["cases"] == [1, 2], [(g["cat"], g["cases"], g["mnew"][:40]) for g in diffs])
    ok("版本号旧→新记录下来", pv and pv["pairs"] and pv["pairs"][0]["old"] == "V042024H" and pv["pairs"][0]["new"] == "V112026H", pv and pv["pairs"])
    ok("同一文件重复 3 次只算一处，合计 4 处", pv and pv["hits"] == 4 and len(pv["occ"]) == 2, pv and pv["hits"])
    ok("只差日期的行被过滤（2 处）", len(W(1, "dt")) == 2, [f["old"] for f in W(1, "dt")])
    ok("Policy Owner 后的姓名被过滤", any("Policy Owner" in f["old"] for f in W(1, "nm")), [f["old"] for f in filt if f["case"] == 1])
    ok("Dear Mr 后的姓名被过滤", any("Dear" in f["old"] for f in W(3, "nm")))
    ok("对比页内挪了位置的段落被过滤", any("Important Notes" in (f["old"] + f["new"]) for f in W(1, "mv")))
    ok("只差空格 / 断行被过滤", len(W(1, "ws")) >= 2, [f["old"] for f in W(1, "ws")])
    pm = next((g for g in diffs if "1,350.00" in g["mnew"]), None)
    ok("金额变化归为“字段值不同”，日期被替换不影响", pm and pm["cat"] == "field" and "⟨日期⟩" in pm["mold"], pm and (pm["cat"], pm["mold"]))
    ok("产品名变化不当作姓名", any("Flexi Plus" in g["mnew"] and g["cat"] == "content" for g in diffs))
    ok("新版缺少的附加险保留", any(g["kind"] == "del" and "HCR2" in g["mold"] for g in diffs))
    ok("没有多余的 Difference（应为 4 个）", len(diffs) == 4, [g["cat"] + ": " + g["mold"][:30] + " → " + g["mnew"][:30] for g in diffs])
    write_json(MEM_F, {"diff": {pv["id"]: {"title": "Provision version is different", "title_src": "AI"}}, "ignore": [], "restore": [W(1, "dt")[0]["fid"]], "merge": []})
    d2, f2, s2, _ = analyze_all(files, tmp / "Different", load_mem(), cfg())
    apply_mem(d2, load_mem())
    ok("AI 标题按变化内容带上", any(g["title"] == "Provision version is different" for g in d2))
    ok("恢复的过滤回到 Difference（且不被当成版本号）", len(d2) == 5 and len(f2) == len(filt) - 1 and sum(1 for g in d2 if g["cat"] == "ver") == 1, (len(d2), len(f2)))
    write_json(MEM_F, {})
    d3 = analyze_all(files, tmp / "Different", load_mem(), cfg())[0]
    apply_mem(d3, {"diff": {d3[0]["id"]: {"exclude": True, "suspect": "only the line break moved"}}, "ignore": [], "restore": [], "merge": []})
    ok("AI 标为不是真变化：移出交付并带原因", not d3[0]["include"] and d3[0]["suspect"] == "only the line break moved" and d3[0]["no"] is None)
    # 编号这种短文字一处删、一处加：判为位置变化
    sd0 = tmp / "Short"
    sd0.mkdir()
    sp = sd0 / "Case9_Short(different_after_ignore).html"
    sp.write_text(difflib.HtmlDiff().make_file(fill[:3] + ["13"] + fill[3:6], fill[:1] + ["13"] + fill[1:6], "old", "new"), encoding="utf-8")
    f9, l9, s9 = analyze_file(sp, "r", {}, cfg())
    ok("编号“13”挪了位置被过滤，不算差异", not f9 and len(l9) == 2 and all(x["why"] == "mv" for x in l9), ([x["mold"] + "→" + x["mnew"] for x in f9], [x["why"] for x in l9]))
    ok("一次只比一个 Case 时 Sample case 只写一次", same_cases([{"cases": [1]}, {"cases": [1]}]) and not same_cases([{"cases": [1]}, {"cases": [1, 2]}]))
    # 有 PyMuPDF：造新旧 PDF（新版文件名带 Base2_ 前缀），测 PDF 复核、截图；Case 2 故意不给 PDF
    try:
        import fitz  # noqa: F401
        has_pdf = True
    except ImportError:
        has_pdf = False
    dirs = {"old": "", "new": ""}
    if has_pdf:
        po, pn = tmp / "BAK" / "PDF" / "20261023", tmp / "sharod" / "policySchedule"
        po.mkdir(parents=True)
        pn.mkdir(parents=True)
        for n in (1, 3):
            _fake_pdf(C[n][0], po / (name(n) + ".pdf"))
            _fake_pdf(C[n][1], pn / ("Base2_" + name(n).replace("_1613391", "_9_1613391") + ".pdf"))
        _fake_pdf(shift_o, po / (name(4) + ".pdf"))
        _fake_pdf(shift_n, pn / ("Base2_" + name(4) + ".pdf"))
        (run / (name(4) + "(different_after_ignore).html")).write_text(_shift_html(shift_o, shift_n), encoding="utf-8")
        files = find_html(tmp / "Different")
        dirs = {"old": str(po), "new": str(pn)}
    outdir = tmp / "Different" / OUT_DIR_NAME / "test"
    try:
        okp = pipeline(files, tmp / "Different", outdir, "自检", dirs, log=lambda *x: None)
        ok("AI 没汇总前 check 不通过（不是最终版）", okp is False and not read_json(outdir / ".diffsum" / "manifest.json", {}).get("ai_done"))
        data = read_json(outdir / ".diffsum" / "data.json", {})
        write_json(MEM_F, {"diff": {g["id"]: {"title": "T " + str(g["no"]), "title_src": "AI"} for g in data["diffs"]}})
        okp = pipeline(files, tmp / "Different", outdir, "自检", dirs, log=lambda *x: None)
        ok("AI 汇总后三份产物都生成并通过校验", okp)
        page = (outdir / "差异汇总.html").read_text(encoding="utf-8")
        ok("页面里有全部 Difference", page.count('"title_src": "AI"') + page.count('"title_src":"AI"') >= 4 or page.count("T 1") >= 1)
        with zipfile.ZipFile(outdir / "交付文档.docx") as z:
            doc = z.read("word/document.xml").decode("utf-8")
        ok("Word 里有旧版 / 新版两栏", "Old (baseline)" in doc and "New" in doc)
        ok("Word 是横版，旧版、新版左右并排", "landscape" in doc and "<w:tbl>" in doc)
        ok("没有截图时 Word 里写明去哪截", "请手动截" in doc)
        if has_pdf:
            data = read_json(outdir / ".diffsum" / "data.json", {})
            dd, fl = data["diffs"], data["filtered"]
            ok("Base2_ 前缀的新版 PDF 能配上", sum(1 for s in data["stats"] if s.get("pdf_checked")) == 3, [(s["case"], s.get("pdf_checked")) for s in data["stats"]])
            ok("整体后移的 6 行判为位置偏移（PDF 复核）", len(W(4, "sh", fl)) == 6, [(f["old"][:20], f["new"][:20]) for f in fl if f["case"] == 4])
            ok("后移里真正多出来的一行保留为“新版新增”", any(g["kind"] == "add" and "HCR3" in g["mnew"] for g in dd), [(g["kind"], g["mnew"][:30]) for g in dd if 4 in g["cases"]])
            pv2 = next(g for g in dd if g["cat"] == "ver")
            ok("版本号变化新旧两边都精确截图", pv2.get("shot_old") and pv2.get("shot_new") and pv2.get("shot_exact"), (pv2.get("shot_err"), pv2.get("shot_note")))
            rd = next(g for g in dd if g["kind"] == "del")
            ok("新版缺少的内容：旧版框原文，新版框“这里少了”", rd.get("shot_old") and rd.get("shot_new") and rd.get("shot_exact"), (rd.get("shot_err"), rd.get("shot_note")))
            pm2 = next(g for g in dd if "1,350.00" in g["mnew"])
            ok("没有 PDF 的写明用例、文件、行号和要找的文字", "Case 2" in (pm2.get("shot_err") or "") and "第 " in pm2["shot_err"] and "Premium Due" in pm2["shot_err"], pm2.get("shot_err"))
            ok("Word 每个 Difference 另起一页", "pageBreakBefore" in doc)
            # 新旧两次选了同一个文件夹：要认出来，不能拿旧版当新版去过滤
            _, _, s3, _ = analyze_all(files, tmp / "Different", load_mem(), cfg(), {"old": pdf_index([po]), "new": pdf_index([po])})
            ok("旧版、新版选了同一个文件夹会提示", all(s.get("same_pdf") and not s.get("pdf_checked") for s in s3 if s.get("po")), [(s["case"], s.get("same_pdf")) for s in s3])
            # 新版文件夹里同时有旧版副本（同名）和真正的新版（保单号不同）：按内容配到真正的新版
            mix = tmp / "mix"
            mix.mkdir()
            _fake_pdf(C[1][0], mix / (name(1) + ".pdf"))
            _fake_pdf(C[1][1], mix / (name(1).replace("16133911", "16134034") + ".pdf"))
            st1 = {"pdf_stem": name(1), "case": 1}
            pp = pair_pdf(st1, pdf_index([mix]), _marked_lines(parse_diff_html(next(f for f in files if case_of(f) == 1))[0], "new"))
            ok("同名的旧版副本不会被当成新版", pp[0] and "16134034" in pp[0].name, pp[0] and pp[0].name)
            # 短文字“13”在保单号、别的行里也有：靠上下文定位到真正那一行
            lp = tmp / "loc.pdf"
            filler = ["Filler line number " + str(k) + " of the schedule text" for k in range(60)]
            _fake_pdf(["Policy No 16133912 issued"] + filler + ["Schedule of Benefits", "13", "Room and Board limit per day"] + filler[:10], lp)
            r1 = shoot_side(lp, "13", False, tmp / "l1.png", 0.5, ["Schedule of Benefits"], ["Room and Board limit per day"])
            r2 = shoot_side(lp, None, True, tmp / "l2.png", 0.5, ["Schedule of Benefits", "Filler line number 59 of the schedule text"], ["Room and Board limit per day"])
            ok("短文字靠上下文定位到同一处（第 2 页）", r1["page"] == 2 and r1["exact"] and r2["page"] == 2 and r2["exact"], (r1, r2))
            # 换了断行（旧版行尾 “which sets”，新版 “sets” 挪到下一行）+ 同一段里真改了一个词：断行那行过滤，只留真变化，两边截同一处、只框改的词
            wr = tmp / "Wrap"
            (wr / "run").mkdir(parents=True)
            o5 = ["POLICY SCHEDULE"] + filler[:50] + ["This Schedule forms part of the Policy which sets", "out the benefits payable under this policy and the",
                                                     "conditions that apply to each benefit.", "End of schedule"]
            n5 = ["POLICY SCHEDULE", ""] + filler[:50] + ["This Schedule forms part of the Policy which", "sets out the benefits payable under the policy and the",
                                                         "conditions that apply to each benefit.", "End of schedule"]      # 新版多一个空行：按位置比，后面每一行都错开
            nm5 = "Case5_PolSchedule-82600_16133915_20261125101010"
            (wr / "run" / (nm5 + "(different_after_ignore).html")).write_text(_shift_html(o5, n5), encoding="utf-8")
            _fake_pdf(o5, wr / "old.pdf")
            _fake_pdf(n5, wr / "new.pdf")
            (wr / "o").mkdir()
            (wr / "n").mkdir()
            (wr / "old.pdf").rename(wr / "o" / (nm5 + ".pdf"))
            (wr / "new.pdf").rename(wr / "n" / (nm5 + ".pdf"))
            px5 = {"old": pdf_index([wr / "o"]), "new": pdf_index([wr / "n"])}
            d5, l5, s5, e5 = analyze_all(find_html(wr / "run"), wr / "run", load_mem(), cfg(), px5)
            ok("多一个空行、后面整体错开：PDF 对齐后都过滤", not e5 and all(f["why"] in ("sh", "ws", "mv") for f in l5) and len(l5) >= 3, [(f["why"], f["old"][:25], f["new"][:25]) for f in l5])
            ok("断行不同（which sets / which）不算差异，只留 this → the 一处", len(d5) == 1 and "this" in d5[0]["mold"] and "the policy" in d5[0]["mnew"] and d5[0].get("pdfv"),
               [(g["kind"], g["mold"][:60], g["mnew"][:60]) for g in d5])
            if d5:
                apply_mem(d5, load_mem())
                make_shots(d5, s5, px5, wr / OUT_DIR_NAME, lambda *x: None)
                g5 = d5[0]
                u5 = _AL[g5["occ"][0]["u"][0]]["units"][g5["occ"][0]["u"][1]]
                ok("两边截同一处（同一页）、只框改了的词", g5.get("shot_exact") and g5.get("old_page") == g5.get("new_page") and u5["to"] == "this" and u5["tn"] == "the",
                   (g5.get("old_page"), g5.get("new_page"), u5["to"], u5["tn"], g5.get("shot_note")))
            # 旋转过的页面（横向表格页）：截图不能是空白
            rp = tmp / "rot.pdf"
            _fake_pdf(["Rotated page text line for the benefit table"] + filler[:5], rp)
            rd_ = fitz.open(str(rp))
            rd_[0].set_rotation(90)
            rd_.save(str(tmp / "rot2.pdf"))
            rd_.close()
            r3 = shoot_side(tmp / "rot2.pdf", "Rotated page text line for the benefit table", False, tmp / "r3.png", 0.1)
            pix = fitz.Pixmap(str(tmp / "r3.png"))
            ok("旋转过的页面截图不是空白", r3["exact"] and min(pix.samples) < 120, (r3, min(pix.samples)))
            with zipfile.ZipFile(outdir / "交付文档.docx") as z:
                sx = z.read("word/settings.xml").decode("utf-8")
            ok("Word 打开用页面视图（不用阅读视图）", 'w:view w:val="print"' in sx)
        else:
            out("（没有安装 PyMuPDF，跳过 PDF 复核和截图测试）")
    except UserError as e:
        ok("三份产物都生成（缺少库）", False, str(e))
    for good, nm, detail in res:
        out(("✓ " if good else "✗ ") + nm + ("" if good else "   ← " + str(detail)[:300]))
    bad = sum(1 for r in res if not r[0])
    out("\n" + ("全部通过" if not bad else str(bad) + " 项没通过") + "（" + str(len(res)) + " 项）· 测试文件在 " + str(tmp))
    sys.exit(1 if bad else 0)


def main():
    import argparse
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8")
        except Exception:
            pass
    ap = argparse.ArgumentParser(prog="diffsum", description="保单附表差异汇总 " + VERSION)
    sp = ap.add_subparsers(dest="cmd")
    p = sp.add_parser("start", help="汇总对比结果，产出 差异汇总.html + 交付文档.docx + 交付文档.xlsx")
    p.add_argument("--files", nargs="+", help="文件夹或文件（可多个），不给就用上次的文件夹里最新的一次运行")
    p.add_argument("--latest", type=int, default=1, help="用最新几次运行（默认 1）")
    p.add_argument("--pick", action="store_true", help="弹窗重新选对比结果所在的文件夹")
    p.add_argument("--pick-files", action="store_true", help="弹窗多选对比文件")
    p.add_argument("--old", help="旧版（基线）PDF 文件夹；不给就弹窗选")
    p.add_argument("--new", help="新版 PDF 文件夹；不给就弹窗选")
    p.add_argument("--out", help="产物放在哪（默认 <文件夹>\\差异汇总\\<运行名>）")
    p = sp.add_parser("edit", help="应用修改（页面复制来的 JSON，或 AI 写的标题/说明/合并），然后重新生成")
    p.add_argument("file", nargs="?", default="-", help="JSON 文件，- 表示从输入读取")
    p.add_argument("--out")
    for name in ("check", "diag"):
        sp.add_parser(name).add_argument("--out")
    sp.add_parser("selftest")
    sp.add_parser("where")
    a = ap.parse_args()
    if a.cmd == "where":
        out("设置：" + str(CFG_F) + "\n修改记录：" + str(MEM_F) + "\n姓名名单：" + str(NAMES_F) + "\n上次产物：" + str(cfg().get("last_out", "")))
        return
    fn = {"start": cmd_start, "edit": cmd_edit, "check": cmd_check, "diag": cmd_diag, "selftest": cmd_selftest}.get(a.cmd)
    if not fn:
        ap.print_help()
        return
    try:
        fn(a)
    except UserError as e:
        out("✗ " + str(e))
        sys.exit(2)


if __name__ == "__main__":
    main()
# ==== DIFFSUM_TOOL_END ====
```
