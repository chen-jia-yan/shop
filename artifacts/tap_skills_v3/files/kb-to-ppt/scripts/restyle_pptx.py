# -*- coding: utf-8 -*-
"""
已有 PPT —— 换风格（在原文件上直接改，不提取内容、不重画）

能做的（都写在改造单 plan.json 里，模型按 reference/restyle.md 生成，先给用户确认）：
  L1 换皮   色系（按角色整体替换颜色）、主题色、主题字体、直接指定的字体
  L2 换母版 母版背景色、在母版上加 Logo、加页脚文字（所有页统一生效）
  页面      保留哪些页、按什么顺序（pages）
  文字      只在用户明确要求时改某页的某段文字（slides.<页码>.replace_text）
不会动的：图片 / 视频文件、图表数据、SmartArt 和流程图里的文字、任何元素的位置和大小、演讲备注。
图片里“画死”的颜色改不了，会在结果里列出。

用法：
  python restyle_pptx.py 原文件.pptx plan.json -o 新文件.pptx
  python verify_pptx.py 原文件.pptx 新文件.pptx --plan plan.json      # 必做：核对内容一比一

plan.json（全部可选，只写要改的）：
{
  "palette": "teal",                          // 模板库色系 template-library/palettes.json；或用 colors
  "colors": {"primary": "#0072CE"},           // 自定义；只给 primary 时自动推出深 / 浅色
  "color_map": {"E87722": "0072CE"},          // 显式指定某个颜色换成什么（优先于自动）
  "keep_colors": ["C8372D"],                  // 这些颜色不改
  "hue_window": 30,                           // 和原主色色相相差多少度以内算“同色系”，默认 30
  "theme_colors": true,                       // 同时改主题色（图表、SmartArt 默认配色跟着变），默认 true
  "fonts": {"heading": {"latin": "Arial", "ea": "微软雅黑"}, "body": {"latin": "Arial", "ea": "微软雅黑"}},
  "font_map": {"宋体": "微软雅黑"},             // 页面里直接指定的字体逐个替换
  "force_fonts": false,                       // true：页面里直接指定的中西文字体全部换成 body 字体
  "master": {"background": "pale",            // 色系角色名或 #RRGGBB
             "apply_background_to": [],       // 可加 "layouts" / "slides"：去掉它们自己的纯色背景（深色页会变浅，慎用）
             "logo": {"file": "logo.png", "pos": "top_right", "width_in": 1.2, "margin_in": 0.35},
             "footer": {"text": "富卫人寿 | 内部资料", "color": "muted", "size_pt": 10}},
  "pages": [1, 2, 4, 3],
  "slides": {"5": {"replace_text": {"2025 年": "2026 年"}}}
}
"""
import argparse
import json
import os
import re
import struct
import sys
from xml.sax.saxutils import escape, unescape

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ooxml           # noqa: E402
import inspect_pptx    # noqa: E402

THEME_SLOTS = {"accent1": "primary", "accent2": "accent", "accent3": "primary_dark", "accent4": "muted",
               "accent5": "ink_soft", "accent6": "pos", "dk2": "primary_dark", "lt2": "pale"}
SYMBOL_FONTS = ("Wingdings", "Symbol", "Webdings", "Marlett")
FONT_TAG = re.compile(r'(<a:(latin|ea|cs|sym)\b[^>]*?typeface=")([^"]*)(")')
BG = re.compile(r"<p:bg>.*?</p:bg>", re.S)
IMG_TYPE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/image"


def norm(h):
    return str(h).lstrip("#").upper()


def load_palettes():
    for d in (os.environ.get("TAP_TEMPLATE_LIBRARY"), os.path.join(HERE, "..", "..", "template-library")):
        if d and os.path.isfile(os.path.join(d, "palettes.json")):
            with open(os.path.join(d, "palettes.json"), encoding="utf-8") as f:
                return json.load(f)
    return {"roles": {}, "palettes": {}}


def target_colors(plan, P):
    t = {}
    if plan.get("palette"):
        if plan["palette"] not in P["palettes"]:
            sys.exit("没有这个色系：%s（可选：%s）" % (plan["palette"], "、".join(P["palettes"]) or "未找到 palettes.json"))
        t = {k: norm(v) for k, v in P["palettes"][plan["palette"]].items() if k != "name"}
    own = {k: norm(v) for k, v in (plan.get("colors") or {}).items()}
    if own.get("primary") and not plan.get("palette"):
        t = ooxml.derive(own["primary"])
    t.update(own)
    return t


