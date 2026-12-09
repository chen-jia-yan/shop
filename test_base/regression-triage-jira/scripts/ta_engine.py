"""分析核心：判断每个失败用例的根本原因、证据、判定等级和重跑建议。页面和命令行都只调用这里，没有第二套判断。

- 分类在 config/categories.json（名称、颜色、判别标准、默认重跑建议、处理方；code 就是 Jira 的 Root Cause 值）；
- 判断规则（关键字、弹窗清单等）在 config/rules.json 的 "rules"；提示词库（截图 / 弹窗原文 → 分类）在 "lexicon"；
- 团队自己加的规则在 config/rules.json 的 "custom"（自定义规则，优先于内置规则，见 references/maintenance.md）；
- 改了本文件的判断逻辑，运行 python scripts/ta.py check：内置样本、截图基准和全部纠错样本都要通过。

判断顺序（先命中先生效）：自定义规则 → 环境（日志）→ 环境（截图原文）→ 大面积同一报错 → 系统提示（提示词库、锁单、配置、崩溃、干扰弹窗）
→ 原生对话框 → 业务报错 → 网页弹框 → 桌面控件 → 脚本 → 断言 → 兜底。
日志和截图合起来看：日志能确认原因时以日志为准；日志只是“现象”（掩盖型、笼统报错、找不到控件……）时，截图里逐字读到的系统提示就是原因。

输入的用例字段：
    uid, run, seq, id, name, result, error, stack, exceptionRaw, pageText, screenshot, start, module, device, system,
    shots [{name, src}], 以及人工记录：obs {kind, text, by}, ocrText, seen, dataCheck, dataNote, override {cat, reason}, ai {cat, reason, quote, short},
    review {by, at}, planSet {b, note, by, at}, rerun (pass|fail), r2 {same}, parent
classify_all() 会给每个失败用例写入 auto（判断结果）、final（最终分类）、level（判定等级）、short（一句话依据）、plan（重跑建议）、grp（归组键）。
"""
from __future__ import annotations

import json
import math
import re
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RULES_FILE = ROOT / "config" / "rules.json"
DEFAULT_RULES_FILE = ROOT / "config" / "rules.default.json"
CAT_FILE = ROOT / "config" / "categories.json"


def _skill_version() -> str:
    """版本号只有一个来源：SKILL.md 的 metadata.version（页面、报告、服务都用它）。"""
    try:
        m = re.search(r'^\s*version:\s*"?([\w.\-]+)"?', (ROOT / "SKILL.md").read_text(encoding="utf-8"), re.M)
        return m.group(1) if m else "?"
    except OSError:
        return "?"


SKILL_VERSION = _skill_version()
ASSET_FILES = ("index.html", "app.css", "core.js", "home.js", "triage.js", "rerun.js", "jira.js", "config.js")


_PAGES = {}


def _pages():
    """页面只有一份：scripts/ta_assets.py（按本 skill 目录的路径加载，不会用到别处的同名文件）。返回 (FILES, 错误说明)。"""
    if not _PAGES:
        f = ROOT / "scripts" / "ta_assets.py"
        try:
            import importlib.util
            spec = importlib.util.spec_from_file_location("ta_assets", str(f))
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            _PAGES["files"], _PAGES["ver"] = dict(mod.FILES), str(getattr(mod, "VERSION", "?"))
        except Exception as e:  # noqa: BLE001  文件缺失 / 被改坏
            _PAGES["files"], _PAGES["ver"], _PAGES["err"] = {}, "", "scripts/ta_assets.py " + ("不存在" if not f.is_file() else "读不出来（" + str(e)[:80] + "）")
    return _PAGES


def asset_problems() -> list:
    """页面能不能用：ta_assets.py 在、版本和 SKILL.md 一致、文件齐全。返回空表示页面一定是这个版本。"""
    p = _pages()
    if p.get("err"):
        return [p["err"]]
    if p["ver"] != SKILL_VERSION:
        return ["scripts/ta_assets.py 是 v" + p["ver"] + "，SKILL.md 是 v" + SKILL_VERSION]
    miss = [n for n in ASSET_FILES if n not in p["files"]]
    return ["scripts/ta_assets.py 缺少 " + "、".join(miss)] if miss else []


def asset_text(name: str) -> str:
    """页面文件内容（只从 scripts/ta_assets.py 取；skill 里的 assets/ 文件夹已经不用了，留着也不会读）。"""
    f = _pages()["files"]
    if name not in f:
        raise OSError("没有页面文件 " + name + "（" + "；".join(asset_problems() or ["scripts/ta_assets.py 里没有"]) + "）")
    return f[name]


def asset_hint(bad) -> str:
    return ("页面文件和 SKILL.md 版本不一致：\n   - " + "\n   - ".join(bad) +
            "\n   处理：把新版 skill 的 scripts/ 文件夹和 SKILL.md 一起复制过来覆盖，然后重新运行。")

# ======================= 分类（config/categories.json） =======================
# 内置判断用到的 9 个 code 不要改（名称、颜色、说明随便改）；新增分类直接在文件里加
ENV, DEP, POP, SCR, DATA, VC, DEF, NAI, TBD = ("Environment", "Deployment", "Popup_Interference", "Automation_script", "Data-Issue",
                                              "Valid_Change", "PreventProdIncident", "Not-an-Issue", "TBD")
_DEFAULT_CATS = [
    {"code": ENV, "name": "环境问题", "en": "Environment issue", "color": "#6a5ae0", "owner": "测试", "rerun": "go"},
    {"code": DEP, "name": "部署问题", "en": "Deployment issue", "color": "#0e9fb5", "owner": "部署", "rerun": "fix", "jira": True},
    {"code": POP, "name": "弹窗干扰", "en": "Popup interference", "color": "#f0883e", "owner": "测试", "rerun": "go"},
    {"code": SCR, "name": "脚本问题", "en": "Automation script issue", "color": "#3b82f6", "owner": "测试", "rerun": "fix"},
    {"code": DATA, "name": "测试数据问题", "en": "Test data issue", "color": "#22a06b", "owner": "测试", "rerun": "fix"},
    {"code": VC, "name": "需求变更", "en": "Valid change", "color": "#8b5cf6", "owner": "测试", "rerun": "fix", "humanOnly": True},
    {"code": DEF, "name": "疑似产品缺陷", "en": "Prevent production incident", "color": "#e5484d", "owner": "开发", "rerun": "no", "jira": True, "humanOnly": True},
    {"code": NAI, "name": "不是问题", "en": "Not an issue", "color": "#94a3b8", "owner": "—", "rerun": "no"},
    {"code": TBD, "name": "待判断", "en": "To be determined", "color": "#a1a7b3", "owner": "待定", "rerun": "fix", "pending": True},
]
_DEFAULT_ALIAS = {"ENVIRONMENT": ENV, "POPUP_INTERFERENCE": POP, "SCRIPT_ISSUE": SCR, "TEST_DATA": DATA, "PRODUCT_DEFECT": DEF, "NEEDS_HUMAN": TBD}


