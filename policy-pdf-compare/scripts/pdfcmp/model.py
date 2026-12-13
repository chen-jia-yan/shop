# 读 PDF：页面分类、带坐标的词、阅读顺序、页眉页脚分离、标题识别
import os, hashlib, time, pickle, pathlib
from collections import Counter, defaultdict
from common import fitz, key, mask, PAGE_NO, VERSION

EDGE = 0.15      # 摸底：页脚在页面 85%~90% 高度，所以上下 15% 以内才可能是页眉页脚
REP_MIN = 0.2    # 同样的字（数字当 #）至少出现在 20% 的文字页上
ROW_TOL = 4      # 顶边相差 4pt 以内的块算同一行（表格同一行的格子）

# 提取结果缓存：同一份 PDF（按文件内容算指纹）第二次对比时不用再读。只存在本机用户目录。
CACHE = pathlib.Path(os.environ.get("PDFCMP_CACHE") or (pathlib.Path.home() / ".pdfcmp" / "cache"))
CACHE_DAYS, CACHE_MAX = 30, 2 * 1024 ** 3


def _kind(pg, words):
    r = pg.rect
    area = (r.width * r.height) or 1
    # 文字有多少：先用已经取出的词估算（词之间至少隔一个空白，所以估算值不会比实际多）；
    # 估算不到 30 个字符时才再取一次整页文字，结果和原来逐页取整页文字完全一样
    n = sum(len(w[4]) for w in words) + max(0, len(words) - 1)
    if n < 30:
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
    """图片指纹：直接用 PDF 里压缩后的原始数据，不解码（摸底：解码 40 页扫描图要 40 秒）。"""
    h = hashlib.sha1()
    for x in sorted(im[0] for im in pg.get_images(full=True)):
        try:
            h.update(d.xref_stream_raw(x) or b"")
        except Exception:
            try:
                h.update(d.extract_image(x)["image"])
            except Exception:
                h.update(str(x).encode())
    return h.hexdigest()


def _raw_lines(words):
    G = defaultdict(list)
    for w in words:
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
    fl = getattr(fitz, "TEXTFLAGS_DICT", None)
    if fl is not None:          # 不带图片数据（默认会把整页图片也解出来，扫描页很慢）；文字部分完全一样
        fl &= ~getattr(fitz, "TEXT_PRESERVE_IMAGES", 4)
    td = pg.get_text("dict", flags=fl) if fl is not None else pg.get_text("dict")
    for b in td["blocks"]:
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


def _cache_file(path):
    h = hashlib.sha1(pathlib.Path(path).read_bytes())
    h.update(("|" + VERSION + "|" + str(getattr(fitz, "VersionBind", ""))).encode())
    return CACHE / (h.hexdigest() + ".pkl")


def _read(path):
    d = fitz.open(str(path))
    cf = None
    try:
        cf = _cache_file(path)
        if cf.exists():
            o = pickle.loads(cf.read_bytes())
            if len(o["P"]) == len(d):
                return dict(path=str(path), pdf=d, P=o["P"], raw=o["raw"], sty=o["sty"], T=Counter(), cached=1)
    except Exception:
        pass
    P, raw, sty = [], [], []
    T = Counter()      # 各步用时，diag 里看慢在哪
    for pg in d:
        t0 = time.time()
        words = pg.get_text("words")             # 每页只取一次词
        kind, cov = _kind(pg, words)
        r = pg.rect
        P.append(dict(kind=kind, w=r.width, h=r.height, rot=pg.rotation, cov=round(cov, 2), twocol=False,
                      img=None))          # 扫描页不对比（用户要求），不再算图片指纹
        T["kind_img"] += time.time() - t0; t0 = time.time()
        txt = kind in ("text", "mixed")
        raw.append(_raw_lines(words) if txt else [])
        T["words"] += time.time() - t0; t0 = time.time()
        sty.append(_styles(pg) if txt else [])
        T["styles"] += time.time() - t0
    if cf is not None:
        try:
            cf.parent.mkdir(parents=True, exist_ok=True)
            tmp = cf.with_suffix(".tmp%d" % os.getpid())
            tmp.write_bytes(pickle.dumps(dict(P=P, raw=raw, sty=sty), protocol=4))
            tmp.replace(cf)
        except Exception:
            pass
    return dict(path=str(path), pdf=d, P=P, raw=raw, sty=sty, T=T, cached=0)


