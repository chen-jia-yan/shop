# 读 PDF：页面分类、带坐标的词、阅读顺序、页眉页脚分离、标题识别
import hashlib, time
from collections import Counter, defaultdict
from common import fitz, key, mask, PAGE_NO

EDGE = 0.15      # 摸底：页脚在页面 85%~90% 高度，所以上下 15% 以内才可能是页眉页脚
REP_MIN = 0.2    # 同样的字（数字当 #）至少出现在 20% 的文字页上
ROW_TOL = 4      # 顶边相差 4pt 以内的块算同一行（表格同一行的格子）


def _kind(pg):
    r = pg.rect
    area = (r.width * r.height) or 1
    n = len(pg.get_text("text").strip())
    cov = 0.0
    for im in pg.get_image_info():
        b = fitz.Rect(im["bbox"])
        b.intersect(r)
        if not b.is_empty:
            cov += b.get_area()
    cov = min(1.0, cov / area)
    if n < 30:
        return ("scan" if cov > 0.5 else "blank"), cov
    return ("mixed" if cov > 0.8 else "text"), cov     # mixed：整页图片上叠了文字层


def _img_hash(d, pg):
    h = hashlib.sha1()
    for x in sorted(im[0] for im in pg.get_images(full=True)):
        try:
            h.update(d.extract_image(x)["image"])
        except Exception:
            h.update(str(x).encode())
    return h.hexdigest()


def _raw_lines(pg):
    G = defaultdict(list)
    for w in pg.get_text("words"):
        if w[4].strip():
            G[(w[5], w[6])].append(w)
    out = []
    for (b, _), ws in G.items():
        ws.sort(key=lambda w: w[7])
        r = (min(w[0] for w in ws), min(w[1] for w in ws), max(w[2] for w in ws), max(w[3] for w in ws))
        out.append(dict(b=b, r=r, ws=[(w[0], w[1], w[2], w[3], w[4]) for w in ws]))
    return out


def _styles(pg):
    """每个文字片段的 (中心点, 字号, 是否加粗)，用来认标题。"""
    out = []
    for b in pg.get_text("dict")["blocks"]:
        for l in b.get("lines", []):
            for s in l["spans"]:
                if s["text"].strip():
                    x0, y0, x1, y1 = s["bbox"]
                    bold = bool(s["flags"] & 16) or "bold" in s["font"].lower()
                    out.append(((x0 + x1) / 2, (y0 + y1) / 2, round(s["size"], 1), bold, len(s["text"].strip())))
    return out


def _lt(l):
    return " ".join(w[4] for w in l["ws"])


def _edge(l, h):
    c = (l["r"][1] + l["r"][3]) / 2
    return c < h * EDGE or c > h * (1 - EDGE)


