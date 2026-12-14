# 对比一个 case：旧版 vs 新版。只用代码判断，结果可复现。
import re, bisect, difflib
from collections import Counter, defaultdict
from common import fitz, key, mask, data_kind

GAP_LINES = 1    # 两处差异之间相同的行 ≤1 行，算同一处
PART_GAP = 2     # 同一处里两个改动之间相同的词 ≤2 个，合成一个改动
SECTION_W = 120  # 一边 ≥120 词、另一边 ≤10%：整节新增 / 删除
MOVE_MIN = 6     # 删掉的一段和新增的一段 ≥6 个词完全相同：只是挪了位置
CTX = 4          # 归组时用改动前后各 4 个词当“位置指纹”


def _lis(pairs):
    tails, idx, prev = [], [], [None] * len(pairs)
    for k, (_, j) in enumerate(pairs):
        p = bisect.bisect_left(tails, j)
        if p == len(tails):
            tails.append(j); idx.append(k)
        else:
            tails[p] = j; idx[p] = k
        prev[k] = idx[p - 1] if p else None
    out, k = [], idx[-1] if idx else None
    while k is not None:
        out.append(pairs[k]); k = prev[k]
    return out[::-1]


def _pdiff(a, b, alo, ahi, blo, bhi, out):
    """锚点对齐：两边各只出现一次的行做锚点（patience），锚点之间递归，没有锚点再逐行细比。"""
    while alo < ahi and blo < bhi and a[alo] == b[blo]:
        alo += 1; blo += 1
    while alo < ahi and blo < bhi and a[ahi - 1] == b[bhi - 1]:
        ahi -= 1; bhi -= 1
    if alo == ahi or blo == bhi:
        if alo < ahi or blo < bhi:
            out.append((alo, ahi, blo, bhi))
        return
    ca, cb = Counter(a[alo:ahi]), Counter(b[blo:bhi])
    pos = {b[j]: j for j in range(blo, bhi) if cb[b[j]] == 1}
    anchors = _lis([(i, pos[a[i]]) for i in range(alo, ahi) if ca[a[i]] == 1 and a[i] in pos])
    if not anchors:
        if (ahi - alo) * (bhi - blo) > 4_000_000:
            out.append((alo, ahi, blo, bhi)); return
        sm = difflib.SequenceMatcher(None, a[alo:ahi], b[blo:bhi], autojunk=False)
        for t, i1, i2, j1, j2 in sm.get_opcodes():
            if t != "equal":
                out.append((alo + i1, alo + i2, blo + j1, blo + j2))
        return
    i0, j0 = alo, blo
    for i, j in anchors:
        _pdiff(a, b, i0, i, j0, j, out)
        i0, j0 = i + 1, j + 1
    _pdiff(a, b, i0, ahi, j0, bhi, out)


def _line_gaps(do, dn):
    a, b = [l["key"] for l in do["L"]], [l["key"] for l in dn["L"]]
    raw = []
    _pdiff(a, b, 0, len(a), 0, len(b), raw)
    m = []
    for g in sorted(raw):
        if m and g[0] - m[-1][1] <= GAP_LINES and g[2] - m[-1][3] <= GAP_LINES:
            x = m[-1]; m[-1] = (x[0], max(x[1], g[1]), x[2], max(x[3], g[3]))
        else:
            m.append(g)
    return m


def _wr(doc, i1, i2):
    L = doc["L"]
    if i1 < i2:
        return L[i1]["w0"], L[i2 - 1]["w1"]
    p = L[i1]["w0"] if i1 < len(L) else len(doc["W"])
    return p, p


def _k2(doc):
    """行尾连字符去掉后的键：Supple- / ment 和 Supplement 视为同一词。"""
    ends = {l["w1"] - 1 for l in doc["L"]}
    return [w[6][:-1] if (j in ends and w[6].endswith("-") and len(w[6]) > 1) else w[6] for j, w in enumerate(doc["W"])]


