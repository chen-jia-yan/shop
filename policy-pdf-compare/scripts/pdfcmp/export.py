# 产物：审核页（本机服务现场生成，可交互）和 交付文档.docx（用户在审核页确认后点按钮生成）
import re, html, struct
from ai import final_list, problems, progress, SHOTS_PER_DIFF
from common import read_json

CAT_EN = {"chg": "Content changed", "add": "Added in new version", "del": "Missing in new version", "num": "Number changed",
          "section_add": "New section", "section_del": "Section removed", "margin": "Header / footer / version code",
          "scan": "Scanned page changed", "data1": "Date / number (to confirm)", "data": "Generated value",
          "moved": "Moved", "reorder": "Reading order", "wrap": "Line break only", "punct": "Punctuation only",
          "pages_add": "Pages added in new version", "pages_del": "Pages removed in new version"}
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
    t, d = E.get("title", {}).get(g["id"], ""), E.get("desc", {}).get(g["id"], "")
    if not t:                                   # 用户在审核页加回来、AI 还没写的：用工具生成的标题和说明
        o = g["occ"][0]
        t = CAT_EN.get(g["kind"], g["kind"]) + (f": {o['section']}" if o.get("section") else "")
        ch = "; ".join(f"“{p['old']}” → “{p['new']}”" for p in o["parts"][:5])
        d = (ch + ". " if ch else "") + "Added back by reviewer. Please confirm."
    return t, d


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
    if not items:                        # 没有 Difference：一页说明，留档用
        doc.add_paragraph("No difference found. In every case compared, the new version has the same content as the old version "
                          "(line breaks, reading order and generated values such as policy number and issue date are not counted).")
        doc.add_paragraph("Cases: " + ", ".join("Case" + str(c) for c in state["cases"]))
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
                     ] + _cover_lines(state, g) + ["Also at: " + x for x in _also(g)]:
            p = doc.add_paragraph(line)
            p.paragraph_format.keep_with_next = True
            p.paragraph_format.space_after = Pt(2)
        flag = _shot_flag(state, g)
        if flag:
            doc.add_paragraph("Screenshot needs manual check: " + flag).paragraph_format.keep_with_next = True
        members = [(m, m["occ"][0].get("shot") or {}) for m in [g] + g.get("merged", [])[:SHOTS_PER_DIFF - 1]]
        if g["occ"][0].get("shot2"):     # 整页新增 / 删除：第二组是“重新一致”的那一页
            members.insert(1, (g, g["occ"][0]["shot2"]))
        for k, (m, sh) in enumerate(members):
            mo = m["occ"][0]
            if k:                            # 同一条款的第 2、3、4 处：另起一页，标题写明是第几处
                hp = doc.add_paragraph(f"Difference {n} (continued, {k + 1}/{len(members)}): old p.{(sh.get('old') or {}).get('page') or '-'} | new p.{(sh.get('new') or {}).get('page') or '-'}")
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
                    width = 13.4 if hgt / w * 13.4 <= 15.8 else 15.8 * w / hgt     # 尽量大：宽 13.4cm 或高 15.8cm
                    cell.paragraphs[0].add_run().add_picture(str(shot_dir / s["png"]), width=Cm(width))
                else:
                    cell.paragraphs[0].add_run(s.get("note") or "No screenshot")
            for row in t.rows:
                trPr = row._tr.get_or_add_trPr()
                trPr.append(OxmlElement("w:cantSplit"))
        if len(g.get("merged", [])) >= SHOTS_PER_DIFF:
            doc.add_paragraph(f"Screenshots show the first {SHOTS_PER_DIFF} places; other places are listed under “Also at”.")
    doc.save(str(path))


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


def _pair(o, key_="shot"):
    sh = o.get(key_)
    if not sh:
        return ""                       # 没放进交付的条目不截图：只看文字；点“加回交付”时现场截图
    cells = []
    for side, label in (("old", "旧版（基线）"), ("new", "新版")):
        s = sh.get(side) or {}
        img = f"<a href='/shots/{_e(s['png'])}' target='_blank'><img loading='lazy' src='/shots/{_e(s['png'])}'></a>" if s.get("png") \
            else f"<div class='meta'>{_e(s.get('note') or '没有截图')}</div>"
        cells.append(f"<div><div class='cap'>{label} · Case{o['case']} · 第 {_e(s.get('page') or '-')} 页 {_e(s.get('note'))}</div>{img}</div>")
    return "<div class='pair'>" + "".join(cells) + "</div>"


