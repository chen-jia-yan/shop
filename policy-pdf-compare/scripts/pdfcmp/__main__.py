# policy-pdf-compare 命令入口
# python <skill>/scripts/pdfcmp run    --old 旧版文件夹或PDF --new 新版文件夹或PDF [--out 输出文件夹] [--cases 1,3] [--jobs N]
# python <skill>/scripts/pdfcmp status [--out 输出文件夹]        后台对比还没完成时，接着等结果
# python <skill>/scripts/pdfcmp edit   ai.json [--out 输出文件夹]
# python <skill>/scripts/pdfcmp check  [--out 输出文件夹]
# python <skill>/scripts/pdfcmp diag   [--out 输出文件夹]
# python <skill>/scripts/pdfcmp open | stop | selftest
# python <skill>/scripts/pdfcmp compare-state 第一份state.json 第二份state.json
import os, sys, time, json, argparse, pathlib, warnings, threading
from collections import Counter

warnings.filterwarnings("ignore")
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.setrecursionlimit(20000)

from common import VERSION, CASE_RE, read_json, write_json, log, fitz
import model, group, ai, worker

LAST = pathlib.Path.home() / ".pdfcmp" / "last.json"
HERE = str(pathlib.Path(__file__).resolve().parent)
WAIT = 240          # 一条命令最多等 240 秒就返回（Copilot 等终端输出最多 300 秒，不能超过它）


class UserError(Exception):
    """给用户看的错误（不含文件名和保单内容）。"""


def pair(old, new):
    old, new = pathlib.Path(old), pathlib.Path(new)
    if old.is_file() and new.is_file():
        return {1: (old, new)}, dict(only_old=0, only_new=0, dup=0)
    if not old.is_dir() or not new.is_dir():
        raise UserError("✗ 路径不对：--old / --new 要么都是 PDF 文件，要么都是文件夹")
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


def _pairs(a):
    pairs, pst = pair(a.old, a.new)
    if a.cases:
        want = {int(x) for x in a.cases.split(",")}
        pairs = {c: v for c, v in pairs.items() if c in want}
    if not pairs:
        raise UserError("✗ 没有能配对的 case：文件名里要有 Case 编号，且旧版、新版两边编号一致")
    return pairs, pst


def _dirs(out):
    out = pathlib.Path(out)
    return out, out / ".pdfcmp", out / ".pdfcmp" / "shots"


def _outdir(a):
    if getattr(a, "out", None):
        return pathlib.Path(a.out).resolve()
    last = read_json(LAST, {})
    if last.get("out"):
        return pathlib.Path(last["out"])
    sys.exit("✗ 找不到上一次的输出文件夹，请加 --out")


def _run_out(a):
    return (pathlib.Path(a.out) if a.out else pathlib.Path(a.new).resolve().parent / "对比结果").resolve()


def _save(state, out):
    """保存结果和给 AI 的材料。交付文档不在这里生成：要在审核页里确认后点按钮生成。返回待办列表。"""
    out, wd, sd = _dirs(out)
    state["confirmed"] = False
    P = ai.problems(state)
    write_json(wd / "state.json", state)
    fa = ai.for_ai(state, sd)
    write_json(wd / "for_ai.json", fa)
    (wd / "for_ai.md").write_text(ai.for_ai_md(fa), encoding="utf-8")     # 同样内容的紧凑版：AI 直接读这个
    (wd / "todo.txt").write_text("\n".join(P), encoding="utf-8")
    for f in ("差异汇总.html", "交付文档.docx", "交付文档.xlsx"):     # 旧的产物（含以前版本的 Excel）已经过期
        if (out / f).exists():
            try:
                (out / f).unlink()
            except PermissionError:
                log(f"⚠ {f} 正在被打开，没能删掉旧文件；生成前请先关闭")
    write_json(wd / "manifest.json", dict(final=False, confirmed=False, at=time.time(), problems=len(P), verdict=state.get("verdict")))
    return P


def _clist(cs, n=15):
    s = "、".join("Case" + str(c) for c in cs[:n])
    return s + (f" 等 {len(cs)} 个" if len(cs) > n else "")


