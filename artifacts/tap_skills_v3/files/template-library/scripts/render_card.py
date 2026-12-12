# -*- coding: utf-8 -*-
"""
卡片 / 模板预览图：把 card.svg 里的 {{槽位}} 和 {{c.颜色角色}} 换成实际内容和色系。

只做字符串替换，不做排版。用途：
  - 画廊缩略图（每套模板 × 每个色系预先生成一次）
  - 用户选好色系、填好内容后的实时预览
  - 直接作为图片交付（插入 PPT / 发给客户的长图）

用法：
  python render_card.py card ppt.kpi_cards --palette soft_blue [--values v.json] -o out.svg [--png]
  python render_card.py template ppt.business_review --palette teal [--values sel.json] -o out_dir/ [--png]
  python render_card.py card ppt.coverage --palette fwd_orange --keep-slots -o 底稿.svg   给设计师做 Office 模板的底稿
  python render_card.py thumbs [--png]        为全部 active 模板 × 全部色系生成缩略图到各模板的 thumbs/

--values：{"槽位": "内容"}；模板模式为 {"pages": [{"values": {...}}, ...]}，与 manifest 的 pages 一一对应
--png：需要 cairosvg（pip install cairosvg）；没有时退回 LibreOffice（soffice）转换；都没有就只出 SVG
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
from xml.sax.saxutils import escape

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import library  # noqa: E402

ROOT = library.ROOT


def fill_svg(svg, values, palette, font, keep=()):
    def rep(m):
        k = m.group(1)
        if k == "font":
            return escape(font, {'"': "&quot;"})
        if k.startswith("c."):
            return palette.get(k[2:], "#000000")
        if k in keep:                   # 底稿模式：文字槽位原样保留
            return m.group(0)
        v = values.get(k, "")
        return escape(str(v), {'"': "&quot;"})
    return library.TOKEN.sub(rep, svg)


def to_png(svg_path):
    png = os.path.splitext(svg_path)[0] + ".png"
    try:
        import cairosvg  # noqa: F401
        cairosvg.svg2png(url=svg_path, write_to=png, output_width=1600)
        return png
    except ImportError:
        pass
    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    if soffice:
        subprocess.run([soffice, "--headless", "--convert-to", "png", "--outdir", os.path.dirname(svg_path) or ".", svg_path],
                       check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if os.path.isfile(png):
            return png
    print("  未安装 cairosvg 或 LibreOffice，只生成了 SVG：%s" % svg_path)
    return None


def render_card(card, values, pal, font, out, png, keep_slots=False):
    with open(os.path.join(card["_dir"], "card.svg"), encoding="utf-8") as f:
        svg = f.read()
    v = dict(card.get("sample", {}))
    v.update(values or {})
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        keep = {k for k, s in card.get("slots", {}).items() if s.get("type") != "number"} if keep_slots else ()
        f.write(fill_svg(svg, v, pal, font, keep))   # 数值槽位（条形长度等）用示例值画出，做成形状后再手调
    if png:
        to_png(out)
    return out


def render_template(tpl, cards, sel_pages, pal, font, out_dir, png, prefix=""):
    outs = []
    for i, pg in enumerate(tpl.get("pages", []), 1):
        card = cards[pg["card"]]
        vals = dict(pg.get("values") or {})
        if sel_pages and i <= len(sel_pages):
            vals.update(sel_pages[i - 1].get("values") or {})
        outs.append(render_card(card, vals, pal, font, os.path.join(out_dir, "%s%02d_%s.svg" % (prefix, i, pg["card"].split(".")[-1])), png))
    return outs


def main():
    ap = argparse.ArgumentParser(description="卡片 / 模板预览图")
    ap.add_argument("mode", choices=["card", "template", "thumbs"])
    ap.add_argument("id", nargs="?")
    ap.add_argument("--palette")
    ap.add_argument("--font", default=None)
    ap.add_argument("--values")
    ap.add_argument("-o", "--output")
    ap.add_argument("--png", action="store_true")
    ap.add_argument("--keep-slots", action="store_true", help="只填颜色和字体，保留 {{槽位}}：给设计师做 Office 模板用")
    a = ap.parse_args()

    P = library._load(os.path.join(ROOT, "palettes.json"))
    cards, templates = library.scan()

    def pal_font(default_pal, default_font):
        pid = a.palette or default_pal or "fwd_orange"
        if pid not in P["palettes"]:
            sys.exit("没有这个色系：%s（可选：%s）" % (pid, "、".join(P["palettes"])))
        fid = a.font or default_font or "modern"
        return P["palettes"][pid], P["fonts"].get(fid, P["fonts"]["modern"])["family"]

    vals = library._load(a.values) if a.values else {}
    if a.mode == "card":
        c = cards.get(a.id) or sys.exit("没有这张卡片：%s" % a.id)
        pal, font = pal_font(None, None)
        print("已生成：%s" % render_card(c, vals, pal, font, a.output or a.id + ".svg", a.png, a.keep_slots))
    elif a.mode == "template":
        t = templates.get(a.id) or sys.exit("没有这套模板：%s" % a.id)
        pal, font = pal_font(t.get("default_palette"), t.get("default_font"))
        outs = render_template(t, cards, vals.get("pages"), pal, font, a.output or a.id, a.png)
        print("已生成 %d 页：%s" % (len(outs), a.output or a.id))
    else:
        n = 0
        for tid, t in templates.items():
            if t.get("status", "active") != "active":
                continue
            for pid, pal in P["palettes"].items():
                font = P["fonts"].get(t.get("default_font") or "modern")["family"]
                render_template(t, cards, None, pal, font, os.path.join(t["_dir"], "thumbs", pid), a.png)
                n += 1
        print("已为 %d 个（模板 × 色系）组合生成缩略图；再运行 library.py build 写入目录" % n)


if __name__ == "__main__":
    main()
