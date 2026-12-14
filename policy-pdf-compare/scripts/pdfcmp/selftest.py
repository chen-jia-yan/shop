# 自测：用合成的 PDF 跑完整流程，覆盖已经踩过的坑。任何一项失败都不要用于正式对比。
import sys, shutil, tempfile, pathlib, argparse, json
from common import fitz, read_json, write_json, key

_ok = []


def ok(name, cond, extra=""):
    _ok.append(bool(cond))
    print(("  ✓ " if cond else "  ✗ ") + name + ("" if cond else ("  " + str(extra))[:300]), flush=True)


def words(tag, n):
    return [f"{tag}w{i}" for i in range(n)]


def wrap(ws, per):
    return [(10, " ".join(ws[i:i + per])) for i in range(0, len(ws), per)]


def make_pdf(path, pages, versions, clauses):
    d = fitz.open()
    for i, lines in enumerate(pages):
        pg = d.new_page(width=595, height=842)
        if clauses[i]:
            pg.insert_text((50, 66), f"{clauses[i]}.", fontsize=10)      # 每页顶部的条款编号：不能被当成页眉
        y = 80
        for size, t in lines:
            pg.insert_text((50, y), t, fontsize=size)
            y += size + 5
        v = versions[i]
        pg.insert_text((50, 745), "The content on this page is part of the Terms and Benefits.", fontsize=7)
        if i == 1 and v.endswith("H"):     # 旧版第 2 页：页码和版本号挤在同一行（真实保单的保障表就是这样）
            pg.insert_text((440, 760), f"{i + 1} LBE VHIS-FPC {v}", fontsize=7)
        else:
            pg.insert_text((460, 760), "LBE VHIS-FPC " + v, fontsize=7)
            pg.insert_text((290, 778), str(i + 1), fontsize=7)
    d.save(str(path))
    d.close()


def doc_pair(c, pno_old, pno_new, amt_old, amt_new, nm=("CHAN TAI MAN", "LEE SIU MING", "Peter Wong", "Mary Ho")):
    A, B1, B2 = words(f"a{c}", 48), words("b", 14), words("bb", 14)
    C, M, D, E, S = words("c", 40), words("m", 20), words("d", 36), words("e", 36), words("s", 130)
    F, G = words("f", 36), words("g", 36)     # 两个姓名之间、姓名和整节新增之间都隔开 36 个词（真实保单里姓名旁边一般没有别的改动）
    mid_old = "services are provided by a designated Medical Services provider in Hong Kong".split()
    mid_new = "services are provided by a Medical Services provider in Hong Kong".split()
    old = [[(13, "Part 1 General Provisions")] + wrap(A, 12) + [(10, f"Policy No. {pno_old}"), (10, "Issue Date: 19/10/2026")]
           + wrap(B1 + mid_old + B2, 12),
           [(13, "Benefit Schedule"), (10, f"Aggregate limit per Disability HKD{amt_old}")] + wrap(C, 12) + wrap(M, 10),
           [(13, "Part 2 Claims")] + wrap(D, 12) + [(10, f"Policy No. {pno_old}"),
            (10, "exclusions for conditions pre-existing at the date of claim"), (10, "\u2022 hospital benefit list item"),
            (10, "as stated in Section 4; and the schedule")],
           [(13, "Part 3 Other Terms")] + wrap(E, 12) + [(10, f"Name of Insured: {nm[0]}")] + wrap(F, 12)
           + [(10, f"Prepared for {nm[2]}")] + wrap(G, 12)]
    new = [[(13, "Part 1 General Provisions")] + wrap(A, 12) + [(10, f"Policy No. {pno_new}"), (10, "Issue Date: 03/11/2026")]
           + wrap(B1 + mid_new + B2, 12),
           [(13, "Benefit Schedule"), (10, f"Aggregate limit per Disability HKD{amt_new}")] + wrap(C, 9),
           [(13, "Part 2 Claims")] + wrap(D, 12) + [(10, f"Policy No. {pno_new}"),
            (10, "exclusions for conditions pre-"), (10, "existing at the date of claim"), (10, "hospital benefit list item"),
            (10, "as stated in Section 4, and the schedule")] + wrap(M, 10),
           [(13, "Endorsement")] + wrap(words("z", 60), 12),           # 新版插入的一整页
           [(13, "Part 3 Other Terms")] + wrap(E, 12) + [(10, f"Name of Insured: {nm[1]}")] + wrap(F, 12)
           + [(10, f"Prepared for {nm[3]}")] + wrap(G, 12)
           + [(13, "Supplement Extra Benefits")] + wrap(S, 12)]
    return old, new