def compare(do, dn):
    """返回 {hunks, margin, scans, page_map, check}。hunk 的 a/b 是词下标区间，parts 是区间里每个改动 [a0, a1, b0, b1]。"""
    ka, kb = [w[6] for w in do["W"]], [w[6] for w in dn["W"]]
    ja, jb = _k2(do), _k2(dn)
    J = lambda arr, x, y: "".join(arr[x:y])
    # 两边文字“相同”：原样拼起来相同，或去掉行尾连字符后相同（pre-existing 断成 pre- / existing 两种都算）
    same = lambda x0, x1, y0, y1: J(ka, x0, x1) == J(kb, y0, y1) or J(ja, x0, x1) == J(jb, y0, y1)
    hunks = []
    for i1, i2, j1, j2 in _line_gaps(do, dn):
        a0, a1 = _wr(do, i1, i2)
        b0, b1 = _wr(dn, j1, j2)
        nla = len({do["W"][j][7] for j in range(a0, a1)})
        nlb = len({dn["W"][j][7] for j in range(b0, b1)})
        if same(a0, a1, b0, b1):
            hunks.append(dict(a=(a0, a1), b=(b0, b1), parts=[], kind="wrap", why="去掉空格、换行后两边文字完全相同"))
            continue
        if nla >= 2 and nlb >= 2 and Counter(ka[a0:a1]) == Counter(kb[b0:b1]):
            hunks.append(dict(a=(a0, a1), b=(b0, b1), parts=[], kind="reorder", why="词完全相同，只是读取顺序不同（多半是表格或两栏）"))
            continue
        sm = difflib.SequenceMatcher(None, ka[a0:a1], kb[b0:b1], autojunk=False)
        parts = []
        for t, x1, x2, y1, y2 in sm.get_opcodes():
            if t == "equal":
                continue
            for x in [y for s in _split(do, dn, a0 + x1, a0 + x2, b0 + y1, b0 + y2) for y in _by_page(do, dn, *s)]:
                if parts and x[0] - parts[-1][1] <= PART_GAP and x[2] - parts[-1][3] <= PART_GAP and \
                        _one_line(do, parts[-1][0], x[1]) and _one_line(dn, parts[-1][2], x[3]):
                    p = parts[-1]; parts[-1] = (p[0], x[1], p[2], x[3])
                else:
                    parts.append(x)
        parts = [list(p) for p in parts if not same(*p)]
        if not parts:
            hunks.append(dict(a=(a0, a1), b=(b0, b1), parts=[], kind="wrap", why="去掉空格、换行后两边文字完全相同"))
            continue
        # 同一段落（版面块）里的改动合成一处；不同段落各自一处。
        # 日期 / 编号类的改动不和别的改动合在一起：PDF 常把“保单号、日期”和下面的段落放在同一个块里。
        # 纯新增 / 纯删除（一边为空）不和“修改”粘在一起，也只看有文字那一边的段落：
        # 否则空的那一边会借用前一个词的段落，把“这一行改了标点”和“后面新增的一整页”粘成一处，两样都认不出来。
        isd = lambda p: bool(data_kind(J(ka, p[0], p[1])) and data_kind(J(ka, p[0], p[1])) == data_kind(J(kb, p[2], p[3])))
        pure = lambda p: (p[0] == p[1]) != (p[2] == p[3])
        pg_of = lambda doc, x, y: doc["W"][x][0] if x < y else None

        def glue(p, q):
            if isd(p) != isd(q) or pure(p) != pure(q):
                return False
            so = p[0] < p[1] and q[0] < q[1] and _blk(do, p[0], p[1]) == _blk(do, q[0], q[1]) and pg_of(do, *p[:2]) == pg_of(do, *q[:2])
            sn = p[2] < p[3] and q[2] < q[3] and _blk(dn, p[2], p[3]) == _blk(dn, q[2], q[3]) and pg_of(dn, *p[2:4]) == pg_of(dn, *q[2:4])
            return so or sn
        groups = []
        for p in parts:
            q = groups[-1][-1] if groups else None
            if q and glue(p, q):
                groups[-1].append(p)
            else:
                groups.append([p])
        for k, gp in enumerate(groups):
            sa0 = a0 if k == 0 else gp[0][0]
            sb0 = b0 if k == 0 else gp[0][2]
            sa1 = a1 if k == len(groups) - 1 else gp[-1][1]
            sb1 = b1 if k == len(groups) - 1 else gp[-1][3]
            hunks.append(dict(a=(sa0, sa1), b=(sb0, sb1), parts=gp))
    _moved(hunks, ka, kb)
    nhdr = _repeated_lines(hunks, do, dn)
    pm = _page_map(do, dn, hunks)
    nrel = _relocated(hunks, do, dn, pm)
    for h in hunks:
        if "kind" not in h:
            h["kind"], h["why"] = _kind(h, ka, kb)
    _repeated_data(hunks, ka, kb)
    nmerge = _merge_near(hunks, do, dn)
    ck = _reconstruct(ka, kb, ja, jb, hunks)
    ck.update(relocated_parts=nrel, header_parts=nhdr, merged_near=nmerge)
    blocks = _page_blocks(do, dn, hunks)
    ck["page_blocks"] = len(blocks)
    return dict(hunks=hunks, margin=_margins(do, dn, pm), scans=_scans(do, dn), page_map=pm, check=ck, blocks=blocks)