def _yb(l):
    return int(((l["r"][1] + l["r"][3]) / 2) // 6)     # 高度按 6pt 分档


def _blocks(lines):
    B = defaultdict(list)
    for ln in lines:
        B[ln["b"]].append(ln)
    out = []
    for v in B.values():
        v.sort(key=lambda l: (round(l["r"][1], 1), l["r"][0]))
        out.append(dict(lines=v, r=(min(l["r"][0] for l in v), min(l["r"][1] for l in v),
                                    max(l["r"][2] for l in v), max(l["r"][3] for l in v))))
    return out


def _rows(blocks):
    """按行读：顶边接近的块算同一行，行内从左到右。表格的格子按行读，单元格内的多行保持在一起。"""
    blocks = sorted(blocks, key=lambda b: (b["r"][1], b["r"][0]))
    out, row = [], []
    for b in blocks:
        if row and b["r"][1] - row[0]["r"][1] > ROW_TOL:
            out += sorted(row, key=lambda x: x["r"][0])
            row = []
        row.append(b)
    return out + sorted(row, key=lambda x: x["r"][0])


def _is_twocol(pg, blocks, w, h):
    nl = [b for b in blocks if b["r"][2] <= w * 0.55 and b["r"][2] - b["r"][0] < w * 0.45]
    nr = [b for b in blocks if b["r"][0] >= w * 0.45 and b["r"][2] - b["r"][0] < w * 0.45]
    if len(nl) < 3 or len(nr) < 3:
        return False
    lo = max(min(b["r"][1] for b in nl), min(b["r"][1] for b in nr))
    hi = min(max(b["r"][3] for b in nl), max(b["r"][3] for b in nr))
    if hi - lo < h * 0.2:
        return False
    hl = 0      # 表格也是左右两列：有横线的不算两栏（摸底：开表格识别后“两栏”从 17 页降到 2 页）
    for dr in pg.get_drawings():
        for it in dr["items"]:
            if it[0] == "l" and abs(it[1].y - it[2].y) < 1 and abs(it[1].x - it[2].x) > w * 0.2:
                hl += 1
            elif it[0] == "re" and it[1].height < 2 and it[1].width > w * 0.2:
                hl += 1
    return hl < 3


def _twocol_order(blocks, w):
    """两栏：通栏的块（标题等）当分隔，分隔之间先读完左栏再读右栏。"""
    out, L, R = [], [], []
    for b in sorted(blocks, key=lambda b: (b["r"][1], b["r"][0])):
        if b["r"][2] <= w * 0.55:
            L.append(b)
        elif b["r"][0] >= w * 0.45:
            R.append(b)
        else:
            out += L + R
            L, R = [], []
            out.append(b)
    return out + L + R


def load(path):
    """返回 dict：
    P 每页 {kind, w, h, rot, twocol, img}
    W 正文词 (页, x0, y0, x1, y1, 原文, 比较键, 行号)，按阅读顺序
    L 正文行 {p, r, g(块号), w0, w1, key, hd(是否标题)}
    M 每页的页眉页脚行 [{text, key, r, pn(是否页码)}]
    """
    d = fitz.open(str(path))
    P, raw, sty = [], [], []
    T = Counter()      # 各步用时，diag 里看慢在哪
    for pg in d:
        t0 = time.time()
        kind, cov = _kind(pg)
        r = pg.rect
        P.append(dict(kind=kind, w=r.width, h=r.height, rot=pg.rotation, cov=round(cov, 2), twocol=False,
                      img=_img_hash(d, pg) if kind in ("scan", "mixed") else None))
        T["kind_img"] += time.time() - t0; t0 = time.time()
        txt = kind in ("text", "mixed")
        raw.append(_raw_lines(pg) if txt else [])
        T["words"] += time.time() - t0; t0 = time.time()
        sty.append(_styles(pg) if txt else [])
        T["styles"] += time.time() - t0

    tp = sum(1 for x in raw if x)
    need = max(3, int(tp * REP_MIN))
    cnt, pos = Counter(), Counter()
    for i, ls in enumerate(raw):
        h = P[i]["h"] or 1
        cnt.update({mask(key(_lt(l))) for l in ls if _edge(l, h)})
        pos.update({(mask(key(_lt(l))), _yb(l)) for l in ls if _edge(l, h)})
    rep = {g for g, c in cnt.items() if g and c >= need}
    # 页码：单独一个数字，而且多页都在同一高度。表格边上偶尔出现的单个数字不算
    pn_pos = {yb for (g, yb), c in pos.items() if PAGE_NO.match(g) and c >= need}

    sizes = Counter()
    for ss in sty:
        for s in ss:
            sizes[s[2]] += s[4]
    body_size = sizes.most_common(1)[0][0] if sizes else 10

    W, L, M, g = [], [], [[] for _ in P], 0
    for i, ls in enumerate(raw):
        h, w = P[i]["h"] or 1, P[i]["w"]
        body = []
        for l in ls:
            k = key(_lt(l))
            if not k:
                continue
            pn = bool(PAGE_NO.match(mask(k))) and _yb(l) in pn_pos
            if _edge(l, h) and (pn or (mask(k) in rep and not PAGE_NO.match(mask(k)))):
                M[i].append(dict(text=_lt(l), key=k, r=l["r"], pn=pn))
            else:
                body.append(l)
        blocks = _blocks(body)
        t0 = time.time()
        tc = P[i]["kind"] == "text" and _is_twocol(d[i], blocks, w, h)
        T["twocol"] += time.time() - t0
        if tc:
            P[i]["twocol"] = True
            order = _twocol_order(blocks, w)
        else:
            order = _rows(blocks)
        for b in order:
            g += 1
            for l in b["lines"]:
                w0 = len(W)
                for x0, y0, x1, y1, t in l["ws"]:
                    k = key(t)
                    if k:
                        W.append((i, x0, y0, x1, y1, t, k, len(L)))
                if len(W) > w0:
                    L.append(dict(p=i, r=l["r"], g=g, w0=w0, w1=len(W),
                                  key="".join(W[j][6] for j in range(w0, len(W))),
                                  hd=_heading(l, sty[i], body_size)))
    return dict(path=str(path), pdf=d, P=P, W=W, L=L, M=M, rep=len(rep), body_size=body_size,
                t={k: round(v, 1) for k, v in T.items()})


def _heading(l, ss, body_size):
    n = len(l["ws"])
    if n > 15 or l["ws"][-1][4].endswith((".", ";", ",")):
        return False
    x0, y0, x1, y1 = l["r"]
    mine = [s for s in ss if x0 - 1 <= s[0] <= x1 + 1 and y0 - 1 <= s[1] <= y1 + 1]
    if not mine:
        return False
    big = max(s[2] for s in mine) >= body_size + 1.5
    bold = sum(s[4] for s in mine if s[3]) >= 0.8 * sum(s[4] for s in mine)
    return big or bold


def section_of(doc, wi):
    """词 wi 所在的章节：往前找最近的标题行。"""
    if not doc["W"]:
        return ""
    li = doc["W"][min(wi, len(doc["W"]) - 1)][7]
    for j in range(li, max(-1, li - 400), -1):
        if doc["L"][j]["hd"]:
            ln = doc["L"][j]
            return " ".join(doc["W"][k][5] for k in range(ln["w0"], ln["w1"]))
    return ""


def page_text(doc, p):
    return " ".join(w[5] for w in doc["W"] if w[0] == p)
