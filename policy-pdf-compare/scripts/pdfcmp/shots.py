# 截图：位置在对比时就已确定（词下标 → 页码 + 坐标），这里只负责画框、裁图，不再“回 PDF 搜文字”
from collections import defaultdict
from common import fitz

ZOOM = 2.0
MIN_H, MAX_H = 230, 620     # 截图高度（pt）：至少 230，最多 620
PAD = 50
MANY = 12                   # 一页上超过 12 个框（整节新增等）就合成一个大框
RED = (0.85, 0, 0)


def _runs(doc, rngs, side, target=None):
    """每个改动 → 每一行上连续改动的词合成一个框；空的一边 → 插入点（竖虚线）。"""
    W = doc["W"]
    boxes, ins = defaultdict(list), defaultdict(list)
    for p in rngs:
        a, b = (p[0], p[1]) if side == 0 else (p[2], p[3])
        if a < b:
            run = None
            for k in range(a, b):
                w = W[k]
                if run and run[0] == w[7]:
                    run[2:] = [min(run[2], w[1]), min(run[3], w[2]), max(run[4], w[3]), max(run[5], w[4])]
                else:
                    if run:
                        boxes[run[1]].append(run[2:])
                    run = [w[7], w[0], w[1], w[2], w[3], w[4]]
            if run:
                boxes[run[1]].append(run[2:])
        elif W:
            # 插入点：前一个词之后。前后两个词不在同一页（插在页与页之间）时，选和另一边改动同一页的那一个
            prev = W[a - 1] if 0 < a <= len(W) else None
            nxt = W[a] if a < len(W) else None
            use_next = nxt is not None and (prev is None or (prev[0] != nxt[0] and target is not None and nxt[0] == target))
            if use_next:
                ins[nxt[0]].append((nxt[1] - 1.5, nxt[2], nxt[4]))
            else:
                ins[prev[0]].append((prev[3] + 1.5, prev[2], prev[4]))
    return boxes, ins


def _clip(pg, rects):
    pr = pg.rect
    y0 = min(r[1] for r in rects) - PAD
    y1 = max(r[3] for r in rects) + PAD
    if y1 - y0 < MIN_H:
        d = (MIN_H - (y1 - y0)) / 2; y0 -= d; y1 += d
    if y1 - y0 > MAX_H:
        y1 = y0 + MAX_H
    if y0 < 0:
        y1 -= y0; y0 = 0
    if y1 > pr.height:
        y0 = max(0, y0 - (y1 - pr.height)); y1 = pr.height
    return fitz.Rect(12, y0, pr.width - 12, y1)


def _pix(pg, clip, boxes, ins, zoom=ZOOM):
    """画框 → 渲染 → 去掉框（不改原 PDF）。返回 Pixmap。"""
    ann = []
    try:
        for r in boxes:
            a = pg.add_rect_annot(fitz.Rect(r) + (-1.5, -1.5, 1.5, 1.5))
            a.set_colors(stroke=RED); a.set_border(width=1.3); a.update(); ann.append(a)
        for x, y0, y1 in ins:
            a = pg.add_line_annot(fitz.Point(x, y0 - 2), fitz.Point(x, y1 + 2))
            a.set_colors(stroke=RED); a.set_border(width=1.8, dashes=[2, 2]); a.update(); ann.append(a)
            b = pg.add_rect_annot(fitz.Rect(x - 4, y0 - 4, x + 4, y1 + 4))
            b.set_colors(stroke=RED); b.set_border(width=0.8, dashes=[1, 2]); b.update(); ann.append(b)
        return pg.get_pixmap(matrix=fitz.Matrix(zoom, zoom), clip=clip, annots=True, alpha=False)
    finally:
        for a in ann:
            pg.delete_annot(a)


def _render(pg, clip, boxes, ins, png, zoom=ZOOM):
    _pix(pg, clip, boxes, ins, zoom).save(str(png))


