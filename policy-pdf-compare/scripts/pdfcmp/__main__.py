# policy-pdf-compare 命令入口
# python <skill>/scripts/pdfcmp run   --old 旧版文件夹或PDF --new 新版文件夹或PDF [--out 输出文件夹] [--cases 1,3]
# python <skill>/scripts/pdfcmp edit  ai.json [--out 输出文件夹]
# python <skill>/scripts/pdfcmp review [--out 输出文件夹]     打开审核页：人工确认、生成 Word / Excel
# python <skill>/scripts/pdfcmp build  [--out 输出文件夹]     不开网页，按已确认的内容生成
# python <skill>/scripts/pdfcmp check [--out 输出文件夹]
# python <skill>/scripts/pdfcmp diag  [--out 输出文件夹]
# python <skill>/scripts/pdfcmp selftest
import sys, time, argparse, pathlib, warnings
from collections import Counter

warnings.filterwarnings("ignore")
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.setrecursionlimit(20000)

from common import VERSION, CASE_RE, read_json, write_json, log, fitz
import model, diff, group, shots, ai, export, review

LAST = pathlib.Path.home() / ".pdfcmp" / "last.json"


def pair(old, new):
    old, new = pathlib.Path(old), pathlib.Path(new)
    if old.is_file() and new.is_file():
        return {1: (old, new)}, dict(only_old=0, only_new=0, dup=0)
    if not old.is_dir() or not new.is_dir():
        sys.exit("✗ 路径不对：--old / --new 要么都是 PDF 文件，要么都是文件夹")
    def idx(d):
        out = {}
        dup = 0
        fs = sorted(d.glob("*.pdf"))
        for p in fs:
            m = CASE_RE.search(p.name)
            if m:
                c = int(m.group(1))
                dup += c in out
                out[c] = p          # 同一 case 有多份时用排序最后一份，并在输出里提示
        if not out and len(fs) == 1:
            out[1] = fs[0]
        return out, dup
    co, d1 = idx(old)
    cn, d2 = idx(new)
    both = sorted(set(co) & set(cn))
    return {c: (co[c], cn[c]) for c in both}, dict(only_old=len(set(co) - set(cn)), only_new=len(set(cn) - set(co)), dup=d1 + d2)


def _dirs(out):
    out = pathlib.Path(out)
    return out, out / ".pdfcmp", out / ".pdfcmp" / "shots"


def _outdir(a):
    if a.out:
        return pathlib.Path(a.out)
    last = read_json(LAST, {})
    if last.get("out"):
        return pathlib.Path(last["out"])
    sys.exit("✗ 找不到上一次的输出文件夹，请加 --out")


def _write_all(state, out):
    """保存对比结果、给 AI 的材料、静态审核页。Word / Excel 只在审核页里点“生成”时才写。"""
    out, wd, sd = _dirs(out)
    write_json(wd / "state.json", state)
    write_json(wd / "for_ai.json", ai.for_ai(state, sd))
    review.write_static(state, out)
    return ai.problems(state)