def color_value(v, target):
    if v is None:
        return None
    v = str(v)
    return target.get(v) or (norm(v) if re.match(r"^#?[0-9A-Fa-f]{6}$", v) else None)


# ---------------- L1：颜色 ----------------
def build_cmap(files, plan, target, log):
    counts = ooxml.count_colors(files)
    brand, roles = ooxml.classify(counts, plan.get("hue_window", 30))
    cmap = {}
    if target:
        for c, role in roles.items():
            if role and role in target and target[role] != c:
                cmap[c] = target[role]
    for k, v in (plan.get("color_map") or {}).items():
        cmap[norm(k)] = norm(v)
    for k in plan.get("keep_colors") or []:
        cmap.pop(norm(k), None)
    kept = [c for c, r in roles.items() if r is None and ooxml.hls(c)[2] >= 0.15 and c not in cmap]
    log.update(brand=brand, color_map=cmap, kept_colors=sorted(kept, key=lambda c: -counts[c])[:20])
    return cmap


def recolor(x, cmap):
    return ooxml.SRGB.sub(lambda m: m.group(1) + cmap.get(m.group(2).upper(), m.group(2)) + m.group(3), x)


def set_scheme(x, slot, hexv):
    pat = r"(<a:%s>)\s*<a:(srgbClr|sysClr)\b[^>]*?(?:/>|>.*?</a:\2>)" % slot
    return re.sub(pat, lambda m: m.group(1) + '<a:srgbClr val="%s"/>' % hexv, x, count=1, flags=re.S)


# ---------------- L1：字体 ----------------
def theme_fonts(x, fonts):
    for block, key in (("majorFont", "heading"), ("minorFont", "body")):
        f = fonts.get(key) or {}
        if not f:
            continue

        def fix(m, f=f):
            seg = m.group(0)
            if f.get("latin"):
                seg = re.sub(r'(<a:latin\b[^>]*?typeface=")[^"]*', lambda n: n.group(1) + ooxml.esc_attr(f["latin"]), seg, count=1)
            if f.get("ea"):
                seg = re.sub(r'(<a:ea\b[^>]*?typeface=")[^"]*', lambda n: n.group(1) + ooxml.esc_attr(f["ea"]), seg, count=1)
                seg = re.sub(r'(<a:font\s+script="Hans"\s+typeface=")[^"]*', lambda n: n.group(1) + ooxml.esc_attr(f["ea"]), seg)
            return seg
        x = re.sub(r"<a:%s>.*?</a:%s>" % (block, block), fix, x, count=1, flags=re.S)
    return x


def explicit_fonts(x, font_map, force, body, stats):
    def rep(m):
        tag, face = m.group(2), unescape(m.group(3))
        new = font_map.get(face)
        if new is None and force and tag in ("latin", "ea") and not face.startswith("+") \
                and not face.startswith(SYMBOL_FONTS):
            new = body.get(tag)
        if not new or new == face:
            return m.group(0)
        stats[face] = stats.get(face, 0) + 1
        return m.group(1) + ooxml.esc_attr(new) + m.group(4)
    return FONT_TAG.sub(rep, x)


# ---------------- L2：母版 ----------------
def set_bg(x, hexv):
    bg = '<p:bg><p:bgPr><a:solidFill><a:srgbClr val="%s"/></a:solidFill><a:effectLst/></p:bgPr></p:bg>' % hexv
    if BG.search(x):
        return BG.sub(bg, x, count=1)
    return re.sub(r"(<p:cSld\b[^>]*>)", lambda m: m.group(1) + bg, x, count=1)


def drop_solid_bg(x):
    def rep(m):
        s = m.group(0)
        return s if ("<a:blipFill" in s or "<a:gradFill" in s or "<a:pattFill" in s) else ""
    return BG.sub(rep, x)


def img_size(b):
    if b[:8] == b"\x89PNG\r\n\x1a\n":
        return struct.unpack(">II", b[16:24])
    if b[:2] == b"\xff\xd8":
        i = 2
        while i < len(b) - 9:
            if b[i] != 0xFF:
                i += 1
                continue
            marker = b[i + 1]
            if marker in (0xC0, 0xC1, 0xC2):
                h, w = struct.unpack(">HH", b[i + 5:i + 9])
                return w, h
            i += 2 + struct.unpack(">H", b[i + 2:i + 4])[0]
    return None


