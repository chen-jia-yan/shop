// 分析层：仪表盘、提醒规则、参数；以及标签切换、色系切换与编辑栏
const open = R.filter(r => r.st !== "已结案");
const cnt = (a, fn) => a.filter(fn).length;
const pct = (a, b) => b ? Math.round(a / b * 100) : 0;
const MS = ["2026-09", "2026-10", "2026-11"];
const DEPTS = ["理赔部", "客户服务部", "个险渠道部", "运营部"];
const CATS = ["理赔时效", "理赔结论", "销售误导", "保全服务", "续期扣费", "服务态度"];
const cssv = n => getComputedStyle(document.body).getPropertyValue(n).trim();

function insights() {
  const over = open.filter(r => r.flag === "超时");
  const byD = DEPTS.map(d => [d, cnt(over, r => r.dept === d)]).filter(x => x[1]).sort((a, b) => b[1] - a[1]);
  const top = CATS.map(c => [c, cnt(R, r => r.cat === c)]).sort((a, b) => b[1] - a[1])[0];
  const m = MS.map(x => cnt(R, r => r.date.startsWith(x)));
  const miss = R.filter(r => !r.owner).sort((a, b) => a.date.localeCompare(b.date));
  const dis = cnt(R, r => r.aicat !== r.cat);
  return [
    { r: 1, t: `超时未结 <b>${over.length} 件</b>，${byD.map(x => `${x[0]} ${x[1]} 件`).join("、")}`, f: '="超时未结 "&COUNTIFS(数据[时效],"超时")&" 件，"&部门超时排行' },
    { t: `<b>${top[0]}</b>类投诉 ${top[1]} 件，占 ${pct(top[1], R.length)}%，是最大来源`, f: '=INDEX(参数!类别,MATCH(MAX(类别计数),类别计数,0))&"类投诉…"' },
    { r: m[2] > m[1], t: `11 月（至 19 日）受理 <b>${m[2]} 件</b>，较 10 月 ${m[2] >= m[1] ? "+" : ""}${pct(m[2] - m[1], m[1])}%`, f: '=TEXT(本月受理/上月受理-1,"+0%;-0%")' },
    { r: 1, t: `<b>${miss.length} 件</b>未分派承办人，最早一件已等待 ${diff(TODAY, day(miss[0].date))} 天`, f: '=COUNTIFS(数据[承办人],"")&" 件未分派，最早已等待 "&(TODAY()-MINIFS(…))&" 天"' },
    { t: `${dis} 件智能建议类别与人工登记不一致，<b>待复核</b>`, f: '=SUMPRODUCT(--(数据[建议类别]<>数据[投诉类别]))' }
  ];
}

