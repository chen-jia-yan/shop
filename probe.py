#!/usr/bin/env python3
# pdfcmp 摸底脚本：只输出结构和统计数字，不输出任何保单文字、文件名。
# python probe.py --max 3
# 用法：python probe.py [--old 旧版文件夹] [--new 新版文件夹] [--max 3] [--cases 1,3,5] [--no-tables]
import sys, re, json, time, hashlib, argparse, pathlib, unicodedata, difflib
from collections import Counter, defaultdict

try:
    import fitz
except ImportError:
    sys.exit("需要 PyMuPDF：pip install pymupdf")

VERSION = "0.1.0"
MARGIN = 0.08                       # 页面上下 8% 算页眉页脚区
CASE_RE = re.compile(r"(?i)case[\s_-]*(\d+)")
PAGE_NO = re.compile(r"^(page)?#+((of|/)#+)?$")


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


def key(s):
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", s).lower())


def mask(k):
    return re.sub(r"\d", "#", k)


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


def header_footer(pages):
    sig, per = Counter(), []
    for p in pages:
        s = set()
        for t, b in p["lines"]:
            c = (b[1] + b[3]) / 2
            if c < p["h"] * MARGIN or c > p["h"] * (1 - MARGIN):
                s.add((mask(key(t)), int(c // 6)))
        per.append(s); sig.update(s)
    tp = sum(1 for p in pages if p["lines"])
    need = max(3, int(tp * 0.2))
    rep = {g for g, c in sig.items() if c >= need}
    st = dict(kinds=len(rep), pages_covered=0, page_no_lines=0, margin_unrecognized=0)
    for p in pages:
        body, hit = [], False
        for t, b in p["lines"]:
            c = (b[1] + b[3]) / 2
            if c < p["h"] * MARGIN or c > p["h"] * (1 - MARGIN):
                g = (mask(key(t)), int(c // 6))
                if PAGE_NO.match(g[0]):
                    st["page_no_lines"] += 1; hit = True; continue
                if g in rep:
                    hit = True; continue
                st["margin_unrecognized"] += 1
            body.append(t)
        p["body"] = [key(t) for t in body if key(t)]
        st["pages_covered"] += hit
    return st


def doc_stats(pages):
    k = Counter(p["kind"] for p in pages)
    scan = [i for i, p in enumerate(pages) if p["kind"] == "scan"]
    n = len(pages)
    return dict(pages=n, text=k["text"], scan=k["scan"], mixed=k["mixed"], blank=k["blank"],
                scan_at_tail=bool(scan) and scan == list(range(n - len(scan), n)),
                scan_first=(scan[0] + 1) if scan else None,
                garbled_pages=sum(1 for p in pages if p["chars"] and p["bad"] / p["chars"] > 0.05),
                tables=sum(max(p["tables"], 0) for p in pages),
                table_pages=sum(1 for p in pages if p["tables"] > 0),
                table_errors=sum(1 for p in pages if p["tables"] < 0),
                twocol_pages=sum(1 for p in pages if p["twocol"]))


def body_keys(pages):
    return [k for p in pages for k in p.get("body", [])]


def all_keys(pages):
    return [key(t) for p in pages for t, _ in p["lines"] if key(t)]


def diff_stat(a, b):
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    ops = [o for o in sm.get_opcodes() if o[0] != "equal"]
    same = sum(o[2] - o[1] for o in sm.get_opcodes() if o[0] == "equal")
    dele = [a[i] for o in ops for i in range(o[1], o[2])]
    ins = [b[j] for o in ops for j in range(o[3], o[4])]
    return dict(segments=len(ops), same_pct=round(100 * same / max(1, len(a)), 1),
                deleted=len(dele), inserted=len(ins)), dele, ins


def classify(lines, own_case, sets_raw, sets_mask):
    other_raw = set().union(*[s for c, s in sets_raw.items() if c != own_case]) if len(sets_raw) > 1 else set()
    other_mask = set().union(*[s for c, s in sets_mask.items() if c != own_case]) if len(sets_mask) > 1 else set()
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
    so = [i for i, p in enumerate(po) if p["kind"] == "scan"]
    sn = [i for i, p in enumerate(pn) if p["kind"] == "scan"]
    r = dict(old=len(so), new=len(sn), pairs=min(len(so), len(sn)), same_image_data=0, same_pixels=0,
             tiny_diff=0, big_diff=0, size_diff=0, diff_area_pct=[])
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
        po_path, pn_path = co[c][-1], cn[c][-1]
        do, po, to = analyze_doc(po_path, not a.no_tables)
        dn, pn, tn = analyze_doc(pn_path, not a.no_tables)
        D[c] = (do, po, dn, pn, to, tn)

    for c, (do, po, dn, pn, to, tn) in D.items():
        ho, hn = header_footer(po), header_footer(pn)
        D[c] = D[c] + (ho, hn)
    sets = {s: {c: set(body_keys(D[c][1 if s == "old" else 3])) for c in D} for s in ("old", "new")}
    msets = {s: {c: {mask(k) for k in v} for c, v in sets[s].items()} for s in sets}

    for c, (do, po, dn, pn, to, tn, ho, hn) in D.items():
        t0 = time.time()
        body, dele, ins = diff_stat(body_keys(po), body_keys(pn))
        raw, _, _ = diff_stat(all_keys(po), all_keys(pn))
        rec = dict(old=doc_stats(po), new=doc_stats(pn), extract_sec=[to, tn], hf_old=ho, hf_new=hn,
                   diff_body=body, diff_with_hf=raw,
                   deleted_lines=classify(dele, c, sets["old"], msets["old"]),
                   inserted_lines=classify(ins, c, sets["new"], msets["new"]),
                   scans=scan_compare(do, po, dn, pn))
        rec["compare_sec"] = round(time.time() - t0, 1)
        out["cases"]["Case" + str(c)] = rec
        print(f"\n== Case{c} ==")
        for side, s, h in (("旧版", rec["old"], ho), ("新版", rec["new"], hn)):
            print(f"{side}：{s['pages']} 页｜文字页 {s['text']}，扫描页 {s['scan']}（从第 {s['scan_first']} 页起，都在末尾：{'是' if s['scan_at_tail'] else '否'}），"
                  f"图片叠文字层 {s['mixed']}，空白 {s['blank']}｜乱码页 {s['garbled_pages']}")
            print(f"      页眉页脚 {h['kinds']} 种，覆盖 {h['pages_covered']} 页｜页码行 {h['page_no_lines']}｜边缘没认出的行 {h['margin_unrecognized']}"
                  f"｜表格 {s['tables']} 个 / {s['table_pages']} 页（出错 {s['table_errors']}）｜疑似两栏 {s['twocol_pages']} 页")
        print(f"用时：取字 {to}s / {tn}s，对比 {rec['compare_sec']}s")
        b, r = body, raw
        print(f"正文对比（去掉页眉页脚）：相同 {b['same_pct']}%｜不同的段 {b['segments']}｜删 {b['deleted']} 行，加 {b['inserted']} 行")
        print(f"不去页眉页脚：不同的段 {r['segments']}｜删 {r['deleted']} 行，加 {r['inserted']} 行")
        for nm, x in (("删掉的行", rec["deleted_lines"]), ("新加的行", rec["inserted_lines"])):
            print(f"  {nm}：其他 case 也有 {x['in_other_cases']}｜只有数字不同 {x['digits_only_diff']}｜只在本 case {x['only_this_case']}")
        s = rec["scans"]
        print(f"扫描页：旧 {s['old']} / 新 {s['new']}，配对 {s['pairs']}｜图片数据相同 {s['same_image_data']}｜像素相同 {s['same_pixels']}"
              f"｜微小差异 {s['tiny_diff']}｜明显差异 {s['big_diff']}（差异区域占页面 % {s['diff_area_pct']}）｜尺寸不同 {s['size_diff']}")

    if len(D) > 1:
        cs = list(D)
        print("\n各 case 正文重合度（0~1，越高说明模板越像）：")
        out["similarity"] = {}
        for s in ("old", "new"):
            m = {f"Case{x}-Case{y}": jaccard(sets[s][x], sets[s][y]) for i, x in enumerate(cs) for y in cs[i + 1:]}
            out["similarity"][s] = m
            print(f"  {'旧版' if s == 'old' else '新版'}：" + "，".join(f"{k} {v}" for k, v in m.items()))

    for d in D.values():
        d[0].close(); d[2].close()
    f = pathlib.Path.home() / ".pdfcmp_probe" / "probe.json"
    f.parent.mkdir(exist_ok=True)
    f.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\n已写入 {f}")
    print("上面的输出和 probe.json 里只有页数、行数和比例，没有保单文字和文件名，可以直接发给我。")


if __name__ == "__main__":
    main()
