# AI 这一步：导出给 AI 看的材料、合并 AI 的判断、验收
import re
from common import key, read_json, write_json, VERSION

REVIEW_KINDS = ("data", "moved", "reorder")      # 这几类过滤要 AI 逐条确认；“只是换行”是文字完全相同，不需要
NOTREAL = re.compile(r"not\s+an?\s+(real|actual|true|genuine)\s+(change|difference)|no\s+(real|actual|substantive)\s+(change|difference)|"
                     r"only\s+(a\s+)?(line\s*break|wrap|layout|position)|same\s+text|identical\s+text|"
                     r"不是真|没有实际|只是换行|只是断行|内容相同|文字相同|没有变化")
QUOTE = re.compile("[\u201c\"]([^\u201d\"]{2,200})[\u201d\"]")


def for_ai(state, shot_dir):
    D = state["diffs"]
    hints = state.get("merge_hints", [])
    kept, filt = [], []
    for g in D:
        o = g["occ"][0]
        base = dict(id=g["id"], no=g["no"], category=g["cat"], section=o.get("section", ""),
                    cases=["Case" + str(c) for c in g["cases"]], in_cases=f"{len(g['cases'])}/{g['n_cases']}",
                    pages_old=o["pages_old"], pages_new=o["pages_new"],
                    changes=[dict(old=p["old"], new=p["new"]) for p in o["parts"]],
                    old_text=o["old"], new_text=o["new"], old_paragraph=o["old_para"], new_paragraph=o["new_para"])
        if len(g["occ"]) > 1:
            base["other_occurrences"] = [dict(case="Case" + str(x["case"]), changes=[dict(old=p["old"], new=p["new"]) for p in x["parts"]])
                                         for x in g["occ"][1:6]]
        if g["filtered"]:
            if g["kind"] in REVIEW_KINDS:
                base["filtered_because"] = g["why"]
                filt.append(base)
        else:
            sh = o.get("shot") or {}
            base["screenshot_old"] = str(shot_dir / sh["old"]["png"]) if sh.get("old", {}).get("png") else None
            base["screenshot_new"] = str(shot_dir / sh["new"]["png"]) if sh.get("new", {}).get("png") else None
            base["screenshot_note"] = "；".join(x for x in (sh.get("old", {}).get("note"), sh.get("new", {}).get("note")) if x)
            kept.append(base)
    return dict(version=VERSION, how_to="见 SKILL.md 第 2 步。所有判断用 id，不用 D 编号。",
                differences=kept, filtered_to_review=filt, merge_hints=hints,
                current=state.get("edits", {}))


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
    known = {"judge", "title", "desc", "shot_ok", "merge", "restore", "filter_ok", "human", "group", "by"}
    errs = [f"不认识的字段：{k}" for k in new if k not in known]
    for sec in ("judge", "title", "desc", "shot_ok", "restore", "human", "group"):
        for i in (new.get(sec) or {}):
            if i not in by:
                errs.append(f"{sec} 里的 id 不存在：{i}（要用 for_ai.json 里的 id，不是 D 编号）")
    for grp in new.get("merge") or []:
        for i in grp:
            if i not in by:
                errs.append(f"merge 里的 id 不存在：{i}")
    for i in new.get("filter_ok") or []:
        if i not in by:
            errs.append(f"filter_ok 里的 id 不存在：{i}")
    for i, v in (new.get("judge") or {}).items():
        if not isinstance(v, dict) or "real" not in v:
            errs.append(f"judge[{i}] 要写成 {{\"real\": true/false, \"reason\": \"...\"}}")
        elif v["real"] is False and not v.get("reason"):
            errs.append(f"judge[{i}] 判为不是真变化，必须写 reason")
    state["edits"] = _merge_edits(state.get("edits", {}), {k: v for k, v in new.items() if k in known})
    return errs