def run(a):
    pairs, pst = pair(a.old, a.new)
    if a.cases:
        want = {int(x) for x in a.cases.split(",")}
        pairs = {c: v for c, v in pairs.items() if c in want}
    if not pairs:
        sys.exit("✗ 没有能配对的 case：文件名里要有 Case 编号，且旧版、新版两边编号一致")
    out = pathlib.Path(a.out) if a.out else pathlib.Path(a.new).resolve().parent / "对比结果"
    out, wd, sd = _dirs(out)
    wd.mkdir(parents=True, exist_ok=True)
    prev = read_json(wd / "state.json", {})
    log(f"policy-pdf-compare {VERSION}｜{len(pairs)} 个 case｜只有旧版 {pst['only_old']}，只有新版 {pst['only_new']}"
        + (f"｜同一 case 有多份文件 {pst['dup']}（用了排序最后一份）" if pst["dup"] else ""))
    C, docs, stats, checks = [], {}, {}, {}
    for c, (po, pn) in sorted(pairs.items()):
        t0 = time.time()
        do, dn = model.load_pair(po, pn)
        t1 = time.time()
        res = diff.compare(do, dn)
        t2 = time.time()
        kinds = Counter(h["kind"] for h in res["hunks"])
        checks[c] = res["check"]
        stats[c] = dict(pages=[len(do["P"]), len(dn["P"])],
                        kinds_old=dict(Counter(p["kind"] for p in do["P"])), kinds_new=dict(Counter(p["kind"] for p in dn["P"])),
                        twocol=[sum(p["twocol"] for p in do["P"]), sum(p["twocol"] for p in dn["P"])],
                        hf_kinds=[do["rep"], dn["rep"]], hf_cross=[do.get("hf_cross"), dn.get("hf_cross")], hunks=dict(kinds), margin=res["margin"]["stat"],
                        margin_items=len(res["margin"]["items"]), scans=res["scans"]["stat"], scan_items=len(res["scans"]["items"]),
                        sec=round(time.time() - t0, 1), t_load=round(t1 - t0, 1), t_compare=round(t2 - t1, 1),
                        t_old=do.get("t"), t_new=dn.get("t"))
        C.append(dict(case=c, do=do, dn=dn, res=res, marks_old=group.run_marks(po), marks_new=group.run_marks(pn)))
        docs[c] = (do, dn)
        log(f"  Case{c}：{len(do['P'])} / {len(dn['P'])} 页｜差异段 {sum(kinds.values())}（"
            + "，".join(f"{group.CAT[k]} {v}" for k, v in kinds.most_common()) + f"）｜页眉页脚变化 {len(res['margin']['items'])}"
            + f"｜扫描页变化 {len(res['scans']['items'])}｜自检 {'通过' if res['check']['ok'] else '不通过'}｜{stats[c]['sec']}s")
    diffs = group.build(C)
    n_cov = group.cover(diffs)
    t3 = time.time()
    shot_st = shots.shoot(diffs, docs, sd)
    shot_st["sec"] = round(time.time() - t3, 1)
    for d in docs.values():
        d[0]["pdf"].close(); d[1]["pdf"].close()
    old_edits = prev.get("edits", {}) if prev.get("version") == VERSION else {}
    ids = {g["id"] for g in diffs}
    edits = {k: ({i: v for i, v in vv.items() if i in ids} if isinstance(vv, dict) else
                 [x for x in vv if (x in ids if isinstance(x, str) else all(i in ids for i in x))] if isinstance(vv, list) else vv)
             for k, vv in old_edits.items()}
    state = dict(version=VERSION, cases=sorted(pairs), files={str(c): [str(v[0]), str(v[1])] for c, v in pairs.items()},
                 stats=stats, checks=checks, shots=shot_st, diffs=diffs,
                 merge_hints=group.merge_hints(diffs), auto_merge=group.section_merges(diffs), edits=edits)
    P = _write_all(state, out)
    write_json(LAST, dict(out=str(out)))
    kept = [g for g in diffs if not g["filtered"] and not g.get("covered_by")]
    fc = Counter(g["cat"] for g in diffs if g["filtered"])
    log(f"结果：要交付候选 {len(kept)} 条（" + "，".join(f"{k} {v}" for k, v in Counter(g['cat'] for g in kept).most_common())
        + "）｜已过滤 " + str(sum(fc.values())) + " 条（" + "，".join(f"{k} {v}" for k, v in fc.most_common()) + "）")
    log(f"归入版本号变化 / 整页增删（同一页范围，不单独截图，审核页和 Excel 里可查）：{n_cov} 条")
    log(f"截图：两边都有 {shot_st['ok']}，只有一边 {shot_st['one_side']}，没有 {shot_st['none']}｜{shot_st['sec']}s")
    if not all(ck["ok"] for ck in checks.values()):
        log("✗ 自检没通过：对齐结果拼不回新版。不要交付，运行 diag 把输出发给维护者")
    log(f"静态审核页（只能看）：{out / '差异汇总.html'}　要逐条确认、生成 Word：运行 review")
    log(f"给 AI 的材料：{wd / 'for_ai.json'}（还需要 AI 完成第 2 步，共 {len(P)} 项待办）")


def edit(a):
    out = _outdir(a)
    _, wd, _ = _dirs(out)
    state = read_json(wd / "state.json")
    if not state:
        sys.exit("✗ 没找到对比结果，先运行 run")
    new = read_json(pathlib.Path(a.file))
    if not isinstance(new, dict):
        sys.exit("✗ ai.json 不是 JSON 对象")
    errs = ai.apply_edits(state, new)
    P = _write_all(state, out)
    for e in errs:
        log("✗ " + e)
    pg = ai.progress(state)
    log(f"AI 核对进度：判断 {pg['judge']}｜过滤确认 {pg['filter_ok']}｜截图核对 {pg['shot_ok']}｜标题说明 {pg['title_desc']}｜分组 {pg['group']}")
    if P:
        log(f"AI 这一步还没做完，还有 {len(P)} 项：")
        for x in P[:30]:
            log("  - " + x)
        if len(P) > 30:
            log(f"  …… 另有 {len(P) - 30} 项")
    else:
        log("✓ AI 核对已做完。下一步请用户运行 review 打开审核页，逐条确认后点“生成 Word / Excel”")


def review_cmd(a):
    out = _outdir(a)
    _, wd, _ = _dirs(out)
    state = read_json(wd / "state.json")
    if not state:
        sys.exit("✗ 没找到对比结果，先运行 run")
    review.write_static(state, out)
    review.serve(out, open_browser=not a.no_browser)


def build_cmd(a):
    """不开网页、直接按已确认的内容生成（审核页里点“生成”效果一样）。"""
    out = _outdir(a)
    _, wd, _ = _dirs(out)
    state = read_json(wd / "state.json")
    if not state:
        sys.exit("✗ 没找到对比结果，先运行 run")
    err, res = review.build(state, out)
    if err:
        sys.exit("✗ " + err)
    write_json(wd / "state.json", state)
    review.write_static(state, out)
    log(f"✓ 已生成：{res['n']} 条 Difference（还有 {res['pending']} 条没确认，没写进 Word）")
    log("  " + res["docx"])
    log("  " + res["xlsx"])


