/* ta-assets 3.4.1 */
/* 页面：失败分诊（按分类 → 同一原因归组）与证据抽屉。重跑、分派在 rerun.js。 */
(function () {
  const A = APP, S = A.S, M = A.M, esc = A.esc, $ = A.$, $$ = A.$$;
  const needCheck = c => !c.override && c.auto.checkKind && !c.dataCheck;
  const canPlan = c => !c.parent && !c.rerun;
  const rerunText = c => c.rerun === "pass" ? "重跑通过" : c.rerun === "fail" ? (c.r2 && c.r2.same === false ? "重跑失败（报错不同）" : "重跑失败（同一问题）") : "";
  A.needCheck = needCheck; A.rerunText = rerunText;

  // 第一次确认 / 改判时问一下复核人姓名，以后自动带上
  function ensureWho(fn) {
    if (A.who() || A.SNAP) return fn();
    A.dialog("复核人", '<p class="hint" style="margin-top:0">确认和改判都会记下复核人和时间（√ 标识），只问这一次；要换人点左侧栏底部的“复核人”。</p><label class="fi"><span>姓名</span><input class="inp" id="whoIn" placeholder="例如：张三"></label>',
      [{ t: "取消" }, { t: "确定", pri: true, fn: async () => {
        const v = $("#whoIn").value.trim(); if (!v) { A.toast("请填写姓名", true); return false; }
        await A.api("/api/settings", { key: "reviewer", value: v }).catch(() => {}); S.settings.reviewer = v;
        setTimeout(fn, 30);
      } }]);
  }
  A.ensureWho = ensureWho;
  const review = (uids, on) => ensureWho(() => A.act("/api/case", { uids, set: { review: on ? { by: A.who() } : null }, by: A.who() }, on ? "已确认 " + uids.length + " 条（" + A.who() + "）" : "已取消确认"));
  A.review = review;
  // 重跑安排：按建议 / 立即重跑 / 处理后再重跑 / 不需要重跑 / 其他安排（要写明）
  function setPlan(uids, b) {
    const cs = uids.map(u => S.byUid[u]).filter(c => c && canPlan(c));
    if (!cs.length) return A.toast("这些用例已经重跑过了", true);
    const ids = cs.map(c => c.uid);
    if (b === "other") return A.dialog("其他安排", '<p class="hint" style="margin-top:0">' + cs.map(c => "No." + c.seq).join("、") + '</p><textarea class="ta" id="psNote" rows="3" placeholder="例如：等下周版本部署后统一重跑；交给 LAS 组手工验证"></textarea>',
      [{ t: "取消" }, { t: "保存", pri: true, fn: () => { const n = $("#psNote").value.trim(); if (!n) { A.toast("请写明怎么安排", true); return false; } return A.act("/api/case", { uids: ids, set: { planSet: { b, note: n } }, by: A.who() }, "已保存重跑安排"); } }]);
    return A.act("/api/case", { uids: ids, set: { planSet: b ? { b } : null }, by: A.who() }, b ? "重跑安排：" + M.PLAN[b] : "已恢复为助手建议");
  }
  A.setPlan = setPlan;
  function planCell(cs) {
    const c = cs[0];
    if (!cs.some(canPlan)) return A.planTag(c);
    const cur = c.planSet ? c.planSet.b : "";
    return '<select class="sel xs plan ' + M.PLAN_COLOR[c.plan.b] + '" data-ps="' + cs.filter(canPlan).map(x => x.uid).join(",") + '" title="' + esc(c.plan.why) + '">' +
      '<option value=""' + (cur ? "" : " selected") + ">" + (cur ? "按助手建议" : esc(M.PLAN[c.plan.b])) + "</option>" +
      ["go", "fix", "no", "other"].filter(k => cur || k !== c.plan.b).map(k => '<option value="' + k + '"' + (cur === k ? " selected" : "") + ">" + (cur === k ? "✎ " : "") + M.PLAN[k] + "</option>").join("") + "</select>" +
      (c.planSet && c.planSet.note ? '<div class="hint clip" title="' + esc(c.planSet.note) + '">' + esc(c.planSet.note) + "</div>" : "");
  }
  A.planCell = planCell;
  function reviewCell(cs) {
    const done = cs.filter(c => c.reviewed).length;
    if (done === cs.length) return A.reviewMark(cs[0]) + (cs.length > 1 ? '<small class="hint"> 共 ' + cs.length + "</small>" : "");
    const q = cs.some(c => c.queue);
    return (done ? '<span class="hint">' + done + "/" + cs.length + " </span>" : "") + '<button class="btn xs' + (q ? " pri" : "") + '" data-rv="' + cs.filter(c => !c.reviewed).map(c => c.uid).join(",") + '" title="看过证据，同意这个分类">' + (cs.length - done > 1 ? "确认 " + (cs.length - done) + " 条" : "确认") + "</button>";
  }
  function checkCell(c) {
    const k = c.auto.checkKind && !c.override ? M.CHECK_KINDS[c.auto.checkKind] : null;
    if (!k) return "";
    return '<select class="sel xs' + (c.dataCheck ? "" : " todo") + '" data-dc="' + c.uid + '" title="' + esc(k.what) + '"><option value="">待核查：' + esc(k.name.split(" → ")[0]) + "</option>" + Object.entries(k.options).map(([ok, o]) => '<option value="' + ok + '"' + (c.dataCheck === ok ? " selected" : "") + ">" + esc(o[0]) + " → " + esc(A.cat(o[1]).name) + "</option>").join("") + "</select>";
  }

  /* ============================== ① 分诊 ============================== */
  const ST = [["", "全部"], ["queue", "待你看"], ["auto", "助手已确认"], ["reviewed", "已复核"], ["manual", "人工改判"], ["check", "待人工核查"]];
  const stOk = (c, st) => st === "queue" ? c.queue : st === "auto" ? !["suggest", "pending", "manual"].includes(c.level) : st === "reviewed" ? c.reviewed : st === "manual" ? !!c.override : st === "check" ? needCheck(c) : true;
  function filterCases(v, st) {
    const q = (v.q || "").toLowerCase(); st = st === undefined ? v.st : st;
    return A.failed(v.run).filter(c => (!q || (c.seq + " " + c.id + " " + c.name + " " + c.error1 + " " + c.short + " " + c.module).toLowerCase().includes(q)) && (!v.sig || c.sig === v.sig) && stOk(c, st));
  }
  const isSel = (v, u) => v.sel.includes(u);
  // 一行：单条用例；同一原因的多条合成一行摘要（不再逐条列出，点“用例清单”看全部）
  function rowHtml(c, v, g) {
    const grouped = g && g.n > 1, cs = grouped ? g.cs : [c];
    const allSel = cs.every(x => isSel(v, x.uid)), uids = cs.map(x => x.uid).join(",");
    const rr = cs.filter(canPlan), rrBtn = rr.length && c.plan.b !== "no" ? '<button class="btn xs rr1' + (c.plan.b === "go" ? " pri" : "") + '" data-rr1="' + rr.map(x => x.uid).join(",") + '" title="把这' + (grouped ? " " + rr.length + " 条" : "条") + '发去重跑">⟳ 一键重跑' + (grouped && rr.length > 1 ? " " + rr.length + " 条" : "") + "</button>" : "";
    const idCell = grouped
      ? '<div class="gsum"><b>No.' + esc(A.seqRanges(g.cs.map(x => x.seq))) + "</b> 共 " + g.n + ' 条，均为同一原因</div><div class="gids hint">' + g.cs.slice(0, 3).map(x => esc(x.id)).join("、") + (g.n > 3 ? " 等" : "") + ' <a data-glist="' + uids + '">用例清单 ›</a></div>'
      : '<a data-open="' + c.uid + '" class="mono" title="' + esc(c.name || "") + '">' + esc(c.id) + "</a>" + A.tagChips(c);
    return '<tr class="' + (allSel ? "sel " : "") + (grouped ? "grep " : "") + (cs.some(x => x.queue) ? "q" : "") + '" data-grp="' + esc(c.grp || "") + '">' +
      '<td class="ck"><input type="checkbox" data-sel="' + uids + '"' + (allSel ? " checked" : "") + "></td>" +
      '<td class="nw">' + (grouped ? '<span class="gn">' + g.n + "</span>" : A.seqLabel(c)) + "</td>" +
      '<td class="idc">' + idCell + (v.run ? "" : '<div class="hint">' + esc(A.runName(c.run)) + "</div>") + "</td>" +
      '<td class="basis"><span class="short">' + esc(c.short || c.ruleName) + "</span>" + (grouped ? A.tagChips(c) : "") + checkCell(c) + "</td>" +
      '<td class="nw">' + A.levelTag(c) + "</td>" +
      '<td class="nw"><div class="rrc">' + planCell(cs) + rrBtn + "</div></td>" +
      '<td class="nw">' + reviewCell(cs) + "</td>" +
      '<td class="ops nw"><a data-open="' + c.uid + '"' + (grouped ? ' title="代表用例 No.' + c.seq + '"' : "") + ">证据" + (c.shots.length ? '<i class="pic">图</i>' : "") + '</a><a data-quick="' + uids + '">改分类</a></td></tr>';
  }
  // 一组的用例清单：编号、用例ID，点 ID 看证据
  function groupList(uids) {
    const cs = uids.map(u => S.byUid[u]).filter(Boolean).sort((a, b) => a.seq - b.seq);
    if (!cs.length) return;
    A.dialog("同一原因 · " + cs.length + " 条", '<p class="hint" style="margin-top:0">' + A.catTag(cs[0].final) + " " + esc(cs[0].short || "") + " · No." + esc(A.seqRanges(cs.map(c => c.seq))) + "</p>" +
      '<div class="tbl-wrap" style="max-height:52vh"><table class="tbl mini"><thead><tr><th>编号</th><th>用例ID</th><th>复核</th></tr></thead><tbody>' +
      cs.map(c => '<tr><td>' + A.seqLabel(c) + '</td><td><a class="mono" data-gl-open="' + c.uid + '">' + esc(c.id) + "</a>" + A.tagChips(c) + "</td><td>" + (c.reviewed ? A.reviewMark(c) : '<span class="hint">—</span>') + "</td></tr>").join("") + "</tbody></table></div>",
      [{ t: "复制用例ID", fn: () => { A.copy(cs.map(c => c.id).join("\n")); return false; } }, { t: "关闭", pri: true }]);
    $$("[data-gl-open]").forEach(a => a.onclick = () => { A.closeDialog(); openCase(a.dataset.glOpen); });
  }
  function mainPage(root, v) {
    if (!S.runs.length) return A.noData(root);
    v.sel = (v.sel || []).filter(u => S.byUid[u]); v.gopen = v.gopen || [];
    if (v.st === undefined) v.st = "";
    if (v.run === undefined || (v.run && !S.runs.find(r => r.id === v.run))) v.run = A.lastRun();
    const all = A.failed(v.run), list = filterCases(v);
    const byCat = {}; list.forEach(c => (byCat[c.final] = byCat[c.final] || []).push(c));
    const cats = A.CAT_ORDER.filter(k => byCat[k]);
    // 每次进入这个页面，分类默认折叠（点分类行展开）；带着筛选（例如只看待你看的）进来时全部展开
    if (!v.open) v.open = v.st ? cats.slice() : [];
    // 从工作台 / 证据抽屉跳过来：展开那一类，高亮那一组（不筛掉其他分类）
    const hl = v.hl; v.hl = "";
    if (hl) { const h = list.find(c => c.grp === hl); if (h && !v.open.includes(h.final)) v.open = v.open.concat(h.final); }
    const nq = all.filter(c => c.queue).length, nAuto = all.filter(c => stOk(c, "auto")).length, nRev = all.filter(c => c.reviewed).length;
    const gAll = A.groups(all);
    let html = '<div class="card"><div class="form"><label class="fi"><span>批次</span>' + A.runSelect("fRun", v.run, true) + "</label>" +
      '<label class="fi"><span>查看</span><select class="sel" id="fSt">' + ST.map(([k, n]) => '<option value="' + k + '"' + (v.st === k ? " selected" : "") + ">" + n + "（" + filterCases(v, k).length + "）</option>").join("") + "</select></label>" +
      '<label class="fi"><span>搜索</span><input class="inp" id="fQ" placeholder="编号 / 用例ID / 报错关键字" value="' + esc(v.q || "") + '"></label>' +
      '<span class="sp"></span><button class="btn sm" id="bAI" title="把待你看的用例的证据整理成一段文字，给 AI 或同事看">复制复核材料</button><a class="btn sm" href="/api/export/cases.csv' + (v.run ? "?run=" + v.run : "") + '" download>导出 CSV</a>' + (v.run && !A.SNAP ? '<a class="btn sm" href="/api/report.html?run=' + v.run + '" download title="一个 HTML 文件：就是这个页面，数据和截图都在里面，可以转发">下载分析报告</a>' : "") + "</div>" +
      '<div class="tsum"><span>失败 <b>' + all.length + "</b> 条，归为 <b>" + gAll.length + '</b> 个原因</span><span class="tsum-bar" title="助手已确认 ' + nAuto + " · 已复核 " + nRev + " · 待你看 " + nq + '"><i class="a" style="width:' + (all.length ? nAuto * 100 / all.length : 0) + '%"></i><i class="q" style="width:' + (all.length ? nq * 100 / all.length : 0) + '%"></i></span>' +
      '<span><i class="lg a"></i>助手已确认 <b>' + nAuto + '</b></span><span><i class="lg q"></i>待你看 <b class="o">' + nq + "</b></span><span>已复核 <b>" + nRev + "</b></span>" +
      (nq ? '<a id="fGoQ">只看待你看的 ›</a>' : '<span class="ok">✓ 都看过了</span>') + "</div>" +
      (v.sig ? '<div class="hint" style="margin-top:6px">只看同一原因：' + esc(list[0] ? list[0].short : "") + ' <a id="fSigX">显示全部</a></div>' : "") + "</div>";
    html += '<div class="card">' + (v.sel.length ? '<div class="selbar"><b>已选 ' + v.sel.length + ' 条</b><button class="btn sm pri" id="bRev">确认分类</button><button class="btn sm" id="bBatch">改分类</button><select class="sel xs" id="bPlan"><option value="">重跑安排…</option>' + ["go", "fix", "no", "other"].map(k => '<option value="' + k + '">' + M.PLAN[k] + "</option>").join("") + '<option value="-">恢复助手建议</option></select><button class="btn sm" id="bRerun">加入重跑名单</button><button class="btn sm" id="bClr">清空选择</button></div>' : "") +
      '<div class="card-h"><b>按分类查看</b><span class="hint">同一原因的用例合成一行；点“用例清单”看全部用例ID，“一键重跑”整组发去重跑</span><span class="sp"></span><a id="fAll">' + (cats.length && cats.every(k => v.open.includes(k)) ? "全部收起" : "全部展开") + "</a></div>";
    if (!list.length) html += A.emptyBlock(v.st === "queue" ? "没有要你看的用例了 ✓" : "没有符合条件的用例");
    else {
      html += '<div class="tbl-wrap"><table class="tbl cat"><thead><tr><th style="width:24px"></th><th>分类</th><th>用例</th><th>原因</th><th>待你看</th><th>已复核</th><th>建议立即重跑</th><th>处理方</th><th>下一步</th></tr></thead><tbody>';
      cats.forEach(k => {
        const cs = byCat[k], open = v.open.includes(k), gs = A.groups(cs);
        const q = cs.filter(c => c.queue).length, rv = cs.filter(c => c.reviewed).length, go = cs.filter(c => c.plan.b === "go").length;
        html += '<tr class="crow' + (open ? " open" : "") + '" data-cat="' + k + '" style="--c:' + A.cat(k).color + '"><td class="fold">' + (open ? "▾" : "▸") + "</td><td>" + A.catTag(k) + '<span class="hint mono"> ' + esc(k) + "</span></td><td><b>" + cs.length + "</b></td><td>" + gs.length + "</td><td>" + (q ? '<span class="num o">' + q + "</span>" : '<span class="ok">✓</span>') + "</td><td>" + (rv ? rv + "/" + cs.length : "-") + "</td><td>" + (go ? '<span class="num b">' + go + "</span>" : "-") + "</td><td>" + esc(A.cat(k).owner) + '</td><td class="hint">' + esc(A.todo(k)) + "</td></tr>";
        if (!open) return;
        html += '<tr class="cdet"><td colspan="9"><div class="cbox" style="--c:' + A.cat(k).color + '"><div class="cbar"><a data-gsel="' + k + '">全选本类</a><a data-grev="' + k + '">整类确认</a><a data-gedit="' + k + '">整类改分类</a><a data-gcopy="' + k + '">复制用例ID</a></div>' +
          '<table class="tbl inner"><thead><tr><th class="ck"></th><th>编号</th><th>用例ID</th><th>判定依据</th><th>判定</th><th>重跑</th><th>复核</th><th>操作</th></tr></thead><tbody>' +
          gs.map(g => rowHtml(g.rep, v, g)).join("") +
          "</tbody></table></div></td></tr>";
      });
      html += "</tbody></table></div>";
    }
    root.innerHTML = html + "</div>";
    if (hl) { const tr = $$("tr[data-grp]", root).find(t => t.dataset.grp === hl); if (tr) { tr.classList.add("flash"); setTimeout(() => tr.scrollIntoView({ block: "center", behavior: "smooth" }), 60); } }

    const apply = () => { v.run = $("#fRun").value; v.q = $("#fQ").value.trim(); v.st = $("#fSt").value; if (v.st) v.open = A.CAT_ORDER.slice(); A.render(); };
    $("#fRun").onchange = apply; $("#fQ").onchange = apply; $("#fSt").onchange = apply;
    if ($("#fGoQ")) $("#fGoQ").onclick = () => { v.st = "queue"; v.open = A.CAT_ORDER.slice(); A.render(); };
    if ($("#fSigX")) $("#fSigX").onclick = () => { v.sig = ""; A.render(); };
    if ($("#fAll")) $("#fAll").onclick = () => { v.open = cats.every(k => v.open.includes(k)) ? [] : cats.slice(); A.render(); };
    $$("tr.crow", root).forEach(tr => tr.onclick = () => { const k = tr.dataset.cat; v.open = v.open.includes(k) ? v.open.filter(x => x !== k) : v.open.concat(k); A.render(); });
    $$("[data-glist]", root).forEach(a => a.onclick = () => groupList(a.dataset.glist.split(",")));
    $$("[data-rr1]", root).forEach(b => b.onclick = () => A.rerunNow(b.dataset.rr1.split(",").map(u => S.byUid[u])));
    const ofCat = k => byCat[k] || [];
    const uidsOf = s => s.split(",").filter(Boolean);
    $$("[data-gsel]", root).forEach(a => a.onclick = () => { const ids = ofCat(a.dataset.gsel).map(c => c.uid); const on = ids.every(u => v.sel.includes(u)); v.sel = on ? v.sel.filter(u => !ids.includes(u)) : Array.from(new Set(v.sel.concat(ids))); A.render(); });
    $$("[data-grev]", root).forEach(a => a.onclick = () => { const ids = ofCat(a.dataset.grev).filter(c => !c.reviewed).map(c => c.uid); if (!ids.length) return A.toast("这一类都已确认"); review(ids, true); });
    $$("[data-gedit]", root).forEach(a => a.onclick = () => batchDialog(ofCat(a.dataset.gedit).map(c => c.uid)));
    $$("[data-gcopy]", root).forEach(a => a.onclick = () => A.copy(Array.from(new Set(ofCat(a.dataset.gcopy).map(c => c.id))).join("\n")));
    $$("[data-sel]", root).forEach(cb => cb.onchange = () => { const us = uidsOf(cb.dataset.sel); v.sel = cb.checked ? Array.from(new Set(v.sel.concat(us))) : v.sel.filter(x => !us.includes(x)); A.render(); });
    $$("[data-open]", root).forEach(a => a.onclick = () => openCase(a.dataset.open));
    $$("[data-quick]", root).forEach(a => a.onclick = () => batchDialog(uidsOf(a.dataset.quick)));
    $$("[data-rv]", root).forEach(b => b.onclick = () => review(uidsOf(b.dataset.rv), true));
    $$("[data-ps]", root).forEach(s => s.onchange = () => setPlan(uidsOf(s.dataset.ps), s.value));
    $$("[data-dc]", root).forEach(s => { s.onclick = e => e.stopPropagation(); s.onchange = () => setCheck(s.dataset.dc, s.value); });
    if (v.sel.length) {
      $("#bRev").onclick = () => review(v.sel.filter(u => !S.byUid[u].reviewed), true);
      $("#bBatch").onclick = () => batchDialog(v.sel, () => { v.sel = []; });
      $("#bPlan").onchange = e => { const b = e.target.value; if (b) setPlan(v.sel, b === "-" ? "" : b); };
      $("#bRerun").onclick = () => addToRerun(v.sel.map(u => S.byUid[u]));
      $("#bClr").onclick = () => { v.sel = []; A.render(); };
    }
    $("#bAI").onclick = () => material(v.sel.length ? v.sel.map(u => S.byUid[u]) : all.filter(c => c.queue));
  }
  async function material(pick) {
    if (!pick.length) { A.toast("没有待你看的用例；也可以先勾选用例", true); return; }
    const gs = A.groups(pick), ds = await Promise.all(gs.map(g => A.detail(g.rep.uid)));
    A.showText("复核材料（" + pick.length + " 条，" + gs.length + " 个原因）", gs.map((g, i) => {
      const c = g.rep, a = c.auto, d = ds[i] || {};
      let log = d.log || c.error1 || ""; if (log.length > 1500) log = log.slice(0, 1500) + "\n…（已截断）";
      return "【" + (i + 1) + "】" + A.cat(c.final).name + "（" + (M.LEVELS[c.level] || "") + "）· " + c.short + "\n用例：" + (g.n > 1 ? "No." + A.seqRanges(g.cs.map(x => x.seq)) + "（共 " + g.n + " 条，代表 No." + c.seq + " " + c.id + "）" : "No." + c.seq + " " + c.id) +
        "\n依据：" + a.brief + (a.need.length ? "\n还需确认：" + a.need.join("；") : "") + (d.ocrText ? "\n截图文字：" + d.ocrText.replace(/\s+/g, " ").slice(0, 400) : "") + "\n日志：\n" + log.split("\n").map(l => "  " + l).join("\n");
    }).join("\n\n----------\n\n"));
  }
  async function setCheck(uid, val) {
    const c = S.byUid[uid], before = c.final, kind = c.auto.checkKind, sig = c.sig;
    if (!(await A.act("/api/case", { uids: [uid], set: { dataCheck: val || null } }))) return;
    const n = S.byUid[uid];
    const same = S.cases.filter(x => x.uid !== uid && x.failed && !x.override && x.auto.checkKind === kind && x.sig === sig && x.dataCheck !== n.dataCheck);
    if (val && same.length) A.dialog("同一原因的其他用例", "已保存（" + esc(A.cat(before).name) + " → " + esc(A.cat(n.final).name) + "）。还有 " + same.length + " 条是同一原因：" + same.map(x => "No." + x.seq).join("、") + "。用的是同一组数据时可以沿用。",
      [{ t: "不用" }, { t: "沿用到这 " + same.length + " 条", pri: true, fn: () => A.act("/api/case", { uids: same.map(x => x.uid), set: { dataCheck: val, dataNote: (n.dataNote || "") + "（沿用 No." + n.seq + " 的核查）" } }, "已沿用") }]);
    else A.toast("已保存：" + A.cat(before).name + (before !== n.final ? " → " + A.cat(n.final).name : "，分类不变"));
  }
  function addToRerun(list) {
    const cs = list.filter(c => c && canPlan(c));
    if (!cs.length) return A.toast("选中的用例都已重跑过，或是重跑产生的第2次记录", true);
    const rv = S.view["triage:rerun"] = S.view["triage:rerun"] || {};
    if (rv.run !== cs[0].run) rv.sel = [];
    rv.run = cs[0].run; rv.sel = Array.from(new Set((rv.sel || []).concat(cs.filter(c => c.run === cs[0].run).map(c => c.uid)))); rv.flt = "";
    A.go("rerun"); A.toast("已加入重跑名单");
  }
  A.addToRerun = addToRerun;

  function batchDialog(uids, after) {
    const cs = uids.map(u => S.byUid[u]).filter(Boolean);
    if (!cs.length) return;
    const one = cs.length === 1 ? cs[0] : null;
    const open = () => { A.dialog(one ? "确认 / 改分类：No." + one.seq + " " + one.id : "批量改分类（" + cs.length + " 条）",
      (one ? '<p class="hint" style="margin-top:0">现在：' + esc(A.cat(one.final).name) + "（" + esc(M.LEVELS[one.level] || "") + " · " + esc(one.short) + "）</p>" : '<p class="hint" style="margin-top:0">No.' + A.seqRanges(cs.map(c => c.seq)) + "</p>") +
      '<div style="display:grid;gap:8px"><label><div style="margin-bottom:4px">分类</div><select class="sel" id="bdCat" style="width:100%">' + A.catOptions(one ? (one.override ? one.override.cat : one.final) : "", "请选择") + "</select></label>" +
      '<div class="hint" id="bdCrit"></div>' +
      '<label><div style="margin-bottom:4px">原因 <span class="red">*</span></div><textarea class="ta" id="bdReason" rows="3" placeholder="看到的证据，例如：截图中有 Warning: Assignment Policy 弹窗挡住了 Save">' + esc(one && one.override ? one.override.reason : "") + "</textarea></label>" +
      '<p class="hint" style="margin:0">改的分类和助手判断不同时，会自动存成纠错样本，并记住这个报错：以后同样的报错直接按你的判断。</p></div>',
      [{ t: "取消" }].concat(cs.some(c => c.override) ? [{ t: "恢复助手判断", fn: () => A.act("/api/case", { uids, set: { override: null }, by: A.who() }, "已恢复").then(() => after && after()) }] : [])
        .concat(one && !one.reviewed && !one.override ? [{ t: "分类没错，确认", fn: () => review([one.uid], true) }] : [])
        .concat([{ t: "保存", pri: true, fn: async () => {
          const cat = $("#bdCat").value, reason = $("#bdReason").value.trim();
          if (!cat || !reason) { A.toast("请选择分类并填写原因", true); return false; }
          if (!(await A.act("/api/case", { uids, set: { override: { cat, reason } }, by: A.who() }, "已保存（" + A.who() + "）"))) return false;
          if (after) after();
        } }]));
      const sel = $("#bdCat");
      const show = () => { const k = M.CATS[sel.value]; $("#bdCrit").innerHTML = k ? "<b>" + esc(k.name) + "：</b>" + esc(k.criteria || "") + (k.evidence ? "<br>常见证据：" + esc(k.evidence) : "") : ""; };
      sel.onchange = show; show();
    };
    ensureWho(open);
  }
  A.batchDialog = batchDialog;

  function corrDialog(c) {
    const cat = c.override ? c.override.cat : c.final;
    A.dialog("加入纠错样本：No." + c.seq + " " + c.id, '<p class="hint" style="margin-top:0">保存这条用例的日志和截图记录。以后每次改规则，都检查它还能不能判对。</p>' +
      '<div style="display:grid;gap:8px"><label><div style="margin-bottom:4px">正确分类</div><select class="sel" id="ccCat" style="width:100%">' + A.catOptions(cat) + "</select></label>" +
      (!c.override ? '<label style="display:flex;gap:6px;align-items:center"><input type="checkbox" id="ccRule">还要命中同一条规则（' + esc(c.ruleName) + "）</label>" : "") +
      '<label><div style="margin-bottom:4px">为什么是这个分类 <span class="red">*</span></div><textarea class="ta" id="ccWhy" rows="3">' + esc(c.override ? c.override.reason : "") + "</textarea></label></div>",
      [{ t: "取消" }, { t: "保存", pri: true, fn: () => {
        const why = $("#ccWhy").value.trim(); if (!why) { A.toast("请写明原因", true); return false; }
        return A.act("/api/corrections/add", { uid: c.uid, category: $("#ccCat").value, keepRule: $("#ccRule") && $("#ccRule").checked, reason: why, by: A.who() },
          r => "已保存为 " + r.id + (r.test.ok ? "，规则能判对" : "，规则现在判为 " + A.cat(r.test.got.category).name + "，可以在“配置 → 纠错样本”一键采纳候选规则"));
      } }]);
  }

  /* ---------- 证据抽屉：① 完整日志 ② 截图 ③ 基本信息 ---------- */
  async function addImgs(uid, files) {
    const c = S.byUid[uid], n = c.shots.length, items = [];
    for (let i = 0; i < files.length; i++) items.push({ name: files[i].name && files[i].name !== "image.png" ? files[i].name : c.id + "_" + (n + i + 1) + ".png", data: await A.fileData(files[i]) });
    return A.act("/api/shots/add", { uid, items }, "已添加到 No." + c.seq + " " + c.id);
  }
  A.addImgs = addImgs;
  let pasteUid = null;
  document.addEventListener("paste", e => {
    if (!pasteUid || !A.drawerOpen() || $("#dlg").classList.contains("open")) return;
    if (e.target && /^(TEXTAREA|INPUT)$/.test(e.target.tagName)) return;
    const files = Array.from((e.clipboardData || {}).items || []).filter(i => i.type.indexOf("image") === 0).map(i => i.getAsFile());
    if (!files.length) return;
    e.preventDefault(); A.addImgs(pasteUid, files);
  });
  const shotsHtml = (list, del, which) => list.map((s, i) => '<div class="shot"><img src="' + s.src + '" alt="" data-big="' + s.src + '" title="' + esc(s.name) + '"><div class="hint">' + esc(s.name) + (del ? ' <a data-delshot="' + i + '" class="red">删除</a>' : "") + ' <a href="' + s.src + '" download="' + esc(s.name) + '">下载</a>' +
    ' <a data-base="' + i + '" data-which="' + which + '" title="以后这个用例失败时，拿这张和失败截图对比">设为正常截图</a></div></div>').join("");
  const pct = (a, b) => (100 * a / b).toFixed(2) + "%";
  // 自动看图：失败截图（标出弹窗和变化的地方）+ 正常截图
  function seenHtml(c, s) {
    if (!s) return "";
    const d = s.dialog, b = s.base || {}, shot = c.shots[s.shot] || c.shots[c.shots.length - 1];
    const dShot = d ? c.shots[d.shot] || shot : null;
    const box = d && dShot === shot ? '<i class="see-box" style="left:' + pct(d.box[0], d.W) + ";top:" + pct(d.box[1], d.H) + ";width:" + pct(d.box[2], d.W) + ";height:" + pct(d.box[3], d.H) + '"></i>' : "";
    const cells = (b.cells || []).map(([x, y]) => '<i class="see-cell" style="left:' + pct(x, b.gw) + ";top:" + pct(y, b.gh) + ";width:" + pct(1, b.gw) + ";height:" + pct(1, b.gh) + '"></i>').join("");
    const fig = (src, inner, cap) => '<figure class="see-f"><div class="see-img"><img src="' + src + '" data-big="' + src + '" alt="">' + inner + "</div><figcaption>" + cap + "</figcaption></figure>";
    return '<div class="verdict info"><b>自动看图：</b>' + esc(s.summary) + (d && dShot !== shot ? '<span class="hint">（弹窗在第 ' + (d.shot + 1) + " 张截图上）</span>" : "") + "</div>" +
      (shot && (box || cells || b.src) ? '<div class="see2">' + fig(shot.src, box + cells, "失败截图" + (box ? "（红框：找到的弹窗）" : "") + (cells ? "（红色：和正常时不一样的地方）" : "")) +
        (b.src ? fig(b.src, "", esc(b.from || "正常") + "截图" + (b.sim != null ? " · 相似度 " + Math.round(b.sim * 100) + "%" : "") + (c.baseline ? ' · <a id="dBaseX">取消人工指定</a>' : "")) : "") + "</div>" : "");
  }
  function logBox(c, d) {
    if (!d) return '<div class="logbox loading">正在读取日志…</div>';
    const ev = d.ev || [], hits = d.hits || [];
    const sys = ev.find(e => e.kind === "sys"), page = ev.find(e => e.kind === "page");
    let h = "";
    if (sys || page) h += '<div class="lb-sys"><b>' + esc((sys || page).label) + "</b>" + A.highlight((sys || page).text, hits) + "</div>";
    h += A.highlight(d.log || "（没有日志）", hits);
    return '<pre class="logbox">' + h + "</pre>";
  }
  function openCase(uid) {
    const c = S.byUid[uid]; if (!c) { A.closeDrawer(); return; }
    pasteUid = uid;
    const a = c.auto;
    const sameN = S.cases.filter(x => x.failed && x.grp === c.grp && x.run === c.run).length;
    const kind = a.checkKind && !c.override && M.CHECK_KINDS[a.checkKind];
    const body = d => {
      const o = c.obs || {};
      let b = '<div class="sec"><h5><span class="sn">1</span>日志 <span class="hint n">完整日志在一个框里，命中的关键字已标出</span><span class="sp"></span><a id="dCopyLog">复制</a></h5>' + logBox(c, d) + "</div>";
      b += '<div class="sec"><h5><span class="sn">2</span>截图' + (c.shots2.length ? "（第 1 次）" : "") + '<span class="hint n">可以 Ctrl+V 粘贴补图</span></h5><div class="shots">' + shotsHtml(c.shots, !A.SNAP, "shots") +
        (A.SNAP ? "" : '<label class="shot add"><input type="file" accept="image/*" multiple id="dShotF" hidden><span>＋ 选择图片<br><small>或 Ctrl+V</small></span></label>') + "</div>" +
        (!c.shots.length && c.screenshot ? '<p class="hint">报告里的截图路径：' + esc(c.screenshot) + "</p>" : "") +
        (c.shots2.length ? '<h5 style="margin-top:8px">截图（第 2 次）</h5><div class="shots">' + shotsHtml(c.shots2, false, "shots2") + "</div>" : "") +
        (o.by && o.by !== "自动" ? '<div class="verdict info"><b>' + (o.by === "AI" ? "AI 看图" : "人工看图") + "：</b>" + esc(M.OBS_KINDS[o.kind] || "") + (o.text ? "；原文“" + esc(o.text) + "”" : "") + "</div>" : "") +
        (c.ai && c.ai.quote ? '<div class="verdict info"><b>AI 引用的原文：</b>“' + esc(c.ai.quote) + "”" + (c.level === "ai" ? '<span class="tag green xs">和截图 / 日志对得上</span>' : "") + "</div>" : "") +
        (d ? seenHtml(c, d.seen) + (d.ocrText ? '<details class="ev"><summary class="eh">截图上识别到的文字</summary><pre>' + A.highlight(d.ocrText, d.hits) + "</pre></details>" : "") : "") + "</div>";
      b += '<div class="sec"><h5><span class="sn">3</span>基本信息</h5><dl class="kv">' +
        "<dt>分类</dt><dd>" + A.catTag(c.final) + " " + A.levelTag(c) + " " + A.reviewMark(c) + (c.override ? '<div class="hint">人工改判（' + esc(c.override.by || "") + " " + esc(c.override.at || "") + "）：" + esc(c.override.reason) + "；助手原本判为 " + esc(A.cat(a.cat).name) + "</div>" : "") + "</dd>" +
        "<dt>判定依据</dt><dd><b>" + esc(c.short) + '</b><div class="why">' + esc(a.brief) + "</div>" + (a.why.length ? '<details><summary class="hint">详细推理（' + a.why.length + "）</summary><ul>" + a.why.map(w => "<li>" + esc(w) + "</li>").join("") + "</ul></details>" : "") + "</dd>" +
        (a.need.length ? "<dt>下一步</dt><dd>" + a.need.map(esc).join("<br>") + "</dd>" : "") +
        (kind ? '<dt>人工核查</dt><dd><div class="hint">' + esc(kind.what) + '</div><div class="kvrow"><select class="sel xs" id="dData"><option value="">未核查</option>' + Object.entries(kind.options).map(([k, op]) => '<option value="' + k + '"' + (c.dataCheck === k ? " selected" : "") + ">" + esc(op[0]) + " → " + esc(A.cat(op[1]).name) + "</option>").join("") + '</select><input class="inp xs" id="dNote" placeholder="查了什么、谁查的" value="' + esc(c.dataNote || "") + '"><button class="btn xs" id="dSave">保存</button></div></dd>' : "") +
        "<dt>重跑安排</dt><dd>" + planCell([c]) + '<div class="hint">' + esc(c.plan.why) + "</div></dd>" +
        (!c.parent ? '<dt>重跑结果</dt><dd><select class="sel xs" id="dRerun"><option value="">未重跑</option><option value="pass"' + (c.rerun === "pass" ? " selected" : "") + '>重跑通过</option><option value="fail"' + (c.rerun === "fail" ? " selected" : "") + ">重跑仍失败（同一问题）</option></select></dd>" : "") +
        "<dt>同一原因</dt><dd>" + (sameN > 1 ? '<a id="dSig">共 ' + sameN + " 条（No." + A.seqRanges(S.cases.filter(x => x.failed && x.grp === c.grp && x.run === c.run).map(x => x.seq)) + "）</a>" : "只有这一条") + "</dd>" +
        ((c.tags || []).length ? "<dt>跨批次</dt><dd>" + A.tagChips(c) + (d && d.histRuns && d.histRuns.length > 1 ? '<span class="hist">' + d.histRuns.map(h => '<i class="' + h.r + '" title="' + esc(A.runName(h.run)) + '"></i>').join("") + "</span>" : "") + "</dd>" : "") +
        (c.histUsed && d && d.histKey ? '<dt>历史记忆</dt><dd>按以前人工确认的结论套用 <a id="dForget" class="red">不再套用</a></dd>' : "") +
        "<dt>批次</dt><dd>" + esc(A.runName(c.run)) + (c.system ? " · " + esc(c.system) : "") + "</dd><dt>用例名称</dt><dd>" + esc(c.name || "-") + "</dd><dt>执行结果</dt><dd>" + esc(c.result) + (c.parent ? '（重跑第2次，<a id="dPar">看第一次</a>）' : "") + "</dd>" +
        (c.module ? "<dt>模块</dt><dd>" + esc(c.module) + "</dd>" : "") + (c.device ? "<dt>设备</dt><dd>" + esc(c.device) + "</dd>" : "") + (c.start ? "<dt>开始时间</dt><dd>" + esc(c.start) + "</dd>" : "") +
        '<dt>判断规则</dt><dd class="hint">' + esc(c.ruleName) + ' <span class="mono">' + esc(a.rule) + "</span></dd></dl></div>";
      return b;
    };
    const foot = A.SNAP ? "" : '<button class="btn" id="dCorr">加入纠错</button><span class="sp"></span>' + (c.reviewed ? '<button class="btn" id="dUnrev">取消确认</button>' : '<button class="btn pri" id="dRev">确认分类</button>') + '<button class="btn' + (c.reviewed ? " pri" : "") + '" id="dOver">改分类</button>';
    const title = A.seqLabel(c) + ' <span class="mono">' + esc(c.id) + "</span> " + A.catTag(c.final) + A.levelTag(c);
    const paint = d => {
      A.drawer(title, body(d), foot, () => openCase(uid));
      bind(d);
    };
    const bind = d => {
      const save = (set, msg) => { const before = c.final; return A.act("/api/case", { uids: [uid], set, by: A.who() }, () => { const n = S.byUid[uid]; return msg + (n ? (before !== n.final ? "：" + A.cat(before).name + " → " + A.cat(n.final).name : "：分类不变") : ""); }); };
      if ($("#dSig")) $("#dSig").onclick = () => { A.closeDrawer(); A.go("triage", { sub: "main", sig: "", q: "", st: "", run: c.run, hl: c.grp }); };
      if ($("#dPar")) $("#dPar").onclick = () => openCase(c.parent);
      if ($("#dCopyLog")) $("#dCopyLog").onclick = () => A.copy((d && d.log) || "");
      if ($("#dCorr")) $("#dCorr").onclick = () => corrDialog(c);
      if ($("#dRev")) $("#dRev").onclick = () => review([uid], true);
      if ($("#dUnrev")) $("#dUnrev").onclick = () => review([uid], false);
      if ($("#dOver")) $("#dOver").onclick = () => batchDialog([uid]);
      if ($("#dShotF")) $("#dShotF").onchange = e => A.addImgs(uid, Array.from(e.target.files));
      if ($("#dForget")) $("#dForget").onclick = () => A.act("/api/history/forget", { key: d.histKey }, "已删除这条历史记忆，按规则重新判断");
      $$("#drwB [data-delshot]").forEach(x => x.onclick = () => A.act("/api/shots/del", { uid, idx: +x.dataset.delshot }, "已删除"));
      $$("#drwB [data-base]").forEach(x => x.onclick = () => A.act("/api/baseline", { uid, which: x.dataset.which, idx: +x.dataset.base }, "已设为 " + c.id + " 的正常截图，失败截图会拿它对比"));
      if ($("#dBaseX")) $("#dBaseX").onclick = () => A.act("/api/baseline", { uid, clear: true }, "已取消，改用这个用例通过时的截图对比");
      $$("#drwB [data-big]").forEach(img => img.onclick = () => { A.dialog("截图", '<img src="' + img.dataset.big + '" style="max-width:100%">', [{ t: "关闭" }]); $("#dlg").style.width = "90vw"; });
      $$("#drwB [data-ps]").forEach(s => s.onchange = () => setPlan([uid], s.value));
      if ($("#dSave")) $("#dSave").onclick = () => save({ dataCheck: $("#dData").value || null, dataNote: $("#dNote").value.trim() }, "核查结果已保存");
      if ($("#dRerun")) $("#dRerun").onchange = e => setRerun(c, e.target.value);
    };
    paint(lastD[uid] || null);
    A.detail(uid).then(d => { lastD[uid] = d; if (pasteUid === uid && A.drawerOpen()) paint(d); });
  }
  const lastD = {};
  A.openCase = openCase;
  // 手工填重跑结果；可以一次填一组（同一原因的用例）
  function setRerun(cs, val) {
    cs = [].concat(cs).filter(Boolean);
    if (!cs.length) return;
    const one = cs.length === 1 ? cs[0] : null;
    const set = val ? { rerun: val, rerunNote: "手工填写 " + A.now(), rerunReq: null, r2: (one && one.r2) || { same: val === "fail" ? true : null } } : { rerun: null, rerunNote: null, r2: null };
    return A.act("/api/case", { uids: cs.map(c => c.uid), set }, cs.length > 1 ? "已保存 " + cs.length + " 条" : "已保存");
  }
  A.setRerun = setRerun;
  A.groupList = groupList;
  A.triageMain = mainPage;
})();
