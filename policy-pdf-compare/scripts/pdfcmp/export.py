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
        if g.get("merged"):
            doc.add_paragraph("The screenshots show one representative place (full page); other places are listed under “Also at”.")

    doc.save(str(path))


_CSS = """
:root{--ink:#1d2326;--mute:#6b7378;--line:#dfe3e1;--paper:#f4f5f2;--card:#fff;--brand:#1f6f43;--brand2:#e7f2ec;--warn:#b3261e;--warn2:#fbeceb;--chip:#eef0ee}
*{box-sizing:border-box}body{font:14px/1.6 'Segoe UI','Microsoft YaHei',-apple-system,sans-serif;margin:0;background:var(--paper);color:var(--ink)}
header.top{position:sticky;top:0;z-index:10;background:var(--card);border-bottom:1px solid var(--line)}
.top-in{max-width:1560px;margin:0 auto;padding:12px 28px 0}
.row1{display:flex;align-items:center;gap:18px;flex-wrap:wrap}
.row1 h1{font-size:19px;margin:0;font-weight:600;letter-spacing:.3px}
.stats{display:flex;gap:8px;flex-wrap:wrap}.stat{background:var(--chip);border-radius:999px;padding:2px 11px;font-size:12.5px;color:var(--mute)}
.stat b{color:var(--ink);font-weight:600}
.gen{margin-left:auto;font:inherit;font-size:14.5px;padding:8px 20px;background:var(--brand);color:#fff;border:0;border-radius:8px;cursor:pointer}
.gen:disabled{background:#9aa}
.tabs{display:flex;gap:4px;margin-top:12px}
.tab{font:inherit;background:none;border:0;border-bottom:3px solid transparent;padding:8px 16px 9px;cursor:pointer;color:var(--mute);font-size:14.5px}
.tab.on{color:var(--ink);border-bottom-color:var(--brand);font-weight:600}
.tab .n{display:inline-block;min-width:22px;margin-left:6px;padding:0 7px;border-radius:999px;background:var(--chip);font-size:12px;color:var(--mute);font-weight:400}
.tab.on .n{background:var(--brand2);color:var(--brand)}
main{max-width:1560px;margin:0 auto;padding:22px 28px 90px}
.pane{display:none}.pane.on{display:block}
.prog{font-size:12.5px;color:var(--mute);margin:0 0 14px}
.msg{border-radius:10px;padding:14px 18px;margin:0 0 16px}.msg:empty{display:none}
.ok{background:var(--brand2);border:1px solid #b9d9c6}.bad{background:var(--warn2);border:1px solid #efc2be}
.hero{border-radius:14px;padding:26px 28px;margin:4px 0 20px;background:var(--brand2);border:1px solid #b9d9c6}
.hero h2{margin:0 0 6px;font-size:22px;color:var(--brand)}.hero p{margin:0;color:#3d4a44}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:18px 20px;margin:0 0 18px}
.card-h{display:flex;gap:12px;align-items:flex-start}
.no{flex:none;background:var(--ink);color:#fff;border-radius:7px;padding:1px 9px;font-size:12.5px;margin-top:2px}
.t{font-weight:600;font-size:15.5px}.d{margin:4px 0 8px}
.chips{display:flex;gap:6px;flex-wrap:wrap;margin:6px 0}.chip{background:var(--chip);border-radius:6px;padding:1px 8px;font-size:12px;color:var(--mute)}
.chip.red{background:var(--warn2);color:var(--warn)}
.act{margin-left:auto;display:flex;gap:6px;flex:none}
.btn{font:inherit;font-size:13px;padding:4px 12px;border:1px solid var(--line);background:var(--card);border-radius:7px;cursor:pointer}
.btn:hover{border-color:#9aa}.btn.go{border-color:var(--brand);color:var(--brand)}
.meta{color:var(--mute);font-size:12.5px}
table{border-collapse:collapse;width:100%;font-size:13px;margin:8px 0}
td,th{border:1px solid var(--line);padding:5px 8px;vertical-align:top;text-align:left}th{background:#f7f8f6;font-weight:600}
del{background:#fde2e0;text-decoration:none}ins{background:#dff3e2;text-decoration:none}
.pair{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:14px;margin-top:12px}
.pair img{width:100%;border:1px solid var(--line);border-radius:6px;display:block;cursor:zoom-in}
.cap{font-size:12.5px;color:var(--mute);margin-bottom:4px}
details.bucket{background:var(--card);border:1px solid var(--line);border-radius:12px;margin:0 0 12px}
details.bucket>summary{cursor:pointer;list-style:none;padding:12px 16px;display:flex;gap:10px;align-items:center;font-size:15px;font-weight:600}
details.bucket>summary::-webkit-details-marker{display:none}
details.bucket .arr{display:inline-block;transition:transform .15s;color:var(--mute)}details.bucket[open] .arr{transform:rotate(90deg)}
details.bucket .n{background:var(--chip);border-radius:999px;padding:0 9px;font-size:12px;color:var(--mute);font-weight:400}
details.bucket .hint{font-size:12.5px;color:var(--mute);font-weight:400;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;flex:1}
details.bucket[open]>summary{border-bottom:1px solid var(--line)}.bk-in{padding:10px 12px 6px}
details.it{background:var(--card);border:1px solid var(--line);border-radius:9px;margin:0 0 6px}
details.it summary{cursor:pointer;padding:8px 14px;list-style:none;display:flex;gap:10px;align-items:center;font-size:13.5px}
details.it summary::-webkit-details-marker{display:none}
details.it summary .why{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;flex:1}
details.it[open] summary{border-bottom:1px solid var(--line)}details.it .in{padding:8px 14px 12px}
.tools{display:flex;gap:10px;align-items:center;margin:0 0 16px;flex-wrap:wrap}
.tools input{font:inherit;padding:6px 12px;border:1px solid var(--line);border-radius:8px;min-width:280px;background:var(--card)}
.ctab td:first-child{white-space:nowrap}.ctab .diff{color:var(--warn);font-weight:600}
.empty{color:var(--mute);padding:30px;text-align:center;background:var(--card);border:1px dashed var(--line);border-radius:12px}
"""


