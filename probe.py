#!/usr/bin/env python3
# pdfcmp 摸底脚本：只输出结构和统计数字，不输出任何保单文字、文件名。
# 用法：python probe.py [--old 旧版文件夹] [--new 新版文件夹] [--max 3] [--cases 1,3,5] [--no-tables]
import sys, re, json, time, hashlib, argparse, pathlib, unicodedata, difflib, bisect
from collections import Counter, defaultdict

try:
    import pymupdf as fitz
except ImportError:
    try:
        import fitz
    except ImportError:
        sys.exit("需要 PyMuPDF：pip install pymupdf")

sys.setrecursionlimit(10000)
VERSION = "0.2.0"
EDGE = 0.15                         # 页面上下 15% 内、多页重复的行才算页眉页脚
CASE_RE = re.compile(r"(?i)case[\s_-]*(\d+)")
PAGE_NO = re.compile(r"^(page)?#+((of|/)#+)?$")
_TR = str.maketrans({"\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"', "\u2013": "-", "\u2014": "-",
                     "\u2212": "-", "\u2010": "-", "\u2011": "-", "\u00a0": " ", "\u00ad": None, "\u200b": None, "\ufeff": None})


def pick(title):
    try:
        import tkinter as tk
        from tkinter import filedialog
        r = tk.Tk(); r.withdraw(); r.attributes("-topmost", True)
        p = filedialog.askdirectory(title=title); r.destroy()
        return p
    except Exception:
        return input(title + "：").strip().strip('"')


def cases(folder):
    out = defaultdict(list)
    for p in sorted(pathlib.Path(folder).glob("*.pdf")):
        m = CASE_RE.search(p.name)
        if m:
            out[int(m.group(1))].append(p)
    return out


def norm(s):
    return unicodedata.normalize("NFKC", s).translate(_TR).lower()


def key(s):
    return re.sub(r"\s+", "", norm(s))


def mask(k):
    return re.sub(r"\d", "#", k)


def ranges(ix):
    out, s = [], None
    for k, i in enumerate(ix):
        if s is None: s = i
        if k == len(ix) - 1 or ix[k + 1] != i + 1:
            out.append(str(s + 1) if s == i else f"{s + 1}-{i + 1}"); s = None
    return ",".join(out)


def page_lines(pg):
    W = defaultdict(list)
    for w in pg.get_text("words"):
        W[(w[5], w[6])].append(w)
    L = []
    for ws in W.values():
        ws.sort(key=lambda w: w[7])
        b = (min(w[0] for w in ws), min(w[1] for w in ws), max(w[2] for w in ws), max(w[3] for w in ws))
        L.append((" ".join(w[4] for w in ws), b))
    L.sort(key=lambda t: (round(t[1][1]), t[1][0]))
    return L


def analyze_doc(path, tables):
    t0 = time.time()
    d = fitz.open(str(path))
    pages = []
    for pg in d:
        r = pg.rect
        area = (r.width * r.height) or 1
        txt = pg.get_text("text")
        n = len(txt.strip())
        bad = sum(1 for ch in txt if ch == "\ufffd" or 0xE000 <= ord(ch) <= 0xF8FF)
        cov = 0.0
        for im in pg.get_image_info():
            b = fitz.Rect(im["bbox"]); b.intersect(r)
            if not b.is_empty:
                cov += b.get_area()
        cov = min(1.0, cov / area)
        if n < 30:
            kind = "scan" if cov > 0.5 else "blank"
        else:
            kind = "mixed" if cov > 0.8 else "text"     # mixed：整页图片上叠了文字层（可能是扫描件带 OCR 层）
        p = dict(kind=kind, chars=n, bad=bad, cov=round(cov, 2), w=r.width, h=r.height,
                 rot=pg.rotation, crop=pg.cropbox != pg.mediabox, nimg=len(pg.get_images()),
                 lines=page_lines(pg) if kind in ("text", "mixed") else [], tables=0, twocol=False)
        if tables and kind == "text":
            try:
                p["tables"] = len(pg.find_tables().tables)
            except Exception:
                p["tables"] = -1
        if kind == "text" and p["tables"] == 0:
            p["twocol"] = two_col(p)
        pages.append(p)
    return d, pages, round(time.time() - t0, 1)