HDR_WIN = 2      # 表头 / 标题重复：同一份文档里前后 2 页内同样的整行再出现过
NEAR_W = 30      # 同一页上相隔不超过 30 个词的两处改动，合成一处（同一个截图位置）
CONTENT = ("chg", "add", "del", "num", "section_add", "section_del")


def _repeated_lines(hunks, do, dn):
    """表格跨页时表头会在下一页重复一次；分页位置变了，这些重复的整行就会一边多、一边少。
    一处纯新增 / 纯删除，如果全是整行，而且每一行在同一份文档前后 2 页内都另有一模一样的行，归为“表头重复”。"""
    def pages_of(doc):
        by = defaultdict(set)
        for l in doc["L"]:
            by[l["key"]].add(l["p"])
        return by
    PA, PB = pages_of(do), pages_of(dn)
    def whole_repeated(doc, by, a, b):
        W, L = doc["W"], doc["L"]
        lines = sorted({W[k][7] for k in range(a, b)})
        if not lines or L[lines[0]]["w0"] != a or L[lines[-1]]["w1"] != b:
            return False
        for li in lines:
            l = L[li]
            if len(l["key"]) < 4 or not any(p != l["p"] and abs(p - l["p"]) <= HDR_WIN for p in by[l["key"]]):
                return False
        return True
    n = 0
    for h in hunks:
        if not h["parts"]:
            continue
        keep = []
        for p in h["parts"]:
            if (p[2] == p[3] and p[0] < p[1] and whole_repeated(do, PA, p[0], p[1])) or \
               (p[0] == p[1] and p[2] < p[3] and whole_repeated(dn, PB, p[2], p[3])):
                h.setdefault("moved_parts", []).append(p); n += 1
            else:
                keep.append(p)
        h["parts"] = keep
        if not keep:
            h["kind"], h["why"] = "moved", "表头 / 标题跨页重复：这几行在附近页上原样出现过，只是分页位置不同"
    return n


_NM_W = re.compile("^(?:[A-Z][A-Z'.\\-]*|[A-Z][a-z'.\\-]+|[\\u4e00-\\u9fff\\u3400-\\u4dbf\\u00b7]{1,6}),?$")


def _namey(x, do, dn):
    """这一处改动只是“一串像姓名的词 → 另一串像姓名的词”（不带数字，最多 8 个词）。
    这种改动可能是每个 case 不同的测试姓名，不合进旁边的改动，留给归组时判断。"""
    if not x["parts"]:
        return False
    for p in x["parts"]:
        a = [w[5] for w in do["W"][p[0]:p[1]]]
        b = [w[5] for w in dn["W"][p[2]:p[3]]]
        if not a or not b or len(a) > 8 or len(b) > 8 or not all(_NM_W.match(w) for w in a + b):
            return False
    return True


def _merge_near(hunks, do, dn):
    """同一页上挨得很近的几处内容改动合成一处：交付时是同一个截图位置，不该拆成几个 Difference。"""
    hunks.sort(key=lambda h: (h["a"], h["b"]))
    out, n = [], 0
    for h in hunks:
        q = out[-1] if out else None
        isd = lambda x: any(len(p) > 4 and p[4] for p in x["parts"]) or _namey(x, do, dn)   # 日期 / 编号、像姓名的改动不合进别的改动
        if q and q["kind"] in CONTENT and h["kind"] in CONTENT and q["parts"] and h["parts"] and not isd(q) and not isd(h):
            pa = lambda doc, i: doc["W"][min(i, len(doc["W"]) - 1)][0] if doc["W"] else 0
            same_page = pa(do, q["parts"][-1][0]) == pa(do, h["parts"][0][0]) and pa(dn, q["parts"][-1][2]) == pa(dn, h["parts"][0][2])
            if same_page and h["parts"][0][0] - q["parts"][-1][1] <= NEAR_W and h["parts"][0][2] - q["parts"][-1][3] <= NEAR_W:
                q["parts"] += h["parts"]
                q["a"], q["b"] = (q["a"][0], h["a"][1]), (q["b"][0], h["b"][1])
                if h.get("moved_parts"):
                    q.setdefault("moved_parts", []).extend(h["moved_parts"])
                if q["kind"] != h["kind"]:
                    q["kind"] = "chg"
                n += 1
                continue
        out.append(h)
    hunks[:] = out
    return n


REL_WIN = 1      # 附近几页：前后各 1 页