def _stack(pixes, png):
    """跨页的改动：两页的截图上下拼成一张，中间留一条灰线，旧版和新版都能看到完整的一处改动。"""
    w = max(p.width for p in pixes)
    gap = 6
    h = sum(p.height for p in pixes) + gap * (len(pixes) - 1)
    out = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, w, h), False)
    out.clear_with(200)
    y = 0
    for p in pixes:
        if p.colorspace.n != 3:
            p = fitz.Pixmap(fitz.csRGB, p)
        p.set_origin(0, y)
        out.copy(p, p.irect)
        y += p.height + gap
    out.save(str(png))


FULL_ZOOM = 1.6       # 整页截图（Word 用）：A4 一页约 950×1350 像素，放进 Word 后字清楚


def _fullname(png, k=""):
    return png.with_name(png.stem + "_full" + k + ".png")


def _side(doc, occ, side, png):
    other = occ["pages_new" if side == 0 else "pages_old"]
    boxes, ins = _runs(doc, occ["rng"], side, target=(other[0] - 1) if other else None)
    pages = sorted(set(boxes) | set(ins))
    if not pages:
        return dict(png=None, page=None, note="这一边没有对应的文字")
    pixes, fulls = [], []
    for k, p in enumerate(pages[:2]):    # 跨页时截前两页：局部图上下拼成一张；整页图各一张
        bx = boxes.get(p, [])
        if len(bx) > MANY:
            bx = [[min(r[0] for r in bx), min(r[1] for r in bx), max(r[2] for r in bx), max(r[3] for r in bx)]]
        pts = [[x - 4, y0, x + 4, y1] for x, y0, y1 in ins.get(p, [])]
        pg = doc["pdf"][p]
        pixes.append(_pix(pg, _clip(pg, bx + pts), bx, ins.get(p, [])))
        f = _fullname(png, "" if k == 0 else "2")
        _pix(pg, pg.rect, bx, ins.get(p, []), zoom=FULL_ZOOM).save(str(f))
        fulls.append(dict(png=f.name, page=p + 1))
    if len(pixes) == 1:
        pixes[0].save(str(png))
    else:
        _stack(pixes, png)
    note = ""
    if ins.get(pages[0]) and not boxes.get(pages[0]):
        note = "虚线处是插入位置（这一边没有这段文字）"
    if len(pages) > 1:
        note = (note + "；" if note else "") + "跨页：第 " + str(pages[0] + 1) + " 页接第 " + str(pages[1] + 1) + " 页" \
               + ("（后面还有第 " + "、".join(str(x + 1) for x in pages[2:4]) + " 页）" if len(pages) > 2 else "")
    return dict(png=png.name, page=pages[0] + 1, note=note, full=fulls)


def _margin_side(doc, p, r, other_r, png, missing):
    if p is None or p >= len(doc["pdf"]):
        return dict(png=None, page=None, note=missing)
    pg = doc["pdf"][p]
    rr = r or other_r
    clip = _clip(pg, [rr])
    _render(pg, clip, [r] if r else [], [], png)
    f = _fullname(png)
    _pix(pg, pg.rect, [r] if r else [], [], zoom=FULL_ZOOM).save(str(f))
    return dict(png=png.name, page=p + 1, note="" if r else missing, full=[dict(png=f.name, page=p + 1)])


def _scan_side(doc, p, box, png, missing):
    if p is None:
        return dict(png=None, page=None, note=missing)
    pg = doc["pdf"][p]
    f = _fullname(png)
    _pix(pg, pg.rect, [box] if box else [], [], zoom=FULL_ZOOM).save(str(f))
    full = [dict(png=f.name, page=p + 1)]
    if box:
        _render(pg, _clip(pg, [box]), [box], [], png)
        return dict(png=png.name, page=p + 1, note="扫描页，框出的是像素不同的区域，需要人工看", full=full)
    _render(pg, pg.rect, [], [], png, zoom=1.2)
    return dict(png=png.name, page=p + 1, note="扫描页整页", full=full)