def next_id(x):
    return max([int(n) for n in re.findall(r'<p:cNvPr\b[^>]*?\sid="(\d+)"', x)] + [1]) + 1


def ensure_default(files, ext, ctype):
    ct = files["[Content_Types].xml"].decode("utf-8")
    if re.search(r'<Default\s+Extension="%s"' % ext, ct, re.I):
        return
    ct = re.sub(r"(<Types\b[^>]*>)", lambda m: m.group(1) + '<Default Extension="%s" ContentType="%s"/>' % (ext, ctype), ct, count=1)
    files["[Content_Types].xml"] = ct.encode("utf-8")


def add_rel(files, part, target_name, typ):
    rp = ooxml.rels_path(part)
    rx = files[rp].decode("utf-8") if rp in files else \
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"></Relationships>'
    n = max([int(k) for k in re.findall(r'Id="rId(\d+)"', rx)] + [0]) + 1
    rid = "rId%d" % n
    rx = rx.replace("</Relationships>", '<Relationship Id="%s" Type="%s" Target="%s"/></Relationships>' % (rid, typ, target_name))
    files[rp] = rx.encode("utf-8")
    return rid


def add_logo(files, master, spec, size, base_dir, log, warn):
    path = spec["file"] if os.path.isabs(spec["file"]) else os.path.join(base_dir, spec["file"])
    if not os.path.isfile(path):
        warn.append("找不到 Logo 文件 %s，已跳过加 Logo" % path)
        return
    with open(path, "rb") as f:
        data = f.read()
    ext = os.path.splitext(path)[1].lower().lstrip(".")
    ext = "jpg" if ext == "jpeg" else ext
    if ext not in ("png", "jpg"):
        sys.exit("Logo 只支持 png / jpg")
    k = 1
    while "ppt/media/restyle_logo%d.%s" % (k, ext) in files:
        k += 1
    name = "ppt/media/restyle_logo%d.%s" % (k, ext)
    files[name] = data
    log["added"].append(name)
    ensure_default(files, ext, "image/png" if ext == "png" else "image/jpeg")
    rid = add_rel(files, master, "../media/" + os.path.basename(name), IMG_TYPE)
    W, H = size
    cx = int(float(spec.get("width_in", 1.2)) * ooxml.EMU)
    dims = img_size(data)
    cy = int(cx * dims[1] / float(dims[0])) if dims and dims[0] else int(cx / 3)
    m = int(float(spec.get("margin_in", 0.35)) * ooxml.EMU)
    pos = spec.get("pos", "top_right")
    x0 = W - m - cx if "right" in pos else m
    y0 = H - m - cy if "bottom" in pos else m
    x = ooxml.xml(files, master)
    if 'xmlns:r="' not in x:
        warn.append("%s 没有声明关系命名空间，Logo 可能无法显示" % master)
    pic = ('<p:pic><p:nvPicPr><p:cNvPr id="%d" name="Restyle Logo"/><p:cNvPicPr><a:picLocks noChangeAspect="1"/></p:cNvPicPr>'
           '<p:nvPr userDrawn="1"/></p:nvPicPr><p:blipFill><a:blip r:embed="%s"/><a:stretch><a:fillRect/></a:stretch></p:blipFill>'
           '<p:spPr><a:xfrm><a:off x="%d" y="%d"/><a:ext cx="%d" cy="%d"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom>'
           '</p:spPr></p:pic>') % (next_id(x), rid, x0, y0, cx, cy)
    files[master] = x.replace("</p:spTree>", pic + "</p:spTree>", 1).encode("utf-8")


def add_footer(files, master, spec, size, target):
    if isinstance(spec, str):
        spec = {"text": spec}
    W, H = size
    m = int(0.4 * ooxml.EMU)
    cy = int(0.3 * ooxml.EMU)
    color = color_value(spec.get("color", "muted"), target) or "8B8E8F"
    sz = int(float(spec.get("size_pt", 10)) * 100)
    x = ooxml.xml(files, master)
    sp = ('<p:sp><p:nvSpPr><p:cNvPr id="%d" name="Restyle Footer"/><p:cNvSpPr txBox="1"/><p:nvPr userDrawn="1"/></p:nvSpPr>'
          '<p:spPr><a:xfrm><a:off x="%d" y="%d"/><a:ext cx="%d" cy="%d"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom><a:noFill/></p:spPr>'
          '<p:txBody><a:bodyPr wrap="none" lIns="0" tIns="0" rIns="0" bIns="0" anchor="b"/><a:lstStyle/>'
          '<a:p><a:r><a:rPr lang="zh-CN" sz="%d" dirty="0"><a:solidFill><a:srgbClr val="%s"/></a:solidFill></a:rPr>'
          '<a:t>%s</a:t></a:r></a:p></p:txBody></p:sp>') % (next_id(x), m, H - m - cy, int(W / 2), cy, sz, color, escape(spec["text"]))
    files[master] = x.replace("</p:spTree>", sp + "</p:spTree>", 1).encode("utf-8")