def final_list(state):
    """最终放进交付的 Difference（按顺序），以及没放进去的和原因。"""
    E = state.get("edits", {})
    by = {g["id"]: g for g in state["diffs"]}
    human = E.get("human", {})
    absorbed = {}
    for grp in E.get("merge", []):
        head = next((i for i in grp if i in by), None)
        for i in grp:
            if i != head and i in by:
                absorbed[i] = head
    inc, out = [], []
    for g in state["diffs"]:
        i = g["id"]
        if i in absorbed:
            continue
        restored = i in E.get("restore", {})
        why = None
        if g["filtered"] and not restored:
            why = "已过滤：" + g["why"]
        elif E.get("judge", {}).get(i, {}).get("real") is False:
            why = "AI 认为不是真变化：" + E["judge"][i].get("reason", "")
        if human.get(i) == "include":
            why = None
        elif human.get(i) == "exclude":
            why = "用户移出"
        if g["filtered"] and not restored and human.get(i) != "include":
            continue
        g2 = dict(g)
        g2["merged"] = [by[x] for x, h in absorbed.items() if h == i]
        if g2["merged"]:
            g2["cases"] = sorted(set(g["cases"]).union(*[set(m["cases"]) for m in g2["merged"]]))
        (out if why else inc).append((g2, why))
    # 交付顺序：先按类别（版本号 → 内容 → 新增 / 删除 / 整节 → 数字 → 日期编号 → 扫描页），同类里按页码
    order = {"margin": 0, "chg": 1, "add": 2, "del": 3, "section_add": 4, "section_del": 5, "num": 6, "data1": 7, "scan": 8}
    grp = E.get("group", {})
    inc.sort(key=lambda t: (grp.get(t[0]["id"], "~"), order.get(t[0]["kind"], 9), (t[0]["occ"][0]["pages_old"] or t[0]["occ"][0]["pages_new"] or [9999])[0]))
    return [g for g, _ in inc], out


def problems(state):
    """验收：任何一条不满足，就不是最终版。"""
    E = state.get("edits", {})
    P = []
    for c, ck in state["checks"].items():
        if not ck["ok"]:
            P.append(f"Case{c} 自检没通过：对齐结果拼不回新版（{ck['bad']} 处）。这批结果不能用，请把 diag 发给维护者")
    inc, _ = final_list(state)
    J = E.get("judge", {})
    for g in state["diffs"]:
        if not g["filtered"] and g["id"] not in J and g["id"] not in {x for grp in E.get("merge", []) for x in grp[1:]}:
            P.append(f"{g['no']}（{g['id']}）还没有判断是不是真变化（judge）")
    ok_f = set(E.get("filter_ok", [])) | set(E.get("restore", {}))
    for g in state["diffs"]:
        if g["filtered"] and g["kind"] in ("data", "moved", "reorder") and g["id"] not in ok_f:
            P.append(f"{g['no']}（{g['id']}）已过滤（{g['cat']}），还没确认过滤得对（filter_ok 或 restore）")
    for g in inc:
        i = g["id"]
        t, d = E.get("title", {}).get(i, ""), E.get("desc", {}).get(i, "")
        if not t or not d:
            P.append(f"{g['no']}（{i}）缺标题或说明")
        if NOTREAL.search(t + " " + d):
            P.append(f"{g['no']}（{i}）的标题或说明写着“不是真变化”，却还在交付里。不是真变化请用 judge 标 real=false")
        texts = " ".join(key(x) for o in g["occ"] + [m["occ"][0] for m in g.get("merged", [])]
                         for x in [o["old_para"], o["new_para"], o["old"], o["new"]] + [p["old"] + p["new"] for p in o["parts"]])
        for q in QUOTE.findall(d):
            if key(q) and key(q) not in texts:
                P.append(f"{g['no']}（{i}）说明里引用的“{q[:40]}”在这条差异的原文里找不到，请照原文写")
        if not E.get("group", {}).get(i):
            P.append(f"{g['no']}（{i}）还没分组（group）")
        if i not in E.get("shot_ok", {}):
            P.append(f"{g['no']}（{i}）的截图还没看（shot_ok）")
    return P
