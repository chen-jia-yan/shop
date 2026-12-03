/* 页面：配置（分类说明、判断规则、提示词库、自定义规则、纠错样本、修改记录、Jira 与接口、设置）。保存在 skill 的 config/ 里，团队共用。 */
(function () {
  const A = APP, S = A.S, M = A.M, esc = A.esc, $ = A.$, $$ = A.$$;
  const lines = s => s.split("\n").map(x => x.trim()).filter(Boolean);
  // 改规则后的结果：多少用例分类变了、纠错样本是否都判对
  const afterMsg = r => r.msg || ("已保存：" + r.changed + " 条用例分类有变化；纠错样本 " + r.corrections.filter(x => x.ok).length + "/" + r.corrections.length + " 条判对");
  function whoDialog(title, body, fn) {
    A.dialog(title, (body || "") + '<div style="display:grid;gap:8px;margin-top:6px"><label class="fi"><span>修改人</span><input class="inp" id="wBy" value="' + esc(A.who()) + '"></label><label><div style="margin-bottom:4px">修改说明（为什么改）</div><input class="inp" id="wNote" style="width:100%" placeholder="例如：LAS 新增锁单提示 “Policy is being edited”"></label></div>',
      [{ t: "取消" }, { t: "保存", pri: true, fn: async () => {
        const by = $("#wBy").value.trim(); if (!by) { A.toast("请填写修改人", true); return false; }
        if (by !== A.who()) await A.api("/api/settings", { key: "reviewer", value: by }).catch(() => {});
        const r = await fn(by, $("#wNote").value.trim());
        if (r && r.corrections && r.corrections.some(x => !x.ok)) setTimeout(() => A.go("corrections"), 50);
        return !!r;
      } }]);
  }

  /* ============================== 分类说明 ============================== */
  function catsPage(root) {
    const used = {}; S.cases.forEach(c => { if (c.failed) used[c.final] = (used[c.final] || 0) + 1; });
    root.innerHTML = '<div class="card"><div class="card-h"><b>失败分类</b><span class="hint">保存在 config/categories.json，团队共用、可以扩充；分类代码同时是 Jira 的 Root Cause 值</span></div>' +
      '<div class="catg">' + A.CAT_ORDER.map(k => { const c = A.cat(k); return '<div class="catc" style="--c:' + c.color + '"><div class="catc-h">' + A.catTag(k) + '<span class="mono hint">' + esc(k) + '</span><span class="sp"></span>' + (used[k] ? '<span class="hint">当前 ' + used[k] + " 条</span>" : "") + "</div>" +
        '<div class="catc-b"><b>判别标准</b>' + esc(c.criteria || "") + "</div>" + (c.evidence ? '<div class="catc-b"><b>常见证据</b>' + esc(c.evidence) + "</div>" : "") +
        '<div class="catc-f"><span>处理方：' + esc(c.owner) + "</span><span>默认重跑：" + esc(M.PLAN[c.rerun] || "-") + "</span>" + (c.jira ? '<span class="tag red xs">通常提 Jira</span>' : "") + (c.humanOnly ? '<span class="tag orange xs">必须人确认</span>' : "") + "</div>" +
        (c.todo ? '<div class="catc-b hint">下一步：' + esc(c.todo) + "</div>" : "") + "</div>"; }).join("") + "</div></div>" +
      '<div class="card"><div class="card-h"><b>判定等级</b><span class="hint">决定一条用例要不要你看</span></div><div class="tbl-wrap"><table class="tbl"><thead><tr><th style="width:120px">等级</th><th>含义</th><th style="width:110px">要不要你看</th></tr></thead><tbody>' +
      [["rule", "日志里的报错直接说明了原因（规则命中，证据明确）"], ["history", "同一个报错（加同一段截图原文）以前有人确认过，直接套用"], ["ai", "AI 看截图后判断，且它引用的原文在截图文字 / 日志里能找到"], ["shot", "截图上读到的系统提示说明了原因（不用 AI 的自动识别）"],
       ["manual", "人工改判过"], ["suggest", "只有线索：需求变更、疑似产品缺陷这类必须由人确认的，也在这一档"], ["pending", "证据不足，判断不了"]]
        .map(([k, t]) => '<tr><td><span class="lv" style="--c:' + M.LEVEL_COLOR[k] + '">' + esc(M.LEVELS[k]) + "</span></td><td>" + t + "</td><td>" + (["suggest", "pending"].includes(k) ? '<b class="o">要</b>' : '<span class="ok">不用（可抽查）</span>') + "</td></tr>").join("") + "</tbody></table></div>" +
      '<p class="hint" style="margin:6px 0 0">点“确认”后打上 √（复核人 + 时间），从“待你看”里移走；改分类会自动记进历史记忆，同样的报错以后直接按你的判断。</p></div>';
  }

  /* ============================== 判断规则（一张表，按判断顺序，先命中先生效） ============================== */
  // [名称, 查找范围, 条件 [[规则项, 说明, num?]] 或固定条件文字, 判为, 判定, 核查后可能变为, 规则编号（统计命中）, 说明]
  const ST_NAME = { c: "直接确认", s: "建议", k: "需人工核查" };
  const RULE_TABLE = [
    ["一、环境问题", [
      ["浏览器/设备无法启动", "异常类型", [["env_exceptions"]], "Environment", "c", "", ["ENV1"], "驱动、浏览器或设备起不来，和用例无关"],
      ["连接、服务或桌面故障", "报错和日志", [["env_patterns"]], "Environment", "c", "", ["ENV2", "ENV-DESK"], "网络、数据库、服务中断，或执行机没有可用桌面；单个用例超时不算"],
      ["截图：环境不可用", "截图文字", "截图上读到上面这组关键字（例如 Database … is currently unavailable）", "Environment", "c", "", ["SHOT-ENV"], "日志只是“没找到控件”这类现象时，截图里的系统提示就是原因"],
      ["大面积相同报错", "整批统计", [["mass_min_cases", "至少几个用例", "num"], ["mass_ratio", "占失败数 %", "num"], ["mass_window_min", "时间窗口（分钟）", "num"]], "Environment", "s", "", ["ENV3"], "同一报错连续出现或集中在一段时间内；如果是同一个产品问题，人工改为缺陷"],
    ]],
    ["二、系统提示（弹窗、校验信息、截图上的原文）", [
      ["提示词库", "系统提示、截图文字", "见“提示词库”页：一条原文对应一个分类", "", "", "按词条的分类和判定", ["LEX"], "例如 Requested value 'LHK' was not found → 部署问题"],
      ["数据被占用", "系统提示、截图文字", [["lock_messages"]], "Data-Issue", "c", "被本批次前面的用例占用 → 脚本问题", ["DATA-LOCK", "CHK-LOCK1"], "保单/合同被别的会话占用"],
      ["缺少配置", "系统提示、截图文字", [["config_messages"]], "Deployment", "s", "核查后 → 部署问题 / 疑似产品缺陷 / 脚本问题", ["SYS-CFG", "CHK-CFG"], "要确认测试环境里这项配置是否应该存在"],
      ["被测程序崩溃", "系统提示、截图文字", [["crash_messages"]], "PreventProdIncident", "s", "", ["SYS-CRASH"], "未处理异常对话框"],
      ["弹窗文字没读到", "系统提示", "脚本报 pop-up error，但没读到弹窗文字", "TBD", "s", "", ["SYS-EMPTY"], "看截图补上弹窗文字"],
    ]],
    ["三、弹窗与业务报错", [
      ["干扰弹窗", "对话框、页面弹框、截图文字", [["noise_popups"]], "Popup_Interference", "c", "", ["POP1", "POP2", "OBS-POPN"], "公告、会话过期、浏览器提示这类和被测功能无关的弹窗"],
      ["原生对话框", "异常类型", [["alert_exceptions"]], "TBD", "s", "文字在干扰清单 → 弹窗干扰；是业务报错 → 按业务报错判断", ["POP1-未知"], "对话框文字不在任何清单里时要人工判断"],
      ["业务报错", "页面、弹窗、报错", [["business_errors"]], "TBD", "k", "核查后：数据有问题 → 测试数据问题；数据正常 → 疑似产品缺陷", ["BIZ1", "BIZ2", "BIZ3"], "业务报错弹窗不是干扰；只凭文字分不清是数据还是系统问题"],
      ["点击被遮挡", "异常类型 + 遮挡元素", [["intercept_exceptions"], ["overlay_keywords", "遮挡元素特征"]], "Popup_Interference", "s", "", ["POP3", "POP3-弱"], "遮挡元素像弹框/蒙层时更可信"],
    ]],
    ["四、桌面端控件（pywinauto）", [
      ["掩盖型报错", "根因报错", [["masked_patterns"]], "TBD", "s", "看截图：有弹窗 → 弹窗干扰；页面正常 → 脚本问题", ["MASK1"], "真实原因被 'NoneType' 之类的报错盖住了，要看截图"],
      ["匹配到多个控件", "异常类型", [["desk_ambiguous"]], "Automation_script", "c", "", ["DSK-AMB"], "定位条件太宽"],
      ["下拉框没有该选项", "根因报错", [["desk_option_missing"]], "Automation_script", "s", "核对后：按需求改名 → 需求变更；写错 → 脚本问题；本应存在 → 疑似缺陷", ["DSK-OPT", "CHK-OPT"], "选项名写错，或产品改了选项"],
      ["日期控件设置失败", "根因报错", [["desk_datetime"]], "Automation_script", "s", "核查后：日期值或格式不符 → 测试数据问题", ["DSK-DTP", "CHK-DTP"], "记录要设置的日期和控件允许的范围"],
      ["控件不可用（灰色）", "异常类型", [["desk_not_enabled"]], "TBD", "s", "", ["DSK-DIS"], "通常是前置步骤没走到或业务规则限制，要看截图"],
      ["控件不可见", "异常类型", [["desk_not_visible"]], "Automation_script", "s", "", ["DSK-VIS"], "页面可能还没切换完，先重跑"],
      ["找不到窗口/控件", "异常类型、根因报错", [["desk_not_found"]], "TBD", "s", "截图：页面正常 → 脚本问题", ["DSK-NF"], "可能是上一步没生效，也可能是定位写错，要看截图"],
      ["笼统报错", "根因报错", "Exception 只写了结果，没写原因（不含业务报错文字）", "TBD", "s", "", ["GEN1"], "真实原因在前面的日志里"],
    ]],
    ["五、网页脚本与断言", [
      ["定位写法错误", "异常类型", [["invalid_selector"]], "Automation_script", "c", "", ["SCR2"], "XPath / CSS 本身写错"],
      ["测试代码错误", "异常类型 + 出错位置", [["code_errors"], ["test_code_paths", "测试代码路径特征"]], "Automation_script", "c", "出错位置不在测试代码里 → 建议", ["SCR3"], "NameError、KeyError 之类，出在测试代码里才算确认"],
      ["找不到元素或超时", "异常类型", [["locator_exceptions"]], "Automation_script", "s", "截图：页面空白 → 疑似产品缺陷", ["SCR1"], "也可能是页面没加载出来，要看截图"],
      ["断言失败", "异常类型 + 报错格式", [["assertion_exceptions"], ["expected_actual", "期望值/实际值格式"]], "PreventProdIncident", "s", "没有期望值和实际值 → 待判断", ["AST1", "AST2"], "期望值可能已经过时（需求变更），先对照需求"],
      ["没有规则命中", "—", "以上都没命中，或没有报错信息", "TBD", "s", "", ["NONE"], "补规则：先加纠错样本，再一键采纳候选规则"],
    ]],
    ["六、截图修正（AI 看图或人工记录后，只改没确认的结论）", [
      ["截图：页面正常", "截图观察", "页面正常，要操作的控件在屏幕上", "Automation_script", "c", "", ["OBS-OK"], "页面和环境没问题，是脚本没找到控件"],
      ["截图：有弹窗", "截图观察", "有弹窗挡在前面，没写文字 / 文字不在清单", "Popup_Interference", "s", "文字不在任何清单 → 待判断", ["OBS-POP", "OBS-POPU"], "写上弹窗文字后会按第二、三组重新判断"],
      ["截图：页面异常", "截图观察", "页面空白、报错页或一直在加载", "PreventProdIncident", "s", "", ["OBS-BLANK"], "先重跑，能重现再提缺陷"],
      ["截图：停在别处", "截图观察", "停在别的窗口或页面", "Automation_script", "s", "", ["OBS-OTHER"], "上一步没生效或流程走错，先重跑"],
      ["截图：控件灰色", "截图观察", "要操作的控件是灰色不可用的", "Automation_script", "s", "", ["OBS-DIS"], "前置步骤没走到就去点了"],
      ["截图：桌面不可用", "截图观察", "锁屏、黑屏或远程桌面断开", "Environment", "c", "", ["OBS-DESK"], "执行机当时没有可用桌面"],
    ]],
    ["六之二、自动看图（不用 AI；没有人工或 AI 的截图观察时使用）", [
      ["找到弹窗", "截图文字的位置", [["shot_buttons"]], "", "", "弹窗文字命中第二、三组清单 → 直接确定；都不在 → 待判断", ["OBS-POPN", "OBS-POPU"], "按钮上方成块的文字当作弹窗的标题和正文，再按第二、三组判断"],
      ["锁屏 / 黑屏", "截图文字、画面", [["shot_lock_marks"]], "Environment", "c", "", ["OBS-DESK"], "画面几乎全黑也算；日志已确认是别的原因时以日志为准"],
      ["页面没显示", "画面、截图文字", [["shot_loading_marks"]], "Environment", "s", "重跑仍空白 → 改为疑似产品缺陷", ["SHOT-BLANK"], "白屏、纯色，或文字很少且有“加载中”"],
      ["和正常截图一致", "和正常截图对比", "相似度 ≥ 95%，没有弹窗、没有新出现的文字", "Automation_script", "s", "", ["SHOT-SAME"], "正常截图：人工指定的，或这个用例通过时的截图"],
    ]],
    ["七、辅助规则（不直接分类）", [
      ["框架和第三方库路径", "堆栈", [["framework_paths"]], "", "", "", [], "定位出错位置时跳过这些文件"],
      ["失败后的处理函数", "堆栈", [["handler_funcs"]], "", "", "", [], "截图、清理函数里的报错不当作根因"],
      ["业务已成功的文字", "步骤日志", [["success_marks"]], "", "", "", [], "出现这些文字说明业务已经做成功，失败发生在之后"],
      ["表示失败的执行结果", "执行结果列", [["fail_words"]], "", "", "", [], "导入时判断哪些用例算失败"],
    ]],
  ];
  const DEF = k => M.DEFAULT_RULES[k];
  const changed = k => JSON.stringify(S.rules[k]) !== JSON.stringify(DEF(k));
  const kwHtml = (list, base, q) => {
    list = list || []; base = base || [];
    const added = list.filter(x => !base.includes(x)), removed = base.filter(x => !list.includes(x));
    const chip = (x, cls) => '<span class="kw' + cls + (q && x.toLowerCase().includes(q) ? " hit" : "") + '"' + (cls === " del" ? ' title="默认有，已删除"' : cls === " add" ? ' title="新增（默认没有）"' : "") + ">" +
      (x.startsWith("re:") ? '<i>re:</i>' + esc(x.slice(3)) : esc(x)) + "</span>";
    return list.map(x => chip(x, added.includes(x) ? " add" : "")).join("") + removed.map(x => chip(x, " del")).join("") || '<span class="hint">（空）</span>';
  };
  function condCell(cond, edit, q) {
    if (typeof cond === "string") return '<span class="rt-fix">' + esc(cond) + "</span>";
    if (cond[0][2] === "num") {
      if (edit) return '<div class="rt-nums">' + cond.map(([k, label]) => '<label>' + label + ' <input class="inp" type="number" data-r="' + k + '" id="r_' + k + '" value="' + S.rules[k] + '"></label>').join("") + "</div>";
      const n = k => '<b class="' + (changed(k) ? "rt-chg" : "") + '" title="默认 ' + DEF(k) + '">' + S.rules[k] + "</b>";
      return "同一报错 ≥ " + n("mass_min_cases") + " 个用例，占失败 ≥ " + n("mass_ratio") + "%，连续出现或在 " + n("mass_window_min") + " 分钟内";
    }
    return cond.map(([k, label]) => '<div class="rt-kws">' + (cond.length > 1 ? '<span class="rt-sub">' + (label || "异常类型") + "</span>" : "") +
      (edit ? '<textarea class="ta" rows="' + Math.min(8, Math.max(2, (S.rules[k] || []).length + 1)) + '" data-r="' + k + '" id="r_' + k + '">' + esc((S.rules[k] || []).join("\n")) + "</textarea>"
        : kwHtml(S.rules[k], DEF(k), q)) + "</div>").join("");
  }
  const resCell = (cat, st, alt) => (cat ? A.catTag(cat) + '<span class="rt-st ' + st + '">' + ST_NAME[st] + "</span>" : '<span class="hint">—</span>') + (alt ? '<div class="hint">' + esc(alt) + "</div>" : "");
  function rulesPage(root, v) {
    if (v.focus) v.edit = true;
    // 编辑时显示全部规则（搜索会重画页面，没保存的修改会丢）
    const last = S.changelog[S.changelog.length - 1], q = v.edit ? "" : (v.q || "").trim().toLowerCase();
    const hits = {}; S.cases.forEach(c => { if (c.failed && c.auto) hits[c.auto.rule] = (hits[c.auto.rule] || 0) + 1; });
    const hitN = ids => ids.reduce((a, id) => a + (hits[id] || 0), 0);
    const keysOf = cond => typeof cond === "string" ? [] : cond.map(x => x[0]);
    const nChg = Object.keys(M.DEFAULT_RULES).filter(k => k !== "lexicon" && changed(k)).length;
    const match = (name, where, cond, note) => !q || (name + where + note).toLowerCase().includes(q) || keysOf(cond).some(k => [].concat(S.rules[k] || []).some(x => String(x).toLowerCase().includes(q))) || (typeof cond === "string" && cond.toLowerCase().includes(q));
    let no = 0, shown = 0, body = "";
    // 零、自定义规则：最先判断
    const cu = S.custom.filter(u => !q || JSON.stringify(u).toLowerCase().includes(q));
    body += '<tr class="rg"><td colspan="6">零、自定义规则（最先判断）<a data-go="custom">去编辑 ›</a></td></tr>' +
      (cu.length ? cu.map(u => {
        const w = u.when || {}, t = u.then || {}; shown++;
        const parts = [["出现任一", w.any], ["全部出现", w.all], ["不能出现", w.none], ["异常类型", w.exceptions]].filter(x => x[1] && x[1].length);
        return '<tr class="' + (u.enabled === false ? "off" : "") + '"><td class="rt-no"><b class="mono">' + esc(u.id) + "</b>" + (u.enabled === false ? '<span class="tag gray xs">已停用</span>' : "") + '</td><td><b>' + esc(u.name || u.id) + '</b><div class="hint">' + (w.in || ["log", "popup"]).map(k => esc(M.CUSTOM_SOURCES[k] || k)).join("、") + "</div></td>" +
          "<td>" + parts.map(([l, xs]) => '<div class="rt-kws"><span class="rt-sub">' + l + "</span>" + kwHtml(xs, xs, q) + "</div>").join("") + "</td><td>" + resCell(t.category, t.status === "confirmed" ? "c" : "s", t.rerun ? M.PLAN[t.rerun] : "") +
          '</td><td class="hint">' + esc(u.note || t.brief || "") + '</td><td class="rt-n">' + (hits[u.id] || "") + "</td></tr>";
      }).join("") : '<tr><td colspan="6" class="hint">' + (q ? "没有匹配的自定义规则" : "还没有自定义规则。人工改判时会自动生成候选规则，在“纠错样本”里一键采纳。") + "</td></tr>");
    RULE_TABLE.forEach(([title, rows]) => {
      const list = rows.map(r => [++no].concat(r)).filter(([, name, where, cond, , , , , note]) => match(name, where, cond, note));
      if (!list.length) return;
      body += '<tr class="rg"><td colspan="6">' + esc(title) + "</td></tr>";
      list.forEach(([n, name, where, cond, cat, st, alt, ids, note]) => {
        shown++;
        const chg = keysOf(cond).some(changed), h = hitN(ids);
        body += "<tr" + (chg ? ' class="chg"' : "") + '><td class="rt-no"><b class="mono">R' + String(n).padStart(2, "0") + "</b>" + (chg ? '<span class="tag orange xs">已改</span>' : "") +
          '</td><td><b>' + esc(name) + '</b><div class="hint">' + esc(where) + (ids.length ? ' · <span class="mono">' + ids.join(" ") + "</span>" : "") + "</div></td>" +
          "<td>" + condCell(cond, v.edit, q) + "</td><td>" + resCell(cat, st, alt) + '</td><td class="hint">' + esc(note) + '</td><td class="rt-n">' + (h || "") + "</td></tr>";
      });
    });
    let html = '<div class="card"><div class="card-h"><b>判断规则</b><span class="hint">' + (last ? "最近修改：" + esc(last.at) + " " + esc(last.by || "") : "") + '</span><span class="sp"></span>' +
      '<input class="inp" id="rQ" placeholder="搜规则名或关键字" value="' + esc(v.edit ? "" : v.q || "") + '"' + (v.edit ? " disabled" : "") + ">" +
      '<button class="btn sm" id="rFile">查看规则文件</button><button class="btn sm" id="rImport">导入</button><a class="btn sm" href="/api/rules/file" download="rules.json">下载</a><button class="btn sm" id="rReset">恢复默认</button>' +
      (v.edit ? '<button class="btn sm" id="rCancel">取消</button><button class="btn sm pri" id="rSave">保存并重新分类</button>' : '<button class="btn sm pri" id="rEdit">编辑关键字</button>') + "</div>" +
      '<div class="rt-note">按表格顺序判断，<b>先命中先生效</b>：自定义规则 → 环境（日志、截图）→ 系统提示（提示词库）→ 弹窗与业务报错 → 桌面端控件 → 网页脚本与断言；看过截图后再用第六组修正没确认的结论。日志能确认原因时以日志为准，日志只是现象时以截图原文为准。</div>' +
      '<div class="rt-note">关键字不区分大小写，<code>re:</code> 开头是模糊匹配。' + (nChg ? "有 <b>" + nChg + "</b> 项和默认不同：<span class=\"kw add\">新增</span>的标绿，<span class=\"kw del\">默认有、已删除</span>的划线。" : "现在全部是默认规则。") + " 默认规则以后升级时新增的关键字会自动合并进来（你删掉的不会再加回）。" +
      (v.edit ? " <b>编辑中：</b>每行一项，改完点“保存并重新分类”。" : "") + "</div>" +
      '<div class="tbl-wrap rt-wrap"><table class="tbl rt"><colgroup><col style="width:64px"><col style="width:170px"><col><col style="width:210px"><col style="width:220px"><col style="width:48px"></colgroup>' +
      "<thead><tr><th>编号</th><th>规则 · 查找范围</th><th>条件（关键字）</th><th>判为</th><th>说明</th><th title=\"当前失败用例里命中这条规则的数量\">命中</th></tr></thead><tbody>" +
      (shown ? body : '<tr><td colspan="6">' + A.emptyBlock("没有匹配的规则") + "</td></tr>") + "</tbody></table></div></div>";
    root.innerHTML = html;
    A.bindGo(root);
    $("#rQ").onchange = e => { v.q = e.target.value; A.render(); };
    if ($("#rEdit")) $("#rEdit").onclick = () => { v.edit = true; A.render(); };
    if ($("#rCancel")) $("#rCancel").onclick = () => { v.edit = false; A.render(); };
    if (v.focus) { const el = $("#r_" + v.focus); if (el) { el.scrollIntoView({ block: "center" }); el.focus(); } v.focus = null; }
    if ($("#rSave")) $("#rSave").onclick = () => {
      const rules = {};
      $$("[data-r]", root).forEach(el => { rules[el.dataset.r] = el.type === "number" ? +el.value : lines(el.value); });
      whoDialog("保存判断规则", "", async (by, note) => { const r = await A.act("/api/rules/save", { rules, by, note }, afterMsg); if (r) { v.edit = false; A.render(); } return r; });
    };
    $("#rReset").onclick = () => whoDialog("恢复默认规则", "<p style=\"margin-top:0\">判断规则恢复为默认值（自定义规则、提示词库、纠错样本保留）。</p>", (by, note) => A.act("/api/rules/reset", { by, note }, afterMsg));
    $("#rFile").onclick = () => { A.dialog("config/rules.json", '<pre class="json">' + esc(JSON.stringify({ tool: "ta-rules", v: 3, rules: S.rules, custom: S.custom, lexicon: S.teamLexicon, changelog: S.changelog }, null, 2)) + "</pre>", [{ t: "关闭" }]); $("#dlg").style.width = "80vw"; };
    $("#rImport").onclick = () => A.dialog("导入规则文件", '<p class="hint" style="margin-top:0">同事的 rules.json。会替换判断规则、自定义规则和团队提示词库。</p><input type="file" id="rImpF" accept=".json"><textarea class="ta" id="rImpIn" rows="10" placeholder="或粘贴内容"></textarea>',
      [{ t: "取消" }, { t: "导入", pri: true, fn: async () => {
        const f = $("#rImpF").files[0], text = f ? await A.fileText(f) : $("#rImpIn").value;
        return !!(await A.act("/api/rules/import", { text, by: A.who() }, afterMsg));
      } }]);
  }

  /* ============================== 提示词库：系统提示 / 截图原文 → 分类 ============================== */
  function lexPage(root, v) {
    const team = S.teamLexicon || [], key = x => String(x.text || "").toLowerCase();
    const teamBy = {}; team.forEach(x => { teamBy[key(x)] = x; });
    const rows = (S.lexicon || []).map(x => ({ x, team: !!teamBy[key(x)] })).concat(team.filter(x => x.off).map(x => ({ x, team: true, off: true })));
    const q = (v.q || "").trim().toLowerCase();
    const shown = rows.filter(r => (!q || JSON.stringify(r.x).toLowerCase().includes(q)) && (!v.sys || !r.x.system || r.x.system === v.sys));
    const hits = {}; S.cases.forEach(c => { if (c.failed && c.auto.rule === "LEX") { const t = String(c.auto.hits[0] || "").toLowerCase(); rows.forEach(r => { const s = String(r.x.text).toLowerCase(); if (s.startsWith("re:") ? (() => { try { return new RegExp(r.x.text.slice(3), "i").test(t); } catch (e) { return false; } })() : t.includes(s)) hits[key(r.x)] = (hits[key(r.x)] || 0) + 1; }); } });
    root.innerHTML = '<div class="card"><div class="card-h"><b>提示词库</b><span class="hint">系统弹窗、校验信息或截图上的原文 → 直接判成某一类。日志只是“没找到控件”时，截图上读到的这些原文就是原因</span><span class="sp"></span>' +
      '<select class="sel" id="lxSys"><option value="">全部系统</option>' + (M.SYSTEMS || []).map(s => "<option" + (v.sys === s ? " selected" : "") + ">" + s + "</option>").join("") + '</select><input class="inp" id="lxQ" placeholder="搜原文或分类" value="' + esc(v.q || "") + '"><button class="btn sm pri" id="lxNew">新增词条</button></div>' +
      '<div class="rt-note">原文至少 6 个字；<code>re:</code> 开头是模糊匹配。<b>直接确认</b>：命中就算助手已确认；<b>建议</b>：只给出分类，要人确认（需求变更、疑似产品缺陷只能是建议）。指定系统的词条只对那个系统的批次生效，并且先于通用词条判断。</div>' +
      (shown.length ? '<div class="tbl-wrap"><table class="tbl"><thead><tr><th>编号</th><th>原文</th><th>判为</th><th>判定</th><th>系统</th><th>表格里显示</th><th>来源</th><th>命中</th><th></th></tr></thead><tbody>' +
        shown.map(({ x, team: tm, off }) => '<tr class="' + (off ? "off" : "") + '"><td class="mono">' + esc(x.id || "") + '</td><td class="basis"><code>' + esc(x.text) + "</code>" + (x.note ? '<div class="hint">' + esc(x.note) + "</div>" : "") + (x.check ? '<div class="hint">需人工核查：' + esc((M.CHECK_KINDS[x.check] || {}).name || x.check) + "</div>" : "") + "</td><td>" + A.catTag(x.cat) + "</td><td>" + (x.level === "confirm" ? '<span class="rt-st c">直接确认</span>' : '<span class="rt-st s">建议</span>') + "</td><td>" + esc(x.system || "通用") + "</td><td>" + esc(x.short || "") + "</td><td>" + (off ? '<span class="tag gray xs">已停用</span>' : tm ? '<span class="tag blue xs">团队</span>' + (x.by ? '<div class="hint">' + esc(x.by) + " " + esc(x.at || "") + "</div>" : "") : '<span class="tag gray xs">默认</span>') + '</td><td class="rt-n">' + (hits[key(x)] || "") + '</td><td class="ops nw"><a data-lxe="' + esc(key(x)) + '">编辑</a><a data-lxo="' + esc(key(x)) + '">' + (off ? "启用" : "停用") + "</a>" + (tm && !off ? '<a data-lxd="' + esc(key(x)) + '" class="red" title="删掉团队的这条；默认词库里有同一条原文时恢复为默认">删除</a>' : "") + "</td></tr>").join("") + "</tbody></table></div>" : A.emptyBlock("没有词条")) + "</div>";
    $("#lxQ").onchange = e => { v.q = e.target.value; A.render(); };
    $("#lxSys").onchange = e => { v.sys = e.target.value; A.render(); };
    const find = k => (rows.find(r => key(r.x) === k) || {}).x;
    const save = (list, title) => whoDialog(title, "", (by, note) => A.act("/api/lexicon/save", { items: list, by, note }, afterMsg));
    const without = k => team.filter(x => key(x) !== k).map(x => Object.assign({}, x));
    $("#lxNew").onclick = () => lexDialog(null, it => save(team.concat([it]), "新增词条"));
    $$("[data-lxe]", root).forEach(a => a.onclick = () => lexDialog(find(a.dataset.lxe), it => save(without(a.dataset.lxe).concat([it]), "修改词条")));
    $$("[data-lxo]", root).forEach(a => a.onclick = () => { const x = Object.assign({}, find(a.dataset.lxo)); if (x.off) delete x.off; else x.off = true; save(without(a.dataset.lxo).concat([x]), (x.off ? "停用" : "启用") + "词条"); });
    $$("[data-lxd]", root).forEach(a => a.onclick = () => save(without(a.dataset.lxd), "删除词条"));
  }
  function lexDialog(old, done) {
    const all = (S.lexicon || []).concat(S.teamLexicon || []);
    const nid = "L" + (Math.max(0, ...all.map(x => /^L\d+$/.test(x.id || "") ? +x.id.slice(1) : 0)) + 1);
    const x = old ? Object.assign({}, old) : { id: nid, text: "", cat: "Deployment", level: "confirm", system: "", check: "", short: "", note: "" };
    A.dialog(old ? "编辑词条 " + (x.id || "") : "新增词条 " + x.id, '<div class="cgrid"><label class="full"><div class="hint">原文（系统提示 / 截图上逐字的文字，至少 6 个字）</div><input class="inp" id="lxT" style="width:100%" value="' + esc(x.text) + '" placeholder="例如：Requested value \'LHK\' was not found 或 re:Requested value \'[^\']+\' was not found"></label>' +
      '<label><div class="hint">判为</div><select class="sel" id="lxC" style="width:100%">' + A.catOptions(x.cat) + "</select></label>" +
      '<label><div class="hint">判定</div><select class="sel" id="lxL" style="width:100%"><option value="confirm"' + (x.level === "confirm" ? " selected" : "") + '>直接确认</option><option value="suggest"' + (x.level !== "confirm" ? " selected" : "") + ">建议（要人确认）</option></select></label>" +
      '<label><div class="hint">只对哪个系统生效</div><select class="sel" id="lxS" style="width:100%"><option value="">通用</option>' + (M.SYSTEMS || []).map(s => "<option" + (x.system === s ? " selected" : "") + ">" + s + "</option>").join("") + "</select></label>" +
      '<label><div class="hint">还要人工核查（可空）</div><select class="sel" id="lxK" style="width:100%"><option value="">不用</option>' + Object.entries(M.CHECK_KINDS).map(([k, o]) => '<option value="' + k + '"' + (x.check === k ? " selected" : "") + ">" + esc(o.name) + "</option>").join("") + "</select></label>" +
      '<label class="full"><div class="hint">分诊表格里显示的短语（可空，例如：代码值缺失）</div><input class="inp" id="lxH" style="width:100%" value="' + esc(x.short || "") + '"></label>' +
      '<label class="full"><div class="hint">说明（可空）</div><input class="inp" id="lxN" style="width:100%" value="' + esc(x.note || "") + '"></label></div>',
      [{ t: "取消" }, { t: "保存", pri: true, fn: () => {
        const it = { id: x.id || nid, text: $("#lxT").value.trim(), cat: $("#lxC").value, level: $("#lxL").value };
        if ($("#lxS").value) it.system = $("#lxS").value; if ($("#lxK").value) it.check = $("#lxK").value;
        if ($("#lxH").value.trim()) it.short = $("#lxH").value.trim(); if ($("#lxN").value.trim()) it.note = $("#lxN").value.trim();
        if (!it.text) { A.toast("请填写原文", true); return false; }
        if (A.cat(it.cat).humanOnly && it.level === "confirm") { A.toast(A.cat(it.cat).name + "只能是“建议”，要人确认", true); return false; }
        setTimeout(() => done(it), 30);
      } }]);
    $("#dlg").style.width = "680px";
  }

  /* ============================== 自定义规则 ============================== */
  const srcName = k => M.CUSTOM_SOURCES[k];
  const code = l => l.map(x => "<code>" + esc(x) + "</code>").join(" ");
  function customCard(u, i, n) {
    const w = u.when || {}, t = u.then || {};
    return '<div class="cu' + (u.enabled === false ? " off" : "") + '"><div class="cu-h"><b class="mono">' + esc(u.id) + "</b><b>" + esc(u.name || "") + "</b>" + A.catTag(t.category) + '<span class="tag ' + (t.status === "confirmed" ? "green" : "orange") + ' xs">' + (t.status === "confirmed" ? "直接确认" : "建议") + "</span>" + (t.rerun ? '<span class="tag ' + M.PLAN_COLOR[t.rerun] + ' xs">' + M.PLAN[t.rerun] + "</span>" : "") +
      '<span class="sp"></span><span class="hint">' + esc((u.by || "") + " " + (u.at || "")) + '</span><span class="ops"><a data-cup="' + i + '"' + (i ? "" : ' style="visibility:hidden"') + '>上移</a><a data-cdn="' + i + '"' + (i < n - 1 ? "" : ' style="visibility:hidden"') + '>下移</a><a data-ced="' + i + '">编辑</a><a data-con="' + i + '">' + (u.enabled === false ? "启用" : "停用") + '</a><a data-cdel="' + i + '" class="red">删除</a></span></div>' +
      '<div class="cond">在 ' + (w.in || ["log", "popup"]).map(srcName).join("、") + " 里：" + (w.any && w.any.length ? "出现任一 " + code(w.any) + "；" : "") + (w.all && w.all.length ? "全部出现 " + code(w.all) + "；" : "") + (w.none && w.none.length ? "不能出现 " + code(w.none) + "；" : "") + (w.exceptions && w.exceptions.length ? "异常类型 " + code(w.exceptions) + "；" : "") +
      (t.brief ? "<br>结论：" + esc(t.brief) : "") + (t.need ? "<br>下一步：" + esc(t.need) : "") + (u.note ? "<br>说明：" + esc(u.note) : "") + "</div></div>";
  }
  function customPage(root) {
    const C = S.custom;
    root.innerHTML = '<div class="card"><div class="card-h"><b>自定义规则</b><span class="hint">团队自己补的判断，优先于内置规则，按顺序第一条命中的生效。只是一段原文对应一个分类时，用“提示词库”更简单</span><span class="sp"></span><button class="btn sm pri" id="cuNew">新增规则</button></div>' +
      (C.length ? C.map((u, i) => customCard(u, i, C.length)).join("") : A.emptyBlock("还没有自定义规则", "人工改判时会自动生成候选规则，在“纠错样本”里一键采纳。")) + "</div>";
    const saveList = (list, title) => whoDialog(title, "", (by, note) => A.act("/api/custom/save", { custom: list, by, note }, afterMsg));
    const copyList = () => JSON.parse(JSON.stringify(C));
    $("#cuNew").onclick = () => editDialog(null);
    $$("[data-ced]", root).forEach(a => a.onclick = () => editDialog(+a.dataset.ced));
    $$("[data-con]", root).forEach(a => a.onclick = () => { const l = copyList(), u = l[+a.dataset.con]; u.enabled = u.enabled === false; saveList(l, (u.enabled ? "启用 " : "停用 ") + u.id); });
    $$("[data-cdel]", root).forEach(a => a.onclick = () => { const l = copyList(), u = l.splice(+a.dataset.cdel, 1)[0]; saveList(l, "删除 " + u.id); });
    const move = (i, d) => { const l = copyList(); [l[i], l[i + d]] = [l[i + d], l[i]]; saveList(l, "调整顺序"); };
    $$("[data-cup]", root).forEach(a => a.onclick = () => move(+a.dataset.cup, -1));
    $$("[data-cdn]", root).forEach(a => a.onclick = () => move(+a.dataset.cdn, 1));
  }
  function editDialog(idx) {
    const C = S.custom, old = idx === null ? null : C[idx];
    const nid = "U" + (Math.max(0, ...C.map(u => +String(u.id).slice(1) || 0)) + 1);
    const u = old ? JSON.parse(JSON.stringify(old)) : { id: nid, enabled: true, name: "", when: { in: ["log", "popup"], any: [], all: [], none: [], exceptions: [] }, then: { category: "Data-Issue", status: "suspected", brief: "", need: "", rerun: "" }, note: "" };
    const w = u.when, t = u.then;
    const ta = (id, label, val, ph) => '<label><div class="hint">' + label + '</div><textarea class="ta" rows="3" id="' + id + '" placeholder="' + esc(ph || "每行一项") + '">' + esc((val || []).join("\n")) + "</textarea></label>";
    A.dialog(old ? "编辑 " + u.id : "新增自定义规则 " + u.id,
      '<div class="cgrid"><label class="full"><div class="hint">规则名称</div><input class="inp" id="cuName" style="width:100%" value="' + esc(u.name) + '" placeholder="例如：保单被编辑锁定"></label>' +
      '<div class="full"><div class="hint">在哪些文字里找</div>' + Object.keys(M.CUSTOM_SOURCES).map(k => '<label style="margin-right:12px"><input type="checkbox" data-cin="' + k + '"' + ((w.in || ["log", "popup"]).includes(k) ? " checked" : "") + "> " + esc(srcName(k)) + "</label>").join("") + "</div>" +
      ta("cuAny", "出现任一", w.any, "每行一项，例如：Policy is being edited") + ta("cuAll", "还要全部出现（可空）", w.all) + ta("cuNone", "不能出现（可空）", w.none) + ta("cuExc", "异常类型（可空）", w.exceptions, "例如：ElementNotFoundError") +
      '<label><div class="hint">判为</div><select class="sel" id="cuCat" style="width:100%">' + A.catOptions(A.cat(t.category) === M.CATS[t.category] ? t.category : "") + "</select></label>" +
      '<label><div class="hint">判定</div><select class="sel" id="cuSt" style="width:100%"><option value="suspected"' + (t.status !== "confirmed" ? " selected" : "") + '>建议（只是线索）</option><option value="confirmed"' + (t.status === "confirmed" ? " selected" : "") + ">直接确认（证据直接说明原因）</option></select></label>" +
      '<label><div class="hint">重跑建议</div><select class="sel" id="cuRr" style="width:100%"><option value="">按分类默认</option>' + ["go", "fix", "no"].map(k => '<option value="' + k + '"' + (t.rerun === k ? " selected" : "") + ">" + M.PLAN[k] + "</option>").join("") + "</select></label>" +
      '<label><div class="hint">一句话结论（可空）</div><input class="inp" id="cuBrief" style="width:100%" value="' + esc(t.brief) + '"></label>' +
      '<label class="full"><div class="hint">下一步（可空）</div><input class="inp" id="cuNeed" style="width:100%" value="' + esc(t.need) + '"></label>' +
      '<label class="full"><div class="hint">为什么加这条</div><input class="inp" id="cuNote" style="width:100%" value="' + esc(u.note) + '"></label></div><div id="cuTest" class="hint" style="margin-top:8px"></div>',
      [{ t: "取消" }, { t: "试一下", fn: async () => {
        const it = read(); const r = await A.api("/api/custom/test", { item: it }).catch(e => { A.toast(e.message, true); return null; });
        if (r) $("#cuTest").innerHTML = "当前数据里会命中 <b>" + r.n + "</b> 条失败用例" + (r.n ? "：" + r.cases.slice(0, 15).map(c => esc(c.id) + "（现在 " + esc(A.cat(c.now).name) + "）").join("、") : "");
        return false;
      } }, { t: "保存", pri: true, fn: () => {
        const it = read();
        const list = JSON.parse(JSON.stringify(C)); if (old) list[idx] = it; else list.push(it);
        setTimeout(() => whoDialog((old ? "修改 " : "新增 ") + it.id, "", (by, note) => A.act("/api/custom/save", { custom: list, by, note: note || it.note }, afterMsg)), 30);
      } }]);
    $("#dlg").style.width = "720px";
    function read() {
      return { id: u.id, enabled: u.enabled !== false, name: $("#cuName").value.trim(),
        when: { in: $$("[data-cin]").filter(x => x.checked).map(x => x.dataset.cin), any: lines($("#cuAny").value), all: lines($("#cuAll").value), none: lines($("#cuNone").value), exceptions: lines($("#cuExc").value) },
        then: Object.assign({ category: $("#cuCat").value, status: $("#cuSt").value }, $("#cuBrief").value.trim() ? { brief: $("#cuBrief").value.trim() } : {}, $("#cuNeed").value.trim() ? { need: $("#cuNeed").value.trim() } : {}, $("#cuRr").value ? { rerun: $("#cuRr").value } : {}),
        note: $("#cuNote").value.trim(), by: u.by, at: u.at };
    }
  }

  /* ============================== 纠错样本（人工改判自动加入，候选规则一键采纳） ============================== */
  const sgText = sg => !sg ? "" : sg.type === "lexicon" ? "提示词库：“" + sg.item.text + "” → " + A.cat(sg.item.cat).name + (sg.item.system ? "（" + sg.item.system + "）" : "") : "自定义规则：出现 “" + ((sg.item.when || {}).any || []).join("”/“") + "” → " + A.cat((sg.item.then || {}).category).name;
  function corrPage(root) {
    const L = S.corrections, bad = L.filter(x => !x.test.ok).length;
    root.innerHTML = '<div class="card"><div class="card-h"><b>纠错样本 ' + L.length + " 条</b>" + (L.length ? (bad ? '<span class="tag red">' + bad + " 条没判对</span>" : '<span class="tag green">全部判对</span>') : "") + '<span class="hint">人工改判和助手判断不同时自动加入；每次改规则都重新检查。没判对的，采纳候选规则就能补上</span></div>' +
      (L.length ? '<div class="tbl-wrap"><table class="tbl"><thead><tr><th>编号</th><th>来源</th><th>应为</th><th>现在判为</th><th>结果</th><th>原因</th><th>候选规则</th><th>添加人</th><th></th></tr></thead><tbody>' +
        L.map(x => "<tr><td class=\"mono\">" + esc(x.id) + (x.auto ? '<div class="hint">自动</div>' : "") + '</td><td class="nw">' + esc((x.from || {}).case_id || "") + '<div class="hint">' + esc((x.from || {}).run || "") + "</div></td><td>" + A.catTag(x.expect.category) + (x.expect.rule ? '<div class="hint">' + esc(M.RULE_NAMES[x.expect.rule] || x.expect.rule) + "</div>" : "") + "</td><td>" + A.catTag(x.test.got.category) + '<div class="hint">' + esc(x.test.got.rule_name) + '</div></td><td class="nw">' + (x.test.ok ? '<b class="ok">✓ 判对</b>' : '<b class="bad">✗ 判错</b>') + '</td><td class="basis">' + esc(x.reason) + "</td>" +
          '<td class="basis">' + (x.suggest ? esc(sgText(x.suggest)) + (x.adopted ? '<div class="ok">已采纳 ' + esc(x.adopted) + "</div>" : !A.SNAP ? '<div><button class="btn xs pri" data-cxa="' + esc(x.id) + '">一键采纳</button></div>' : "") : '<span class="hint">—</span>') + "</td>" +
          "<td class=\"nw\">" + esc(x.by || "") + '<div class="hint">' + esc(x.at || "") + '</div></td><td class="ops"><a data-cxd="' + esc(x.id) + '" class="red">删除</a></td></tr>').join("") + "</tbody></table></div>"
        : A.emptyBlock("还没有纠错样本", "在分诊页改分类时会自动加入。")) + "</div>";
    $$("[data-cxd]", root).forEach(a => a.onclick = () => A.dialog("删除样本", "删除 " + esc(a.dataset.cxd) + "？", [{ t: "取消" }, { t: "删除", pri: true, fn: () => A.act("/api/corrections/delete", { id: a.dataset.cxd }, "已删除") }]));
    $$("[data-cxa]", root).forEach(b => b.onclick = () => { const x = L.find(y => y.id === b.dataset.cxa);
      A.dialog("采纳候选规则", "<p style=\"margin-top:0\">" + esc(sgText(x.suggest)) + "</p><p class=\"hint\">加进" + (x.suggest.type === "lexicon" ? "提示词库" : "自定义规则") + "后会重新分析全部用例，并检查全部纠错样本。以后同样的报错会直接判对。</p>",
        [{ t: "取消" }, { t: "采纳", pri: true, fn: () => A.ensureWho(() => A.act("/api/corrections/adopt", { id: x.id, by: A.who() }, r => "已采纳为 " + r.adopted + "；" + afterMsg(r))) }]); });
  }

  /* ============================== 修改记录 ============================== */
  function logPage(root) {
    root.innerHTML = '<div class="card"><div class="card-h"><b>规则修改记录</b><span class="hint">保存在 config/rules.json</span></div>' +
      (S.changelog.length ? '<div class="tbl-wrap"><table class="tbl"><thead><tr><th>时间</th><th>修改人</th><th>改了什么</th><th>说明</th></tr></thead><tbody>' + S.changelog.slice().reverse().map(l => '<tr><td class="nw">' + esc(l.at) + '</td><td class="nw">' + esc(l.by || "") + '</td><td class="basis">' + esc(l.what) + '</td><td class="basis">' + esc(l.note || "") + "</td></tr>").join("") + "</tbody></table></div>" : A.emptyBlock("没有记录")) + "</div>";
  }

  /* ============================== Jira 与接口 ============================== */
  function jiraCfgPage(root) {
    const C = S.jira;
    const f = (k, label, ph, note) => '<label class="frow"><span>' + label + '</span><div><input class="inp" style="width:100%" data-c="' + k + '" value="' + esc(Array.isArray(C[k]) ? C[k].join(", ") : C[k] == null ? "" : C[k]) + '" placeholder="' + esc(ph || "") + '">' + (note ? '<div class="hint">' + note + "</div>" : "") + "</div></label>";
    root.innerHTML = '<div class="card"><div class="card-h"><b>Jira 与接口</b><span class="hint">保存在 config/jira.json。账号和 Token 只放本机环境变量：JIRA_BASE_URL、JIRA_EMAIL、JIRA_API_TOKEN（' + (M.jiraEnv ? '<b class="ok">已设置</b>' : '<b class="bad">未设置</b>') + '）</span><span class="sp"></span><button class="btn sm pri" id="cfgSave">保存</button></div>' +
      '<div class="cfg2"><div><h5>连接</h5><label class="frow"><span>Jira 类型</span><div><select class="sel" data-c="deploy"><option value="cloud"' + (C.deploy === "cloud" ? " selected" : "") + '>Jira Cloud</option><option value="dc"' + (C.deploy === "dc" ? " selected" : "") + ">Data Center / Server</option></select></div></label>" +
      f("baseUrl", "Jira 地址", "https://xxx.atlassian.net") + f("rerunUrl", "重跑接口", "http://内网地址/api/rerun", "POST {run, cases:[用例ID]}；留空时复制用例ID") +
      "<h5>字段</h5>" + f("project", "Project Key", "ROTQA") + f("issueType", "Issue Type", "Bug") + f("issueTypeEnv", "环境 / 部署问题用的类型", "Task") +
      f("system", "System 默认值", "NBS", "批次识别出系统（NBS / LAS / Smart / Claims）时用批次的") + f("systemField", "System 字段 ID", "customfield_10xxx") + f("rootCauseField", "Root Cause 字段 ID", "customfield_10xxx", "填了就把分类代码（Environment、Deployment…）写进这个字段") +
      f("components", "默认 Components", "SYSTEM-QA") + f("labels", "默认 Labels", "regression, auto-triage", "另外会自动加 tasig-xxxx 标签：同一报错的单，提交前按它查重") +
      '<label class="frow"><span>Environment 放在</span><div><select class="sel" data-c="envMode"><option value="field"' + (C.envMode === "field" ? " selected" : "") + '>Environment 字段</option><option value="description"' + (C.envMode === "description" ? " selected" : "") + ">Description 最前面</option></select></div></label></div>" +
      "<div><h5>起草</h5>" + f("market", "市场", "HK") + f("titleTpl", "标题模板", "", "{system} {market} {module} {case} {cause}") + f("descTpl", "描述第一句", "", "{env} {system} {module} {case} {problem} {action}") +
      f("highKeywords", "高优先级关键字", "", "逗号分隔") + '<label style="display:flex;gap:8px;align-items:center;margin:4px 0 8px"><input type="checkbox" data-c="maskOnExport"' + (C.maskOnExport ? " checked" : "") + ">导出和提交时再做一次个人信息脱敏</label></div></div></div>";
    $("#cfgSave").onclick = () => {
      const cfg = {};
      $$("[data-c]", root).forEach(el => { const k = el.dataset.c; cfg[k] = el.type === "checkbox" ? el.checked : el.value.trim(); });
      A.act("/api/jira/cfg", { cfg }, "已保存。已有草稿可以点“按最新分诊刷新”更新");
    };
  }

  /* ============================== 设置 ============================== */
  function settingsPage(root) {
    const idle = S.settings.idleMin == null ? 240 : S.settings.idleMin;
    root.innerHTML = '<div class="card"><div class="card-h"><b>设置</b><span class="hint">只保存在这台电脑（workspace/settings.json）</span></div><div style="max-width:560px">' +
      '<label class="frow"><span>复核人</span><div><input class="inp" id="stWho" style="width:100%" value="' + esc(A.who()) + '" placeholder="确认 / 改判时记下的名字"><div class="hint">分诊页的 √ 标识显示这个名字和时间</div></div></label>' +
      '<label class="frow"><span>自动退出</span><div><select class="sel" id="stIdle">' + [[60, "页面全部关掉 1 小时后"], [240, "页面全部关掉 4 小时后（默认）"], [480, "页面全部关掉 8 小时后"], [0, "不自动退出"]].map(([m, t]) => '<option value="' + m + '"' + (+idle === m ? " selected" : "") + ">" + t + "</option>").join("") + '</select><div class="hint">页面开着就不会退出；电脑睡眠、锁屏的时间不算。断开后页面会自动重连</div></div></label>' +
      '<div class="acts-row l"><button class="btn pri" id="stSave">保存</button></div><p class="hint">历史记忆：' + (S.history || 0) + " 条（人工确认过的报错，同样的报错以后直接套用；在证据抽屉里可以对单条“不再套用”）</p></div></div>";
    $("#stSave").onclick = async () => {
      await A.api("/api/settings", { key: "reviewer", value: $("#stWho").value.trim() }).catch(e => A.toast(e.message, true));
      A.act("/api/settings", { key: "idleMin", value: +$("#stIdle").value }, "已保存");
    };
  }

  A.composite("config", [["cats", "分类说明", catsPage], ["rules", "判断规则", rulesPage], ["lexicon", "提示词库", lexPage], ["custom", "自定义规则", customPage],
    ["corrections", "纠错样本", corrPage, () => S.corrections.filter(x => !x.test.ok).length], ["changelog", "修改记录", logPage], ["jira", "Jira 与接口", jiraCfgPage], ["settings", "设置", settingsPage]]);
})();
