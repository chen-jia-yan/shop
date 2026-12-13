# 截图：只给 AI 复核后最终要交付的 Difference 截图、画框（不再给所有差异截图）。
# 位置在对比时就已确定（词下标 → 页码 + 坐标）；截图时按 case 重新读那几份 PDF（有缓存，很快），
# 并用词指纹确认和对比时读到的完全一样，这里只负责画框、裁图，不再“回 PDF 搜文字”。
import time, pathlib
from collections import defaultdict
from common import fitz, log

ZOOM = 2.0
MIN_H = 380                 # 截图高度（pt）至少 380：上下文看得全
PAD = 60                    # 改动所在整段的上下再多留 60pt
MAX_PAGES = 3               # 跨页的改动：最多 3 页上下拼成一张
MANY = 12                   # 一页上超过 12 个框（整节新增等）就合成一个大框
RED = (0.85, 0, 0)


def _runs(doc, rngs, side, target=None):
    """每个改动 → 每一行上连续改动的词合成一个框；空的一边 → 插入点（竖虚线）。
    同时记下每页涉及的行号，用来把整段都截进来。"""
    W = doc["W"]
    boxes, ins, lines = defaultdict(list), defaultdict(list), defaultdict(set)
    for p in rngs:
        a, b = (p[0], p[1]) if side == 0 else (p[2], p[3])
        if a < b:
            run = None
            for k in range(a, b):
                w = W[k]
                lines[w[0]].add(w[7])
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
                ins[nxt[0]].append((nxt[1] - 1.5, nxt[2], nxt[4])); lines[nxt[0]].add(nxt[7])
            else:
                ins[prev[0]].append((prev[3] + 1.5, prev[2], prev[4])); lines[prev[0]].add(prev[7])
    return boxes, ins, lines


def _para_rect(doc, page, line_ids):
    """改动所在的整段（同一个版面块）在这一页上的范围。"""
    L = doc["L"]
    gs = {L[i]["g"] for i in line_ids}
    rs = [l["r"] for l in L if l["p"] == page and l["g"] in gs]
    if not rs:
        return None
    return [min(r[0] for r in rs), min(r[1] for r in rs), max(r[2] for r in rs), max(r[3] for r in rs)]


def _clip(pg, rects):
    """截取范围：包住所有框（和整段），上下留白，至少 MIN_H 高；不截断，超过一页就截整页。左右始终是整页宽。"""
    pr = pg.rect
    y0 = min(r[1] for r in rects) - PAD
    y1 = max(r[3] for r in rects) + PAD
    if y1 - y0 < MIN_H:
        d = (MIN_H - (y1 - y0)) / 2; y0 -= d; y1 += d
    if y0 < 0:
        y1 -= y0; y0 = 0
    if y1 > pr.height:
        y0 = max(0, y0 - (y1 - pr.height)); y1 = pr.height
    return fitz.Rect(8, y0, pr.width - 8, y1)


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
    """跨页的改动：几页的截图上下拼成一张，中间留一条灰线，旧版和新版都能看到完整的一处改动。"""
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


def _side(doc, occ, side, png):
    other = occ["pages_new" if side == 0 else "pages_old"]
    boxes, ins, lines = _runs(doc, occ["rng"], side, target=(other[0] - 1) if other else None)
    pages = sorted(set(boxes) | set(ins))
    if not pages:
        return dict(png=None, page=None, note="这一边没有对应的文字"), "一边没有截图"
    pixes, risk = [], []
    for p in pages[:MAX_PAGES]:
        bx = boxes.get(p, [])
        if len(bx) > MANY:
            bx = [[min(r[0] for r in bx), min(r[1] for r in bx), max(r[2] for r in bx), max(r[3] for r in bx)]]
            risk.append("框太多，合成了一个大框")
        pts = [[x - 4, y0, x + 4, y1] for x, y0, y1 in ins.get(p, [])]
        para = _para_rect(doc, p, lines.get(p, ()))
        pg = doc["pdf"][p]
        pixes.append(_pix(pg, _clip(pg, bx + pts + ([para] if para else [])), bx, ins.get(p, [])))
    if len(pixes) == 1:
        pixes[0].save(str(png))
    else:
        _stack(pixes, png)
    note = ""
    if ins.get(pages[0]) and not boxes.get(pages[0]):
        note = "虚线处是插入位置（这一边没有这段文字）"
    if len(pages) > 1:
        note = (note + "；" if note else "") + "跨页：从上到下依次是第 " + "、".join(str(x + 1) for x in pages[:MAX_PAGES]) + " 页" \
               + ("（后面还有第 " + "、".join(str(x + 1) for x in pages[MAX_PAGES:MAX_PAGES + 3]) + " 页）" if len(pages) > MAX_PAGES else "")
        risk.append("跨页")
    return dict(png=png.name, page=pages[0] + 1, note=note), "；".join(dict.fromkeys(risk))


def _margin_side(doc, p, r, other_r, png, missing):
    if p is None or p >= len(doc["pdf"]):
        return dict(png=None, page=None, note=missing)
    pg = doc["pdf"][p]
    rr = r or other_r
    clip = _clip(pg, [rr])
    _render(pg, clip, [r] if r else [], [], png)
    return dict(png=png.name, page=p + 1, note="" if r else missing)