def two_col(p):
    w = p["w"]
    L = [b for _, b in p["lines"] if (b[2] - b[0]) < w * 0.45]
    left = [b for b in L if b[2] <= w * 0.55]
    right = [b for b in L if b[0] >= w * 0.45]
    if len(left) < 5 or len(right) < 5:
        return False
    lo = max(min(b[1] for b in left), min(b[1] for b in right))
    hi = min(max(b[3] for b in left), max(b[3] for b in right))
    return hi - lo > p["h"] * 0.2


def ypct(p, b):
    return 100 * ((b[1] + b[3]) / 2) / (p["h"] or 1)


def header_footer(pages):
    # 1) 不限位置，先找多页重复的行（数字当作 #），看它们实际在页面的什么高度
    tp = [p for p in pages if p["lines"]]
    need = max(3, int(len(tp) * 0.2))
    cnt = Counter()
    for p in tp:
        cnt.update({mask(key(t)) for t, _ in p["lines"] if key(t)})
    rep = {g for g, c in cnt.items() if c >= need}
    hist_rep, hist_pn = Counter(), Counter()
    for p in tp:
        for t, b in p["lines"]:
            g = mask(key(t)); y = int(ypct(p, b) // 5) * 5
            if g in rep: hist_rep[y] += 1
            if PAGE_NO.match(g): hist_pn[y] += 1
    # 2) 判定：页面上下 EDGE 以内，且多页重复或只是页码
    st = dict(repeated_kinds=len(rep), repeated_y_pct=dict(sorted(hist_rep.items())),
              pageno_y_pct=dict(sorted(hist_pn.items())), kinds=0, pages_covered=0, lines_removed=0, edge_unrecognized=0)
    used = set()
    for p in pages:
        body, hit = [], False
        for t, b in p["lines"]:
            g, y = mask(key(t)), ypct(p, b)
            edge = y < 100 * EDGE or y > 100 * (1 - EDGE)
            if edge and (g in rep or PAGE_NO.match(g)):
                hit = True; used.add(g); st["lines_removed"] += 1; continue
            if edge and (y < 6 or y > 94):
                st["edge_unrecognized"] += 1
            body.append(t)
        p["body"] = [(key(t), norm(t)) for t in body if key(t)]
        st["pages_covered"] += hit
    st["kinds"] = len(used)
    return st


def doc_stats(pages):
    k = Counter(p["kind"] for p in pages)
    scan = [i for i, p in enumerate(pages) if p["kind"] == "scan"]
    mixed = [i for i, p in enumerate(pages) if p["kind"] == "mixed"]
    n = len(pages)
    return dict(pages=n, text=k["text"], scan=k["scan"], mixed=k["mixed"], blank=k["blank"],
                scan_pages=ranges(scan), mixed_pages=ranges(mixed),
                sizes=dict(Counter(f"{round(p['w'])}x{round(p['h'])}" for p in pages)),
                rotated=sum(1 for p in pages if p["rot"]), cropbox_diff=sum(1 for p in pages if p["crop"]),
                garbled_pages=sum(1 for p in pages if p["chars"] and p["bad"] / p["chars"] > 0.05),
                tables=sum(max(p["tables"], 0) for p in pages),
                table_pages=sum(1 for p in pages if p["tables"] > 0),
                table_errors=sum(1 for p in pages if p["tables"] < 0),
                twocol_pages=sum(1 for p in pages if p["twocol"]),
                lines=sum(len(p["lines"]) for p in pages))


def body(pages):
    return [x for p in pages for x in p.get("body", [])]


# —— 锚点对齐（patience 思路）：两边各只出现一次的行做锚点，锚点之间再细比 ——
def _lis(pairs):
    tails, idx, prev = [], [], [None] * len(pairs)
    for k, (_, j) in enumerate(pairs):
        p = bisect.bisect_left(tails, j)
        if p == len(tails): tails.append(j); idx.append(k)
        else: tails[p] = j; idx[p] = k
        prev[k] = idx[p - 1] if p else None
    out, k = [], idx[-1] if idx else None
    while k is not None:
        out.append(pairs[k]); k = prev[k]
    return out[::-1]


def pdiff(a, b, alo, ahi, blo, bhi, out):
    while alo < ahi and blo < bhi and a[alo] == b[blo]:
        alo += 1; blo += 1
    while alo < ahi and blo < bhi and a[ahi - 1] == b[bhi - 1]:
        ahi -= 1; bhi -= 1
    if alo == ahi or blo == bhi:
        if alo < ahi or blo < bhi: out.append((alo, ahi, blo, bhi))
        return
    ca, cb = Counter(a[alo:ahi]), Counter(b[blo:bhi])
    pos = {b[j]: j for j in range(blo, bhi) if cb[b[j]] == 1}
    pairs = [(i, pos[a[i]]) for i in range(alo, ahi) if ca[a[i]] == 1 and a[i] in pos]
    anchors = _lis(pairs)
    if not anchors:
        if (ahi - alo) * (bhi - blo) > 250000:
            out.append((alo, ahi, blo, bhi)); return
        sm = difflib.SequenceMatcher(None, a[alo:ahi], b[blo:bhi], autojunk=False)
        for t, i1, i2, j1, j2 in sm.get_opcodes():
            if t != "equal": out.append((alo + i1, alo + i2, blo + j1, blo + j2))
        return
    i0, j0 = alo, blo
    for i, j in anchors:
        pdiff(a, b, i0, i, j0, j, out); i0, j0 = i + 1, j + 1
    pdiff(a, b, i0, ahi, j0, bhi, out)


def gaps_stat(A, B):
    a, b = [k for k, _ in A], [k for k, _ in B]
    gaps = []
    pdiff(a, b, 0, len(a), 0, len(b), gaps)
    # 相邻的段合并：中间相同的行 ≤ 1 行时，视为同一处
    merged = []
    for g in gaps:
        if merged and g[0] - merged[-1][1] <= 1 and g[2] - merged[-1][3] <= 1:
            m = merged[-1]; merged[-1] = (m[0], g[1], m[2], g[3])
        else:
            merged.append(g)
    r = dict(line_gaps=len(gaps), gaps=len(merged), wrap_only=0, digits_only=0, reorder=0, real=0,
             real_words=0, real_size={"1-3": 0, "4-20": 0, "21-100": 0, ">100": 0}, pure_add=0, pure_del=0)
    dele, ins = [], []
    for i1, i2, j1, j2 in merged:
        ka, kb = "".join(a[i1:i2]), "".join(b[j1:j2])
        if ka == kb: r["wrap_only"] += 1; continue
        if mask(ka) == mask(kb): r["digits_only"] += 1; continue
        wa = " ".join(t for _, t in A[i1:i2]).split()
        wb = " ".join(t for _, t in B[j1:j2]).split()
        if Counter(wa) == Counter(wb): r["reorder"] += 1; continue
        sm = difflib.SequenceMatcher(None, wa, wb, autojunk=False)
        n = sum(max(x2 - x1, y2 - y1) for t, x1, x2, y1, y2 in sm.get_opcodes() if t != "equal")
        r["real"] += 1; r["real_words"] += n
        r["real_size"]["1-3" if n <= 3 else "4-20" if n <= 20 else "21-100" if n <= 100 else ">100"] += 1
        if i1 == i2: r["pure_add"] += 1
        if j1 == j2: r["pure_del"] += 1
        dele += a[i1:i2]; ins += b[j1:j2]
    r["same_pct"] = round(100 * (len(a) - sum(i2 - i1 for i1, i2, _, _ in gaps)) / max(1, len(a)), 1)
    return r, dele, ins


def classify(lines, own_case, sets_raw, sets_mask):
    others = [c for c in sets_raw if c != own_case]
    if not others:
        return None
    other_raw = set().union(*[sets_raw[c] for c in others])
    other_mask = set().union(*[sets_mask[c] for c in others])
    r = dict(in_other_cases=0, digits_only_diff=0, only_this_case=0)
    for k in lines:
        if k in other_raw: r["in_other_cases"] += 1
        elif mask(k) in other_mask: r["digits_only_diff"] += 1
        else: r["only_this_case"] += 1
    return r


def img_hash(d, pg):
    h = hashlib.sha1()
    for x in sorted(im[0] for im in pg.get_images(full=True)):
        try: h.update(d.extract_image(x)["image"])
        except Exception: pass
    return h.hexdigest()


def scan_compare(do, po, dn, pn):
    so = [i for i, p in enumerate(po) if p["kind"] in ("scan", "mixed")]
    sn = [i for i, p in enumerate(pn) if p["kind"] in ("scan", "mixed")]
    r = dict(old=len(so), new=len(sn), pairs=min(len(so), len(sn)), same_page_no=sum(1 for i, j in zip(so, sn) if i == j),
             same_image_data=0, same_pixels=0, tiny_diff=0, big_diff=0, size_diff=0, diff_area_pct=[])
    for i, j in zip(so, sn):
        if img_hash(do, do[i]) == img_hash(dn, dn[j]):
            r["same_image_data"] += 1
        a = do[i].get_pixmap(dpi=50, colorspace=fitz.csGRAY, alpha=False)
        b = dn[j].get_pixmap(dpi=50, colorspace=fitz.csGRAY, alpha=False)
        if (a.width, a.height) != (b.width, b.height):
            r["size_diff"] += 1; continue
        if a.samples == b.samples:
            r["same_pixels"] += 1; continue
        st, n = a.stride, 0
        x0, y0, x1, y1 = a.width, a.height, -1, -1
        for k, (u, v) in enumerate(zip(a.samples, b.samples)):
            if abs(u - v) > 24:
                n += 1; y, x = divmod(k, st)
                x0, y0, x1, y1 = min(x0, x), min(y0, y), max(x1, x), max(y1, y)
        frac = n / (a.width * a.height)
        if frac < 0.005: r["tiny_diff"] += 1
        else:
            r["big_diff"] += 1
            r["diff_area_pct"].append(round(100 * (x1 - x0 + 1) * (y1 - y0 + 1) / (a.width * a.height), 1))
    return r


def jaccard(a, b):
    return round(len(a & b) / max(1, len(a | b)), 2)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--old"); ap.add_argument("--new")
    ap.add_argument("--max", type=int, default=3)
    ap.add_argument("--cases", help="指定 case 编号，例如 1,3,5")
    ap.add_argument("--no-tables", action="store_true")
    a = ap.parse_args()
    old = a.old or pick("选择【旧版 / 基线】PDF 文件夹")
    new = a.new or pick("选择【新版】PDF 文件夹")
    if not old or not new:
        sys.exit("没选文件夹")
    for f in (old, new):
        if not pathlib.Path(f).is_dir():
            sys.exit("文件夹不存在：" + ("旧版" if f == old else "新版") + "，请检查路径")
    co, cn = cases(old), cases(new)
    both = sorted(set(co) & set(cn))
    out = dict(version=VERSION, pymupdf=getattr(fitz, "VersionBind", "?"),
               folder=dict(old_cases=len(co), new_cases=len(cn), paired=len(both),
                           only_old=len(set(co) - set(cn)), only_new=len(set(cn) - set(co)),
                           multi_file_cases=sum(1 for c in both if len(co[c]) > 1 or len(cn[c]) > 1)),
               cases={})
    print(f"pdfcmp 摸底 {VERSION}｜PyMuPDF {out['pymupdf']}")
    print("文件夹：旧版 {old_cases} 个 case，新版 {new_cases} 个，配上 {paired} 对；只有旧版 {only_old}，只有新版 {only_new}；"
          "同一 case 有多份文件的 {multi_file_cases}".format(**out["folder"]))
    pick_ = [int(x) for x in a.cases.split(",")] if a.cases else both[:a.max]
    pick_ = [c for c in pick_ if c in both]
    if not pick_:
        sys.exit("没有能配对的 case（文件名里要有 Case 编号）")

    D = {}
    for c in pick_:
        do, po, to = analyze_doc(co[c][-1], not a.no_tables)
        dn, pn, tn = analyze_doc(cn[c][-1], not a.no_tables)
        D[c] = [do, po, dn, pn, to, tn, header_footer(po), header_footer(pn)]
    sets = {s: {c: {k for k, _ in body(D[c][1 if s == "old" else 3])} for c in D} for s in ("old", "new")}
    msets = {s: {c: {mask(k) for k in v} for c, v in sets[s].items()} for s in sets}

    for c, (do, po, dn, pn, to, tn, ho, hn) in D.items():
        t0 = time.time()
        g, dele, ins = gaps_stat(body(po), body(pn))
        tc = round(time.time() - t0, 1)
        rec = dict(old=doc_stats(po), new=doc_stats(pn), extract_sec=[to, tn], compare_sec=tc, hf_old=ho, hf_new=hn,
                   diff=g, deleted_lines=classify(dele, c, sets["old"], msets["old"]),
                   inserted_lines=classify(ins, c, sets["new"], msets["new"]), scans=scan_compare(do, po, dn, pn))
        out["cases"]["Case" + str(c)] = rec
        print(f"\n== Case{c} ==")
        for side, s, h in (("旧版", rec["old"], ho), ("新版", rec["new"], hn)):
            print(f"{side}：{s['pages']} 页 / {s['lines']} 行｜文字页 {s['text']}｜扫描页 {s['scan']}（第 {s['scan_pages'] or '-'} 页）"
                  f"｜图片叠文字层 {s['mixed']}（第 {s['mixed_pages'] or '-'} 页）｜空白 {s['blank']}｜乱码页 {s['garbled_pages']}")
            print(f"      页面尺寸 {s['sizes']}｜旋转 {s['rotated']} 页｜裁剪框不同 {s['cropbox_diff']} 页"
                  f"｜表格 {s['tables']} 个 / {s['table_pages']} 页（出错 {s['table_errors']}）｜疑似两栏 {s['twocol_pages']} 页")
            print(f"      多页重复的行 {h['repeated_kinds']} 种，所在高度（页面 %：行数）{h['repeated_y_pct']}")
            print(f"      页码样式的行所在高度 {h['pageno_y_pct']}")
            print(f"      认作页眉页脚 {h['kinds']} 种 / {h['lines_removed']} 行，覆盖 {h['pages_covered']} 页｜最边缘没认出的行 {h['edge_unrecognized']}")
        print(f"用时：取字 {to}s / {tn}s，对比 {tc}s")
        print(f"正文对比：相同 {g['same_pct']}%｜不同的段 {g['gaps']}（合并前 {g['line_gaps']}）")
        print(f"  其中 只是换行 {g['wrap_only']}｜只有数字不同 {g['digits_only']}｜词相同只是顺序不同 {g['reorder']}｜真的有词不同 {g['real']}"
              f"（共 {g['real_words']} 个词；纯新增 {g['pure_add']}，纯删除 {g['pure_del']}）")
        print(f"  真变化的大小（改动词数：段数）{g['real_size']}")
        for nm, x in (("删掉的行", rec["deleted_lines"]), ("新加的行", rec["inserted_lines"])):
            if x: print(f"  {nm}：其他 case 也有 {x['in_other_cases']}｜只有数字不同 {x['digits_only_diff']}｜只在本 case {x['only_this_case']}")
        s = rec["scans"]
        print(f"扫描页（含图片叠文字层）：旧 {s['old']} / 新 {s['new']}，配对 {s['pairs']}（页码相同 {s['same_page_no']}）｜图片数据相同 {s['same_image_data']}"
              f"｜像素相同 {s['same_pixels']}｜微小差异 {s['tiny_diff']}｜明显差异 {s['big_diff']}（差异区域占页面 % {s['diff_area_pct']}）｜尺寸不同 {s['size_diff']}")

    if len(D) > 1:
        cs = list(D)
        print("\n各 case 正文重合度（0~1，越高说明模板越像）：")
        out["similarity"] = {}
        for s in ("old", "new"):
            m = {f"Case{x}-Case{y}": jaccard(sets[s][x], sets[s][y]) for i, x in enumerate(cs) for y in cs[i + 1:]}
            out["similarity"][s] = m
            print(f"  {'旧版' if s == 'old' else '新版'}：" + "，".join(f"{k} {v}" for k, v in m.items()))
    else:
        print("\n只有 1 个 case，看不了跨 case 的情况。放 3 个以上 case（最好不同产品 / 保障组合）再跑一次。")

    for d in D.values():
        d[0].close(); d[2].close()
    f = pathlib.Path.home() / ".pdfcmp_probe" / "probe.json"
    f.parent.mkdir(exist_ok=True)
    f.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\n已写入 {f}")
    print("上面的输出和 probe.json 里只有页数、行数、页码和比例，没有保单文字和文件名，可以直接发给我。")


if __name__ == "__main__":
    main()