_JS = """
async function post(u,b){const r=await fetch(u,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(b||{})});return r.json();}
async function decide(id,v){document.body.style.cursor='wait';await post('/api/decide',{human:{[id]:v}});location.reload();}
async function gen(){
  const btn=document.getElementById('gen');const t0=btn.textContent;btn.disabled=true;btn.textContent='正在生成…';
  const r=await post('/api/generate');const box=document.getElementById('msg');
  if(r.ok){box.className='card ok';box.innerHTML='<b>已生成交付文档（'+r.n+' 条）：</b><br>'+r.files.join('<br>');}
  else{box.className='card bad';box.innerHTML='<b>'+r.msg+'</b>'+(r.problems?'<ul>'+r.problems.map(x=>'<li>'+x.replace(/</g,'&lt;')+'</li>').join('')+'</ul>'+(r.more?'<p>…另有 '+r.more+' 项</p>':''):'');}
  btn.disabled=false;btn.textContent=t0;window.scrollTo(0,0);
}
"""


def _case_table(state, items):
    """每个 case 一行：页数、自检、结果（一致 / 有 Difference）。"""
    have = {c for g in items for c in g["cases"]}
    rows = []
    for c in state["cases"]:
        s, ck = state["stats"].get(str(c), {}), state["checks"].get(str(c), {})
        pg = s.get("pages") or ["-", "-"]
        res = "<b style='color:#b00'>有 Difference</b>" if c in have else "与旧版一致"
        rows.append(f"<tr><td>Case{c}</td><td>{pg[0]} / {pg[1]}</td><td>{'通过' if ck.get('ok') else '<b>不通过</b>'}</td><td>{res}</td></tr>")
    return ("<h2>各 case 结果</h2><table><tr><th>Case</th><th>页数（旧 / 新）</th><th>自检</th><th>结果</th></tr>"
            + "".join(rows) + "</table>")


