# -*- coding: utf-8 -*-
"""
把 Office 模板文件（设计师在 PowerPoint / Word / Excel 里做好的 .pptx / .docx / .xlsx）填成成品。

只做五件事，不做任何排版：
  1. 文字：把 {{槽位}} 换成内容（槽位被 Office 拆成多段时也能识别）
  2. 色系：把模板里“作者色系”的每个颜色按角色换成目标色系（palettes.json）
  3. 页面：PPT 按 --pages 选页、调顺序（删除不用的页）
  4. 图片：按文件名替换 Logo 等图片
  5. 图表：按顺序替换原生图表的类别和数值（图表样式不变）
排版、字号、留白都由模板文件本身决定。新增模板 = 新增一个文件，不需要改本脚本。

用法：
  python fill_office.py --template ../templates/ppt/business_review --selection selection.json -o 成品.pptx
  python fill_office.py --file 任意模板.pptx --authored fwd_orange --selection selection.json -o 成品.pptx

selection.json（前端把用户的选择存成这个格式交给后端）：
{
  "template": "ppt.business_review",
  "palette": "teal",                       // 可选，默认用模板的 default_palette
  "pages": [1, 3, 4, 7, 8],                // 可选，仅 PPT：保留哪些页、按什么顺序（原页码）
  "values": {"brand": "FWD 富卫"},          // 所有页共用的内容
  "page_values": {"3": {"title": "..."}},  // 某一页（原页码）专用的内容，优先于 values
  "images": {"image1.png": "logo.png"},     // 模板 media 里的文件名 → 新图片路径
  "charts": {"chart1.xml": {"categories": ["1月", "2月"], "series": [[12, 15]]}}
}
只用 Python 标准库。
"""
import argparse
import json
import os
import re
import sys
import zipfile
from xml.sax.saxutils import escape, unescape

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOKEN = re.compile(r"\{\{([A-Za-z0-9_.]+)\}\}")
COLOR_ATTR = re.compile(r'((?:val|fill|color|rgb)=")(FF)?([0-9A-Fa-f]{6})(")')

# 每种文件的“段落”和“文字段”写法；段落只取最内层（Word 文本框里还有段落）
FORMATS = {
    ".pptx": (r"<a:p(?:\s[^>]*)?>(?:(?!<a:p[\s>]).)*?</a:p>", r"(<a:t(?:\s[^>]*)?>)(.*?)(</a:t>)"),
    ".docx": (r"<w:p(?:\s[^>]*)?>(?:(?!<w:p[\s>]).)*?</w:p>", r"(<w:t(?:\s[^>]*)?>)(.*?)(</w:t>)"),
    ".xlsx": (r"<si>.*?</si>|<is>.*?</is>", r"(<t(?:\s[^>]*)?>)(.*?)(</t>)"),
}
CHART_TEXT = r"(<c:v>)(.*?)(</c:v>)"


class Log:
    def __init__(self):
        self.warn, self.missing, self.filled = [], set(), 0


def color_map(palettes, authored, target):
    src, dst = palettes["palettes"][authored], palettes["palettes"][target]
    m = {}
    for role in palettes["roles"]:
        a, b = src[role].lstrip("#").upper(), dst[role].lstrip("#").upper()
        if a not in m:          # 两个角色同色时以先出现的为准
            m[a] = b
    return m


def recolor(xml, cmap):
    def rep(mo):
        new = cmap.get(mo.group(3).upper())
        return mo.group(0) if new is None else mo.group(1) + (mo.group(2) or "") + new + mo.group(4)
    return COLOR_ATTR.sub(rep, xml)


def _subst(text, values, log):
    def rep(mo):
        k = mo.group(1)
        if k in values and values[k] is not None:
            log.filled += 1
            return str(values[k])
        log.missing.add(k)
        return ""
    return TOKEN.sub(rep, text)


def fill_text(xml, para_pat, run_pat, values, log):
    run_re = re.compile(run_pat, re.S)

    def para(mo):
        p = mo.group(0)
        runs = list(run_re.finditer(p))
        if not runs:
            return p
        joined = "".join(unescape(r.group(2)) for r in runs)
        if "{{" not in joined:
            return p
        new = _subst(joined, values, log)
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
    return re.sub(para_pat, para, xml, flags=re.S)