# ---------------- 页面与文字 ----------------
def replace_text(x, pairs, hits):
    def para(m):
        p = m.group(0)
        runs = list(ooxml.RUN.finditer(p))
        if not runs:
            return p
        joined = "".join(unescape(r.group(2)) for r in runs)
        new = joined
        for old, nv in pairs:
            if old in new:
                hits[old] = hits.get(old, 0) + 1
                new = new.replace(old, nv)
        if new == joined:
            return p
        out, last = [], 0
        for i, r in enumerate(runs):
            out.append(p[last:r.start()])
            open_tag = r.group(1)
            if i == 0 and new != new.strip() and "xml:space" not in open_tag:
                open_tag = open_tag[:-1] + ' xml:space="preserve">'
            out.append(open_tag + (escape(new) if i == 0 else "") + r.group(3))
            last = r.end()
        out.append(p[last:])
        return "".join(out)
    return ooxml.PARA.sub(para, x)


def select_pages(files, keep, warn):
    order = ooxml.slides(files)
    n = len(order)
    if len(set(keep)) != len(keep) or any(k < 1 or k > n for k in keep):
        sys.exit("pages 只能写 1-%d 之间、不重复的页码" % n)
    pres = ooxml.xml(files, "ppt/presentation.xml")
    tags = re.findall(r"<p:sldId\b[^>]*/>", pres)
    new = "".join(tags[k - 1] for k in keep)
    pres = re.sub(r"(<p:sldIdLst>).*?(</p:sldIdLst>)", lambda m: m.group(1) + new + m.group(2), pres, flags=re.S)
    keep_ids = {ooxml.attr(tags[k - 1], "id") for k in keep}
    pres = re.sub(r'<p14:sldId\s+id="(\d+)"\s*/>', lambda m: m.group(0) if m.group(1) in keep_ids else "", pres)
    if "<p:custShowLst>" in pres:
        warn.append("文件里有自定义放映，删页后请在 PowerPoint 里检查")
    files["ppt/presentation.xml"] = pres.encode("utf-8")
    rels = files["ppt/_rels/presentation.xml.rels"].decode("utf-8")
    ct = files["[Content_Types].xml"].decode("utf-8")
    for i, part, rid in order:
        if i in keep:
            continue
        rels = re.sub(r"<Relationship\b[^>]*/>", lambda m, rid=rid: "" if ooxml.attr(m.group(0), "Id") == rid else m.group(0), rels)
        drop = [part, ooxml.rels_path(part)]
        for tgt, typ in ooxml.rels(files, part).values():
            if typ in ("notesSlide", "comments"):
                drop += [tgt, ooxml.rels_path(tgt)]
        for p in drop:
            files.pop(p, None)
            ct = re.sub(r'<Override\s+PartName="/%s"[^>]*/>' % re.escape(p), "", ct)
    files["ppt/_rels/presentation.xml.rels"] = rels.encode("utf-8")
    files["[Content_Types].xml"] = ct.encode("utf-8")