def _full(doc, p, png, note):
    """整页截图（整页新增 / 删除、人工添加的截图用）。"""
    if p is None or p >= len(doc["pdf"]):
        return dict(png=None, page=None, note=note)
    pg = doc["pdf"][p]
    _pix(pg, pg.rect, [], [], zoom=FULL_ZOOM).save(str(png))
    return dict(png=png.name, page=p + 1, note=note, full=[dict(png=png.name, page=p + 1)])


def _blocks_shots(g, o, do, dn, shot_dir):
    add = g["kind"] == "pages_add"
    out = []
    for k, (p, q) in enumerate(o["pairs"][:2]):
        if add:
            no = "旧版第 %d 页（新增的页插在这一页前面）" % (p + 1) if k == 0 else "旧版第 %d 页" % (p + 1)
            nn = "新版：新增从这一页开始" if k == 0 else "新版：从这一页起和旧版重新一致"
        else:
            no = "旧版：删除从这一页开始" if k == 0 else "旧版：从这一页起和新版重新一致"
            nn = "新版第 %d 页（删掉的页原来在这一页前面）" % (q + 1) if k == 0 else "新版第 %d 页" % (q + 1)
        suf = "" if k == 0 else "2"
        out.append(dict(old=_full(do, p, shot_dir / (g["id"] + "_old" + suf + ".png"), no),
                        new=_full(dn, q, shot_dir / (g["id"] + "_new" + suf + ".png"), nn)))
    return out


def shoot(diffs, docs, shot_dir):
    """docs：{case: (do, dn)}。每个要交付的 Difference 截第一处出现的位置（两边）。"""
    shot_dir.mkdir(parents=True, exist_ok=True)
    st = dict(ok=0, one_side=0, none=0)
    for g in diffs:
        o = g["occ"][0]
        do, dn = docs[o["case"]]
        po, pn = shot_dir / (g["id"] + "_old.png"), shot_dir / (g["id"] + "_new.png")
        try:
            if g["kind"] == "margin":
                so = _margin_side(do, o["p"], o["ro"], o["rn"], po, "旧版这一页没有这一行")
                sn = _margin_side(dn, o["q"], o["rn"], o["ro"], pn, "新版这一页没有这一行")
            elif g["kind"] in ("pages_add", "pages_del"):
                sh = _blocks_shots(g, o, do, dn, shot_dir)
                so, sn = sh[0]["old"], sh[0]["new"]
                if len(sh) > 1:
                    o["shot2"] = sh[1]
            elif g["kind"] == "scan":
                so = _scan_side(do, o["p"], o["box"], po, "旧版没有这一页")
                sn = _scan_side(dn, o["q"], o["box"], pn, "新版没有这一页")
            else:
                so, sn = _side(do, o, 0, po), _side(dn, o, 1, pn)
        except Exception as e:
            so = sn = dict(png=None, page=None, note="截图失败：" + type(e).__name__)
        o["shot"] = dict(old=so, new=sn)
        n = (so["png"] is not None) + (sn["png"] is not None)
        st["ok" if n == 2 else "one_side" if n == 1 else "none"] += 1
    return st


def attach(po, pn, page_old, page_new, shot_dir, stem):
    """审核页里人工添加的一组整页截图（例如扫描页上的版本号说明）。page_* 从 1 开始，可以只给一边。"""
    shot_dir.mkdir(parents=True, exist_ok=True)
    out = {}
    for side, path, page in (("old", po, page_old), ("new", pn, page_new)):
        if not page:
            out[side] = dict(png=None, page=None, note="这一边没有添加")
            continue
        d = fitz.open(str(path))
        try:
            if not 1 <= page <= len(d):
                out[side] = dict(png=None, page=None, note=f"没有第 {page} 页（共 {len(d)} 页）")
                continue
            out[side] = _full(dict(pdf=d), page - 1, shot_dir / f"{stem}_{side}.png", "人工添加的整页截图")
        finally:
            d.close()
    return out
