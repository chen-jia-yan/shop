# 并行对比：每个 case 在独立的子进程里读取、对比、归组，只把小结果传回主进程。
# 子进程处理完就关掉 PDF，内存里不会同时开着几十份 PDF。
import os, sys, time, pathlib, warnings
from collections import Counter

warnings.filterwarnings("ignore")
sys.setrecursionlimit(20000)        # 子进程不会经过 __main__.py，这里也要设（对齐是递归的）

from common import log
import model, diff, group


def default_jobs(n_cases):
    n = max(1, min(8, (os.cpu_count() or 2) - 1))
    return max(1, min(n, n_cases))


def process_case(c, po, pn):
    """一个 case：读两份 PDF → 对比 → 本 case 的差异条目。返回值里没有 PDF 对象，可以跨进程传。"""
    po, pn = pathlib.Path(po), pathlib.Path(pn)
    t0 = time.time()
    do, dn = model.load_pair(po, pn)
    t1 = time.time()
    try:
        res = diff.compare(do, dn)
        t2 = time.time()
        C = dict(case=c, do=do, dn=dn, res=res, marks_old=group.run_marks(po), marks_new=group.run_marks(pn))
        items = group.collect(C)
        kinds = Counter(h["kind"] for h in res["hunks"])
        stat = dict(pages=[len(do["P"]), len(dn["P"])],
                    kinds_old=dict(Counter(p["kind"] for p in do["P"])), kinds_new=dict(Counter(p["kind"] for p in dn["P"])),
                    twocol=[sum(p["twocol"] for p in do["P"]), sum(p["twocol"] for p in dn["P"])],
                    hf_kinds=[do["rep"], dn["rep"]], hf_cross=[do.get("hf_cross"), dn.get("hf_cross")], hunks=dict(kinds),
                    margin=res["margin"]["stat"], margin_items=len(res["margin"]["items"]), scans=res["scans"]["stat"],
                    scan_items=len(res["scans"]["items"]), sec=round(time.time() - t0, 1), t_load=round(t1 - t0, 1),
                    t_compare=round(t2 - t1, 1), t_old=do.get("t"), t_new=dn.get("t"))
        line = (f"Case{c}：{len(do['P'])} / {len(dn['P'])} 页｜差异段 {sum(kinds.values())}（"
                + "，".join(f"{group.CAT[k]} {v}" for k, v in kinds.most_common()) + f"）｜页眉页脚变化 {len(res['margin']['items'])}"
                + f"｜扫描页变化 {len(res['scans']['items'])}｜自检 {'通过' if res['check']['ok'] else '不通过'}｜{stat['sec']}s")
        return dict(case=c, items=items, stat=stat, check=res["check"], wsig=[model.wsig(do), model.wsig(dn)],
                    cached=do.get("cached", 0) + dn.get("cached", 0), line=line, t_load=t1 - t0, t_compare=t2 - t1)
    finally:
        do["pdf"].close(); dn["pdf"].close()


def run_all(pairs, jobs, progress=None):
    """pairs：{case: (旧版路径, 新版路径)}。jobs > 1 时多进程并行；某个子进程出错，就把那个 case 退回本进程重跑。
    返回 ({case: 结果}, 实际用的进程数)。"""
    res, total = {}, len(pairs)
    tick = lambda: progress and progress(len(res), total)
    used = 1
    if jobs > 1 and total > 1:
        try:
            import multiprocessing
            from concurrent.futures import ProcessPoolExecutor, as_completed
            ctx = multiprocessing.get_context("spawn")       # Windows、macOS、Linux 用同一种方式，结果一致
            with ProcessPoolExecutor(max_workers=jobs, mp_context=ctx) as ex:
                fut = {ex.submit(process_case, c, str(po), str(pn)): c for c, (po, pn) in sorted(pairs.items())}
                used = jobs
                for f in as_completed(fut):
                    c = fut[f]
                    try:
                        res[c] = f.result()
                    except Exception as e:
                        log(f"  Case{c} 在子进程里出错（{type(e).__name__}），改在本进程重跑")
                    tick()
        except Exception as e:
            log(f"  并行没能启动（{type(e).__name__}），改为逐个处理")
            used = 1
    for c, (po, pn) in sorted(pairs.items()):
        if c not in res:
            res[c] = process_case(c, str(po), str(pn))
            tick()
    return res, used