def _load_cat_doc() -> dict:
    try:
        d = json.loads(CAT_FILE.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        d = {}
    items = [x for x in d.get("items") or [] if isinstance(x, dict) and x.get("code")] or _DEFAULT_CATS
    have = {x["code"] for x in items}
    items += [x for x in _DEFAULT_CATS if x["code"] not in have]   # 内置的 9 类一定存在
    return {"items": items, "alias": {**_DEFAULT_ALIAS, **(d.get("alias") or {})}, "tags": d.get("tags") or {},
            "systems": d.get("systems") or ["NBS", "LAS", "Smart", "Claims"], "platform": d.get("platform") or "TAP"}


CAT_DOC = _load_cat_doc()
CATS = {x["code"]: dict({"name": x["code"], "en": x["code"], "color": "#a1a7b3", "owner": "测试", "rerun": "fix"}, **x) for x in CAT_DOC["items"]}
CAT_ORDER = list(CATS)
ALIAS = CAT_DOC["alias"]
TAGS = CAT_DOC["tags"]
SYSTEMS = CAT_DOC["systems"]


def norm_cat(x):
    """旧版本的分类代码（ENVIRONMENT、SCRIPT_ISSUE…）换成现在的；认不出返回 None。"""
    if x in CATS:
        return x
    y = ALIAS.get(x)
    return y if y in CATS else None


def human_only(cat) -> bool:
    return bool(CATS.get(cat, {}).get("humanOnly"))


LEVELS = {"rule": "规则确认", "history": "历史确认", "ai": "AI 确认", "shot": "截图确认", "suggest": "建议", "pending": "待判断", "manual": "人工改判"}
LEVEL_COLOR = {"rule": "#22a06b", "history": "#0e9fb5", "ai": "#7c5cff", "shot": "#3b82f6", "suggest": "#e8a23a", "pending": "#a1a7b3", "manual": "#2563eb"}
QUEUE_LEVELS = ("suggest", "pending")   # 这两档要人看；其余算助手已确认

REASONS = {
    "pending_data_check": "有业务报错，等待数据核查",
    "unknown_popup": "出现不在清单中的弹窗",
    "insufficient_evidence": "没有报错信息或报错过于笼统",
    "conflicting_evidence": "证据互相矛盾",
    "no_rule_matched": "没有规则命中",
    "assertion_no_values": "断言失败但没有期望值/实际值",
    "masked_failure": "代码把“没找到”变成了空值，真实原因被掩盖",
    "control_state": "控件不可用，原因待确认",
    "generic_error": "报错过于笼统，真实原因在别处",
    "env_boundary": "处在环境中断的边界",
    "custom_rule": "自定义规则判为待判断",
}
OBS_KINDS = {
    "normal": "页面正常，要操作的控件在屏幕上，没有弹窗和报错",
    "popup": "有弹窗或对话框挡在前面",
    "blank": "页面空白、报错页或一直在加载",
    "other": "停在别的窗口或页面（上一步没生效）",
    "disabled": "要操作的控件是灰色不可用的",
    "desktop": "锁屏、黑屏或远程桌面断开",
    "unclear": "截图看不出原因",
}
CHECK_KINDS = {
    "biz": {"name": "业务报错 → 核查测试数据", "what": "到数据库或系统里查这条用例用到的数据（保单号、代理人编号、产品代码等）是否存在、状态是否符合用例前提",
            "options": {"ok": ["数据存在且状态正确", DEF], "missing": ["数据不存在", DATA], "used": ["数据已被使用", DATA], "invalid": ["数据状态不符合用例前提", DATA]}},
    "lock": {"name": "数据被占用 → 查占用来源", "what": "查这张保单/合同是被谁占用的：本批次前面失败的用例没关窗口，还是其他人、其他批次正在使用",
             "options": {"lock_prev": ["被本批次前面的用例占用（失败后没有释放）", SCR], "lock_other": ["被其他人或其他批次占用", DATA], "lock_unknown": ["查不到占用来源", DATA]}},
    "cfg": {"name": "缺少配置 → 核查部署", "what": "请开发或部署负责人确认：报错提到的配置在测试环境里是否应该存在",
            "options": {"cfg_missing": ["应该存在，但测试环境没部署", DEP], "cfg_ok": ["配置正确，系统仍然报错", DEF], "cfg_unsupported": ["本来就不支持（用例前提不成立）", SCR]}},
    "dtp": {"name": "日期问题 → 核查日期值", "what": "查脚本要设置的日期（看测试数据或脚本）和格式，以及控件允许的日期范围（例如不能早于保单生效日、不能晚于系统日期）",
            "options": {"dtp_out": ["日期值或格式不符合要求", DATA], "dtp_in": ["日期没问题，仍然设置失败", SCR]}},
    "opt": {"name": "下拉框无此选项 → 核对实际选项", "what": "手工打开这个下拉框，看实际有哪些选项：名称按需求改了、脚本写错了，还是本应有的选项不见了",
            "options": {"opt_renamed": ["选项按需求改名 / 调整了", VC], "opt_typo": ["脚本写错了选项名", SCR], "opt_missing": ["选项本应存在却没有", DEF]}},
}
DATA_CHECK = {v: o[0] for k in CHECK_KINDS.values() for v, o in k["options"].items()}
PLAN = {"go": "建议立即重跑", "fix": "处理后再重跑", "no": "不需要重跑", "other": "其他安排", "done": "已重跑"}
PLAN_COLOR = {"go": "blue", "fix": "orange", "no": "gray", "other": "purple", "done": "green"}


def _read_json(p: Path) -> dict:
    return json.loads(Path(p).read_text(encoding="utf-8-sig"))


def default_rules() -> dict:
    return _read_json(DEFAULT_RULES_FILE).get("rules", {})


def default_lexicon() -> list:
    try:
        return list(_read_json(DEFAULT_RULES_FILE).get("lexicon") or [])
    except (OSError, ValueError):
        return []


def merge_lexicon(base, team) -> list:
    """默认提示词库 + 团队的：同一条原文以团队的为准；团队标了 "off": true 的停用。"""
    out, idx = [], {}
    for x in list(base or []) + list(team or []):
        if not isinstance(x, dict) or not str(x.get("text") or "").strip():
            continue
        k = x["text"].strip().lower()
        if k in idx:
            out[idx[k]] = dict(out[idx[k]], **x)
        else:
            idx[k] = len(out)
            out.append(dict(x))
    return [dict(x, cat=norm_cat(x.get("cat")) or TBD) for x in out if not x.get("off")]


def load_rule_doc(path: str | Path | None = None) -> dict:
    """读取规则文件 → {"rules": 内置规则的关键字和数值, "custom": 自定义规则, "lexicon": 提示词库（默认 + 团队）, "teamLexicon", "changelog"}。

    rules.json 不存在时用 rules.default.json；缺少的项用默认值补上（升级后新增的规则项会自动出现）。
    """
    p = Path(path) if path else RULES_FILE
    data = _read_json(p if p.exists() else DEFAULT_RULES_FILE)
    rules = data.get("rules", data) if isinstance(data, dict) else {}
    if not isinstance(rules, dict) or "env_patterns" not in rules:
        raise ValueError(f"{p} 不是规则文件（缺少 rules）")
    base = default_rules() if DEFAULT_RULES_FILE.exists() else {}
    removed = data.get("removed") or {}
    merged = {**base, **rules}
    # 默认规则新增的关键字自动带上（升级后不用手动同步）；团队在页面上删掉的记在 "removed" 里，不再加回来
    for k, v in base.items():
        if isinstance(v, list) and isinstance(merged.get(k), list) and merged[k] is not v:
            merged[k] = list(merged[k]) + [x for x in v if x not in merged[k] and x not in (removed.get(k) or [])]
    team_lex = list(data.get("lexicon") or []) if p != DEFAULT_RULES_FILE else []
    custom = [dict(u, then=dict(u.get("then") or {}, category=norm_cat((u.get("then") or {}).get("category")) or TBD)) for u in data.get("custom") or []]
    return {"rules": merged, "custom": custom, "lexicon": merge_lexicon(default_lexicon(), team_lex), "teamLexicon": team_lex,
            "removed": removed, "changelog": list(data.get("changelog") or []), "requests": list(data.get("requests") or []) if p != DEFAULT_RULES_FILE else []}


def load_rules(path: str | Path | None = None) -> dict:
    """只取内置规则的关键字和数值（兼容旧的调用）。"""
    return load_rule_doc(path)["rules"]


# ======================= 文本工具 =======================
_rx_cache: dict = {}


def to_matcher(p: str):
    if p in _rx_cache:
        return _rx_cache[p]
    if p.startswith("re:"):
        try:
            m = re.compile(p[3:], re.I | re.A)  # 与页面（JavaScript）一致：\w \d \b 只认英文字母和数字
        except re.error:
            m = None
    else:
        m = p.lower()
    _rx_cache[p] = m
    return m


def find_any(text, lst):
    """在 text 里找第一个命中的规则项，返回 {"pattern", "hit"}。"""
    if not text:
        return None
    low = text.lower()
    for p in lst or []:
        m = to_matcher(p)
        if m is None:
            continue
        if isinstance(m, str):
            i = low.find(m)
            if i >= 0:
                return {"pattern": p, "hit": text[i:i + len(m)]}
        else:
            r = m.search(text)
            if r:
                return {"pattern": p, "hit": r.group(0)}
    return None


def has_exc(exc, lst) -> bool:
    if not exc:
        return False
    e = exc.lower()
    return any(e == x.lower() or e.endswith("." + x.lower()) for x in (lst or []))


def short_type(t: str) -> str:
    if not t:
        return ""
    p = t.split(".")
    last = p.pop()
    return p.pop() + ".error" if last == "error" and p else last


def extract_exception(text) -> str:
    if not text:
        return ""
    m = re.search(r"\b((?:[a-z_]\w*\.)*[A-Z][A-Za-z0-9]*(?:Exception|Error|Failure|Failed))\b", text, re.A)
    return m.group(1).split(".")[-1] if m else ""


def extract_alert_text(text) -> str:
    if not text:
        return ""
    m = (re.search(r"Alert\s*Text\s*[:：]\s*([^\n}]+)", text, re.I) or re.search(r"\{Alert text\s*:\s*([^}]*)\}", text, re.I)
         or re.search(r"unexpected alert open:\s*\{?([^\n}]+)", text, re.I))
    return re.sub(r"^Alert text\s*:\s*", "", m.group(1).strip(), flags=re.I) if m else ""


def extract_interceptor(text) -> str:
    if not text:
        return ""
    m = re.search(r"Other element would receive the click:\s*(<[^>]{0,400}>)", text, re.I) or \
        re.search(r"is not clickable at point[^\n]*?(<[^>]{0,400}>)", text, re.I)
    return m.group(1) if m else ""


NORMALIZERS = [
    (re.compile(r"\(Session info:[^)]*\)", re.I), ""),
    (re.compile(r"Stacktrace:[\s\S]*", re.I), ""),
    (re.compile(r"https?://\S+"), "<url>"),
    (re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", re.I | re.A), "<uuid>"),
    (re.compile(r"\b0x[0-9a-f]+\b", re.I | re.A), "<hex>"),
    (re.compile(r"\b[0-9a-f]{16,}\b", re.I | re.A), "<hex>"),
    (re.compile(r"\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}(:\d{2})?(\.\d+)?", re.A), "<time>"),
    (re.compile(r"\d+", re.A), "<n>"),
    (re.compile(r"\s+"), " "),
]


def signature(text, mx=160) -> str:
    if not text:
        return ""
    s = text
    for rx, rep in NORMALIZERS:
        s = rx.sub(rep, s)
    return s.strip().lower()[:mx]


def norm_text(s) -> str:
    """比较原文用：只留字母、数字和中文，不分大小写。"""
    return re.sub(r"[^0-9a-z㐀-鿿]+", "", str(s or "").lower())


def js_round(x: float) -> int:
    return int(math.floor(x + 0.5))


def parse_time(s):
    if not s:
        return None
    t = str(s).strip().replace("/", "-")
    for f in ("%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M"):
        try:
            return datetime.strptime(t[:25], f).timestamp()
        except ValueError:
            continue
    try:
        return datetime.fromisoformat(t).timestamp()
    except ValueError:
        return None


def seq_ranges(nums) -> str:
    """[15,16,17,19] → “15–17、19”。"""
    ns = sorted({int(n) for n in nums if str(n).lstrip("-").isdigit()})
    out, i = [], 0
    while i < len(ns):
        j = i
        while j + 1 < len(ns) and ns[j + 1] == ns[j] + 1:
            j += 1
        out.append(str(ns[i]) if i == j else str(ns[i]) + ("、" if j == i + 1 else "–") + str(ns[j]))
        i = j + 1
    return "、".join(out)


# ======================= Python 日志与异常链解析 =======================
FRAME_RE = re.compile(r'File\s+"([^"]+)",\s*line\s+(\d+),\s*in\s+([\w<>.]+)', re.A)
CHAIN_SPLIT = re.compile(r"During handling of the (?:above )?exception,? another exception occurred:?|"
                         r"The above exception was the direct cause of the following exception:?", re.I)
EXC_FIND = re.compile(r"(?:^|[\s>])((?:[A-Za-z_]\w*\.)*(?:[A-Z]\w*(?:Error|Exception|Exit|Warning|Failure|NotVisible|NotEnabled|NotFound|Interrupt)|Exception)|(?:[A-Za-z_]\w*\.)+error)(?::[ \t]?|\s*$)", re.A)
TB = "Traceback (most recent call last):"


def analyze_log(text, rules):
    if not text or not re.search(r"Traceback|During handling|Exception:|Error:", text):
        return None
    is_fw = lambda f: find_any(f["file"], rules.get("framework_paths"))
    segs = []
    for s in CHAIN_SPLIT.split(text):
        body = s
        tb = s.find(TB)
        if tb >= 0:
            body = s[tb + len(TB):]
        frames, end = [], 0
        for m in FRAME_RE.finditer(body):
            frames.append({"file": re.sub(r"\s+", "", m.group(1)), "line": int(m.group(2)), "func": m.group(3)})
            end = m.end()
        tail = body[end:]
        em = EXC_FIND.search(tail)
        typ = em.group(1) if em else ""
        msg = tail[em.end():].strip() if em else ""
        handler = any(f["func"] in (rules.get("handler_funcs") or []) for f in frames)
        segs.append({"type": typ, "msg": msg, "frames": frames, "project": [f for f in frames if not is_fw(f)],
                     "handler": handler, "exit": typ.endswith("SystemExit")})
    main = [s for s in segs if not s["handler"] and not s["exit"] and s["type"]]
    root = main[0] if main else None
    with_test = next((s for s in segs if any(re.match(r"test", f["func"], re.I) for f in s["project"])), None) or \
        next((s for s in segs if s["project"]), None)
    path = [f["func"] + "（" + re.split(r"[\\/]", f["file"])[-1] + " 第" + str(f["line"]) + "行）" for f in with_test["project"]] if with_test else []
    root_at = root["project"][-1] if root and root["project"] else None
    test_fn = ""
    if with_test:
        test_fn = next((f["func"] for f in with_test["project"] if re.match(r"test", f["func"], re.I)), "")
    first = CHAIN_SPLIT.split(text)[0]
    tbi = first.find(TB)
    if tbi >= 0:
        step_log = first[:tbi]
    else:
        em = EXC_FIND.search(first)
        step_log = first[:em.start()] if em else first
    step_log = step_log.strip()
    popup_text = None
    for s in main:
        pm = re.search(r"pop-?up error:\s*([\s\S]*)", s["msg"], re.I)
        if pm:
            popup_text = re.sub(r"\s+", " ", pm.group(1)).strip()
            break
    sys_msgs = [m.group(1) + ": " + m.group(2).strip() for m in
                re.finditer(r"(Validation Error|Error Message|Life/Asia Message)\s*:\s*(.+?)(?=\s{2,}|Traceback|$)", step_log, re.I)]
    if popup_text:
        sys_msgs.insert(0, popup_text)
    success = []
    for p in rules.get("success_marks") or []:
        h = find_any(step_log, [p])
        if h:
            success.append(h["hit"])
    wl = re.search(r"dict_keys\(\[([\s\S]*?)\]\)", text)
    windows = [x[1:-1] for x in re.findall(r"'[^']+'", wl.group(1))] if wl else []
    m1 = re.search(r"Could not find '([^']+)'", text)
    m2 = re.search(r"Can't find window ([^\n]+?)(?=\s+During|\s*$)", text)
    expect_win = (m1.group(1) if m1 else "") or (m2.group(1) if m2 else "")
    sn = [re.sub(r"^[\d/]+\s*", "", re.sub(r"^.*?finding transaction window\s*", "", m.group(1), flags=re.I)).strip()
          for m in re.finditer(r"([A-Za-z][\w/&.' -]{2,80}?)\s*\([^)]{2,30}\)\s*window wait success", step_log, re.A)]
    main_text = "\n".join([step_log] + [s["type"] + ": " + s["msg"] for s in main])
    return {
        "segs": segs, "root": root, "rootAt": root_at, "path": path, "testFn": test_fn, "stepLog": step_log,
        "popupText": popup_text, "sysMsgs": sys_msgs, "success": success, "windows": windows, "expectWin": expect_win,
        "screen": sn[0] if sn else "", "types": [s["type"] for s in main], "mainText": main_text,
        "shotFailed": any(s["handler"] and re.search(r"screen grab failed", s["msg"], re.I) for s in segs),
        "handlerErr": "；".join(s["type"] + ": " + s["msg"] for s in segs if s["handler"]),
    }


# ======================= 证据 =======================
def evidence_of(c):
    ev = []

    def add(kind, label, text, **extra):
        if text:
            ev.append(dict({"id": "E" + str(len(ev) + 1), "kind": kind, "label": label, "text": text}, **extra))

    L = c.get("L")
    if L:
        add("step", "步骤日志（失败前打印的内容）", L["stepLog"])
        sysm = [x for x in L["sysMsgs"] if x]
        if L["popupText"] is not None or L["sysMsgs"]:
            add("sys", "系统提示原文（弹窗/校验信息）", "（弹窗出现了，但脚本没有读到文字）" if L["popupText"] == "" and not sysm else "\n".join(sysm))
        if L["root"]:
            add("root", "最先发生的异常", L["root"]["type"] + (": " + L["root"]["msg"] if L["root"]["msg"] else ""))
        if L["path"]:
            add("loc", "失败位置（项目代码调用链）", " → ".join(L["path"]))
        if L["windows"]:
            add("win", "当时打开的窗口", "\n".join(L["windows"]))
        if L["handlerErr"]:
            add("handler", "失败处理过程中的异常（截图/清理）", L["handlerErr"])
        add("stack", "完整日志", "\n".join(x for x in [c.get("error"), c.get("stack")] if x))
    else:
        add("msg", "报错信息", c.get("error"))
        add("exc", "异常类型", c.get("exception"), derived=not c.get("exceptionRaw"))
        add("page", "页面/弹窗文字", c.get("pageText") or c.get("alertText"), derived=not c.get("pageText"))
        add("stack", "堆栈/日志", c.get("stack"))
    shots = c.get("shots") or []
    if shots:
        for s in shots:
            add("shot", "截图", s.get("name"), src=s.get("src"))
    else:
        add("shot", "截图（路径）", c.get("screenshot"))
    o = c.get("obs") or {}
    if o.get("by") == "自动":
        add("obs", "截图自动分析（不用 AI，按文字位置和画面判断，可能有误）", o.get("summary") or o.get("text"))
    elif o.get("kind") or o.get("text"):
        add("obs", "截图观察（AI 看图）" if o.get("by") == "AI" else "截图观察（人工记录）", (OBS_KINDS.get(o.get("kind"), "") if o.get("kind") else "") +
            (("；" if o.get("kind") else "") + "截图中的文字：" + o["text"] if o.get("text") else ""))
    if (c.get("seen") or {}).get("summary") and o.get("by") != "自动":
        add("see", "截图自动分析（不用 AI，可能有误）", c["seen"]["summary"])
    if c.get("ocrText"):
        add("ocr", "截图文字（自动识别，可能有误）", c["ocrText"])
    if c.get("rerun"):
        r2 = c.get("r2") or {}
        add("rerun", "重跑记录", ("重跑通过" if c["rerun"] == "pass" else "重跑仍失败，但报错与第一次不同（第二次已作为单独一条记录）"
                              if r2.get("same") is False else "重跑仍失败，报错与第一次相同") + ("：" + c["rerunNote"] if c.get("rerunNote") else ""))
    if c.get("parent"):
        add("rerun", "第一次执行", "这是重跑（第 2 次）的结果；第 1 次执行失败的报错与这次不同")
    if c.get("dataCheck"):
        add("data", "人工核查结果", DATA_CHECK.get(c["dataCheck"], c["dataCheck"]) + ("：" + c["dataNote"] if c.get("dataNote") else ""))
    return ev


def ev_id(ev, kind):
    return next((e["id"] for e in ev if e["kind"] == kind), None)


def check_of(c, kind):
    d = c.get("dataCheck")
    return d if d and kind in CHECK_KINDS and d in CHECK_KINDS[kind]["options"] else None


def _s(x):
    return "" if x is None else str(x)


# ======================= 提示词库（截图 / 弹窗原文 → 分类） =======================
# rules.json 的 "lexicon" 里每一条：{"id": "L7", "text": "原文片段或 re:写法", "cat": 分类, "level": "confirm" | "suggest",
#   "system": "" 表示共用 / "LAS" 只用于 LAS, "check": 可选的人工核查（CHECK_KINDS）, "short": 表格里显示的短语, "note": 说明, "by", "at"}
# 先查系统专属的，再查共用的；日志里的系统提示和截图原文都查。
def lexicon_for(lex, system) -> list:
    s = _s(system).strip().lower()
    own = [x for x in lex or [] if _s(x.get("system")).strip() and _s(x.get("system")).strip().lower() == s]
    common = [x for x in lex or [] if not _s(x.get("system")).strip()]
    return own + common


def lex_match(log_text, screen_text, lex):
    """返回 (词条, 命中的原文, 是否来自截图)；没有命中返回 None。"""
    for src, t in ((False, log_text), (True, screen_text)):
        if not t:
            continue
        for x in lex or []:
            h = find_any(t, [x["text"]])
            if h:
                return x, h["hit"], src
    return None


# ======================= 分类 =======================
def classify_core(c, ctx, rules, use_ocr):
    ev = evidence_of(c)
    E = lambda k: ev_id(ev, k)
    L = c.get("L")
    text = L["mainText"] if L else "\n".join(x for x in [c.get("error"), c.get("stack")] if x)
    exc = c.get("exception") or ""

    def out(cat, status, rule, why=None, need=None, hits=None, **extra):
        r = {"cat": cat, "status": status, "rule": rule, "why": why or [], "need": need or [], "hits": hits or [], "flags": [], "ev": ev, "screen": False}
        r.update(extra)
        return r

    any_exc = (lambda lst: any(has_exc(short_type(t), lst) or has_exc(t, lst) for t in L["types"])) if L else (lambda lst: has_exc(exc, lst))
    root_txt = L["root"]["type"] + ": " + L["root"]["msg"] if L and L["root"] else ""
    where = "，位置 " + L["rootAt"]["func"] + " 第" + str(L["rootAt"]["line"]) + "行（" + _s(E("loc")) + "）" if L and L["rootAt"] else ""
    o = c.get("obs") or {}
    manual_t = (o.get("text") or "").strip()
    obs_t = manual_t or ((c.get("ocrText") or "").strip() if use_ocr else "")
    EO = lambda: E("obs") if manual_t else E("ocr")
    who = "AI 看图读出" if o.get("by") == "AI" else "自动看图找到" if o.get("by") == "自动" else "截图识别出" if not manual_t else "人工抄下"

    # ---------- 环境（日志） ----------
    env_hit = None
    if has_exc(exc, rules.get("env_exceptions")):
        env_hit = out(ENV, "confirmed", "ENV1", ["异常类型 " + exc + " 表示浏览器/驱动/设备无法启动会话（" + _s(E("exc") or E("root")) + "）"], [], [exc])
    else:
        h = find_any(text, rules.get("env_patterns"))
        if h:
            if L:
                src = E("step") if find_any(L["stepLog"], [h["pattern"]]) else E("sys") if find_any("\n".join(L["sysMsgs"]), [h["pattern"]]) else E("root")
            else:
                src = E("msg") or E("stack")
            desk = bool(re.search(r"SetCursorPos|active desktop|DESKTOP_UNAVAILABLE", h["hit"], re.I))
            back = bool(re.search(r"transport-level|forcibly closed|network-related|Timeout expired|database", h["hit"], re.I))
            why = ["报错中出现环境类关键字“" + h["hit"] + "”（" + _s(src) + "）"]
            if desk:
                why.append("含义：执行机没有可交互的桌面（远程桌面窗口最小化、断开或锁屏时会这样），脚本无法移动鼠标、输入文字")
            elif back:
                why.append("含义：被测系统与数据库/后台服务之间的连接中断，是被测系统运行环境的问题，不是脚本问题")
            env_hit = out(ENV, "confirmed", "ENV-DESK" if desk else "ENV2", why, ["向环境负责人确认该时段执行机/服务的状态；环境恢复后重跑"], [h["hit"]],
                          groupKey="env:desktop" if desk else "env:backend-connection" if back else "env:" + h["pattern"].lower())
    # ---------- 环境（截图原文）：日志只说了现象，截图上的系统提示说明是环境 ----------
    if not env_hit and obs_t:
        h = find_any(obs_t, rules.get("env_patterns"))
        if h:
            desk = bool(re.search(r"SetCursorPos|active desktop|DESKTOP_UNAVAILABLE", h["hit"], re.I))
            env_hit = out(ENV, "confirmed", "SHOT-ENV",
                          ["截图上的系统提示“" + h["hit"] + "”（" + who + "，" + _s(EO()) + "）：" +
                           ("执行机没有可用的桌面" if desk else "被测系统和数据库/后台服务的连接中断，或服务当时不可用") + "，是环境问题",
                           "日志里的报错" + ("“" + root_txt[:80] + "”" if root_txt else "") + "只是这个问题造成的后果"],
                          ["向环境负责人确认该时段数据库/服务的状态；恢复后重跑"], [h["hit"]], screen=True,
                          groupKey="env:desktop" if desk else "env:backend-connection")
    if not env_hit and ctx["mass"].get(c["uid"]):
        m = ctx["mass"][c["uid"]]
        env_hit = out(ENV, "suspected", "ENV3", ["同一报错特征在本次运行中出现在 " + str(m["n"]) + " 个用例（占失败数 " + str(m["pct"]) + "%）" + ("，" + m["span"] if m["span"] else "")],
                      ["确认该时段环境（服务、网络、设备）是否异常；如果是同一个产品问题导致的大面积失败，请改为疑似产品缺陷"], [])
    if env_hit:
        return env_hit

    alert_text = c.get("alertText") or ""
    log_sys = "\n".join(x for x in [c.get("pageText"), alert_text] + [y for y in (L["sysMsgs"] if L else []) if y] if x)
    page_text = "\n".join(x for x in [c.get("pageText"), alert_text] + (L["sysMsgs"] if L else []) + ([obs_t] if obs_t else []) if x)
    biz_in_page = find_any(page_text, rules.get("business_errors"))
    E_sys = lambda: E("sys") or E("page") or E("msg")

    def two(lst):
        """先在日志里的系统提示找，再在截图文字里找：返回 (命中, 是否来自截图)。"""
        h = find_any(log_sys, lst)
        if h:
            return h, False
        h = find_any(obs_t, lst) if obs_t else None
        return (h, True) if h else (None, False)

    src_of = lambda scr: (who + "的截图原文，" + _s(EO())) if scr else _s(E_sys())

    # ---------- 系统提示 ----------
    if (L and (L["popupText"] is not None or L["sysMsgs"])) or obs_t or log_sys:
        if L and L["popupText"] == "" and not [x for x in L["sysMsgs"] if x] and not obs_t:
            return out(TBD, "suspected", "SYS-EMPTY", ["提交后出现了弹窗，脚本报“pop-up error”，但没有读到弹窗文字（" + _s(E("sys")) + "）"],
                       ["看截图" + ("（" + E("shot") + "）" if E("shot") else "") + "，把弹窗 / 页面上的提示原文写进截图观察（ta.py record）后会重新判断；建议修改弹窗处理函数，读取对话框内全部文字后再关闭"], [], reason="unknown_popup")
        lx = lex_match(log_sys, obs_t, ctx.get("lex"))
        if lx:
            x, hit, scr = lx
            kind = x.get("check") if x.get("check") in CHECK_KINDS else None
            k = check_of(c, kind) if kind else None
            cat = CHECK_KINDS[kind]["options"][k][1] if k else x["cat"]
            st = "confirmed" if (k or x.get("level") == "confirm") else "suspected"
            why = ["提示原文“" + hit + "”（" + src_of(scr) + "）命中提示词库 " + _s(x.get("id")) + "：" + _s(x.get("note") or CATS[x["cat"]]["name"])]
            if k:
                why.append("核查结果：" + DATA_CHECK[k] + "（" + _s(E("data")) + "）")
            need = [] if (k or st == "confirmed") else (["人工核查：" + CHECK_KINDS[kind]["what"]] if kind else ["对照截图确认；无误后点“确认”"])
            return out(cat, st, "LEX", why, need, [hit], screen=scr, lex=x.get("id"), lexShort=x.get("short") or "", ruleName=_s(x.get("short") or x.get("note") or "提示词库"),
                       groupKey="lex:" + _s(x.get("id") or x["text"]), checkKind=kind)
        lock, scr = two(rules.get("lock_messages"))
        if lock:
            k = check_of(c, "lock")
            why = ["系统提示“" + lock["hit"] + "”（" + src_of(scr) + "）：用例要用的保单/合同正被其他会话占用"]
            if k:
                why.append("核查结果：" + DATA_CHECK[k] + "（" + _s(E("data")) + "）")
            if k == "lock_prev":
                return out(SCR, "confirmed", "CHK-LOCK1", why, ["修改前面那个用例的清理步骤：失败后也要关闭窗口、释放保单"], [lock["hit"]], checkKind="lock", screen=scr)
            return out(DATA, "confirmed", "DATA-LOCK", why, [] if k else ["人工核查：查占用来源，本批次前面失败的用例有没有留下未关闭的窗口；有没有其他批次或同事同时使用这张保单"],
                       [lock["hit"]], groupKey="data:lock", checkKind="lock", screen=scr)
        cfg, scr = two(rules.get("config_messages"))
        if cfg:
            k = check_of(c, "cfg")
            why = ["系统提示“" + cfg["hit"] + "”（" + src_of(scr) + "）：被测系统缺少某项配置，多半是测试环境没部署到位"]
            if k:
                why.append("核查结果：" + DATA_CHECK[k] + "（" + _s(E("data")) + "）")
                return out(CHECK_KINDS["cfg"]["options"][k][1], "confirmed", "CHK-CFG", why, [], [cfg["hit"]], checkKind="cfg", screen=scr)
            return out(DEP, "suspected", "SYS-CFG", why, ["人工核查：这项配置在测试环境中是否应该存在。应该存在但没部署 → 部署问题；配置正确仍报错 → 疑似产品缺陷",
                                                          "如果截图上还有连接中断、数据库不可用这类提示，以截图为准（是环境问题）"], [cfg["hit"]], checkKind="cfg", screen=scr)
        crash, scr = two(rules.get("crash_messages"))
        if crash:
            return out(DEF, "suspected", "SYS-CRASH", ["被测程序弹出未处理异常对话框“" + crash["hit"] + "”（" + src_of(scr) + "）"], ["保存对话框中的异常详情，确认同样操作能否重现"], [crash["hit"]], screen=scr)
        nz = find_any(obs_t, rules.get("noise_popups")) if obs_t else None
        if nz:
            return out(POP, "confirmed", "OBS-POPN", ["截图中有弹窗，文字“" + nz["hit"] + "”在干扰弹窗清单中（" + _s(EO()) + "）"], ["给脚本加上这个弹窗的处理（出现时关闭）"], [nz["hit"]], screen=True)

    # ---------- 原生对话框 ----------
    if has_exc(exc, rules.get("alert_exceptions")):
        noise = find_any(alert_text, rules.get("noise_popups"))
        if noise:
            return out(POP, "confirmed", "POP1", ["出现原生对话框（" + _s(E("exc")) + "），文字“" + noise["hit"] + "”在干扰弹窗清单中（" + _s(E("page") or E("msg")) + "）"], [], [noise["hit"]])
        if not find_any(alert_text, rules.get("business_errors")):
            return out(TBD, "suspected", "POP1-未知", ["出现原生对话框（" + _s(E("exc")) + "）" + ("，文字为“" + alert_text + "”" if alert_text else "，但报错里没有带出弹窗文字")],
                       ["判断这个弹窗是干扰还是业务报错，并补充到“配置 → 判断依据 → 新增依据”"], [alert_text] if alert_text else [], reason="unknown_popup")

    # ---------- 业务报错 ----------
    is_assert = has_exc(exc, rules.get("assertion_exceptions"))
    biz = biz_in_page or (find_any(c.get("error"), rules.get("business_errors")) if (is_assert or not exc) else None)
    if biz:
        src = (E("page") or E("sys") or EO()) if biz_in_page else (E("msg") or E("root"))
        k = check_of(c, "biz")
        if k == "ok":
            return out(DEF, "confirmed", "BIZ2", ["出现业务报错“" + biz["hit"] + "”（" + _s(src) + "）", "数据已核查且正常（" + _s(E("data")) + "），系统仍报错"], [], [biz["hit"]], checkKind="biz")
        if k:
            return out(DATA, "confirmed", "BIZ1", ["出现业务报错“" + biz["hit"] + "”（" + _s(src) + "）", "数据核查结果：" + DATA_CHECK[k] + "（" + _s(E("data")) + "）"], [], [biz["hit"]], checkKind="biz")
        return out(TBD, "suspected", "BIZ3", ["出现业务报错“" + biz["hit"] + "”（" + _s(src) + "）", "只凭报错文字分不清是测试数据问题还是系统问题"],
                   ["人工核查：查这条用例用到的数据，选择核查结果后会自动重新分类"], [biz["hit"]], reason="pending_data_check", checkKind="biz")

    # ---------- 网页弹框 ----------
    clickish = has_exc(exc, rules.get("intercept_exceptions")) or has_exc(exc, rules.get("locator_exceptions"))
    noise_in_page = find_any(c.get("pageText"), rules.get("noise_popups"))
    if noise_in_page and clickish:
        return out(POP, "confirmed", "POP2", ["失败时页面上有弹框，文字“" + noise_in_page["hit"] + "”在干扰弹窗清单中（" + _s(E("page")) + "）",
                                              "异常类型 " + exc + " 属于点击/定位失败（" + _s(E("exc")) + "）"], [], [noise_in_page["hit"]])
    if has_exc(exc, rules.get("intercept_exceptions")):
        el = extract_interceptor(text)
        kw = find_any(el, rules.get("overlay_keywords")) if el else None
        why = ["点击被其他元素挡住（" + _s(E("exc")) + "）"]
        if el:
            why.append("挡住点击的元素：" + el[:160] + ("，包含弹框特征“" + kw["hit"] + "”" if kw else ""))
        return out(POP, "suspected", "POP3" if kw else "POP3-弱", why,
                   ["看截图" + ("（" + E("shot") + "）" if E("shot") else "") + "确认遮挡物是什么：弹窗、加载遮罩，还是页面布局变化（布局变化应改为脚本问题）"], [kw["hit"]] if kw else [])

    # ---------- 桌面端（pywinauto）与 Python 日志 ----------
    if L and L["root"]:
        done = "步骤日志显示业务操作已经成功（“" + L["success"][0] + "”，" + _s(E("step")) + "），失败发生在之后的结果校验阶段" if L["success"] else ""
        shot = "（" + E("shot") + "）" if E("shot") else "（当前没有截图）"
        extra = {"phase": "verify"} if done else {}
        mk = find_any(root_txt, rules.get("masked_patterns"))
        if mk:
            line = re.split(r"[\\/]", L["rootAt"]["file"])[-1] + " 第" + str(L["rootAt"]["line"]) + "行" if L["rootAt"] else "报错所在行"
            return out(TBD, "suspected", "MASK1",
                       ["最先发生的异常是 " + L["root"]["type"] + "：" + L["root"]["msg"][:120] + where,
                        "含义：前一步查找控件/窗口/数据时没找到，函数返回了 " + ("None" if "NoneType" in mk["hit"] else "False") + "，代码没有检查就继续使用，才出现这个报错。真实原因是“前一步没找到什么”，报错没有说"],
                       ["看失败时截图" + shot + "：有没有弹窗或系统报错挡住、要找的控件是否在屏幕上、页面是否停在别的界面；截图上的提示原文就是原因",
                        "打开 " + line + "，看这一行用的变量来自哪个查找函数，查的是哪个控件/数据",
                        "建议修改脚本：查找函数找不到时直接抛出带控件名称的异常，不要返回 False/None"], [mk["hit"]], reason="masked_failure", **extra)
        if any_exc(rules.get("desk_ambiguous")):
            return out(SCR, "confirmed", "DSK-AMB", ["异常 ElementAmbiguousError：定位条件同时匹配到多个控件（" + _s(E("root")) + "）" + where] + ([done] if done else []),
                       ["定位条件需要改得更精确（加上所在窗口、控件类型或序号）", "同时检查是否有前面用例留下的窗口没关，导致出现了多个同名控件"], [], **extra)
        opt = find_any(root_txt, rules.get("desk_option_missing"))
        if opt:
            k = check_of(c, "opt")
            why = ["下拉框里没有脚本要选的选项：" + opt["hit"] + "（" + _s(E("root")) + "）" + where] + ([done] if done else [])
            if k:
                why.append("核对结果：" + DATA_CHECK[k] + "（" + _s(E("data")) + "）")
                return out(CHECK_KINDS["opt"]["options"][k][1], "confirmed", "CHK-OPT", why, [], [opt["hit"]], checkKind="opt", **extra)
            return out(SCR, "suspected", "DSK-OPT", why,
                       ["人工核对：手工打开这个下拉框看实际选项。脚本写错 → 脚本问题；按需求改名了 → 需求变更；本应有却没有 → 疑似产品缺陷",
                        "建议脚本报错时把下拉框里的全部选项一起打印出来"], [opt["hit"]], checkKind="opt", **extra)
        dtp = find_any(root_txt, rules.get("desk_datetime"))
        if dtp:
            k = check_of(c, "dtp")
            why = ["日期控件设置失败：“" + dtp["hit"] + "”（" + _s(E("root")) + "）" + where]
            if k:
                why.append("核查结果：" + DATA_CHECK[k] + "（" + _s(E("data")) + "）")
                return out(CHECK_KINDS["dtp"]["options"][k][1], "confirmed", "CHK-DTP", why, [], [dtp["hit"]], checkKind="dtp", **extra)
            return out(SCR, "suspected", "DSK-DTP", why, ["人工核查：记录脚本要设置的日期值和控件允许的范围：超出范围或格式不对 → 测试数据问题；在范围内仍失败 → 脚本问题", "建议脚本报错时打印要设置的日期"],
                       [dtp["hit"]], checkKind="dtp", **extra)
        if any_exc(rules.get("desk_not_enabled")):
            return out(TBD, "suspected", "DSK-DIS", ["要点击/输入的控件处于不可用（灰色）状态：ElementNotEnabled（" + _s(E("root")) + "）" + where],
                       ["看截图" + shot + "确认是哪个按钮不可用、界面上有没有提示", "按钮不可用通常是时机或前置条件：前面漏了步骤 / 点得太早 → 脚本问题；数据不满足 → 测试数据问题；条件都满足仍不可用 → 疑似产品缺陷"],
                       [], reason="control_state", **extra)
        if any_exc(rules.get("desk_not_visible")):
            return out(SCR, "suspected", "DSK-VIS", ["控件存在但不可见：ElementNotVisible（" + _s(E("root")) + "）" + where],
                       ["看截图" + shot + "：有没有系统报错框挡在前面（有就以报错为准）、控件所在的页签/区域是否没切换过去、窗口是否被最小化", "界面正常但控件被隐藏 → 可能是被测系统界面改了，需要确认"], [], **extra)
        nf = any_exc(rules.get("desk_not_found")) or find_any(root_txt, rules.get("desk_not_found"))
        if nf:
            why = ["找不到窗口或控件" + ("“" + L["expectWin"] + "”" if L["expectWin"] else "") + "（" + _s(E("root")) + "）" + where]
            if done:
                why.append(done)
            return out(TBD, "suspected", "DSK-NF", why,
                       ["看截图" + shot + "确认当时屏幕上是什么窗口：目标窗口没打开 → 前一步操作没生效（先重跑）；打开了但名称不同 → 脚本问题；出现了别的对话框 → 按对话框文字判断",
                        "如果日志里列出了当时打开的窗口，检查有没有前面用例留下的窗口"], [], reason="insufficient_evidence", **extra)
        if L["root"]["type"] == "Exception" and not find_any(L["root"]["msg"], list(rules.get("business_errors") or []) + ["not found"]):
            return out(TBD, "suspected", "GEN1", ["报错只说明“" + L["root"]["msg"][:100] + "”（" + _s(E("root")) + "），没有说明原因" + where],
                       ["看步骤日志" + ("（" + E("step") + "）" if E("step") else "") + "最后几行和截图" + shot + "，找系统给出的提示；截图上的提示原文就是原因"], [], reason="generic_error")

    # ---------- 脚本问题 ----------
    if has_exc(exc, rules.get("invalid_selector")):
        return out(SCR, "confirmed", "SCR2", ["定位表达式本身写错（" + _s(E("exc")) + "）"], [], [exc])
    if has_exc(exc, rules.get("code_errors")):
        in_test = find_any(c.get("stack") or c.get("error"), rules.get("test_code_paths"))
        return out(SCR, "confirmed" if in_test else "suspected", "SCR3",
                   ["测试代码运行时错误 " + exc + "（" + _s(E("exc")) + "）"] + (["堆栈中出现测试代码路径“" + in_test["hit"] + "”（" + _s(E("stack")) + "）"] if in_test else []),
                   [] if in_test else ["堆栈中没有找到测试代码路径，也可能是被测系统返回了异常数据，请看堆栈确认出错位置"], [exc])
    if has_exc(exc, rules.get("locator_exceptions")):
        return out(SCR, "suspected", "SCR1", ["找不到元素/等待超时（" + _s(E("exc")) + "），没有弹框文字和业务报错证据"],
                   ["看截图" + ("（" + E("shot") + "）" if E("shot") else "，当前没有截图") + "：页面正常、只是元素变了 → 脚本问题（按需求改的 → 需求变更）；页面空白、报错、缺少整块内容 → 疑似产品缺陷；页面上有弹窗 → 弹窗干扰"], [exc])

    # ---------- 断言 ----------
    if is_assert:
        ea = find_any(c.get("error"), rules.get("expected_actual"))
        if ea:
            return out(DEF, "suspected", "AST1", ["断言失败且有明确的期望值与实际值（" + _s(E("msg")) + "）"], ["对照当前需求确认期望值是否过时：过时 → 需求变更（改脚本）；没过时 → 疑似产品缺陷"], [ea["hit"]])
        return out(TBD, "suspected", "AST2", ["断言失败，但没有期望值和实际值（" + _s(E("msg")) + "）"], ["查看日志确认断言的内容"], [], reason="assertion_no_values")

    if not c.get("error") and not c.get("stack"):
        return out(TBD, "suspected", "NONE", ["没有报错信息"], ["查看原始日志或截图"], [], reason="insufficient_evidence")
    return out(TBD, "suspected", "NONE", ["没有规则命中" + ("（异常类型 " + exc + "）" if exc else "")], ["人工判断后可在“规则配置”中补充提示词或自定义规则"], [], reason="no_rule_matched")


# 已经有具体原因的规则，截图现象（页面正常 / 停在别处……）不再改写它
OBS_SKIP = re.compile(r"^(BIZ|SYS-CFG|SYS-CRASH|DATA-LOCK|CHK|OBS-POPN|AST|LEX|SHOT-ENV|DSK-OPT|DSK-DTP)")


# ======================= 自定义规则（团队自己维护，优先于内置规则） =======================
# rules.json 的 "custom" 里每一条：
#   {"id": "U1", "enabled": true, "name": "规则名称",
#    "when": {"in": ["log", "popup", "screenshot"],   在哪些文字里找（默认 log + popup）
#             "any": [...], "all": [...], "none": [...],   任一出现 / 全部出现 / 都不能出现（写法同其他规则，re: 开头是模糊匹配）
#             "exceptions": [...]},                      异常类型（可选）
#    "then": {"category": "Data-Issue", "status": "confirmed" | "suspected", "brief": "一句话结论", "need": "下一步", "rerun": "go|fix|no"},
#    "note": "为什么加这条", "by": "维护人", "at": "日期"}
CUSTOM_SOURCES = {"log": "日志和报错", "popup": "弹窗和系统提示（含截图观察里的原文）", "screenshot": "截图文字（自动识别）"}


def _custom_texts(c, use_ocr):
    L = c.get("L") or {}
    o = c.get("obs") or {}
    return {
        "log": "\n".join(x for x in [c.get("error"), c.get("stack"), c.get("exceptionRaw")] if x),
        "popup": "\n".join(x for x in [c.get("pageText"), c.get("alertText")] + list(L.get("sysMsgs") or []) + [o.get("text")] if x),
        "screenshot": (c.get("ocrText") or "") if use_ocr else "",
    }


def custom_match(c, custom, use_ocr):
    """返回第一条命中的自定义规则 (rule, hits, sources)，没有命中返回 None。"""
    if not custom:
        return None
    T = _custom_texts(c, use_ocr)
    L = c.get("L") or {}
    excs = [x for x in [c.get("exception")] + [short_type(t) for t in L.get("types") or []] if x]
    for u in custom:
        if not u.get("enabled", True):
            continue
        w = u.get("when") or {}
        src = [s for s in (w.get("in") or ["log", "popup"]) if s in T]
        if use_ocr and "screenshot" not in src:
            continue
        text = "\n".join(T[s] for s in src if T[s])
        any_l, all_l, none_l, exc_l = w.get("any") or [], w.get("all") or [], w.get("none") or [], w.get("exceptions") or []
        if not (any_l or all_l or exc_l):
            continue
        hits = []
        if any_l:
            h = find_any(text, any_l)
            if not h:
                continue
            hits.append(h["hit"])
        miss = False
        for p in all_l:
            h = find_any(text, [p])
            if not h:
                miss = True
                break
            hits.append(h["hit"])
        if miss or (none_l and find_any(text, none_l)):
            continue
        if exc_l:
            e = next((x for x in excs if has_exc(x, exc_l)), None)
            if not e:
                continue
            hits.append(e)
        return u, hits, [s for s in src if T[s]]
    return None


def custom_result(c, u, hits, srcs, from_ocr):
    ev = evidence_of(c)
    E = lambda k: ev_id(ev, k)
    th = u.get("then") or {}
    cat = norm_cat(th.get("category")) or TBD
    status = "suspected" if from_ocr else ("confirmed" if th.get("status") == "confirmed" else "suspected")
    name = u.get("name") or u.get("id")
    where = {"log": E("step") or E("root") or E("msg") or E("stack"), "popup": E("sys") or E("page") or E("obs"), "screenshot": E("ocr")}
    ids = "、".join(dict.fromkeys(x for x in (where.get(s) for s in srcs) if x))
    why = ["命中自定义规则 " + _s(u.get("id")) + "“" + _s(name) + "”：出现“" + "”、“".join(_s(h) for h in hits[:3]) + "”" + ("（" + ids + "）" if ids else "")]
    if u.get("note"):
        why.append("规则说明：" + _s(u["note"]) + ("（" + _s(u.get("by")) + "）" if u.get("by") else ""))
    if from_ocr:
        why.append("命中的文字来自截图自动识别（" + _s(E("ocr")) + "），识别可能有误")
    need = ([th["need"]] if th.get("need") else []) + (["打开截图核对识别出的文字"] if from_ocr else [])
    return {"cat": cat, "status": status, "rule": _s(u.get("id")), "why": why, "need": need, "hits": hits, "flags": [], "ev": ev, "screen": "popup" in srcs and bool((c.get("obs") or {}).get("text")),
            "custom": True, "ruleName": _s(name), "customBrief": _s(th.get("brief")), "customRerun": th.get("rerun"),
            "reason": "custom_rule" if cat == TBD else None, "ocr": from_ocr, "groupKey": "custom:" + _s(u.get("id"))}


def validate_custom(items) -> list[str]:
    """检查自定义规则的写法，返回问题清单（空表示没有问题）。"""
    errs, ids = [], set()
    for i, u in enumerate(items or [], 1):
        tag = "第 " + str(i) + " 条（" + _s(u.get("id") or "无编号") + "）"
        uid = _s(u.get("id"))
        if not re.fullmatch(r"U\d+", uid):
            errs.append(tag + "：编号要写成 U 加数字，例如 U3")
        elif uid in ids:
            errs.append(tag + "：编号重复")
        ids.add(uid)
        w, th = u.get("when") or {}, u.get("then") or {}
        if not (w.get("any") or w.get("all") or w.get("exceptions")):
            errs.append(tag + "：至少要填一个条件（任一出现 / 全部出现 / 异常类型）")
        for k in ("any", "all", "none", "exceptions"):
            for p in w.get(k) or []:
                if not isinstance(p, str) or not p.strip():
                    errs.append(tag + "：条件里有空白项")
                elif p.startswith("re:"):
                    try:
                        re.compile(p[3:])
                    except re.error as e:
                        errs.append(tag + "：模糊匹配写法有误“" + p + "”（" + str(e) + "）")
                elif len(p.strip()) < 3:
                    errs.append(tag + "：条件“" + p + "”太短，容易误命中，至少写 3 个字")
        if any(s not in CUSTOM_SOURCES for s in w.get("in") or []):
            errs.append(tag + "：查找范围只能是 " + "、".join(CUSTOM_SOURCES))
        if not norm_cat(th.get("category")):
            errs.append(tag + "：分类不正确")
        if th.get("rerun") and th["rerun"] not in ("go", "fix", "no"):
            errs.append(tag + "：重跑建议只能是 go / fix / no")
    return errs


# ======================= 新增依据：一句话描述 → 提示词库词条 =======================
# 页面“判断依据 → 新增依据”只让人写一句话，例如：
#   LAS 弹窗提示 “Policy is being edited by batch” 时，判为测试数据问题
# 能读出【原文】和【分类】的，直接变成一条提示词库词条（不用 AI，马上生效）；读不出的存成“待转换”，
# 由 AI 在下次分析时用 ta.py basis 转成规则（或交给人补全）。
BASIS_CAT_WORDS = [  # 先长后短，避免“数据问题”先命中“问题”
    ("疑似产品缺陷", DEF), ("产品缺陷", DEF), ("系统缺陷", DEF), ("缺陷", DEF), ("bug", DEF), ("生产问题", DEF),
    ("需求变更", VC), ("需求改", VC), ("需求调整", VC),
    ("测试数据问题", DATA), ("数据问题", DATA), ("测试数据", DATA), ("数据被占用", DATA),
    ("弹窗干扰", POP), ("干扰弹窗", POP), ("弹窗问题", POP),
    ("脚本问题", SCR), ("自动化脚本", SCR), ("脚本", SCR),
    ("部署问题", DEP), ("没部署", DEP), ("未部署", DEP), ("部署", DEP), ("配置缺失", DEP),
    ("环境问题", ENV), ("环境不可用", ENV), ("环境", ENV),
    ("不是问题", NAI), ("不算问题", NAI), ("偶发", NAI),
    ("待判断", TBD),
]
_BASIS_QUOTES = [r"“([^”]{3,300})”", r"「([^」]{3,300})」", r"『([^』]{3,300})』", r"\"([^\"]{3,300})\"", r"‘([^’]{3,300})’"]
_BASIS_SUGGEST = re.compile(r"建议|可能|疑似|要人|人工确认|需确认|需要确认|待确认|先看|核对|核查")


def parse_basis(text: str, systems=None) -> dict:
    """一句话描述 → {"ok", "item"(提示词库词条), "quote", "cat", "level", "system", "missing": [缺什么]}。只做确定的识别，认不准就不猜。"""
    t = _s(text).strip()
    systems = list(systems or SYSTEMS)
    quote = ""
    for rx in _BASIS_QUOTES:
        qs = [q.strip() for q in re.findall(rx, t) if len(q.strip()) >= 6]
        if qs:
            quote = max(qs, key=len)
            break
    if not quote:
        # 没加引号时：取最长的一段英文原文（至少 3 个词），例如 Policy is being edited by batch
        segs = [m.group(0).strip(" .,:;-") for m in re.finditer(r"[A-Za-z][A-Za-z0-9 '_\-.:/()\[\]#=]{7,300}", t)]
        segs = [x for x in segs if len(x.split()) >= 3 and not re.fullmatch(r"(?i)(nbs|las|smart|claims)( .*)?", x)]
        quote = max(segs, key=len) if segs else ""
    rest = t.replace(quote, " ") if quote else t
    low = rest.lower()
    cat = None
    # 有“判为 / 归为 / 算 / 属于 / 是”时，取它后面的第一个分类；否则全文只能认出一个分类才算
    m = re.search(r"(判为|判成|归为|归到|归类为|算作|算成|属于|定为|分类为|分类是|就是)", rest) or re.search(r"(算|是)", rest)
    scope = rest[m.end():] if m else rest
    found = []
    for w, k in BASIS_CAT_WORDS:
        i = scope.lower().find(w.lower())
        if i >= 0:
            found.append((i, -len(w), k))
    for code in CATS:
        i = scope.find(code)
        if i >= 0:
            found.append((i, -len(code), code))
    if found:
        found.sort()
        cat = found[0][2] if m else (found[0][2] if len({f[2] for f in found}) == 1 else None)
    system = next((s for s in systems if re.search(r"(?<![A-Za-z])" + re.escape(s) + r"(?![A-Za-z])", rest, re.I)), "")
    if re.search(r"所有系统|全部系统|通用", rest):
        system = ""
    level = "suggest" if _BASIS_SUGGEST.search(low) or (cat and human_only(cat)) else "confirm"
    missing = []
    if not quote:
        missing.append("系统提示的原文（照抄，至少 6 个字，最好加引号）")
    if not cat:
        missing.append("判为哪一类（例如：判为部署问题）")
    item = None
    if quote and cat:
        item = {"text": quote, "cat": cat, "level": level}
        if system:
            item["system"] = system
        item["short"] = re.sub(r"\s+", " ", quote)[:24]
        item["desc"] = t
    return {"ok": bool(item), "item": item, "quote": quote, "cat": cat, "level": level, "system": system, "missing": missing}


def validate_lexicon(items) -> list[str]:
    errs, ids = [], set()
    for i, x in enumerate(items or [], 1):
        tag = "第 " + str(i) + " 条（" + _s(x.get("id") or "无编号") + "）"
        t = _s(x.get("text")).strip()
        if x.get("id"):
            if x["id"] in ids:
                errs.append(tag + "：编号重复")
            ids.add(x["id"])
        if not t:
            errs.append(tag + "：原文不能为空")
        elif t.startswith("re:"):
            try:
                re.compile(t[3:])
            except re.error as e:
                errs.append(tag + "：模糊匹配写法有误（" + str(e) + "）")
        elif len(t) < 6:
            errs.append(tag + "：原文“" + t + "”太短，容易误命中，至少写 6 个字")
        if not norm_cat(x.get("cat")):
            errs.append(tag + "：分类不正确")
        if x.get("level") not in ("confirm", "suggest"):
            errs.append(tag + "：判定只能是 confirm（直接确认）或 suggest（建议）")
        if x.get("check") and x["check"] not in CHECK_KINDS:
            errs.append(tag + "：人工核查只能是 " + "、".join(CHECK_KINDS))
    return errs


def _name_of(r):
    return RULE_NAMES.get(r["rule"], r.get("ruleName") or r["rule"])


def classify(c, ctx, rules, custom=None):
    o = c.get("obs") or {}
    seen = c.get("seen") or {}
    if not (o.get("kind") or o.get("text")) and (seen.get("kind") or seen.get("text")):
        return _classify_seen(c, ctx, rules, custom, seen)
    r = _classify(c, ctx, rules, custom)
    # AI 看图写的截图观察：
    #   日志已能确认原因 → 以日志为准；
    #   AI 逐字读出的提示原文命中原因级清单（环境、提示词库直接确认、锁单、干扰弹窗）→ “AI 确认”；
    #   只是现象（页面正常、停在别处、控件灰色……）→ “建议”，一键确认。
    if o.get("by") == "AI" and (o.get("kind") or o.get("text")):
        r0 = _classify(dict(c, obs=None), ctx, rules, custom)
        if (r0["cat"], r0["rule"]) != (r["cat"], r["rule"]):
            if r0["status"] == "confirmed" and r0["cat"] != TBD:
                r0["why"] = r0["why"] + ["AI 看图提示可能是另一种情况：" + _name_of(r) + "（" + _s(ev_id(r0["ev"], "obs")) + "）。日志证据已能确认，保持原判断；如截图与日志矛盾请人工确认"]
                return r0
            r["flags"] = r["flags"] + ["AI 看图"]
            note = "截图观察是 AI 看图写的（" + _s(ev_id(r["ev"], "obs")) + "）；不看截图时判断为：" + _name_of(r0)
            if r["status"] == "confirmed" and r.get("screen"):
                r.update(src="ai", why=r["why"] + [note])
            else:
                r.update(status="suspected", why=r["why"] + [note], need=r["need"] + ["打开截图核对 AI 的描述，无误后点“确认”"])
    return r


def _classify_seen(c, ctx, rules, custom, seen):
    """没有人工 / AI 的截图观察时，用自动看图（ta_shot）的结果当作截图观察再判一次。
    截图证据明确（文字来自找到的弹窗本身，或锁屏 / 黑屏画面）、规则给出确认结论、且和日志不矛盾 → “截图确认”；其余“建议”。"""
    r0 = _classify(c, ctx, rules, custom)
    obs = {"kind": seen.get("kind"), "text": seen.get("text"), "by": "自动", "summary": seen.get("summary"), "sim": (seen.get("base") or {}).get("sim")}
    r1 = _classify(dict(c, obs=obs), ctx, rules, custom)
    if (r1["cat"], r1["rule"]) == (r0["cat"], r0["rule"]):
        return r0
    id_o, was = ev_id(r1["ev"], "obs"), _name_of(r0)
    if r0["status"] == "confirmed" and r0["cat"] != TBD:
        r0["why"] = r0["why"] + ["自动看图提示可能是另一种情况：" + _name_of(r1) + "（" + _s(ev_id(r0["ev"], "see")) + "）。日志证据已能确认，保持原判断；如截图与日志矛盾请人工确认"]
        return r0
    r1["seen"], r1["flags"] = True, r1["flags"] + ["自动看图"]
    if seen.get("strong") and r1["status"] == "confirmed":
        src = "截图里找到了弹窗，文字取自弹窗本身" if seen.get("kind") == "popup" else "截图是锁屏 / 黑屏画面"
        r1["src"] = "shot"
        r1["why"] = r1["why"] + ["依据自动看图（" + _s(id_o) + "）：" + src + "，和日志不矛盾，直接确定。只看日志时判断为：" + was]
    else:
        r1.update(status="suspected", ocr=True, why=r1["why"] + ["这个判断用到了自动看图的结果（" + _s(id_o) + "），可能有误；只看日志时判断为：" + was],
                  need=["打开截图核对自动看图的结果；无误后点“确认”"] + r1["need"])
    return r1


def _classify(c, ctx, rules, custom=None):
    # 自定义规则优先：先只看日志和弹窗文字；人工记录（截图观察）也在弹窗文字里
    m = custom_match(c, custom, False)
    if m:
        return custom_result(c, *m, False)
    r = classify_core(c, ctx, rules, False)
    o = c.get("obs") or {}
    # 截图自动识别的文字：只在没有人工记录时使用；结论变了就降为“建议”
    if c.get("ocrText") and not o.get("text"):
        m2 = custom_match(c, custom, True)
        if m2 and not (r["status"] == "confirmed" and r["cat"] != TBD):
            return custom_result(c, *m2, True)
        r2 = classify_core(c, ctx, rules, True)
        if r2["cat"] != r["cat"] or r2["rule"] != r["rule"]:
            id_o, was = ev_id(r2["ev"], "ocr"), _name_of(r)
            if r["status"] == "confirmed" and r["cat"] != TBD:
                r["why"] = r["why"] + ["截图识别的文字提示可能是另一种情况：" + _name_of(r2) + "（" + _s(id_o) + "）。日志证据已能确认，保持原判断；如截图与日志矛盾请人工确认"]
            else:
                r2.update(status="suspected", ocr=True, why=r2["why"] + ["这个判断用到了截图自动识别的文字（" + _s(id_o) + "），识别可能有误；只看日志时判断为：" + was],
                          need=["打开截图核对识别出的文字；无误后点“确认”"] + r2["need"])
                r = r2
    if not o.get("kind") or o["kind"] == "unclear" or (r["status"] == "confirmed" and r["cat"] != TBD) or OBS_SKIP.search(r["rule"]):
        return r
    E, was = ev_id(r["ev"], "obs"), "（规则原本判断：" + _name_of(r) + "）"

    def setr(cat, status, rule, why, need, **extra):
        r.update(cat=cat, status=status, rule=rule, why=[why + "（" + _s(E) + "）" + was] + r["why"], need=need,
                 reason=(r.get("reason") or "insufficient_evidence") if cat == TBD else None, checkKind=None, screen=False)
        r.update(extra)
        return r

    T = "“" + re.sub(r"\s+", " ", o["text"])[:60] + "”" if o.get("text") else ""
    k = o["kind"]
    if o.get("by") == "自动" and k == "normal":
        return setr(SCR, "suspected", "SHOT-SAME", "自动对比：失败截图和这个用例的正常截图基本一致（相似度 " + str(int(round((o.get("sim") or 0) * 100))) + "%），没有弹窗、没有新出现的文字，页面看起来正常",
                    ["对照截图核对脚本的定位条件（窗口标题、控件名称、序号）；如果是业务结果不对（例如金额），请改为疑似产品缺陷"])
    if o.get("by") == "自动" and k == "blank":
        return setr(ENV, "suspected", "SHOT-BLANK", "自动看图：截图上页面没有显示出内容（白屏、纯色或一直在加载）", ["先重跑：重跑通过 → 环境偶发；重跑仍是空白 → 改为疑似产品缺陷，手工打开同一页面确认能否重现"])
    if k == "normal":
        return setr(SCR, "confirmed", "OBS-OK", "看截图：页面正常，没有弹窗和系统报错，要操作的控件就在屏幕上，排除了环境和弹窗，是脚本没有找到或没有操作到它",
                    ["对照截图核对脚本的定位条件（窗口标题、控件名称、序号）和取控件的逻辑，改好后重跑验证"])
    if k == "popup":
        if T:
            return setr(TBD, "suspected", "OBS-POPU", "截图中有弹窗挡在前面，文字" + T + "不在任何清单中", ["判断这个弹窗是干扰（与被测功能无关）还是系统报错，然后在“配置 → 判断依据 → 新增依据”里补上，以后会自动判断"], reason="unknown_popup")
        return setr(POP, "suspected", "OBS-POP", "截图中有弹窗挡在前面", ["把弹窗上的文字写进截图观察（ta.py record），会判断它是干扰还是系统报错"])
    if k == "blank":
        return setr(DEF, "suspected", "OBS-BLANK", "截图中页面没有正常显示（空白、报错页或一直在加载）", ["手工打开同一页面确认能否重现：能重现 → 提缺陷；不能重现 → 重跑确认是否偶发"])
    if k == "other":
        return setr(SCR, "suspected", "OBS-OTHER", "截图中屏幕停在别的窗口或页面，目标窗口没打开：上一步操作没有生效，流程状态和脚本预期不一致",
                    ["先重跑：通过 → 偶发；仍失败 → 看上一步为什么没生效（没点开、条件不满足、点得太早）"])
    if k == "disabled":
        return setr(SCR, "suspected", "OBS-DIS", "截图中要操作的控件是灰色不可用的，页面还没进入允许这个操作的状态：脚本在不该点的时候点了",
                    ["检查前置步骤：有没有选中记录、切到正确页签、进入编辑模式；前置都满足仍是灰色 → 看数据（测试数据问题）或系统（疑似产品缺陷）"])
    if k == "desktop":
        return setr(ENV, "confirmed", "OBS-DESK", "截图是锁屏、黑屏或远程桌面断开的画面，执行机当时没有可用的桌面", ["向环境负责人确认执行机的会话状态；恢复后重跑"])
    return r


RERUN_GO = {"DSK-NF": "找不到窗口可能是前一步偶发没生效，重跑一次可区分偶发和必现", "SCR1": "找不到元素可能是页面加载慢，重跑一次可区分偶发和定位失效",
            "DSK-VIS": "控件不可见可能是页面没切换完，重跑一次确认", "SYS-EMPTY": "弹窗可能是偶发，重跑一次看是否再出现", "POP1-未知": "对话框可能是偶发，重跑一次确认",
            "POP3": "遮挡多为偶发弹框，重跑一次确认", "POP3-弱": "遮挡多为偶发，重跑一次确认", "AST1": "断言不一致先重跑一次排除偶发；仍失败再提单",
            "OBS-OTHER": "上一步操作没生效，可能是偶发，重跑一次确认", "OBS-BLANK": "页面没显示出来，先重跑一次排除偶发，仍失败再提单", "OBS-POP": "弹窗多为偶发，重跑一次确认",
            "SHOT-BLANK": "截图上页面没显示出来，先重跑一次排除环境偶发"}


def rerun_plan(c):
    a, f = c["auto"], c["final"]
    r = a["rule"]
    if c.get("parent"):
        return {"b": "no", "why": "这是重跑产生的第2次记录，单独分析"}
    if c.get("rerun"):
        r2 = c.get("r2") or {}
        return {"b": "done", "why": "重跑已通过：偶发失败，不提单" if c["rerun"] == "pass" else "重跑失败，报错与第一次不同（第2次单独成一条）" if r2.get("same") is False else "重跑失败，报错与第一次相同：问题必现"}
    ps = c.get("planSet") or {}
    if ps.get("b") in ("go", "fix", "no", "other"):
        return {"b": ps["b"], "why": "人工设置" + ("（" + _s(ps.get("by")) + "）" if ps.get("by") else "") + "：" + (_s(ps.get("note")) or PLAN[ps["b"]]), "manual": True}
    if a.get("custom") and a.get("customRerun") in ("go", "fix", "no") and not c.get("override"):
        return {"b": a["customRerun"], "why": "按自定义规则 " + a["rule"] + " 的设置：" + PLAN[a["customRerun"]]}
    if a.get("checkKind") and not c.get("dataCheck") and not c.get("override"):
        return {"b": "fix", "why": "先做人工核查（" + CHECK_KINDS[a["checkKind"]]["name"].split(" → ")[0] + "），不核查直接重跑结果不会变"}
    if "环境中断边界" in a["flags"]:
        return {"b": "go", "why": "紧挨环境中断的起点，很可能也受环境影响"}
    if f == ENV:
        return {"b": "go", "why": "环境问题与用例无关；确认环境已恢复后重跑"}
    if f == DEP:
        return {"b": "fix", "why": "先把缺的版本 / 配置 / 代码值部署到测试环境，再重跑"}
    if f == POP:
        return {"b": "go", "why": "弹窗多为偶发，重跑可确认；反复出现就给脚本加弹窗处理"}
    if r in RERUN_GO and not c.get("override"):
        return {"b": "go", "why": RERUN_GO[r]}
    if f == DEF:
        return {"b": "no", "why": "已判断是系统问题，直接起草 Jira，重跑不会改变结果"}
    if f == DATA:
        return {"b": "fix", "why": "先释放被占用的保单（或换一张），再重跑" if r == "DATA-LOCK" else "先补数据或换数据，再重跑"}
    if f == SCR:
        return {"b": "fix", "why": "先修前面用例的清理步骤（失败后关闭窗口、释放保单），再重跑" if r == "CHK-LOCK1" else "脚本本身有错，直接重跑结果不会变；修好脚本后再重跑验证"}
    if f == VC:
        return {"b": "fix", "why": "按新需求更新脚本后再重跑"}
    if f == NAI:
        return {"b": "no", "why": "不是问题，不需要重跑"}
    if "有残留窗口" in a["flags"]:
        return {"b": "go", "why": "屏幕上有前面用例留下的窗口，单独重跑可排除干扰"}
    if r == "MASK1":
        return {"b": "fix", "why": "真实原因被掩盖，先看截图确认没找到的是什么，否则重跑多半同样失败"}
    cr = CATS.get(f, {}).get("rerun")
    if cr in ("go", "no") and f not in (TBD,):
        return {"b": cr, "why": "按分类“" + CATS[f]["name"] + "”的默认设置：" + PLAN[cr]}
    return {"b": "fix", "why": "证据不足，先看截图和日志判断原因；能判断后再决定是否重跑"}


def is_fail(result, rules) -> bool:
    if not result:
        return False
    r = str(result).strip().lower()
    if re.match(r"^(passed|pass|success|ok|通过|成功|skipped|skip|跳过)$", r):
        return False
    return any(w.lower() in r for w in rules.get("fail_words") or [])


def prepare(c, rules):
    c["L"] = analyze_log("\n".join(x for x in [c.get("error"), c.get("stack")] if x), rules)
    L = c["L"]
    if L and L["root"] and not c.get("exceptionRaw"):
        c["exception"] = short_type(L["root"]["type"])
    r = L and L["root"]
    if r:
        at = " @" + L["rootAt"]["func"] if L["rootAt"] else " @" + L["path"][-1].split("（")[0] if L["path"] else ""
        c["sig0"] = signature(short_type(r["type"]) + " " + r["msg"].split("\n")[0] + at)
    else:
        c["sig0"] = signature((c["exception"] + " " if c.get("exception") else "") + (c.get("error") or c.get("stack") or "").split("\n")[0])


def make_case(row: dict, rules: dict) -> dict:
    """把一条原始记录（页面导入后的字段）补齐成分析用的用例。"""
    c = dict(row)
    for k in ("error", "stack", "exceptionRaw", "pageText", "screenshot", "start", "module", "device", "name", "result"):
        c[k] = _s(c.get(k)).strip()
    c["error"], c["stack"] = c["error"][:8000], c["stack"][:20000]
    raw = c["exceptionRaw"]
    c["exception"] = raw.split(".")[-1] if raw else extract_exception(c["error"]) or extract_exception(c["stack"])
    c["alertText"] = extract_alert_text(c["error"]) or extract_alert_text(c["stack"])
    if "failed" not in c:
        c["failed"] = is_fail(c["result"], rules)
    return c


def to_cases(rows, mapping, rules, run_id, start_idx=0):
    """rows 是原始记录，mapping 是 {页面字段: 原始列名}。"""
    out = []
    for i, r in enumerate(rows):
        g = lambda k: _s(r.get(mapping[k])).strip() if mapping.get(k) else ""
        n = start_idx + i + 1
        row = {k: g(k) for k in ("name", "result", "error", "stack", "exceptionRaw", "pageText", "screenshot", "start", "module", "device")}
        row.update(uid=run_id + "#" + str(n), seq=n, run=run_id, id=g("id") or "第" + str(n) + "行")
        out.append(make_case(row, rules))
    return out


# ======================= 整批分析 =======================
# 报错太笼统的规则：同一个指纹背后可能是完全不同的原因，没有截图原文时不套用历史结论
GENERIC_RULES = {"SYS-EMPTY", "GEN1", "MASK1", "NONE", "DSK-NF", "DSK-DIS", "ENV3"}


def screen_text(c) -> str:
    o, s = c.get("obs") or {}, c.get("seen") or {}
    return "\n".join(x for x in [o.get("text"), s.get("text"), ((s.get("dialog") or {}).get("text")), c.get("ocrText")] if x)


def hist_key(c) -> str:
    """历史记忆的键：报错指纹 + 截图原文（有的话）。"""
    t = (c.get("obs") or {}).get("text") or (c.get("seen") or {}).get("text") or ""
    return _s(c.get("sig")) + ("|" + signature(t, 60) if t else "")


def _ai_level(c, ai) -> str:
    """AI 判断带了截图 / 日志里的原文（quote），且原文确实在截图文字或日志里 → AI 确认；否则建议。"""
    q = norm_text(ai.get("quote"))
    if len(q) < 6 or human_only(ai["cat"]):
        return "suggest"
    pool = norm_text(screen_text(c) + "\n" + _s(c.get("error")) + "\n" + _s(c.get("stack")))
    return "ai" if q in pool else "suggest"


def level_of(c) -> str:
    a = c["auto"]
    if c.get("override"):
        return "manual"
    if c.get("histUsed"):
        return "history"
    if c.get("aiUsed"):
        return c.get("aiLevel") or "suggest"
    if CATS.get(c["final"], {}).get("pending"):
        return "pending"
    if a["status"] != "confirmed":
        return "suggest"
    if a.get("src") in ("ai", "shot"):
        return "suggest" if human_only(c["final"]) else a["src"]
    return "rule"


def classify_all(cases, rules, custom=None, lex=None, hist=None):
    """lex：提示词库（None = 默认词库）；hist：历史记忆 {键: {"cat", "by", "at", "case", "run"}}。"""
    lex = default_lexicon() if lex is None else lex
    lex = [dict(x, cat=norm_cat(x.get("cat")) or TBD) for x in lex]
    hist = hist or {}
    for c in cases:
        prepare(c, rules)
    base = [c for c in cases if not c.get("parent")]
    failed = [c for c in base if c.get("failed")]
    mass, by_sig = {}, {}
    for c in failed:
        if c["sig0"]:
            by_sig.setdefault(_s(c.get("run")) + "|" + c["sig0"], []).append(c)
    for lst in by_sig.values():
        run = lst[0].get("run")
        run_failed = len([x for x in failed if x.get("run") == run])
        pct = js_round(len(lst) * 100 / max(run_failed, 1))
        if len(lst) < rules.get("mass_min_cases", 5) or pct < rules.get("mass_ratio", 30):
            continue
        run_cases = sorted([x for x in base if x.get("run") == run], key=lambda x: x["seq"])
        idx = sorted(run_cases.index(c) for c in lst)
        contiguous = idx[-1] - idx[0] + 1 == len(idx)
        ts = sorted(t for t in (parse_time(c.get("start")) for c in lst) if t is not None)
        mins = js_round((ts[-1] - ts[0]) / 60) if len(ts) >= 2 else None
        if not contiguous and (mins is None or mins > rules.get("mass_window_min", 15)):
            continue
        span = "在执行顺序上连续（第 " + str(lst[0]["seq"]) + "–" + str(lst[-1]["seq"]) + " 个）" if contiguous else "集中在 " + str(mins) + " 分钟内"
        for c in lst:
            mass[c["uid"]] = {"n": len(lst), "pct": pct, "span": span}
    lex_by = {}
    for c in cases:
        if not c.get("failed"):
            continue
        s = _s(c.get("system"))
        if s not in lex_by:
            lex_by[s] = lexicon_for(lex, s)
        c["auto"] = classify(c, {"mass": {} if c.get("parent") else mass, "lex": lex_by[s]}, rules, custom)
        a = c["auto"]
        c["sig"] = a.get("groupKey") or c["sig0"]
        ov = c.get("override") or {}
        c["final"] = norm_cat(ov.get("cat")) or a["cat"] if ov else a["cat"]
        c["aiUsed"] = c["histUsed"] = False
        undecided = not ov and (a["status"] != "confirmed" or CATS.get(a["cat"], {}).get("pending"))
        # 历史记忆：同一个报错（+ 同一段截图原文）以前人工确认过 → 直接套用
        h = hist.get(hist_key(c)) if undecided else None
        if h and norm_cat(h.get("cat")) and (a["rule"] not in GENERIC_RULES or "|" in hist_key(c)):
            c["histUsed"], c["final"] = True, norm_cat(h["cat"])
            a["flags"] = a["flags"] + ["历史确认"]
            a["why"] = ["同一报错以前人工确认为“" + CATS[c["final"]]["name"] + "”（" + _s(h.get("by")) + " " + _s(h.get("at")) + (
                "，用例 " + _s(h.get("case")) if h.get("case") else "") + "），直接套用（规则判断：" + _name_of(a) + "）"] + a["why"]
        # AI 判断（ta.py record 写入）：只补规则没能确认的用例
        ai = dict(c.get("ai") or {})
        ai["cat"] = norm_cat(ai.get("cat"))
        if undecided and not c["histUsed"] and ai.get("cat") and _s(ai.get("reason")).strip():
            c["aiUsed"], c["final"], c["aiLevel"] = True, ai["cat"], _ai_level(c, ai)
            a["flags"] = a["flags"] + ["AI 判断"]
            a["why"] = ["AI 判断为" + CATS[ai["cat"]]["name"] + "：" + _s(ai["reason"]) + ("（依据原文“" + _s(ai.get("quote"))[:80] + "”）" if ai.get("quote") else "") +
                        "（规则判断：" + _name_of(a) + " → " + CATS[a["cat"]]["name"] + "）"] + a["why"]
        if c.get("rerun") == "fail":
            diff = (c.get("r2") or {}).get("same") is False
            a["flags"].append("重跑报错不同" if diff else "重跑仍失败")
            a["why"].append("重跑仍失败，但报错与第一次不同：第二次的失败已作为单独一条记录分析" if diff else "重跑仍失败，报错与第一次相同：问题必现")
        if c.get("rerun") == "pass":
            a["flags"].append("重跑通过")
            a["why"].append("重跑通过（" + _s(ev_id(a["ev"], "rerun")) + "）：这次失败不是必现，属于偶发")
            if not ov and CATS.get(c["final"], {}).get("pending"):
                c["final"] = NAI
                a["why"].append("原因没查清、重跑又通过了 → 建议归为“不是问题”；能确认原因的请改分类")
        if c.get("parent"):
            a["flags"].append("重跑第2次")
    cross_case(base, rules)
    for c in cases:
        if c.get("failed"):
            a = c["auto"]
            a["brief"] = brief(c) + (("（依据自动看图" + ("，待确认）" if a.get("ocr") else "）")) if a.get("seen") else "（依据截图识别的文字，待确认）" if a.get("ocr") else "") * (not c.get("override") and not c.get("aiUsed"))
            c["level"] = level_of(c)
            c["short"] = short_of(c)
            c["reviewed"] = bool((c.get("review") or {}).get("by") or (c.get("review") or {}).get("at"))
            c["queue"] = c["level"] in QUEUE_LEVELS and not c["reviewed"]
            c["grp"] = c["final"] + "|" + _s(c.get("sig"))
            c["plan"] = rerun_plan(c)
    return cases


RULE_NAMES = {
    "ENV1": "浏览器/设备无法启动", "ENV2": "连接或服务故障", "ENV-DESK": "执行机桌面不可用", "ENV3": "大面积相同报错", "SHOT-ENV": "截图：环境不可用",
    "SYS-EMPTY": "弹窗文字未读到", "DATA-LOCK": "数据被占用", "CHK-LOCK1": "数据被前面用例占用", "LEX": "提示词库",
    "SYS-CFG": "系统缺少配置", "CHK-CFG": "配置已核查", "SYS-CRASH": "被测程序崩溃",
    "POP1": "干扰对话框", "POP1-未知": "未知对话框", "BIZ1": "业务报错·数据有问题", "BIZ2": "业务报错·数据正常", "BIZ3": "业务报错·待核查数据",
    "POP2": "干扰弹框", "POP3": "点击被弹框遮挡", "POP3-弱": "点击被遮挡",
    "MASK1": "掩盖型报错", "DSK-AMB": "匹配到多个控件", "DSK-OPT": "下拉框无此选项", "CHK-OPT": "选项已核对", "DSK-DTP": "日期设置失败", "CHK-DTP": "日期已核查",
    "DSK-DIS": "控件不可用", "DSK-VIS": "控件不可见", "DSK-NF": "找不到窗口或控件", "GEN1": "笼统报错",
    "SCR1": "找不到元素或超时", "SCR2": "定位写法错误", "SCR3": "测试代码错误", "AST1": "断言值不一致", "AST2": "断言失败无数值", "NONE": "无规则命中",
    "OBS-OK": "截图：页面正常", "OBS-POP": "截图：有弹窗", "OBS-POPN": "截图：干扰弹窗", "OBS-POPU": "截图：未知弹窗", "OBS-BLANK": "截图：页面异常",
    "OBS-OTHER": "截图：停在别处", "OBS-DIS": "截图：控件灰色", "OBS-DESK": "截图：桌面不可用",
    "SHOT-SAME": "自动看图：和正常截图一致", "SHOT-BLANK": "自动看图：页面没显示",
}
# 表格里“判定依据”一栏：一眼能看懂的短语，细节在证据里
RULE_SHORT = {
    "ENV1": "浏览器/设备起不来", "ENV2": "后台连接中断", "ENV-DESK": "执行机桌面断开", "ENV3": "大面积同一报错",
    "SYS-EMPTY": "弹窗文字没读到", "DATA-LOCK": "保单被占用", "CHK-LOCK1": "被前面用例占用", "SYS-CFG": "缺少配置", "CHK-CFG": "配置已核查", "SYS-CRASH": "程序崩溃",
    "POP1": "干扰对话框", "POP1-未知": "未知对话框", "BIZ1": "业务报错·数据有误", "BIZ2": "业务报错·数据正常", "BIZ3": "业务报错·待核查",
    "POP2": "干扰弹框", "POP3": "点击被弹框挡住", "POP3-弱": "点击被遮挡", "MASK1": "掩盖型报错", "DSK-AMB": "定位到多个控件", "DSK-OPT": "下拉框无此选项",
    "CHK-OPT": "选项已核对", "DSK-DTP": "日期设置失败", "CHK-DTP": "日期已核查", "DSK-DIS": "控件灰色不可用", "DSK-VIS": "控件不可见", "DSK-NF": "找不到目标窗口",
    "GEN1": "笼统报错", "SCR1": "找不到元素 / 超时", "SCR2": "定位写错", "SCR3": "测试代码错误", "AST1": "断言值不一致", "AST2": "断言失败无数值", "NONE": "无规则命中",
    "OBS-OK": "截图：页面正常", "OBS-POP": "截图：有弹窗", "OBS-POPN": "截图：干扰弹窗", "OBS-POPU": "截图：未知弹窗", "OBS-BLANK": "截图：页面异常",
    "OBS-OTHER": "截图：停在别处", "OBS-DIS": "截图：控件灰色", "OBS-DESK": "截图：桌面不可用", "SHOT-SAME": "截图和正常时一致", "SHOT-BLANK": "截图：白屏",
}


def _clip(s, n):
    s = re.sub(r"\s+", " ", _s(s)).strip()
    return s if len(s) <= n else s[:n - 1] + "…"


def short_of(c) -> str:
    a = c["auto"]
    if c.get("override"):
        return "人工：" + _clip(c["override"].get("reason"), 16)
    if c.get("aiUsed"):
        return "AI：" + _clip((c.get("ai") or {}).get("short") or (c.get("ai") or {}).get("reason"), 16)
    if a["rule"] == "SHOT-ENV":
        s = "截图：" + ("桌面断开" if a.get("groupKey") == "env:desktop" else "数据库不可用" if re.search(r"database", _s(a["hits"][:1]), re.I) else "后台连接中断")
    elif a["rule"] == "LEX":
        s = ("截图：" if a.get("screen") else "") + (a.get("lexShort") or _clip(a["hits"][0] if a["hits"] else "提示词库", 16))
    elif a.get("custom"):
        s = _clip(a.get("customBrief") or a.get("ruleName"), 18)
    else:
        s = ("截图：" if a.get("screen") and a["rule"] in ("DATA-LOCK", "SYS-CFG", "SYS-CRASH", "CHK-CFG") else "") + RULE_SHORT.get(a["rule"], _clip(a["why"][0] if a["why"] else a["rule"], 16))
    if c.get("histUsed"):
        s = "历史：" + s
    if "环境中断边界" in a["flags"]:
        s += " · 环境中断边界"
    return s


def rule_name(c):
    if c.get("override"):
        return "人工判定"
    if c.get("aiUsed"):
        return "AI 判断"
    a = c["auto"]
    return a.get("ruleName") or RULE_NAMES.get(a["rule"], a["rule"])


def _q(s):
    return "“" + re.sub(r"\s+", " ", _s(s))[:60] + "”"


def brief(c):
    if c.get("override"):
        return "人工判定：" + _s(c["override"].get("reason"))
    if c.get("aiUsed"):
        return "AI 判断：" + _s(c["ai"].get("reason"))
    a, L = c["auto"], c.get("L") or {}
    hits = a["hits"]
    hit = hits[0] if hits else None
    m = (L.get("root") or {}).get("msg") or ""
    fn = L["rootAt"]["func"] if L.get("rootAt") else ""
    ew = L.get("expectWin") or ""
    obs_text = (c.get("obs") or {}).get("text")
    nm = lambda k: CATS.get(k, {}).get("name", k)
    custom_b = (a.get("customBrief") or "自定义规则“" + _s(a.get("ruleName")) + "”命中" + _q(hit) + " → " + nm(a["cat"])) if a.get("custom") else ""
    B = {
        "ENV1": lambda: "异常 " + _s(c.get("exception")) + " 表示浏览器/设备会话无法创建 → 执行环境问题",
        "ENV-DESK": lambda: "报错" + _q(hit) + "：执行机没有可交互的桌面，无法操作鼠标键盘 → 环境问题，与用例本身无关",
        "ENV2": lambda: "报错" + _q(hit) + "属于连接或服务故障 → 环境问题",
        "SHOT-ENV": lambda: "截图上的系统提示" + _q(hit) + "：后台 / 数据库 / 桌面不可用 → 环境问题，日志里的报错只是后果",
        "ENV3": lambda: "同一报错在本次多个用例连续出现 → 疑似环境问题，待确认",
        "SYS-EMPTY": lambda: "提交后出现弹窗，但脚本没读到文字 → 原因未知，需看截图",
        "LEX": lambda: ("截图" if a.get("screen") else "系统") + "提示" + _q(hit) + " → " + nm(a["cat"]) + ("：" + _s(a.get("lexShort")) if a.get("lexShort") else ""),
        "DATA-LOCK": lambda: "系统提示" + _q(hit) + "：保单正被其他会话占用 → 测试数据问题",
        "CHK-LOCK1": lambda: "保单被本批次前面失败的用例占用（未释放）→ 前面用例的清理步骤有问题",
        "SYS-CFG": lambda: "系统提示" + _q(hit) + "：缺少系统配置 → 疑似没部署到位，需核查",
        "CHK-CFG": lambda: "系统提示" + _q(hit) + "，核查结果：" + DATA_CHECK.get(c.get("dataCheck"), ""),
        "SYS-CRASH": lambda: "被测程序弹出未处理异常 → 疑似产品缺陷",
        "POP1": lambda: "对话框" + _q(hit) + "在干扰清单中 → 弹窗干扰",
        "POP1-未知": lambda: "出现不在清单中的对话框 → 需判断是不是干扰",
        "BIZ1": lambda: "业务报错" + _q(hit) + "，核查确认数据有问题 → 测试数据问题",
        "BIZ2": lambda: "业务报错" + _q(hit) + "，核查确认数据正常 → 系统有问题",
        "BIZ3": lambda: "出现业务报错" + _q(hit) + " → 要核查数据，才能区分是数据问题还是系统问题",
        "POP2": lambda: "页面有干扰弹框" + _q(hit) + "挡住操作 → 弹窗干扰",
        "POP3": lambda: "点击被带弹框特征的元素挡住 → 疑似弹框遮挡，需看截图",
        "POP3-弱": lambda: "点击被其他元素挡住 → 需看截图确认遮挡物",
        "MASK1": lambda: "报错" + _q(m) + "是因为前一步没找到控件或数据（返回了空值）→ 真实原因被掩盖，需看截图、查 " + (fn or "报错所在函数"),
        "DSK-AMB": lambda: "定位条件同时匹配到多个控件 → 脚本定位需要加限定",
        "DSK-OPT": lambda: "下拉框里没有" + _q(hit) + " → 脚本写的选项和界面不一致，需核对实际选项",
        "CHK-OPT": lambda: "下拉框里没有" + _q(hit) + "，核对结果：" + DATA_CHECK.get(c.get("dataCheck"), ""),
        "DSK-DTP": lambda: "日期控件设置失败 → 需核查日期值是否超出允许范围",
        "CHK-DTP": lambda: "日期控件设置失败，核查结果：" + DATA_CHECK.get(c.get("dataCheck"), ""),
        "DSK-DIS": lambda: "要操作的控件是灰色不可用 → 需看截图确认原因",
        "DSK-VIS": lambda: "控件存在但不可见 → 疑似页签或区域没切换过去，需看截图有没有报错框",
        "DSK-NF": lambda: "找不到" + ("窗口" + _q(ew) if ew else "窗口或控件") + " → 需看截图确认当时的屏幕",
        "GEN1": lambda: "只有笼统报错" + _q(m) + " → 需看步骤日志和截图",
        "SCR1": lambda: "找不到元素或等待超时，没有弹框和业务报错 → 疑似定位失效，需看截图",
        "SCR2": lambda: "定位表达式写错 → 脚本问题",
        "SCR3": lambda: "测试代码运行错误 " + _s(c.get("exception")) + " → 脚本问题",
        "AST1": lambda: "断言期望值与实际值不同 → 疑似产品缺陷，需确认期望值没有过时",
        "AST2": lambda: "断言失败但没有期望值和实际值 → 需看日志",
        "NONE": lambda: "没有规则能解释这个报错 → 待判断",
        "OBS-OK": lambda: "截图：页面正常、没有弹窗和报错 → 脚本没找到 / 没操作到控件，定位或取控件逻辑需要修改",
        "OBS-POP": lambda: "截图中有弹窗挡在前面 → 弹窗干扰（文字待补充）",
        "OBS-POPN": lambda: "截图中的弹窗" + _q(hit) + "在干扰清单中 → 弹窗干扰",
        "OBS-POPU": lambda: "截图中有弹窗" + _q(obs_text) + "，不在任何清单中 → 需判断是干扰还是系统报错",
        "OBS-BLANK": lambda: "截图中页面没有正常显示 → 疑似产品问题，需确认能否重现",
        "OBS-OTHER": lambda: "截图中停在别的窗口/页面，目标窗口没打开 → 上一步没生效，先重跑确认",
        "OBS-DIS": lambda: "截图中控件是灰色不可用 → 脚本点得太早或漏了前置步骤",
        "OBS-DESK": lambda: "截图是锁屏/黑屏/断开画面 → 执行机桌面不可用，环境问题",
        "SHOT-SAME": lambda: "截图和这个用例的正常截图基本一致，没有弹窗 → 页面正常，疑似脚本没找到控件",
        "SHOT-BLANK": lambda: "截图上页面没有显示出内容 → 疑似环境偶发，先重跑",
    }
    s = custom_b or (B[a["rule"]]() if a["rule"] in B else (a["why"][0] if a["why"] else ""))
    if a.get("phase") == "verify":
        s += "（业务已提交成功，失败发生在结果校验）"
    fl = a["flags"]
    if "环境中断边界" in fl:
        s += "；紧挨环境中断的起点，建议先重跑"
    if "有残留窗口" in fl:
        s += "；屏幕上有前面用例留下的窗口"
    if "重跑仍失败" in fl:
        s += "；重跑仍失败，问题必现"
    if "重跑报错不同" in fl:
        s += "；重跑失败但报错不同，第2次单独分析"
    if "重跑通过" in fl:
        s += "；重跑已通过（偶发），不提单"
    return s


def cross_case(cases, rules):
    runs = {}
    for c in cases:
        runs.setdefault(c.get("run"), []).append(c)
    for lst in runs.values():
        lst.sort(key=lambda x: x["seq"])
        is_env = lambda c: c.get("failed") and c.get("auto") and c["auto"]["cat"] == ENV and c["auto"]["status"] == "confirmed"
        k = len(lst)
        while k > 0 and is_env(lst[k - 1]):
            k -= 1
        tail_n = len(lst) - k
        if tail_n >= (rules.get("mass_min_cases") or 5):
            start_c = lst[k]
            for c in lst[k:]:
                c["auto"]["why"].append("从第 " + str(start_c["seq"]) + " 个用例（" + _s(start_c["id"]) + "）起，后面连续 " + str(tail_n) + " 个用例都因环境原因失败，直到运行结束：环境在这之前中断后没有恢复")
                c["auto"]["cliff"] = start_c["seq"]
            prev = lst[k - 1] if k > 0 else None
            if prev and prev.get("failed") and prev.get("auto"):
                prev["auto"]["flags"].append("环境中断边界")
                prev["auto"]["need"].insert(0, "这个用例紧挨着环境中断的起点（第 " + str(start_c["seq"]) + " 个用例起全部因环境失败），它的失败可能也受环境影响：先重跑，再判断")
                if prev["auto"]["cat"] != ENV and not prev["auto"].get("reason"):
                    prev["auto"]["reason"] = "env_boundary"
        for c in [x for x in lst if x.get("failed") and x.get("auto")]:
            L = c.get("L")
            if L and L["shotFailed"]:
                c["auto"]["flags"].append("失败时截图失败")
                c["auto"]["need"].append("失败处理时截图失败（screen grab failed），这说明当时桌面已不可用；报告里如果显示了截图，那不是这个用例失败时的画面")
            if c["auto"]["cat"] == ENV and c["auto"]["hits"] and c["auto"]["hits"][0]:
                seen = [x for x in lst if not x.get("failed") and find_any(_s(x.get("error")) + "\n" + _s(x.get("stack")), [c["auto"]["hits"][0]])]
                if seen:
                    c["auto"]["why"].append("同样的报错也出现在本次通过的用例日志中：" + "、".join(_s(x["id"]) for x in seen[:5]) + "（那些用例没有因此失败），说明这段时间环境本身不稳定")
            if L and L["screen"] and c["auto"]["cat"] != ENV:
                ok_same = [x for x in lst if not x.get("failed") and x.get("L") and x["L"]["screen"] == L["screen"]]
                if ok_same:
                    c["auto"]["need"].append("同一功能“" + L["screen"] + "”在本次运行中有通过的用例（" + "、".join(_s(x["id"]) for x in ok_same[:5]) + "），对比两者的测试数据和参数，差异处就是重点怀疑对象")
            if L and L["windows"]:
                others = [w for w in L["windows"] if not re.search(r"^WindowsForms|Main Menu", w, re.I) and w != L["expectWin"]]
                if others:
                    cnt = {}
                    for w in others:
                        cnt[w] = cnt.get(w, 0) + 1
                    c["auto"]["flags"].append("有残留窗口")
                    c["auto"]["why"].append("找不到目标窗口时，屏幕上还开着其他功能的窗口：" + "、".join(w + (" ×" + str(n) if n > 1 else "") for w, n in cnt.items()) +
                                            "（" + _s(ev_id(c["auto"]["ev"], "win")) + "）：前面的用例失败后没有关闭窗口")


# ======================= 截图文字识别结果（识别截图.bat 生成的 .ocr.json） =======================
# 英文识别结果为主，中文结果只补充含中文的行
CJK = re.compile(r"[㐀-鿿豈-﫿]")


def ocr_lines(o):
    langs = (o or {}).get("langs") or []
    if not langs:
        return []
    en = next((l for l in langs if re.match(r"^en", l.get("lang") or "", re.I)), None)
    zh = next((l for l in langs if re.match(r"^zh", l.get("lang") or "", re.I)), None)
    base = list((en or langs[0] or {}).get("lines") or [])
    if zh and zh is not en:
        base += [l for l in zh.get("lines") or [] if CJK.search(l.get("t") or "")]
    if not en and not zh:
        for x in langs[1:]:
            base += x.get("lines") or []
    return sorted(base, key=lambda l: (l["b"][1], l["b"][0]))


def ocr_text(ocrs) -> str:
    parts = ["\n".join(re.sub(r"(?<=[㐀-鿿]) (?=[㐀-鿿])", "", l.get("t") or "") for l in ocr_lines(o)) for o in ocrs if o]
    return "\n".join(p for p in parts if p)[:4000]


def result_of(c) -> dict:
    """一个失败用例的判断结果（写进文件、给 AI 读）。"""
    a = c["auto"]
    return {"category": c["final"], "category_name": CATS[c["final"]]["name"], "auto_category": a["cat"], "status": a["status"], "level": c.get("level"),
            "level_name": LEVELS.get(c.get("level"), ""), "reviewed": bool(c.get("reviewed")), "in_queue": bool(c.get("queue")),
            "rule_id": a["rule"], "rule_name": rule_name(c), "short": c.get("short", ""), "brief": a.get("brief", ""), "why": a["why"], "need": a["need"], "flags": a["flags"],
            "tags": c.get("tags") or [], "reason_code": a.get("reason"), "check_kind": a.get("checkKind"), "phase": a.get("phase"), "from_ocr": bool(a.get("ocr")),
            "ai_used": bool(c.get("aiUsed")), "history_used": bool(c.get("histUsed")),
            "evidence": [{k: e[k] for k in ("id", "kind", "label", "text")} for e in a["ev"]],
            "rerun_plan": {"advice": c["plan"]["b"], "reason": c["plan"]["why"]}, "signature": c.get("sig"), "group": c.get("grp")}


# ======================= 归组：同一分类下报错相同的用例 =======================
def groups_of(cases) -> list[dict]:
    """[{key, cat, cases, rep, n}]：同一分类、同一报错指纹的用例归成一组，按分类顺序、条数从多到少。"""
    g = {}
    for c in cases:
        if c.get("failed"):
            g.setdefault(c.get("grp") or (c["final"] + "|" + _s(c.get("sig"))), []).append(c)
    out = []
    for k, cs in g.items():
        cs.sort(key=lambda x: (x["seq"], 1 if x.get("parent") else 0))
        out.append({"key": k, "cat": cs[0]["final"], "cases": cs, "rep": cs[0], "n": len(cs)})
    order = {k: i for i, k in enumerate(CAT_ORDER)}
    out.sort(key=lambda x: (order.get(x["cat"], 99), -x["n"], x["rep"]["seq"]))
    return out


# ======================= 跨批次：新出现 / 持续失败 / 不稳定 =======================
def cross_run(cases, run_meta, known=None):
    """run_meta：{批次: {"idx": 导入顺序, "system": 系统}}；known：{指纹: Jira 单号}（已提交的单）。
    给失败用例写入 c["tags"]（new / persist / flaky / known）和 c["histRuns"]（最近几批的结果）。"""
    known = known or {}
    line = {}
    for c in cases:
        if c.get("parent") or c.get("run") not in run_meta:
            continue
        m = run_meta[c["run"]]
        line.setdefault((_s(m.get("system")), _s(c.get("id"))), []).append(c)
    for lst in line.values():
        lst.sort(key=lambda x: run_meta[x["run"]]["idx"])
        for i, c in enumerate(lst):
            if not c.get("failed"):
                continue
            tags, before = [], lst[:i]
            res = lambda x: "pass" if not x.get("failed") or x.get("rerun") == "pass" else "fail"
            c["histRuns"] = [{"run": x["run"], "r": res(x), "sig": x.get("sig")} for x in before[-5:]] + [{"run": c["run"], "r": "fail", "sig": c.get("sig")}]
            if before:
                p = before[-1]
                if res(p) == "pass":
                    tags.append("new")
                elif p.get("sig") and p.get("sig") == c.get("sig"):
                    n = 1
                    for x in reversed(before):
                        if res(x) == "fail" and x.get("sig") == c.get("sig"):
                            n += 1
                        else:
                            break
                    c["persistN"] = n
                    tags.append("persist")
                seq = [res(x) for x in before[-5:]] + ["fail"]
                flips = sum(1 for a, b in zip(seq, seq[1:]) if a != b)
                if flips >= 2:
                    tags.append("flaky")
            if c.get("sig") in known:
                tags.append("known")
                c["knownKey"] = known[c["sig"]]
            c["tags"] = tags
    return cases


# ======================= 批次洞察：一句话结论 + 几条发现 =======================
def insights(run, cs, prev=None) -> dict:
    """run：批次信息；cs：这个批次的全部用例（已分析）；prev：同一系统上一批的用例（可为空）。"""
    f = [c for c in cs if c.get("failed") and not c.get("parent")]
    total = run.get("total") or len([c for c in cs if not c.get("parent")])
    if not f:
        return {"headline": "共执行 " + str(total) + " 条，全部通过。", "items": []}
    gs = groups_of(f)
    auto = [c for c in f if not c.get("queue")]
    queue = [c for c in f if c.get("queue")]
    cliff = next((c["auto"].get("cliff") for c in f if c["auto"].get("cliff")), None)
    cliff_n = len([c for c in f if c["auto"].get("cliff")])
    head = "共执行 " + str(total) + " 条，失败 " + str(len(f)) + " 条，归为 " + str(len(gs)) + " 个原因"
    if cliff:
        head += "；其中 " + str(cliff_n) + " 条是同一次环境中断（从第 " + str(cliff) + " 条起直到结束）"
    head += "。助手已确认 " + str(len(auto)) + " 条（" + str(js_round(len(auto) * 100 / len(f))) + "%），" + ("需要你看 " + str(len(queue)) + " 条。" if queue else "不需要人工再看。")
    items = []
    top = gs[0]
    items.append({"k": "top", "t": "最大的问题：" + CATS[top["cat"]]["name"] + " · " + top["rep"].get("short", "") + "，" + str(top["n"]) + " 条（No." + seq_ranges(c["seq"] for c in top["cases"]) + "）"})
    by_cat = {}
    for c in f:
        by_cat[c["final"]] = by_cat.get(c["final"], 0) + 1
    defects = by_cat.get(DEF, 0) + by_cat.get(DEP, 0)
    if defects:
        items.append({"k": "dev", "t": "需要开发 / 部署处理 " + str(defects) + " 条：" + "、".join(CATS[k]["name"] + " " + str(by_cat[k]) for k in (DEF, DEP) if by_cat.get(k))})
    newc = [c for c in f if "new" in (c.get("tags") or [])]
    per = [c for c in f if "persist" in (c.get("tags") or [])]
    flk = [c for c in f if "flaky" in (c.get("tags") or [])]
    if newc:
        items.append({"k": "new", "t": "新出现 " + str(len(newc)) + " 条（上一批还通过）：No." + seq_ranges(c["seq"] for c in newc) + "，优先看"})
    if per:
        items.append({"k": "persist", "t": "持续失败 " + str(len(per)) + " 条（连续多批同样的报错），可能已经有单：No." + seq_ranges(c["seq"] for c in per)})
    if flk:
        items.append({"k": "flaky", "t": "不稳定 " + str(len(flk)) + " 条（最近几批时过时不过），先重跑，别急着提单"})
    if prev is not None:
        pf = [c for c in prev if c.get("failed") and not c.get("parent")]
        d = len(f) - len(pf)
        items.append({"k": "prev", "t": "和上一批比：失败 " + ("多了 " + str(d) if d > 0 else "少了 " + str(-d) if d < 0 else "持平") + "（上一批 " + str(len(pf)) + " 条）"})
    go = [c for c in f if (c.get("plan") or {}).get("b") == "go"]
    if go:
        items.append({"k": "rerun", "t": "建议立即重跑 " + str(len(go)) + " 条（环境、弹窗、偶发类）"})
    return {"headline": head, "items": items[:6]}


# ======================= 纠错样本（config/corrections.json） =======================
# 人工改判过的用例存成样本：{"id": "C001", "expect": {"category": ..., "rule": 可选}, "reason": 为什么, "by", "at",
#                          "from": {"run", "case_id"}, "case": {error, stack, exceptionRaw, pageText, name, obs, ocrText, dataCheck, ...},
#                          "suggest": 候选规则（提示词库词条或自定义规则，维护人一键采纳）}
# 每次改规则后把全部样本重新分析一遍：没通过的样本说明规则还判不对，改规则之后原来通过、现在不通过的，说明改坏了。
SAMPLE_FIELDS = ("id", "name", "result", "error", "stack", "exceptionRaw", "pageText", "screenshot", "module", "device",
                 "start", "obs", "ocrText", "dataCheck", "dataNote", "system")


def sample_of(c) -> dict:
    """从用例取出存样本需要的字段（不含人工改判、重跑结果：样本检验的是规则自己能不能判对）。"""
    return {k: c[k] for k in SAMPLE_FIELDS if c.get(k) not in (None, "")}


def suggest_rule(c, cat) -> dict | None:
    """人工改判后，给出一条能让规则以后判对的候选：有截图 / 弹窗原文 → 提示词库词条；否则 → 自定义规则（报错原文）。"""
    L = c.get("L") or {}
    o = c.get("obs") or {}
    scr = _s(o.get("text") or (c.get("seen") or {}).get("text")).strip()
    sysm = next((x for x in L.get("sysMsgs") or [] if x), "") or _s(c.get("pageText"))
    t = scr or sysm
    if t:
        t = re.sub(r"\s+", " ", t).strip()
        t = re.sub(r"^(Validation Error|Error Message|Warning)\s*[:：-]\s*", "", t, flags=re.I)[:80].strip()
        if len(t) >= 6:
            return {"type": "lexicon", "item": {"text": t, "cat": cat, "level": "suggest" if human_only(cat) else "confirm", "system": _s(c.get("system")),
                                                "short": _clip(t, 14), "note": "人工改判时加入（用例 " + _s(c.get("id")) + "）"}}
    m = _s((L.get("root") or {}).get("msg") or c.get("error")).split("\n")[0]
    m = re.sub(r"\d{3,}", "", m).strip()[:80]
    if len(m) >= 8:
        return {"type": "custom", "item": {"name": _clip(m, 30), "when": {"in": ["log", "popup"], "any": [m]}, "then": {"category": cat, "status": "suspected"},
                                           "note": "人工改判时加入（用例 " + _s(c.get("id")) + "）"}}
    return None


def test_corrections(items, rules, custom=None, lex=None) -> list[dict]:
    """逐条单独分析纠错样本（不含整批规律，例如“环境中断后一直没恢复”）。"""
    out = []
    for it in items or []:
        sid = _s(it.get("id"))
        c = make_case(dict(it.get("case") or {}, uid="sample#" + sid, run="sample:" + sid, seq=1, failed=True), rules)
        classify_all([c], rules, custom, lex)
        exp = dict(it.get("expect") or {})
        exp["category"] = norm_cat(exp.get("category")) or exp.get("category")
        ok = c["final"] == exp.get("category") and (not exp.get("rule") or c["auto"]["rule"] == exp["rule"])
        out.append({"id": sid, "ok": ok, "expect": exp,
                    "got": {"category": c["final"], "rule": c["auto"]["rule"], "rule_name": rule_name(c), "status": c["auto"]["status"], "level": c["level"], "brief": c["auto"]["brief"]}})
    return out
