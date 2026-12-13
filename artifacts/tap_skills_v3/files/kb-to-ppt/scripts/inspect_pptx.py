# -*- coding: utf-8 -*-
"""
已有 PPT —— 读结构（只读，不改文件）

给模型和用户看的“目录”：每页有什么（标题、文字量、图片、图表、流程图 / SmartArt、表格、组合图形），
用了哪些颜色和字体、哪些颜色会跟着换色系、哪些图片里的颜色改不了。
这是索引，不是转换：原文件不变，内容不会因为“提取不全”而丢失。

用法：
  python inspect_pptx.py 原文件.pptx [-o inspect.json] [--md 结构.md]
"""
import argparse
import json
import re
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ooxml  # noqa: E402

BIG_PIC = 0.20        # 图片面积占页面 20% 以上：多半是截图 / 流程图图片，里面的颜色无法替换


def _layout_name(files, part):
    if part not in files:
        return ""
    m = re.search(r'<p:cSld\b[^>]*name="([^"]*)"', ooxml.xml(files, part))
    return m.group(1) if m else ""


def analyze(files):
    W, H = ooxml.slide_size(files)
    area = float(W * H)
    out, warns = [], []
    for i, part, _ in ooxml.slides(files):
        x = ooxml.xml(files, part)
        r = ooxml.rels(files, part)
        title = ""
        for s in ooxml.SP.findall(x):
            if re.search(r'<p:ph\b[^>]*type="(?:title|ctrTitle)"', s):
                title = " ".join(ooxml.texts(s))
                break
        pics = []
        for blk in ooxml.PIC.findall(x):
            m = re.search(r'r:embed="([^"]+)"', blk)
            e = re.search(r'<a:ext cx="(\d+)" cy="(\d+)"', blk)
            tgt = r.get(m.group(1), ("",))[0] if m else ""
            data = files.get(tgt, b"")
            ratio = int(e.group(1)) * int(e.group(2)) / area if e else 0.0
            pics.append({"media": tgt, "kb": round(len(data) / 1024.0, 1), "sha": ooxml.sha(data) if data else "",
                         "area": round(ratio, 2)})
        txt = ooxml.texts(x)
        layout = next((t for t, k in r.values() if k == "slideLayout"), "")
        notes = next((t for t, k in r.values() if k == "notesSlide"), "")
        s = {
            "page": i, "part": part, "title": title or (txt[0] if txt else ""),
            "layout": _layout_name(files, layout),
            "text_chars": sum(len(t) for t in txt), "paragraphs": len(txt),
            "pictures": pics,
            "charts": len(re.findall(r"<c:chart\b", x)),
            "smartart": len(re.findall(r"<dgm:relIds\b", x)),
            "tables": len(re.findall(r"<a:tbl>", x)),
            "groups": len(re.findall(r"<p:grpSp>", x)),
            "ole": len(re.findall(r"<p:oleObj\b", x)),
            "media_av": len(re.findall(r"<a:(?:videoFile|audioFile)\b", x)),
            "own_background": "<p:bg>" in x,
            "background_image": bool(re.search(r"<p:bg>.*?<a:blipFill", x, re.S)),
            "has_notes": bool(notes and notes in files and ooxml.texts(ooxml.xml(files, notes))),
        }
        complex_ = s["pictures"] or s["charts"] or s["smartart"] or s["groups"] or s["ole"]
        s["suggest"] = "只换色 / 换母版（含图片、图表或流程图，保持原位置）" if complex_ else \
            "只换色 / 换母版；纯文字页，以后可用页面库重排"
        for p in pics:
            if p["area"] >= BIG_PIC:
                warns.append("第 %d 页有大图（占页面 %d%%）：图片里的颜色无法替换，换色后可能和新色系不协调" % (i, p["area"] * 100))
        if s["background_image"]:
            warns.append("第 %d 页背景是图片：换母版背景对这一页不生效" % i)
        out.append(s)

    counts = ooxml.count_colors(files)
    brand, roles = ooxml.classify(counts)
    colors = []
    for c, n in sorted(counts.items(), key=lambda kv: -kv[1])[:24]:
        role = roles.get(c)
        if role:
            how = "换成新色系的 %s" % role
        elif ooxml.hls(c)[2] < 0.15:
            how = "保持（黑白灰）"
        else:
            how = "保持（和主色色相不同，多为红 / 绿提示色或第二品牌色；确需改写 color_map）"
        colors.append({"hex": c, "count": n, "plan": how})

    fonts = {}
    for n in ooxml.color_parts(files):
        if "/slides/" in n or "/slideLayouts/" in n or "/slideMasters/" in n:
            for f in re.findall(r'<a:(?:latin|ea)\b[^>]*?typeface="([^"]*)"', ooxml.xml(files, n)):
                if not f.startswith("+"):
                    fonts[f] = fonts.get(f, 0) + 1
    theme = {}
    ms = ooxml.masters(files)
    th = ooxml.parts_of_type(files, ms[0], "theme") if ms else []
    if th and th[0] in files:
        tx = ooxml.xml(files, th[0])
        for block, key in (("majorFont", "heading"), ("minorFont", "body")):
            m = re.search(r"<a:%s>.*?</a:%s>" % (block, block), tx, re.S)
            if m:
                seg = m.group(0)
                lat = re.search(r'<a:latin\b[^>]*?typeface="([^"]*)"', seg)
                hans = re.search(r'<a:font\s+script="Hans"\s+typeface="([^"]*)"', seg)
                ea = re.search(r'<a:ea\b[^>]*?typeface="([^"]*)"', seg)
                theme[key] = {"latin": lat.group(1) if lat else "",
                              "ea": (hans.group(1) if hans else "") or (ea.group(1) if ea else "")}
    hidden_master = 0
    for n in files:
        if n.startswith("ppt/slideLayouts/") and n.endswith(".xml") and 'showMasterSp="0"' in ooxml.xml(files, n):
            hidden_master += 1
    if hidden_master:
        warns.append("%d 个版式设置了“隐藏母版图形”：母版上新加的 Logo / 页脚在用这些版式的页上不显示" % hidden_master)
    W_in, H_in = W / float(ooxml.EMU), H / float(ooxml.EMU)
    return {"size_in": [round(W_in, 2), round(H_in, 2)], "slides": out, "brand_color": brand, "colors": colors,
            "explicit_fonts": dict(sorted(fonts.items(), key=lambda kv: -kv[1])), "theme_fonts": theme,
            "masters": len(ms), "warnings": warns}