def _e(s):
    return html.escape(str(s or ""))


def _changes(o):
    rows = "".join(f"<tr><td><del>{_e(p['old']) or '（无）'}</del></td><td><ins>{_e(p['new']) or '（无）'}</ins></td></tr>" for p in o["parts"][:30])
    return f"<table><tr><th style='width:50%'>旧版</th><th>新版</th></tr>{rows}</table>" if rows else ""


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
function show(t){document.querySelectorAll('.tab').forEach(x=>x.classList.toggle('on',x.dataset.t===t));
  document.querySelectorAll('.pane').forEach(x=>x.classList.toggle('on',x.id==='p-'+t));history.replaceState(null,'','#'+t);window.scrollTo(0,0);}
function find(q){q=q.toLowerCase();document.querySelectorAll('#p-out details.bucket').forEach(b=>{let n=0;
  b.querySelectorAll('details.it').forEach(d=>{const hit=d.textContent.toLowerCase().includes(q);d.style.display=hit?'':'none';n+=hit;});
  b.style.display=n?'':'none';if(q)b.open=n>0;});}
function fold(o){document.querySelectorAll('#p-out details.bucket').forEach(b=>b.open=o);}
async function gen(){
  const btn=document.getElementById('gen');const t0=btn.textContent;btn.disabled=true;btn.textContent='正在生成…';
  const r=await post('/api/generate');const box=document.getElementById('msg');
  if(r.ok){box.className='msg ok';box.innerHTML='<b>已生成交付文档（'+r.n+' 条）：</b><br>'+r.files.join('<br>');}
  else{box.className='msg bad';box.innerHTML='<b>'+r.msg+'</b>'+(r.problems?'<ul>'+r.problems.map(x=>'<li>'+x.replace(/</g,'&lt;')+'</li>').join('')+'</ul>'+(r.more?'<p>…另有 '+r.more+' 项</p>':''):'');}
  btn.disabled=false;btn.textContent=t0;show(document.querySelector('.tab.on').dataset.t);
}
document.addEventListener('DOMContentLoaded',()=>{const h=location.hash.slice(1);if(h&&document.getElementById('p-'+h))show(h);});
"""


def _bucket_hint(rows):
    """折叠时分类名后面显示的一句提示：涉及几个 case。"""
    cs = {c for g, _ in rows for c in g["cases"]}
    return f"涉及 {len(cs)} 个 case"


def _bucket(g, why):
    if why.startswith("已过滤"):
        return (0, "已过滤 · " + g["cat"])
    if why.startswith("已归入"):
        return (1, "已归入版本号 / 整页增删")
    if why.startswith("AI"):
        return (2, "AI 认为不是真变化")
    if why.startswith("用户"):
        return (3, "用户移出")
    return (4, "其他")


def _case_table(state, items):
    """每个 case 一行：页数、自检、结果（一致 / 有 Difference）。"""
    have = {}
    for g in items:
        for c in g["cases"]:
            have[c] = have.get(c, 0) + 1
    rows = []
    for c in state["cases"]:
        s, ck = state["stats"].get(str(c), {}), state["checks"].get(str(c), {})
        pg = s.get("pages") or ["-", "-"]
        res = f"<span class='diff'>有 Difference（{have[c]} 条）</span>" if c in have else "与旧版一致"
        rows.append(f"<tr><td>Case{c}</td><td>{pg[0]} / {pg[1]}</td><td>{'通过' if ck.get('ok') else '<b>不通过</b>'}</td><td>{res}</td>"
                    f"<td>{s.get('sec', '-')}s</td></tr>")
    return ("<table class='ctab'><tr><th>Case</th><th>页数（旧 / 新）</th><th>自检</th><th>结果</th><th>用时</th></tr>"
            + "".join(rows) + "</table>")


def render_html(state, out, interactive=True):
    """审核页（由本机服务现场生成，可交互）：三个页签 —— 交付的差异 / 没放进交付的 / 各 case 结果。"""
    items, outl = final_list(state)
    P = problems(state)
    E = state.get("edits", {})
    hm = E.get("human", {})
    man = read_json(out / ".pdfcmp" / "manifest.json", {}) if out else {}
    none = state.get("verdict") == "none" and not items
    label = "生成 Word（No difference 留档，可选）" if none else "确认无误，生成交付 Word"
    n_diff_cases = len({c for g in items for c in g["cases"]})
    done = man.get("confirmed") and state.get("confirmed")
    h = [f"<!doctype html><meta charset='utf-8'><title>保单 PDF 差异审核</title><style>{_CSS}</style><script>{_JS}</script>",
         "<header class='top'><div class='top-in'><div class='row1'><h1>保单 PDF 差异审核</h1><div class='stats'>",
         f"<span class='stat'><b>{len(state['cases'])}</b> 个 case</span>",
         f"<span class='stat'>有 Difference 的 case <b>{n_diff_cases}</b></span>",
         f"<span class='stat'>交付 <b>{len(items)}</b> 条</span>",
         f"<span class='stat'>版本 {_e(state['version'])}</span>" + ("<span class='stat'><b>交付文档已生成</b></span>" if done else ""),
         f"</div><button id='gen' class='gen' onclick='gen()'>{label}</button></div><nav class='tabs'>",
         f"<button class='tab on' data-t='del' onclick=\"show('del')\">交付的差异<span class='n'>{len(items)}</span></button>",
         f"<button class='tab' data-t='out' onclick=\"show('out')\">没放进交付的<span class='n'>{len(outl)}</span></button>",
         f"<button class='tab' data-t='case' onclick=\"show('case')\">各 case 结果<span class='n'>{len(state['cases'])}</span></button>",
         "</nav></div></header><main><div id='msg' class='msg'></div>"]
    if P:
        h.append("<div class='msg bad'><b>还没核对完（完成后才能生成）：</b><ul>" + "".join(f"<li>{_e(x)}</li>" for x in P[:30]) + "</ul>"
                 + (f"<p>…另有 {len(P) - 30} 项</p>" if len(P) > 30 else "") + "</div>")

    # ---- 页签 1：交付的差异 ----
    h.append("<section class='pane on' id='p-del'>")
    if none:
        h.append(f"<div class='hero'><h2>没有 Difference</h2><p>{len(state['cases'])} 个 case 的新版与旧版内容一致，自检全部通过。"
                 "不需要交付文档；想留档可以点右上角按钮生成一页 “No difference found”。工具认定不算 Difference 的地方在“没放进交付的”里，可以抽查。</p></div>")
    elif not items:
        h.append("<div class='empty'>没有要交付的条目。</div>")
    else:
        pg = progress(state)
        h.append(f"<p class='prog'>AI 核对进度：判断 {pg['judge']} ｜ 过滤确认 {pg['filter_ok']} ｜ 截图核对 {pg['shot_ok']} ｜ 标题说明 {pg['title_desc']} ｜ 分组 {pg['group']}"
                 "　·　逐条看：旧 → 新对不对、红框对不对、说明清不清楚；不该交付的点“不交付”。点截图看大图。</p>")
    last_grp = None
    for n, g in enumerate(items, 1):
        o = g["occ"][0]
        t, d = _texts(state, g)
        gl = _group(state, g)
        if gl and gl != last_grp:
            h.append(f"<h2 style='font-size:16px;margin:26px 0 10px'>{_e(gl)}</h2>")
            last_grp = gl
        flag = _shot_flag(state, g)
        mine = hm.get(g["id"])
        act = (f"<span class='act'><button class='btn' onclick=\"decide('{g['id']}','exclude')\">不交付</button>"
               + (f"<button class='btn' onclick=\"decide('{g['id']}','')\">撤销我的选择</button>" if mine else "") + "</span>")
        chips = [g["cat"], f"{_cases(g)}（{len(g['cases'])}/{g['n_cases']}）", f"旧版 {_pages(o, 'old')}", f"新版 {_pages(o, 'new')}"]
        if o.get("section"):
            chips.append(o["section"][:60])
        also = _also(g)
        h.append(f"<div class='card'><div class='card-h'><span class='no'>{n}</span><div style='flex:1;min-width:0'>"
                 f"<div class='t'>{_e(t) or '（还没写标题）'} <span class='meta'>{_e(g['no'])}</span></div><div class='d'>{_e(d)}</div>"
                 "<div class='chips'>" + "".join(f"<span class='chip'>{_e(x)}</span>" for x in chips)
                 + (f"<span class='chip red'>截图需人工核对：{_e(flag)}</span>" if flag else "") + "</div>"
                 + "".join(f"<div class='meta'>也在：{_e(x)}</div>" for x in also[:8])
                 + (f"<div class='meta'>…另有 {len(also) - 8} 处</div>" if len(also) > 8 else "")
                 + "".join(f"<div class='meta'>{_e(x)}</div>" for x in _cover_lines(state, g))
                 + f"</div>{act}</div>" + _changes(o) + _pair(o) + (_pair(o, "shot2") if o.get("shot2") else "") + "</div>")
    h.append("</section>")

    # ---- 页签 2：没放进交付的（按原因分组，可搜索）----
    h.append("<section class='pane' id='p-out'>")
    if outl:
        h.append("<div class='tools'><input placeholder='搜索文字、Case、页码…' oninput='find(this.value)'>"
                 "<button class='btn' onclick='fold(true)'>全部展开</button><button class='btn' onclick='fold(false)'>全部折叠</button>"
                 "<span class='meta'>点分类名展开 / 折叠；点开一条看旧 → 新的文字；其实是真改动、需要交付的，点“加回交付”（会当场截图）。</span></div>")
        groups = {}
        for g, why in outl:
            groups.setdefault(_bucket(g, why), []).append((g, why))
        for (_, name), rows in sorted(groups.items()):
            opened = " open" if any(hm.get(g["id"]) for g, _ in rows) else ""     # 用户刚在这一类里操作过：保持展开
            h.append(f"<details class='bucket'{opened}><summary><span class='arr'>\u25b8</span>{_e(name)}<span class='n'>{len(rows)}</span>"
                     f"<span class='hint'>{_e(_bucket_hint(rows))}</span></summary><div class='bk-in'>")
            for g, why in rows:
                o = g["occ"][0]
                mine = hm.get(g["id"])
                first = o["parts"][0] if o["parts"] else {"old": o.get("old", ""), "new": o.get("new", "")}
                btn = (f"<button class='btn go' onclick=\"decide('{g['id']}','include')\">加回交付</button>"
                       + (f" <button class='btn' onclick=\"decide('{g['id']}','')\">撤销我的选择</button>" if mine else ""))
                h.append(f"<details class='it'><summary><span class='no'>{_e(g['no'])}</span>"
                         f"<span class='why'><del>{_e(first['old'][:60]) or '（无）'}</del> → <ins>{_e(first['new'][:60]) or '（无）'}</ins></span>"
                         f"<span class='meta'>{_e(_cases(g)[:40])} ｜ 旧 {_pages(o, 'old')} ｜ 新 {_pages(o, 'new')}</span></summary>"
                         f"<div class='in'><div class='meta'>{_e(why)}</div>{_changes(o)}{_pair(o)}<div style='margin-top:8px'>{btn}</div></div></details>")
            h.append("</div></details>")
    else:
        h.append("<div class='empty'>没有。</div>")
    h.append("</section>")

    # ---- 页签 3：各 case 结果 ----
    h.append("<section class='pane' id='p-case'>" + _case_table(state, items) + "</section>")
    h.append("</main>")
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
