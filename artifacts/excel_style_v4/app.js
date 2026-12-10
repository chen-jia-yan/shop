// 预览渲染：网格、数据层、视图层（与工作簿结构一一对应）
const $ = s => document.querySelector(s);
const F = window.FIELDS, TODAY = new Date(window.TODAY);
const day = s => s ? new Date(s) : null;
const fmt = d => d ? d.toISOString().slice(0, 10) : "";
const addD = (d, n) => new Date(d.getTime() + n * 864e5);
const diff = (a, b) => Math.round((a - b) / 864e5);
const COL = i => { let s = ""; i++; while (i) { const m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = (i - m - 1) / 26; } return s; };
const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

// 原始记录 + 公式列（与 Excel 中公式算法一致）
const R = window.ROWS.map((r, i) => {
  const [id, date, chan, cust, prod, cat, text, dept, owner, st, close, sum, aicat] = r;
  const d0 = day(date), due = addD(d0, window.LIMIT_DAYS), c = day(close);
  const dur = diff(c || TODAY, d0);
  let flag;
  if (st === "已结案") flag = c > due ? "超时结案" : "按时结案";
  else flag = TODAY > due ? "超时" : (diff(due, TODAY) <= 2 ? "临近" : "正常");
  return { row: i + 3, id, date, chan, cust, prod, cat, text, dept, owner, st, close, sum, aicat,
           due: fmt(due), dur, flag, link: "工单 " + id };
});
R.forEach(r => {
  const m = [];
  if (r.flag === "超时") m.push("超时"); if (r.flag === "临近") m.push("临近时限"); if (!r.owner) m.push("未分派");
  if (r.chan === "监管转办" && r.st !== "已结案") m.push("监管加急"); if (r.st === "已结案" && !r.close) m.push("缺结案日期"); if (r.aicat !== r.cat) m.push("类别待复核");
  r.remind = m.join(" "); r.marks = m;
});
// 辅助列取值（与 data.js 中 AUX 公式一致）
R.filter(r => r.st !== "已结案").sort((a, b) => a.due.localeCompare(b.due) || a.row - b.row).forEach((r, i) => r.seqTodo = i + 1);
{ let k = 0; R.forEach(r => { if (r.flag === "超时" || r.flag === "临近") r.seqAlert = ++k; }); }
{ const c = {}; R.forEach(r => { c[r.st] = (c[r.st] || 0) + 1; r.seqSt = c[r.st]; }); }
window.R = R;

const PILL = { "待处理": "p-todo", "处理中": "p-doing", "待客户回复": "p-wait", "已结案": "p-done" };
function cell(f, r) {
  const v = r[f.k];
  let cls = [], html = esc(v), fx = "";
  if (f.type === "N" || f.k === "dur") cls.push("n");
  if (f.type === "D" || f.k === "due") cls.push("d", "c");
  if (f.type === "S") { cls.push("dd"); }
  if (f.type === "LT") cls.push("w");
  if (f.type === "F") { cls.push("fxv"); fx = f.fx; }
  if (f.type === "AI") { cls.push("ai"); fx = (f.k === "sum" ? "智能摘要（值，不是公式）" : "建议类别（值，从“参数”表的类别中选）") + "｜依据：同行“问题描述（原文）”｜生成于 " + window.TODAY + "｜待人工确认，原文列不动"; }
  if (f.k === "link") { cls.push("src"); html = `<a href="#" onclick="return false">${esc(v)}</a>`; fx = `=HYPERLINK("<TAP 工单地址>/${r.id}","${v}")`; }
  if (f.input) cls.push("in");
  if (f.k === "st") html = `<span class="pill ${PILL[v]}">${esc(v)}</span>`;
  if (f.k === "owner" && !v) { cls.push("miss"); html = "【待补充】"; }
  if (f.k === "close" && r.st === "已结案" && !v) cls.push("miss");
  if (f.k === "flag") {
    if (v === "超时" || v === "超时结案") cls.push("bad"); else if (v === "临近") cls.push("warn"); else cls.push("ok");
    cls.push("c");
  }
  if (f.k === "dur") html = `<span class="bar" style="width:${Math.min(r.dur, 40) * 1.6}px"></span>${v}`;
  if (f.k === "aicat" && v !== r.cat) { cls.push("cmt"); html = `${esc(v)}`; fx = fx + "   ⚠ 与人工类别“" + r.cat + "”不一致，已加批注"; }
  if (f.k === "chan" && v === "监管转办") html = `<span class="ic" style="background:var(--red)"></span>${esc(v)}`;
  if (f.k === "remind") { cls.push("rm"); html = r.marks.map(m => `<span class="mk ${/超时|监管/.test(m) ? "mk-r" : /类别/.test(m) ? "mk-a" : "mk-y"}">${m}</span>`).join(""); }
  if (f.freeze) cls.push("fz");
  return `<td class="${cls.join(" ")}" data-f="${esc(fx || v)}">${html}</td>`;
}

