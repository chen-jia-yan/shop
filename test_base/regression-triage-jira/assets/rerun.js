/* ta-assets 3.4.1 */
/* 页面：失败分诊的 ② 重跑 ③ 分派（都按原因归组） */
(function () {
  const A = APP, S = A.S, M = A.M, esc = A.esc, $ = A.$, $$ = A.$$;
  const canPlan = c => !c.parent && !c.rerun;
  const whyNot = c => c.parent ? "这是重跑产生的第 2 次记录" : c.rerun ? "已经重跑过（" + A.rerunText(c) + "）" : "";

  /* ============================== ② 重跑 ============================== */
  const FLT = [["", "全部"], ["go", "建议立即重跑"], ["fix", "处理后再重跑"], ["no", "不需要重跑"], ["other", "其他安排"], ["sent", "已发起、等结果"], ["done", "已重跑"]];
  const fltOk = (c, k) => !k ? true : k === "sent" ? c.rerunReq && canPlan(c) : c.plan.b === k;
  function rerunPage(root, v) {
    if (!S.runs.length) return A.noData(root);
    v.run = S.runs.find(r => r.id === v.run) ? v.run : A.lastRun(); v.flt = v.flt || ""; v.gopen = v.gopen || [];
    const fs = A.failed(v.run).sort((a, b) => a.seq - b.seq || (a.parent ? 1 : -1));
    if (!v.sel) v.sel = fs.filter(c => c.plan.b === "go" && canPlan(c)).map(c => c.uid);
    v.sel = v.sel.filter(u => fs.some(c => c.uid === u && canPlan(c)));
    const shown = fs.filter(c => fltOk(c, v.flt)), pickable = shown.filter(canPlan);
    const allOn = pickable.length > 0 && pickable.every(c => v.sel.includes(c.uid));
    const pass = fs.filter(c => c.rerun === "pass").length, again = fs.filter(c => c.rerun === "fail").length;
    let html = '<div class="card"><div class="form"><label class="fi"><span>批次</span>' + A.runSelect("rRun", v.run) + "</label>" +
      '<label class="fi"><span>查看</span><select class="sel" id="rFlt">' + FLT.map(([k, n]) => '<option value="' + k + '"' + (v.flt === k ? " selected" : "") + ">" + n + "（" + fs.filter(c => fltOk(c, k)).length + "）</option>").join("") + "</select></label>" +
      (pass + again ? '<span class="hint">重跑结果：通过 <b class="ok">' + pass + "</b> · 仍失败 <b class=\"bad\">" + again + "</b></span>" : "") +
      '<span class="sp"></span><button class="btn sm" id="rCopy">复制用例ID</button><button class="btn sm" id="rImp">导入重跑结果</button><button class="btn sm pri" id="rRun1"' + (v.sel.length ? "" : " disabled") + ">一键重跑（" + v.sel.length + "）</button></div></div>";
    const gs = A.groups(shown);
    html += '<div class="card"><div class="tbl-wrap"><table class="tbl rr"><thead><tr><th class="ck"><input type="checkbox" id="rAll" title="' + (allOn ? "全不选" : "全选") + '"' + (allOn ? " checked" : "") + (pickable.length ? "" : " disabled") + "></th><th>编号</th><th>用例ID</th><th>分类 · 原因</th><th>重跑安排</th><th>理由</th><th>重跑结果</th></tr></thead><tbody>" +
      gs.map(g => {
        // 一组一行：同一原因的多条合成摘要，不再逐条列出（“用例清单”看全部）
        const c = g.rep, grouped = g.n > 1, pk = g.cs.filter(canPlan), on = pk.length > 0 && pk.every(x => v.sel.includes(x.uid));
        const done = g.cs.filter(x => x.rerun), rp = g.cs.filter(x => x.rerun === "pass").length, rf = g.cs.filter(x => x.rerun === "fail").length;
        const same = !done.length ? "" : done.length === g.n && (rp === g.n || rf === g.n) ? g.cs[0].rerun : "mix";
        const req = pk.filter(x => x.rerunReq).map(x => String(x.rerunReq)).sort().pop();
        const idCell = grouped
          ? '<div class="gsum"><b>No.' + esc(A.seqRanges(g.cs.map(x => x.seq))) + "</b> 共 " + g.n + ' 条，均为同一原因</div><div class="gids hint">' + g.cs.slice(0, 3).map(x => esc(x.id)).join("、") + (g.n > 3 ? " 等" : "") + ' <a data-glist="' + g.cs.map(x => x.uid).join(",") + '">用例清单 ›</a></div>'
          : '<a data-open="' + c.uid + '" class="mono" title="' + esc(c.name || "") + '">' + esc(c.id) + "</a>" + A.tagChips(c);
        const ck = pk.length ? '<input type="checkbox" data-rg="' + esc(g.key) + '"' + (on ? " checked" : "") + ">" : '<input type="checkbox" disabled title="' + esc(whyNot(c)) + '">';
        const result = !pk.length && c.parent ? '<span class="hint">-</span>' :
          '<select class="sel xs" data-rr="' + g.cs.filter(x => !x.parent).map(x => x.uid).join(",") + '"><option value="">' + (same === "mix" ? "部分已填" : "未重跑") + '</option><option value="pass"' + (same === "pass" ? " selected" : "") + ">" + (grouped ? "全部通过" : "通过") + '</option><option value="fail"' + (same === "fail" ? " selected" : "") + ">" + (grouped ? "全部仍失败" : "仍失败") + "</option></select>" +
          (same === "mix" ? '<div class="hint">通过 ' + rp + " · 仍失败 " + rf + " · 未填 " + (g.n - done.length) + "</div>" : "");
        return '<tr class="' + (on ? "sel " : "") + (grouped ? "grep" : "") + '"><td class="ck">' + ck + "</td>" +
          '<td class="nw">' + (grouped ? '<span class="gn">' + g.n + "</span>" : A.seqLabel(c)) + "</td><td class=\"idc\">" + idCell + "</td>" +
          "<td>" + A.catTag(g.cat) + ' <span class="short">' + esc(c.short) + "</span></td>" +
          '<td class="nw"><div class="rrc">' + A.planCell(g.cs) + (pk.length && c.plan.b !== "no" ? '<button class="btn xs rr1' + (c.plan.b === "go" ? " pri" : "") + '" data-rr1="' + pk.map(x => x.uid).join(",") + '">⟳ 一键重跑' + (pk.length > 1 ? " " + pk.length + " 条" : "") + "</button>" : "") + "</div>" +
          (req ? '<div class="hint">已发起 ' + esc(req.slice(5, 16)) + "</div>" : "") + "</td>" +
          '<td class="hint">' + esc(c.plan.why) + (pk.length < g.n ? "（" + (g.n - pk.length) + " 条已重跑）" : "") + "</td><td>" + result + "</td></tr>";
      }).join("") + "</tbody></table></div>" + (shown.length ? "" : A.emptyBlock("没有这一类的用例")) + "</div>";
    root.innerHTML = html;
    A.bindGo(root);
    $("#rRun").onchange = e => { v.run = e.target.value; v.sel = null; A.render(); };
    $("#rFlt").onchange = e => { v.flt = e.target.value; A.render(); };
    const toggle = (ids, on) => { v.sel = on ? Array.from(new Set(v.sel.concat(ids))) : v.sel.filter(x => !ids.includes(x)); A.render(); };
    $$("[data-rg]", root).forEach(cb => cb.onchange = () => { const g = gs.find(x => x.key === cb.dataset.rg); toggle(g.cs.filter(canPlan).map(c => c.uid), cb.checked); });
    // 表头的勾：全选 ↔ 全不选
    $("#rAll").onchange = () => toggle(pickable.map(c => c.uid), !allOn);
    $$("[data-ps]", root).forEach(s => s.onchange = () => A.setPlan(s.dataset.ps.split(","), s.value));
    $$("[data-rr]", root).forEach(s => s.onchange = () => A.setRerun(s.dataset.rr.split(",").map(u => S.byUid[u]), s.value));
    $$("[data-rr1]", root).forEach(b => b.onclick = () => rerunNow(b.dataset.rr1.split(",").map(u => S.byUid[u])));
    $$("[data-glist]", root).forEach(a => a.onclick = () => A.groupList(a.dataset.glist.split(",")));
    $$("[data-open]", root).forEach(a => a.onclick = () => A.openCase(a.dataset.open));
    const picked = () => v.sel.map(u => S.byUid[u]).filter(Boolean).sort((a, b) => a.seq - b.seq);
    $("#rCopy").onclick = () => { if (!v.sel.length) return A.toast("请先勾选用例", true); A.copy(picked().map(c => c.id).join("\n")); };
    $("#rImp").onclick = () => A.go("import", { info: { name: "", plan: "", device: "", env: "", system: "", mode: "rerun", rerunOf: v.run } });
    $("#rRun1").onclick = () => rerunNow(picked());
  }
  // 一键重跑：失败分诊里每组的“一键重跑”也用这个
  function rerunNow(list) {
    const cs = list.filter(Boolean).sort((a, b) => a.seq - b.seq);
    if (!cs.length) return A.toast("请先勾选用例", true);
    const fixN = cs.filter(c => c.plan.b === "fix").length, noN = cs.filter(c => c.plan.b === "no").length, url = (S.jira.rerunUrl || "").trim();
    A.dialog("一键重跑（" + cs.length + " 条）", (fixN ? '<p style="margin-top:0" class="orange">其中 ' + fixN + " 条是“处理后再重跑”，请确认已处理。</p>" : "") + (noN ? '<p style="margin-top:0" class="orange">其中 ' + noN + " 条建议“不需要重跑”。</p>" : "") +
      '<p class="hint" style="margin-top:0">No.' + A.seqRanges(cs.map(c => c.seq)) + "</p>" + (url ? "<p>发送到重跑接口：<code>" + esc(url) + "</code></p>" : "<p>没有配置重跑接口，会复制用例ID，请到平台粘贴重跑。</p>"),
      [{ t: "取消" }, { t: url ? "确认并发送" : "确认并复制用例ID", pri: true, fn: async () => {
        const r = await A.act("/api/rerun/send", { run: cs[0].run, uids: cs.map(c => c.uid) }, r => r.msg);
        if (r && r.copied) A.copy(r.ids.join("\n"));
      } }]);
  }
  A.rerunNow = rerunNow;

  /* ============================== ③ 分派 ============================== */
  const OWNER_NAME = { 测试: "交给测试", 开发: "交给开发", 部署: "交给部署", 待定: "待判断" };
  function owners() {
    const o = {};
    A.CAT_ORDER.forEach(k => { const w = A.cat(k).owner; if (!w || w === "—") return; (o[w] = o[w] || []).push(k); });
    const order = ["测试", "开发", "部署", "待定"];
    return Object.keys(o).sort((a, b) => (order.indexOf(a) + 1 || 9) - (order.indexOf(b) + 1 || 9)).map(w => ({ k: w, name: OWNER_NAME[w] || "交给" + w, cats: o[w] }));
  }
  const COLS = ["序号", "用例ID", "分类", "原因", "截图"];
  const shotOf = c => c.shots.length ? "有（" + c.shots.length + "）" : c.screenshot ? "见报告" : "无";
  // 一组的截图：几条有图
  const shotsOfGroup = g => { if (g.n === 1) return shotOf(g.rep); const k = g.cs.filter(c => c.shots.length || c.screenshot).length; return k === 0 ? "无" : k === g.n ? "都有" : k + " 条有"; };
  // 一组的序号：No.26–51（26 条）
  const seqOfGroup = g => g.n === 1 ? g.rep.seq + (g.rep.parent ? "（第2次）" : "") : A.seqRanges(g.cs.map(c => c.seq)) + "（" + g.n + " 条）";
  function packGroups(d, scope) { return A.groups(scope.filter(c => d.cats.includes(c.final) && c.rerun !== "pass")); }
  // 复制出去的表格：同一原因一行，用例ID 全部列出（对方要用）
  function packHtml(title, gs) {
    const td = "border:1px solid #c8ccd2;padding:4px 6px;vertical-align:top;";
    return '<p style="font-family:Arial,Microsoft YaHei;font-size:12px;margin:0 0 6px"><b>' + esc(title) + '</b></p><table style="border-collapse:collapse;font-family:Arial,Microsoft YaHei;font-size:12px"><tr>' + COLS.map(h => '<th style="' + td + 'background:#eef1f5;text-align:left">' + h + "</th>").join("") + "</tr>" +
      gs.map(g => "<tr>" + '<td style="' + td + 'white-space:nowrap">' + esc(seqOfGroup(g)) + '</td><td style="' + td + '">' + (g.n > 1 ? "均为同一原因：<br>" : "") + g.cs.map(c => esc(c.id)).join("<br>") + "</td>" +
        '<td style="' + td + '">' + esc(A.cat(g.cat).name) + '</td><td style="' + td + '">' + esc(g.rep.short) + "<br><span style=\"color:#666\">" + esc(A.todo(g.cat)) + "</span></td>" +
        '<td style="' + td + '">' + shotsOfGroup(g) + "</td></tr>").join("") + "</table>";
  }
  function dispatchPage(root, v) {
    if (!S.runs.length) return A.noData(root);
    const OW = owners();
    v.run = S.runs.find(r => r.id === v.run) ? v.run : A.lastRun(); if (!OW.some(x => x.k === v.who)) v.who = (OW.find(x => x.k === "开发") || OW[0]).k;
    const scope = A.failed(v.run), skip = scope.filter(c => c.rerun === "pass").length;
    const d = OW.find(x => x.k === v.who), gs = packGroups(d, scope), n = gs.reduce((a, g) => a + g.n, 0);
    const title = "【" + d.name + "】" + A.runName(v.run) + "：共 " + n + " 条，" + gs.length + " 个原因";
    let html = '<div class="card"><div class="form"><label class="fi"><span>批次</span>' + A.runSelect("dRun", v.run) + "</label>" + (skip ? '<span class="hint">重跑已通过的 ' + skip + " 条不列入</span>" : "") + "</div></div>";
    html += '<div class="dispatch">' + OW.map(x => {
      const cs = scope.filter(c => x.cats.includes(c.final) && c.rerun !== "pass");
      return '<button class="dp' + (x.k === v.who ? " on" : "") + (cs.length ? "" : " zero") + '" data-who="' + esc(x.k) + '"><div class="dp-h"><b>' + x.name + '</b><span class="num">' + cs.length + '</span></div><div class="dp-cats">' + x.cats.filter(k => cs.some(c => c.final === k)).map(k => A.catTag(k) + " " + cs.filter(c => c.final === k).length).join(" ") + "</div></button>";
    }).join("") + "</div>";
    html += '<div class="card"><div class="card-h"><b>' + esc(title) + '</b><span class="sp"></span><button class="btn sm pri" id="pkRich"' + (n ? "" : " disabled") + '>复制为表格</button><button class="btn sm" id="pkText"' + (n ? "" : " disabled") + ">复制为文字</button></div>" +
      (n ? '<div class="tbl-wrap"><table class="tbl dsp"><thead><tr>' + COLS.map(h => "<th>" + h + "</th>").join("") + "</tr></thead><tbody>" +
        gs.map(g => {
          const c = g.rep, grouped = g.n > 1;
          const idCell = grouped
            ? '<div class="gsum"><b>No.' + esc(A.seqRanges(g.cs.map(x => x.seq))) + "</b> 共 " + g.n + ' 条，均为同一原因</div><div class="gids hint">' + g.cs.slice(0, 3).map(x => esc(x.id)).join("、") + (g.n > 3 ? " 等" : "") + ' <a data-glist="' + g.cs.map(x => x.uid).join(",") + '">用例清单 ›</a></div>'
            : '<a data-open="' + c.uid + '" class="mono">' + esc(c.id) + "</a>";
          return '<tr class="' + (grouped ? "grep" : "") + '"><td class="nw">' + (grouped ? '<span class="gn">' + g.n + "</span>" : A.seqLabel(c)) + '</td><td class="idc">' + idCell + "</td>" +
            "<td>" + A.catTag(g.cat) + '</td><td class="basis"><span class="short">' + esc(c.short) + '</span><div class="hint">' + esc(A.todo(g.cat)) + "</div></td>" +
            '<td class="nw">' + shotsOfGroup(g) + (grouped ? ' <a data-open="' + c.uid + '" class="hint">看代表</a>' : "") + "</td></tr>";
        }).join("") + "</tbody></table></div>" : A.emptyBlock("没有用例")) + "</div>";
    root.innerHTML = html;
    $("#dRun").onchange = e => { v.run = e.target.value; A.render(); };
    $$("[data-who]", root).forEach(b => b.onclick = () => { v.who = b.dataset.who; A.render(); });
    $$("[data-open]", root).forEach(a => a.onclick = () => A.openCase(a.dataset.open));
    $$("[data-glist]", root).forEach(a => a.onclick = () => A.groupList(a.dataset.glist.split(",")));
    const text = () => title + "\n" + [COLS].concat(gs.map(g => [seqOfGroup(g), (g.n > 1 ? "均为同一原因：" : "") + g.cs.map(c => c.id).join("、"), A.cat(g.cat).name, g.rep.short + "；" + A.todo(g.cat), shotsOfGroup(g)])).map(r => r.map(x => String(x).replace(/[\t\n]+/g, " ")).join("\t")).join("\n");
    if ($("#pkRich")) $("#pkRich").onclick = () => A.copyRich(packHtml(title, gs), text());
    if ($("#pkText")) $("#pkText").onclick = () => A.copy(text());
  }

  A.composite("triage", [
    ["main", "① 分诊", A.triageMain, () => S.cases.filter(c => c.failed && c.queue).length],
    ["rerun", "② 重跑", rerunPage, () => S.cases.filter(c => c.failed && c.plan.b === "go" && canPlan(c)).length],
    ["dispatch", "③ 分派", dispatchPage],
  ]);
})();