function sheetDash() {
  const closed = R.length - open.length, over = cnt(open, r => r.flag === "超时"), near = cnt(open, r => r.flag === "临近");
  const done = R.filter(r => r.st === "已结案"), avg = (done.reduce((a, r) => a + r.dur, 0) / done.length).toFixed(1);
  const ontime = cnt(done, r => r.flag === "按时结案"), reg = cnt(open, r => r.chan === "监管转办");
  const m = MS.map(x => cnt(R, r => r.date.startsWith(x))), mom = pct(m[2] - m[1], m[1]);
  const kp = (lab, val, unit, f, t, p, pl, al) => `<div class="kp ${al ? "al" : ""}" data-f="${esc(f)}">${p != null ? `<div class="ring" style="--p:${p}" data-l="${pl}"></div>` : ""}<small>${lab}</small><div class="v"><b>${val}</b><s>${unit}</s></div>${t}</div>`;
  const hmax = Math.max(...DEPTS.flatMap(d => CATS.map(c => cnt(R, r => r.dept === d && r.cat === c))));
  const heat = v => { if (!v) return "background:#F5F7F9;color:#C3CAD1"; const a = .18 + .72 * v / hmax; return `background:color-mix(in srgb, var(--o) ${Math.round(a * 100)}%, #fff);color:${a > .55 ? "#fff" : "var(--ink)"}`; };
  const fl = [["超时", cnt(open, r => r.flag === "超时"), "var(--red)"], ["临近", near, "#E0A82E"], ["正常", cnt(open, r => r.flag === "正常"), "var(--o)"], ["按时结案", ontime, "var(--c3)"], ["超时结案", cnt(done, r => r.flag === "超时结案"), "#C9CDCF"]];
  const an = [...open.filter(r => r.flag === "超时").map(r => ["▼", "var(--red)", "超时未结", r, `超时限 ${diff(TODAY, day(r.due))} 天`]),
              ...open.filter(r => r.flag === "临近").map(r => ["◆", "#C98A00", "临近时限", r, `剩 ${diff(day(r.due), TODAY)} 天`]),
              ...R.filter(r => !r.owner).map(r => ["◆", "#C98A00", "未分派", r, `已等待 ${diff(TODAY, day(r.date))} 天`])];
  return `<div class="dash2">
    <div class="dh"><b>投诉处理驾驶舱</b><span class="live">数据截至 ${window.TODAY} · 打开即重算</span><small>引用 数据!A3:R${R.length + 2} · ${R.length} 条记录</small></div>
    ${kp("累计受理", R.length, "件", "=ROWS(数据[工单号])", `<div class="t ${mom > 0 ? "up" : "dn"}">${mom > 0 ? "▲" : "▼"} 本月 ${m[2]} 件，环比 ${mom > 0 ? "+" : ""}${mom}%</div>`)}
    ${kp("未结案", open.length, "件", '=COUNTIFS(数据[状态],"<>已结案")', `<div class="t fl">● 待处理 ${cnt(R, r => r.st === "待处理")} · 处理中 ${cnt(R, r => r.st === "处理中")}</div>`, pct(open.length, R.length), pct(open.length, R.length) + "%")}
    ${kp("结案率", pct(closed, R.length), "%", '=IFERROR(COUNTIFS(数据[状态],"已结案")/ROWS(数据[工单号]),0)', `<div class="t fl">● 已结案 ${closed} 件</div>`, pct(closed, R.length), pct(closed, R.length) + "%")}
    ${kp("超时未结", over, "件", '=COUNTIFS(数据[时效],"超时")', `<div class="t up">▲ 另有临近时限 ${near} 件</div>`, pct(over, open.length), pct(over, open.length) + "%", true)}
    ${kp("平均处理天数", avg, "天", '=AVERAGEIFS(数据[处理天数],数据[状态],"已结案")', `<div class="t ${avg <= window.LIMIT_DAYS ? "dn" : "up"}">● 时限 ${window.LIMIT_DAYS} 天 · 按时结案率 ${pct(ontime, done.length)}%</div>`, pct(ontime, done.length), pct(ontime, done.length) + "%")}
    ${kp("监管转办未结", reg, "件", '=COUNTIFS(数据[渠道],"监管转办",数据[状态],"<>已结案")', `<div class="t up">▲ 需优先处理</div>`, null, "", reg > 0)}
    <div class="pn ins" data-f="智能洞察：每一句都是公式拼出来的文字，数据一变就跟着变"><h4>✦ 智能洞察 <i>公式生成</i></h4><p class="q">每句话由公式拼接，改数据自动更新</p>
      <ol>${insights().map(x => `<li class="${x.r ? "r" : ""}"><div>${x.t}<span class="fxn">${esc(x.f)}</span></div></li>`).join("")}</ol></div>
    <div class="pn" style="grid-column:span 8"><h4>受理与结案趋势 <i>Excel 组合图</i></h4><p class="q">柱：受理 / 结案件数；折线：当月结案的平均处理天数（右轴）</p><div class="cw" style="height:236px"><canvas id="c1"></canvas></div></div>
    <div class="pn" style="grid-column:span 5"><h4>部门 × 类别热力 <i>Excel 色阶</i></h4><p class="q">颜色越深件数越多，一眼看出集中在哪</p>
      <table class="hm"><tr><th></th>${CATS.map(c => `<th>${c}</th>`).join("")}</tr>
      ${DEPTS.map(d => `<tr><td>${d}</td>${CATS.map(c => { const v = cnt(R, r => r.dept === d && r.cat === c); return `<td style="${heat(v)}" data-f='=COUNTIFS(数据[承办部门],"${d}",数据[投诉类别],"${c}")'>${v || "·"}</td>`; }).join("")}</tr>`).join("")}</table></div>
    <div class="pn" style="grid-column:span 3"><h4>时效分布 <i>堆积条形</i></h4><p class="q">全部 ${R.length} 件按时效状态</p>
      <div class="stk">${fl.map(x => `<div style="width:${x[1] / R.length * 100}%;background:${x[2]}" title="${x[0]} ${x[1]}"></div>`).join("")}</div>
      <div class="stl">${fl.map(x => `<span><i style="background:${x[2]}"></i>${x[0]} ${x[1]}</span>`).join("")}</div>
      <h4 style="margin-top:14px">各部门未结 <i>数据条</i></h4>
      <table class="mini" style="margin-top:6px">${DEPTS.map(d => { const o = cnt(open, r => r.dept === d), ov = cnt(open, r => r.dept === d && r.flag === "超时"); return `<tr><td style="white-space:nowrap">${d}</td><td style="width:60%"><span class="bar" style="width:${o * 16}px;background:linear-gradient(90deg,var(--o),var(--o-l))"></span><b style="font-family:var(--num)">${o}</b>${ov ? ` <span class="mk mk-r">超时 ${ov}</span>` : ""}</td></tr>`; }).join("")}</table></div>
    <div class="pn an" style="grid-column:span 4"><h4>异常清单 ${an.length} 项 <i>图标集</i></h4><p class="q">按严重程度排序；工单号可跳回原始记录</p>
      <table class="mini">${an.map(([ic, col, t, r, s]) => `<tr><td style="white-space:nowrap"><span class="ic2" style="color:${col}">${ic}</span>${t}</td><td><a href="#" onclick="return false">${r.id}</a></td><td style="color:var(--ink-s);white-space:nowrap">${esc(r.dept)} · ${s}</td></tr>`).join("")}</table></div>
  </div>`;
}
let charts = [];
function drawCharts() {
  if (!window.Chart) return;
  charts.forEach(c => c.destroy()); charts = [];
  const rec = MS.map(m => cnt(R, r => r.date.startsWith(m))), cls = MS.map(m => cnt(R, r => r.close.startsWith(m)));
  const avg = MS.map(m => { const g = R.filter(r => r.close.startsWith(m)); return g.length ? +(g.reduce((a, r) => a + r.dur, 0) / g.length).toFixed(1) : null; });
  Chart.defaults.font.family = cssv("--ui"); Chart.defaults.font.size = 11; Chart.defaults.color = cssv("--ink-s");
  const ctx = $("#c1").getContext("2d"), gr = ctx.createLinearGradient(0, 0, 0, 220);
  gr.addColorStop(0, cssv("--o")); gr.addColorStop(1, cssv("--o-l"));
  charts.push(new Chart(ctx, { data: { labels: ["9 月", "10 月", "11 月（至 19 日）"], datasets: [
    { type: "bar", label: "受理", data: rec, backgroundColor: gr, borderRadius: 4, maxBarThickness: 36 },
    { type: "bar", label: "结案", data: cls, backgroundColor: cssv("--c3"), borderRadius: 4, maxBarThickness: 36 },
    { type: "line", label: "平均处理天数", data: avg, yAxisID: "y2", borderColor: cssv("--g"), backgroundColor: "#fff", borderWidth: 2, pointBorderWidth: 2, pointRadius: 4, tension: .3 } ] },
    options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { position: "bottom", labels: { boxWidth: 10, usePointStyle: true } } },
      scales: { y: { beginAtZero: true, grid: { color: cssv("--grid") }, ticks: { precision: 0 } }, y2: { position: "right", beginAtZero: true, grid: { display: false }, title: { display: true, text: "天" } }, x: { grid: { display: false } } } } }));
}