def _pngs(out):
    d = out / ".pdfcmp" / "shots"
    return sorted(p.name for p in d.glob("*.png")) if d.exists() else []


def main():
    import os, time
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="pdfcmp_selftest_"))
    os.environ["PDFCMP_NO_OPEN"] = "1"                  # 自测不打开浏览器、不启动后台服务
    os.environ["PDFCMP_CACHE"] = str(tmp / "cache")     # 自测用自己的缓存，不影响正式缓存（并行子进程也读这个）
    import __main__ as M
    import model, ai, export, shots
    print(f"policy-pdf-compare {M.VERSION} 自测（CPU {os.cpu_count()}）", flush=True)
    model.CACHE = tmp / "cache"
    last = M.LAST.read_bytes() if M.LAST.exists() else None
    NS = lambda **k: argparse.Namespace(**{**dict(cases=None, jobs=1), **k})
    try:
        od, nd, out = tmp / "old", tmp / "new", tmp / "out"
        od.mkdir(); nd.mkdir()
        NM = {1: ("CHAN TAI MAN", "LEE SIU MING", "Peter Wong", "Mary Ho"), 2: ("WONG MEI LING", "HO KA YAN", "John Lee", "Amy Chan")}
        for c, po, pn, ao, an in ((1, "72607", "73722", "650,000", "700,000"), (2, "72608", "73723", "400,000", "400,000")):
            o, n = doc_pair(c, po, pn, ao, an, NM[c])
            # 版本号只在第 1–2 页变了；第 3 页以后两边都是 V000000A
            make_pdf(od / f"Case{c}_PolS_{po}_8_{po}_20261019200226.pdf", o, ["V042024H"] * 2 + ["V000000A"] * 2, [1, 2, 3, 4])
            make_pdf(nd / f"Case{c}_PolS_{pn}_6_{pn}_20261103120751.pdf", n, ["V112026I"] * 2 + ["V000000A"] * 3, [1, 2, 3, None, 4])
        print("1. 对比（还不截图）", flush=True)
        r = M.run_job(NS(old=str(od), new=str(nd), out=str(out)))
        st = read_json(out / ".pdfcmp" / "state.json")
        D = st["diffs"]
        live = [g for g in D if not g["filtered"]]
        kept = [g for g in live if not g.get("covered_by")]
        cats = sorted(g["kind"] for g in kept)
        ok("自检：每个 case 都拼得回新版", all(ck["ok"] for ck in st["checks"].values()), st["checks"])
        ok("结论：有 Difference，进入 AI 核对", r["verdict"] == "review" and any("有 Difference 的 case 2 个" in x for x in r["lines"]), r["lines"])
        ok("对比完不截图（截图等 AI 判断完再做）", _pngs(out) == [], _pngs(out))
        ok("页眉页脚认出来了（每页 3 种）", all(s["hf_kinds"][0] >= 2 for s in st["stats"].values()), [s["hf_kinds"] for s in st["stats"].values()])
        ok("交付正好 3 条：版本号、整页新增、版本号范围以外的整节新增", cats == sorted(["margin", "pages_add", "section_add"]), cats)
        by = {g["kind"]: g for g in kept}
        mg = by.get("margin")
        if mg:
            o = mg["occ"][0]
            ok("版本号：V042024H → V112026I，两个 case 合成一条", "V042024H" in o["old"] and "V112026I" in o["new"] and mg["cases"] == [1, 2], (o["old"], o["new"], mg["cases"]))
            ok("版本号的页范围是第 1–2 页", o.get("cover", {}).get("new") == [[1, 2]], o.get("cover"))
        dg = next((g for g in live if g["kind"] == "del"), None)
        ok("designated 被找出来了，只框这一个词，两个 case 合成一条",
           dg is not None and [p["old"] for p in dg["occ"][0]["parts"]] == ["designated"] and dg["cases"] == [1, 2], dg and (dg["occ"][0]["parts"], dg["cases"]))
        ok("designated 在版本号范围里：归入版本号那一条，不单独交付", dg is not None and mg is not None and dg.get("covered_by") == mg["id"], dg and dg.get("covered_by"))
        ng = next((g for g in live if g["kind"] == "num"), None)
        ok("金额：只在 Case1 出现，也在版本号范围里", ng is not None and ng["cases"] == [1] and "650,000" in ng["occ"][0]["parts"][0]["old"]
           and mg is not None and ng.get("covered_by") == mg["id"], ng and (ng["cases"], ng.get("covered_by")))
        pa = by.get("pages_add")
        if pa:
            o = pa["occ"][0]
            ok("整页新增：新版第 4 页，两个 case 合成一条", o["cover"]["new"] == [[4, 4]] and pa["cases"] == [1, 2], (o["cover"], pa["cases"]))
            ag = next((g for g in live if g["kind"] == "add" and "Endorsement" in g["occ"][0]["new_para"]), None)
            ok("新增页上的文字归入整页新增那一条", ag is not None and ag.get("covered_by") == pa["id"], ag and ag.get("covered_by"))
        if "section_add" in by:
            ok("整节新增：在新版第 5 页，不在版本号范围里，单独交付", by["section_add"]["occ"][0]["pages_new"][0] == 5, by["section_add"]["occ"][0]["pages_new"])
        fk = sorted({g["kind"] for g in D if g["filtered"]})
        ok("保单号、日期被认成“每次生成都会变的值”", "data" in fk and not any(g["kind"] in ("data1",) for g in kept), fk)
        pii = [g for g in D if g["kind"] == "pii"]
        txt = lambda g: " ".join(p["old"] + " " + p["new"] for o in g["occ"] for p in o["parts"])
        ok("字段名后面的姓名（Name of Insured）被认成个人信息 / 测试数据，不进交付", any("CHAN TAI MAN" in txt(g) for g in pii)
           and not any("CHAN" in txt(g) for g in kept), [g["kind"] for g in D if "CHAN TAI MAN" in txt(g)])
        ok("没有字段名的姓名：同一位置每个 case 都不同，也认成测试数据，两个 case 合成一条",
           any("Peter Wong" in txt(g) and g["cases"] == [1, 2] for g in pii), [(g["kind"], g["cases"]) for g in D if "Peter" in txt(g)])
        ok("挪位置的段落被认出来", "moved" in fk, fk)
        ok("只有标点不同被单独归类（不进交付，但要 AI 确认）", "punct" in fk, fk)
        ok("页码不算差异", all(s["margin"].get("page_counter", 0) == 0 for s in st["stats"].values()) and len([g for g in kept if g["kind"] == "margin"]) == 1)
        fa = read_json(out / ".pdfcmp" / "for_ai.json")
        ok("给 AI 的材料里没有截图，过滤项只要确认 挪位置 / 读取顺序 / 标点",
           "screenshot_old" not in json.dumps(fa["differences"]) and {x["category"] for x in fa["filtered_to_review"]} <= {"只是挪了位置", "读取顺序不同", "只有标点不同"}
           and len(fa["filtered_to_review"]) > 0, [x["category"] for x in fa["filtered_to_review"]])
        ok("还不是最终版时不出 Word", not (out / "交付文档.docx").exists())

        print("2. AI 判断 → 截图 → 验收", flush=True)
        ids = [g["id"] for g in kept]
        ev = lambda g: (g["occ"][0]["parts"][0]["new"] or g["occ"][0]["parts"][0]["old"]) if g["occ"][0]["parts"] else ""
        fids = [g["id"] for g in D if g["filtered"] and g["kind"] in ai.REVIEW_KINDS]
        good = dict(judge={g["id"]: {"real": True, "evidence": ev(g)} for g in kept}, title={i: "Title %d" % k for k, i in enumerate(ids)},
                    desc={i: "Changed, please confirm." for i in ids}, filter_ok=fids, group={i: "2 Wording changes" for i in ids})
        bad = json.loads(json.dumps(good))
        bad["desc"][ids[0]] = "This is not a real change, only a line break."
        bad["desc"][ids[1]] = "“zzz never written” was changed."
        bad["judge"]["nope"] = {"real": True}
        if mg:
            bad["judge"][mg["id"]] = {"real": True}           # 没写 evidence：说明没逐条看
        write_json(tmp / "bad.json", bad)
        M.edit(argparse.Namespace(file=str(tmp / "bad.json"), out=str(out)))
        st = read_json(out / ".pdfcmp" / "state.json")
        rr = ai.redact("Name of Policyowner 保單持有人姓名: CHAN TAI MAN Policy Number(s) 16133912 email a.b@x.com HKD650,000 ABDOMINAL AND DIGESTIVE SYSTEM")
        ok("给 AI 的文字遮掉姓名、保单号、邮箱，金额和正文标题不动", "CHAN" not in rr and "[NAME]" in rr and "16133912" not in rr and "[EMAIL]" in rr
           and "HKD650,000" in rr and "ABDOMINAL AND DIGESTIVE SYSTEM" in rr, rr)
        P = ai.problems(st)
        ok("说明写“不是真变化”还留在交付里：拦下", any("不是真变化" in x for x in P), P)
        ok("说明引用了原文里没有的字：拦下", any("找不到" in x for x in P), P)
        ok("judge 没写 evidence（没逐条看）：拦下", any("evidence" in x for x in P), P)
        ok("AI 没核对完：不截图、不出 Word", _pngs(out) == [] and not (out / "交付文档.docx").exists(), _pngs(out))
        write_json(tmp / "good.json", good)
        M.edit(argparse.Namespace(file=str(tmp / "good.json"), out=str(out)))
        st = read_json(out / ".pdfcmp" / "state.json")
        risky = st.get("shot_risk", {})
        if risky:                                          # 工具标了风险的截图：AI 看过后写 shot_ok
            write_json(tmp / "shot.json", dict(shot_ok={i: True for i in risky}))
            M.edit(argparse.Namespace(file=str(tmp / "shot.json"), out=str(out)))
            st = read_json(out / ".pdfcmp" / "state.json")
        ok("全部写好后验收通过（“只是换行”“每次生成都会变的值”不用 AI 确认）", ai.problems(st) == [], ai.problems(st))
        pg = ai.progress(st)
        ok("进度每一项都是 N/N", all(v.split("/")[0] == v.split("/")[1] for v in pg.values()), pg)
        st_np = json.loads(json.dumps(st))
        pid = [g["id"] for g in st_np["diffs"] if g["kind"] == "punct"]
        st_np["edits"]["filter_ok"] = [i for i in st_np["edits"].get("filter_ok", []) if i not in pid]
        ok("“只有标点不同”仍然要 AI 确认", pid and any(pid[0] in x for x in ai.problems(st_np)), pid)
        mem = shots.members_to_shoot(st)
        want = sum(2 + (2 if m["occ"][0].get("shot2") else 0) for m in mem)
        ok("只给最终交付的条目截图（张数正好）", len(_pngs(out)) == want, (len(_pngs(out)), want))
        heads = {g["id"] for g in ai.final_list(st)[0]}          # 每个 Difference 只截组头那一处（合并进来的其他位置不截）
        sk = {g["kind"]: g["occ"][0].get("shot") or {} for g in st["diffs"] if g["id"] in heads}
        ok("每条交付的都有两边截图", all(s.get("old", {}).get("png") and s.get("new", {}).get("png") for s in sk.values()), sk)
        pa2 = next((g for g in st["diffs"] if g["kind"] == "pages_add"), None)
        if pa2:
            s1, s2 = pa2["occ"][0].get("shot") or {}, pa2["occ"][0].get("shot2") or {}
            ok("整页新增截两组：旧版第 4 页 | 新版第 4 页（开始），旧版第 4 页 | 新版第 5 页（重新一致）",
               (s1.get("old", {}).get("page"), s1.get("new", {}).get("page"), s2.get("old", {}).get("page"), s2.get("new", {}).get("page")) == (4, 4, 4, 5),
               (s1, s2))
        sa = sk.get("section_add", {}).get("new", {}).get("png")
        if sa:
            w, h = export._png_size(out / ".pdfcmp" / "shots" / sa)
            ok("截图是改动所在的整页（好定位）", abs(h - 842 * shots.PAGE_ZOOM) < 4 and abs(w - 595 * shots.PAGE_ZOOM) < 4, (w, h))
        inc0, out0 = ai.final_list(st)
        ok("归入版本号 / 整页的那几条在“没放进交付的”里，写明归到哪一条", all(any(g["id"] == x["id"] and "已归入" in w for x, w in out0) for g in live if g.get("covered_by")), [w for _, w in out0])
        ok("AI 核对完、用户还没确认时不出 Word", not (out / "交付文档.docx").exists())
        page = export.render_html(st, out, interactive=True)
        ok("审核页可交互：有“生成交付 Word”按钮和“不交付 / 加回交付”按钮", "id='gen'" in page and "decide(" in page and "加回交付" in page and "Excel" not in page)
        import server, threading, urllib.request
        from http.server import HTTPServer
        srv = HTTPServer(("127.0.0.1", 0), server.H)       # 临时端口，只在本机，测完就关
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            base = "http://127.0.0.1:%d" % srv.server_address[1]
            pong = json.loads(urllib.request.urlopen(base + "/api/ping", timeout=3).read().decode("utf-8"))
            html = urllib.request.urlopen(base + "/", timeout=10).read().decode("utf-8")
            ok("审核服务：只在本机 127.0.0.1，能打开审核页", pong.get("app") == "pdfcmp" and "id='gen'" in html, pong)
        except Exception as e:
            ok("审核服务：只在本机 127.0.0.1，能打开审核页", False, type(e).__name__ + " " + str(e))
        finally:
            srv.shutdown(); srv.server_close()
        res = export.generate(st, out)
        ok("在审核页点“生成”：只生成 Word，不再有 Excel", res.get("ok") and (out / "交付文档.docx").exists() and not (out / "交付文档.xlsx").exists(), res)
        x = (out / "交付文档.docx").read_bytes()
        ok("Word 文件不是空的", len(x) > 20000, len(x))
        mv = next((g for g in st["diffs"] if g["kind"] == "moved"), None)
        if mv:
            shots.ensure(st, out, ids=[mv["id"]])
            ok("用户点“加回交付”时当场截图", (mv["occ"][0].get("shot") or {}).get("new", {}).get("png") in _pngs(out) or
               (mv["occ"][0].get("shot") or {}).get("old", {}).get("png") in _pngs(out), mv["occ"][0].get("shot"))
        write_json(tmp / "nr.json", dict(judge={ids[0]: {"real": False, "reason": "same text"}}))
        M.edit(argparse.Namespace(file=str(tmp / "nr.json"), out=str(out)))
        st = read_json(out / ".pdfcmp" / "state.json")
        inc, outl = ai.final_list(st)
        ok("AI 判为不是真变化：移出交付，但能在“没放进交付的”里看到", ids[0] not in [g["id"] for g in inc] and ids[0] in [g["id"] for g, _ in outl])
        write_json(tmp / "hm.json", dict(human={ids[0]: "include"}))
        M.edit(argparse.Namespace(file=str(tmp / "hm.json"), out=str(out)))
        st = read_json(out / ".pdfcmp" / "state.json")
        ok("用户加回来：重新放进交付", ids[0] in [g["id"] for g in ai.final_list(st)[0]])

        print("3. 重跑、缓存、并行：结果不变", flush=True)
        M.run_job(NS(old=str(od), new=str(nd), out=str(out)))
        st2 = read_json(out / ".pdfcmp" / "state.json")
        ok("同样的输入，id 不变", sorted(g["id"] for g in st2["diffs"]) == sorted(g["id"] for g in st["diffs"]))
        ok("重跑保留 AI 已写的内容", st2["edits"].get("title", {}).get(ids[1]) == "Title 1")
        ok("第二次读取用了缓存（4 份 PDF 全部命中），结果和不用缓存完全一致",
           st2["timing"]["cache_hits"] == 4 and M.compare_states(st, st2) == [], (st2["timing"], M.compare_states(st, st2)[:5]))
        ok("重跑后旧截图清掉，等 AI 核对完再截", _pngs(out) == [], _pngs(out))
        out2 = tmp / "out2"
        model.CACHE = tmp / "cache_none"                     # 并行这一次不用缓存，各进程自己读 PDF
        os.environ["PDFCMP_CACHE"] = str(tmp / "cache_none")
        M.run_job(NS(old=str(od), new=str(nd), out=str(out2), jobs=2))
        st3 = read_json(out2 / ".pdfcmp" / "state.json")
        ok("2 个进程并行和 1 个进程的结果完全一致（公司电脑不允许多进程时这一项会失败：正式对比加 --jobs 1 即可）", st3["timing"]["jobs"] == 2 and M.compare_states(st2, st3) == [],
           (st3["timing"], M.compare_states(st2, st3)[:5]))

        print("4. 没有 Difference：直接结束", flush=True)
        sd_, sn_, out3 = tmp / "same_old", tmp / "same_new", tmp / "out3"
        sd_.mkdir(); sn_.mkdir()
        src = sorted(od.glob("Case1_*.pdf"))[0]
        shutil.copy(src, sd_ / src.name); shutil.copy(src, sn_ / src.name)
        r3 = M.run_job(NS(old=str(sd_), new=str(sn_), out=str(out3)))
        st4 = read_json(out3 / ".pdfcmp" / "state.json")
        ok("两份内容相同：结论“没有 Difference”，不需要 AI、不截图", r3["verdict"] == "none" and ai.problems(st4) == [] and _pngs(out3) == []
           and any("没有 Difference" in x for x in r3["lines"]), r3["lines"])
        page = export.render_html(st4, out3, interactive=True)
        ok("没有 Difference 时审核页醒目写明，并列出每个 case", "没有 Difference" in page and "与旧版一致" in page)
        res = export.generate(st4, out3)
        ok("没有 Difference 也能生成一页留档 Word", res.get("ok") and res.get("n") == 0 and (out3 / "交付文档.docx").exists(), res)

        print("5. 后台对比的等待逻辑", flush=True)
        jf = out3 / ".pdfcmp" / "job.json"
        write_json(jf, dict(status="done", verdict="none", lines=["x"], at=time.time(), beat=time.time()))
        ok("后台对比完成：status 直接给出结论", M._wait(out3, 5) == 0)
        write_json(jf, dict(status="running", at=time.time() - 999, beat=time.time() - 999, done=1, total=2))
        try:
            print("  （下面这行“✗ 后台对比没有在运行”是自测故意模拟出来的，不是失败）", flush=True)
            M._wait(out3, 5); stale = False
        except SystemExit:
            stale = True
        ok("后台对比意外停止：提示重新运行，不会一直等", stale)
        write_json(jf, dict(status="running", at=time.time(), beat=time.time(), done=1, total=2))
        t0 = time.time()
        ok("还没完成：最多等到设定时间就返回（不超过 Copilot 的 300 秒）", M._wait(out3, 3) == 0 and time.time() - t0 < 10)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
        if last is not None:
            M.LAST.write_bytes(last)
    n = len(_ok)
    print(f"\n自测：{sum(_ok)}/{n} 通过" + ("" if all(_ok) else "  ✗ 有失败项，不要用于正式对比，把上面的输出发给维护者"), flush=True)
    return 0 if all(_ok) else 1
