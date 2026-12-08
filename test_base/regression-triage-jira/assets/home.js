/* ta-assets 3.4.1 */
/* 页面：工作台（本批次的结论、统计、对比和趋势）、数据导入 */
(function () {
  const A = APP, S = A.S, M = A.M, esc = A.esc, $ = A.$, $$ = A.$$;
  const pctOf = (a, b) => b ? a * 100 / b : 0;
  const fmt = (n, d) => (+n).toFixed(d || 0);
  const num = (n, dec, suf) => '<span class="db-n" data-count="' + n + '"' + (dec ? ' data-dec="' + dec + '"' : "") + ">" + fmt(n, dec) + "</span>" + (suf || "");
  const goAttr = (id, o) => ' data-go="' + id + '"' + (o ? ' data-opts="' + esc(JSON.stringify(o)) + '"' : "");
  const tip = t => ' data-tip="' + esc(t) + '"';
  const AUTO_LV = ["rule", "history", "ai", "shot"];
  const LV_ORDER = ["rule", "history", "ai", "shot", "manual", "suggest", "pending"];

  // 悬停提示：所有带 data-tip 的图形共用一个浮层
  const tipEl = document.createElement("div"); tipEl.id = "tip"; document.body.appendChild(tipEl);
  document.addEventListener("mouseover", e => { const t = e.target.closest && e.target.closest("[data-tip]"); if (!t) { tipEl.className = ""; return; } tipEl.innerHTML = esc(t.dataset.tip).replace(/\n/g, "<br>"); tipEl.className = "show"; });
  document.addEventListener("mousemove", e => { if (!tipEl.className) return; const w = tipEl.offsetWidth, h = tipEl.offsetHeight; tipEl.style.left = Math.min(innerWidth - w - 8, e.clientX + 14) + "px"; tipEl.style.top = (e.clientY + h + 24 > innerHeight ? e.clientY - h - 12 : e.clientY + 16) + "px"; });

  /* ---------- 统计 ---------- */
  function statsOf(r) {
    const cs = S.cases.filter(c => c.run === r.id), base = cs.filter(c => !c.parent), f = cs.filter(c => c.failed), fb = f.filter(c => !c.parent);
    const total = r.total || base.length;
    const afterRerun = fb.filter(c => c.rerun !== "pass").length;
    const auto = f.filter(c => AUTO_LV.includes(c.level)).length, queue = f.filter(c => c.queue).length, reviewed = f.filter(c => c.reviewed).length, manual = f.filter(c => c.level === "manual").length;
    const gs = A.groups(f);
    const go = fb.filter(c => c.plan.b === "go" || c.rerun), rrDone = go.filter(c => c.rerun).length;
    const ds = S.drafts.filter(d => d.status !== "discarded" && d.run === r.id), sub = ds.filter(d => d.status === "submitted").length;
    const jiraNeed = fb.filter(c => A.cat(c.final).jira && c.rerun !== "pass").length;
    return { r, cs, base, f, fb, total, pass: pctOf(total - fb.length, total), passAfter: pctOf(total - afterRerun, total), auto, queue, reviewed, manual, gs, go, rrDone, ds, sub, jiraNeed };
  }
  const sameLine = r => S.runs.filter(x => (x.system || "") === (r.system || "") && (r.system || (x.env || "") === (r.env || "")));
  function prevOf(r) { const l = sameLine(r); const i = l.indexOf(r); return i > 0 ? l[i - 1] : null; }

  /* ---------- 图形 ---------- */
  // 半圆仪表
  function gauge(v, color, label, sub, goto) {
    const marks = [0, 25, 50, 75, 100].map(t => { const a = Math.PI * (1 - t / 100), x1 = 70 + 54 * Math.cos(a), y1 = 72 - 54 * Math.sin(a), x2 = 70 + 60 * Math.cos(a), y2 = 72 - 60 * Math.sin(a); return '<line x1="' + x1.toFixed(1) + '" y1="' + y1.toFixed(1) + '" x2="' + x2.toFixed(1) + '" y2="' + y2.toFixed(1) + '"/>'; }).join("");
    return '<div class="gauge"' + (goto || "") + tip(label + "：" + fmt(v, 1) + "%" + (sub ? "\n" + sub.replace(/<[^>]+>/g, "") : "")) + '><svg viewBox="0 0 140 84" aria-label="' + esc(label) + " " + fmt(v, 1) + '%"><g class="g-tick">' + marks + "</g>" +
      '<path class="g-bg" d="M22 72 A48 48 0 0 1 118 72" pathLength="100"/><path class="g-fg" d="M22 72 A48 48 0 0 1 118 72" pathLength="100" style="stroke:' + color + ";stroke-dasharray:" + v + ' 100" data-g="' + v + '"/></svg>' +
      '<div class="g-v">' + num(v, 1) + '<small>%</small></div><div class="g-l">' + esc(label) + "</div>" + (sub ? '<div class="g-s">' + sub + "</div>" : "") + "</div>";
  }
  // 环形：分类占比（每段之间留 2px 空隙）
  function donut(parts, total, center, sub) {
    let at = 0;
    const gap = parts.length > 1 ? 0.9 : 0;
    const segs = parts.map(p => { const len = p.n * 100 / total, s = '<circle class="dn-s" cx="60" cy="60" r="46" pathLength="100" style="stroke:' + p.color + ";stroke-dasharray:" + Math.max(0.01, len - gap) + " " + (100 - Math.max(0.01, len - gap)) + ";stroke-dashoffset:" + (-at) + '" data-d="' + Math.max(0.01, len - gap) + '"' + tip(p.name + "：" + p.n + " 条（" + fmt(p.n * 100 / total) + "%）") + (p.go || "") + "/>"; at += len; return s; }).join("");
    return '<div class="donut"><svg viewBox="0 0 120 120"><circle cx="60" cy="60" r="46" class="dn-bg" pathLength="100"/><g transform="rotate(-90 60 60)">' + segs + '</g></svg><div class="dn-c">' + center + "<small>" + sub + "</small></div></div>";
  }
  const bar = (w, color, t) => '<span class="hb"' + (t ? tip(t) : "") + '><i style="width:' + w + "%;background:" + color + '" data-w="' + w + '"></i></span>';
  function sparkLine(pts, color, label) {
    if (pts.length < 2) return '<div class="hint db-empty">同一系统只有这一个批次，导入下一批后显示趋势</div>';
    const W = 300, H = 92, px = i => 18 + i * (W - 36) / (pts.length - 1), lo = Math.max(0, Math.floor(Math.min(...pts.map(p => p.v)) / 10) * 10 - 10), hi = 100, py = v => 12 + (hi - v) * (H - 30) / (hi - lo || 1);
    const d = pts.map((p, i) => (i ? "L" : "M") + px(i).toFixed(1) + " " + py(p.v).toFixed(1)).join(" ");
    const grid = [lo, (lo + hi) / 2, hi].map(v => '<line x1="14" x2="' + (W - 6) + '" y1="' + py(v) + '" y2="' + py(v) + '"/><text x="0" y="' + (py(v) + 3) + '">' + fmt(v) + "</text>").join("");
    return '<svg class="spark" viewBox="0 0 ' + W + " " + H + '" aria-label="' + esc(label) + '"><g class="sp-grid">' + grid + '</g><path class="sp-area" d="' + d + " L" + px(pts.length - 1) + " " + (H - 18) + " L" + px(0) + " " + (H - 18) + ' Z" style="fill:' + color + '"/><path class="sp-line" d="' + d + '" style="stroke:' + color + '"/>' +
      pts.map((p, i) => '<g class="sp-pt' + (p.cur ? " cur" : "") + '"' + tip(p.name + "\n" + label + " " + fmt(p.v, 1) + "%") + '><rect x="' + (px(i) - 12) + '" y="0" width="24" height="' + H + '" fill="transparent"/><circle cx="' + px(i) + '" cy="' + py(p.v) + '" r="' + (p.cur ? 4.5 : 3.5) + '" style="stroke:' + color + (p.cur ? ";fill:" + color : "") + '"/></g>').join("") +
      '<text class="sp-end" x="' + Math.min(px(pts.length - 1), W - 30) + '" y="' + (py(pts[pts.length - 1].v) - 8) + '">' + fmt(pts[pts.length - 1].v, 1) + "%</text>" +
      pts.map((p, i) => '<text class="sp-x" x="' + px(i) + '" y="' + (H - 4) + '" text-anchor="middle">' + (i + 1 === pts.length ? "本批" : "-" + (pts.length - 1 - i)) + "</text>").join("") + "</svg>";
  }
  function columns(pts) {
    if (pts.length < 2) return "";
    const mx = Math.max(1, ...pts.map(p => p.a + p.q));
    return '<div class="cols">' + pts.map(p => '<div class="col' + (p.cur ? " cur" : "") + '"' + tip(p.name + "\n失败 " + (p.a + p.q) + " 条：助手已确认 " + p.a + "，要人看 " + p.q) + '><div class="col-b"><i class="q" style="height:' + p.q * 100 / mx + '%"></i><i class="a" style="height:' + p.a * 100 / mx + '%"></i></div><span>' + (p.a + p.q) + "</span></div>").join("") + "</div>";
  }
  // 执行时间线：每条用例一个格子，按执行顺序；失败按分类上色
  function timeline(st) {
    const cs = st.base.slice().sort((a, b) => a.seq - b.seq);
    if (!cs.length) return "";
    const cliff = (st.fb.find(c => c.auto.cliff) || {}).auto;
    const cl = cliff ? cliff.cliff : null, ci = cl ? cs.findIndex(c => c.seq >= cl) : -1;
    return '<div class="tl">' + cs.map(c => c.failed ? '<i class="f" style="--c:' + A.cat(c.final).color + '" data-oc="' + c.uid + '"' + tip("No." + c.seq + " " + c.id + "\n" + A.cat(c.final).name + " · " + (c.short || "") + (c.rerun === "pass" ? "\n重跑通过" : "")) + "></i>" : '<i class="p"' + tip("No." + c.seq + " " + c.id + "\n通过") + "></i>").join("") +
      (ci >= 0 ? '<b class="tl-cliff" style="left:' + (ci * 100 / cs.length) + '%"' + tip("从 No." + cl + " 起直到结束：同一次环境中断") + "><span>环境中断 No." + cl + " →</span></b>" : "") + "</div>" +
      '<div class="tl-ax"><span>No.1</span><span>执行顺序 →</span><span>No.' + cs[cs.length - 1].seq + "</span></div>";
  }
  const IC = { top: "◆", dev: "⚠", new: "✦", persist: "↻", flaky: "≈", prev: "⇄", rerun: "⟳" };

  /* ---------- 周期统计：一段时间（可选系统）内所有批次合起来 ---------- */
  const DAY = 864e5;
  const timeOf = s => { const t = Date.parse(String(s || "").replace(" ", "T")); return isNaN(t) ? 0 : t; };
  // 分析报告按报告那一批的时间算，页面按现在
  const endTime = () => { const f = A.SNAP && S.runs.find(r => r.id === A.SNAP.focus); return (f && timeOf(f.at)) || (A.SNAP && timeOf(A.SNAP.at)) || Date.now(); };
  function aggregate(runs) {
    const o = { runs, total: 0, fb: 0, f: 0, auto: 0, queue: 0, done: 0, all: [], queueRun: "", queueRuns: 0 };
    runs.forEach(r => {
      const s = statsOf(r);
      o.total += s.total; o.fb += s.fb.length; o.f += s.f.length; o.auto += s.auto; o.queue += s.queue;
      o.done += s.f.filter(c => AUTO_LV.includes(c.level) || c.reviewed).length;
      o.all = o.all.concat(s.f);
      if (s.queue) { o.queueRun = r.id; o.queueRuns++; }
    });
    o.pass = pctOf(o.total - o.fb, o.total);
    return o;
  }
  function periodStats(v) {
    if (v.per == null) v.per = S.runs.some(r => timeOf(r.at) > endTime() - 30 * DAY) ? 30 : 0;
    const days = v.per, sys = v.sys || "", end = endTime();
    const pick = (from, to) => S.runs.filter(r => (!sys || r.system === sys) && (!days || (timeOf(r.at) > from && timeOf(r.at) <= to)));
    const o = aggregate(pick(end - days * DAY, end));
    o.days = days; o.sys = sys;
    const pr = days ? pick(end - 2 * days * DAY, end - days * DAY) : [];
    o.prev = pr.length ? aggregate(pr) : null;
    o.cats = A.CAT_ORDER.map(k => ({ k, n: o.all.filter(c => c.final === k).length })).filter(x => x.n).sort((a, b) => b.n - a.n);
    // 同一分类、同一报错算一个原因；跨批次合并，代表用例取最近那一批的
    const order = {}; o.runs.forEach((r, i) => { order[r.id] = i; });
    o.gs = A.groups(o.all).map(g => { const runs = [...new Set(g.cs.map(c => c.run))]; const last = g.cs.slice().sort((a, b) => order[b.run] - order[a.run] || a.seq - b.seq)[0]; return Object.assign(g, { rep: last, runs }); });
    o.top = o.gs.slice().sort((a, b) => b.n - a.n || b.runs.length - a.runs.length).slice(0, 3);
    o.title = (days ? "近 " + days + " 天" : "全部批次") + " · " + (sys || "全部系统");
    const ats = o.runs.map(r => String(r.at || "").slice(0, 10)).filter(Boolean).sort();
    o.range = ats.length ? ats[0] + (ats[ats.length - 1] !== ats[0] ? " – " + ats[ats.length - 1] : "") : "";
    if (!o.runs.length) o.headline = "这个时间范围内没有导入批次，换一个范围看看。";
    else {
      const t = o.top[0];
      o.headline = "导入 <b>" + o.runs.length + "</b> 个批次、执行 " + o.total + " 条，失败 <b>" + o.fb + "</b> 条，归为 " + o.gs.length + " 个原因；助手自动确认 " + fmt(pctOf(o.auto, o.f)) + "%，" +
        (o.queue ? "还有 <b>" + o.queue + "</b> 条待你看。" : "全部处理完。") +
        (t ? "最常见的是“" + esc(t.rep.short || A.cat(t.cat).name) + "”（" + t.n + " 条" + (t.runs.length > 1 ? "，出现在 " + t.runs.length + " 个批次" : "") + "）。" : "") +
        (o.prev ? "通过率较上一个周期" + (Math.abs(o.pass - o.prev.pass) < 0.05 ? "持平。" : (o.pass > o.prev.pass ? "上升 " : "下降 ") + fmt(Math.abs(o.pass - o.prev.pass), 1) + " 个百分点。") : "");
    }
    return o;
  }

  /* ============================== 工作台 ============================== */
  function dashboard(v) {
    if (!S.runs.some(r => r.id === v.scope)) v.scope = A.lastRun();
    const r = S.runs.find(x => x.id === v.scope), st = statsOf(r), p = prevOf(r);
    const ins = (S.insights || {})[r.id] || { headline: "", items: [] }, run = r.id;
    const nF = st.f.length;
    // —— 顶部：结论 + 三个仪表
    const PER = [[7, "近 7 天"], [30, "近 30 天"], [90, "近 90 天"], [0, "全部"]];
    const P = periodStats(v), sysIn = (M.SYSTEMS || []).filter(s => S.runs.some(x => x.system === s));
    const pd = (a, b, good, unit) => b == null ? "" : '<span class="dl ' + (Math.abs(a - b) < 0.05 ? "" : (a > b) === good ? "up" : "down") + '"' + tip("上一个同样长的周期：" + fmt(b, unit ? 1 : 0) + (unit || "")) + ">" + (Math.abs(a - b) < 0.05 ? "持平" : (a > b ? "▲ " : "▼ ") + fmt(Math.abs(a - b), unit ? 1 : 0) + (unit || "")) + " 较上期</span>";
    const Q = P.prev;
    // —— 顶部：一个周期（可选系统）的整体统计
    let h = '<div class="dash"><section class="hero"><div class="hero-l"><div class="hero-k"><span class="seg">' + PER.map(([d, t]) => '<button data-per="' + d + '"' + (P.days === d ? ' class="on"' : "") + ">" + t + "</button>").join("") + '</span>' +
      '<span class="seg">' + [["", "全部系统"]].concat(sysIn.map(s => [s, s])).map(([s, t]) => '<button data-sys="' + s + '"' + (P.sys === s ? ' class="on"' : "") + ">" + t + "</button>").join("") + "</span></div>" +
      "<h2>" + esc(P.title) + '<span class="h2-s">' + esc(P.range) + "</span></h2><p class=\"hero-h\">" + P.headline + "</p>" +
      '<div class="hero-f"><div class="hf"' + tip(P.runs.map(x => x.at.slice(5, 10) + "  " + x.name).join("\n")) + "><b>" + num(P.runs.length) + "</b><span>个批次 · 执行 " + P.total + " 条</span>" + pd(P.runs.length, Q && Q.runs.length, true) + "</div>" +
      '<div class="hf"><b class="r">' + num(P.fb) + "</b><span>失败用例</span>" + pd(P.fb, Q && Q.fb, false) + "</div>" +
      '<div class="hf"' + tip(P.f + " 条失败归成 " + P.gs.length + " 个原因（同一分类、同一报错算一个）") + "><b>" + num(P.gs.length) + "</b><span>个不同原因</span>" + (P.f ? '<span class="dl">' + P.f + " → " + P.gs.length + "</span>" : "") + "</div>" +
      '<div class="hf"' + (P.queueRun ? goAttr("triage", { sub: "main", run: P.queueRun, st: "queue" }) : "") + "><b class=\"" + (P.queue ? "o" : "g") + '">' + num(P.queue) + "</b><span>待你看</span>" + (P.queue ? '<span class="dl">' + P.queueRuns + " 个批次 · 去处理 ›</span>" : '<span class="dl up">✓ 已清空</span>') + "</div></div>" +
      (P.f ? '<div class="mix"><div class="mix-b">' + P.cats.map(x => '<i style="flex:' + x.n + ";background:" + A.cat(x.k).color + '"' + tip(A.cat(x.k).name + "：" + x.n + " 条（" + fmt(x.n * 100 / P.f) + "%）") + "></i>").join("") + '</div><div class="mix-l">' +
        P.cats.slice(0, 5).map(x => '<span><i style="background:' + A.cat(x.k).color + '"></i>' + esc(A.cat(x.k).name) + " <b>" + x.n + "</b></span>").join("") + "</div></div>" : "") + "</div>" +
      '<div class="hero-g">' + gauge(P.pass, "#3b82f6", "整体通过率", pd(P.pass, Q && Q.pass, true, "%")) +
      gauge(pctOf(P.auto, P.f), "#22a06b", "助手自动确认", P.f ? "省下 " + P.auto + " 条人工判断" : "没有失败") +
      gauge(pctOf(P.done, P.f), "#7c5cff", "处理完成度", "已确认或已复核") + "</div>" +
      (P.top.length ? '<div class="hero-t"><span class="ht-h">周期内最常见的原因</span>' + P.top.map((g, i) => '<div class="ht"' + goAttr("triage", { sub: "main", run: g.rep.run, sig: "", q: "", st: "", hl: g.key }) + tip(g.runs.map(id => A.runName(id)).join("\n")) + '><span class="ht-r">' + (i + 1) + '</span><span class="ht-t"><i style="background:' + A.cat(g.cat).color + '"></i>' + esc(g.rep.short || A.cat(g.cat).name) + '</span><span class="ht-n"><b>' + g.n + "</b> 条 · " + g.runs.length + " 批</span></div>").join("") + "</div>" : "") +
      "</section>";
    // —— 下面是某一批的详情
    h += '<div class="bbar"><span class="bb-k">批次详情</span><b>' + esc(r.name) + "</b>" + (r.system ? '<span class="pill sm">' + esc(r.system) + "</span>" : "") + (r.env ? '<span class="hint">' + esc(r.env) + "</span>" : "") + '<span class="hint">导入于 ' + esc(r.at) + " · 执行 " + st.total + " · 失败 " + st.fb.length + " · 通过率 " + fmt(st.pass, 1) + "%" + (st.queue ? " · 待你看 " + st.queue : "") + '</span><span class="sp"></span>' +
      '<select class="sel sm" id="bbRun">' + S.runs.slice().reverse().map(x => '<option value="' + x.id + '"' + (x.id === r.id ? " selected" : "") + ">" + esc(x.name) + "</option>").join("") + '</select><button class="btn sm pri"' + goAttr("triage", { sub: "main", run, st: "" }) + ">进入分诊 ›</button></div>";

    h += '<div class="db-grid">';
    // —— AI 洞察
    h += '<div class="db-card ins" style="--d:.04s"><div class="db-h"><b><i class="spark-i">✦</i>分析洞察</b><span class="sp"></span><span class="hint">助手根据日志、截图和历史批次总结</span></div>' + (ins.headline ? '<p class="ins-h">' + esc(ins.headline) + "</p>" : "") + '<ul class="ins-l">' +
      (ins.items.length ? ins.items.map(x => '<li class="k-' + x.k + '"><i>' + (IC[x.k] || "•") + "</i><span>" + esc(x.t) + "</span></li>").join("") : '<li><i>✓</i><span>这一批没有需要特别注意的地方</span></li>') + "</ul></div>";
    // —— 分类占比
    const cats = A.CAT_ORDER.map(k => ({ k, n: st.f.filter(c => c.final === k).length })).filter(x => x.n);
    h += '<div class="db-card dist" style="--d:.08s"><div class="db-h"><b>失败原因分布</b><span class="db-tag">' + nF + ' 条</span><span class="sp"></span><span class="hint">点分类进入分诊</span></div>' +
      (!nF ? '<div class="hint db-empty">这个批次没有失败用例 🎉</div>' : '<div class="dist-b">' + donut(cats.map(x => ({ name: A.cat(x.k).name, n: x.n, color: A.cat(x.k).color, go: goAttr("triage", { sub: "main", run, open: [x.k], st: "" }) })), nF, num(nF), "条失败") +
        '<div class="dist-l">' + cats.map(x => '<div class="dl-r"' + goAttr("triage", { sub: "main", run, open: [x.k], st: "" }) + '><i style="background:' + A.cat(x.k).color + '"></i><span class="dl-n">' + esc(A.cat(x.k).name) + '</span><span class="hint mono">' + esc(x.k) + "</span><b>" + x.n + '</b><span class="hint">' + fmt(x.n * 100 / nF) + "%</span></div>").join("") + "</div></div>") + "</div>";
    // —— 执行时间线
    h += '<div class="db-card wide" style="--d:.12s"><div class="db-h"><b>执行时间线</b><span class="sp"></span><span class="lgd"><i class="p"></i>通过<i class="f"></i>失败（颜色 = 分类）</span></div>' + timeline(st) + "</div>";
    // —— 最大的几个原因
    const top = st.gs.slice().sort((a, b) => b.n - a.n).slice(0, 6), mx = top.length ? top[0].n : 1;
    h += '<div class="db-card" style="--d:.16s"><div class="db-h"><b>失败最多的原因</b><span class="sp"></span><span class="hint">同一报错归成一组</span></div>' +
      (!top.length ? '<div class="hint db-empty">没有失败</div>' : '<div class="topg">' + top.map((g, i) => '<div class="tg"' + goAttr("triage", { sub: "main", run, sig: "", q: "", st: "", hl: g.key }) + '><span class="tg-r">' + String(i + 1).padStart(2, "0") + '</span><div class="tg-m"><div class="tg-t">' + A.catTag(g.cat) + '<span title="' + esc(g.rep.short) + '">' + esc(g.rep.short) + '</span></div><div class="tg-b">' + bar(g.n * 100 / mx, A.cat(g.cat).color, "No." + A.seqRanges(g.cs.map(c => c.seq))) + '</div><div class="hint">No.' + esc(A.seqRanges(g.cs.map(c => c.seq))) + "</div></div><b>" + g.n + "</b></div>").join("") + "</div>") + "</div>";
    // —— 判定等级：多少是助手直接确认的
    const lv = LV_ORDER.map(k => ({ k, n: st.f.filter(c => c.level === k).length })).filter(x => x.n);
    h += '<div class="db-card" style="--d:.2s"><div class="db-h"><b>判定来源</b><span class="sp"></span><span class="hint">绿色系 = 助手已确认，不用你看</span></div>' +
      (!nF ? '<div class="hint db-empty">没有失败</div>' : '<div class="lvbar">' + lv.map(x => '<i style="flex:' + x.n + ";background:" + M.LEVEL_COLOR[x.k] + '"' + tip(M.LEVELS[x.k] + "：" + x.n + " 条") + "></i>").join("") + "</div>" +
        '<div class="lvl">' + lv.map(x => '<span><i style="background:' + M.LEVEL_COLOR[x.k] + '"></i>' + esc(M.LEVELS[x.k]) + " <b>" + x.n + "</b></span>").join("") + "</div>" +
        '<div class="lvnote">' + (st.auto ? "规则 / 历史 / AI / 截图直接确认 <b>" + st.auto + "</b> 条，占 " + fmt(pctOf(st.auto, nF)) + "%" : "还没有直接确认的") + (st.queue ? "；剩 <b class=\"o\">" + st.queue + "</b> 条要你看" : "；全部处理完") + "</div>") + "</div>";
    // —— 处理进度
    const steps = [
      ["分诊", st.auto + st.reviewed - st.f.filter(c => c.reviewed && AUTO_LV.includes(c.level)).length, nF, "#22a06b", goAttr("triage", { sub: "main", run, st: "" })],
      ["人工复核", st.reviewed, st.reviewed + st.queue, "#7c5cff", goAttr("triage", { sub: "main", run, st: "queue" })],
      ["重跑", st.rrDone, st.go.length, "#3b82f6", goAttr("triage", { sub: "rerun", run })],
      ["提 Jira", st.sub, Math.max(st.ds.length, st.jiraNeed), "#e5484d", goAttr("jira")],
    ];
    h += '<div class="db-card" style="--d:.24s"><div class="db-h"><b>处理进度</b></div><div class="prog">' + steps.map(([n, a, b, col, g]) => '<div class="pg"' + g + '><div class="pg-h"><span>' + n + "</span><b>" + (b ? a + " / " + b : "—") + '</b><span class="hint">' + (b ? (a >= b ? "✓ 完成" : fmt(pctOf(a, b)) + "%") : "不需要") + "</span></div>" + bar(b ? Math.min(100, pctOf(a, b)) : 100, b ? col : "#e3e7ee") + "</div>").join("") + "</div></div>";
    // —— 跨批次：新出现 / 持续 / 不稳定
    const tagged = k => st.fb.filter(c => (c.tags || []).includes(k));
    const tg = ["new", "persist", "flaky", "known"].map(k => ({ k, cs: tagged(k) }));
    h += '<div class="db-card" style="--d:.28s"><div class="db-h"><b>和历史批次比</b><span class="sp"></span><span class="hint">同一系统的同一个用例</span></div>' + (p ? "" : '<div class="hint">这是这个系统的第一个批次，导入下一批后可以看到新出现 / 持续失败 / 不稳定。</div>') +
      '<div class="xr">' + tg.map(x => '<div class="xr-c" style="--c:' + (M.TAGS[x.k] || {}).color + '"' + tip((M.TAGS[x.k] || {}).desc || "") + "><b>" + x.cs.length + "</b><span>" + esc((M.TAGS[x.k] || {}).name || x.k) + '</span><div class="xr-n">' + (x.cs.length ? x.cs.slice(0, 14).map(c => '<a data-oc="' + c.uid + '">' + c.seq + "</a>").join("") + (x.cs.length > 14 ? "…" : "") : '<span class="hint">无</span>') + "</div></div>").join("") + "</div></div>";
    // —— 趋势（两张图各自一个坐标轴）
    const line = sameLine(r), idx = line.indexOf(r), win = line.slice(Math.max(0, idx - 7), idx + 1).map(x => { const s = statsOf(x); return { name: x.name, v: s.pass, a: s.f.length - s.queue, q: s.queue, cur: x === r }; });
    h += '<div class="db-card wide" style="--d:.32s"><div class="db-h"><b>最近批次趋势</b><span class="db-tag">' + esc(r.system || "同一环境") + " · 最近 " + win.length + ' 批</span><span class="sp"></span><span class="lgd"><i class="a"></i>助手已确认<i class="q"></i>要人看</span></div><div class="trend"><div><div class="hint">通过率</div>' + sparkLine(win, "#3b82f6", "通过率") + "</div><div><div class=\"hint\">失败数</div>" + (columns(win) || '<div class="hint db-empty">—</div>') + "</div></div></div>";
    // —— 各系统最新一批
    const sys = (M.SYSTEMS || []).map(s => { const rs = S.runs.filter(x => x.system === s); return rs.length ? { s, st: statsOf(rs[rs.length - 1]) } : null; }).filter(Boolean);
    if (sys.length > 1) h += '<div class="db-card wide" style="--d:.36s"><div class="db-h"><b>各系统最新一批</b><span class="sp"></span><span class="hint">点一行切换到那个批次</span></div><div class="sysb">' + sys.map(x => '<div class="sb' + (x.st.r === r ? " cur" : "") + '" data-scope="' + x.st.r.id + '"><b>' + esc(x.s) + '</b><span class="hint clip">' + esc(x.st.r.name) + "</span>" + bar(x.st.pass, "#3b82f6", "通过率 " + fmt(x.st.pass, 1) + "%") + "<span>" + fmt(x.st.pass, 1) + '%</span><span class="hint">失败 ' + x.st.fb.length + " · 待看 " + x.st.queue + "</span></div>").join("") + "</div></div>";
    h += "</div></div>";
    return { html: h, key: [r.id, P.days, P.sys, st.total, nF, st.queue, st.reviewed, st.rrDone, st.sub].join("|") };
  }
  // 数字滚动、仪表和条形展开、卡片依次浮现；系统设置“减少动态效果”时不播放
  function play(root) {
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const db = $(".dash", root); if (!db) return;
    db.classList.add("db-anim");
    $$("[data-count]", db).forEach(el => {
      const to = +el.dataset.count, dec = +(el.dataset.dec || 0), t0 = performance.now();
      el.textContent = (0).toFixed(dec);
      const step = t => { if (!el.isConnected) return; const k = Math.min(1, (t - t0) / 1100); el.textContent = (to * (1 - Math.pow(1 - k, 3))).toFixed(dec); if (k < 1) requestAnimationFrame(step); };
      requestAnimationFrame(step);
    });
    const bars = $$("[data-w]", db), gs = $$("[data-g]", db), ds = $$("[data-d]", db), cols = $$(".col-b i", db);
    bars.forEach(b => { b.style.transition = "none"; b.style.width = "0"; });
    gs.forEach(g => { g.style.transition = "none"; g.style.strokeDasharray = "0 100"; });
    ds.forEach(d => { d.style.transition = "none"; d.dataset.dash = d.style.strokeDasharray; d.style.strokeDasharray = "0 100"; });
    cols.forEach(c => { c.style.transition = "none"; c.dataset.h = c.style.height; c.style.height = "0"; });
    void db.offsetWidth;
    requestAnimationFrame(() => {
      bars.forEach(b => { b.style.transition = ""; b.style.width = b.dataset.w + "%"; });
      gs.forEach(g => { g.style.transition = ""; g.style.strokeDasharray = g.dataset.g + " 100"; });
      ds.forEach(d => { d.style.transition = ""; d.style.strokeDasharray = d.dataset.dash; });
      cols.forEach(c => { c.style.transition = ""; c.style.height = c.dataset.h; });
    });
  }
  function overview(root, v) {
    if (!S.runs.length) {
      root.innerHTML = '<section class="hero empty-hero"><div class="hero-l"><h2>测试分析助手</h2><p class="hero-h">导入一批自动化回归的执行结果，助手结合报错日志和截图，给每条失败用例判断根本原因、归并同一报错，并给出重跑和提单建议。</p>' +
        '<div class="flow3"><div><b>1</b>导入执行结果<span>报告链接、cURL、报告网页、JSON、CSV、JUnit、Allure</span></div><div><b>2</b>自动分析<span>日志 + 截图文字 + 历史记忆，同一报错归成一组</span></div><div><b>3</b>复核、重跑、分派、提 Jira<span>只看“待你看”的那几条</span></div></div>' +
        '<button class="btn pri lg" data-go="import">导入第一个批次</button></div></section>';
      A.bindGo(root); return;
    }
    const d = dashboard(v);
    root.innerHTML = d.html + '<div class="card"><div class="card-h"><b>已导入批次</b><span class="hint">点一行在上面查看那个批次</span><span class="sp"></span><button class="btn sm" data-go="import">导入新批次</button></div>' + runTable(v.scope) + "</div>";
    A.bindGo(root); bindRunTable(root, id => { v.scope = id; A.render(); });
    $$("[data-scope]", root).forEach(el => el.onclick = () => { v.scope = el.dataset.scope; A.render(); });
    $$("[data-per]", root).forEach(el => el.onclick = () => { v.per = +el.dataset.per; A.render(); });
    $$("[data-sys]", root).forEach(el => el.onclick = () => {
      v.sys = el.dataset.sys;
      // 选了某个系统：下面的批次详情也换到这个系统最近的一批
      const cur = S.runs.find(x => x.id === v.scope), rs = S.runs.filter(x => x.system === v.sys);
      if (v.sys && rs.length && (!cur || cur.system !== v.sys)) v.scope = rs[rs.length - 1].id;
      A.render();
    });
    if ($("#bbRun", root)) $("#bbRun", root).onchange = e => { v.scope = e.target.value; A.render(); };
    $$("[data-oc]", root).forEach(el => el.onclick = e => { e.stopPropagation(); A.openCase(el.dataset.oc); });
    if (v.played !== d.key) { v.played = d.key; play(root); }
  }
  function runTable(cur) {
    return '<div class="tbl-wrap"><table class="tbl runs"><thead><tr><th>批次名称</th><th>系统</th><th>环境</th><th>导入时间</th><th>总数</th><th>失败</th><th style="width:140px">通过率</th><th>待你看</th><th>操作</th></tr></thead><tbody>' +
      S.runs.slice().reverse().map(r => {
        const fs = A.failed(r.id), fb = fs.filter(c => !c.parent).length, q = fs.filter(c => c.queue).length, p = pctOf(r.total - fb, r.total);
        return '<tr class="click' + (r.id === cur ? " sel" : "") + '" data-run-pick="' + r.id + '"><td><b>' + esc(r.name) + '</b><div class="hint clip" title="' + esc(r.file) + '">' + esc(r.plan || r.file || "") + "</div></td><td>" + (r.system ? '<span class="pill sm">' + esc(r.system) + "</span>" : '<a data-run-sys="' + r.id + '" class="hint">设置</a>') + "</td><td>" + esc(r.env || "-") + '</td><td class="nw">' + esc(r.at) + "</td><td>" + r.total + '</td><td class="red">' + fb + '</td><td><div class="pr"><span class="hb"><i style="width:' + p + '%;background:#3b82f6"></i></span><span>' + fmt(p, 1) + "%</span></div></td><td>" + (q ? '<span class="num o">' + q + "</span>" : '<span class="ok">✓</span>') +
          '</td><td class="ops nw"><a data-run-view="' + r.id + '">分诊</a>' + (A.SNAP ? "" : '<a data-run-shot="' + r.id + '" title="选一个截图文件夹，按文件名里的用例ID自动对上">补截图</a><a data-run-edit="' + r.id + '">改信息</a>') + '<a href="/api/export/cases.csv?run=' + r.id + '" download>导出</a>' + (A.SNAP ? "" : '<a data-run-del="' + r.id + '" class="red">删除</a>') + "</td></tr>";
      }).join("") + '</tbody></table></div><input type="file" id="runShotIn" webkitdirectory multiple style="display:none">';
  }
  function editRun(r) {
    A.dialog("批次信息", '<div style="display:grid;gap:8px"><label class="fi"><span>名称</span><input class="inp" id="erName" value="' + esc(r.name) + '"></label><label class="fi"><span>系统</span><select class="sel" id="erSys"><option value="">未识别</option>' + (M.SYSTEMS || []).map(s => "<option" + (r.system === s ? " selected" : "") + ">" + s + "</option>").join("") + "</select></label>" +
      '<label class="fi"><span>环境</span><input class="inp" id="erEnv" value="' + esc(r.env || "") + '"></label><label class="fi"><span>测试计划</span><input class="inp" id="erPlan" value="' + esc(r.plan || "") + '"></label><label class="fi"><span>设备</span><input class="inp" id="erDev" value="' + esc(r.device || "") + '"></label></div><p class="hint">系统决定用哪套提示词、和哪些批次比较趋势。</p>',
      [{ t: "取消" }, { t: "保存", pri: true, fn: () => A.act("/api/run/update", { run: r.id, set: { name: $("#erName").value, system: $("#erSys").value, env: $("#erEnv").value, plan: $("#erPlan").value, device: $("#erDev").value } }, "已保存") }]);
  }
  function bindRunTable(root, pick) {
    $$("[data-run-pick]", root).forEach(tr => tr.onclick = e => { if (e.target.closest("a")) return; if (pick) pick(tr.dataset.runPick); else A.go("home", { scope: tr.dataset.runPick }); });
    $$("[data-run-view]", root).forEach(a => a.onclick = () => A.go("triage", { sub: "main", run: a.dataset.runView, st: "", sig: "" }));
    $$("[data-run-edit]", root).forEach(a => a.onclick = () => editRun(S.runs.find(x => x.id === a.dataset.runEdit)));
    $$("[data-run-sys]", root).forEach(a => a.onclick = () => editRun(S.runs.find(x => x.id === a.dataset.runSys)));
    let shotRun = null;
    $$("[data-run-shot]", root).forEach(a => a.onclick = () => { shotRun = a.dataset.runShot; $("#runShotIn", root).click(); });
    if ($("#runShotIn", root)) $("#runShotIn", root).onchange = async e => {
      const imgs = Array.from(e.target.files).filter(f => /\.(png|jpe?g|gif|bmp|webp)$/i.test(f.name));
      e.target.value = "";
      if (!imgs.length) return A.toast("文件夹里没有图片", true);
      A.toast("正在上传 " + imgs.length + " 张…");
      const items = [];
      for (const f of imgs) items.push({ name: f.webkitRelativePath || f.name, data: await A.fileData(f) });
      const r = await A.act("/api/shots/match", { run: shotRun, items });
      if (r) A.dialog("补截图", "共 " + imgs.length + " 张，已对上 " + r.matched + " 张，截图文字会自动识别并重新分析。" + (r.unmatched.length ? "<br>没对上 " + r.unmatched.length + " 张（文件名里没有用例ID），例如：" + r.unmatched.slice(0, 5).map(esc).join("、") : ""), [{ t: "知道了" }]);
    };
    $$("[data-run-del]", root).forEach(a => a.onclick = () => {
      const r = S.runs.find(x => x.id === a.dataset.runDel);
      A.dialog("删除批次", "确定删除“" + esc(r.name) + "”？人工记录、截图和未提交的草稿一起删除，无法恢复。", [{ t: "取消" }, { t: "删除", pri: true, fn: () => A.act("/api/run/delete", { run: r.id }, "已删除") }]);
    });
  }
  A.runTable = runTable; A.bindRunTable = bindRunTable;
  A.composite("home", [["overview", "工作台", overview]]);

  /* ============================== 数据导入 ============================== */
  const kpi = (n, label, color) => '<div class="kpi" style="--c:' + color + '"><b>' + n + "</b><span>" + label + "</span></div>";
  const blankInfo = () => ({ name: "", plan: "", device: "", env: "", system: "", mode: "new", rerunOf: "" });
  const inp = (id, label, val, ph) => '<label class="fi"><span>' + label + '</span><input class="inp" id="' + id + '" value="' + esc(val) + '" placeholder="' + esc(ph) + '"></label>';
  A.PAGES.import = function (root, v) {
    v.info = Object.assign(blankInfo(), v.info || {});
    let html = '<div class="card"><div class="card-h"><b>导入执行结果</b><span class="hint">导入后自动分析；截图文字在后台识别，识别完自动重新分析</span></div><div class="form" style="margin-bottom:8px">' +
      '<label class="fi"><span>导入类型</span><select class="sel" id="iMode"><option value="new">新的执行结果</option><option value="rerun"' + (v.info.mode === "rerun" ? " selected" : "") + (S.runs.length ? "" : " disabled") + ">重跑结果（更新已有批次）</option></select></label>" +
      (v.info.mode === "rerun" ? '<label class="fi"><span>原批次</span>' + A.runSelect("iRerunOf", v.info.rerunOf || A.lastRun()) + "</label>" :
        '<label class="fi"><span>系统</span><select class="sel" id="iSys"><option value="">自动识别</option>' + (M.SYSTEMS || []).map(s => "<option" + (v.info.system === s ? " selected" : "") + ">" + s + "</option>").join("") + "</select></label>") +
      inp("iName", "批次名称", v.info.name, "默认用文件名") + inp("iPlan", "测试计划", v.info.plan, "TestPlan000015") + inp("iDevice", "执行设备", v.info.device, "RGT_AVD_11") + inp("iEnv", "测试环境", v.info.env, "U401 / SIT") + "</div>" +
      '<div class="urlrow"><b class="urlh">TAP 执行记录</b><input class="inp" id="tapIds" style="flex:1;min-width:0" placeholder="填执行记录的 logId，多个用逗号隔开，例如 20261030001, 20261030002"><button class="btn sm pri" id="tapGo">从 TAP 读取</button><a id="tapHow" class="nw">' + (M.tapReady ? "怎么用" : '<b class="orange">接口还没配置</b>') + "</a></div>" +
      '<div class="urlrow"><b class="urlh">报告链接</b><textarea class="ta" id="rUrl" rows="1" placeholder="粘贴测试报告链接，或开发者工具里“复制为 cURL”的整段命令（平台打开后才加载用例时用这个，见右边“怎么复制”）"></textarea><button class="btn sm pri" id="rUrlGo">读取报告</button><a id="rUrlHow" class="nw">怎么复制 cURL</a></div>' +
      '<div class="imp2"><div class="drop" id="drop"><b>拖入文件，或 <a id="pick">选择文件</a></b><span class="hint">报告网页（另存时选“网页，仅 HTML”，不要选单个文件 .mhtml，否则截图会丢）、JSON、CSV、JUnit XML、Allure；可以多选</span><input type="file" id="file" multiple accept=".json,.csv,.tsv,.txt,.xml,.html,.htm,.mhtml,.mht" style="display:none"></div>' +
      '<div><textarea class="ta" id="paste" rows="4" placeholder="或粘贴：Excel / 报告页面上复制的表格（含表头），或接口返回的 JSON"></textarea><div style="margin-top:6px;display:flex;gap:6px"><button class="btn sm pri" id="pasteGo">解析粘贴内容</button><button class="btn sm" id="pasteClr">清空</button></div></div></div></div>';
    if (v.parsed) html += mapCard(v);
    if (S.runs.length) html += '<div class="card"><div class="card-h"><b>已导入批次</b><span class="hint">截图没跟着报告来：点“补截图”选截图文件夹，按文件名里的用例ID自动对上</span></div>' + runTable() + "</div>";
    root.innerHTML = html;

    const keep = () => { v.info.name = $("#iName").value; v.info.plan = $("#iPlan").value; v.info.device = $("#iDevice").value; v.info.env = $("#iEnv").value; if ($("#iRerunOf")) v.info.rerunOf = $("#iRerunOf").value; if ($("#iSys")) v.info.system = $("#iSys").value; };
    $("#iMode").onchange = e => { keep(); v.info.mode = e.target.value; A.render(); };
    ["iName", "iPlan", "iDevice", "iEnv"].forEach(id => $("#" + id).oninput = keep);
    if ($("#iRerunOf")) $("#iRerunOf").onchange = keep;
    if ($("#iSys")) $("#iSys").onchange = keep;
    const drop = $("#drop");
    $("#pick").onclick = () => $("#file").click();
    $("#file").onchange = e => { keep(); handleFiles(Array.from(e.target.files), v); };
    drop.ondragover = e => { e.preventDefault(); drop.classList.add("over"); };
    drop.ondragleave = () => drop.classList.remove("over");
    drop.ondrop = e => { e.preventDefault(); drop.classList.remove("over"); keep(); handleFiles(Array.from(e.dataTransfer.files), v); };
    $("#paste").onpaste = e => {
      const h = e.clipboardData && e.clipboardData.getData("text/html");
      if (h && /<table/i.test(h)) { e.preventDefault(); keep(); parse(v, { text: h, html: true }, "粘贴的网页表格"); }
    };
    $("#pasteGo").onclick = () => { const t = $("#paste").value.trim(); if (!t) { A.toast("请先粘贴内容", true); return; } keep(); if (/^curl(\.exe)?\s/i.test(t)) { A.toast("正在按 cURL 向平台取数据…"); parse(v, { urls: [t] }, "接口导入"); } else parse(v, { text: t }, "粘贴内容"); };
    $("#pasteClr").onclick = () => { $("#paste").value = ""; };
    const goUrl = () => {
      const raw = $("#rUrl").value.trim();
      const isCurl = /^curl(\.exe)?\s/i.test(raw);
      const us = isCurl ? [raw] : raw.split(/\s+/).filter(u => /^https?:\/\//i.test(u));
      if (!us.length) { A.toast("请粘贴以 http:// 或 https:// 开头的报告链接，或以 curl 开头的命令", true); return; }
      keep(); A.toast("正在读取报告和截图…");
      parse(v, { urls: us }, isCurl ? "接口导入" : decodeURIComponent(us[0].split(/[?#]/)[0].replace(/\/+$/, "").split("/").pop() || "报告"));
    };
    $("#rUrlGo").onclick = goUrl;
    const goTap = () => {
      const ids = $("#tapIds").value.split(/[\s,，;；]+/).filter(Boolean);
      if (!ids.length) { A.toast("请填写执行记录的 logId", true); return; }
      if (!M.tapReady) { A.toast("TAP 接口还没配置：在 skill 目录把 config/tap.example.json 复制成 config/tap.json 并填上地址", true); return; }
      keep(); A.toast("正在从 TAP 读取 " + ids.length + " 个执行记录…");
      parse(v, { tap: ids }, "TAP " + ids[0] + (ids.length > 1 ? " 等" + ids.length + "个" : ""));
    };
    $("#tapGo").onclick = goTap;
    $("#tapIds").onkeydown = e => { if (e.key === "Enter") { e.preventDefault(); goTap(); } };
    $("#tapHow").onclick = () => A.dialog("从 TAP 读取执行结果", (M.tapReady ? "" : '<p class="orange" style="margin-top:0"><b>接口还没配置。</b>在 skill 目录把 <code>config/tap.example.json</code> 复制成 <code>config/tap.json</code>，填上 TAP 地址，重新打开助手。这个文件只在本机，页面上不显示地址。</p>') +
      "<ol style=\"margin-top:0;line-height:1.9;padding-left:18px\"><li>在 TAP 打开这次执行记录，找到它的 <b>logId</b>（执行记录编号）</li><li>填进左边的框，多个用逗号隔开，点 <b>从 TAP 读取</b></li><li>取回的用例在下面确认字段对应后导入</li></ol>" +
      "<p class=\"hint\">要登录时：在本机设置环境变量 <code>TA_TAP_TOKEN</code>，或者在“报告链接”框粘贴一次这个请求的 cURL。凭证只在内存里用，不写进文件。</p>", [{ t: "知道了" }]);
    $("#rUrl").onkeydown = e => { if (e.key === "Enter" && !e.shiftKey && !/^curl/i.test($("#rUrl").value.trim())) { e.preventDefault(); goUrl(); } };
    $("#rUrl").oninput = e => { e.target.rows = /^curl/i.test(e.target.value.trim()) ? 4 : 1; };
    $("#rUrlHow").onclick = () => A.dialog("接口导入：复制 cURL", "<p style=\"margin-top:0\">有的测试平台（例如 TAP）打开报告链接后，用例是页面再向服务器要的，直接读链接只能拿到空壳。这时把那个请求复制给助手：</p><ol style=\"line-height:1.9;padding-left:18px\">" +
      "<li>在浏览器里打开报告，按 <b>F12</b> 打开开发者工具，选 <b>网络（Network）</b>，再选 <b>Fetch/XHR</b></li><li>按 <b>F5</b> 刷新页面，左边会列出页面发出的请求</li>" +
      "<li>逐个点开，看右边的 <b>预览（Preview）</b>：找到里面是用例列表（用例名、结果、报错）的那一个</li><li>在它上面 <b>右键 → 复制 → 复制为 cURL (bash)</b></li>" +
      "<li>回到助手，粘贴到“报告链接”框，点 <b>读取报告</b></li></ol><p class=\"hint\">cURL 里带着你的登录凭证，只在本机用来取数据和截图，不会保存到任何文件；也不要把它发给别人。凭证过期（读不到或提示登录）时，刷新报告页后重新复制。</p>", [{ t: "知道了" }]);
    if (v.parsed) bindMap(root, v);
    if (S.runs.length) bindRunTable(root);
  };

  async function handleFiles(files, v) {
    if (!files.length) return;
    // 手动生成的识别结果（自动识别不可用时的备用办法）
    const ocrF = files.filter(f => /\.ocr\.json$/i.test(f.name));
    for (const f of ocrF) await A.act("/api/ocr/import", { data: await A.fileData(f) }, r => "识别结果已导入，新增 " + r.n + " 张");
    files = files.filter(f => !ocrF.includes(f));
    if (!files.length) return;
    A.toast("正在读取 " + files.length + " 个文件…");
    const list = [];
    for (const f of files) list.push({ name: f.name, data: await A.fileData(f) });
    parse(v, { files: list }, files[0].name);
  }
  async function parse(v, body, first) {
    try {
      const p = await A.api("/api/parse", body);
      if (p.errors.length) A.toast("有 " + p.errors.length + " 个文件无法解析：" + p.errors[0], true);
      else if ((p.notes || []).length) A.toast(p.notes.join("；"), /丢|没有|不到|失败|没认出/.test(p.notes.join("")));
      v.parsed = p; v.table = 0; v.map = p.map;
      if (!v.info.name) v.info.name = String(first || "").replace(/\.[^.]+$/, "");
      await preview(v);
      setTimeout(() => { const el = $("#mapCard"); if (el) el.scrollIntoView({ behavior: "smooth" }); }, 50);
    } catch (e) { A.toast(e.message, true); }
  }
  async function preview(v) {
    try { v.pv = await A.api("/api/parse/preview", { token: v.parsed.token, table: v.table, map: v.map }); }
    catch (e) { A.toast(e.message, true); v.parsed = null; }
    A.render();
  }
  function mapCard(v) {
    const p = v.parsed, t = p.tables[v.table], pv = v.pv || { n: 0, nFail: 0, resVals: [], missing: [], rows: [] };
    let html = '<div class="card" id="mapCard"><div class="card-h"><b>字段对应</b><span class="hint">' + esc(p.kind) + " · " + esc(p.files.join("、")).slice(0, 120) + "</span></div>";
    if (p.tables.length > 1) html += '<div class="form" style="margin-bottom:8px"><label class="fi"><span>用例列表</span><select class="sel" id="mTable">' + p.tables.map((x, i) => '<option value="' + i + '"' + (i === v.table ? " selected" : "") + ">" + esc(x.path) + "（" + x.nrows + " 行）</option>").join("") + "</select></label></div>";
    html += '<div class="map">' + M.FIELDS.map(f => "<label><span>" + f.name + (f.req ? "<i>*</i>" : "") + '</span><select class="sel" data-f="' + f.key + '"><option value="">（不使用）</option>' + t.cols.map(c => '<option value="' + esc(c) + '"' + (v.map[f.key] === c ? " selected" : "") + ">" + esc(c) + "</option>").join("") + "</select></label>").join("") + "</div>";
    html += '<div class="kpis" style="margin:10px 0 6px">' + kpi(pv.n, "共导入", "#3b82f6") + kpi(pv.nFail, "失败（要分析）", "#e5484d") + kpi(pv.n - pv.nFail, "通过 / 其他", "#22a06b") + (p.images ? kpi(p.images, "内嵌截图", "#94a3b8") : "") + "</div>";
    html += '<div style="margin:0 0 6px;display:flex;gap:14px;flex-wrap:wrap" class="hint"><span>执行结果：' + pv.resVals.map(([k, n]) => esc(k) + " × " + n).join("，") + '</span><a data-go="rules" data-opts=\'{"focus":"fail_words"}\'>失败判断不对？</a></div>';
    html += '<div style="margin-top:8px;display:flex;gap:6px;align-items:center">' + (pv.missing.length ? '<span class="hint red">请先对应：' + pv.missing.join("、") + "</span>" : "") +
      '<span class="sp"></span><button class="btn" id="mCancel">取消</button><button class="btn pri" id="mOk"' + (pv.missing.length ? " disabled" : "") + ">" + (v.info.mode === "rerun" ? "导入重跑结果" : "确认导入") + "</button></div></div>";
    return html;
  }
  function bindMap(root, v) {
    A.bindGo($("#mapCard"));
    if ($("#mTable")) $("#mTable").onchange = e => { v.table = +e.target.value; preview(v); };
    $$("[data-f]", root).forEach(s => s.onchange = () => { v.map[s.dataset.f] = s.value; if (!s.value) delete v.map[s.dataset.f]; preview(v); });
    $("#mCancel").onclick = () => { v.parsed = null; A.render(); };
    $("#mOk").onclick = async () => {
      $("#mOk").disabled = true;
      const r = await A.act("/api/import", { token: v.parsed.token, table: v.table, map: v.map, info: v.info }, r => r.msg);
      if (!r) { $("#mOk").disabled = false; return; }
      v.parsed = null; v.info = blankInfo();
      if (r.rerun) A.go("rerun", { run: r.run, flt: "done" }); else A.go("home", { scope: r.run });
    };
  }
})();
