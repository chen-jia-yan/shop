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


def make_pdf(path, pages, version):
    d = fitz.open()
    for i, lines in enumerate(pages):
        pg = d.new_page(width=595, height=842)
        pg.insert_text((50, 66), f"{i + 1}.", fontsize=10)      # 每页顶部的条款编号：不能被当成页眉
        y = 80
        for size, t in lines:
            pg.insert_text((50, y), t, fontsize=size)
            y += size + 5
        pg.insert_text((50, 745), "The content on this page is part of the Terms and Benefits.", fontsize=7)
        if i == 1 and version.endswith("H"):     # 旧版第 2 页：页码和版本号挤在同一行（真实保单的保障表就是这样）
            pg.insert_text((440, 760), f"{i + 1} LBE VHIS-FPC {version}", fontsize=7)
        else:
            pg.insert_text((460, 760), "LBE VHIS-FPC " + version, fontsize=7)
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
            make_pdf(od / f"Case{c}_PolS_{po}_8_{po}_20261019200226.pdf", o, "V042024H")
            make_pdf(nd / f"Case{c}_PolS_{pn}_6_{pn}_20261103120751.pdf", n, "V112026I")
        print("1. 对比", flush=True)
        M.run(argparse.Namespace(old=str(od), new=str(nd), out=str(out), cases=None))
        st = read_json(out / ".pdfcmp" / "state.json")
        D = st["diffs"]
        kept = [g for g in D if not g["filtered"]]
        cats = sorted(g["kind"] for g in kept)
        ok("自检：每个 case 都拼得回新版", all(ck["ok"] for ck in st["checks"].values()), st["checks"])
        ok("页眉页脚认出来了（每页 3 种）", all(s["hf_kinds"][0] >= 2 for s in st["stats"].values()), [s["hf_kinds"] for s in st["stats"].values()])
        ok("交付候选正好 4 条：版本号、designated、金额、整节新增", cats == sorted(["margin", "del", "num", "section_add"]), cats)
        by = {g["kind"]: g for g in kept}
        if "margin" in by:
            o = by["margin"]["occ"][0]
            ok("版本号：V042024H → V112026I，两个 case 合成一条", "V042024H" in o["old"] and "V112026I" in o["new"] and by["margin"]["cases"] == [1, 2], (o["old"], o["new"], by["margin"]["cases"]))
        if "del" in by:
            g = by["del"]
            ok("designated：只框这一个词，两个 case 合成一条",
               [p["old"] for p in g["occ"][0]["parts"]] == ["designated"] and g["cases"] == [1, 2], (g["occ"][0]["parts"], g["cases"]))
            ok("designated：章节认出来是 Part 1", "Part 1" in g["occ"][0]["section"], g["occ"][0]["section"])
        if "num" in by:
            g = by["num"]
            ok("金额：只在 Case1 出现", g["cases"] == [1] and "650,000" in g["occ"][0]["parts"][0]["old"], (g["cases"], g["occ"][0]["parts"]))
        if "section_add" in by:
            ok("整节新增：在第 4 页", by["section_add"]["occ"][0]["pages_new"][0] == 4, by["section_add"]["occ"][0]["pages_new"])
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
        fids = [g["id"] for g in D if g["filtered"] and g["kind"] in ("data", "moved", "reorder", "punct")]
        good = dict(judge={i: {"real": True, "reason": ""} for i in ids}, title={i: "T " + i for i in ids},
                    desc={i: "Changed, please confirm." for i in ids}, shot_ok={i: True for i in ids}, filter_ok=fids,
                    group={i: "2 Wording changes" for i in ids})
        bad = json.loads(json.dumps(good))
        bad["desc"][ids[0]] = "This is not a real change, only a line break."
        bad["desc"][ids[1]] = "“zzz never written” was changed."
        bad["judge"]["nope"] = {"real": True}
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
        ok("不通过时没有 Word", not (out / "交付文档.docx").exists())
        write_json(tmp / "good.json", good)
        M.edit(argparse.Namespace(file=str(tmp / "good.json"), out=str(out)))
        st = read_json(out / ".pdfcmp" / "state.json")
        ok("全部写好后验收通过", ai.problems(st) == [], ai.problems(st))
        ok("生成 Word 和 Excel", (out / "交付文档.docx").exists() and (out / "交付文档.xlsx").exists())
        x = (out / "交付文档.docx").read_bytes()
        ok("Word 文件不是空的", len(x) > 20000, len(x))
        write_json(tmp / "nr.json", dict(judge={ids[0]: {"real": False, "reason": "same text"}}))
        M.edit(argparse.Namespace(file=str(tmp / "nr.json"), out=str(out)))
        st = read_json(out / ".pdfcmp" / "state.json")
        inc, outl = ai.final_list(st)
        ok("AI 判为不是真变化：移出交付，但能在“没放进交付的”里看到", ids[0] not in [g["id"] for g in inc] and ids[0] in [g["id"] for g, _ in outl])
        write_json(tmp / "hm.json", dict(human={ids[0]: "include"}))
        M.edit(argparse.Namespace(file=str(tmp / "hm.json"), out=str(out)))
        st = read_json(out / ".pdfcmp" / "state.json")
        ok("用户加回来：重新放进交付", ids[0] in [g["id"] for g in ai.final_list(st)[0]])

        print("3. 重跑结果不变", flush=True)
        M.run(argparse.Namespace(old=str(od), new=str(nd), out=str(out), cases=None))
        st2 = read_json(out / ".pdfcmp" / "state.json")
        ok("同样的输入，id 不变", sorted(g["id"] for g in st2["diffs"]) == sorted(g["id"] for g in st["diffs"]))
        ok("重跑保留 AI 已写的内容", st2["edits"].get("title", {}).get(ids[1]) == "T " + ids[1])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
        if last is not None:
            M.LAST.write_bytes(last)
    n = len(_ok)
    print(f"\n自测：{sum(_ok)}/{n} 通过" + ("" if all(_ok) else "  ✗ 有失败项，不要用于正式对比，把上面的输出发给维护者"), flush=True)
    return 0 if all(_ok) else 1