const RULES = [
  ["A01", "临近时限", '时效="临近"', r => r.flag === "临近", "时效列标黄；提醒标记显示“临近时限”", "是"],
  ["A02", "超时", '时效="超时"', r => r.flag === "超时", "时效列标红；仪表盘计入异常清单", "是"],
  ["A03", "未分派", '承办人=""', r => !r.owner, "承办人格标黄并显示【待补充】", "是"],
  ["A04", "监管加急", '渠道="监管转办" 且 状态<>"已结案"', r => r.chan === "监管转办" && r.st !== "已结案", "渠道前加红点；提醒标记显示“监管加急”", "是"],
  ["A05", "缺结案日期", '状态="已结案" 且 结案日期=""', r => r.st === "已结案" && !r.close, "结案日期格标黄", "是"],
  ["A06", "类别待复核", "建议类别<>投诉类别", r => r.aicat !== r.cat, "建议类别格加批注；提醒标记显示“类别待复核”", "是"]
];
function sheetAuto() {
  const cols = ["编号", "规则", "判定条件", "当前命中", "在表里怎么标记", "启用"].map(n => ({ name: n, nofl: true, hcls: n === "当前命中" ? "f-fx" : "" }));
  return grid(cols, RULES.map(x => { const hit = cnt(R, x[3]); return { cells: [
    { v: x[0], cls: "d" }, { v: x[1], html: `<b>${x[1]}</b>` }, { v: x[2], html: `<code style="font-family:var(--mono);font-size:11px">${esc(x[2])}</code>` },
    { v: hit, cls: "n " + (hit > 0 ? (x[0] === "A02" || x[0] === "A04" ? "bad" : "warn") : "ok"), f: `=COUNTIFS(数据[提醒标记],"*${x[1]}*")` },
    { v: x[4] }, { v: x[5], cls: "in c dd", f: "下拉：是 / 否。选“否”后，数据表里对应的标记和条件格式不再显示" }
  ] }; }));
}
function sheetParam() {
  const cols = ["参数", "值", "说明"].map(n => ({ name: n, nofl: true }));
  const P = [["处理时限（天）", window.LIMIT_DAYS, "改这里，所有时限、超时判断自动更新"], ["临近提醒（天）", 2, "距时限不超过该天数标“临近”"], ["分析日", "=TODAY()", "打开文件时自动取当天"], ["投诉类别", CATS.join(" / "), "下拉选项来源（命名区域“类别”）"], ["状态", "待处理 / 处理中 / 待客户回复 / 已结案", "下拉选项来源（命名区域“状态”）"]];
  return grid(cols, P.map(p => ({ cells: [{ v: p[0], html: `<b>${p[0]}</b>` }, { v: p[1], cls: "in " + (typeof p[1] === "number" ? "n" : "") }, { v: p[2] }] })));
}