def clean_cache():
    """缓存超过 30 天的删掉；总量超过 2 GB 时从最旧的开始删。"""
    try:
        fs = [(f.stat().st_mtime, f.stat().st_size, f) for f in CACHE.glob("*.pkl")]
    except Exception:
        return
    now, total = time.time(), sum(s for _, s, _ in fs)
    for mt, s, f in sorted(fs, key=lambda x: x[0]):
        if now - mt > CACHE_DAYS * 86400 or total > CACHE_MAX:
            try:
                f.unlink(); total -= s
            except Exception:
                pass


def wsig(doc):
    """正文词的指纹：截图时重新读 PDF，用它确认和对比时读到的完全一样（坐标、下标都对得上）。"""
    return hashlib.sha1("\x1f".join(w[6] for w in doc["W"]).encode("utf-8")).hexdigest()[:16] + ":" + str(len(doc["W"]))


def _hk(l):
    """页眉页脚比对用的字形：去掉行首行尾的页码（“6 LBE VHIS-FPC V042024H” 和 “LBE VHIS-FPC V042024H” 算同一种），数字当 #。"""
    ws = [w[4] for w in l["ws"]]
    while len(ws) > 1 and ws[0].isdigit() and len(ws[0]) <= 4:
        ws = ws[1:]
    while len(ws) > 1 and ws[-1].isdigit() and len(ws[-1]) <= 4:
        ws = ws[:-1]
    # 带数字的词整个当 #：版本号 V042024H 和 V112026I 字母也不同，但是同一行页脚，要算同一种
    return key(" ".join("#" if any(ch.isdigit() for ch in w) else w for w in ws))


def _letters(k):
    return sum(ch.isalpha() for ch in k)


def _sigs(Rs):
    """页眉页脚的“签名”：字形（数字当 #）。两份文档合起来统计，两边用同一套标准。
    字母少于 3 个的（条款编号 “1.”“(a)” 这类）不算页眉页脚；页码另外按“高度档”统计。"""
    pos, txt = Counter(), Counter()
    for R in Rs:
        for i, ls in enumerate(R["raw"]):
            h = R["P"][i]["h"] or 1
            pos.update({(mask(key(_lt(l))), _yb(l)) for l in ls if _edge(l, h)})
            txt.update({_hk(l) for l in ls if _edge(l, h)})
    tp = sum(1 for R in Rs for x in R["raw"] if x) / max(1, len(Rs))
    need = max(3, int(tp * REP_MIN))
    # 页眉页脚：同样的字（数字当 #）在页面上下边缘、出现在足够多的页上。高度不要求一致（保障表那几页页脚位置略不同）
    rep = {m for m, c in txt.items() if m and c >= need and _letters(m) >= 3}
    pn = {s for s, c in pos.items() if PAGE_NO.match(s[0]) and c >= need}
    return rep, pn


def _yb_near(s, S):
    return any((s[0], s[1] + d) in S for d in (-1, 0, 1))


def _classify(R, rep, pn):
    """每页每行：页眉页脚还是正文。返回 {页: {行号: 是否页码}}。
    页码：单独一个数字，在常见的页码高度；或者它外侧（更靠页边）再没有正文了（保障表那几页页码位置不同）。"""
    out = {}
    for i, ls in enumerate(R["raw"]):
        h = R["P"][i]["h"] or 1
        m, cand = {}, []
        for j, l in enumerate(ls):
            if not _edge(l, h):
                continue
            s = (mask(key(_lt(l))), _yb(l))
            if _hk(l) in rep:
                m[j] = False
            elif PAGE_NO.match(s[0]):
                if _yb_near(s, pn):
                    m[j] = True
                else:
                    cand.append(j)
        cy = lambda l: (l["r"][1] + l["r"][3]) / 2
        body = [cy(l) for j, l in enumerate(ls) if j not in m and j not in cand]
        for j in cand:
            y = cy(ls[j])
            if (y > h / 2 and all(b < y for b in body)) or (y < h / 2 and all(b > y for b in body)):
                m[j] = True
        out[i] = m
    return out