def run_job(a, progress=None):
    """对比的全部工作（后台进程里执行；selftest 也直接调用）。不截图：截图在 AI 判断完之后才做。"""
    T0 = time.time()
    pairs, pst = _pairs(a)
    out = _run_out(a)
    out, wd, sd = _dirs(out)
    wd.mkdir(parents=True, exist_ok=True)
    for f in sd.glob("*.png") if sd.exists() else []:     # 上一次的截图已经过期
        try:
            f.unlink()
        except Exception:
            pass
    model.clean_cache()
    prev = read_json(wd / "state.json", {})
    jobs = getattr(a, "jobs", None) or worker.default_jobs(len(pairs))
    R, used = worker.run_all(pairs, jobs, progress)
    t1 = time.time()
    cases = sorted(pairs)
    stats = {c: R[c]["stat"] for c in cases}
    checks = {c: R[c]["check"] for c in cases}
    (wd / "run_log.txt").write_text("\n".join(R[c]["line"] for c in cases), encoding="utf-8")   # 每个 case 的明细（没有文件名）
    diffs = group.build([R[c]["items"] for c in cases], len(cases))
    n_cov = group.cover(diffs)
    old_edits = prev.get("edits", {}) if prev.get("version") == VERSION else {}
    ids = {g["id"] for g in diffs}
    edits = {k: ({i: v for i, v in vv.items() if i in ids} if isinstance(vv, dict) else
                 [x for x in vv if (x in ids if isinstance(x, str) else all(i in ids for i in x))] if isinstance(vv, list) else vv)
             for k, vv in old_edits.items()}
    kept = [g for g in diffs if not g["filtered"] and not g.get("covered_by")]
    bad = [c for c in cases if not checks[c]["ok"]]
    verdict = "error" if bad else ("review" if kept else "none")
    hits = sum(R[c]["cached"] for c in cases)
    timing = dict(wall=round(time.time() - T0, 1), load=round(sum(R[c]["t_load"] for c in cases), 1),
                  compare=round(sum(R[c]["t_compare"] for c in cases), 1), group=round(time.time() - t1, 1), jobs=used, cache_hits=hits)
    state = dict(version=VERSION, cases=cases, stats=stats, checks=checks, verdict=verdict, timing=timing,
                 files={str(c): [str(pairs[c][0].resolve()), str(pairs[c][1].resolve())] for c in cases},
                 wsig={str(c): R[c]["wsig"] for c in cases}, shots={}, shot_risk={}, diffs=diffs,
                 merge_hints=group.merge_hints(diffs), auto_merge=group.section_merges(diffs), edits=edits)
    P = _save(state, out)
    write_json(LAST, dict(out=str(out)))

    n = len(cases)
    fc = Counter(g["cat"] for g in diffs if g["filtered"])
    nrev = len(ai._need_filter_review(state))
    L = [f"policy-pdf-compare {VERSION}｜{n} 个 case｜只有旧版 {pst['only_old']}，只有新版 {pst['only_new']}"
         + (f"｜同一 case 有多份文件 {pst['dup']}（用了排序最后一份）" if pst["dup"] else ""),
         f"✓ 对比完成，用时 {timing['wall']}s（{used} 个进程并行；读取合计 {timing['load']}s，对比合计 {timing['compare']}s；"
         f"缓存命中 {hits}/{2 * n} 份 PDF）"]
    if bad:
        L.append(f"✗ 自检没通过：{_clist(bad)}（对齐结果拼不回新版）。这批结果不能交付，运行 diag 把输出发给维护者")
    elif verdict == "none":
        L.append(f"结论：没有 Difference —— {n} 个 case 的新版与旧版内容一致，自检全部通过。")
    else:
        cs = sorted({c for g in kept for c in g["cases"]})
        L.append(f"结论：有 Difference 的 case {len(cs)} 个：{_clist(cs)}（其余 {n - len(cs)} 个与旧版一致）")
        L.append(f"交付候选 {len(kept)} 条（" + "，".join(f"{k} {v}" for k, v in Counter(g['cat'] for g in kept).most_common())
                 + f"）｜归入版本号 / 整页增删的改动 {n_cov} 处（不单独交付）｜要 AI 确认的过滤项 {nrev} 条")
    if fc:
        L.append("已过滤、不算 Difference 的 " + str(sum(fc.values())) + " 处（" + "，".join(f"{k} {v}" for k, v in fc.most_common())
                 + "），审核页里可以展开查看")
    return dict(lines=L, verdict=verdict, for_ai=str(wd / "for_ai.md"), todo=len(P), out=str(out))


# ---------- run：后台对比，命令本身最多等 240 秒 ----------

def _job_file(out):
    return _dirs(out)[1] / "job.json"


def _read_job(out):
    for _ in range(5):
        try:
            return read_json(_job_file(out), {}) or {}
        except Exception:
            time.sleep(0.3)
    return {}


def _alive(j):
    now = time.time()
    if j.get("status") == "starting":
        return now - j.get("at", 0) < 60
    return j.get("status") == "running" and now - j.get("beat", 0) < 120