def render_html(state, out, interactive=True):
    """审核页（由本机服务现场生成，可交互）：逐条确认交付 / 不交付，最后点按钮生成交付 Word。"""
    items, outl = final_list(state)
    P = problems(state)
    E = state.get("edits", {})
    hm = E.get("human", {})
    man = read_json(out / ".pdfcmp" / "manifest.json", {}) if out else {}
    none = state.get("verdict") == "none" and not items
    label = "生成 Word（No difference 记录，可选）" if none else "确认无误，生成交付 Word"
    h = [f"<!doctype html><meta charset='utf-8'><title>保单 PDF 差异审核</title><style>{_CSS}"
         ".bar{position:sticky;top:0;background:#f6f5f2;padding:10px 0;border-bottom:1px solid #ddd;z-index:5}"
         "button{font:inherit;padding:5px 12px;cursor:pointer}.gen{font-size:15px;padding:8px 18px;background:#1f6f43;color:#fff;border:0}"
         ".gen:disabled{background:#999}.act{float:right}.act button{margin-left:6px}"
         ".big{font-size:20px;font-weight:600;padding:18px 20px}</style>"
         f"<script>{_JS}</script><main>",
         "<h1>保单 PDF 差异审核</h1>",
         f"<p class='meta'>{len(state['cases'])} 个 case ｜ 交付 {len(items)} 条 ｜ 未交付 {len(outl)} 条 ｜ 工具版本 {_e(state['version'])}"
         + (" ｜ <b>交付文档已生成</b>" if man.get("confirmed") and state.get("confirmed") else "") + "</p>"]
    pg = progress(state)
    h.append(f"<div class='bar'><button id='gen' class='gen' onclick='gen()'>{label}</button> "
             + ("" if none else f"<span class='meta'>AI 核对进度：判断 {pg['judge']} ｜ 过滤确认 {pg['filter_ok']} ｜ 截图核对 {pg['shot_ok']} ｜ "
                f"标题说明 {pg['title_desc']} ｜ 分组 {pg['group']}</span>") + "</div>")
    h.append("<div id='msg'></div>")
    if none:
        h.append(f"<div class='card ok big'>没有 Difference：{len(state['cases'])} 个 case 的新版与旧版内容一致，自检全部通过。</div>"
                 "<p class='meta'>不需要交付文档。想留档可以点上面的按钮生成一页 “No difference found” 的 Word。"
                 "下面“已过滤的”是工具认定不算 Difference 的地方（只是换行、读取顺序、挪了位置、只有标点不同、每次生成都会变的日期 / 编号），"
                 "可以展开抽查；其中真有需要交付的，点“加回交付”。</p>")
    if P:
        h.append("<div class='card bad'><b>还没核对完（完成后才能生成）：</b><ul>" + "".join(f"<li>{_e(x)}</li>" for x in P[:30]) + "</ul>"
                 + (f"<p>…另有 {len(P) - 30} 项</p>" if len(P) > 30 else "") + "</div>")
    if items:
        h.append("<h2>交付的差异</h2><p class='meta'>逐条看：旧 → 新对不对、截图框得对不对、说明清不清楚。不该交付的点“不交付”。点截图可以看原图。</p>")
    for n, g in enumerate(items, 1):
        o = g["occ"][0]
        t, d = _texts(state, g)
        flag = _shot_flag(state, g)
        mine = hm.get(g["id"])
        act = (f"<span class='act'><button onclick=\"decide('{g['id']}','exclude')\">不交付</button>"
               + (f"<button onclick=\"decide('{g['id']}','')\">撤销我的选择</button>" if mine else "") + "</span>")
        h.append(f"<div class='card'>{act}<div class='t'>Difference {n}（{_e(g['no'])}）：{_e(t) or '（还没写标题）'}</div>"
                 f"<div>{_e(d)}</div><div class='meta'>{_e(g['cat'])} ｜ {_cases(g)}（{len(g['cases'])}/{g['n_cases']} 个 case）｜ 旧版 {_pages(o, 'old')} ｜ 新版 {_pages(o, 'new')}"
                 f"{' ｜ ' + _e(o['section']) if o.get('section') else ''} ｜ 分组 {_e(_group(state, g)) or '-'}</div>"
                 + (f"<div class='meta' style='color:#b00'>截图需人工核对：{_e(flag)}</div>" if flag else "")
                 + "".join(f"<div class='meta'>也在：{_e(x)}</div>" for x in _also(g))
                 + "".join(f"<div class='meta'>{_e(x)}</div>" for x in _cover_lines(state, g))
                 + _changes(o) + _pair(o) + (_pair(o, "shot2") if o.get("shot2") else "")
                 + "".join(_changes(m["occ"][0]) + _pair(m["occ"][0]) for m in g.get("merged", [])[:SHOTS_PER_DIFF - 1]) + "</div>")
    if outl:
        h.append(("<h2>已过滤的（不算 Difference）</h2>" if none else "<h2>没放进交付的</h2>")
                 + "<p class='meta'>点开看原因和旧 → 新的文字。其实是真改动、需要单独交付的，点“加回交付”（会当场截图）。</p>")
        for g, why in outl:
            o = g["occ"][0]
            mine = hm.get(g["id"])
            btn = (f"<button onclick=\"decide('{g['id']}','include')\">加回交付</button>"
                   + (f" <button onclick=\"decide('{g['id']}','')\">撤销我的选择</button>" if mine else ""))
            h.append(f"<details><summary>{_e(g['no'])} ｜ {_e(why)} ｜ {_cases(g)} ｜ 旧版 {_pages(o, 'old')} ｜ 新版 {_pages(o, 'new')}</summary>"
                     f"<div class='card'>{btn}{_changes(o)}{_pair(o)}</div></details>")
    h.append(_case_table(state, items))
    h.append("<div style='height:60px'></div></main>")
    return "".join(h)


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


def _rng(rs):
    return ", ".join(f"{a}-{b}" if a != b else str(a) for a, b in rs) or "-"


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
        line += f" {n} other change(s) on these pages are included in this difference."
    return [line]


def generate(state, out):
    """生成交付文档（审核页的按钮、selftest 都走这里）：只生成 Word。返回 dict(ok, msg, problems, files, n)。"""
    import time
    import shots
    from common import write_json
    P = problems(state)
    if P:
        return dict(ok=False, msg="还没核对完，不能生成：", problems=P[:20], more=max(0, len(P) - 20))
    try:
        shots.ensure(state, out)        # 交付条目都要有截图（用户刚加回来的也补上）
    except Exception as e:
        return dict(ok=False, msg="截图失败：" + str(e))
    P = problems(state)                 # 新补的截图可能有风险，需要先看图
    if P:
        write_json(out / ".pdfcmp" / "state.json", state)
        return dict(ok=False, msg="有截图需要先核对：", problems=P[:20], more=max(0, len(P) - 20))
    items, _ = final_list(state)
    sd = out / ".pdfcmp" / "shots"
    try:
        write_docx(state, out / "交付文档.docx", sd)
    except PermissionError:
        return dict(ok=False, msg="交付文档.docx 正在被 Word 打开，请先关闭再点生成")
    state["confirmed"] = True
    write_json(out / ".pdfcmp" / "state.json", state)
    write_json(out / ".pdfcmp" / "manifest.json", dict(final=True, confirmed=True, at=time.time(), n=len(items),
                                                       verdict=state.get("verdict")))
    return dict(ok=True, n=len(items), files=[str(out / "交付文档.docx")])
