# AI 这一步：导出给 AI 看的材料、合并 AI 的判断、验收
import re, json
from common import key, read_json, write_json, VERSION

REVIEW_KINDS = ("moved", "reorder", "punct")      # 这几类过滤要 AI 逐条确认；“只是换行”“每次生成都会变的值”是规则确定的，自动通过
NOTREAL = re.compile(r"not\s+an?\s+(real|actual|true|genuine)\s+(change|difference)|no\s+(real|actual|substantive)\s+(change|difference)|"
                     r"only\s+(a\s+)?(line\s*break|wrap|layout|position)|same\s+text|identical\s+text|"
                     r"不是真|没有实际|只是换行|只是断行|内容相同|文字相同|没有变化")
QUOTE = re.compile("[\u201c\"]([^\u201d\"]{2,200})[\u201d\"]")


# 给 AI 看的文字先遮掉个人信息。只影响 for_ai.json，不影响对比、截图和交付文档。
# 1) 有固定格式的：邮箱、香港身份证号、电话、长串数字（保单号 / 证件号）
# 2) 姓名 / 地址：没有固定格式，按“字段名”认 —— 跟在 Name / Policyowner / Insured / Adviser / Address / 姓名 / 地址 这类字段名后面的值
_RD = [(re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+"), "[EMAIL]"),
       (re.compile(r"\b[A-Z]{1,2}\d{6}\s?\(?[0-9A]\)?"), "[ID]"),
       (re.compile(r"(?<![\d,.])(\+?852[\s-]?)?[2-9]\d{3}[\s-]?\d{4}(?![\d,.])"), "[PHONE]"),
       (re.compile(r"(?<![\d,.])\d{6,}(?![\d,.])"), "[NUMBER]")]
_LABEL = re.compile(r"(?i)(name\s+of\s+(?:the\s+)?(?:policy\s*(?:owner|holder)|insured(?:\s+person)?|life\s+insured|beneficiary|assignee)|"
                    r"policy\s*(?:owner|holder)(?:'s)?\s+name|insured\s+person(?:'s)?\s+name|adviser\s+name|broker\s+name|agent\s+name|"
                    r"(?:correspondence|residential|mailing)?\s*address|"
                    r"\b(?:dear\s+)?(?:mr|mrs|ms|miss|madam|dr)\b\.?|"
                    "姓名|地址|理財顧問|經紀公司|持有人)"
                    r"\s*(?:\([^)]{0,30}\))?\s*[:：]?\s*")
_CAPS = re.compile(r"^(?:[A-Z][A-Z'.\-]+,?|\([A-Z]{2,}\))$")          # 全大写的英文词（姓名多是全大写）
_TITLE = re.compile(r"^[A-Z][a-z'.\-]+,?$")                           # 首字母大写的英文词（Chan Tai Man 这种写法）
_FIELD = {"date", "policy", "age", "sex", "gender", "plan", "address", "number", "no", "no.", "issue", "effective", "currency",
          "premium", "sum", "relationship", "id", "mobile", "phone", "email", "occupation", "nationality", "birth", "insured",
          "owner", "holder", "name", "the", "of", "and", "page", "benefit", "type", "class", "term", "basic"}
_CJK = re.compile("^[一-鿿㐀-䶿·]{2,6}$")         # 2–6 个汉字（中文姓名）
_KEEP = {"HKD", "VHIS", "FPC", "LBE", "FWD", "HK", "USD", "RMB", "N/A", "NA", "DD/MM/YYYY", "(DD/MM/YYYY)"}


def _mask_after_labels(s):
    """字段名后面紧跟的姓名 / 地址换成 [NAME] / [ADDRESS]：全大写英文词连成一串，或 2–6 个汉字。遇到下一个字段名就停。"""
    out, pos = [], 0
    for m in _LABEL.finditer(s):
        if m.start() < pos:
            continue
        out.append(s[pos:m.end()])
        rest = s[m.end():]
        ws = rest.split(" ")
        n = 0
        title = lambda w: bool(_TITLE.match(w)) and w.strip(",.").lower() not in _FIELD and n < 5
        while n < len(ws) and n < 12 and ws[n] and ws[n] not in _KEEP and (_CAPS.match(ws[n]) or _CJK.match(ws[n]) or title(ws[n])) \
                and not _LABEL.match(" ".join(ws[n:])):
            n += 1
        if n:
            tag = "[ADDRESS]" if "address" in m.group(1).lower() or "地址" in m.group(1) else "[NAME]"
            out.append(tag + (" " if n < len(ws) else ""))
            pos = m.end() + len(" ".join(ws[:n])) + (1 if n < len(ws) else 0)
        else:
            pos = m.end()
    out.append(s[pos:])
    return "".join(out)


def redact(s):
    if not s:
        return s
    for r, t in _RD:
        s = r.sub(t, s)
    return _mask_after_labels(s)


def pii_left(s):
    """AI 写回来的文字里还有没有个人信息（遮完和原文不一样，就说明有）。"""
    return bool(s) and redact(s) != s


def _cover_text(o):
    c = o.get("cover") or {}
    f = lambda rs: ", ".join(f"{a}-{b}" if a != b else str(a) for a, b in rs) or "-"
    return f"old p.{f(c.get('old', []))} | new p.{f(c.get('new', []))}"


def for_ai(state, shot_dir):
    """给 AI 的材料：只放判断需要的东西（不放截图，截图在 AI 判断完之后才生成）。"""
    D = state["diffs"]
    by = {g["id"]: g for g in D}
    hints = state.get("merge_hints", [])
    kept, filt = [], []
    covered = {}
    for g in D:
        o = g["occ"][0]
        if g.get("covered_by") and not g["filtered"]:
            covered[by[g["covered_by"]]["no"]] = covered.get(by[g["covered_by"]]["no"], 0) + 1
            continue
        if g["filtered"] and g["kind"] not in REVIEW_KINDS:
            continue
        base = dict(id=g["id"], no=g["no"], category=g["cat"], section=o.get("section", ""),
                    cases=["Case" + str(c) for c in g["cases"]], in_cases=f"{len(g['cases'])}/{g['n_cases']}",
                    pages_old=o["pages_old"], pages_new=o["pages_new"],
                    changes=[dict(old=redact(p["old"]), new=redact(p["new"])) for p in o["parts"]],
                    old_paragraph=redact(o["old_para"]), new_paragraph=redact(o["new_para"]))
        if len(g["occ"]) > 1:
            base["other_occurrences"] = [dict(case="Case" + str(x["case"]), changes=[dict(old=redact(p["old"]), new=redact(p["new"])) for p in x["parts"][:5]])
                                         for x in g["occ"][1:4]]
        if g.get("covers"):
            base["covers"] = dict(page_range=_cover_text(o), n_changes=g["covers"],
                                  note="这个页范围里其他改动都归到这一条，不单独交付（同事的交付规则）。desc 里要写清楚页范围。")
        if g["filtered"]:
            base["filtered_because"] = g["why"]
            filt.append(base)
        else:
            kept.append(base)
    risk = state.get("shot_risk", {})
    check = []
    for i, why in risk.items():
        g = by.get(i)
        sh = (g or {}).get("occ", [{}])[0].get("shot") or {}
        if g:
            check.append(dict(id=i, no=g["no"], risk=why,
                              screenshot_old=str(shot_dir / sh["old"]["png"]) if (sh.get("old") or {}).get("png") else None,
                              screenshot_new=str(shot_dir / sh["new"]["png"]) if (sh.get("new") or {}).get("png") else None,
                              note="；".join(x for x in ((sh.get("old") or {}).get("note"), (sh.get("new") or {}).get("note")) if x)))
    return dict(version=VERSION, how_to="见 SKILL.md 第 2 步。所有判断用 id，不用 D 编号。一次写完整的 ai.json，只运行一次 edit。",
                differences=kept, filtered_to_review=filt, covered_summary=covered, merge_hints=hints,
                merged_groups=[dict(head=grp[0], members=grp[1:]) for grp in merge_groups(state)],
                screenshots_to_check=check, progress=progress(state), current=state.get("edits", {}))


def _merge_edits(old, new):
    out = dict(old)
    for k, v in new.items():
        if isinstance(v, dict):
            out[k] = {**out.get(k, {}), **v}
        elif isinstance(v, list):
            out[k] = out.get(k, []) + [x for x in v if x not in out.get(k, [])]
        else:
            out[k] = v
    return out


def apply_edits(state, new):
    """把 ai.json 累加进 state['edits']，返回发现的问题（不会因为问题而丢掉已写的内容）。"""
    by = {g["id"]: g for g in state["diffs"]}
    known = {"judge", "title", "desc", "shot_ok", "merge", "split", "restore", "filter_ok", "human", "group", "by"}
    errs = [f"不认识的字段：{k}" for k in new if k not in known]
    for sec in ("judge", "title", "desc", "shot_ok", "restore", "human", "group"):
        for i in (new.get(sec) or {}):
            if i not in by:
                errs.append(f"{sec} 里的 id 不存在：{i}（要用 for_ai.json 里的 id，不是 D 编号）")
    for grp in new.get("merge") or []:
        for i in grp:
            if i not in by:
                errs.append(f"merge 里的 id 不存在：{i}")
    for i in (new.get("filter_ok") or []) + (new.get("split") or []):
        if i not in by:
            errs.append(f"filter_ok / split 里的 id 不存在：{i}")
    for i, v in (new.get("judge") or {}).items():
        if not isinstance(v, dict) or "real" not in v:
            errs.append(f"judge[{i}] 要写成 {{\"real\": true/false, \"reason\": \"...\"}}")
        elif v["real"] is False and not v.get("reason"):
            errs.append(f"judge[{i}] 判为不是真变化，必须写 reason")
    for sec in ("title", "desc", "group"):          # AI 写回来的文字里不能带个人信息：自动遮掉，并提示
        for i, v in list((new.get(sec) or {}).items()):
            if isinstance(v, str) and pii_left(v):
                new[sec][i] = redact(v)
                errs.append(f"{sec}[{i}] 里有个人信息（姓名 / 证件号 / 电话等），已自动换成占位符。以后请照 for_ai.json 的占位符写")
    for i, v in (new.get("judge") or {}).items():
        if isinstance(v, dict) and pii_left(v.get("reason", "")):
            v["reason"] = redact(v["reason"])
    state["edits"] = _merge_edits(state.get("edits", {}), {k: v for k, v in new.items() if k in known})
    return errs


def merge_groups(state):
    """最终的合并组：先用工具按条款自动合的组（AI 用 split 拆出来的不算），再加 AI 自己写的 merge。
    一个 id 只能在一个组里；AI 的 merge 优先。"""
    E = state.get("edits", {})
    ids = {g["id"] for g in state["diffs"]}
    split = set(E.get("split", []))
    manual = [[i for i in grp if i in ids] for grp in E.get("merge", [])]
    taken = {i for grp in manual for i in grp}
    auto = []
    for grp in state.get("auto_merge", []):
        g2 = [i for i in grp if i in ids and i not in split and i not in taken]
        if len(g2) > 1:
            auto.append(g2)
            taken.update(g2)
    return [g for g in manual if len(g) > 1] + auto


def final_list(state):
    """最终放进交付的 Difference（按顺序），以及没放进去的和原因。
    合并进别条的：不单独成条，作为 “Also at” 跟在组头后面；被判为不是真变化的不跟。"""
    E = state.get("edits", {})
    by = {g["id"]: g for g in state["diffs"]}
    human = E.get("human", {})
    J = E.get("judge", {})

    def why_out(g):
        i = g["id"]
        if human.get(i) == "include":
            return None
        if human.get(i) == "exclude":
            return "用户移出"
        if g["filtered"] and i not in E.get("restore", {}):
            return "已过滤：" + g["why"]
        if g.get("covered_by") and i not in E.get("restore", {}):
            return "已归入 " + by[g["covered_by"]]["no"] + "（同一页范围里的版本号变化 / 整页增删，按交付规则不单独列出）"
        if J.get(i, {}).get("real") is False:
            return "AI 认为不是真变化：" + J[i].get("reason", "")
        return None

    absorbed = {}
    for grp in merge_groups(state):
        live = [i for i in grp if why_out(by[i]) is None]
        for i in live[1:]:
            absorbed[i] = live[0]
    inc, out = [], []
    for g in state["diffs"]:
        i = g["id"]
        why = why_out(g)
        if i in absorbed:
            continue
        if why and g["filtered"] and why.startswith("已过滤"):
            out.append((g, why)); continue
        g2 = dict(g)
        g2["merged"] = [by[x] for x, h in absorbed.items() if h == i]
        if g2["merged"]:
            g2["cases"] = sorted(set(g["cases"]).union(*[set(m["cases"]) for m in g2["merged"]]))
        (out if why else inc).append((g2, why))
    # 交付顺序：先按分组，再按类别（版本号 → 内容 → 新增 / 删除 / 整节 → 数字 → 日期编号 → 扫描页），同类里按页码
    order = {"margin": 0, "pages_add": 1, "pages_del": 1, "chg": 2, "add": 3, "del": 4, "section_add": 5, "section_del": 6, "num": 7, "data1": 8, "scan": 9}
    grp = E.get("group", {})
    inc.sort(key=lambda t: (grp.get(t[0]["id"], "~"), order.get(t[0]["kind"], 9), (t[0]["occ"][0]["pages_old"] or t[0]["occ"][0]["pages_new"] or [9999])[0]))
    return [g for g, _ in inc], out


def _need_filter_review(state):
    """要 AI 确认的过滤项。没有 Difference、直接结束的批次不需要（审核页里照样列出，用户可以加回）。"""
    if state.get("verdict") == "none":
        return []
    return [g for g in state["diffs"] if g["filtered"] and g["kind"] in REVIEW_KINDS]


def _shot_members(inc, E=None):
    """AI 要看的截图属于哪些条目。用户在审核页亲自加回的不算：用户自己在页面上看截图。"""
    hm = (E or {}).get("human", {})
    return [m for g in inc if hm.get(g["id"]) != "include" for m in [g] + g.get("merged", [])[:SHOTS_PER_DIFF - 1]]


def problems(state, shots=True):
    """验收：任何一条不满足，就不是最终版。shots=False：先不管截图（截图在 AI 判断完之后才生成）。"""
    E = state.get("edits", {})
    P = []
    for c, ck in state["checks"].items():
        if not ck["ok"]:
            P.append(f"Case{c} 自检没通过：对齐结果拼不回新版（{ck['bad']} 处）。这批结果不能用，请把 diag 发给维护者")
    inc, _ = final_list(state)
    J = E.get("judge", {})
    for g in state["diffs"]:
        i = g["id"]
        if not _needs_judge(g, E):
            continue
        v = J.get(i)
        if v is None:
            P.append(f"{g['no']}（{i}）还没有判断是不是真变化（judge）")
        elif v.get("real") is not False and g["occ"][0]["parts"] and not _evidence_ok(g, v.get("evidence", "")):
            P.append(f"{g['no']}（{i}）的 judge 缺 evidence，或 evidence 不是这一条里的原文：请照 changes 抄一个改动的旧词或新词，证明逐条看过")
    ok_f = set(E.get("filter_ok", [])) | set(E.get("restore", {}))
    for g in _need_filter_review(state):
        if g["id"] not in ok_f:
            P.append(f"{g['no']}（{g['id']}）已过滤（{g['cat']}），还没确认过滤得对（filter_ok 或 restore）")
    for g in inc:
        if E.get("human", {}).get(g["id"]) == "include" and not E.get("title", {}).get(g["id"]):
            continue                    # 用户亲自加回来的：没有 AI 标题时，交付文档用工具自动生成的标题和说明
        i = g["id"]
        t, d = E.get("title", {}).get(i, ""), E.get("desc", {}).get(i, "")
        if not t or not d:
            P.append(f"{g['no']}（{i}）缺标题或说明")
        if NOTREAL.search(t + " " + d):
            P.append(f"{g['no']}（{i}）的标题或说明写着“不是真变化”，却还在交付里。不是真变化请用 judge 标 real=false")
        texts = " ".join(key(y) for o in g["occ"] + [m["occ"][0] for m in g.get("merged", [])]
                         for x in [o["old_para"], o["new_para"], o["old"], o["new"]] + [p["old"] + p["new"] for p in o["parts"]]
                         for y in (x, redact(x)))     # AI 看到的是遮掉个人信息的文字，引用遮掉后的写法也算对
        for q in QUOTE.findall(d):
            if key(q) and key(q) not in texts:
                P.append(f"{g['no']}（{i}）说明里引用的“{q[:40]}”在这条差异的原文里找不到，请照原文写")
        if not E.get("group", {}).get(i):
            P.append(f"{g['no']}（{i}）还没分组（group）")
    if shots:                           # 只有工具标了“有风险”的截图（一边没有、跨页、框太多、扫描页）才要 AI 看图
        risk = state.get("shot_risk", {})
        for m in _shot_members(inc, E):
            if m["id"] in risk and m["id"] not in E.get("shot_ok", {}):
                P.append(f"{m['no']}（{m['id']}）的截图要看一下（{risk[m['id']]}）：见 for_ai.json 的 screenshots_to_check，写 shot_ok")
    return P


SHOTS_PER_DIFF = 1      # 每个 Difference 只放一组截图（组头那一处，整页）作代表；其他位置列在 “Also at”


def _needs_judge(g, E):
    """要 AI 判断的：没被过滤、没归入版本号 / 整页范围的；被用户或 AI 加回来的也要。"""
    i = g["id"]
    if E.get("human", {}).get(i) in ("include", "exclude"):
        return False                    # 用户在审核页亲自决定了交付 / 不交付，不再要求 AI 判断
    back = i in E.get("restore", {})
    return (not g["filtered"] and not g.get("covered_by")) or back


def _evidence_ok(g, ev):
    """evidence 必须是这一条改动里的原文（旧词或新词，遮过个人信息的写法也算）。"""
    k = key(ev or "")
    if not k:
        return False
    for o in g["occ"]:
        for p in o["parts"]:
            for x in (p["old"], p["new"], redact(p["old"]), redact(p["new"])):
                if k in key(x):
                    return True
    return False


def progress(state):
    """AI 做到哪了：每一类各要做多少、已做多少（edit、check 和审核页里都显示）。"""
    E = state.get("edits", {})
    J, ok_f, shot = E.get("judge", {}), set(E.get("filter_ok", [])) | set(E.get("restore", {})), E.get("shot_ok", {})
    need_j = [g for g in state["diffs"] if _needs_judge(g, E)]
    need_f = _need_filter_review(state)
    inc, _ = final_list(state)
    risk = state.get("shot_risk", {})
    need_s = [m for m in _shot_members(inc, E) if m["id"] in risk]
    return dict(judge=f"{sum(g['id'] in J for g in need_j)}/{len(need_j)}",
                filter_ok=f"{sum(g['id'] in ok_f for g in need_f)}/{len(need_f)}",
                shot_ok=f"{sum(m['id'] in shot for m in need_s)}/{len(need_s)}",
                title_desc=f"{sum(bool(E.get('title', {}).get(g['id'])) and bool(E.get('desc', {}).get(g['id'])) for g in inc)}/{len(inc)}",
                group=f"{sum(bool(E.get('group', {}).get(g['id'])) for g in inc)}/{len(inc)}")


def _clip(s, n):
    ws = (s or "").split()
    return " ".join(ws) if len(ws) <= n else " ".join(ws[:n]) + " …"


def for_ai_md(fa):
    """for_ai.json 的紧凑版（内容相同，一条几行）：AI 用读文件直接读，不用自己写脚本去分析 JSON。"""
    L = [f"# 待 AI 核对（policy-pdf-compare {fa['version']}）",
         "规则见 SKILL.md 第 2 步。所有判断用 [id]。读完全部内容后，一次写好完整的 ai.json，只运行一次 edit。",
         "不要自己写 Python / PowerShell 脚本分析本文件或 for_ai.json；文件长就分段读。",
         "进度：" + "｜".join(f"{k} {v}" for k, v in fa["progress"].items()), ""]
    D, F = fa["differences"], fa["filtered_to_review"]
    L.append(f"## A. 要判断的差异（{len(D)} 条）：每条写 judge（含 evidence）、title、desc、group")
    for x in D:
        L.append(f"[{x['id']}] {x['no']}｜{x['category']}｜{', '.join(x['cases'][:6])}{' …' if len(x['cases']) > 6 else ''}"
                 f"（{x['in_cases']}）｜旧 p{x['pages_old'][:3]} 新 p{x['pages_new'][:3]}｜{_clip(x.get('section'), 12)}")
        for c in x["changes"][:8]:
            L.append(f"  - “{_clip(c['old'], 30)}” → “{_clip(c['new'], 30)}”")
        if len(x["changes"]) > 8:
            L.append(f"  - …另有 {len(x['changes']) - 8} 处")
        L.append(f"  旧段：{_clip(x['old_paragraph'], 70)}")
        L.append(f"  新段：{_clip(x['new_paragraph'], 70)}")
        for o in x.get("other_occurrences", []):
            L.append(f"  其他 case {o['case']}：" + "；".join(f"“{_clip(c['old'], 12)}” → “{_clip(c['new'], 12)}”" for c in o["changes"][:3]))
        if x.get("covers"):
            L.append(f"  页范围：{x['covers']['page_range']}（这个范围里另有 {x['covers']['n_changes']} 处改动归到这一条）")
    L += ["", f"## B. 要确认的过滤项（{len(F)} 条）：过滤得对写进 filter_ok；其实是真变化写进 restore"]
    for x in F:
        L.append(f"[{x['id']}] {x['no']}｜{x['category']}｜{', '.join(x['cases'][:6])}（{x['in_cases']}）｜旧 p{x['pages_old'][:3]} 新 p{x['pages_new'][:3]}"
                 f"｜原因：{x.get('filtered_because', '')}")
        for c in x["changes"][:4]:
            L.append(f"  - “{_clip(c['old'], 30)}” → “{_clip(c['new'], 30)}”")
    if fa.get("merged_groups"):
        L += ["", "## C. 工具已按条款合并的组（组头的 title / desc 要概括整组；合错的写进 split）"]
        for g in fa["merged_groups"]:
            L.append(f"组头 [{g['head']}]：成员 " + ", ".join(g["members"]))
    if fa.get("merge_hints"):
        L += ["", "## D. 合并建议（同一种改法出现在不同位置，属于同一条款的才合并）"]
        for h in fa["merge_hints"][:50]:
            L.append("- " + json.dumps(h, ensure_ascii=False))
    if fa.get("covered_summary"):
        L += ["", "## E. 已归入版本号 / 整页增删（不需要判断，只写进对应那一条的 desc）",
              "- " + "，".join(f"{k}：{v} 处" for k, v in fa["covered_summary"].items())]
    if fa.get("screenshots_to_check"):
        L += ["", "## F. 要看的截图（写 shot_ok）"]
        for s in fa["screenshots_to_check"]:
            L.append(f"[{s['id']}] {s['no']}｜{s['risk']}｜旧 {s['screenshot_old']}｜新 {s['screenshot_new']}")
    return "\n".join(L) + "\n"