const SHEETS = [
  { g: "数据", id: "data", name: "数据", sw: "var(--g)", fn: sheetData, bar: ["Excel 表格对象", "筛选 ▼", "冻结首列与表头", `${R.length} 条 × ${F.length} 字段 · 原样保留`, "辅助列已折叠"], tag: "数据层 · 原始记录，一条不少" },
  { g: "数据", id: "fields", name: "字段说明", sw: "var(--g)", fn: sheetFields, bar: ["字段类型、必填、可选值、公式、来源", "填写率自动计算", "辅助列也写明用途"], tag: "数据层 · 字段定义" },
  { g: "视图", id: "todo", name: "视图·待办", sw: "var(--g2)", fn: sheetTodo, bar: ["条件：状态 ≠ 已结案", "排序：处理时限 ↑", "新旧版本 Excel 都能自动刷新"], tag: "视图层 · 只引用，不复制", f: '=IFERROR(INDEX(数据[工单号],MATCH(ROWS($A$3:A3),数据[待办序号],0)),"")' },
  { g: "视图", id: "alert", name: "视图·时效预警", sw: "var(--g2)", fn: sheetAlert, bar: ["条件：时效 = 超时 或 临近"], tag: "视图层", f: '=IFERROR(INDEX(数据[工单号],MATCH(ROWS($A$3:A3),数据[预警序号],0)),"")' },
  { g: "视图", id: "board", name: "视图·看板", sw: "var(--g2)", fn: sheetBoard, bar: ["按状态分列", "卡片：工单号 · 客户 · 类别 · 承办人"], tag: "视图层 · 看板" },
  { g: "分析", id: "dash", name: "仪表盘", sw: "var(--o)", fn: sheetDash, bar: ["指标 · 洞察 · 趋势 · 热力 · 异常", "全部公式驱动，改数据自动刷新"], tag: "分析层" },
  { g: "规则", id: "auto", name: "提醒规则", sw: "var(--ai)", fn: sheetAuto, bar: ["只在表里标记，不发消息", "命中数自动统计", "可逐条启用 / 停用"], tag: "提醒规则" },
  { g: "规则", id: "param", name: "参数", sw: "var(--mut)", fn: sheetParam, bar: ["阈值与下拉选项集中维护"], tag: "参数" }
];