def run(a):
    try:
        pairs, _ = _pairs(a)
    except UserError as e:
        sys.exit(str(e))
    out = _run_out(a)
    _dirs(out)[1].mkdir(parents=True, exist_ok=True)
    write_json(LAST, dict(out=str(out)))
    if a.fg:
        r = run_job(a)
        for x in r["lines"]:
            log(x)
        return _after(out, dict(status="done", **r))
    args = dict(old=str(pathlib.Path(a.old).resolve()), new=str(pathlib.Path(a.new).resolve()), cases=a.cases or "")
    j = _read_job(out)
    if _alive(j):
        if j.get("args") == args:
            log("同样的对比已经在后台运行，接着等它的结果（不会重新开始）")
            return _wait(out, a.wait)
        sys.exit(f"✗ 这个输出文件夹里另一组对比还在后台运行（{j.get('done', 0)}/{j.get('total', '?')}）。"
                 f"等它完成（运行 status 查看）后再运行，或换一个 --out")
    write_json(_job_file(out), dict(status="starting", args=args, at=time.time(), beat=time.time(), done=0, total=len(pairs)))
    import bg
    cmd = ["_job", "--old", args["old"], "--new", args["new"], "--out", str(out)]
    if a.cases:
        cmd += ["--cases", a.cases]
    if a.jobs:
        cmd += ["--jobs", str(a.jobs)]
    bg.spawn(cmd, _dirs(out)[1] / "job.log")
    log(f"policy-pdf-compare {VERSION}｜{len(pairs)} 个 case｜在后台对比（不开窗口），这条命令最多等 {a.wait} 秒")
    return _wait(out, a.wait)


def job(a):
    """后台进程：真正执行对比，进度写到 .pdfcmp/job.json。"""
    import bg
    out = _run_out(a)
    wd = _dirs(out)[1]
    bg.quiet_stdio(wd / "job.log")
    cur = _read_job(out)
    cur.update(status="running", pid=os.getpid(), beat=time.time(), done=0)
    lock, stop = threading.Lock(), threading.Event()

    def save():
        with lock:
            cur["beat"] = time.time()
            for _ in range(5):
                try:
                    write_json(_job_file(out), cur); return
                except Exception:
                    time.sleep(0.3)

    def beat():
        while not stop.wait(10):
            save()
    save()
    threading.Thread(target=beat, daemon=True).start()

    def prog(d, t):
        cur.update(done=d, total=t); save()
    try:
        r = run_job(a, progress=prog)
        cur.update(status="done", **r)
    except UserError as e:
        cur.update(status="error", msg=str(e))
    except BaseException as e:
        import traceback
        traceback.print_exc()
        cur.update(status="error", msg=type(e).__name__)
    stop.set()
    save()


def status(a):
    out = _outdir(a)
    if not _job_file(out).exists():
        sys.exit("✗ 这个输出文件夹里没有对比任务，先运行 run")
    return _wait(out, a.wait)


def _wait(out, limit):
    t0, shown, tshow = time.time(), None, 0
    while True:
        j = _read_job(out)
        s, now = j.get("status"), time.time()
        if s == "done":
            for x in j.get("lines", []):
                log(x)
            return _after(out, j)
        if s == "error":
            msg = j.get("msg", "")
            log(msg if msg.startswith("✗") else f"✗ 后台对比出错（{msg}）。详情见 {_dirs(out)[1] / 'job.log'}，把最后几行发给维护者")
            sys.exit(1)
        if not _alive(j):
            log("✗ 后台对比没有在运行（可能被关掉了，或者没能启动）。重新运行 run 即可；仍不行请看 "
                + str(_dirs(out)[1] / "job.log"))
            sys.exit(1)
        d, t = j.get("done", 0), j.get("total", "?")
        if d != shown and now - tshow >= 30:
            log(f"  进度 {d}/{t} 个 case")
            shown, tshow = d, now
        if now - t0 > limit:
            log(f"还在后台对比：已完成 {d}/{t} 个 case。请接着运行  python \"{HERE}\" status  等结果"
                "（不要重新运行 run，不要自己另外处理）")
            return 0
        time.sleep(2)


def _after(out, j):
    v = j.get("verdict")
    if v == "none":
        log("下一步：不需要 AI 核对，也不需要交付文档。审核页会自动打开，用户可以抽查已过滤的地方。")
        _auto_open(out)
        log("✓ 流程结束（没有 Difference）。AI：用一句话告诉用户结论和 case 数，不要再运行任何命令，不要再等待。")
    elif v == "review":
        log(f"下一步（AI）：读 {j.get('for_ai')}，按 SKILL.md 第 2 步一次写好完整的 ai.json，然后运行一次 edit。现在不要告诉用户中间结果。")
    else:
        log(f"下一步：运行  python \"{HERE}\" diag  ，把输出原样给用户，停止。")
    return 0


