# 产物：审核页（差异汇总.html）、交付文档.docx、交付文档.xlsx
import re, html, struct
from ai import final_list, problems, SHOTS_PER_DIFF

CAT_EN = {"chg": "Content changed", "add": "Added in new version", "del": "Missing in new version", "num": "Number changed",
          "section_add": "New section", "section_del": "Section removed", "margin": "Header / footer / version code",
          "scan": "Scanned page changed", "data1": "Date / number (to confirm)", "data": "Generated value",
          "moved": "Moved", "reorder": "Reading order", "wrap": "Line break only", "punct": "Punctuation only"}
_BAD = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


def _png_size(p):
    with open(p, "rb") as f:
        h = f.read(24)
    return struct.unpack(">II", h[16:24])


def _cases(g):
    return ", ".join("Case" + str(c) for c in g["cases"])


def _pages(o, side):
    ps = o["pages_" + side]
    return ("p." + ", ".join(str(x) for x in ps[:4]) + (" …" if len(ps) > 4 else "")) if ps else "-"


def _texts(state, g):
    E = state.get("edits", {})
    return E.get("title", {}).get(g["id"], ""), E.get("desc", {}).get(g["id"], "")


def _shot_flag(state, g):
    v = state.get("edits", {}).get("shot_ok", {}).get(g["id"])
    return None if v is True or v is None else str(v)


def write_docx(state, path, shot_dir):
    from docx import Document
    from docx.shared import Pt, Cm
    from docx.enum.section import WD_ORIENT
    from docx.oxml.ns import qn
    from docx.oxml import OxmlElement

    items, _ = final_list(state)
    doc = Document()
    sec = doc.sections[0]
    sec.orientation = WD_ORIENT.LANDSCAPE
    sec.page_width, sec.page_height = Cm(29.7), Cm(21.0)
    sec.left_margin = sec.right_margin = Cm(1.2)
    sec.top_margin = sec.bottom_margin = Cm(1.0)
    st = doc.styles["Normal"]
    st.font.size = Pt(6.5)
    st.font.name = "Arial"
    st.element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:eastAsia"), "Microsoft YaHei")
    doc.styles["Heading 1"].font.size = Pt(10)
    doc.styles["Heading 2"].font.size = Pt(8.5)

    doc.add_heading("Policy document comparison", level=1)
    doc.add_paragraph(f"Cases compared: {len(state['cases'])}    Differences: {len(items)}")
    last_grp = None
    for n, g in enumerate(items, 1):
        gl = _group(state, g)
        new_grp = bool(gl) and gl != last_grp
        if new_grp:                      # 分组标题和这一组第一个 Difference 在同一页开头
            hh = doc.add_heading(gl, level=1)
            hh.paragraph_format.page_break_before = True
            hh.paragraph_format.keep_with_next = True
            last_grp = gl
        o = g["occ"][0]
        title, desc = _texts(state, g)
        h = doc.add_heading(f"Difference {n}: {title}", level=2)
        h.paragraph_format.page_break_before = not new_grp
        h.paragraph_format.keep_with_next = True
        for line in [desc,
                     f"Category: {CAT_EN.get(g['kind'], g['kind'])}    Sample case: {_cases(g)} ({len(g['cases'])}/{g['n_cases']})",
                     f"Location: old {_pages(o, 'old')} | new {_pages(o, 'new')}" + (f"    Section: {o['section']}" if o.get("section") else "")
                     ] + ["Also at: " + x for x in _also(g)]:
            p = doc.add_paragraph(line)
            p.paragraph_format.keep_with_next = True
            p.paragraph_format.space_after = Pt(2)
        flag = _shot_flag(state, g)
        if flag:
            doc.add_paragraph("Screenshot needs manual check: " + flag).paragraph_format.keep_with_next = True
        members = [g] + g.get("merged", [])[:SHOTS_PER_DIFF - 1]
        for k, m in enumerate(members):
            mo = m["occ"][0]
            sh = mo.get("shot") or {}
            if k:                            # 同一条款的第 2、3、4 处：另起一页，标题写明是第几处
                hp = doc.add_paragraph(f"Difference {n} (continued, {k + 1}/{len(members)}): old {_pages(mo, 'old')} | new {_pages(mo, 'new')}")
                hp.paragraph_format.page_break_before = True
                hp.paragraph_format.keep_with_next = True
            t = doc.add_table(rows=2, cols=2)
            t.style = "Table Grid"
            t.autofit = False
            for col, side, label in ((0, "old", "Old (baseline)"), (1, "new", "New")):
                s = sh.get(side) or {}
                cap = f"{label} · Case{mo['case']} · " + (f"p.{s['page']}" if s.get("page") else "-") + (f" · {s['note']}" if s.get("note") else "")
                t.cell(0, col).text = cap
                cell = t.cell(1, col)
                for c in (t.cell(0, col), cell):
                    c.width = Cm(13.6)
                if s.get("png") and (shot_dir / s["png"]).exists():
                    w, hgt = _png_size(shot_dir / s["png"])
                    width = 13.2 if hgt / w * 13.2 <= 14.5 else 14.5 * w / hgt
                    cell.paragraphs[0].add_run().add_picture(str(shot_dir / s["png"]), width=Cm(width))
                else:
                    cell.paragraphs[0].add_run(s.get("note") or "No screenshot")
            for row in t.rows:
                trPr = row._tr.get_or_add_trPr()
                trPr.append(OxmlElement("w:cantSplit"))
        if len(g.get("merged", [])) >= SHOTS_PER_DIFF:
            doc.add_paragraph(f"Screenshots show the first {SHOTS_PER_DIFF} places; other places are listed under “Also at”.")
    doc.save(str(path))