# ---------------- 主流程 ----------------
def restyle(src, plan, out, base_dir):
    infos, files = ooxml.read(src)
    P = load_palettes()
    target = target_colors(plan, P)
    log = {"source": src, "output": out, "added": [], "warnings": [], "fonts_replaced": {}, "text_hits": {}}
    warn = log["warnings"]
    slide_by_page = {i: part for i, part, _ in ooxml.slides(files)}

    # 文字（按原页码，在删页之前做）
    for pg, spec in (plan.get("slides") or {}).items():
        part = slide_by_page.get(int(pg))
        pairs = list((spec.get("replace_text") or {}).items())
        if not part or not pairs:
            continue
        files[part] = replace_text(ooxml.xml(files, part), pairs, log["text_hits"]).encode("utf-8")
        for old, _ in pairs:
            if old not in log["text_hits"]:
                warn.append("第 %s 页没找到要替换的文字：%s" % (pg, old))

    # 颜色、字体
    cmap = build_cmap(files, plan, target, log)
    fonts = plan.get("fonts") or {}
    body = fonts.get("body") or {}
    font_map = plan.get("font_map") or {}
    for n in list(ooxml.color_parts(files, include_theme=True)):
        try:
            x = files[n].decode("utf-8")
        except UnicodeDecodeError:
            warn.append("跳过无法读取的部件 %s" % n)
            continue
        y = recolor(x, cmap) if cmap else x
        if "/theme/" in n:
            if plan.get("theme_colors", True) and target:
                for slot, role in THEME_SLOTS.items():
                    if role in target:
                        y = set_scheme(y, slot, target[role])
            for slot, v in (plan.get("theme") or {}).items():
                y = set_scheme(y, slot, norm(v))
            if fonts:
                y = theme_fonts(y, fonts)
        elif font_map or plan.get("force_fonts"):
            y = explicit_fonts(y, font_map, plan.get("force_fonts"), body, log["fonts_replaced"])
        if y != x:
            files[n] = y.encode("utf-8")

    # 母版
    ms = plan.get("master") or {}
    size = ooxml.slide_size(files)
    if ms:
        bgc = color_value(ms.get("background"), target)
        if ms.get("background") and not bgc:
            sys.exit("master.background 只能写色系角色名或 #RRGGBB")
        for m in ooxml.masters(files):
            if bgc:
                files[m] = set_bg(ooxml.xml(files, m), bgc).encode("utf-8")
            if ms.get("logo"):
                add_logo(files, m, ms["logo"], size, base_dir, log, warn)
            if ms.get("footer"):
                add_footer(files, m, ms["footer"], size, target)
        scope = ms.get("apply_background_to") or []
        if bgc and scope:
            for n in list(files):
                if (("layouts" in scope and n.startswith("ppt/slideLayouts/")) or ("slides" in scope and n.startswith("ppt/slides/"))) \
                        and n.endswith(".xml") and "/_rels/" not in n:
                    x = ooxml.xml(files, n)
                    y = drop_solid_bg(x)
                    if y != x:
                        files[n] = y.encode("utf-8")
                        log.setdefault("background_removed", []).append(n)
            warn.append("已去掉 %d 个版式 / 页面自己的纯色背景：深色背景上的白字可能看不清，请逐页检查"
                        % len(log.get("background_removed", [])))

    # 页面
    if plan.get("pages"):
        select_pages(files, [int(k) for k in plan["pages"]], warn)

    info = inspect_pptx.analyze(files)
    warn += [w for w in info["warnings"]]
    ooxml.write(out, infos, files)
    return log


def main():
    ap = argparse.ArgumentParser(description="已有 PPT 换风格（不提取、不重画）")
    ap.add_argument("pptx")
    ap.add_argument("plan")
    ap.add_argument("-o", "--output", required=True)
    a = ap.parse_args()
    if os.path.abspath(a.pptx) == os.path.abspath(a.output):
        sys.exit("输出不能覆盖原文件：原文件要留着做核对")
    with open(a.plan, encoding="utf-8") as f:
        plan = json.load(f)
    log = restyle(a.pptx, plan, a.output, os.path.dirname(os.path.abspath(a.plan)))
    log_path = os.path.splitext(a.output)[0] + "_换风格记录.json"
    with open(log_path, "w", encoding="utf-8") as f:
        json.dump(log, f, ensure_ascii=False, indent=2)
    print("已生成：%s" % a.output)
    print("  颜色替换 %d 种（原主色 #%s）；保持不变的有彩色 %d 种：%s" % (
        len(log["color_map"]), log.get("brand") or "—", len(log["kept_colors"]), "、".join("#" + c for c in log["kept_colors"][:8])))
    if log["fonts_replaced"]:
        print("  字体替换：" + "、".join("%s×%d" % kv for kv in log["fonts_replaced"].items()))
    for w in log["warnings"]:
        print("  注意：" + w)
    print("记录：%s" % log_path)
    print("下一步必做：python verify_pptx.py %s %s --plan %s" % (a.pptx, a.output, a.plan))


if __name__ == "__main__":
    main()