def check(a):
    out = _outdir(a)
    _, wd, _ = _dirs(out)
    state = read_json(wd / "state.json")
    if not state:
        sys.exit("✗ 没找到对比结果，先运行 run")
    pg = ai.progress(state)
    log(f"AI 核对进度：判断 {pg['judge']}｜过滤确认 {pg['filter_ok']}｜截图核对 {pg['shot_ok']}｜标题说明 {pg['title_desc']}｜分组 {pg['group']}（每一项都要是 N/N）")
    ncov = sum(1 for g in state["diffs"] if g.get("covered_by"))
    log(f"归入版本号变化 / 整页增删：{ncov} 条（不单独交付，审核页“没放进交付的”和 Excel 里可查）")
    items, pending, _ = export.deliver(state)
    log(f"人工确认：确认交付 {len(items)} 条｜待确认 {len(pending)} 条")
    P = ai.problems(state)
    b = state.get("built") or {}
    files = [out / f for f in ("差异汇总.html", "交付文档.docx", "交付文档.xlsx")]
    bad = False
    if P:
        log(f"✗ AI 核对还没做完（{len(P)} 项）：")
        for x in P[:30]:
            log("  - " + x)
        bad = True
    if not b or not all(f.exists() for f in files):
        log("✗ 还没在审核页生成交付文档：请用户运行 review，逐条确认后点“生成 Word / Excel”")
        bad = True
    elif sorted(b.get("ids", [])) != sorted(g["id"] for g in items):
        log("✗ 生成交付文档之后又改过确认结果：请在审核页重新点“生成 Word / Excel”")
        bad = True
    if bad:
        sys.exit(1)
    log(f"✓ 产物齐全，已是最终版：交付 {b['n']} 条（生成于 {b['at']}）")
    for f in files:
        log("  " + str(f))


def diag(a):
    out = _outdir(a)
    state = read_json(_dirs(out)[1] / "state.json")
    if not state:
        sys.exit("✗ 没找到对比结果")
    log(f"diag｜工具 {state['version']}｜PyMuPDF {getattr(fitz, 'VersionBind', '?')}｜Python {sys.version.split()[0]}")
    for c, s in state["stats"].items():
        ck = state["checks"][c]
        log(f"Case{c}：页 {s['pages']}｜页类型 旧 {s['kinds_old']} 新 {s['kinds_new']}｜两栏页 {s['twocol']}｜页眉页脚种类 {s['hf_kinds']}"
            f"｜差异段 {s['hunks']}｜页眉页脚 {s['margin']} 变化 {s['margin_items']}｜扫描页 {s['scans']} 变化 {s['scan_items']}"
            f"｜自检 {'通过' if ck['ok'] else '不通过 ' + str(ck['bad'])}｜词 {ck['words_old']}/{ck['words_new']} 相同 {ck['words_equal']}｜{s['sec']}s")
    D = state["diffs"]
    log("Difference：" + str(dict(Counter((g["cat"], g["filtered"]) for g in D))))
    for c, s in state["stats"].items():
        log(f"Case{c} 用时：读 PDF {s.get('t_load')}s（旧 {s.get('t_old')}，新 {s.get('t_new')}）｜对比 {s.get('t_compare')}s")
    for g in D:
        if not g["filtered"]:
            o = g["occ"][0]
            log(f"  {g['no']} {g['kind']}｜case {len(g['cases'])}｜旧 p{o['pages_old'][:3]} 新 p{o['pages_new'][:3]}｜改动 {len(o['parts'])} 处，词数 旧 {sum(len(p['old'].split()) for p in o['parts'])} / 新 {sum(len(p['new'].split()) for p in o['parts'])}")
    log("截图：" + str(state["shots"]) + "｜跨 case 出现次数：" + str(dict(Counter(len(g["cases"]) for g in D if not g["filtered"]))))
    log(f"AI 待办：{len(ai.problems(state))}｜已写：" + str({k: len(v) for k, v in state.get("edits", {}).items() if isinstance(v, (dict, list))}))
    log("（以上只有数字，没有保单内容和文件名）")


def main():
    ap = argparse.ArgumentParser(prog="pdfcmp")
    sp = ap.add_subparsers(dest="cmd", required=True)
    r = sp.add_parser("run"); r.add_argument("--old", required=True); r.add_argument("--new", required=True)
    r.add_argument("--out"); r.add_argument("--cases")
    e = sp.add_parser("edit"); e.add_argument("file"); e.add_argument("--out")
    rv = sp.add_parser("review"); rv.add_argument("--out"); rv.add_argument("--no-browser", action="store_true")
    for n in ("check", "diag", "build"):
        sp.add_parser(n).add_argument("--out")
    sp.add_parser("selftest")
    a = ap.parse_args()
    if a.cmd == "selftest":
        import selftest
        sys.exit(selftest.main())
    {"run": run, "edit": edit, "check": check, "diag": diag, "review": review_cmd, "build": build_cmd}[a.cmd](a)


if __name__ == "__main__":
    main()
