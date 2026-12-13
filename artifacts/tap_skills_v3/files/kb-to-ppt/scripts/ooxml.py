# -*- coding: utf-8 -*-
"""
PPTX 底层读写（只用 Python 标准库）。

.pptx 是一个 zip 包，里面是 XML（版式、文字、颜色）和 media（图片、视频）。
“换风格”只改 XML 里的颜色 / 字体 / 背景属性，media、图表数据、流程图文字一个字节都不动，
这是“内容不丢”的根本保证；verify_pptx.py 再逐项核对一遍。
"""
import colorsys
import hashlib
import posixpath
import re
import zipfile
from xml.sax.saxutils import escape, unescape

REL = re.compile(r"<Relationship\b[^>]*/?>")
PARA = re.compile(r"<a:p(?:\s[^>]*)?>.*?</a:p>", re.S)
RUN = re.compile(r"(<a:t(?:\s[^>]*)?>)(.*?)(</a:t>)", re.S)
SRGB = re.compile(r'(<a:srgbClr\s+val=")([0-9A-Fa-f]{6})(")')
SP = re.compile(r"<p:sp(?:\s[^>]*)?>.*?</p:sp>", re.S)
PIC = re.compile(r"<p:pic(?:\s[^>]*)?>.*?</p:pic>", re.S)
XFRM = re.compile(r'<a:off x="(-?\d+)" y="(-?\d+)"\s*/>\s*<a:ext cx="(\d+)" cy="(\d+)"\s*/>')
EMU = 914400


def attr(tag, name):
    m = re.search(r'(?:^|\s)%s="([^"]*)"' % re.escape(name), tag)
    return m.group(1) if m else None


def esc_attr(s):
    return escape(str(s), {'"': "&quot;"})


# ---------------- 读写 ----------------
def read(path):
    with zipfile.ZipFile(path) as z:
        infos = z.infolist()
        files = {i.filename: z.read(i.filename) for i in infos}
    return infos, files


def write(path, infos, files):
    """按原顺序写回；新增的部件追加在后面；已删除的部件不写。"""
    names = set()
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as out:
        for i in infos:
            if i.filename in files:
                out.writestr(i, files[i.filename])
                names.add(i.filename)
        for n, data in files.items():
            if n not in names:
                out.writestr(n, data)


def xml(files, part):
    return files[part].decode("utf-8")


# ---------------- 关系 ----------------
def rels_path(part):
    d, b = posixpath.split(part)
    return posixpath.join(d, "_rels", b + ".rels")


def resolve(part, target):
    if target.startswith("/"):
        return target[1:]
    return posixpath.normpath(posixpath.join(posixpath.dirname(part), target))


def rels(files, part):
    """{rId: (目标部件路径, 类型短名)}；外部链接保留原地址。"""
    p = rels_path(part)
    if p not in files:
        return {}
    out = {}
    for tag in REL.findall(files[p].decode("utf-8")):
        rid, tgt, typ = attr(tag, "Id"), attr(tag, "Target"), (attr(tag, "Type") or "")
        if rid and tgt:
            out[rid] = (tgt if attr(tag, "TargetMode") == "External" else resolve(part, tgt), typ.rsplit("/", 1)[-1])
    return out


def slides(files):
    """[(页码, 幻灯片部件, r:id)]，按放映顺序。"""
    pres = xml(files, "ppt/presentation.xml")
    r = rels(files, "ppt/presentation.xml")
    out = []
    for i, tag in enumerate(re.findall(r"<p:sldId\b[^>]*/>", pres), 1):
        rid = attr(tag, "r:id")
        out.append((i, r.get(rid, ("",))[0], rid))
    return out


def parts_of_type(files, part, typ):
    return [t for t, k in rels(files, part).values() if k == typ]


def masters(files):
    return parts_of_type(files, "ppt/presentation.xml", "slideMaster")


def slide_size(files):
    m = re.search(r"<p:sldSz\b[^>]*>", xml(files, "ppt/presentation.xml"))
    if m:
        cx, cy = attr(m.group(0), "cx"), attr(m.group(0), "cy")
        if cx and cy:
            return int(cx), int(cy)
    return 12192000, 6858000


# ---------------- 文字 ----------------
def paragraphs(x):
    return ["".join(unescape(r.group(2)) for r in RUN.finditer(p)) for p in PARA.findall(x)]


def texts(x):
    return [p for p in paragraphs(x) if p.strip()]


def sha(b):
    return hashlib.sha1(b).hexdigest()[:12]


# ---------------- 颜色 ----------------
def hls(h):
    r, g, b = (int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4))
    return colorsys.rgb_to_hls(r, g, b)          # (色相 0-1, 亮度 0-1, 饱和度 0-1)


def mix(h, other, t):
    a = [int(h[i:i + 2], 16) for i in (0, 2, 4)]
    b = [int(other[i:i + 2], 16) for i in (0, 2, 4)]
    return "".join("%02X" % round(x + (y - x) * t) for x, y in zip(a, b))


def derive(primary):
    """只给了一个主色时，推出同色系的深 / 浅色。"""
    p = primary.lstrip("#").upper()
    return {"primary": p, "primary_dark": mix(p, "000000", 0.30), "tint": mix(p, "FFFFFF", 0.78), "pale": mix(p, "FFFFFF", 0.93)}


def color_parts(files, include_theme=False):
    for n in files:
        if n.startswith("ppt/") and n.endswith(".xml") and "/media/" not in n:
            if "/theme/" in n and not include_theme:
                continue
            yield n


def count_colors(files):
    c = {}
    for n in color_parts(files):
        for m in SRGB.finditer(files[n].decode("utf-8", "ignore")):
            k = m.group(2).upper()
            c[k] = c.get(k, 0) + 1
    return c


def classify(counts, hue_window=30, min_sat=0.15):
    """
    找出原文件的“品牌主色”（用得最多的有彩色），把和它同色相（±hue_window 度）的颜色按亮度归到
    primary_dark / primary / tint / pale 四个角色；灰色、黑白、以及色相不同的颜色（多为红 / 绿提示色、
    第二品牌色）一律保持不变。这是“建议”，模型可以用 color_map 改。
    返回 (主色, {颜色: 角色或 None})
    """
    sat = {c: n for c, n in counts.items() if hls(c)[2] >= min_sat}
    if not sat:
        return None, {c: None for c in counts}
    cand = {c: n for c, n in sat.items() if 0.15 < hls(c)[1] < 0.85} or sat
    brand = max(cand, key=cand.get)
    bh = hls(brand)[0] * 360
    roles = {}
    for c in counts:
        h, l, s = hls(c)
        d = abs(h * 360 - bh)
        d = min(d, 360 - d)
        if s < min_sat or d > hue_window:
            roles[c] = None
        else:
            roles[c] = "primary_dark" if l < 0.35 else "primary" if l < 0.62 else "tint" if l < 0.86 else "pale"
    return brand, roles