# ---------- AI 核对完 → 截图 → 打开审核页 ----------

def edit(a):
    import shots
    out = _outdir(a)
    _, wd, _ = _dirs(out)
    state = read_json(wd / "state.json")
    if not state:
        sys.exit("✗ 没找到对比结果，先运行 run")
    new = read_json(pathlib.Path(a.file))
    if not isinstance(new, dict):
        sys.exit("✗ ai.json 不是 JSON 对象")
    errs = ai.apply_edits(state, new)
    for e in errs:
        log("✗ " + e)
    shot_st = None
    if not ai.problems(state, shots=False):          # AI 判断都写好了：只给最终交付的条目截图
        try:
            shot_st = shots.ensure(state, out)
        except RuntimeError as e:
            _save(state, out)
            sys.exit("✗ " + str(e))
    P = _save(state, out)
    if P:
        n_shot = sum("screenshots_to_check" in x for x in P)
        if n_shot == len(P):
            log(f"截图已生成（{shot_st['n'] if shot_st else 0} 张，{shot_st['sec'] if shot_st else 0}s）。有 {n_shot} 张工具标了风险，需要 AI 看图："
                f"见 {wd / 'for_ai.json'} 的 screenshots_to_check，看完把结果写进 shot_ok，再运行一次 edit。")
        else:
            log(f"AI 还没核对完，还有 {len(P)} 项（全部列表见 {wd / 'todo.txt'}）：")
        for x in P[:60]:
            log("  - " + x)
        if len(P) > 60:
            log(f"  …… 另有 {len(P) - 60} 项，见 todo.txt。请一次补完，再运行一次 edit")
        return 1
    pg = ai.progress(state)
    log(f"✓ AI 核对完成：判断 {pg['judge']}｜过滤确认 {pg['filter_ok']}｜截图核对 {pg['shot_ok']}｜标题说明 {pg['title_desc']}｜分组 {pg['group']}"
        + (f"｜截图 {shot_st['n']} 张 {shot_st['sec']}s" if shot_st else ""))
    _auto_open(out)
    return 0


def _auto_open(out, browser=True):
    """自动打开审核页：后台服务、不开终端窗口、只有一个。selftest 里不打开。"""
    if os.environ.get("PDFCMP_NO_OPEN"):
        return None
    import server
    write_json(LAST, dict(out=str(out)))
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
    inc, _ = ai.final_list(state)
    docx = out / "交付文档.docx"
    if state.get("verdict") == "none" and not inc:
        log(f"✓ 没有 Difference：{len(state['cases'])} 个 case 的新版与旧版内容一致（自检全部通过），不需要交付文档"
            + (f"。用户生成的留档 Word：{docx}" if docx.exists() and man.get("confirmed") else ""))
        return 0
    P = ai.problems(state)
    pg = ai.progress(state)
    log(f"AI 核对进度：判断 {pg['judge']}｜过滤确认 {pg['filter_ok']}｜截图核对 {pg['shot_ok']}｜标题说明 {pg['title_desc']}｜分组 {pg['group']}（每一项都要是 N/N）")
    if P:
        log(f"✗ 还不是最终版（{len(P)} 项待办）：")
        for x in P[:30]:
            log("  - " + x)
        sys.exit(1)
    if not man.get("confirmed") or not docx.exists():
        log("AI 已核对完，等用户在审核页确认后点“确认无误，生成交付 Word”")
        _auto_open(out, browser=False)
        sys.exit(1)
    log(f"✓ 产物齐全，已是最终版：交付 {man.get('n')} 条")
    log("  " + str(docx))
    return 0


def _shape(s):
    """文字的“形状”：大写字母→A、小写→a、数字→9、汉字→中（只看形状，不暴露内容），diag 里用来判断没过滤掉的是不是姓名。"""
    import re
    s = re.sub("[\u4e00-\u9fff]+", "中", s)
    s = re.sub(r"\d+", "9", s)
    s = re.sub("[a-z]+", "a", s)
    return re.sub("[A-Z]+", "A", s)[:40]