def _page_words(doc):
    by = defaultdict(list)
    for w in doc["W"]:
        by[w[0]].append(w[6])
    return by


def _win(by, p):
    c = Counter()
    for x in range(p - REL_WIN, p + REL_WIN + 1):
        c.update(by.get(x, []))
    return c


def _relocated(hunks, do, dn, pm):
    """表格跨页、表头重复这类：一处删除（或新增）里的每个词，在两边附近几页里出现的次数完全一样，
    说明字没有少也没有多，只是读到的位置不同，归为“挪了位置”。
    真删了词，旧版那边次数就会多，照常报出。单个词 / 少于 8 个字符的不做这个判断（例如删掉一个连字符）。"""
    PA, PB = _page_words(do), _page_words(dn)
    inv = defaultdict(Counter)
    for p, q in pm.items():
        inv[q][p] += 1
    old_of = lambda q: inv[q].most_common(1)[0][0] if inv.get(q) else q
    n = 0
    for h in hunks:
        if not h["parts"]:
            continue
        keep = []
        for p in h["parts"]:
            if p[2] == p[3] and p[1] - p[0] >= 2:
                seq = [w[6] for w in do["W"][p[0]:p[1]]]
                po = do["W"][p[0]][0]; qn = pm.get(po, po)
            elif p[0] == p[1] and p[3] - p[2] >= 2:
                seq = [w[6] for w in dn["W"][p[2]:p[3]]]
                qn = dn["W"][p[2]][0]; po = old_of(qn)
            else:
                keep.append(p); continue
            if len("".join(seq)) < 8:
                keep.append(p); continue
            ca, cb = _win(PA, po), _win(PB, qn)
            if all(ca[k] == cb[k] for k in set(seq)):
                h.setdefault("moved_parts", []).append(p); n += 1
            else:
                keep.append(p)
        h["parts"] = keep
        if not keep:
            h["kind"], h["why"] = "moved", "这几个词在两边附近几页里出现的次数完全一样：只是表格分页 / 读取位置不同"
    return n


def _segs(doc, a, b):
    """词 a..b-1 按行切开：[(起, 止), ...]"""
    W, out, s = doc["W"], [], a
    for k in range(a + 1, b + 1):
        if k == b or W[k][7] != W[s][7]:
            out.append((s, k)); s = k
    return out


def _sim(da, a, b, db, c, d):
    return difflib.SequenceMatcher(None, "".join(w[6] for w in da["W"][a:b]), "".join(w[6] for w in db["W"][c:d]),
                                   autojunk=False).ratio()


def _split(do, dn, a, b, c, d):
    """一个“替换”一边只在一行内、另一边跨了几行（例如改了一个词，后面紧跟着新增一整段）：
    只把最像的那一行算“修改”，其余整行单独算新增 / 删除。否则新增的段落会粘在修改上，挪位置也认不出来。"""
    if a < b and c < d:
        if _one_line(do, a, b) and not _one_line(dn, c, d):
            s, e = max(_segs(dn, c, d), key=lambda x: _sim(do, a, b, dn, *x))
            return ([(a, a, c, s)] if s > c else []) + [(a, b, s, e)] + ([(b, b, e, d)] if e < d else [])
        if _one_line(dn, c, d) and not _one_line(do, a, b):
            s, e = max(_segs(do, a, b), key=lambda x: _sim(do, *x, dn, c, d))
            return ([(a, s, c, c)] if s > a else []) + [(s, e, c, d)] + ([(e, b, d, d)] if e < b else [])
    return [(a, b, c, d)]


def _one_line(doc, a, b):
    """词 a..b-1 都在同一行（空区间也算）：只有同一行里的两处改动才合成一个改动。"""
    if a >= b:
        return True
    W = doc["W"]
    return W[a][7] == W[b - 1][7]


def _blk(doc, a, b):
    W, L = doc["W"], doc["L"]
    if not W:
        return None
    j = a if a < b else a - 1
    j = min(max(j, 0), len(W) - 1)
    return L[W[j][7]]["g"]