let cur = "data";
function show(id) {
  cur = id;
  const s = SHEETS.find(x => x.id === id);
  $("#sheet").innerHTML = s.fn();
  $("#viewbar").innerHTML = s.bar.map((b, i) => `<span class="chip ${i === 0 ? "on" : ""}">${esc(b)}</span>`).join("") + '<span class="sp"></span><span style="color:var(--mut)">点单元格看公式</span>';
  $("#sheetTag").textContent = s.tag;
  $("#fxRef").textContent = "A1"; $("#fxVal").innerHTML = esc(s.f || "");
  document.querySelectorAll(".tabs button").forEach(b => b.classList.toggle("on", b.dataset.id === id));
  if (id === "dash") drawCharts();
}
function tabs() {
  let h = "", g = "";
  SHEETS.forEach(s => { if (s.g !== g) { h += `<span class="grp">${s.g}</span>`; g = s.g; } h += `<button data-id="${s.id}"><span class="sw" style="background:${s.sw}"></span>${s.name}</button>`; });
  $("#tabs").innerHTML = h;
  $("#tabs").onclick = e => { const b = e.target.closest("button"); if (b) show(b.dataset.id); };
}
$("#thm").onclick = e => { const b = e.target.closest("button"); if (!b) return; document.body.dataset.theme = b.dataset.t; document.querySelectorAll("#thm button").forEach(x => x.classList.toggle("on", x === b)); if (cur === "dash") drawCharts(); };
$("#sheet").addEventListener("click", e => {
  const t = e.target.closest("td,th,.kp,.pn"); if (!t || !t.dataset.f) return;
  document.querySelectorAll(".sel").forEach(x => x.classList.remove("sel"));
  if (t.tagName === "TD") t.classList.add("sel");
  const tr = t.closest("tr"), tb = t.closest("table.g");
  if (tr && tb) { const ci = [...tr.children].indexOf(t) - 1, rn = tr.firstElementChild.textContent; $("#fxRef").textContent = (ci >= 0 ? COL(ci) : "") + rn; } else $("#fxRef").textContent = "—";
  const f = t.dataset.f, isF = f.startsWith("=");
  $("#fxVal").innerHTML = esc(f) + (isF ? '<span class="hint">✦ 公式可由一句需求描述生成，并在批注里写明含义</span>' : "");
});
tabs(); show("data");
