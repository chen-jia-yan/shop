/* ta-assets 3.4.1 */
/* 页面：配置 → 判断依据（判断依据 / 新增依据 / 纠错样本 / 修改记录 四块，用按钮切换）、Jira 与接口。
   保存在 skill 的 config/ 里，团队共用。 */
(function () {
  const A = APP, S = A.S, M = A.M, esc = A.esc, $ = A.$, $$ = A.$$;
  const lines = s => s.split("\n").map(x => x.trim()).filter(Boolean);
  const RO = () => !!A.SNAP && !A.SNAP.demo;   // 分析报告只能查看（演示预览除外）
  // 改依据后的结果：多少用例分类变了、纠错样本是否都判对
  const afterMsg = r => r.msg || ("已保存：" + r.changed + " 条用例分类有变化；纠错样本 " + r.corrections.filter(x => x.ok).length + "/" + r.corrections.length + " 条判对");
  const V = () => S.view["config:rules"] || (S.view["config:rules"] = {});
  const showTab = t => { V().tab = t; A.render(); };
  const badAfter = r => { if (r && r.corrections && r.corrections.some(x => !x.ok)) setTimeout(() => showTab("corr"), 50); return r; };
  function whoDialog(title, body, fn) {
    A.dialog(title, (body || "") + '<div style="display:grid;gap:8px;margin-top:6px"><label class="fi"><span>修改人</span><input class="inp" id="wBy" value="' + esc(A.who()) + '"></label><label><div style="margin-bottom:4px">修改说明（为什么改）</div><input class="inp" id="wNote" style="width:100%" placeholder="例如：LAS 新增锁单提示 “Policy is being edited”"></label></div>',
      [{ t: "取消" }, { t: "保存", pri: true, fn: async () => {
        const by = $("#wBy").value.trim(); if (!by) { A.toast("请填写修改人", true); return false; }
        if (by !== A.who()) await A.api("/api/settings", { key: "reviewer", value: by }).catch(() => {});
        return !!badAfter(await fn(by, $("#wNote").value.trim()));
      } }]);
  }
  const catName = k => A.cat(k).name;
  const lvTag = st => st === "c" || st === "confirm" || st === "confirmed" ? '<span class="bz-lv c">直接确认</span>' : st === "k" ? '<span class="bz-lv k">核查后确定</span>' : '<span class="bz-lv s">需人确认</span>';

  /* ============================== 内置依据（按判断顺序，先满足的先生效） ============================== */
  // [名称, 条件 [[规则项, 说明, num?]] 或固定说明, 判为, 判定 c/s/k, 核对后可能变为, 规则编号, 一句话说明]
  const RULE_TABLE = [
    ["环境问题", "执行环境本身不可用，和被测功能无关", [
      ["浏览器、设备起不来", [["env_exceptions"]], "Environment", "c", "", ["ENV1"], "驱动、浏览器或设备无法启动"],
      ["连接、服务或桌面故障", [["env_patterns"]], "Environment", "c", "", ["ENV2", "ENV-DESK"], "网络、数据库、后台服务中断，或执行机桌面断开"],
      ["截图上显示环境不可用", "截图上读到上面这组文字（例如 Database … is currently unavailable）", "Environment", "c", "", ["SHOT-ENV"], "日志只写“没找到控件”时，以截图上的系统提示为准"],
      ["大面积相同报错", [["mass_min_cases", "至少几个用例", "num"], ["mass_ratio", "占失败数 %", "num"], ["mass_window_min", "时间窗口（分钟）", "num"]], "Environment", "s", "", ["ENV3"], "同一报错集中出现，多半是环境；如果是同一个产品问题，人工改为缺陷"],
    ]],
    ["系统提示", "被测系统弹出的提示、校验信息，以及截图上读到的原文", [
      ["数据被占用", [["lock_messages"]], "Data-Issue", "c", "被本批次前面的用例占用 → 脚本问题", ["DATA-LOCK", "CHK-LOCK1"], "保单、合同被别的会话占用"],
      ["缺少配置", [["config_messages"]], "Deployment", "s", "核查后可能是部署问题 / 疑似产品缺陷 / 脚本问题", ["SYS-CFG", "CHK-CFG"], "确认测试环境里这项配置是否应该存在"],
      ["被测程序崩溃", [["crash_messages"]], "PreventProdIncident", "s", "", ["SYS-CRASH"], "出现未处理异常对话框"],
      ["弹窗文字没读到", "脚本报 pop-up error，但没读到弹窗文字", "TBD", "s", "", ["SYS-EMPTY"], "看截图补上弹窗文字后重新判断"],
    ]],
    ["弹窗与业务报错", "流程中出现的弹窗、页面报错", [
      ["干扰弹窗", [["noise_popups"]], "Popup_Interference", "c", "", ["POP1", "POP2", "OBS-POPN"], "公告、会话过期这类和被测功能无关的弹窗"],
      ["不认识的对话框", [["alert_exceptions"]], "TBD", "s", "文字是干扰 → 弹窗干扰；是业务报错 → 按业务报错判断", ["POP1-未知"], "对话框文字不在任何清单里，要人判断"],
      ["业务报错", [["business_errors"]], "TBD", "k", "数据有问题 → 测试数据问题；数据正常 → 疑似产品缺陷", ["BIZ1", "BIZ2", "BIZ3"], "只凭文字分不清是数据还是系统，要核查数据"],
      ["点击被遮挡", [["intercept_exceptions"], ["overlay_keywords", "遮挡物特征"]], "Popup_Interference", "s", "", ["POP3", "POP3-弱"], "点击时被弹框或蒙层挡住"],
    ]],
    ["桌面端操作", "LAS 等 Windows 程序的控件操作（pywinauto）", [
      ["真实原因被盖住", [["masked_patterns"]], "TBD", "s", "看截图：有弹窗 → 按弹窗文字判断；页面正常 → 脚本问题", ["MASK1"], "报错是 'NoneType' 之类，真实原因要看截图"],
      ["匹配到多个控件", [["desk_ambiguous"]], "Automation_script", "c", "", ["DSK-AMB"], "脚本的定位条件太宽"],
      ["下拉框没有该选项", [["desk_option_missing"]], "Automation_script", "s", "按需求改名 → 需求变更；写错 → 脚本问题；本应存在 → 疑似缺陷", ["DSK-OPT", "CHK-OPT"], "要手工打开下拉框核对"],
      ["日期设置失败", [["desk_datetime"]], "Automation_script", "s", "日期值或格式不符 → 测试数据问题", ["DSK-DTP", "CHK-DTP"], "核对要设置的日期和格式"],
      ["控件是灰色的", [["desk_not_enabled"]], "TBD", "s", "", ["DSK-DIS"], "通常是前一步没做完，要看截图"],
      ["控件看不见", [["desk_not_visible"]], "Automation_script", "s", "", ["DSK-VIS"], "页面可能还没切换完，先重跑"],
      ["找不到窗口或控件", [["desk_not_found"]], "TBD", "s", "截图页面正常 → 脚本问题", ["DSK-NF"], "可能上一步没生效，也可能定位写错"],
      ["报错没写原因", "报错只说失败，没说为什么", "TBD", "s", "", ["GEN1"], "真实原因在前面的日志或截图里"],
    ]],
    ["网页脚本与结果核对", "网页自动化的脚本报错、结果断言", [
      ["定位写法错误", [["invalid_selector"]], "Automation_script", "c", "", ["SCR2"], "XPath / CSS 写错"],
      ["测试代码错误", [["code_errors"], ["test_code_paths", "测试代码路径"]], "Automation_script", "c", "错误不在测试代码里 → 需人确认", ["SCR3"], "NameError、KeyError 这类，出在测试代码里"],
      ["找不到元素或超时", [["locator_exceptions"]], "Automation_script", "s", "截图页面空白 → 疑似产品缺陷", ["SCR1"], "也可能是页面没加载出来，要看截图"],
      ["结果和预期不一致", [["assertion_exceptions"], ["expected_actual", "期望值 / 实际值格式"]], "PreventProdIncident", "s", "没有期望值和实际值 → 待判断；期望已过时 → 需求变更", ["AST1", "AST2"], "先对照需求，再定是不是缺陷"],
      ["以上都不符合", "没有任何依据命中，或没有报错信息", "TBD", "s", "", ["NONE"], "改分类后，助手会生成候选依据，在“纠错样本”里一键采纳"],
    ]],
    ["看截图后修正", "AI 或人工看过截图后，只修正还没确认的结论", [
      ["页面正常", "页面正常，要操作的控件在屏幕上", "Automation_script", "c", "", ["OBS-OK"], "环境没问题，是脚本没找到控件"],
      ["有弹窗挡住", "有弹窗挡在前面，没抄文字或文字不在清单", "Popup_Interference", "s", "文字不在任何清单 → 待判断", ["OBS-POP", "OBS-POPU"], "抄下弹窗文字后会按“系统提示”重新判断"],
      ["页面异常", "页面空白、报错页或一直在加载", "PreventProdIncident", "s", "", ["OBS-BLANK"], "先重跑，能重现再提缺陷"],
      ["停在别的窗口", "停在别的窗口或页面", "Automation_script", "s", "", ["OBS-OTHER"], "上一步没生效，先重跑"],
      ["控件灰色", "要操作的控件是灰色的", "Automation_script", "s", "", ["OBS-DIS"], "前一步没做完就去点了"],
      ["桌面不可用", "锁屏、黑屏或远程桌面断开", "Environment", "c", "", ["OBS-DESK"], "执行机当时没有可用桌面"],
      ["自动看图：找到弹窗", [["shot_buttons"]], "", "", "弹窗文字命中清单 → 直接确定；都不在 → 待判断", ["OBS-POPN", "OBS-POPU"], "不用 AI，按截图上按钮附近的文字找弹窗"],
      ["自动看图：锁屏 / 黑屏", [["shot_lock_marks"]], "Environment", "c", "", ["OBS-DESK"], "画面几乎全黑也算"],
      ["自动看图：页面没显示", [["shot_loading_marks"]], "Environment", "s", "重跑仍空白 → 疑似产品缺陷", ["SHOT-BLANK"], "白屏、纯色或一直在加载"],
      ["和正常截图一样", "和通过时的截图相似度 ≥ 95%，没有弹窗", "Automation_script", "s", "", ["SHOT-SAME"], "页面没问题，是脚本的问题"],
    ]],
  ];
  const AUX = [["框架和第三方库路径", "framework_paths", "定位出错位置时跳过这些文件"], ["失败后的处理函数", "handler_funcs", "截图、清理函数里的报错不当作原因"],
    ["业务已成功的文字", "success_marks", "出现这些文字说明业务已经做成功，失败发生在之后"], ["表示失败的执行结果", "fail_words", "导入时判断哪些用例算失败"]];
  const DEF = k => M.DEFAULT_RULES[k];
  const changed = k => JSON.stringify(S.rules[k]) !== JSON.stringify(DEF(k));
  const chip = (x, cls, q) => '<span class="kw' + (cls || "") + (q && x.toLowerCase().includes(q) ? " hit" : "") + '">' + (x.startsWith("re:") ? '<i title="模糊匹配">≈</i>' + esc(x.slice(3)) : esc(x)) + "</span>";
  // 关键字：默认只显示前几个，点“全部”展开
  function kwView(k, q, more) {
    const list = S.rules[k] || [], base = DEF(k) || [], added = list.filter(x => !base.includes(x));
    const show = more || q ? list : list.slice(0, 4);
    return show.map(x => chip(x, added.includes(x) ? " add" : "", q)).join("") + (!more && !q && list.length > 4 ? '<a class="kw-more" data-more="' + k + '">全部 ' + list.length + " 个</a>" : "") || '<span class="hint">（空）</span>';
  }
  function condView(cond, edit, q, more) {
    if (typeof cond === "string") return '<span class="bz-fix">' + esc(cond) + "</span>";
    if (cond[0][2] === "num") {
      if (edit) return '<div class="rt-nums">' + cond.map(([k, label]) => "<label>" + label + ' <input class="inp" type="number" data-r="' + k + '" id="r_' + k + '" value="' + S.rules[k] + '"></label>').join("") + "</div>";
      const n = k => '<b class="' + (changed(k) ? "rt-chg" : "") + '" title="默认 ' + DEF(k) + '">' + S.rules[k] + "</b>";
      return "同一报错 ≥ " + n("mass_min_cases") + " 个用例、占失败 ≥ " + n("mass_ratio") + "%，并在 " + n("mass_window_min") + " 分钟内或连续出现";
    }
    return cond.map(([k, label]) => '<div class="rt-kws">' + (cond.length > 1 ? '<span class="rt-sub">' + (label || "报错类型") + "</span>" : "") +
      (edit ? '<textarea class="ta" rows="' + Math.min(8, Math.max(2, (S.rules[k] || []).length + 1)) + '" data-r="' + k + '" id="r_' + k + '">' + esc((S.rules[k] || []).join("\n")) + "</textarea>" : kwView(k, q, more.includes(k))) + "</div>").join("");
  }
  const result = (cat, st, alt) => (cat ? A.catTag(cat) + lvTag(st) : '<span class="hint">按命中的文字定</span>') + (alt ? '<div class="bz-alt">' + esc(alt) + "</div>" : "");
  const hitsOf = () => {
    const h = { rule: {}, lex: {}, custom: {} };
    S.cases.forEach(c => { if (!c.failed || !c.auto || c.parent) return; const a = c.auto; h.rule[a.rule] = (h.rule[a.rule] || 0) + 1; if (a.lex) h.lex[a.lex] = (h.lex[a.lex] || 0) + 1; if (a.custom) h.custom[a.custom] = (h.custom[a.custom] || 0) + 1; });
    return h;
  };
  const hitCell = n => '<td class="bz-n">' + (n ? "<b>" + n + "</b>" : '<span class="hint">—</span>') + "</td>";
  // 团队新增的一条依据，用一句话说清楚
  const lexSentence = x => "出现 “" + esc(x.text.startsWith("re:") ? x.text.slice(3) : x.text) + "”" + (x.text.startsWith("re:") ? "（模糊匹配）" : "");
  const customSentence = u => { const w = u.when || {}; return [w.any && w.any.length ? "出现 " + w.any.map(x => "“" + esc(x) + "”").join(" 或 ") : "", w.all && w.all.length ? "同时出现 " + w.all.map(x => "“" + esc(x) + "”").join("、") : "", w.none && w.none.length ? "且没有 " + w.none.map(x => "“" + esc(x) + "”").join("、") : "", w.exceptions && w.exceptions.length ? "报错类型是 " + w.exceptions.map(esc).join(" / ") : ""].filter(Boolean).join("，") || "（没有条件）"; };

  function basisTab(body, v) {
    if (v.focus) v.edit = true;
    const q = v.edit ? "" : (v.q || "").trim().toLowerCase(), H = hitsOf(), more = v.more || (v.more = []);
    const match = (...xs) => !q || xs.some(x => String(x || "").toLowerCase().includes(q));
    const keysOf = cond => typeof cond === "string" ? [] : cond.map(x => x[0]);
    const kwMatch = cond => keysOf(cond).some(k => [].concat(S.rules[k] || []).some(x => String(x).toLowerCase().includes(q)));
    let html = "", shown = 0;
    // 一、团队新增（最先看）
    const teamLex = (S.teamLexicon || []).filter(x => !x.off), cu = (S.custom || []).filter(u => u.enabled !== false);
    const teamRows = cu.filter(u => match(u.name, customSentence(u), u.note, catName((u.then || {}).category))).map(u => { shown++; return "<tr><td><b>" + esc(u.name || u.id) + '</b><div class="hint">' + esc(u.note || "团队规则") + "</div></td><td>" + customSentence(u) + "</td><td>" + result((u.then || {}).category, (u.then || {}).status) + "</td>" + hitCell(H.custom[u.id]) + "</tr>"; })
      .concat(teamLex.filter(x => match(x.text, x.short, x.desc, catName(x.cat))).map(x => { shown++; return "<tr><td><b>" + esc(x.short || "系统提示原文") + '</b><div class="hint">' + esc(x.desc || x.note || "团队提示词") + (x.system ? " · 只对 " + esc(x.system) : "") + "</div></td><td>" + lexSentence(x) + "</td><td>" + result(x.cat, x.level) + "</td>" + hitCell(H.lex[x.id]) + "</tr>"; }));
    html += section("0", "团队新增的依据", "在“新增依据”里加的，或从纠错样本采纳的；优先于下面的内置依据", teamRows.join("") || '<tr><td colspan="4" class="hint">' + (q ? "没有匹配的" : "还没有团队新增的依据。") + (RO() ? "" : ' <a data-tab="add">去新增 ›</a>') + "</td></tr>", true);
    // 二、内置依据 + 默认提示词
    const teamKeys = new Set((S.teamLexicon || []).map(x => String(x.text).toLowerCase()));
    const defLex = (S.lexicon || []).filter(x => !teamKeys.has(String(x.text).toLowerCase()));
    RULE_TABLE.forEach(([title, sub, rows], gi) => {
      let rs = rows.filter(([name, cond, , , alt, , note]) => match(name, note, alt, typeof cond === "string" ? cond : "") || (q && kwMatch(cond))).map(([name, cond, cat, st, alt, ids, note]) => {
        shown++;
        const chg = keysOf(cond).some(changed), n = ids.reduce((a, id) => a + (H.rule[id] || 0), 0);
        return "<tr" + (chg ? ' class="chg"' : "") + ' title="规则编号 ' + ids.join(" ") + '"><td><b>' + esc(name) + "</b>" + (chg ? '<span class="tag orange xs">团队改过</span>' : "") + '<div class="hint">' + esc(note) + "</div></td><td>" + condView(cond, v.edit, q, more) + "</td><td>" + result(cat, st, alt) + "</td>" + hitCell(n) + "</tr>";
      });
      if (gi === 1) {   // 系统提示：默认提示词库的每条原文
        rs = rs.concat(defLex.filter(x => match(x.text, x.short, x.note, catName(x.cat))).map(x => { shown++; return '<tr><td><b>' + esc(x.short || "系统提示原文") + '</b><div class="hint">' + esc(x.note || "默认提示词") + (x.system ? " · 只对 " + esc(x.system) : "") + "</div></td><td>" + lexSentence(x) + "</td><td>" + result(x.cat, x.level) + "</td>" + hitCell(H.lex[x.id]) + "</tr>"; }));
      }
      if (rs.length) html += section(gi + 1, title, sub, rs.join(""));
    });
    const aux = AUX.filter(([name, k, note]) => match(name, note) || (q && kwMatch([[k]])));
    if (aux.length) html += section("·", "辅助依据", "不直接分类，帮助找到真正出错的那一步", aux.map(([name, k, note]) => "<tr class=\"aux\"><td><b>" + esc(name) + '</b><div class="hint">' + esc(note) + "</div></td><td>" + condView([[k]], v.edit, q, more) + '</td><td class="hint">—</td><td></td></tr>').join(""), false, !v.auxOpen && !q && !v.edit);
    body.innerHTML = '<div class="bz-tool"><input class="inp" id="rQ" placeholder="搜依据、文字或分类，例如 LHK、环境、数据被占用" value="' + esc(v.edit ? "" : v.q || "") + '"' + (v.edit ? " disabled" : "") + '><span class="sp"></span>' +
      (RO() ? "" : v.edit ? '<span class="hint">每行一项，改完点保存</span><button class="btn sm" id="rCancel">取消</button><button class="btn sm pri" id="rSave">保存并重新分类</button>'
        : '<button class="btn sm ghost" id="rEdit" title="改内置依据里的文字清单">维护关键字</button><button class="btn sm ghost" id="rMore">导入 / 导出 ▾</button>') + "</div>" +
      (shown ? html : A.emptyBlock("没有匹配的依据"));
    $("#rQ", body).onchange = e => { v.q = e.target.value; A.render(); };
    $$("[data-more]", body).forEach(a => a.onclick = () => { v.more = more.concat(a.dataset.more); A.render(); });
    $$("[data-aux]", body).forEach(a => a.onclick = () => { v.auxOpen = !v.auxOpen; A.render(); });
    $$("[data-tab]", body).forEach(a => a.onclick = () => showTab(a.dataset.tab));
    if (RO()) return;
    if ($("#rEdit", body)) $("#rEdit", body).onclick = () => { v.edit = true; A.render(); };
    if ($("#rCancel", body)) $("#rCancel", body).onclick = () => { v.edit = false; A.render(); };
    if (v.focus) { const el = $("#r_" + v.focus); if (el) { el.scrollIntoView({ block: "center" }); el.focus(); } v.focus = null; }
    if ($("#rSave", body)) $("#rSave", body).onclick = () => {
      const rules = {};
      $$("[data-r]", body).forEach(el => { rules[el.dataset.r] = el.type === "number" ? +el.value : lines(el.value); });
      whoDialog("保存判断依据", "", async (by, note) => { const r = await A.act("/api/rules/save", { rules, by, note }, afterMsg); if (r) { v.edit = false; A.render(); } return r; });
    };
    if ($("#rMore", body)) $("#rMore", body).onclick = () => A.dialog("导入 / 导出判断依据", '<p class="hint" style="margin-top:0">判断依据保存在 config/rules.json，团队共用。可以下载发给同事，对方在这里导入。</p><div class="acts-row l">' +
      '<a class="btn" href="/api/rules/file" download="rules.json">下载依据文件</a><button class="btn" id="rImp">导入同事的文件</button><button class="btn" id="rReset">内置依据恢复默认</button></div>', [{ t: "关闭" }]) || bindMore();
  }
  function bindMore() {
    $("#rReset").onclick = () => whoDialog("内置依据恢复默认", '<p style="margin-top:0">内置依据的关键字恢复为默认值（团队新增的依据、纠错样本保留）。</p>', (by, note) => A.act("/api/rules/reset", { by, note }, afterMsg));
    $("#rImp").onclick = () => A.dialog("导入依据文件", '<p class="hint" style="margin-top:0">同事的 rules.json。会替换内置依据的关键字和团队新增的依据。</p><input type="file" id="rImpF" accept=".json"><textarea class="ta" id="rImpIn" rows="8" placeholder="或粘贴内容"></textarea>',
      [{ t: "取消" }, { t: "导入", pri: true, fn: async () => { const f = $("#rImpF").files[0], text = f ? await A.fileText(f) : $("#rImpIn").value; return !!badAfter(await A.act("/api/rules/import", { text, by: A.who() }, afterMsg)); } }]);
  }
  function section(no, title, sub, rows, team, folded) {
    return '<div class="bz-sec' + (team ? " team" : "") + '"><div class="bz-sh"' + (folded !== undefined && no === "·" ? ' data-aux="1" style="cursor:pointer"' : "") + '><span class="bz-no">' + no + "</span><b>" + esc(title) + '</b><span class="hint">' + esc(sub) + "</span>" + (no === "·" ? '<span class="sp"></span><span class="hint">' + (folded ? "展开 ▸" : "收起 ▾") + "</span>" : "") + "</div>" +
      (folded ? "" : '<div class="tbl-wrap"><table class="tbl bz"><colgroup><col style="width:26%"><col><col style="width:24%"><col style="width:64px"></colgroup><thead><tr><th>依据</th><th>看到什么</th><th>判为</th><th title="当前失败用例里按这条依据判断的数量">命中</th></tr></thead><tbody>' + rows + "</tbody></table></div>") + "</div>";
  }

  /* ============================== 新增依据：一句话描述 ============================== */
  const EXAMPLES = ["LAS 弹窗提示 “Policy is being edited by batch” 时，判为测试数据问题", "截图上出现 “Your session has expired” 判为弹窗干扰", "NBS 提示 “Cannot get Commission Config” 建议判为部署问题，要人确认"];
  const STATUS = { done: ["已生效", "green"], pending: ["待转换", "orange"], rejected: ["未采用", "gray"], off: ["已停用", "gray"] };
  function addTab(body) {
    const H = hitsOf(), B = (S.basis || []).slice().reverse();
    const lexOf = x => (S.teamLexicon || []).find(y => y.id === x.result || y.basis === x.id), cuOf = x => (S.custom || []).find(u => u.id === x.result);
    const linked = new Set(B.map(x => x.result).filter(Boolean));
    const cards = B.map(x => {
      const rule = x.status === "done" ? (x.kind === "custom" ? cuOf(x) : lexOf(x)) : null;
      const off = rule && (x.kind === "custom" ? rule.enabled === false : rule.off);
      const [stn, stc] = STATUS[off ? "off" : x.status] || STATUS.pending;
      const what = rule ? (x.kind === "custom" ? customSentence(rule) + " → " + A.catTag((rule.then || {}).category) + lvTag((rule.then || {}).status) : lexSentence(rule) + " → " + A.catTag(rule.cat) + lvTag(rule.level) + (rule.system ? '<span class="hint"> · 只对 ' + esc(rule.system) + "</span>" : ""))
        : x.status === "pending" ? '<span class="orange">还没生效：' + esc((x.missing || []).join("、") || "没认出原文和分类") + " 没认出来。下次 AI 分析时会转成依据，也可以删掉后换个写法重新添加</span>"
        : x.status === "rejected" ? '<span class="hint">没有采用：' + esc(x.note || "") + "</span>" : "";
      const n = rule ? (x.kind === "custom" ? H.custom[rule.id] : H.lex[rule.id]) : 0;
      return '<div class="bz-card"><div class="bz-ch"><span class="tag ' + stc + ' xs">' + stn + '</span><b class="bz-desc">' + esc(x.text) + '</b><span class="sp"></span>' + (n ? '<span class="bz-hit">命中 <b>' + n + "</b> 条</span>" : "") +
        (RO() ? "" : '<span class="ops nw">' + (x.status === "done" ? '<a data-btg="' + x.id + '">' + (off ? "启用" : "停用") + "</a>" : "") + '<a class="red" data-bdel="' + x.id + '">删除</a></span>') + "</div>" +
        '<div class="bz-cw">' + (what ? "<span class=\"bz-arrow\">助手这样判断：</span>" + what : "") + "</div>" +
        '<div class="bz-cm hint">' + esc(x.by || "") + " " + esc(x.at || "") + (x.how ? " · " + esc(x.how) : "") + "</div></div>";
    });
    // 不是用一句话加的（纠错样本采纳、导入的）也列出来，方便看全
    const others = (S.teamLexicon || []).filter(x => !linked.has(x.id) && !x.basis).map(x => ({ t: "lex", x })).concat((S.custom || []).filter(u => !linked.has(u.id) && !u.basis).map(u => ({ t: "cu", x: u })));
    const otherCards = others.map(({ t, x }) => {
      const off = t === "lex" ? x.off : x.enabled === false;
      return '<div class="bz-card sub"><div class="bz-ch"><span class="tag ' + (off ? "gray" : "blue") + ' xs">' + (off ? "已停用" : t === "lex" ? "纠错采纳" : "团队规则") + '</span><b class="bz-desc">' + esc(t === "lex" ? (x.desc || x.short || x.text) : (x.name || x.id)) + '</b><span class="sp"></span>' +
        ((t === "lex" ? H.lex[x.id] : H.custom[x.id]) ? '<span class="bz-hit">命中 <b>' + (t === "lex" ? H.lex[x.id] : H.custom[x.id]) + "</b> 条</span>" : "") +
        (RO() ? "" : '<span class="ops nw"><a data-otg="' + t + ":" + esc(x.id) + '">' + (off ? "启用" : "停用") + '</a><a class="red" data-odel="' + t + ":" + esc(x.id) + '">删除</a></span>') + "</div>" +
        '<div class="bz-cw"><span class="bz-arrow">助手这样判断：</span>' + (t === "lex" ? lexSentence(x) + " → " + A.catTag(x.cat) + lvTag(x.level) + (x.system ? '<span class="hint"> · 只对 ' + esc(x.system) + "</span>" : "") : customSentence(x) + " → " + A.catTag((x.then || {}).category) + lvTag((x.then || {}).status)) + "</div>" +
        '<div class="bz-cm hint">' + esc(x.by || "") + " " + esc(x.at || "") + "</div></div>";
    });
    body.innerHTML = '<div class="bz-intro"><div><b>用一句话写下新的判断依据</b><p>写清楚两件事：<b>看到什么原文</b>（系统提示、截图上的文字，照抄并加引号）和<b>判为哪一类</b>。助手能认出来的马上生效，认不出来的先记下，下次 AI 分析时转成依据。</p>' +
      '<div class="bz-ex">' + EXAMPLES.map(e => '<span data-ex="' + esc(e) + '">' + esc(e) + "</span>").join("") + "</div></div>" + (RO() ? "" : '<button class="btn pri lg" id="bNew">＋ 新增依据</button>') + "</div>" +
      (cards.length || otherCards.length ? cards.join("") + (otherCards.length ? '<div class="bz-subh">其他团队依据（纠错样本采纳、导入的）</div>' + otherCards.join("") : "") : A.emptyBlock("还没有新增依据", "点上面的“新增依据”，写一句话就行。"));
    if (RO()) return;
    $("#bNew", body).onclick = () => addDialog("");
    $$("[data-ex]", body).forEach(s => s.onclick = () => addDialog(s.dataset.ex));
    $$("[data-btg]", body).forEach(a => a.onclick = () => A.ensureWho(() => A.act("/api/basis/toggle", { id: a.dataset.btg, by: A.who() }, afterMsg).then(badAfter)));
    $$("[data-bdel]", body).forEach(a => a.onclick = () => A.dialog("删除新增依据", "<p style=\"margin-top:0\">删除 " + esc(a.dataset.bdel) + "？已经生效的，会连同它生成的依据一起删掉。</p>",
      [{ t: "取消" }, { t: "删除", pri: true, fn: () => A.ensureWho(() => A.act("/api/basis/delete", { id: a.dataset.bdel, by: A.who() }, afterMsg)) }]));
    const findO = k => { const [t, id] = k.split(":"); return { t, x: t === "lex" ? (S.teamLexicon || []).find(y => y.id === id) : (S.custom || []).find(u => u.id === id) }; };
    const saveO = (t, list, note) => A.ensureWho(() => A.act(t === "lex" ? "/api/lexicon/save" : "/api/custom/save", t === "lex" ? { items: list, by: A.who(), note } : { custom: list, by: A.who(), note }, afterMsg).then(badAfter));
    $$("[data-otg]", body).forEach(a => a.onclick = () => { const { t, x } = findO(a.dataset.otg); const list = JSON.parse(JSON.stringify(t === "lex" ? S.teamLexicon : S.custom)); const y = list.find(z => z.id === x.id);
      if (t === "lex") { if (y.off) delete y.off; else y.off = true; } else y.enabled = y.enabled === false; saveO(t, list, (t === "lex" ? (y.off ? "停用 " : "启用 ") : (y.enabled ? "启用 " : "停用 ")) + x.id); });
    $$("[data-odel]", body).forEach(a => a.onclick = () => { const { t, x } = findO(a.dataset.odel); A.dialog("删除依据", "删除 " + esc(x.id) + "？", [{ t: "取消" }, { t: "删除", pri: true, fn: () => saveO(t, (t === "lex" ? S.teamLexicon : S.custom).filter(z => z.id !== x.id), "删除 " + x.id) }]); });
  }
  function addDialog(text) {
    A.dialog("新增依据", '<label><div class="bz-lab">新增描述</div><textarea class="ta bz-in" id="bText" rows="4" placeholder="例如：LAS 弹窗提示 “Policy is being edited by batch” 时，判为测试数据问题">' + esc(text) + '</textarea></label><div id="bPrev" class="bz-prev"></div>',
      [{ t: "取消" }, { t: "保存", pri: true, fn: () => {
        const t = $("#bText").value.trim();
        if (t.length < 8) { A.toast("请写一句完整的描述", true); return false; }
        setTimeout(() => A.ensureWho(() => A.act("/api/basis/add", { text: t, by: A.who() }, afterMsg).then(badAfter)), 30);
      } }]);
    $("#dlg").style.width = "620px";
    let timer = null;
    const prev = async () => {
      const t = $("#bText") && $("#bText").value.trim();
      if (!t || t.length < 8) { $("#bPrev").innerHTML = '<span class="hint">写清楚“看到什么原文”和“判为哪一类”，助手会在这里告诉你能不能直接生效。</span>'; return; }
      const r = await A.api("/api/basis/parse", { text: t }).catch(() => null);
      if (!r || !$("#bPrev")) return;
      $("#bPrev").innerHTML = r.ok ? '<div class="ok-l">✓ 保存后马上生效</div><div>出现 “' + esc(r.item.text) + "” → " + A.catTag(r.item.cat) + lvTag(r.item.level) + (r.item.system ? " · 只对 " + esc(r.item.system) : " · 所有系统") + "</div>" +
          '<div class="hint">当前数据里有 ' + (r.hits || 0) + " 条失败用例含这段原文" + (r.cases && r.cases.length ? "：" + r.cases.slice(0, 8).map(c => "No." + c.seq + "（现在 " + esc(catName(c.now)) + "）").join("、") : "") + "</div>"
        : '<div class="warn-l">⚠ 还不能直接生效：' + esc(r.missing.join("、")) + ' 没认出来</div><div class="hint">可以照提示改写；也可以直接保存，先记下来，下次 AI 分析时转成依据。</div>';
    };
    $("#bText").oninput = () => { clearTimeout(timer); timer = setTimeout(prev, 350); };
    prev();
    setTimeout(() => $("#bText") && $("#bText").focus(), 50);
  }

  /* ============================== 纠错样本 ============================== */
  const sgText = sg => !sg ? "" : sg.type === "lexicon" ? "出现 “" + sg.item.text + "” → " + catName(sg.item.cat) + (sg.item.system ? "（" + sg.item.system + "）" : "") : "出现 “" + ((sg.item.when || {}).any || []).join("” 或 “") + "” → " + catName((sg.item.then || {}).category);
  function corrTab(body) {
    const L = S.corrections;
    body.innerHTML = '<div class="bz-intro slim"><div><b>纠错样本</b><p>在失败分诊里改过分类的用例会自动存成样本，每次改依据都会拿它们重新判一遍，确保以前判错的不会再错。没判对的，点“一键采纳”把候选依据加进去。</p></div></div>' +
      (L.length ? '<div class="tbl-wrap"><table class="tbl bz"><thead><tr><th>用例</th><th>应为</th><th>现在判为</th><th>结果</th><th>为什么</th><th>候选依据</th><th>添加人</th>' + (RO() ? "" : "<th></th>") + "</tr></thead><tbody>" +
        L.map(x => '<tr><td class="nw"><b>' + esc((x.from || {}).case_id || x.id) + '</b><div class="hint">' + esc((x.from || {}).run || "") + "</div></td><td>" + A.catTag(x.expect.category) + "</td><td>" + A.catTag(x.test.got.category) + '</td><td class="nw">' + (x.test.ok ? '<b class="ok">✓ 判对</b>' : '<b class="bad">✗ 判错</b>') + '</td><td class="basis">' + esc(x.reason) + "</td>" +
          '<td class="basis">' + (x.suggest ? esc(sgText(x.suggest)) + (x.adopted ? '<div class="ok">已采纳 ' + esc(x.adopted) + "</div>" : !RO() ? '<div><button class="btn xs pri" data-cxa="' + esc(x.id) + '">一键采纳</button></div>' : "") : '<span class="hint">—</span>') + "</td>" +
          '<td class="nw">' + esc(x.by || "") + '<div class="hint">' + esc(x.at || "") + "</div></td>" + (RO() ? "" : '<td class="ops"><a data-cxd="' + esc(x.id) + '" class="red">删除</a></td>') + "</tr>").join("") + "</tbody></table></div>"
        : A.emptyBlock("还没有纠错样本", "在失败分诊里改分类时会自动加入。"));
    $$("[data-cxd]", body).forEach(a => a.onclick = () => A.dialog("删除样本", "删除 " + esc(a.dataset.cxd) + "？", [{ t: "取消" }, { t: "删除", pri: true, fn: () => A.act("/api/corrections/delete", { id: a.dataset.cxd }, "已删除") }]));
    $$("[data-cxa]", body).forEach(b => b.onclick = () => { const x = L.find(y => y.id === b.dataset.cxa);
      A.dialog("采纳候选依据", '<p style="margin-top:0">' + esc(sgText(x.suggest)) + '</p><p class="hint">加进团队依据后会重新分析全部用例，并检查全部纠错样本。以后同样的报错会直接判对。</p>',
        [{ t: "取消" }, { t: "采纳", pri: true, fn: () => A.ensureWho(() => A.act("/api/corrections/adopt", { id: x.id, by: A.who() }, r => "已采纳为 " + r.adopted + "；" + afterMsg(r))) }]); });
  }

  /* ============================== 修改记录 ============================== */
  function logTab(body) {
    body.innerHTML = '<div class="bz-intro slim"><div><b>修改记录</b><p>谁在什么时候改了哪条依据、为什么改。</p></div></div>' +
      (S.changelog.length ? '<div class="bz-log">' + S.changelog.slice().reverse().map(l => '<div class="bz-li"><span class="bz-dot"></span><div class="bz-lt"><b>' + esc(l.what) + "</b>" + (l.note ? '<div class="hint">' + esc(l.note) + "</div>" : "") + '</div><div class="bz-lm">' + esc(l.by || "—") + "<br>" + esc(l.at) + "</div></div>").join("") + "</div>" : A.emptyBlock("还没有修改记录"));
  }

  /* ============================== 判断依据（总页面） ============================== */
  function basisPage(root, v) {
    const tab = v.tab || "basis";
    const B = S.basis || [], pend = B.filter(x => x.status === "pending").length;
    const teamN = (S.teamLexicon || []).filter(x => !x.off).length + (S.custom || []).filter(u => u.enabled !== false).length;
    const builtIn = RULE_TABLE.reduce((a, g) => a + g[2].length, 0) + (S.lexicon || []).length - (S.teamLexicon || []).filter(x => !x.off).length;
    const C = S.corrections, ok = C.filter(x => x.test.ok).length, last = S.changelog[S.changelog.length - 1];
    const TABS = [["basis", "判断依据", ""], ["add", "新增依据", pend ? '<i class="o">' + pend + " 待转换</i>" : B.length ? "<i>" + B.length + "</i>" : ""],
      ["corr", "纠错样本", C.length - ok ? '<i class="r">' + (C.length - ok) + " 判错</i>" : C.length ? "<i>" + C.length + "</i>" : ""], ["log", "修改记录", ""]];
    root.innerHTML = '<div class="bz-head"><div class="bz-ht"><h3>判断依据</h3><p>助手按这些依据判断每条失败用例属于哪一类：从上到下依次判断，先满足的先生效。日志能说明原因时以日志为准，日志只是现象时以截图上的原文为准。</p></div>' +
      '<div class="bz-stats"><div><b>' + builtIn + "</b><span>内置依据</span></div><div><b>" + teamN + "</b><span>团队新增</span></div>" +
      "<div><b class=\"" + (C.length && ok < C.length ? "r" : "g") + '">' + ok + "/" + C.length + "</b><span>纠错样本判对</span></div><div><b class=\"sm\">" + (last ? esc(last.at.slice(0, 10)) : "—") + "</b><span>" + (last ? "最近修改 · " + esc(last.by || "") : "还没改过") + "</span></div></div></div>" +
      '<div class="bz-tabs">' + TABS.map(([k, n, b]) => '<button data-bt="' + k + '" class="' + (tab === k ? "on" : "") + '">' + n + b + "</button>").join("") + "</div>" + '<div class="card bz-body" id="bzBody"></div>';
    $$("[data-bt]", root).forEach(b => b.onclick = () => { v.tab = b.dataset.bt; A.render(); });
    const body = $("#bzBody", root);
    ({ basis: basisTab, add: addTab, corr: corrTab, log: logTab })[tab](body, v);
  }

  /* ============================== Jira 与接口 ============================== */
  function jiraCfgPage(root) {
    const C = S.jira;
    const f = (k, label, ph, note) => '<label class="frow"><span>' + label + '</span><div><input class="inp" style="width:100%" data-c="' + k + '" value="' + esc(Array.isArray(C[k]) ? C[k].join(", ") : C[k] == null ? "" : C[k]) + '" placeholder="' + esc(ph || "") + '">' + (note ? '<div class="hint">' + note + "</div>" : "") + "</div></label>";
    root.innerHTML = '<div class="card"><div class="card-h"><b>Jira 与重跑接口</b><span class="hint">保存在 config/jira.json。账号和 Token 只放本机环境变量：JIRA_BASE_URL、JIRA_EMAIL、JIRA_API_TOKEN（' + (M.jiraEnv ? '<b class="ok">已设置</b>' : '<b class="bad">未设置</b>') + '）</span><span class="sp"></span>' + (RO() ? "" : '<button class="btn sm pri" id="cfgSave">保存</button>') + "</div>" +
      '<div class="cfg2"><div>' +
      "<h5>连接</h5><label class=\"frow\"><span>Jira 类型</span><div><select class=\"sel\" data-c=\"deploy\"><option value=\"cloud\"" + (C.deploy === "cloud" ? " selected" : "") + '>Jira Cloud</option><option value="dc"' + (C.deploy === "dc" ? " selected" : "") + ">Data Center / Server</option></select></div></label>" +
      f("baseUrl", "Jira 地址", "https://xxx.atlassian.net") + f("rerunUrl", "重跑接口", "http://内网地址/api/rerun", "POST {run, cases:[用例ID]}；留空时复制用例ID") +
      "<h5>字段</h5>" + f("project", "Project Key", "ROTQA") + f("issueType", "Issue Type", "Bug") + f("issueTypeEnv", "环境 / 部署问题用的类型", "Task") +
      f("system", "System 默认值", "NBS", "批次识别出系统（NBS / LAS / Smart / Claims）时用批次的") + f("systemField", "System 字段 ID", "customfield_10xxx") + f("rootCauseField", "Root Cause 字段 ID", "customfield_10xxx", "填了就把分类代码（Environment、Deployment…）写进这个字段") +
      f("components", "默认 Components", "SYSTEM-QA") + f("labels", "默认 Labels", "regression, auto-triage", "另外会自动加 tasig-xxxx 标签：同一报错的单，提交前按它查重") +
      '<label class="frow"><span>Environment 放在</span><div><select class="sel" data-c="envMode"><option value="field"' + (C.envMode === "field" ? " selected" : "") + '>Environment 字段</option><option value="description"' + (C.envMode === "description" ? " selected" : "") + ">Description 最前面</option></select></div></label></div>" +
      "<div><h5>起草</h5>" + f("market", "市场", "HK") + f("titleTpl", "标题模板", "", "{system} {market} {module} {case} {cause}") + f("descTpl", "描述第一句", "", "{env} {system} {module} {case} {problem} {action}") +
      f("highKeywords", "高优先级关键字", "", "逗号分隔") + '<label style="display:flex;gap:8px;align-items:center;margin:4px 0 8px"><input type="checkbox" data-c="maskOnExport"' + (C.maskOnExport ? " checked" : "") + ">导出和提交时再做一次个人信息脱敏</label></div></div></div>";
    if ($("#cfgSave")) $("#cfgSave").onclick = () => {
      const cfg = {};
      $$("[data-c]", root).forEach(el => { const k = el.dataset.c; cfg[k] = el.type === "checkbox" ? el.checked : el.value.trim(); });
      A.act("/api/jira/cfg", { cfg }, "已保存。已有草稿可以点“按最新分诊刷新”更新");
    };
  }

  A.composite("config", [["rules", "判断依据", basisPage, () => S.corrections.filter(x => !x.test.ok).length + (S.basis || []).filter(x => x.status === "pending").length], ["jira", "Jira 与重跑接口", jiraCfgPage]]);
})();
