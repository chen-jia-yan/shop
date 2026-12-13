# -*- coding: utf-8 -*-
"""
已有 PPT —— 换风格后的一致性核对（防遗漏的关键一步）

逐页对比原文件和新文件，任何一项不一致都算“未通过”，不能交付：
  1. 图片：每页图片的内容指纹（不是文件名）一一相同
  2. 图表：数据（数值、类别、引用公式）和内嵌工作簿相同
  3. 流程图 / SmartArt：数据部件里的文字相同
  4. 文字：每页每段文字相同（改造单里明确写了 replace_text 的，按替换后的结果比）
  5. 元素：每页的形状、图片、图表框、组合、连接线数量相同
  6. 位置：每页所有元素的位置和大小相同（换风格不应移动任何东西）
  7. 演讲备注相同
  8. 同名 media 文件内容相同（新增的 Logo 除外）
颜色、字体、背景、母版上新增的 Logo / 页脚是允许的变化，不在核对范围内。

用法：
  python verify_pptx.py 原文件.pptx 新文件.pptx --plan plan.json [-o 核对报告.md]
退出码：0 通过；1 有不一致。
"""
import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ooxml  # noqa: E402

KINDS = {"形状": r"<p:sp[\s>]", "图片": r"<p:pic[\s>]", "图表框": r"<p:graphicFrame[\s>]", "组合": r"<p:grpSp>", "连接线": r"<p:cxnSp[\s>]"}


def _data_sig(files, part):
    """图表 / SmartArt 数据部件的“内容签名”：所有值和文字，忽略颜色与样式。"""
    if part not in files:
        return "（缺失）"
    x = ooxml.xml(files, part)
    vals = re.findall(r"<c:(?:v|f)>(.*?)</c:(?:v|f)>", x, re.S) + ooxml.texts(x)
    emb = [ooxml.sha(files.get(t, b"")) for t, k in ooxml.rels(files, part).values() if k == "package"]
    return ooxml.sha("\x1f".join(vals + emb).encode("utf-8"))


def snapshot(path):
    _, files = ooxml.read(path)
    pages = []
    for i, part, _ in ooxml.slides(files):
        x = ooxml.xml(files, part)
        r = ooxml.rels(files, part)
        pics = []
        for blk in ooxml.PIC.findall(x):
            m = re.search(r'r:embed="([^"]+)"', blk)
            tgt = r.get(m.group(1), ("",))[0] if m else ""
            pics.append(ooxml.sha(files.get(tgt, b"")) if tgt in files else "（外部或缺失）")
        charts = [_data_sig(files, r.get(rid, ("",))[0]) for rid in re.findall(r'<c:chart\b[^>]*?r:id="([^"]+)"', x)]
        smart = [_data_sig(files, r.get(rid, ("",))[0]) for rid in re.findall(r'<dgm:relIds\b[^>]*?r:dm="([^"]+)"', x)]
        notes = next((t for t, k in r.values() if k == "notesSlide"), "")
        note_txt = [t for t in ooxml.texts(ooxml.xml(files, notes)) if not t.strip().isdigit()] if notes in files else []
        pages.append({"page": i, "pics": pics, "charts": charts, "smart": smart, "paras": ooxml.paragraphs(x),
                      "counts": {k: len(re.findall(p, x)) for k, p in KINDS.items()},
                      "xfrm": ooxml.XFRM.findall(x), "notes": note_txt})
    media = {n: ooxml.sha(b) for n, b in files.items() if n.startswith("ppt/media/") or n.startswith("ppt/embeddings/")}
    return pages, media


def expected_paras(paras, pairs):
    out = []
    for p in paras:
        for old, nv in pairs:
            if old in p:
                p = p.replace(old, nv)
        out.append(p)
    return [p for p in out if p.strip()]