def _cross(Ra, ma, Rb, mb):
    """一边认成页眉页脚、另一边相邻页同样的字却当了正文：两边统一当页眉页脚（D2 那类误报）。"""
    keys = defaultdict(set)
    for i, m in mb.items():
        for j in m:
            keys[i].add(key(_lt(Rb["raw"][i][j])))
    n = 0
    for i, ls in enumerate(Ra["raw"]):
        h = Ra["P"][i]["h"] or 1
        near = keys.get(i - 1, set()) | keys.get(i, set()) | keys.get(i + 1, set())
        for j, l in enumerate(ls):
            if j not in ma[i] and _edge(l, h) and _letters(key(_lt(l))) >= 3 and key(_lt(l)) in near:
                ma[i][j] = False; n += 1
    return n


def _build(R, M_cls, n_sigs):
    d, P, raw, sty, T = R["pdf"], R["P"], R["raw"], R["sty"], R["T"]
    sizes = Counter()
    for ss in sty:
        for s in ss:
            sizes[s[2]] += s[4]
    body_size = sizes.most_common(1)[0][0] if sizes else 10
    W, L, M, g = [], [], [[] for _ in P], 0
    for i, ls in enumerate(raw):
        h, w = P[i]["h"] or 1, P[i]["w"]
        body = []
        for j, l in enumerate(ls):
            k = key(_lt(l))
            if not k:
                continue
            if j in M_cls[i]:
                M[i].append(dict(text=_lt(l), key=k, r=l["r"], pn=M_cls[i][j]))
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
                    if k and not _bullet(t):        # 项目符号（• ● ▪ 和字体私有区的圆点）不算文字
                        W.append((i, x0, y0, x1, y1, t, k, len(L)))
                if len(W) > w0:
                    L.append(dict(p=i, r=l["r"], g=g, w0=w0, w1=len(W),
                                  key="".join(W[jj][6] for jj in range(w0, len(W))),
                                  hd=_heading(l, sty[i], body_size)))
    return dict(path=R["path"], pdf=d, P=P, W=W, L=L, M=M, rep=n_sigs, body_size=body_size,
                t={k: round(v, 1) for k, v in T.items()}, cached=R.get("cached", 0))


def load_pair(po, pn):
    """返回 (旧版, 新版) 两个 dict：
    P 每页 {kind, w, h, rot, twocol, img}
    W 正文词 (页, x0, y0, x1, y1, 原文, 比较键, 行号)，按阅读顺序
    L 正文行 {p, r, g(块号), w0, w1, key, hd(是否标题)}
    M 每页的页眉页脚行 [{text, key, r, pn(是否页码)}]
    """
    Ra, Rb = _read(po), _read(pn)
    rep, pnum = _sigs([Ra, Rb])
    ma, mb = _classify(Ra, rep, pnum), _classify(Rb, rep, pnum)
    xa = _cross(Ra, ma, Rb, mb)
    xb = _cross(Rb, mb, Ra, ma)
    A, B = _build(Ra, ma, len(rep)), _build(Rb, mb, len(rep))
    A["hf_cross"], B["hf_cross"] = xa, xb
    return A, B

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


_BUL = set("\u2022\u25cf\u25aa\u25a0\u25e6\u2027\u00b7\u2219\u25cb\u25a1\u25c6\u25c7\u25ba\u25b6\u27a2\u2713\u2714\u2023\u2043")


def _bullet(t):
    """整个词只由项目符号组成（包括字体私有区 U+E000–F8FF 里的圆点、方块）。连字符、破折号不算，可能是正文。"""
    s = t.strip()
    return bool(s) and all(ch in _BUL or 0xE000 <= ord(ch) <= 0xF8FF for ch in s)