def _kind(h, ka, kb):
    P = h["parts"]
    if not P:
        return ("moved", "整段只是挪了位置，内容相同") if h.get("moved_parts") else ("wrap", "去掉空格、换行后两边文字完全相同")
    no = sum(p[1] - p[0] for p in P)
    nn = sum(p[3] - p[2] for p in P)
    old_w = [w for p in P for w in ka[p[0]:p[1]]]
    new_w = [w for p in P for w in kb[p[2]:p[3]]]
    if len(old_w) >= 2 and Counter(old_w) == Counter(new_w):
        return "reorder", "改动里删掉的词和新增的词完全一样，只是顺序 / 位置不同（多半是表格跨页或读取顺序）"
    alnum = lambda s: _NONW.sub("", s)
    if all(alnum("".join(ka[p[0]:p[1]])) == alnum("".join(kb[p[2]:p[3]])) for p in P):
        return "punct", "只有标点符号不同（字母、数字都一样）"
    if nn >= SECTION_W and no <= nn * 0.1:
        return "section_add", ""
    if no >= SECTION_W and nn <= no * 0.1:
        return "section_del", ""
    if all(mask("".join(ka[p[0]:p[1]])) == mask("".join(kb[p[2]:p[3]])) for p in P):
        return "num", ""
    if all(p[0] == p[1] for p in P):
        return "add", ""
    if all(p[2] == p[3] for p in P):
        return "del", ""
    return "chg", ""


_NONW = re.compile(r"[\W_]+")

def _moved(hunks, ka, kb):
    """一段字在旧版某处被删、在新版别处原样出现：只是挪了位置，不算内容变化。"""
    dels, adds = defaultdict(list), defaultdict(list)
    for hi, h in enumerate(hunks):
        for pi, p in enumerate(h["parts"]):
            if p[2] == p[3] and p[1] - p[0] >= MOVE_MIN:
                dels["".join(ka[p[0]:p[1]])].append((hi, pi))
            if p[0] == p[1] and p[3] - p[2] >= MOVE_MIN:
                adds["".join(kb[p[2]:p[3]])].append((hi, pi))
    mv = defaultdict(set)
    for k, ds in dels.items():
        for d, a in zip(ds, adds.get(k, [])):
            mv[d[0]].add(d[1]); mv[a[0]].add(a[1])
    for hi, s in mv.items():
        h = hunks[hi]
        h["moved_parts"] = [h["parts"][i] for i in sorted(s)]
        h["parts"] = [p for i, p in enumerate(h["parts"]) if i not in s]


def _repeated_data(hunks, ka, kb):
    """日期 / 纯数字编号，且同一个“旧值 → 新值”在本 case 里出现 ≥2 次：每次生成都会变的值（保单号、出单日期）。
    只出现 1 次的不过滤，留给跨 case 判断和人工确认。金额永远不算。"""
    cnt = Counter()
    for h in hunks:
        for p in h["parts"]:
            o, n = "".join(ka[p[0]:p[1]]), "".join(kb[p[2]:p[3]])
            if data_kind(o) and data_kind(o) == data_kind(n):
                cnt[(o, n)] += 1
    for h in hunks:
        if h["kind"] in ("wrap", "reorder", "moved", "punct") or not h["parts"]:
            continue
        flags = []
        for p in h["parts"]:
            o, n = "".join(ka[p[0]:p[1]]), "".join(kb[p[2]:p[3]])
            k = data_kind(o)
            flags.append(bool(k and k == data_kind(n) and cnt[(o, n)] >= 2))
            p.append(k if (k and k == data_kind(n)) else None)     # p[4]：这个改动是不是日期 / 编号
        if all(flags):
            h["kind"] = "data"
            h["why"] = "日期 / 编号：同一个旧值 → 新值在本 case 里统一替换了多处，是每次生成都会变的值"


def _page_map(do, dn, hunks):
    """旧版第几页对应新版第几页：用相同的词投票。"""
    votes = defaultdict(Counter)
    pa = pb = 0
    for h in sorted(hunks, key=lambda h: h["a"]) + [dict(a=(len(do["W"]),) * 2, b=(len(dn["W"]),) * 2)]:
        for k in range(min(h["a"][0] - pa, h["b"][0] - pb)):
            votes[do["W"][pa + k][0]][dn["W"][pb + k][0]] += 1
        pa, pb = h["a"][1], h["b"][1]
    pm = {p: c.most_common(1)[0][0] for p, c in votes.items()}
    for p in range(len(do["P"])):
        if p not in pm and p < len(dn["P"]):
            pm[p] = p
    return pm


def _tok_only_pageno(o, n):
    a, b = o.split(), n.split()
    if len(a) != len(b):
        return False
    d = [(x, y) for x, y in zip(a, b) if x != y]
    return bool(d) and all(x.isdigit() and y.isdigit() and len(x) <= 4 and len(y) <= 4 for x, y in d)


def _strip_pn(t):
    ws = t.split()
    while len(ws) > 1 and ws[0].isdigit() and len(ws[0]) <= 4:
        ws = ws[1:]
    while len(ws) > 1 and ws[-1].isdigit() and len(ws[-1]) <= 4:
        ws = ws[:-1]
    return " ".join(ws)


