# 产物：交付文档.docx、交付文档.xlsx（只写审核页里“确认交付”的 Difference）
import re, struct
from ai import final_list, SHOTS_PER_DIFF

CAT_EN = {"chg": "Content changed", "add": "Added in new version", "del": "Missing in new version", "num": "Number changed",
          "section_add": "New section", "section_del": "Section removed", "margin": "Version code / header / footer",
          "scan": "Scanned page changed", "data1": "Date / number (to confirm)", "data": "Generated value",
          "moved": "Moved", "reorder": "Reading order", "wrap": "Line break only", "punct": "Punctuation only",
          "pages_add": "Pages added in new version", "pages_del": "Pages removed in new version"}
_BAD = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
IMG_H = 15.2      # Word 里整页截图的高度（cm）：横版 A4 去掉页边距和标题后能放下，两页并排
IMG_W = 13.4      # 每张最宽（cm）


def _png_size(p):
    with open(p, "rb") as f:
        h = f.read(24)
    return struct.unpack(">II", h[16:24])


def _cases(g):
    return ", ".join("Case" + str(c) for c in g["cases"])


def _pages(o, side):
    ps = o["pages_" + side]
    return ("p." + ", ".join(str(x) for x in ps[:4]) + (" …" if len(ps) > 4 else "")) if ps else "-"


def _rng(rs):
    return ", ".join(f"{a}-{b}" if a != b else str(a) for a, b in rs) or "-"


def auto_title(g):
    o = g["occ"][0]
    sec = (o.get("section") or "").strip()
    if g["kind"] == "margin":
        return "Version code is different"
    if g["kind"] in ("pages_add", "pages_del"):
        return "Pages added in new version" if g["kind"] == "pages_add" else "Pages removed in new version"
    base = {"add": "is added", "del": "is missing in new version", "section_add": "is added (new section)",
            "section_del": "is missing in new version", "num": "amount / number is different"}.get(g["kind"], "is different")
    return f"{sec[:60]} {base}" if sec else f"Content {base}"


def auto_desc(state, g):
    o = g["occ"][0]
    if g["kind"] == "margin":
        c = o.get("cover") or {}
        return f"Version code “{o['old']}” → “{o['new']}” (new p.{_rng(c.get('new', []))}). Other differences on these pages are caused by the version change."
    if g["kind"] in ("pages_add", "pages_del"):
        return (_cover_lines(state, g) or [""])[0]
    ps = [p for m in [g] + g.get("merged", []) for p in m["occ"][0]["parts"]][:6]
    if not ps:
        return ""
    s = "; ".join((f"added “{p['new'][:120]}”" if not p["old"] else f"removed “{p['old'][:120]}”" if not p["new"]
                   else f"“{p['old'][:120]}” → “{p['new'][:120]}”") for p in ps)
    return s + ". Please confirm."


def texts(state, g):
    """标题、说明：审核页里人工改过的 > AI 写的 > 工具自动生成的。返回 (title, desc, 来源)。"""
    E = state.get("edits", {})
    t, d = E.get("title", {}).get(g["id"]), E.get("desc", {}).get(g["id"])
    src = E.get("text_src", {}).get(g["id"]) or ("AI " if (t or d) else "工具自动")
    return (t or auto_title(g)), (d or auto_desc(state, g)), src


def deliver(state):
    """(确认交付的, 还没确认的, 没放进交付的[(g, 原因)])。Word 只写第一组。"""
    human = state.get("edits", {}).get("human", {})
    inc, out = final_list(state)
    return [g for g in inc if human.get(g["id"]) == "include"], [g for g in inc if not human.get(g["id"])], out


def pairs_of(state, g):
    """这个 Difference 在 Word 里要放的截图组：[(说明, {old, new})]。组头 → 整页增删的第二组 → 合并进来的前几处 → 人工添加的。"""
    o = g["occ"][0]
    out = [("", o.get("shot") or {})]
    if o.get("shot2"):
        out.append(("", o["shot2"]))
    for m in g.get("merged", [])[:SHOTS_PER_DIFF - 1]:
        mo = m["occ"][0]
        out.append((f"Also at: old {_pages(mo, 'old')} | new {_pages(mo, 'new')}", mo.get("shot") or {}))
    for k, x in enumerate(state.get("edits", {}).get("extra", {}).get(g["id"], [])):
        out.append((x.get("label") or "Added screenshot", x.get("shot") or {}))
    return out


def _full_list(s):
    """一边的整页图：跨页时有两张。没有整页图的（旧数据）退回局部图。"""
    if s.get("full"):
        return s["full"]
    return [dict(png=s["png"], page=s.get("page"))] if s.get("png") else []