def write_xlsx(state, path):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font
    items, out = final_list(state)
    clean = lambda s: _BAD.sub("", str(s or ""))
    wb = Workbook()
    ws = wb.active
    ws.title = "Differences"
    ws.append(["No.", "Group", "Category", "Title", "Description", "Sample case", "Old page", "New page", "Section", "Changes (old → new)"])
    for n, g in enumerate(items, 1):
        o = g["occ"][0]
        t, d = _texts(state, g)
        ch = "\n".join(f"“{p['old']}” → “{p['new']}”" for p in o["parts"][:20])
        ch += "".join("\nAlso at: " + x for x in _also(g))
        ws.append([n, clean(_group(state, g)), CAT_EN.get(g["kind"], g["kind"]), clean(t), clean(d), _cases(g), _pages(o, "old"), _pages(o, "new"),
                   clean(o.get("section")), clean(ch)])
    ws2 = wb.create_sheet("Not delivered")
    ws2.append(["Ref", "Reason", "Sample case", "Changes (old → new)"])
    for g, why in out:
        o = g["occ"][0]
        ws2.append([g["no"], clean(why), _cases(g), clean("\n".join(f"“{p['old']}” → “{p['new']}”" for p in o["parts"][:10]))])
    for w in (ws, ws2):
        for col, width in zip("ABCDEFGHIJ", (6, 20, 22, 40, 70, 18, 10, 10, 30, 70)):
            w.column_dimensions[col].width = width
        for row in w.iter_rows():
            for c in row:
                c.alignment = Alignment(wrap_text=True, vertical="top")
        for c in w[1]:
            c.font = Font(bold=True)
    wb.save(str(path))


_CSS = """body{font:14px/1.55 -apple-system,'Segoe UI','Microsoft YaHei',sans-serif;margin:0;background:#f6f5f2;color:#222}
main{max-width:1500px;margin:0 auto;padding:24px}h1{font-size:22px}h2{font-size:17px;margin-top:32px}
.card{background:#fff;border:1px solid #ddd;padding:14px 16px;margin:14px 0}.t{font-weight:600;font-size:15px}
.meta{color:#666;font-size:12px}.pair{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-top:8px}
.pair img{width:100%;border:1px solid #ccc}.cap{font-size:12px;color:#555;margin-bottom:3px}
table{border-collapse:collapse;width:100%;font-size:13px}td,th{border:1px solid #ddd;padding:4px 6px;vertical-align:top;text-align:left}
.bad{background:#fdecea;border-color:#e0a39d}.ok{background:#eaf6ec;border-color:#9ccaa4}del{background:#fde2e0}ins{background:#dff3e2;text-decoration:none}
details{margin:6px 0}summary{cursor:pointer}"""


def _e(s):
    return html.escape(str(s or ""))


def _changes(o):
    rows = "".join(f"<tr><td><del>{_e(p['old']) or '（无）'}</del></td><td><ins>{_e(p['new']) or '（无）'}</ins></td></tr>" for p in o["parts"][:30])
    return f"<table><tr><th>旧版</th><th>新版</th></tr>{rows}</table>" if rows else ""