def _margins(do, dn, pm):
    """页眉页脚整份文档一起比，不按页配对（内容跨页挪动后，新旧同一页的页脚不一定对应）。
    同一种页脚（数字当 #，去掉页码）两边出现的文字不同 → 一条变化（例如版本号）；只有一边有 → 新增 / 删除。
    页码只是计数，不报。"""
    def collect(doc):
        by = defaultdict(lambda: defaultdict(list))     # 字形 → 文字 → [(页, 位置)]
        n_pn = 0
        for p, ms in enumerate(doc["M"]):
            for m in ms:
                if m["pn"]:
                    n_pn += 1; continue
                t = _strip_pn(m["text"])
                by[mask(key(t))][key(t)].append((p, m["r"], t))
        return by, n_pn
    A, na = collect(do)
    B, nb = collect(dn)
    items, dels, adds, st = [], [], [], Counter(page_no=na, same=0)
    for sig in sorted(set(A) | set(B)):
        a, b = A.get(sig, {}), B.get(sig, {})
        ta, tb = set(a), set(b)
        st["same"] += sum(len(a[k]) for k in ta & tb)
        oa, ob = sorted(ta - tb), sorted(tb - ta)
        if not oa and not ob:
            continue
        if a and b:                             # 两边都有这种页脚，但文字不同：变化（例如版本号）
            for ko in oa:
                kn = max(ob or tb, key=lambda k: len(b[k]))
                items.append(_item("chg", a[ko], b[kn]))
            for kn in ob:
                if not oa:
                    ko = max(ta, key=lambda k: len(a[k]))
                    items.append(_item("chg", a[ko], b[kn]))
        elif a:
            for ko in oa:
                dels.append(a[ko])
        else:
            for kn in ob:
                adds.append(b[kn])
    # 只有一边有的页脚，先看另一份文档对应那一页附近有没有这些字（正文或页眉页脚里，不要求连在一起）：
    # 有就不是变化，只是那一边没认成页脚，或被拆开了（D53 那类误报）
    inv = defaultdict(Counter)
    for p, q in pm.items():
        inv[q][p] += 1
    def _bag(doc, page):
        c = Counter()
        for w in doc["W"]:
            if abs(w[0] - page) <= REL_WIN:
                c[w[6]] += 1
        for x in range(page - REL_WIN, page + REL_WIN + 1):
            if 0 <= x < len(doc["M"]):
                for m in doc["M"][x]:
                    c.update(key(t) for t in m["text"].split())
        return c
    def _found(xs, other, to_other):
        """一半以上出现的页，对面附近都找得到全部这些词，才算“对面也有”。"""
        need = Counter(key(t) for t in xs[0][2].split())
        if not need:
            return False
        hit = 0
        for p, _, _ in xs:
            have = _bag(other, to_other(p))
            hit += all(have[k] >= v for k, v in need.items())
        return hit * 2 >= len(xs)
    keep_d = [x for x in dels if not _found(x, dn, lambda p: pm.get(p, p))]
    keep_a = [x for x in adds if not _found(x, do, lambda q: inv[q].most_common(1)[0][0] if inv.get(q) else q)]
    st["found_elsewhere"] = len(dels) - len(keep_d) + len(adds) - len(keep_a)
    dels, adds = keep_d, keep_a
    # 剩下只有一边有的页脚：和另一边只有一边有的、文字相似（≥60%）的配成一条“变化”。
    # 例：V042024H → V112026I，字母也变了，字形不同，但其实是同一行页脚。
    used = set()
    for xa in dels:
        ka = key(xa[0][2])
        best = max(((difflib.SequenceMatcher(None, ka, key(xb[0][2]), autojunk=False).ratio(), i)
                    for i, xb in enumerate(adds) if i not in used), default=(0, None))
        if best[1] is not None and best[0] >= 0.6:
            used.add(best[1])
            items.append(_item("chg", xa, adds[best[1]]))
        else:
            items.append(_item("del", xa, None))
    for i, xb in enumerate(adds):
        if i not in used:
            items.append(_item("add", None, xb))
    return dict(items=items, stat=dict(st))


def _item(sub, xa, xb):
    fa, fb = (xa or [None])[0], (xb or [None])[0]
    pages = [[x[0], None] for x in (xa or [])] + [[None, x[0]] for x in (xb or [])]
    return dict(sub=sub, old=fa[2] if fa else "", new=fb[2] if fb else "", pages=pages,
                ro=list(fa[1]) if fa else None, rn=list(fb[1]) if fb else None,
                p=fa[0] if fa else (fb[0] if fb else None), q=fb[0] if fb else (fa[0] if fa else None),
                n_old=len(xa or []), n_new=len(xb or []))


