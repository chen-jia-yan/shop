# policy-pdf-compare 命令入口
# python <skill>/scripts/pdfcmp run   --old 旧版文件夹或PDF --new 新版文件夹或PDF [--out 输出文件夹] [--cases 1,3]
# python <skill>/scripts/pdfcmp edit  ai.json [--out 输出文件夹]
# python <skill>/scripts/pdfcmp check [--out 输出文件夹]
# python <skill>/scripts/pdfcmp diag  [--out 输出文件夹]
# python <skill>/scripts/pdfcmp selftest
import os, sys, time, argparse, pathlib, warnings
from collections import Counter

warnings.filterwarnings("ignore")
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.setrecursionlimit(20000)

from common import VERSION, CASE_RE, read_json, write_json, log, fitz
import model, diff, group, shots, ai, export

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
    """保存结果和给 AI 的材料。交付文档不在这里生成：要在审核页里确认后点按钮生成。"""
    out, wd, sd = _dirs(out)
    state["confirmed"] = False
    write_json(wd / "state.json", state)
    write_json(wd / "for_ai.json", ai.for_ai(state, sd))
    old_html = out / "差异汇总.html"           # 旧版本留下的只读页，不再使用
    if old_html.exists():
        old_html.unlink()
    for f in ("交付文档.docx", "交付文档.xlsx"):
        if (out / f).exists():
            try:
                (out / f).unlink()
            except PermissionError:
                log(f"⚠ {f} 正在被打开，没能删掉旧文件；生成前请先关闭")
    P = ai.problems(state)
    write_json(wd / "manifest.json", dict(final=False, confirmed=False, at=time.time(), problems=len(P)))
    return P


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
    state = dict(version=VERSION, cases=sorted(pairs), stats=stats, checks=checks, shots=shot_st, diffs=diffs,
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
    log("审核页：AI 核对完（edit 显示 ✓）后会自动在浏览器打开，不需要手动操作")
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
    if P:
        log(f"AI 还没核对完，还有 {len(P)} 项：")
        for x in P[:30]:
            log("  - " + x)
        if len(P) > 30:
            log(f"  …… 另有 {len(P) - 30} 项")
    else:
        pg = ai.progress(state)
        log(f"✓ AI 核对完成：判断 {pg['judge']}｜过滤确认 {pg['filter_ok']}｜截图核对 {pg['shot_ok']}｜标题说明 {pg['title_desc']}｜分组 {pg['group']}")
        _auto_open(a)


def _auto_open(a, browser=True):
    """AI 核对完就自动打开审核页：后台服务、不开终端窗口、只有一个。selftest 里不打开。"""
    if os.environ.get("PDFCMP_NO_OPEN"):
        return None
    import server
    write_json(LAST, dict(out=str(_outdir(a))))
    try:
        return server.open_page(browser=browser)
    except Exception as e:
        log("✗ 审核页没打开：" + type(e).__name__ + "，详情见 " + str(server.LOG))


def check(a):
    out = _outdir(a)
    _, wd, _ = _dirs(out)
    state = read_json(wd / "state.json")
    man = read_json(wd / "manifest.json", {})
    if not state:
        sys.exit("✗ 没找到对比结果，先运行 run")
    P = ai.problems(state)
    files = [out / f for f in ("交付文档.docx", "交付文档.xlsx")]
    pg = ai.progress(state)
    log(f"AI 核对进度：判断 {pg['judge']}｜过滤确认 {pg['filter_ok']}｜截图核对 {pg['shot_ok']}｜标题说明 {pg['title_desc']}｜分组 {pg['group']}（每一项都要是 N/N）")
    ncov = sum(1 for g in state["diffs"] if g.get("covered_by"))
    log(f"归入版本号变化 / 整页增删：{ncov} 条（不单独交付，审核页“没放进交付的”和 Excel 里可查）")
    if not P and not man.get("confirmed"):
        log("AI 已核对完，等用户在审核页确认后点“生成交付 Word / Excel”")
        _auto_open(a, browser=False)
        sys.exit(1)
    if P or not man.get("final") or not all(f.exists() for f in files):
        log(f"✗ 还不是最终版（{len(P)} 项待办）：")
        for x in P[:30]:
            log("  - " + x)
        sys.exit(1)
    log(f"✓ 产物齐全，已是最终版：交付 {man.get('n')} 条")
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
    for n in ("check", "diag", "open"):
        sp.add_parser(n).add_argument("--out")
    sp.add_parser("selftest")
    sp.add_parser("serve")
    sp.add_parser("stop")
    a = ap.parse_args()
    if a.cmd == "selftest":
        import selftest
        sys.exit(selftest.main())
    if a.cmd in ("open", "serve", "stop"):
        import server
        if a.cmd == "open" and getattr(a, "out", None):
            write_json(LAST, dict(out=str(pathlib.Path(a.out).resolve())))
        return {"open": server.open_page, "serve": server.serve, "stop": server.stop}[a.cmd]()
    {"run": run, "edit": edit, "check": check, "diag": diag}[a.cmd](a)


if __name__ == "__main__":
    main()