// 通用网格：cols = [{name, type?, cls?}]，rows = [[{v, cls, f, html}]]
function grid(cols, rows, opt = {}) {
  const off = opt.offset || 0;
  let h = `<table class="g"><thead><tr class="cl"><th class="rn"></th>${cols.map((_, i) => `<th>${COL(i + off)}</th>`).join("")}</tr>`;
  h += `<tr class="hd"><th class="rn">${opt.headRow || 1}</th>${cols.map(c => `<th class="${c.hcls || ""}" data-f="${esc(c.f || c.name)}">${c.ty ? `<span class="ty">${c.ty}</span>` : ""}${esc(c.name)}${c.nofl ? "" : '<span class="fl">▼</span>'}</th>`).join("")}</tr></thead><tbody>`;
  rows.forEach((r, i) => {
    if (r.group) { h += `<tr class="grp"><td class="rn">${(opt.headRow || 1) + i + 1}</td><td colspan="${cols.length}" data-f="${esc(r.f || r.group)}">▾ ${esc(r.group)}</td></tr>`; return; }
    h += `<tr class="${r.cls || ""}"><td class="rn">${(opt.headRow || 1) + i + 1}</td>${r.cells.map(c => `<td class="${c.cls || ""}" data-f="${esc(c.f ?? c.v)}">${c.html ?? esc(c.v)}</td>`).join("")}</tr>`;
  });
  return h + "</tbody></table>";
}
const TY = { T: "Aa", N: "#", D: "📅", S: "◉", P: "👤", L: "🔗", F: "ƒx", AI: "✦", LT: "¶" };
const TYN = { T: "文本", N: "数字", D: "日期", S: "单选", P: "人员", L: "链接", F: "公式", AI: "智能生成", LT: "长文本" };
const hcls = f => f.type === "AI" ? "f-ai" : f.type === "F" ? "f-fx" : f.type === "L" ? "f-src" : "";

// ---------- 数据层 ----------
function sheetData() {
  let h = `<table class="g"><thead><tr class="cl"><th class="rn"></th>${F.map((_, i) => `<th>${COL(i)}</th>`).join("")}<th>${COL(F.length)}…${COL(F.length + 2)}</th></tr>`;
  h += `<tr class="tt"><th class="rn" style="position:sticky;left:0">1</th><th colspan="${F.length + 1}" style="text-align:left;background:#fff;font-weight:400;height:28px" data-f="客户投诉处理台账｜数据来源：TAP 工单系统导出 2026-11-19｜共 16 条，原样保留">
    <b>客户投诉处理台账</b>　<span style="color:var(--mut)">数据来源：TAP 工单系统 · 导出 2026-11-19 · 共 ${R.length} 条 · 原样保留，未删减</span></th></tr>`;
  h += `<tr class="hd"><th class="rn">2</th>${F.map(f => `<th class="${hcls(f)} ${f.freeze ? "fz" : ""}" data-f="${esc(f.name + "｜" + TYN[f.type] + (f.req ? "｜必填" : "") + "｜" + f.desc)}"><span class="ty">${TY[f.type]}</span>${esc(f.name)}${f.req ? '<span style="color:var(--red)">*</span>' : ""}<span class="fl">▼</span></th>`).join("")}<th class="aux" data-f="辅助列 3 列：待办序号、预警序号、状态内序号｜已分组折叠，视图表按它们取数，新旧版本 Excel 都能算">⊞ 辅助列 ×3</th></tr></thead><tbody>`;
  R.forEach(r => { h += `<tr><td class="rn">${r.row}</td>${F.map(f => cell(f, r)).join("")}<td class="aux n" data-f="${esc(window.AUX[0].fx)}">${r.seqTodo || ""}</td></tr>`; });
  for (let i = 0; i < 3; i++) h += `<tr class="blank"><td class="rn">${R.length + 3 + i}</td>${F.map(f => `<td class="${f.input ? "in" : ""}" data-f="${f.type === "F" ? esc(f.fx) : "（预留录入行，公式与校验已延伸）"}"></td>`).join("")}<td class="aux"></td></tr>`;
  h += `<tr class="tot"><td class="rn">${R.length + 6}</td><td class="fz" data-f="=SUBTOTAL(103,[工单号])">合计 ${R.length} 条</td>${F.slice(1).map(f => f.k === "dur" ? `<td class="n" data-f="=SUBTOTAL(101,[处理天数])">均 ${(R.reduce((a, r) => a + r.dur, 0) / R.length).toFixed(1)}</td>` : f.k === "flag" ? `<td class="c" data-f='=COUNTIFS([时效],"超时*")'>超时 ${R.filter(r => r.flag.startsWith("超时")).length}</td>` : "<td></td>").join("")}<td class="aux"></td></tr>`;
  return h + "</tbody></table>";
}