def _pair(o):
    sh = o.get("shot") or {}
    cells = []
    for side, label in (("old", "旧版（基线）"), ("new", "新版")):
        s = sh.get(side) or {}
        img = f"<img src='.pdfcmp/shots/{_e(s['png'])}'>" if s.get("png") else f"<div class='meta'>{_e(s.get('note') or '没有截图')}</div>"
        cells.append(f"<div><div class='cap'>{label} · Case{o['case']} · 第 {_e(s.get('page') or '-')} 页 {_e(s.get('note'))}</div>{img}</div>")
    return "<div class='pair'>" + "".join(cells) + "</div>"


def write_html(state, path):
    items, out = final_list(state)
    P = problems(state)
    E = state.get("edits", {})
    h = [f"<!doctype html><meta charset='utf-8'><title>差异汇总</title><style>{_CSS}</style><main>",
         "<h1>差异汇总</h1>", f"<p class='meta'>{len(state['cases'])} 个 case ｜ 交付 {len(items)} 条 ｜ 未交付 {len(out)} 条 ｜ 工具版本 {_e(state['version'])}</p>"]
    h.append("<div class='card " + ("bad" if P else "ok") + "'>" + ("<b>还不是最终版：</b><ul>" + "".join(f"<li>{_e(x)}</li>" for x in P[:40]) + "</ul>"
             if P else "<b>验收通过：</b>自检、AI 判断、截图核对都已完成。") + "</div>")
    h.append("<h2>交付的差异</h2>")
    for n, g in enumerate(items, 1):
        o = g["occ"][0]
        t, d = _texts(state, g)
        flag = _shot_flag(state, g)
        h.append(f"<div class='card'><div class='t'>Difference {n}（{_e(g['no'])}）：{_e(t) or '（还没写标题）'}</div>"
                 f"<div>{_e(d)}</div><div class='meta'>{_e(g['cat'])} ｜ {_cases(g)}（{len(g['cases'])}/{g['n_cases']} 个 case）｜ 旧版 {_pages(o, 'old')} ｜ 新版 {_pages(o, 'new')}"
                 f"{' ｜ ' + _e(o['section']) if o.get('section') else ''} ｜ id {g['id']}</div>"
                 + (f"<div class='meta' style='color:#b00'>截图需人工核对：{_e(flag)}</div>" if flag else "")
                 + "".join(f"<div class='meta'>也在：{_e(x)}</div>" for x in _also(g))
                 + _changes(o) + _pair(o)
                 + "".join(_changes(m["occ"][0]) + _pair(m["occ"][0]) for m in g.get("merged", [])[:SHOTS_PER_DIFF - 1]) + "</div>")
    if out:
        h.append("<h2>没放进交付的</h2><p class='meta'>觉得不对，告诉 AI“把 Fx / Dx 加回来”。</p>")
        for g, why in out:
            o = g["occ"][0]
            h.append(f"<details><summary>{_e(g['no'])} ｜ {_e(why)} ｜ {_cases(g)} ｜ 旧版 {_pages(o, 'old')}</summary>"
                     f"<div class='card'>{_changes(o)}{_pair(o)}</div></details>")
    h.append("<h2>自检</h2><table><tr><th>Case</th><th>拼回新版</th><th>旧版词数</th><th>相同</th><th>各类差异涉及的词</th></tr>")
    for c, ck in state["checks"].items():
        h.append(f"<tr><td>Case{c}</td><td>{'通过' if ck['ok'] else '不通过'}</td><td>{ck['words_old']}</td><td>{ck['words_equal']}</td><td>{_e(ck['words_by_kind'])}</td></tr>")
    h.append("</table></main>")
    path.write_text("".join(h), encoding="utf-8")


def _also(g):
    """合并进来的其他位置：每处一行“旧版页 / 新版页：旧 → 新”。"""
    out = []
    for m in g.get("merged", []):
        o = m["occ"][0]
        p = o["parts"][0] if o["parts"] else {"old": "", "new": ""}
        out.append(f"old {_pages(o, 'old')} | new {_pages(o, 'new')}: “{p['old'][:80]}” → “{p['new'][:80]}”")
    return out


def _group(state, g):
    return state.get("edits", {}).get("group", {}).get(g["id"], "")