def fill_chart(xml, spec, name, log):
    """按 <c:ser> 顺序替换类别（c:cat）与数值（c:val）的缓存值。"""
    cats, series = spec.get("categories") or [], spec.get("series") or []
    sers = list(re.finditer(r"<c:ser>.*?</c:ser>", xml, re.S))
    if len(series) > len(sers):
        log.warn.append("%s：给了 %d 组数据，图表只有 %d 个系列，多出的忽略" % (name, len(series), len(sers)))

    def repl_pts(block, vals, label):
        pts = list(re.finditer(r'(<c:pt idx="(\d+)">\s*<c:v>)(.*?)(</c:v>)', block, re.S))
        if vals and len(vals) != len(pts):
            log.warn.append("%s：%s 有 %d 个点，给了 %d 个（只替换能对上的，模板里先放好点数）" % (name, label, len(pts), len(vals)))
        out, last = [], 0
        for mo in pts:
            i = int(mo.group(2))
            out.append(block[last:mo.start()])
            v = escape(str(vals[i])) if i < len(vals) else mo.group(3)
            out.append(mo.group(1) + v + mo.group(4))
            last = mo.end()
        out.append(block[last:])
        return "".join(out)

    out, last = [], 0
    for si, s in enumerate(sers):
        block = s.group(0)
        if cats:
            block = re.sub(r"<c:cat>.*?</c:cat>", lambda m: repl_pts(m.group(0), cats, "类别"), block, flags=re.S)
        if si < len(series):
            block = re.sub(r"<c:val>.*?</c:val>", lambda m: repl_pts(m.group(0), series[si], "数值"), block, flags=re.S)
        out.append(xml[last:s.start()])
        out.append(block)
        last = s.end()
    out.append(xml[last:])
    log.warn.append("%s：已更新图表显示的数据；在 PowerPoint / Excel 里“编辑数据”时看到的仍是模板原数据" % name)
    return "".join(out)


def slide_order(files):
    """返回 [(原页码, 幻灯片部件路径, r:id)]。"""
    pres = files["ppt/presentation.xml"].decode("utf-8")
    rels = files["ppt/_rels/presentation.xml.rels"].decode("utf-8")
    target = {m.group(1): m.group(2) for m in re.finditer(r'<Relationship[^>]*Id="([^"]+)"[^>]*Target="([^"]+)"', rels)}
    target.update({m.group(2): m.group(1) for m in re.finditer(r'<Relationship[^>]*Target="([^"]+)"[^>]*Id="([^"]+)"', rels)})
    out = []
    for i, m in enumerate(re.finditer(r'<p:sldId [^>]*r:id="([^"]+)"[^>]*/>', pres), 1):
        t = target.get(m.group(1), "")
        out.append((i, "ppt/" + t.lstrip("/").replace("ppt/", "", 1) if t else "", m.group(1)))
    return out


def select_slides(files, keep, log):
    order = slide_order(files)
    n = len(order)
    if len(set(keep)) != len(keep) or any(k < 1 or k > n for k in keep):
        sys.exit("--pages 只能写 1-%d 之间、不重复的页码" % n)
    pres = files["ppt/presentation.xml"].decode("utf-8")
    ids = {i: m.group(0) for i, m in enumerate(re.finditer(r'<p:sldId [^>]*/>', pres), 1)}
    lst = "".join(ids[k] for k in keep)
    pres = re.sub(r"(<p:sldIdLst>).*?(</p:sldIdLst>)", lambda m: m.group(1) + lst + m.group(2), pres, flags=re.S)
    files["ppt/presentation.xml"] = pres.encode("utf-8")
    drop = [o for o in order if o[0] not in keep]
    rels = files["ppt/_rels/presentation.xml.rels"].decode("utf-8")
    ct = files["[Content_Types].xml"].decode("utf-8")
    for _, part, rid in drop:
        rels = re.sub(r'<Relationship[^>]*Id="%s"[^>]*/>' % re.escape(rid), "", rels)
        parts = [part]
        rel_path = "%s/_rels/%s.rels" % tuple(part.rsplit("/", 1))
        if rel_path in files:
            for t in re.findall(r'Target="\.\./notesSlides/([^"]+)"', files[rel_path].decode("utf-8")):
                parts.append("ppt/notesSlides/" + t)
            parts.append(rel_path)
        for p in parts:
            if p.endswith(".xml") and "/notesSlides/" in p:
                nr = "%s/_rels/%s.rels" % tuple(p.rsplit("/", 1))
                files.pop(nr, None)
            files.pop(p, None)
            ct = re.sub(r'<Override PartName="/%s"[^>]*/>' % re.escape(p), "", ct)
    files["ppt/_rels/presentation.xml.rels"] = rels.encode("utf-8")
    files["[Content_Types].xml"] = ct.encode("utf-8")
    log.warn.append("已保留 %d / %d 页" % (len(keep), n))
    return {o[1]: o[0] for o in order if o[0] in keep}


def compliance(texts):
    for d in (os.environ.get("TAP_CONFIG_HOME"), os.path.join(ROOT, "..", "tap-config")):
        if d and os.path.isfile(os.path.join(d, "tapcheck.py")):
            sys.path.insert(0, d)
            try:
                import tapcheck
                return tapcheck.banned_hits("\n".join(texts))
            except Exception as e:      # 配置不全时不阻断出文件
                return [("检查未完成", "", str(e), "")]
    return []