function sheetFields() {
  const cols = ["字段", "类型", "必填", "可选值 / 公式", "来源", "说明", "填写率"].map((n, i) => ({ name: n, nofl: true, hcls: i === 6 ? "f-fx" : "" }));
  const rows = F.map((f, i) => {
    const filled = R.filter(r => r[f.k] !== "" && r[f.k] != null).length;
    const need = f.k === "close" ? R.filter(r => r.st === "已结案").length : R.length;
    const rate = Math.min(1, filled / need);
    const col = COL(i);
    return { cells: [
      { v: f.name, html: `<b>${esc(f.name)}</b>` }, { v: TYN[f.type], html: `<span class="ty" style="display:inline-flex;min-width:18px;height:16px;border:1px solid var(--grid-d);border-radius:3px;font-size:10px;align-items:center;justify-content:center;margin-right:5px">${TY[f.type]}</span>${TYN[f.type]}` },
      { v: f.req ? "是" : "", cls: "c" }, { v: f.opts ? f.opts.join(" / ") : (f.fx || ""), cls: f.fx ? "fxv" : "", html: f.fx ? `<code style="font-family:var(--mono);font-size:11px">${esc(f.fx)}</code>` : esc(f.opts ? f.opts.join(" / ") : "") },
      { v: f.src }, { v: f.desc },
      { v: Math.round(rate * 100) + "%", cls: "n " + (rate < 1 ? "warn" : ""), f: `=COUNTA(数据!${col}3:${col}${R.length + 2})/ROWS(数据!${col}3:${col}${R.length + 2})`, html: `<span class="bar" style="width:${rate * 40}px"></span>${Math.round(rate * 100)}%` }
    ] };
  });
  window.AUX.forEach(a => rows.push({ cls: "auxr", cells: [{ v: a.name, html: `<span style="color:var(--mut)">⊞</span> ${esc(a.name)}` }, { v: "辅助（折叠）", cls: "" }, { v: "" }, { v: a.fx, html: `<code style="font-family:var(--mono);font-size:11px">${esc(a.fx)}</code>` }, { v: "公式" }, { v: a.desc }, { v: "" }] }));
  return grid(cols, rows);
}

// ---------- 视图层（全部引用数据层，不复制；用辅助列 + INDEX/MATCH，新旧版本 Excel 都能自动刷新） ----------
const VIEWCOLS = ["id", "date", "cust", "cat", "dept", "owner", "st", "due", "dur", "flag", "remind"];
const vfx = (k, seqCol, n) => { const f = F.find(x => x.k === k); return `=IFERROR(INDEX(数据[${f.name}],MATCH(${n},数据[${seqCol}],0)),"")`; };
function viewRow(r, seqCol, n) { return { cells: VIEWCOLS.map(k => { const f = F.find(x => x.k === k); const tmp = document.createElement("tr"); tmp.innerHTML = cell(Object.assign({}, f, { freeze: false, input: false }), r); const td = tmp.firstChild; return { cls: td.className, html: td.innerHTML, f: vfx(k, seqCol, n) + (k === "id" ? `   ← 工单号带超链接，点击跳到“数据”第 ${r.row} 行` : "") }; }) }; }
function viewCols() { return VIEWCOLS.map(k => { const f = F.find(x => x.k === k); return { name: f.name, ty: TY[f.type], hcls: hcls(f), f: `取自 数据[${f.name}]（只引用，不复制）` }; }); }

function sheetTodo() {
  const g = R.filter(r => r.st !== "已结案").sort((a, b) => a.seqTodo - b.seqTodo);
  return grid(viewCols(), g.map((r, i) => viewRow(r, "待办序号", i + 1)));
}
function sheetAlert() {
  const a = R.filter(r => r.seqAlert).sort((x, y) => x.seqAlert - y.seqAlert);
  return grid(viewCols(), a.map((r, i) => viewRow(r, "预警序号", i + 1)));
}
function sheetBoard() {
  const sts = ["待处理", "处理中", "待客户回复", "已结案"];
  const by = sts.map(s => R.filter(r => r.st === s));
  const n = Math.max(...by.map(x => x.length));
  const cols = sts.map((s, j) => ({ name: `${s}（${by[j].length}）`, nofl: true, f: `=COUNTIFS(数据[状态],"${s}")` }));
  const rows = [];
  for (let i = 0; i < n; i++) rows.push({ cells: by.map((g, j) => { const r = g[i]; const f = `=IFERROR(INDEX(数据[工单号],MATCH("${sts[j]}-${i + 1}",数据[状态序号],0)),"")   ← 第 ${i + 1} 张卡片`; if (!r) return { v: "", f }; const bad = r.flag === "超时"; return { v: r.id, f, html: `<div style="padding:5px 0;line-height:1.35;white-space:normal;min-width:200px"><b style="font-family:var(--num)">${r.id}</b>${bad ? ' <span class="mk mk-r">超时</span>' : r.flag === "临近" ? ' <span class="mk mk-y">临近</span>' : ""}<br><span style="color:var(--ink-s)">${esc(r.cust)} · ${esc(r.cat)} · ${esc(r.owner || "未分派")}</span></div>` }; }) });
  return grid(cols, rows);
}