def _scan_side(doc, p, box, png, missing):
    if p is None:
        return dict(png=None, page=None, note=missing)
    pg = doc["pdf"][p]
    if box:
        _render(pg, _clip(pg, [box]), [box], [], png)
        return dict(png=png.name, page=p + 1, note="扫描页，框出的是像素不同的区域，需要人工看")
    _render(pg, pg.rect, [], [], png, zoom=1.4)
    return dict(png=png.name, page=p + 1, note="扫描页整页")


def _full(doc, p, png, note):
    """整页截图（整页新增 / 删除用）。"""
    if p is None or p >= len(doc["pdf"]):
        return dict(png=None, page=None, note=note)
    pg = doc["pdf"][p]
    _pix(pg, pg.rect, [], [], zoom=1.6).save(str(png))
    return dict(png=png.name, page=p + 1, note=note)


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


def shoot_one(g, do, dn, shot_dir):
    """给一个 Difference 截第一处出现的位置（两边）。返回风险说明（空 = 没有风险，不需要 AI 看图）。"""
    o = g["occ"][0]
    po, pn = shot_dir / (g["id"] + "_old.png"), shot_dir / (g["id"] + "_new.png")
    risk = []
    try:
        if g["kind"] == "margin":
            so = _margin_side(do, o["p"], o["ro"], o["rn"], po, "旧版这一页没有这一行")
            sn = _margin_side(dn, o["q"], o["rn"], o["ro"], pn, "新版这一页没有这一行")
            if o.get("sub") == "chg" and not (so["png"] and sn["png"]):
                risk.append("一边没有截图")
        elif g["kind"] in ("pages_add", "pages_del"):
            sh = _blocks_shots(g, o, do, dn, shot_dir)
            so, sn = sh[0]["old"], sh[0]["new"]
            o.pop("shot2", None)
            if len(sh) > 1:
                o["shot2"] = sh[1]
        elif g["kind"] == "scan":
            so = _scan_side(do, o["p"], o["box"], po, "旧版没有这一页")
            sn = _scan_side(dn, o["q"], o["box"], pn, "新版没有这一页")
            risk.append("扫描页：框出的是像素不同的区域")
        else:
            so, r1 = _side(do, o, 0, po)
            sn, r2 = _side(dn, o, 1, pn)
            risk += [x for x in (r1, r2) if x]
    except Exception as e:
        so = sn = dict(png=None, page=None, note="截图失败：" + type(e).__name__)
        risk.append("截图失败")
    o["shot"] = dict(old=so, new=sn)
    return "；".join(dict.fromkeys(risk))


def _has_shot(g, shot_dir):
    sh = g["occ"][0].get("shot") or {}
    pngs = [(sh.get(s) or {}).get("png") for s in ("old", "new")]
    return bool(sh) and any(pngs) and all((shot_dir / p).exists() for p in pngs if p)


def members_to_shoot(state):
    """Word 里会放截图的条目：最终交付的每个 Difference，加上合并进来的前几处。"""
    from ai import final_list, SHOTS_PER_DIFF
    inc, _ = final_list(state)
    return [m for g in inc for m in [g] + g.get("merged", [])[:SHOTS_PER_DIFF - 1]]


def ensure(state, out, ids=None):
    """给还没有截图的最终条目（或指定的 ids）截图，结果写回 state（occ["shot"]、state["shot_risk"]）。
    按 case 重新读那几份 PDF；PDF 和对比时不一样就报错停下。返回 dict(n, sec)。"""
    import model
    t0 = time.time()
    shot_dir = pathlib.Path(out) / ".pdfcmp" / "shots"
    shot_dir.mkdir(parents=True, exist_ok=True)
    by = {g["id"]: g for g in state["diffs"]}
    todo = [by[i] for i in ids if i in by] if ids is not None else members_to_shoot(state)
    todo = [g for g in todo if not _has_shot(g, shot_dir)]
    risk = state.setdefault("shot_risk", {})
    per_case = defaultdict(list)
    for g in todo:
        per_case[g["occ"][0]["case"]].append(g)
    for c, gs in sorted(per_case.items()):
        po, pn = state["files"][str(c)]
        for f in (po, pn):
            if not pathlib.Path(f).exists():
                raise RuntimeError(f"Case{c} 的 PDF 找不到了（被移走或改名），请重新运行 run")
        do, dn = model.load_pair(pathlib.Path(po), pathlib.Path(pn))
        try:
            if [model.wsig(do), model.wsig(dn)] != state["wsig"][str(c)]:
                raise RuntimeError(f"Case{c} 的 PDF 和对比时读到的不一样（文件被替换过），请重新运行 run")
            for g in gs:
                r = shoot_one(g, do, dn, shot_dir)
                if r:
                    risk[g["id"]] = r
                else:
                    risk.pop(g["id"], None)
        finally:
            do["pdf"].close(); dn["pdf"].close()
    st = dict(n=len(todo), sec=round(time.time() - t0, 1))
    state["shots"] = st
    return st