def main():
    ap = argparse.ArgumentParser(description="填充 Office 模板文件")
    ap.add_argument("--template", help="模板文件夹（含 manifest.json 和模板文件）")
    ap.add_argument("--file", help="直接指定模板文件（不用 manifest 时）")
    ap.add_argument("--authored", help="模板文件是用哪个色系做的（--file 时必填）")
    ap.add_argument("--selection", required=True)
    ap.add_argument("-o", "--output", required=True)
    a = ap.parse_args()

    palettes = json.load(open(os.path.join(ROOT, "palettes.json"), encoding="utf-8"))
    sel = json.load(open(a.selection, encoding="utf-8"))
    man = {}
    if a.template:
        man = json.load(open(os.path.join(a.template, "manifest.json"), encoding="utf-8"))
        if not man.get("file"):
            sys.exit("模板 %s 还没有 Office 文件（manifest 的 file 为空）。请先按 docs/authoring.md 制作，或暂用原渲染引擎出文件" % man.get("id"))
        path = os.path.join(a.template, man["file"])
    else:
        path = a.file or sys.exit("--template 和 --file 至少给一个")
    ext = os.path.splitext(path)[1].lower()
    if ext not in FORMATS:
        sys.exit("只支持 .pptx / .docx / .xlsx（模板 .potx / .dotx / .xltx 请先另存为普通文件）")
    authored = a.authored or man.get("authored_palette") or sys.exit("缺 --authored")
    target = sel.get("palette") or man.get("default_palette") or authored
    for p in (authored, target):
        if p not in palettes["palettes"]:
            sys.exit("没有这个色系：%s" % p)

    log = Log()
    with zipfile.ZipFile(path) as z:
        infos = z.infolist()
        files = {i.filename: z.read(i.filename) for i in infos}

    page_of = {}
    if ext == ".pptx":
        if sel.get("pages"):
            page_of = select_slides(files, [int(x) for x in sel["pages"]], log)
        else:
            page_of = {part: i for i, part, _ in slide_order(files)}

    cmap = color_map(palettes, authored, target) if authored != target else {}
    para_pat, run_pat = FORMATS[ext]
    base_vals = dict(sel.get("values") or {})
    page_vals = sel.get("page_values") or {}
    charts = sel.get("charts") or {}
    texts = []
    for name in list(files):
        if not name.endswith(".xml") or "/_rels/" in name or name == "[Content_Types].xml":
            continue
        xml = files[name].decode("utf-8")
        orig = xml
        if cmap:
            xml = recolor(xml, cmap)
        vals = base_vals
        if name in page_of:
            vals = dict(base_vals)
            vals.update(page_vals.get(str(page_of[name])) or {})
        if "{{" in xml:
            xml = fill_text(xml, para_pat, run_pat, vals, log)
            if ext != ".pptx":          # Word / Excel 里的图表标题、形状文字也是 a:p
                xml = fill_text(xml, FORMATS[".pptx"][0], FORMATS[".pptx"][1], vals, log)
            if "/charts/" in name:      # 图表里的系列名、类别名：逐个 <c:v> 替换
                xml = re.sub(CHART_TEXT, lambda m: m.group(1) + escape(_subst(unescape(m.group(2)), vals, log)) + m.group(3), xml, flags=re.S)
        base = os.path.basename(name)
        if "/charts/" in name and base in charts:
            xml = fill_chart(xml, charts[base], base, log)
        if "{{" in xml:
            left = sorted(set(re.findall(r"\{\{[^}]{0,40}\}?\}?", xml)))
            log.warn.append("%s 仍有未识别的占位：%s（多半是 {{ }} 里混进了格式，在模板里重新输入一次）" % (name, "、".join(left[:5])))
        texts += [unescape(t) for t in re.findall(r"<(?:a:t|w:t|t)(?:\s[^>]*)?>(.*?)</(?:a:t|w:t|t)>", xml, re.S)]
        if xml != orig:
            files[name] = xml.encode("utf-8")

    for media, new in (sel.get("images") or {}).items():
        hit = [n for n in files if "/media/" in n and os.path.basename(n) == media]
        if not hit:
            log.warn.append("模板里没有图片 %s" % media)
            continue
        if os.path.splitext(new)[1].lower() != os.path.splitext(media)[1].lower():
            log.warn.append("图片 %s 和替换图格式不同，建议换成同格式（%s）" % (media, os.path.splitext(media)[1]))
        with open(new, "rb") as f:
            for h in hit:
                files[h] = f.read()

    os.makedirs(os.path.dirname(os.path.abspath(a.output)), exist_ok=True)
    with zipfile.ZipFile(a.output, "w", zipfile.ZIP_DEFLATED) as out:
        for i in infos:
            if i.filename in files:
                out.writestr(i, files[i.filename], compress_type=zipfile.ZIP_STORED if i.filename == "mimetype" else zipfile.ZIP_DEFLATED)

    print("已生成：%s（色系 %s → %s，填入 %d 处）" % (a.output, authored, target, log.filled))
    if log.missing:
        print("  未提供内容、已留空的槽位：" + "、".join(sorted(log.missing)))
    for w in log.warn:
        print("  提示：" + w)
    hits = compliance(texts)
    for cat, word, ctx, why in hits:
        print("  合规提示 [%s] %s：…%s…（%s）" % (cat, word, ctx, why))
    sys.exit(1 if hits else 0)


if __name__ == "__main__":
    main()
