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


def doc_pair(c, pno_old, pno_new, amt_old, amt_new):
    A, B1, B2 = words(f"a{c}", 48), words("b", 14), words("bb", 14)
    C, M, D, E, S = words("c", 40), words("m", 20), words("d", 36), words("e", 36), words("s", 130)
    mid_old = "services are provided by a designated Medical Services provider in Hong Kong".split()
    mid_new = "services are provided by a Medical Services provider in Hong Kong".split()
    old = [[(13, "Part 1 General Provisions")] + wrap(A, 12) + [(10, f"Policy No. {pno_old}"), (10, "Issue Date: 19/10/2026")]
           + wrap(B1 + mid_old + B2, 12),
           [(13, "Benefit Schedule"), (10, f"Aggregate limit per Disability HKD{amt_old}")] + wrap(C, 12) + wrap(M, 10),
           [(13, "Part 2 Claims")] + wrap(D, 12) + [(10, f"Policy No. {pno_old}"),
            (10, "exclusions for conditions pre-existing at the date of claim"), (10, "\u2022 hospital benefit list item"),
            (10, "as stated in Section 4; and the schedule")],
           [(13, "Part 3 Other Terms")] + wrap(E, 12)]
    new = [[(13, "Part 1 General Provisions")] + wrap(A, 12) + [(10, f"Policy No. {pno_new}"), (10, "Issue Date: 03/11/2026")]
           + wrap(B1 + mid_new + B2, 12),
           [(13, "Benefit Schedule"), (10, f"Aggregate limit per Disability HKD{amt_new}")] + wrap(C, 9),
           [(13, "Part 2 Claims")] + wrap(D, 12) + [(10, f"Policy No. {pno_new}"),
            (10, "exclusions for conditions pre-"), (10, "existing at the date of claim"), (10, "hospital benefit list item"),
            (10, "as stated in Section 4, and the schedule")] + wrap(M, 10),
           [(13, "Endorsement")] + wrap(words("z", 60), 12),           # 新版插入的一整页
           [(13, "Part 3 Other Terms")] + wrap(E, 12) + [(13, "Supplement Extra Benefits")] + wrap(S, 12)]
    return old, new