def _gray(pg):
    return pg.get_pixmap(dpi=50, colorspace=fitz.csGRAY, alpha=False)


def _scans(do, dn):
    """扫描页不对比、不报差异（用户要求：扫描页不用管）。只统计页数，diag 里能看到。
    图片上叠了文字层的页（mixed）照样按文字参与正文对比。"""
    so = sum(p["kind"] == "scan" for p in do["P"])
    sn = sum(p["kind"] == "scan" for p in dn["P"])
    return dict(items=[], stat=dict(skipped_old=so, skipped_new=sn), old=so, new=sn)


def _scans_pixels(do, dn):
    """（不再使用，留作参考）扫描页按图片指纹对齐，不同再比像素。"""
    """扫描页：按图片指纹对齐（插页、删页也能对上），图片相同就不用看；不同再比像素，并记下差异区域。"""
    so = [i for i, p in enumerate(do["P"]) if p["kind"] in ("scan", "mixed")]
    sn = [i for i, p in enumerate(dn["P"]) if p["kind"] in ("scan", "mixed")]
    ho, hn = [do["P"][i]["img"] for i in so], [dn["P"][i]["img"] for i in sn]
    out, st = [], Counter()
    for t, i1, i2, j1, j2 in difflib.SequenceMatcher(None, ho, hn, autojunk=False).get_opcodes():
        if t == "equal":
            st["same_image"] += i2 - i1
            continue
        for k in range(max(i2 - i1, j2 - j1)):
            p = so[i1 + k] if i1 + k < i2 else None
            q = sn[j1 + k] if j1 + k < j2 else None
            if p is None or q is None:
                out.append(dict(sub="add" if p is None else "del", p=p, q=q, box=None))
                continue
            a, b = _gray(do["pdf"][p]), _gray(dn["pdf"][q])
            if (a.width, a.height) != (b.width, b.height):
                out.append(dict(sub="size", p=p, q=q, box=None)); continue
            if a.samples == b.samples:
                st["same_pixels"] += 1; continue
            n, x0, y0, x1, y1 = 0, a.width, a.height, -1, -1
            for idx, (u, v) in enumerate(zip(a.samples, b.samples)):
                if abs(u - v) > 24:
                    n += 1
                    y, x = divmod(idx, a.stride)
                    x0, y0, x1, y1 = min(x0, x), min(y0, y), max(x1, x), max(y1, y)
            if n < a.width * a.height * 0.0005:
                st["noise"] += 1; continue
            s = 72 / 50
            out.append(dict(sub="chg", p=p, q=q, box=[x0 * s, y0 * s, (x1 + 1) * s, (y1 + 1) * s],
                            mixed=do["P"][p]["kind"] == "mixed"))
    return dict(items=out, stat=dict(st), old=len(so), new=len(sn))


def _reconstruct(ka, kb, ja, jb, hunks):
    """自检：各处差异之间“相同”的部分，两边文字必须真的相同（只允许行尾连字符不同），最后一处之后也一样。
    不满足就说明对齐有错，不能出交付。"""
    eqs = lambda x0, x1, y0, y1: "".join(ka[x0:x1]) == "".join(kb[y0:y1]) or "".join(ja[x0:x1]) == "".join(jb[y0:y1])
    pa = pb = 0
    bad = 0
    for h in sorted(hunks, key=lambda h: (h["a"], h["b"])):
        (a0, a1), (b0, b1) = h["a"], h["b"]
        if a0 < pa or b0 < pb or not eqs(pa, a0, pb, b0):
            bad += 1
        pa, pb = max(pa, a1), max(pb, b1)
    if not eqs(pa, len(ka), pb, len(kb)):
        bad += 1
    cov = Counter()
    for h in hunks:
        cov[h["kind"]] += h["a"][1] - h["a"][0]
    eq = len(ka) - sum(h["a"][1] - h["a"][0] for h in hunks)
    return dict(ok=bad == 0, bad=bad, words_old=len(ka), words_new=len(kb), words_equal=eq, words_by_kind=dict(cov))


PAGE_MAP_MIN = 0.3     # 一页里至少 30% 的词和对面某一页相同，才算“对面有这一页”
PAGE_MAP_ABS = 15      # 或者至少 15 个词相同（这一页后半新增了一大段，相同的比例低，但仍是同一页）