def write_docx(state, path, shot_dir, items):
    from docx import Document
    from docx.shared import Pt, Cm
    from docx.enum.section import WD_ORIENT
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml.ns import qn
    from docx.oxml import OxmlElement

    doc = Document()
    sec = doc.sections[0]
    sec.orientation = WD_ORIENT.LANDSCAPE
    sec.page_width, sec.page_height = Cm(29.7), Cm(21.0)
    sec.left_margin = sec.right_margin = Cm(1.0)
    sec.top_margin = sec.bottom_margin = Cm(0.8)
    st = doc.styles["Normal"]
    st.font.size = Pt(6.5)
    st.font.name = "Arial"
    st.element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:eastAsia"), "Microsoft YaHei")
    doc.styles["Heading 1"].font.size = Pt(10)
    doc.styles["Heading 2"].font.size = Pt(8.5)

    doc.add_heading("Policy document comparison", level=1)
    doc.add_paragraph(f"Cases compared: {len(state['cases'])}    Differences: {len(items)}")
    for n, g in enumerate(items, 1):
        o = g["occ"][0]
        title, desc, _ = texts(state, g)
        h = doc.add_heading(f"Difference {n}: {title}", level=2)
        h.paragraph_format.page_break_before = True
        h.paragraph_format.keep_with_next = True
        lines = [desc, f"Sample case: {_cases(g)}",
                 f"Location: old {_pages(o, 'old')} | new {_pages(o, 'new')}" + (f"    Section: {o['section']}" if o.get("section") else "")]
        lines += _cover_lines(state, g) + ["Also at: " + x for x in _also(g)[SHOTS_PER_DIFF - 1:]]
        for line in lines:
            p = doc.add_paragraph(line)
            p.paragraph_format.keep_with_next = True
            p.paragraph_format.space_after = Pt(1)
        for k, (label, sh) in enumerate(pairs_of(state, g)):
            fo, fn = _full_list(sh.get("old") or {}), _full_list(sh.get("new") or {})
            for j in range(max(len(fo), len(fn), 1)):
                if k or j:                       # 第二组起另起一页，写明是哪一组
                    hp = doc.add_paragraph(f"Difference {n} (continued){': ' + label if label else ''}")
                    hp.paragraph_format.page_break_before = True
                    hp.paragraph_format.keep_with_next = True
                t = doc.add_table(rows=2, cols=2)
                t.style = "Table Grid"
                t.autofit = False
                for col, side, lab, fl in ((0, "old", "Old (baseline)", fo), (1, "new", "New", fn)):
                    s = sh.get(side) or {}
                    f = fl[j] if j < len(fl) else None
                    cap = f"{lab} · Case{o['case']} · " + (f"p.{f['page']}" if f and f.get("page") else "-") + (f" · {s['note']}" if s.get("note") and j == 0 else "")
                    t.cell(0, col).text = cap
                    cell = t.cell(1, col)
                    for c in (t.cell(0, col), cell):
                        c.width = Cm(13.85)
                    cell.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
                    if f and (shot_dir / f["png"]).exists():
                        w, hgt = _png_size(shot_dir / f["png"])
                        width = min(IMG_W, IMG_H * w / hgt)
                        cell.paragraphs[0].add_run().add_picture(str(shot_dir / f["png"]), width=Cm(width))
                    else:
                        cell.paragraphs[0].add_run(s.get("note") or "No screenshot")
                for row in t.rows:
                    row._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))
    doc.save(str(path))


def write_xlsx(state, path, items, pending, out):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font
    clean = lambda s: _BAD.sub("", str(s or ""))
    ch = lambda o: "\n".join(f"“{p['old']}” → “{p['new']}”" for p in o["parts"][:20])
    note = state.get("edits", {}).get("note", {})
    wb = Workbook()
    ws = wb.active
    ws.title = "Differences"
    ws.append(["No.", "Category", "Title", "Description", "Sample case", "Old page", "New page", "Section", "Changes (old → new)", "Reviewer note"])
    for n, g in enumerate(items, 1):
        o = g["occ"][0]
        t, d, _ = texts(state, g)
        extra = "".join("\nAlso at: " + x for x in _also(g)) + "".join("\n" + x for x in _cover_lines(state, g))
        ws.append([n, CAT_EN.get(g["kind"], g["kind"]), clean(t), clean(d), _cases(g), _pages(o, "old"), _pages(o, "new"),
                   clean(o.get("section")), clean(ch(o) + extra), clean(note.get(g["id"]))])
    ws2 = wb.create_sheet("Not delivered")
    ws2.append(["Ref", "Reason", "Sample case", "Old page", "New page", "Changes (old → new)", "Reviewer note"])
    for g in pending:
        o = g["occ"][0]
        ws2.append([g["no"], "Not confirmed in review page", _cases(g), _pages(o, "old"), _pages(o, "new"), clean(ch(o)), clean(note.get(g["id"]))])
    for g, why in out:
        o = g["occ"][0]
        ws2.append([g["no"], clean(why), _cases(g), _pages(o, "old"), _pages(o, "new"), clean(ch(o)), clean(note.get(g["id"]))])
    for w, widths in ((ws, (6, 22, 40, 70, 18, 10, 10, 30, 70, 30)), (ws2, (8, 50, 18, 10, 10, 70, 30))):
        for col, width in zip("ABCDEFGHIJ", widths):
            w.column_dimensions[col].width = width
        for row in w.iter_rows():
            for c in row:
                c.alignment = Alignment(wrap_text=True, vertical="top")
        for c in w[1]:
            c.font = Font(bold=True)
    wb.save(str(path))


def _also(g):
    """合并进来的其他位置：每处一行“旧版页 / 新版页：旧 → 新”。"""
    out = []
    for m in g.get("merged", []):
        o = m["occ"][0]
        p = o["parts"][0] if o["parts"] else {"old": "", "new": ""}
        out.append(f"old {_pages(o, 'old')} | new {_pages(o, 'new')}: “{p['old'][:80]}” → “{p['new'][:80]}”")
    return out


def _cover_lines(state, g):
    """版本号 / 整页增删的 Difference：写明页范围，以及这个范围里归进来的其他改动有几处。"""
    o = g["occ"][0]
    c = o.get("cover")
    if not c:
        return []
    n = sum(1 for x in state["diffs"] if x.get("covered_by") == g["id"])
    if g["kind"] == "margin":
        line = f"Page range: old p.{_rng(c['old'])} | new p.{_rng(c['new'])}."
    elif g["kind"] == "pages_add":
        line = f"Added pages: new p.{_rng(c['new'])} (inserted before old p.{o['pages_old'][0]})."
    else:
        line = f"Removed pages: old p.{_rng(c['old'])} (were before new p.{o['pages_new'][0]})."
    if n:
        line += f" {n} other change(s) on these pages are included in this difference (see Excel sheet “Not delivered”)."
    return [line]