def main():
    import __main__ as M
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="pdfcmp_selftest_"))
    last = M.LAST.read_bytes() if M.LAST.exists() else None
    try:
        od, nd, out = tmp / "old", tmp / "new", tmp / "out"
        od.mkdir(); nd.mkdir()
        for c, po, pn, ao, an in ((1, "72607", "73722", "650,000", "700,000"), (2, "72608", "73723", "400,000", "400,000")):
            o, n = doc_pair(c, po, pn, ao, an)
            # 版本号只在第 1–2 页变了；第 3 页以后两边都是 V000000A
            make_pdf(od / f"Case{c}_PolS_{po}_8_{po}_20261019200226.pdf", o, ["V042024H"] * 2 + ["V000000A"] * 2, [1, 2, 3, 4])
            make_pdf(nd / f"Case{c}_PolS_{pn}_6_{pn}_20261103120751.pdf", n, ["V112026I"] * 2 + ["V000000A"] * 3, [1, 2, 3, None, 4])
        print("1. 对比", flush=True)
        M.run(argparse.Namespace(old=str(od), new=str(nd), out=str(out), cases=None))
        st = read_json(out / ".pdfcmp" / "state.json")
        D = st["diffs"]
        live = [g for g in D if not g["filtered"]]
        kept = [g for g in live if not g.get("covered_by")]
        cats = sorted(g["kind"] for g in kept)
        ok("自检：每个 case 都拼得回新版", all(ck["ok"] for ck in st["checks"].values()), st["checks"])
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
            s1, s2 = o.get("shot") or {}, o.get("shot2") or {}
            ok("整页新增截两组：旧版第 4 页 | 新版第 4 页（开始），旧版第 4 页 | 新版第 5 页（重新一致）",
               (s1.get("old", {}).get("page"), s1.get("new", {}).get("page"), s2.get("old", {}).get("page"), s2.get("new", {}).get("page")) == (4, 4, 4, 5),
               (s1, s2))
            ag = next((g for g in live if g["kind"] == "add" and "Endorsement" in g["occ"][0]["new_para"]), None)
            ok("新增页上的文字归入整页新增那一条", ag is not None and ag.get("covered_by") == pa["id"], ag and ag.get("covered_by"))
        if "section_add" in by:
            ok("整节新增：在新版第 5 页，不在版本号范围里，单独交付", by["section_add"]["occ"][0]["pages_new"][0] == 5, by["section_add"]["occ"][0]["pages_new"])
        fk = sorted({g["kind"] for g in D if g["filtered"]})
        ok("保单号、日期被认成“每次生成都会变的值”", "data" in fk and not any(g["kind"] in ("data1",) for g in kept), fk)
        ok("挪位置的段落被认出来", "moved" in fk, fk)
        ok("只有标点不同被单独归类（不进交付，但要 AI 确认）", "punct" in fk, fk)
        ok("页码不算差异", all(s["margin"].get("page_counter", 0) == 0 for s in st["stats"].values()) and len([g for g in kept if g["kind"] == "margin"]) == 1)
        shots = [g["occ"][0].get("shot", {}) for g in kept]
        ok("每条都有两边截图", all(s.get("old", {}).get("png") and s.get("new", {}).get("png") for s in shots), shots)
        ok("还不是最终版时不出 Word / Excel", not (out / "交付文档.docx").exists())

        print("2. AI 判断与验收", flush=True)
        ids = [g["id"] for g in kept]
        ev = lambda g: (g["occ"][0]["parts"][0]["new"] or g["occ"][0]["parts"][0]["old"]) if g["occ"][0]["parts"] else ""
        fids = [g["id"] for g in D if g["filtered"] and g["kind"] in ("data", "moved", "reorder", "punct")]
        good = dict(judge={g["id"]: {"real": True, "evidence": ev(g)} for g in kept}, title={i: "T " + i for i in ids},
                    desc={i: "Changed, please confirm." for i in ids}, shot_ok={i: True for i in ids}, filter_ok=fids,
                    group={i: "2 Wording changes" for i in ids})
        bad = json.loads(json.dumps(good))
        bad["desc"][ids[0]] = "This is not a real change, only a line break."
        bad["desc"][ids[1]] = "“zzz never written” was changed."
        bad["judge"]["nope"] = {"real": True}
        if mg:
            bad["judge"][mg["id"]] = {"real": True}           # 没写 evidence：说明没逐条看
        write_json(tmp / "bad.json", bad)
        M.edit(argparse.Namespace(file=str(tmp / "bad.json"), out=str(out)))
        st = read_json(out / ".pdfcmp" / "state.json")
        import ai
        r = ai.redact("Name of Policyowner 保單持有人姓名: CHAN TAI MAN Policy Number(s) 16133912 email a.b@x.com HKD650,000 ABDOMINAL AND DIGESTIVE SYSTEM")
        ok("给 AI 的文字遮掉姓名、保单号、邮箱，金额和正文标题不动", "CHAN" not in r and "[NAME]" in r and "16133912" not in r and "[EMAIL]" in r
           and "HKD650,000" in r and "ABDOMINAL AND DIGESTIVE SYSTEM" in r, r)
        P = ai.problems(st)
        ok("说明写“不是真变化”还留在交付里：拦下", any("不是真变化" in x for x in P), P)
        ok("说明引用了原文里没有的字：拦下", any("找不到" in x for x in P), P)
        ok("judge 没写 evidence（没逐条看）：拦下", any("evidence" in x for x in P), P)
        ok("AI 没做完时不出 Word", not (out / "交付文档.docx").exists())
        write_json(tmp / "good.json", good)
        M.edit(argparse.Namespace(file=str(tmp / "good.json"), out=str(out)))
        st = read_json(out / ".pdfcmp" / "state.json")
        ok("AI 全部写好后验收通过", ai.problems(st) == [], ai.problems(st))
        pg = ai.progress(st)
        ok("进度每一项都是 N/N", all(v.split("/")[0] == v.split("/")[1] for v in pg.values()), pg)
        inc0, out0 = ai.final_list(st)
        ok("归入版本号 / 整页的那几条在“没放进交付的”里，写明归到哪一条", all(any(g["id"] == x["id"] and "已归入" in w for x, w in out0) for g in live if g.get("covered_by")), [w for _, w in out0])
        ok("AI 做完也不自动出 Word：要在审核页确认后才生成", not (out / "交付文档.docx").exists())

        print("3. 审核页：人工确认、加截图、生成 Word", flush=True)
        import review, export
        ok("静态审核页已生成，里面有数据", (out / "差异汇总.html").exists() and '"rows"' in (out / "差异汇总.html").read_text(encoding="utf-8"))
        sd = str(out / ".pdfcmp" / "shots")
        err, _ = review.build(st, out)
        ok("一条都没确认时不能生成", bool(err) and not (out / "交付文档.docx").exists(), err)
        ok("确认交付", review.act(st, dict(id=ids[0], action="include")) == "" and st["edits"]["human"][ids[0]] == "include")
        ok("不交付", review.act(st, dict(id=ids[1], action="exclude")) == "")
        ok("改标题", review.act(st, dict(id=ids[0], action="text", title="Edited title")) == "" and export.texts(st, next(g for g in st["diffs"] if g["id"] == ids[0]))[0] == "Edited title")
        ok("写备注", review.act(st, dict(id=ids[0], action="note", note="checked p.5")) == "")
        ok("页码超范围：提示，不加", "没有第" in review.act(st, dict(id=ids[0], action="attach", old="99", new="", _shot_dir=sd)))
        ok("加一组整页截图（例如扫描页）", review.act(st, dict(id=ids[0], action="attach", old="1", new="1", label="Scan page", _shot_dir=sd)) == ""
           and len(st["edits"]["extra"][ids[0]]) == 1)
        g0 = next(g for g in ai.final_list(st)[0] if g["id"] == ids[0])
        prs = export.pairs_of(st, g0)
        ok("截图组里有整页图（Word 用），也有人工加的那组", all(p[1].get("old", {}).get("full") or p[1].get("new", {}).get("full") for p in prs) and prs[-1][0] == "Scan page", prs)
        items, pending, rest = export.deliver(st)
        ok("只有确认交付的进 Word；不交付的进“没放进交付的”", [g["id"] for g in items] == [ids[0]] and any(g["id"] == ids[1] and w == "用户移出" for g, w in rest),
           ([g["id"] for g in items], [w for _, w in rest]))
        err, res = review.build(st, out)
        ok("生成 Word 和 Excel", not err and (out / "交付文档.docx").exists() and (out / "交付文档.xlsx").exists(), err)
        ok("Word 文件不是空的（整页截图）", (out / "交付文档.docx").stat().st_size > 60000, (out / "交付文档.docx").stat().st_size)
        review._save(out, st)
        review.act(st, dict(action="accept_all"))
        ok("“全部确认”只确认待确认的，已标不交付的不动", st["edits"]["human"][ids[1]] == "exclude" and all(st["edits"]["human"].get(i) for i in ids))
        ok("撤销", review.act(st, dict(id=ids[1], action="reset")) == "" and ids[1] not in st["edits"]["human"])
        review._save(out, st)
        write_json(tmp / "nr.json", dict(judge={ids[2]: {"real": False, "reason": "same text"}}) if len(ids) > 2 else {})
        if len(ids) > 2:
            st["edits"]["human"].pop(ids[2], None)
            review._save(out, st)
            M.edit(argparse.Namespace(file=str(tmp / "nr.json"), out=str(out)))
            st = read_json(out / ".pdfcmp" / "state.json")
            inc, outl = ai.final_list(st)
            ok("AI 判为不是真变化：移出交付，但能在“没放进交付的”里看到", ids[2] not in [g["id"] for g in inc] and ids[2] in [g["id"] for g, _ in outl])
            review.act(st, dict(id=ids[2], action="include"))
            ok("人工加回来：重新放进交付", ids[2] in [g["id"] for g in ai.final_list(st)[0]])
            review._save(out, st)
        print("4. 重跑结果不变", flush=True)
        M.run(argparse.Namespace(old=str(od), new=str(nd), out=str(out), cases=None))
        st2 = read_json(out / ".pdfcmp" / "state.json")
        ok("同样的输入，id 不变", sorted(g["id"] for g in st2["diffs"]) == sorted(g["id"] for g in st["diffs"]))
        ok("重跑保留 AI 已写的内容和人工确认", st2["edits"].get("title", {}).get(ids[1]) == "T " + ids[1] and st2["edits"]["human"].get(ids[0]) == "include")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
        if last is not None:
            M.LAST.write_bytes(last)
    n = len(_ok)
    print(f"\n自测：{sum(_ok)}/{n} 通过" + ("" if all(_ok) else "  ✗ 有失败项，不要用于正式对比，把上面的输出发给维护者"), flush=True)
    return 0 if all(_ok) else 1