def outline_md(info, name):
    L = ["# 结构：%s" % name, "",
         "页面 %s × %s 英寸，共 %d 页，母版 %d 个；原主色 #%s" % (info["size_in"][0], info["size_in"][1], len(info["slides"]),
                                                    info["masters"], info["brand_color"] or "（无）"), "",
         "| 页 | 标题 | 文字 | 图片 | 图表 | 流程图 | 表格 | 组合 | 建议 |", "|---|---|---|---|---|---|---|---|---|"]
    for s in info["slides"]:
        L.append("| %d | %s | %d 字 | %d | %d | %d | %d | %d | %s |" % (
            s["page"], (s["title"] or "—")[:24].replace("|", "/"), s["text_chars"], len(s["pictures"]), s["charts"],
            s["smartart"], s["tables"], s["groups"], s["suggest"]))
    L += ["", "## 颜色（前 24 种）", "", "| 颜色 | 次数 | 换色系时 |", "|---|---|---|"]
    L += ["| #%s | %d | %s |" % (c["hex"], c["count"], c["plan"]) for c in info["colors"]]
    L += ["", "## 字体", "", "- 主题字体：%s" % json.dumps(info["theme_fonts"], ensure_ascii=False),
          "- 直接指定的字体：%s" % ("、".join("%s（%d）" % kv for kv in list(info["explicit_fonts"].items())[:10]) or "无")]
    if info["warnings"]:
        L += ["", "## 注意", ""] + ["- " + w for w in info["warnings"]]
    return "\n".join(L) + "\n"


def main():
    ap = argparse.ArgumentParser(description="读已有 PPT 的结构（只读）")
    ap.add_argument("pptx")
    ap.add_argument("-o", "--output", help="结构 JSON")
    ap.add_argument("--md", help="给人看的结构 Markdown")
    a = ap.parse_args()
    _, files = ooxml.read(a.pptx)
    info = analyze(files)
    md = outline_md(info, os.path.basename(a.pptx))
    if a.output:
        with open(a.output, "w", encoding="utf-8") as f:
            json.dump(info, f, ensure_ascii=False, indent=2)
    if a.md:
        with open(a.md, "w", encoding="utf-8") as f:
            f.write(md)
    print(md)


if __name__ == "__main__":
    main()
