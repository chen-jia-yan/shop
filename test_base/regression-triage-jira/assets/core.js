/* ta-assets 3.4.1 */
/* 框架：和本机服务通信、菜单、通用组件。页面不做任何分析，数据和结论都来自 /api/state。 */
window.APP = (function () {
  const S = { runs: [], cases: [], drafts: [], rules: {}, custom: [], lexicon: [], teamLexicon: [], changelog: [], corrections: [], basis: [], insights: {}, jira: {}, jiraLog: [], settings: {}, ocr: {}, view: {}, byUid: {} };
  const M = {};  // 分类、判定等级、重跑建议、规则名称等（来自 Python）
  // 分析报告（ta.py report 生成的单个 HTML 文件）：数据和截图都在文件里，只能查看，不连本机服务
  const SNAP = window.TA_SNAPSHOT || null;
  const RO = "这是分析报告，只能查看。要修改，请点右上角“在助手中打开”（先双击桌面的“测试分析助手”），或在终端里告诉 AI 要改什么";
  let ready = false;

  /* ---------- 本机服务（断开后自动重连） ---------- */
  async function api(path, body) {
    if (SNAP) throw new Error(RO);
    let r;
    try { r = await fetch(path, { method: "POST", headers: { "Content-Type": "application/json", "X-TA": "1" }, body: JSON.stringify(body || {}) }); }
    catch (e) { offline(); throw new Error("和测试分析助手的连接断开了，正在重连…"); }
    const j = await r.json().catch(() => ({ error: "服务返回的内容不对（HTTP " + r.status + "）" }));
    if (!r.ok) throw new Error(j.error || "HTTP " + r.status);
    return j;
  }
  async function refresh(noRender) {
    let st;
    try {
      if (SNAP) st = JSON.parse(JSON.stringify(SNAP.state));
      else { const r = await fetch("/api/state", { cache: "no-store" }); st = await r.json(); if (!r.ok) throw new Error(st.error || "HTTP " + r.status); }
    } catch (e) { offline(); return false; }
    const view = S.view;
    Object.keys(M).forEach(k => delete M[k]); Object.assign(M, st.meta); delete st.meta;
    Object.assign(S, st); S.view = view;
    S.byUid = {}; S.cases.forEach(c => { S.byUid[c.uid] = c; });
    details = {};
    APP.CAT_ORDER = M.CAT_ORDER;
    ready = true;
    pollOcr();
    if (!noRender) render();
    return true;
  }
  // 发请求 → 重新取数据 → 刷新页面；出错时提示
  async function act(path, body, msg) {
    try {
      const r = await api(path, body);
      await refresh();
      if (msg) toast(typeof msg === "function" ? msg(r) : msg);
      return r;
    } catch (e) { toast(e.message, true); return null; }
  }
  // 证据抽屉要的完整日志、证据、截图文字：点开时才取（报告里直接带着）
  let details = {};
  async function detail(uid) {
    if (SNAP) return (SNAP.state.details || {})[uid] || {};
    if (details[uid]) return details[uid];
    const r = await fetch("/api/case/detail?uid=" + encodeURIComponent(uid), { cache: "no-store" }).catch(() => null);
    if (!r) { offline(); return {}; }
    const j = await r.json().catch(() => ({}));
    if (r.ok) details[uid] = j;
    return j;
  }

  // 断线：盖一层提示，每 3 秒重连一次，连上后自动刷新（电脑睡眠、网络切换后也能接着用）
  let offTimer = null, quitting = false;
  function offline(msg) {
    if (SNAP) return;
    if (!$(".offline")) document.body.insertAdjacentHTML("beforeend", '<div class="offline"><div class="off-box"><i class="off-spin"></i><b id="offT"></b><p id="offP"></p><div><button class="btn pri" id="offGo">立即重连</button></div></div></div>');
    $("#offT").textContent = quitting ? "测试分析助手已退出" : "连接断开了，正在自动重连…";
    $("#offP").innerHTML = msg || (quitting ? "可以关闭这个页面。下次双击桌面的“测试分析助手”打开，数据都在。" : "数据都已保存。如果一直连不上，双击桌面的“测试分析助手”重新打开，这个页面会自动接上。");
    $("#offGo").onclick = () => reconnect(true);
    if (!offTimer && !quitting) offTimer = setInterval(reconnect, 3000);
  }
  async function reconnect(manual) {
    const ok = await fetch("/api/ping", { cache: "no-store" }).then(r => r.ok).catch(() => false);
    if (!ok) { if (manual) toast("还连不上，请确认测试分析助手已打开", true); return false; }
    clearInterval(offTimer); offTimer = null; quitting = false;
    const o = $(".offline"); if (o) o.remove();
    await refresh(); toast("已重新连上");
    return true;
  }

  let ocrTimer = null;
  function pollOcr() {
    const bar = $("#ocrBar");
    if (bar) bar.innerHTML = S.ocr.running ? '<i class="off-spin sm"></i>' + esc(S.ocr.msg || "正在识别截图文字…") : "";
    if (SNAP || !S.ocr.running || ocrTimer) return;
    ocrTimer = setTimeout(async () => {
      ocrTimer = null;
      const o = await fetch("/api/ocr", { cache: "no-store" }).then(r => r.json()).catch(() => ({}));
      if (o.running) { S.ocr = o; pollOcr(); return; }
      await refresh(); if (o.msg) toast(o.msg);
    }, 2000);
  }
  const fileData = f => new Promise((res, rej) => { const r = new FileReader(); r.onload = () => res(r.result); r.onerror = () => rej(r.error); r.readAsDataURL(f); });
  const fileText = f => new Promise((res, rej) => { const r = new FileReader(); r.onload = () => res(r.result); r.onerror = () => rej(r.error); r.readAsText(f, "utf-8"); });

  /* ---------- 小工具 ---------- */
  const esc = s => String(s == null ? "" : s).replace(/[&<>"']/g, ch => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch]));
  const $ = (sel, root) => (root || document).querySelector(sel);
  const $$ = (sel, root) => Array.from((root || document).querySelectorAll(sel));
  function highlight(text, hits) {
    let s = esc(text);
    (hits || []).filter(h => h && h.length > 1).forEach(h => { const e = esc(h).replace(/[.*+?^${}()|[\]\\]/g, "\\$&"); s = s.replace(new RegExp(e, "gi"), m => "<mark>" + m + "</mark>"); });
    return s;
  }
  let tt;
  function toast(msg, err) { const t = $("#toast"); t.textContent = msg; t.className = "show" + (err ? " err" : ""); clearTimeout(tt); tt = setTimeout(() => { t.className = ""; }, 2800); }
  function copy(text) {
    const ta = document.createElement("textarea");
    ta.value = text; ta.style.position = "fixed"; ta.style.opacity = "0"; document.body.appendChild(ta); ta.select();
    let ok = false; try { ok = document.execCommand("copy"); } catch (e) {}
    document.body.removeChild(ta);
    if (ok) { toast("已复制到剪贴板"); return; }
    if (navigator.clipboard) navigator.clipboard.writeText(text).then(() => toast("已复制到剪贴板"), () => showText("请手动复制", text)); else showText("请手动复制", text);
  }
  function showText(title, text) { dialog(title, '<textarea class="ta" style="height:360px" readonly>' + esc(text) + "</textarea>", [{ t: "关闭" }]); const ta = $("#dlg textarea"); ta.focus(); ta.select(); }
  // 复制成表格：粘贴到 Outlook、Teams、Excel 时保留表格
  function copyRich(html, text) {
    const box = document.createElement("div");
    box.contentEditable = "true"; box.innerHTML = html; box.style.cssText = "position:fixed;left:-9999px;top:0;opacity:0";
    document.body.appendChild(box);
    const sel = getSelection(), rg = document.createRange(); rg.selectNodeContents(box); sel.removeAllRanges(); sel.addRange(rg);
    let ok = false; try { ok = document.execCommand("copy"); } catch (e) {}
    sel.removeAllRanges(); box.remove();
    if (ok) toast("已复制为表格"); else copy(text);
  }
  function download(name, data, type) {
    const blob = data instanceof Blob ? data : new Blob([data], { type: type || "text/plain;charset=utf-8" });
    const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = name;
    document.body.appendChild(a); a.click(); setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 500);
  }
  const fetchDownload = (url, name) => { const a = document.createElement("a"); a.href = url; a.download = name || ""; document.body.appendChild(a); a.click(); a.remove(); };
  const now = () => new Date().toLocaleString();
  const runName = id => (S.runs.find(r => r.id === id) || {}).name || "-";
  const cat = k => M.CATS[k] || M.CATS.TBD || { name: k, color: "#a1a7b3" };
  const catTag = k => '<span class="ctag" style="--c:' + cat(k).color + '">' + esc(cat(k).name) + "</span>";
  const todo = k => cat(k).todo || cat(k).criteria || "";
  // 判定等级：规则 / 历史 / AI / 截图确认的算助手已确认；建议、待判断要人看
  const levelTag = c => { const l = c.level || "pending"; return '<span class="lv" style="--c:' + (M.LEVEL_COLOR[l] || "#a1a7b3") + '">' + esc(M.LEVELS[l] || l) + "</span>"; };
  const statusTag = levelTag;
  const shortTime = t => String(t || "").replace(/^\d{4}[-/]/, "").replace("T", " ").slice(0, 11);
  const reviewMark = c => c.reviewed && c.review ? '<span class="rv" title="复核人 ' + esc(c.review.by) + " · " + esc(c.review.at) + '"><i>✓</i>' + esc(c.review.by) + "<small>" + esc(shortTime(c.review.at)) + "</small></span>" : "";
  const planName = c => { const p = c.plan || { b: "no" }; return p.b === "done" ? (c.rerun === "pass" ? "重跑通过" : c.r2 && c.r2.same === false ? "重跑失败·报错不同" : "重跑失败·同一问题") : M.PLAN[p.b] + (p.b === "other" && c.planSet && c.planSet.note ? "：" + c.planSet.note : ""); };
  const planTag = c => { const p = c.plan || { b: "no" }; return '<span class="tag ' + M.PLAN_COLOR[p.b] + '" title="' + esc(p.why) + '">' + esc(planName(c)) + (c.planSet && p.b !== "done" ? '<i class="by">人工</i>' : "") + "</span>"; };
  const caseLabel = c => esc(c.id) + (c.parent ? ' <span class="tag gray xs">重跑第2次</span>' : "");
  // 编号：批次里的执行顺序 1、2、3…（重跑产生的第 2 次记录标“·2”）
  const seqLabel = c => '<b class="seq">' + c.seq + (c.parent ? "<sup>·2</sup>" : "") + "</b>";
  const tagChips = c => (c.tags || []).map(t => M.TAGS[t] ? '<span class="mtag" style="--c:' + M.TAGS[t].color + '" title="' + esc(M.TAGS[t].desc) + (t === "known" && c.knownKey ? "：" + esc(c.knownKey) : "") + (t === "persist" && c.persistN ? "（连续 " + c.persistN + " 批）" : "") + '">' + esc(M.TAGS[t].name) + "</span>" : "").join("");
  function seqRanges(nums) {
    const a = Array.from(new Set(nums)).sort((x, y) => x - y), out = [];
    for (let i = 0; i < a.length; i++) { let j = i; while (j + 1 < a.length && a[j + 1] === a[j] + 1) j++; out.push(j - i >= 2 ? a[i] + "–" + a[j] : j > i ? a[i] + "、" + a[j] : String(a[i])); i = j; }
    return out.join("、");
  }
  // 同一分类、同一报错指纹的用例归成一组（和 Python 的 groups_of 一样）
  function groups(cs) {
    const g = {}; cs.forEach(c => { const k = c.grp || c.final + "|" + (c.sig || ""); (g[k] = g[k] || []).push(c); });
    const order = {}; (M.CAT_ORDER || []).forEach((k, i) => { order[k] = i; });
    return Object.entries(g).map(([key, list]) => { list.sort((a, b) => a.seq - b.seq || (a.parent ? 1 : -1)); return { key, cat: list[0].final, cs: list, rep: list[0], n: list.length }; })
      .sort((a, b) => (order[a.cat] ?? 99) - (order[b.cat] ?? 99) || b.n - a.n || a.rep.seq - b.rep.seq);
  }
  const emptyBlock = (title, text, btn) => '<div class="empty"><b>' + title + "</b>" + (text || "") + (btn ? '<div style="margin-top:12px">' + btn + "</div>" : "") + "</div>";
  const failed = runId => S.cases.filter(c => c.failed && (!runId || c.run === runId));
  // 分析报告默认显示生成报告的那一批（报告里也带着之前的批次，用于周期统计和趋势）
  const lastRun = () => SNAP && SNAP.focus && S.runs.some(r => r.id === SNAP.focus) ? SNAP.focus : S.runs.length ? S.runs[S.runs.length - 1].id : "";
  const runSelect = (id, val, all) => '<select class="sel" id="' + id + '">' + (all ? '<option value="">全部批次</option>' : "") + S.runs.slice().reverse().map(r => '<option value="' + r.id + '"' + (val === r.id ? " selected" : "") + ">" + esc(r.name) + (r.system ? " · " + esc(r.system) : "") + "</option>").join("") + "</select>";
  const catOptions = (val, blank) => (blank ? '<option value="">' + blank + "</option>" : "") + (M.CAT_ORDER || Object.keys(M.CATS)).map(k => '<option value="' + k + '"' + (val === k ? " selected" : "") + ">" + esc(M.CATS[k].name) + " · " + k + "</option>").join("");
  const who = () => S.settings.reviewer || "";
  function bindGo(root) { $$("[data-go]", root).forEach(b => b.onclick = () => go(b.dataset.go, b.dataset.opts ? JSON.parse(b.dataset.opts) : null)); }
  const noData = root => { root.innerHTML = '<div class="card">' + emptyBlock("还没有导入数据", "", '<button class="btn pri" data-go="import">去导入</button>') + "</div>"; bindGo(root); };

  /* ---------- 对话框、抽屉 ---------- */
  function dialog(title, body, buttons) {
    $("#dlg").style.width = ""; $("#dlgT").textContent = title; $("#dlgB").innerHTML = body;
    const f = $("#dlgF"); f.innerHTML = "";
    (buttons || [{ t: "关闭" }]).forEach(b => {
      const el = document.createElement("button"); el.className = "btn" + (b.pri ? " pri" : ""); el.textContent = b.t;
      el.onclick = async () => { if (b.fn && (await b.fn()) === false) return; closeDialog(); }; f.appendChild(el);
    });
    $("#mask").classList.add("open"); $("#dlg").classList.add("open");
  }
  function closeDialog() { $("#dlg").classList.remove("open"); if (!$("#drawer").classList.contains("open")) $("#mask").classList.remove("open"); }
  let drawerFn = null;
  function drawer(title, body, foot, reopen) {
    drawerFn = reopen || null;
    $("#drwT").innerHTML = title; $("#drwB").innerHTML = body; $("#drwF").innerHTML = foot || "";
    $("#mask").classList.add("open"); $("#drawer").classList.add("open");
  }
  function closeDrawer() { drawerFn = null; $("#drawer").classList.remove("open"); $("#mask").classList.remove("open"); $("#dlg").classList.remove("open"); }
  const drawerOpen = () => $("#drawer").classList.contains("open");

  /* ---------- 菜单 ---------- */
  const MENU = [
    { id: "home", name: "工作台", crumb: "工作台", ic: "◎" },
    { grp: "测试分析" },
    { id: "import", name: "数据导入", crumb: "测试分析 / 数据导入", ic: "⇪" },
    { id: "triage", name: "失败分诊", crumb: "测试分析 / 失败分诊", ic: "⚑", badge: () => S.cases.filter(c => c.failed && c.queue).length },
    { grp: "缺陷提报" },
    { id: "jira", name: "Jira 提报", crumb: "缺陷提报 / Jira 提报", ic: "✎", badge: () => S.drafts.filter(d => d.status === "draft").length },
    { grp: "设置" },
    { id: "config", name: "配置", crumb: "设置 / 配置", ic: "⚙", badge: () => S.corrections.filter(x => !x.test.ok).length + (S.basis || []).filter(x => x.status === "pending").length },
  ].filter(m => !(SNAP && m.id === "import"));
  const ALIAS = { rerun: ["triage", "rerun"], dispatch: ["triage", "dispatch"], rules: ["config", "rules"], custom: ["config", "rules", "add"], lexicon: ["config", "rules", "add"], corrections: ["config", "rules", "corr"], changelog: ["config", "rules", "log"], categories: ["config", "rules"] };
  const SUBS = {}, PAGES = {}, hist = [];
  let cur = "home";
  function composite(id, tabs) {
    SUBS[id] = tabs;
    PAGES[id] = (root, v) => {
      if (!tabs.find(t => t[0] === v.sub)) v.sub = tabs[0][0];
      root.innerHTML = (tabs.length > 1 ? '<div class="ptabs">' + tabs.map(([k, n, , bd]) => { const b = bd ? bd() : 0; return '<button data-sub="' + k + '" class="' + (v.sub === k ? "on" : "") + '">' + n + (b ? "<i>" + b + "</i>" : "") + "</button>"; }).join("") + "</div>" : "") + '<div id="subBody"></div>';
      $$("[data-sub]", root).forEach(b => b.onclick = () => go(id, { sub: b.dataset.sub }));
      const t = tabs.find(x => x[0] === v.sub), key = id + ":" + v.sub;
      t[2]($("#subBody", root), S.view[key] || (S.view[key] = {}));
    };
  }
  function go(id, opts, noPush) {
    let target = id;
    if (ALIAS[id]) { const [p, s, t] = ALIAS[id]; id = p; (S.view[p] = S.view[p] || {}).sub = s; target = p + ":" + s; (S.view[target] = S.view[target] || {}).tab = t || (s === "rules" ? "basis" : undefined); }
    else if (SUBS[id] && opts) { const s = opts.sub || (S.view[id] || {}).sub || SUBS[id][0][0]; (S.view[id] = S.view[id] || {}).sub = s; target = id + ":" + s; opts = Object.assign({}, opts); delete opts.sub; }
    else if (SUBS[id]) target = id + ":" + ((S.view[id] || {}).sub || SUBS[id][0][0]);
    if (!MENU.find(x => x.id === id)) return;
    const before = cur + ":" + ((S.view[cur] || {}).sub || "");
    if (!noPush && id + ":" + ((S.view[id] || {}).sub || "") !== before) { hist.push(before); if (hist.length > 30) hist.shift(); }
    // 失败分诊：每次从别的页面进来，分类都恢复成折叠
    if (target === "triage:main" && before !== "triage:main" && S.view[target]) delete S.view[target].open;
    cur = id;
    if (opts && Object.keys(opts).length) S.view[target] = Object.assign(S.view[target] || {}, opts);
    $("#content").scrollTop = 0;
    render();
  }
  function back() {
    while (hist.length) {
      const [p, s] = hist.pop().split(":");
      if (MENU.find(x => x.id === p) && (p !== cur || s !== ((S.view[cur] || {}).sub || ""))) { if (s) (S.view[p] = S.view[p] || {}).sub = s; go(p, null, true); return; }
    }
    go("home", null, true);
  }
  function renderMenu() {
    $("#menu").innerHTML = MENU.map(m => {
      if (m.grp) return '<li class="grp">' + m.grp + "</li>";
      const n = m.badge ? m.badge() : 0;
      return '<li class="it' + (m.id === cur ? " on" : "") + '" data-go="' + m.id + '"><i class="mi">' + m.ic + "</i>" + m.name + (n ? '<span class="cnt">' + n + "</span>" : "") + "</li>";
    }).join("");
    $$("#menu [data-go]").forEach(li => li.onclick = () => go(li.dataset.go));
    const m = MENU.find(x => x.id === cur), sub = SUBS[cur] && SUBS[cur].length > 1 && (SUBS[cur].find(t => t[0] === (S.view[cur] || {}).sub) || SUBS[cur][0]);
    $("#crumb").innerHTML = (hist.length && cur !== "home" ? '<button class="btn sm" id="backBtn">← 返回</button>' : "") + '<a id="crumbHome">首页</a> / <b>' + esc(m.crumb) + (sub ? " / " + esc(sub[1].replace(/^[①-⑨]\s*/, "")) : "") + "</b>";
    if ($("#backBtn")) $("#backBtn").onclick = back;
    $("#crumbHome").onclick = () => go("home");
    const fb = failed().filter(c => !c.parent).length, q = S.cases.filter(c => c.failed && c.queue).length;
    $("#projInfo").innerHTML = (S.runs.length ? "已导入 " + S.runs.length + " 个批次" : "尚未导入数据") + "<small>" + (S.runs.length ? "失败 " + fb + " 条 · 待你看 " + q + " 条" : "&nbsp;") + "</small>";
    const wb = $("#whoBtn");
    if (wb) {
      if (SNAP) wb.remove();
      else {
        wb.textContent = "复核人：" + (who() || "未设置") + " · 改";
        wb.onclick = () => dialog("复核人", '<p class="hint" style="margin-top:0">确认、改判、修改判断依据时记下的名字（√ 标识里显示）。</p><label class="fi"><span>姓名</span><input class="inp" id="whoNew" value="' + esc(who()) + '"></label>',
          [{ t: "取消" }, { t: "保存", pri: true, fn: async () => { const n = $("#whoNew").value.trim(); if (!n) { toast("请填写姓名", true); return false; } await act("/api/settings", { key: "reviewer", value: n }, "已保存"); } }]);
      }
    }
  }
  function render() {
    if (!ready) return;
    renderMenu();
    const c = $("#content");
    c.innerHTML = "";
    const box = document.createElement("div"); box.className = "page"; c.appendChild(box);
    (PAGES[cur] || (r => { r.innerHTML = emptyBlock("页面不存在"); }))(box, S.view[cur] || (S.view[cur] = {}));
    if (drawerFn && drawerOpen()) drawerFn();
  }

  async function init() {
    $("#mask").onclick = closeDrawer; $("#drwX").onclick = closeDrawer; $("#dlgX").onclick = closeDialog;
    document.addEventListener("keydown", e => {
      if (e.key === "Escape") closeDrawer();
      if (e.altKey && e.key === "ArrowLeft") { e.preventDefault(); if (drawerOpen()) closeDrawer(); else back(); }
    });
    if (SNAP) return initSnapshot();
    // 告诉本机服务页面还开着（页面全关掉一段时间后服务才自动退出；电脑睡眠不算）
    const ping = () => fetch("/api/ping", { cache: "no-store" }).then(r => { if (r.ok && $(".offline") && !quitting) reconnect(); }).catch(() => offline());
    setInterval(ping, 30000);
    document.addEventListener("visibilitychange", () => { if (!document.hidden) ping(); });
    window.addEventListener("online", () => reconnect());
    $("#quitBtn").onclick = () => dialog("退出助手", "关闭本机服务？数据都已保存，下次打开还在。" + (S.ocr.running ? "<br><b>截图文字还在识别，退出后下次打开会接着识别。</b>" : ""),
      [{ t: "取消" }, { t: "退出", pri: true, fn: async () => { quitting = true; await api("/api/quit").catch(() => {}); clearInterval(offTimer); offTimer = null; offline(); } }]);
    // 页面先出来（骨架），数据在后台加载好再画
    if (await refresh(true)) render();
  }
  // 分析报告：标明只能查看；导出 CSV 用文件里带的数据；其他要连服务的操作给出提示
  async function initSnapshot() {
    const live = "http://127.0.0.1:" + (SNAP.port || 8765) + "/";
    $("#quitBtn").remove();
    $(".head .right").innerHTML = '<span class="snap">分析报告 · ' + esc(SNAP.run) + " · 生成于 " + esc(SNAP.at) + ' · 只能查看</span><a class="btn sm" href="' + live + '" target="_blank" title="要先双击桌面的“测试分析助手”启动；在助手里可以改分类、重跑、提 Jira">在助手中打开</a>';
    document.addEventListener("click", e => {
      const a = e.target.closest && e.target.closest('a[href^="/api/"], a[href^="/files/"]');
      if (!a) return;
      e.preventDefault();
      if (a.getAttribute("href").indexOf("/api/export/cases.csv") === 0) download("失败分诊_" + SNAP.run + ".csv", SNAP.csv, "text/csv;charset=utf-8");
      else toast(RO, true);
    }, true);
    await refresh(true);
    render();
  }

  return { S, M, SNAP, api, refresh, act, detail, fileData, fileText, esc, $, $$, highlight, toast, copy, copyRich, showText, download, fetchDownload, now, runName, cat, catTag, todo, levelTag, statusTag, reviewMark, planName, planTag,
    caseLabel, seqLabel, tagChips, seqRanges, groups, shortTime, emptyBlock, failed, lastRun, runSelect, catOptions, who, bindGo, noData, dialog, closeDialog, drawer, closeDrawer, drawerOpen, go, back, render, PAGES, composite, init, CAT_ORDER: [] };
})();