def compare(orig_path, new_path, plan, added):
    o_pages, o_media = snapshot(orig_path)
    n_pages, n_media = snapshot(new_path)
    pages = [int(k) for k in plan.get("pages") or []] or list(range(1, len(o_pages) + 1))
    errs, ok = [], 0
    if len(n_pages) != len(pages):
        errs.append("页数不符：应为 %d 页，实际 %d 页" % (len(pages), len(n_pages)))
    for j, (src_no, n) in enumerate(zip(pages, n_pages), 1):
        if src_no > len(o_pages):
            errs.append("新第 %d 页：原文件没有第 %d 页" % (j, src_no))
            continue
        o = o_pages[src_no - 1]
        where = "新第 %d 页（原第 %d 页）" % (j, src_no)
        pairs = list(((plan.get("slides") or {}).get(str(src_no), {}).get("replace_text") or {}).items())
        before = len(errs)
        if o["pics"] != n["pics"]:
            errs.append("%s：图片不一致（原 %d 张，现 %d 张，或内容变了）" % (where, len(o["pics"]), len(n["pics"])))
        if o["charts"] != n["charts"]:
            errs.append("%s：图表数据不一致" % where)
        if o["smart"] != n["smart"]:
            errs.append("%s：流程图 / SmartArt 内容不一致" % where)
        exp, got = expected_paras(o["paras"], pairs), [p for p in n["paras"] if p.strip()]
        if exp != got:
            diff = next(((a, b) for a, b in zip(exp, got) if a != b), (exp[len(got)] if len(exp) > len(got) else "", got[len(exp)] if len(got) > len(exp) else ""))
            errs.append("%s：文字不一致（原：“%s” / 现：“%s”）" % (where, diff[0][:30], diff[1][:30]))
        if o["counts"] != n["counts"]:
            d = "、".join("%s %d→%d" % (k, o["counts"][k], n["counts"][k]) for k in KINDS if o["counts"][k] != n["counts"][k])
            errs.append("%s：元素数量变了（%s）" % (where, d))
        if o["xfrm"] != n["xfrm"]:
            errs.append("%s：有元素的位置或大小变了" % where)
        if o["notes"] != n["notes"]:
            errs.append("%s：演讲备注不一致" % where)
        ok += 1 if len(errs) == before else 0
    for name, h in n_media.items():
        if name in added:
            continue
        if name in o_media and o_media[name] != h:
            errs.append("%s 内容被改动" % name)
    return ok, len(pages), errs


def main():
    ap = argparse.ArgumentParser(description="换风格后核对内容是否一比一")
    ap.add_argument("original")
    ap.add_argument("restyled")
    ap.add_argument("--plan", help="改造单（有删页、调序、改字时必须给）")
    ap.add_argument("--log", help="换风格记录，默认 <新文件名>_换风格记录.json")
    ap.add_argument("-o", "--output", help="核对报告 Markdown")
    a = ap.parse_args()
    plan = json.load(open(a.plan, encoding="utf-8")) if a.plan else {}
    log_path = a.log or os.path.splitext(a.restyled)[0] + "_换风格记录.json"
    added = set(json.load(open(log_path, encoding="utf-8")).get("added", [])) if os.path.isfile(log_path) else set()
    ok, total, errs = compare(a.original, a.restyled, plan, added)
    lines = ["# 换风格核对：%s → %s" % (os.path.basename(a.original), os.path.basename(a.restyled)), "",
             "结果：**%s**；%d / %d 页完全一致。" % ("通过" if not errs else "未通过", ok, total), ""]
    lines += ["核对项：图片指纹、图表数据、流程图文字、每段文字、元素数量、位置大小、演讲备注、media 文件。颜色、字体、背景、母版新增内容不在核对范围内。", ""]
    if errs:
        lines += ["## 不一致（必须处理后才能交付）", ""] + ["- " + e for e in errs]
    md = "\n".join(lines) + "\n"
    if a.output:
        with open(a.output, "w", encoding="utf-8") as f:
            f.write(md)
    print(md)
    sys.exit(1 if errs else 0)


if __name__ == "__main__":
    main()