def _page_blocks(do, dn, hunks):
    """整页新增 / 删除（例如新版多了几页 Endorsement）。
    新版某几页在旧版里完全找不到对应页，而且前后两页在旧版里是紧挨着的（中间没有旧版独有的页）→ 整页新增；反过来 → 整页删除。
    返回 [{sub, old_pages, new_pages, pairs, sig}]，页码从 0 开始。pairs 是要截图对比的 (旧版页, 新版页)：
    新增：(旧版插入处那一页, 新增的第一页)、(旧版那一页, 新版重新一致的那一页)；删除反过来。"""
    votes = defaultdict(Counter)
    pa = pb = 0
    for h in sorted(hunks, key=lambda h: (h["a"], h["b"])) + [dict(a=(len(do["W"]),) * 2, b=(len(dn["W"]),) * 2)]:
        for k in range(max(0, min(h["a"][0] - pa, h["b"][0] - pb))):
            votes[do["W"][pa + k][0]][dn["W"][pb + k][0]] += 1
        pa, pb = max(pa, h["a"][1]), max(pb, h["b"][1])
    nwo = Counter(w[0] for w in do["W"])
    nwn = Counter(w[0] for w in dn["W"])
    n2o, o2n = {}, {}
    for p, c in votes.items():
        for q, v in c.items():
            if v >= min(PAGE_MAP_MIN * nwn[q], PAGE_MAP_ABS) and v > n2o.get(q, (None, 0))[1]:
                n2o[q] = (p, v)
            if v >= min(PAGE_MAP_MIN * nwo[p], PAGE_MAP_ABS) and v > o2n.get(p, (None, 0))[1]:
                o2n[p] = (q, v)
    n2o = {q: x[0] for q, x in n2o.items()}
    o2n = {p: x[0] for p, x in o2n.items()}
    co = [p for p in range(len(do["P"])) if nwo[p]]     # 只看有正文的页：扫描页不参与整页增删判断
    cn = [q for q in range(len(dn["P"])) if nwn[q]]

    def runs(content, mapped):
        out, cur = [], []
        for x in content:
            if x in mapped:
                if cur:
                    out.append(cur); cur = []
            elif cur and x != cur[-1] + 1 and any(y in mapped for y in range(cur[-1] + 1, x)):
                out.append(cur); cur = [x]
            else:
                cur.append(x)
        return out + ([cur] if cur else [])

    def sig(doc, x):
        P = doc["P"][x]
        if P["kind"] == "scan":
            return "img:" + (P["img"] or "")
        return "".join(w[6] for w in doc["W"] if w[0] == x)[:200]

    blocks = []
    for side in ("add", "del"):
        own, other = (dn, do) if side == "add" else (do, dn)
        content, mapped, back = (cn, n2o, o2n) if side == "add" else (co, o2n, n2o)
        other_content = co if side == "add" else cn
        for R in runs(content, mapped):
            prev = max((x for x in content if x < R[0] and x in mapped), default=None)
            nxt = min((x for x in content if x > R[-1] and x in mapped), default=None)
            pp = mapped[prev] if prev is not None else None
            pn = mapped[nxt] if nxt is not None else None
            if pp is None and pn is None:
                continue
            lo = -1 if pp is None else pp
            hi = (max(other_content) + 1 if other_content else 0) if pn is None else pn
            if lo >= hi or any(y not in back for y in other_content if lo < y < hi):
                continue                         # 对面在这个位置也有自己独有的页：是整页改写，不是新增 / 删除，交给正文对比
            anchor = pn if pn is not None else pp
            ends = [R[0]] + ([nxt] if nxt is not None else [])
            pairs = [(anchor, e) if side == "add" else (e, anchor) for e in ends]
            blocks.append(dict(sub=side, old_pages=[] if side == "add" else R, new_pages=R if side == "add" else [],
                               anchor=anchor, pairs=pairs, sig=sig(own, R[0])))
    return blocks


def _by_page(do, dn, a, b, c, d):
    """纯新增 / 纯删除跨了几页时，按页切开：
    前一页末尾挪过来的段落和后面整页新增的内容不能粘成一处，否则“挪位置”“整页新增”都认不出来。"""
    if a == b and c < d:
        W, s, out = dn["W"], c, []
        for k in range(c + 1, d + 1):
            if k == d or W[k][0] != W[s][0]:
                out.append((a, a, s, k)); s = k
        return out
    if c == d and a < b:
        W, s, out = do["W"], a, []
        for k in range(a + 1, b + 1):
            if k == b or W[k][0] != W[s][0]:
                out.append((s, k, c, c)); s = k
        return out
    return [(a, b, c, d)]