def diag(a):
    out = _outdir(a)
    state = read_json(_dirs(out)[1] / "state.json")
    if not state:
        sys.exit("✗ 没找到对比结果")
    log(f"diag｜工具 {state['version']}｜PyMuPDF {getattr(fitz, 'VersionBind', '?')}｜Python {sys.version.split()[0]}｜CPU {os.cpu_count()}")
    log(f"结论 {state.get('verdict')}｜用时 {state.get('timing')}")
    for c, s in state["stats"].items():
        ck = state["checks"][c]
        log(f"Case{c}：页 {s['pages']}｜页类型 旧 {s['kinds_old']} 新 {s['kinds_new']}｜两栏页 {s['twocol']}｜页眉页脚种类 {s['hf_kinds']}"
            f"｜差异段 {s['hunks']}｜页眉页脚 {s['margin']} 变化 {s['margin_items']}｜扫描页 {s['scans']} 变化 {s['scan_items']}"
            f"｜自检 {'通过' if ck['ok'] else '不通过 ' + str(ck['bad'])}｜词 {ck['words_old']}/{ck['words_new']} 相同 {ck['words_equal']}"
            f"｜读 {s.get('t_load')}s 比 {s.get('t_compare')}s")
    D = state["diffs"]
    log("Difference：" + str(dict(Counter((g["cat"], g["filtered"]) for g in D))))
    for g in D:
        if not g["filtered"]:
            o = g["occ"][0]
            log(f"  {g['no']} {g['kind']}｜case {len(g['cases'])}｜旧 p{o['pages_old'][:3]} 新 p{o['pages_new'][:3]}｜改动 {len(o['parts'])} 处，"
                f"词数 旧 {sum(len(p['old'].split()) for p in o['parts'])} / 新 {sum(len(p['new'].split()) for p in o['parts'])}｜形状 " + (_shape(o["parts"][0]["old"]) + " → " + _shape(o["parts"][0]["new"]) if o["parts"] else "-")
                + ("｜已归入 " + g["covered_by"][:4] if g.get("covered_by") else ""))
    log("截图：" + str(state.get("shots")) + "｜有风险 " + str(len(state.get("shot_risk", {})))
        + "｜跨 case 出现次数：" + str(dict(Counter(len(g["cases"]) for g in D if not g["filtered"]))))
    log(f"AI 待办：{len(ai.problems(state))}｜已写：" + str({k: len(v) for k, v in state.get("edits", {}).items() if isinstance(v, (dict, list))}))
    log("（以上只有数字，没有保单内容和文件名）")


def compare_states(A, B):
    """两次对比的结果是否一致（只比 id、类别、过滤、归并和每处出现的位置）。返回不一致的项（只有 id 和字段名）。"""
    fa, fb = {g["id"]: g for g in A["diffs"]}, {g["id"]: g for g in B["diffs"]}
    out = []
    for i in sorted(set(fa) | set(fb)):
        if i not in fa or i not in fb:
            out.append(f"{i}：只在{'第二' if i not in fa else '第一'}份里有")
            continue
        ga, gb = fa[i], fb[i]
        out += [f"{i}：{f}" for f in ("kind", "cat", "filtered", "covered_by") if ga.get(f) != gb.get(f)]
        loc = lambda g: json.dumps([[o["case"], o["pages_old"], o["pages_new"], o.get("rng")] for o in g["occ"]])
        if loc(ga) != loc(gb):
            out.append(f"{i}：出现位置")
    return out


def compare_state(a):
    d = compare_states(read_json(a.a), read_json(a.b))
    if not d:
        log("✓ 两份结果一致")
        return 0
    log(f"✗ 不一致 {len(d)} 项：")
    for x in d[:100]:
        log("  " + x)
    return 1


def main():
    ap = argparse.ArgumentParser(prog="pdfcmp")
    sp = ap.add_subparsers(dest="cmd", required=True)
    for name in ("run", "_job"):
        r = sp.add_parser(name)
        r.add_argument("--old", required=True); r.add_argument("--new", required=True)
        r.add_argument("--out"); r.add_argument("--cases"); r.add_argument("--jobs", type=int)
        if name == "run":
            r.add_argument("--fg", action="store_true", help="在当前终端里直接运行（排查问题用）")
            r.add_argument("--wait", type=int, default=WAIT)
    s = sp.add_parser("status"); s.add_argument("--out"); s.add_argument("--wait", type=int, default=WAIT)
    e = sp.add_parser("edit"); e.add_argument("file"); e.add_argument("--out")
    for n in ("check", "diag", "open"):
        sp.add_parser(n).add_argument("--out")
    c = sp.add_parser("compare-state"); c.add_argument("a"); c.add_argument("b")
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
    f = {"run": run, "_job": job, "status": status, "edit": edit, "check": check, "diag": diag, "compare-state": compare_state}[a.cmd]
    try:
        sys.exit(f(a) or 0)
    except UserError as e:
        sys.exit(str(e))


if __name__ == "__main__":
    main()
