# 跨 case 归组：同一位置、同一种改动 = 一个 Difference；日期 / 编号只有在证据充分时才过滤
import re, datetime
from collections import defaultdict, Counter
from common import key, mask, sid, clip_words
from model import section_of, page_text
from diff import CTX

FILTERED = {"wrap": "只是换行", "reorder": "读取顺序不同", "moved": "只是挪了位置", "data": "每次生成都会变的值", "punct": "只有标点不同", "pii": "个人信息 / 测试数据（姓名等）"}
CAT = {"chg": "内容变化", "add": "新版新增", "del": "新版删除", "num": "数字变化", "section_add": "整节新增",
       "section_del": "整节删除", "margin": "页眉页脚 / 版本号", "scan": "扫描页变化", "data1": "日期 / 编号（待确认）",
       "pages_add": "整页新增", "pages_del": "整页删除"}
CAT.update(FILTERED)
CTXW = 8          # 展示用：改动前后各 8 个词
PARA_MAX = 220    # 给 AI 看的整段原文最多 220 词
_MON = {m: i + 1 for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"])}


def parse_date(k):
    k = k.strip(".,;:()")
    try:
        m = re.match(r"^(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})$", k)
        if m:
            return datetime.date(int(m[3]), int(m[2]), int(m[1]))
        m = re.match(r"^(\d{4})[/.-](\d{1,2})[/.-](\d{1,2})$", k)
        if m:
            return datetime.date(int(m[1]), int(m[2]), int(m[3]))
        m = re.match(r"^(\d{1,2})([a-z]{3})[a-z]*,?(\d{4})$", k)
        if m and m[2] in _MON:
            return datetime.date(int(m[3]), _MON[m[2]], int(m[1]))
        m = re.match(r"^([a-z]{3})[a-z]*(\d{1,2}),?(\d{4})$", k)
        if m and m[1] in _MON:
            return datetime.date(int(m[3]), _MON[m[1]], int(m[2]))
        m = re.match(r"^(\d{4})(\d{2})(\d{2})(\d{6})?$", k)
        if m:
            return datetime.date(int(m[1]), int(m[2]), int(m[3]))
    except ValueError:
        return None
    return None


def run_marks(path):
    """文件名里的生成时间（14 位）和数字编号：用来认出“这次生成产生的值”。"""
    stem = re.sub(r"\s*\(\d+\)$", "", path.stem)
    nums = set(re.findall(r"\d{5,}", stem))
    dates = {parse_date(n) for n in nums if len(n) in (8, 14)} - {None}
    return dict(nums=nums, dates=dates)


def _near(d, ds):
    return d is not None and any(abs((d - x).days) <= 1 for x in ds)


def _txt(doc, a, b):
    return " ".join(w[5] for w in doc["W"][a:b])


def _para(doc, a, b):
    """改动所在的整段（同一个版面块），给 AI 判断用。"""
    W, L = doc["W"], doc["L"]
    if not W:
        return ""
    i = min(a, len(W) - 1)
    j = min(max(b - 1, a), len(W) - 1)
    g0, g1 = L[W[i][7]]["g"], L[W[j][7]]["g"]
    s = i
    while s > 0 and L[W[s - 1][7]]["g"] == g0 and i - s < PARA_MAX // 2:
        s -= 1
    e = j + 1
    while e < len(W) and L[W[e][7]]["g"] == g1 and e - s < PARA_MAX:
        e += 1
    return clip_words([w[5] for w in W[s:e]], PARA_MAX)


def _pages(doc, rngs):
    ps = set()
    for a, b in rngs:
        if a < b:
            ps.update(doc["W"][k][0] + 1 for k in range(a, b))
        elif doc["W"]:
            ps.add(doc["W"][min(a, len(doc["W"]) - 1)][0] + 1)
    return sorted(ps)


def _occ(C, h):
    do, dn = C["do"], C["dn"]
    P = h["parts"] or h.get("moved_parts") or [[h["a"][0], h["a"][1], h["b"][0], h["b"][1]]]
    a_first, a_last = P[0][0], P[-1][1]
    b_first, b_last = P[0][2], P[-1][3]
    return dict(case=C["case"], kind=h["kind"], why=h.get("why", ""),
                parts=[dict(old=_txt(do, p[0], p[1]), new=_txt(dn, p[2], p[3]), dk=p[4] if len(p) > 4 else None) for p in P],
                old=clip_words(_txt(do, max(0, a_first - CTXW), a_last + CTXW).split(), 120),
                new=clip_words(_txt(dn, max(0, b_first - CTXW), b_last + CTXW).split(), 120),
                old_para=_para(do, a_first, a_last), new_para=_para(dn, b_first, b_last),
                section=section_of(do, a_first) or section_of(dn, b_first),
                pages_old=_pages(do, [(p[0], p[1]) for p in P]), pages_new=_pages(dn, [(p[2], p[3]) for p in P]),
                rng=[list(p[:4]) for p in P], hab=[list(h["a"]), list(h["b"])],
                wp_old=_wpages(do, [(p[0], p[1]) for p in P]), wp_new=_wpages(dn, [(p[2], p[3]) for p in P]))


def _sig(C, h):
    ka, kb = C["do"]["W"], C["dn"]["W"]
    J = lambda W, x, y: mask("".join(w[6] for w in W[x:y]))
    P = h["parts"] or h.get("moved_parts") or []
    if not P:
        return (h["kind"], J(ka, *h["a"]), J(kb, *h["b"]))
    pre = J(ka, max(0, P[0][0] - CTX), P[0][0])
    post = J(ka, P[-1][1], P[-1][1] + CTX)
    return (h["kind"], pre, post) + tuple((J(ka, p[0], p[1]), J(kb, p[2], p[3])) for p in P)


def _is_run_value(C, occ):
    """日期 = 这次生成的日期 ±1 天，或编号 = 文件名里的编号：是每次生成都会变的值。"""
    mo, mn = C["marks_old"], C["marks_new"]
    for p in occ["parts"]:
        ko, kn = key(p["old"]), key(p["new"])
        if p["dk"] == "date":
            if not (_near(parse_date(ko), mo["dates"]) and _near(parse_date(kn), mn["dates"])):
                return False
        elif p["dk"] == "id":
            if not (any(n in ko for n in mo["nums"]) and any(n in kn for n in mn["nums"])):
                return False
        else:
            return False
    return True


def collect(C):
    """一个 case 里的所有差异 → [(归组签名, 类别, 出现位置)]。在并行的子进程里算，只把这个小结果传回主进程。"""
    items = []
    for h in C["res"]["hunks"]:
        occ = _occ(C, h)
        k = h["kind"]
        if k not in FILTERED and occ["parts"] and all(p["dk"] for p in occ["parts"]):
            if _is_run_value(C, occ):
                k, occ["why"] = "data", "日期 / 编号和这次生成的日期、文件名里的编号一致，是每次生成都会变的值"
            else:
                k = "data1"
        occ["kind"] = k
        items.append(((k,) + _sig(C, h)[1:], k, occ))
    items = _pii_mark(items)
    for m in C["res"]["margin"]["items"]:
        occ = dict(case=C["case"], kind="margin", why="", parts=[dict(old=m["old"], new=m["new"], dk=None)],
                   old=m["old"], new=m["new"], old_para=m["old"], new_para=m["new"], section="页眉 / 页脚",
                   pages_old=sorted({p + 1 for p, _ in m["pages"] if p is not None}), pages_new=sorted({q + 1 for _, q in m["pages"] if q is not None}),
                   sub=m["sub"], ro=m["ro"], rn=m["rn"], p=m["p"], q=m["q"], npages=len(m["pages"]))
        if m["sub"] == "chg" and _margin_pii(m["old"], m["new"]):     # 页眉页脚里只有姓名不同：测试数据
            from ai import redact
            occ["kind"], occ["why"] = "pii", "个人信息 / 测试数据：页眉页脚里只有姓名不同"
            items.append((("margin-pii", mask(key(redact(_strip_nums(m["old"]))))), "pii", occ))
            continue
        items.append((("margin", m["sub"], _nopn(m["old"]), _nopn(m["new"])), "margin", occ))
    for s in C["res"]["scans"]["items"]:
        occ = dict(case=C["case"], kind="scan", why="", parts=[], old="", new="", old_para="", new_para="",
                   section="扫描页", pages_old=[s["p"] + 1] if s["p"] is not None else [],
                   pages_new=[s["q"] + 1] if s["q"] is not None else [], sub=s["sub"], box=s["box"],
                   p=s["p"], q=s["q"], mixed=s.get("mixed", False))
        items.append((("scan", s["sub"], s["p"], s["q"]), "scan", occ))
    for b in C["res"].get("blocks", []):
        add = b["sub"] == "add"
        pg = b["new_pages"] if add else b["old_pages"]
        first = page_text(C["dn"] if add else C["do"], pg[0])
        occ = dict(case=C["case"], kind="pages_" + b["sub"], why="", parts=[], old="" if add else clip_words(first.split(), 80),
                   new=clip_words(first.split(), 80) if add else "", old_para="" if add else clip_words(first.split(), 200),
                   new_para=clip_words(first.split(), 200) if add else "", section="整页新增" if add else "整页删除",
                   pages_old=[b["anchor"] + 1] if add else [p + 1 for p in pg], pages_new=[q + 1 for q in pg] if add else [b["anchor"] + 1],
                   cover_old=[] if add else [p + 1 for p in pg], cover_new=[q + 1 for q in pg] if add else [],
                   pairs=b["pairs"], npages=len(pg))
        items.append((("pages", b["sub"], mask(b["sig"]), len(pg)), "pages_" + b["sub"], occ))
    return items




# ---------- 个人信息 / 测试数据（姓名、地址等）：每个 case 的测试数据不同，不算 Difference ----------
PII_KINDS = ("chg",)
_PII_TAGS = ("[NAME]", "[ADDRESS]", "[EMAIL]", "[PHONE]", "[ID]")
_W_CAPS = re.compile(r"^[A-Z][A-Z'.\-]*,?$")
_W_TITLE = re.compile(r"^[A-Z][a-z'.\-]+,?$")
_W_CJK = re.compile("^[\u4e00-\u9fff\u3400-\u4dbf\u00b7]{1,6}$")


def _name_like(s, title=False):
    """像姓名的一串词：全大写英文词 / 汉字（title=True 时也接受首字母大写的词），最多 8 个，不带数字。"""
    ws = s.split()
    if not ws or len(ws) > 8:
        return False
    ok = lambda w: bool(_W_CAPS.match(w) or _W_CJK.match(w) or (title and _W_TITLE.match(w)))
    return all(ok(w) for w in ws) and any(sum(c.isalpha() for c in w) >= 2 for w in ws)


def _redacted_same(o, n):
    """遮掉个人信息（再把数字当 #）后两边完全一样：不同的只是姓名 / 地址 / 邮箱 / 电话 / 证件号。"""
    from ai import redact
    if not o or not n or key(o) == key(n):
        return False
    ro, rn = redact(o), redact(n)
    return mask(key(ro)) == mask(key(rn)) and any(t in ro for t in _PII_TAGS)


def _no_overlap(occ):
    return all(not (set(key(w) for w in p["old"].split()) & set(key(w) for w in p["new"].split())) for p in occ["parts"])


def _pii_mark(items):
    """一个 case 里像姓名的改动：
    证据 1（label）：遮掉个人信息后两边上下文完全一样（跟在 Name of Policyowner / 姓名 / Mr 这类字段名后面）；
    证据 2（repeat）：全大写的同一个“旧名 → 新名”在本 case 里替换了 2 处以上；
    没有证据的先按“位置”归组（不看改成了什么），等跨 case 时再看：每个 case 的值都不同，也算测试数据。"""
    cnt = Counter()
    both = lambda p: p["old"].strip() and p["new"].strip()
    for _, k, occ in items:
        if k in PII_KINDS and occ["parts"] and all(both(p) and _name_like(p["old"]) and _name_like(p["new"]) for p in occ["parts"]):
            for p in occ["parts"]:
                cnt[(key(p["old"]), key(p["new"]))] += 1
    out = []
    for sig, k, occ in items:
        if k in PII_KINDS and occ["parts"] and all(both(p) for p in occ["parts"]):
            caps = all(_name_like(p["old"]) and _name_like(p["new"]) for p in occ["parts"])
            title = all(_name_like(p["old"], True) and _name_like(p["new"], True) for p in occ["parts"])
            ev = None
            if _redacted_same(occ["old"], occ["new"]) or _redacted_same(occ["old_para"], occ["new_para"]):
                ev = "label"
            elif caps and _no_overlap(occ) and all(len(p["old"].split()) >= 2 and len(p["new"].split()) >= 2
                                                   and cnt[(key(p["old"]), key(p["new"]))] >= 2 for p in occ["parts"]):
                ev = "repeat"
            if ev or (title and _no_overlap(occ)):
                occ["pii"], occ["kind0"], occ["kind"] = ev, k, "pii?"
                sig, k = ("pii?",) + tuple(sig[1:3]), "pii?"
        out.append((sig, k, occ))
    return out


def _margin_pii(o, n):
    """页眉页脚里只有姓名不同（例如每页页眉印着保单持有人姓名）：只认“遮掉个人信息后完全一样”这一种，
    产品名、版本号这类页脚文字变化不会被误当成姓名。"""
    return _redacted_same(o, n)


def _pii_resolve(g):
    """跨 case 决定“像姓名的改动”是不是测试数据。"""
    occ = g["occ"]
    ev = {o.get("pii") for o in occ if o.get("pii")}
    vals = {tuple((key(p["old"]), key(p["new"])) for p in o["parts"]) for o in occ}
    same_everywhere = len(occ) >= 2 and len(vals) == 1        # 每个 case 改得一模一样：是真改动，不是测试数据
    if "label" in ev or ("repeat" in ev and not same_everywhere):
        g["kind"], g["why"] = "pii", "个人信息 / 测试数据：遮掉姓名、地址等以后两边完全一样（或同一个姓名在本 case 里统一替换了多处）"
    elif len(occ) >= 2 and len(vals) == len(occ) == len({o["case"] for o in occ}) and all(_no_overlap(o) for o in occ):
        g["kind"], g["why"] = "pii", "个人信息 / 测试数据：同一位置每个 case 的姓名都不同，是测试数据"
    else:
        g["kind"] = Counter(o["kind0"] for o in occ).most_common(1)[0][0]
    for o in occ:
        o["kind"] = g["kind"]


def build(case_items, n_cases):
    """case_items：按 case 顺序排好的 collect() 结果。返回 Difference 列表（含已过滤的）。"""
    G = {}
    for items in case_items:
        for sig, kind, occ in items:
            _add(G, sig, kind, occ)

    diffs = []
    for g in G.values():
        if g["kind"] == "pii?":
            _pii_resolve(g)
        if g["kind"] == "data1" and len(g["occ"]) >= 2:
            vals = {(tuple(key(p["old"]) for p in o["parts"]), tuple(key(p["new"]) for p in o["parts"])) for o in g["occ"]}
            if len(vals) == len(g["occ"]):
                g["kind"] = "data"
                g["why"] = "同一位置在每个 case 里都变了，而且每个 case 的值都不同：是每次生成都会变的值"
        g["filtered"] = g["kind"] in FILTERED
        g["why"] = g.get("why") or g["occ"][0]["why"] or ("" if not g["filtered"] else FILTERED[g["kind"]])
        g["cat"] = CAT[g["kind"]]
        g["cases"] = sorted({o["case"] for o in g["occ"]})
        g["n_cases"] = n_cases
        diffs.append(g)

    first = lambda g: (g["filtered"], g["cases"][0], (g["occ"][0]["pages_old"] or [9999])[0],
                       (g["occ"][0]["rng"][0][0] if g["occ"][0].get("rng") else 0))
    diffs.sort(key=first)
    nk = nf = 0
    for g in diffs:
        if g["filtered"]:
            nf += 1; g["no"] = "F" + str(nf)
        else:
            nk += 1; g["no"] = "D" + str(nk)
    return diffs


def _add(G, sig, kind, occ):
    i = sid(*[str(x) for x in sig])
    if i not in G:
        G[i] = dict(id=i, kind=kind, occ=[], why="")
    G[i]["occ"].append(occ)


def merge_hints(diffs):
    """同一种改动（不看位置）出现在不同地方：建议 AI 看看要不要合并。只是建议，不自动合并。"""
    by = defaultdict(list)
    for g in diffs:
        if g["filtered"] or g.get("covered_by") or g["kind"] in ("scan", "margin", "section_add", "section_del", "pages_add", "pages_del"):
            continue
        o = g["occ"][0]
        k = tuple((mask(key(p["old"])), mask(key(p["new"]))) for p in o["parts"])
        by[k].append(g["id"])
    return [v for v in by.values() if len(v) > 1]


def _nopn(t):
    """页眉页脚归组用：去掉行首行尾的页码，数字当 #。“6 LBE VHIS-FPC V042024H” 和 “LBE VHIS-FPC V042024H” 归成一条。"""
    ws = t.split()
    while len(ws) > 1 and ws[0].isdigit() and len(ws[0]) <= 4:
        ws = ws[1:]
    while len(ws) > 1 and ws[-1].isdigit() and len(ws[-1]) <= 4:
        ws = ws[:-1]
    return mask(key(" ".join(ws)))


SEC_KINDS = ("chg", "add", "del", "num", "section_add", "section_del")
SEC_PAGES = 3     # 同一条款的改动，相邻两处相隔不超过 3 页才合（防止标题没认出来时把半本书合成一条）


def section_merges(diffs):
    """按条款汇总（和同事交付的粒度一致）：同一个条款标题下的内容改动合成一个 Difference。
    只是建议的默认值：AI 可以用 split 拆出来，也可以用 merge 另外合。"""
    groups, cur = [], {}
    for g in diffs:
        if g["filtered"] or g.get("covered_by") or g["kind"] not in SEC_KINDS:
            continue
        o = g["occ"][0]
        sec = key(o.get("section") or "")
        if not sec:
            continue
        page = (o["pages_old"] or o["pages_new"] or [0])[0]
        last = cur.get(sec)
        if last and page - last["page"] <= SEC_PAGES:
            last["ids"].append(g["id"]); last["page"] = page
        else:
            cur[sec] = dict(ids=[g["id"]], page=page)
            groups.append(cur[sec])
    return [x["ids"] for x in groups if len(x["ids"]) > 1]


def _wpages(doc, rngs):
    """改动里的词各在第几页（1 开始）：{页: 词数}。用来判断一处改动是不是落在某个页范围里。"""
    c = Counter()
    for a, b in rngs:
        for k in range(a, b):
            c[str(doc["W"][k][0] + 1)] += 1
    return dict(c)


COVER_GAP = 2       # 同一个版本号出现的页，中间空 2 页以内（标题页、空白页没页脚）也算同一个范围
VERSION_COVERABLE = ("chg", "add", "del", "num", "section_add", "section_del", "data1")
BLOCK_COVERABLE = VERSION_COVERABLE + ("scan",)
BLOCK_SHARE = 0.9   # 一处改动 90% 以上的词在新增 / 删除的页上，就算这几页的内容


def ranges(pages):
    out = []
    for x in sorted(set(pages)):
        if out and x - out[-1][1] <= COVER_GAP + 1:
            out[-1][1] = x
        else:
            out.append([x, x])
    return out


def cover(diffs):
    """同事的交付规则：
    1) 页脚版本号变了的页范围里，其他所有改动都归到这条版本号变化里，不单独截图；
    2) 整页新增 / 删除的那几页里的改动，归到这条整页新增 / 删除里；
    3) 版本号范围以外的改动照常单独交付。
    归进去的不会丢：审核页“没放进交付的”里都列着，写明归到了哪一条。返回归进去的条数。"""
    rules = defaultdict(list)
    for g in diffs:
        if g["filtered"]:
            continue
        for o in g["occ"]:
            if g["kind"] == "margin" and o.get("sub") == "chg":
                o["cover"] = dict(old=ranges(o["pages_old"]), new=ranges(o["pages_new"]))
                rules[o["case"]].append((g["id"], o["cover"], VERSION_COVERABLE, False))
            elif g["kind"] in ("pages_add", "pages_del"):
                o["cover"] = dict(old=ranges(o["cover_old"]), new=ranges(o["cover_new"]))
                rules[o["case"]].append((g["id"], o["cover"], BLOCK_COVERABLE, True))
    inr = lambda x, rs: any(a <= x <= b for a, b in rs)

    def hit(o, kind, cov, kinds, share):
        if kind not in kinds:
            return False
        for side in ("new", "old"):
            rs = cov[side]
            if not rs:
                continue
            wp = o.get("wp_" + side) or {}
            if share and wp:
                tot = sum(wp.values())
                if sum(v for p, v in wp.items() if inr(int(p), rs)) >= BLOCK_SHARE * tot:
                    return True
            elif o["pages_" + side] and all(inr(x, rs) for x in o["pages_" + side]):
                return True
        return False

    n = 0
    for g in diffs:
        if g["filtered"] or g["kind"] in ("margin", "pages_add", "pages_del"):
            continue
        by = None
        for o in g["occ"]:
            h = next((rid for rid, cov, kinds, share in rules.get(o["case"], []) if hit(o, g["kind"], cov, kinds, share)), None)
            if h is None:
                by = None
                break
            by = by or h
        if by:
            g["covered_by"] = by
            n += 1
    for g in diffs:
        g["covers"] = sum(1 for x in diffs if x.get("covered_by") == g["id"])
    return n


def _strip_nums(t):
    return " ".join(w for w in t.split() if not w.isdigit())
