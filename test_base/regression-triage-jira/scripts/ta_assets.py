# 测试分析助手的页面（只有这一份）：工作台、失败分诊、重跑分派、Jira、配置。页面只做显示和操作，判断逻辑都在 ta_engine.py。
# 本机服务和分析报告都只从这里取页面；skill 里以前的 assets/ 文件夹已经不用了，电脑上还有的话可以删掉。
# 改页面：直接改下面对应文件的内容。每段写成 r'''…'''[1:-1]，页面代码里不能出现连续三个单引号。
# 升版本：SKILL.md 的 version 和这里的 VERSION 一起改（自检会核对）。
VERSION = "3.5.0"
FILES = {}
FILES["index.html"] = r'''
<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>测试分析助手</title>
<link rel="stylesheet" href="app.css">
</head>
<body>
<div class="app">
  <aside class="side">
    <div class="logo"><i>TA</i>测试分析助手<span class="ver" title="版本">v?</span></div>
    <div class="proj" id="projInfo">正在加载…<small>&nbsp;</small></div>
    <ul class="menu" id="menu"></ul>
    <a class="who" id="whoBtn" title="确认、改判时记下的名字"></a>
    <a class="quit" id="quitBtn" title="关闭本机服务。页面全部关掉一段时间后也会自动退出（电脑睡眠不算）">退出助手</a>
  </aside>
  <div class="body">
    <div class="head"><span class="crumb" id="crumb"></span><span class="right"><span class="ocrbar" id="ocrBar"></span><span>本机运行 · 数据不出本机</span></span></div>
    <main class="content" id="content">
      <div class="page skel"><div class="sk sk-h"></div><div class="sk-row"><div class="sk"></div><div class="sk"></div><div class="sk"></div><div class="sk"></div></div><div class="sk-row"><div class="sk tall"></div><div class="sk tall"></div></div><div class="sk wide"></div><p class="hint">正在加载数据…</p></div>
    </main>
  </div>
</div>
<div class="mask" id="mask"></div>
<div class="drawer" id="drawer"><header><h4 id="drwT"></h4><button class="x" id="drwX">×</button></header><div class="db" id="drwB"></div><footer id="drwF"></footer></div>
<div class="dlg" id="dlg"><header><h4 id="dlgT"></h4><button class="x" id="dlgX">×</button></header><div class="db" id="dlgB"></div><footer id="dlgF"></footer></div>
<div id="toast"></div>
<script src="core.js"></script>
<script src="home.js"></script>
<script src="triage.js"></script>
<script src="rerun.js"></script>
<script src="jira.js"></script>
<script src="config.js"></script>
<script>APP.init();</script>
</body>
</html>

'''[1:-1]
FILES["app.css"] = r'''
:root {
  --side: #0f1b2d; --side-2: #16263d; --side-ink: #a9b6c8; --side-on: #3b82f6;
  --bg: #f2f4f8; --card: #fff; --ink: #1f2937; --ink-2: #4b5563; --muted: #8a94a6;
  --line: #dde2ea; --line-2: #e9edf3; --th: #f6f8fb;
  --pri: #3b82f6; --pri-2: #eef4ff; --ok: #22a06b; --ok-2: #ecf8f2; --warn: #e8a23a; --warn-2: #fdf6ea;
  --err: #e5484d; --err-2: #fdeeee; --gray-2: #f3f4f6;
  --mono: "Cascadia Mono", Consolas, Menlo, monospace;
  --sans: "Microsoft YaHei", "PingFang SC", "Segoe UI", sans-serif;
}
* { box-sizing: border-box; }
html, body { margin: 0; height: 100%; font-family: var(--sans); color: var(--ink); background: var(--bg); font-size: 12px; }
button, input, select, textarea { font: inherit; color: inherit; }
button { cursor: pointer; }
a { color: var(--pri); text-decoration: none; cursor: pointer; }
.red { color: var(--err) !important; } .orange { color: var(--warn); } .ink { color: var(--ink); }
.ok { color: var(--ok); } .bad { color: var(--err); } b.o, .o { color: #c27c0e; }
.sp { flex: 1; }

/* ---------- 框架 ---------- */
.app { display: grid; grid-template-columns: 176px minmax(0, 1fr); height: 100vh; }
.side { background: linear-gradient(180deg, #0f1b2d, #122238 60%, #0f1b2d); color: var(--side-ink); overflow-y: auto; display: flex; flex-direction: column; }
.logo { height: 46px; display: flex; align-items: center; gap: 9px; padding: 0 14px; color: #fff; font-weight: 600; font-size: 14px; letter-spacing: .02em; border-bottom: 1px solid #1f3150; }
.logo i { width: 24px; height: 24px; border-radius: 7px; background: linear-gradient(135deg, #3b82f6, #7c5cff); display: inline-flex; align-items: center; justify-content: center; font-style: normal; font-size: 11px; box-shadow: 0 4px 12px -4px #3b82f6; }
.proj { margin: 10px 10px 6px; background: #ffffff0d; border: 1px solid #ffffff12; border-radius: 8px; padding: 7px 10px; font-size: 11.5px; color: #fff; }
.proj small { display: block; color: var(--side-ink); font-size: 11px; margin-top: 1px; }
.menu { list-style: none; margin: 0; padding: 0 0 16px; }
.menu .grp { padding: 12px 16px 4px; font-size: 11px; color: #64748b; letter-spacing: .04em; }
.menu .it { display: flex; align-items: center; gap: 8px; margin: 1px 8px; padding: 0 10px; height: 32px; cursor: pointer; font-size: 12.5px; border-radius: 7px; }
.menu .it .mi { font-style: normal; width: 16px; text-align: center; opacity: .75; }
.menu .it:hover { background: #ffffff10; color: #fff; }
.menu .it.on { background: linear-gradient(90deg, #3b82f6, #4f8ff7); color: #fff; box-shadow: 0 6px 14px -8px #3b82f6; }
.menu .it .cnt { margin-left: auto; background: var(--err); color: #fff; border-radius: 8px; padding: 0 6px; font-size: 10.5px; line-height: 16px; }
.side .who { display: block; margin: auto 16px 6px; font-size: 12px; color: #94a3b8; cursor: pointer; }
.side .who:hover { color: #fff; }
.side .quit { display: block; margin: 0 16px 14px; font-size: 12px; color: #64748b; cursor: pointer; }
.side .quit:hover { color: #f87171; }

.body { display: flex; flex-direction: column; min-width: 0; height: 100vh; }
.head { height: 40px; background: #fff; display: flex; align-items: center; padding: 0 14px; border-bottom: 1px solid var(--line-2); gap: 12px; }
.crumb { color: var(--muted); display: flex; align-items: center; gap: 6px; }
.crumb b { color: var(--ink); font-weight: 500; }
.crumb .btn.sm { margin-right: 4px; }
.head .right { margin-left: auto; color: var(--muted); font-size: 11.5px; display: flex; gap: 12px; align-items: center; }
.content { flex: 1; overflow-y: auto; padding: 12px 14px; }
.page { max-width: 1680px; margin: 0 auto; }
/* 页面内的步骤页签 */
.ptabs { display: flex; gap: 4px; margin-bottom: 10px; border-bottom: 1px solid var(--line); }
.ptabs button { border: 1px solid transparent; border-bottom: none; background: none; padding: 6px 16px; font-size: 12.5px; color: var(--ink-2); border-radius: 6px 6px 0 0; margin-bottom: -1px; }
.ptabs button.on { background: #fff; border-color: var(--line); color: var(--pri); font-weight: 600; }
.ptabs button i { font-style: normal; background: var(--warn); color: #fff; border-radius: 8px; padding: 0 5px; font-size: 10.5px; margin-left: 5px; font-weight: 400; }

/* 加载骨架 */
.skel { display: grid; gap: 12px; }
.sk { background: linear-gradient(90deg, #e8ecf2 25%, #f3f5f9 50%, #e8ecf2 75%); background-size: 400% 100%; animation: sk 1.4s ease infinite; border-radius: 10px; height: 74px; }
.sk-h { height: 130px; }
.sk.tall { height: 200px; } .sk.wide { height: 120px; }
.sk-row { display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); gap: 12px; }
@keyframes sk { from { background-position: 100% 0; } to { background-position: 0 0; } }

/* 断线重连 */
.offline { position: fixed; inset: 0; z-index: 99; background: rgba(15, 27, 45, .45); backdrop-filter: blur(3px); display: flex; align-items: center; justify-content: center; }
.off-box { background: #fff; border-radius: 14px; padding: 22px 28px; width: min(440px, 90vw); text-align: center; box-shadow: 0 20px 50px -20px #0f1b2d; }
.off-box b { display: block; font-size: 15px; margin: 10px 0 6px; }
.off-box p { color: var(--ink-2); line-height: 1.7; margin: 0 0 14px; }
.off-spin { display: inline-block; width: 26px; height: 26px; border-radius: 50%; border: 3px solid #dbe6fb; border-top-color: var(--pri); animation: spin 1s linear infinite; vertical-align: middle; }
.off-spin.sm { width: 12px; height: 12px; border-width: 2px; margin-right: 6px; }
@keyframes spin { to { transform: rotate(360deg); } }

/* ---------- 卡片、表单 ---------- */
.card { background: var(--card); border-radius: 10px; padding: 10px 12px; margin-bottom: 10px; border: 1px solid var(--line-2); box-shadow: 0 1px 2px rgba(15, 27, 45, .03); }
.card-h { display: flex; align-items: baseline; gap: 8px; margin-bottom: 8px; flex-wrap: wrap; }
.card-h b { font-size: 13px; }
.hint { color: var(--muted); font-size: 11.5px; line-height: 1.55; }
.hint.n, h5 .hint { font-weight: 400; }
.form { display: flex; flex-wrap: wrap; gap: 6px 14px; align-items: center; }
.fi { display: flex; align-items: center; gap: 6px; }
.fi > span { color: var(--ink-2); white-space: nowrap; }
.inp, .sel { height: 26px; border: 1px solid var(--line); border-radius: 6px; padding: 0 7px; background: #fff; min-width: 130px; font-size: 12px; outline: none; }
.inp.xs { height: 22px; min-width: 0; font-size: 11.5px; }
.sel.xs { height: 22px; min-width: 0; max-width: 220px; font-size: 11.5px; padding: 0 3px; border-radius: 5px; }
.sel.todo { border-color: #f3d19e; background: var(--warn-2); }
.sel.plan { font-weight: 500; }
.sel.plan.blue { color: #2563eb; border-color: #c9dbfb; background: #f3f7ff; }
.sel.plan.orange { color: #b26b00; border-color: #f3dcb0; background: #fdf7ec; }
.sel.plan.gray { color: #6b7280; }
.sel.plan.purple { color: #6d28d9; border-color: #ddd0fb; background: #f6f2ff; }
.sel.plan.green { color: #15803d; }
.inp:focus, .sel:focus, textarea:focus { border-color: var(--pri); box-shadow: 0 0 0 3px #3b82f622; }
textarea.ta { width: 100%; border: 1px solid var(--line); border-radius: 6px; padding: 5px 8px; font-family: var(--mono); font-size: 11.5px; outline: none; resize: vertical; line-height: 1.5; }
.btn { height: 26px; padding: 0 11px; border: 1px solid var(--line); background: #fff; border-radius: 6px; font-size: 12px; color: var(--ink-2); display: inline-flex; align-items: center; gap: 5px; white-space: nowrap; }
.btn:hover { color: var(--pri); border-color: #c7d9fb; background: var(--pri-2); }
.btn.pri { background: var(--pri); border-color: var(--pri); color: #fff; }
.btn.pri:hover { background: #5b97f8; border-color: #5b97f8; }
.btn.dang { border-color: #f6c4c5; color: var(--err); }
.btn.sm { height: 23px; padding: 0 9px; font-size: 11.5px; }
.btn.xs { height: 20px; padding: 0 7px; font-size: 11px; border-radius: 5px; }
.btn.lg { height: 34px; padding: 0 18px; font-size: 13px; border-radius: 8px; }
.btn[disabled] { opacity: .5; cursor: not-allowed; }
.bar { display: flex; align-items: center; gap: 6px; margin-bottom: 6px; flex-wrap: wrap; }
.subtabs { display: flex; gap: 14px; border-bottom: 1px solid var(--line-2); margin-bottom: 6px; }
.subtabs button { border: none; background: none; padding: 3px 0; font-size: 12px; color: var(--ink-2); border-bottom: 2px solid transparent; }
.subtabs button.on { color: var(--pri); border-bottom-color: var(--pri); }
.selbar { display: flex; align-items: center; gap: 6px; background: var(--pri-2); border: 1px solid #d6e4fd; border-radius: 8px; padding: 5px 9px; margin-bottom: 8px; position: sticky; top: -12px; z-index: 3; flex-wrap: wrap; }
.acts-row { display: flex; gap: 6px; justify-content: flex-end; border-top: 1px solid var(--line-2); padding-top: 8px; flex-wrap: wrap; }
.acts-row.l { justify-content: flex-start; border: none; padding-top: 6px; }
details > summary { cursor: pointer; color: var(--ink-2); font-size: 12px; }

/* ---------- 表格 ---------- */
.tbl-wrap { overflow: auto; border: 1px solid var(--line-2); border-radius: 8px; }
table.tbl { width: 100%; border-collapse: collapse; font-size: 11.5px; }
.tbl th { background: var(--th); color: var(--muted); font-weight: 600; text-align: left; padding: 6px 7px; border-bottom: 1px solid var(--line-2); white-space: nowrap; position: sticky; top: 0; z-index: 1; }
.tbl td { padding: 5px 7px; border-bottom: 1px solid var(--line-2); vertical-align: middle; line-height: 1.5; }
.tbl tr:hover td { background: #f8fafd; }
.tbl td.mono, .mono { font-family: var(--mono); font-size: 11px; }
.tbl .ops a { margin-right: 8px; white-space: nowrap; }
.tbl .clip, .clip { max-width: 320px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; display: block; }
.tbl tr.sel td { background: #f0f6ff; }
.tbl tr.click { cursor: pointer; }
.tbl th.ck, .tbl td.ck { width: 24px; padding-right: 0; }
.tbl td.nw { white-space: nowrap; }
.tbl td.nm { min-width: 100px; max-width: 200px; word-break: break-all; }
.tbl td.nm2 { min-width: 220px; }
.tbl td.basis { min-width: 240px; }
.tbl.mini th, .tbl.mini td { padding: 3px 6px; }
.empty { text-align: center; color: var(--muted); padding: 22px 10px; }
.empty b { display: block; color: var(--ink-2); font-size: 13px; margin-bottom: 4px; font-weight: 500; }
.num { display: inline-block; min-width: 18px; text-align: center; border-radius: 8px; padding: 0 5px; font-size: 11px; color: #fff; }
.num.o { background: var(--warn); } .num.b { background: var(--pri); }

/* 分诊：顶部小结 */
.tsum { display: flex; align-items: center; gap: 14px; flex-wrap: wrap; margin-top: 8px; padding-top: 8px; border-top: 1px dashed var(--line-2); color: var(--ink-2); }
.tsum b { color: var(--ink); font-size: 13px; }
.tsum-bar { flex: 0 0 220px; height: 8px; border-radius: 99px; background: #eef1f6; display: flex; gap: 2px; overflow: hidden; }
.tsum-bar i { display: block; height: 100%; }
.tsum-bar i.a, .lg.a, .lgd i.a { background: var(--ok); } .tsum-bar i.q, .lg.q, .lgd i.q { background: var(--warn); }
.lg { display: inline-block; width: 9px; height: 9px; border-radius: 3px; margin-right: 5px; vertical-align: -1px; }
/* 分诊：分类汇总行 → 展开后的原因组和用例 */
.tbl.cat tr.crow { cursor: pointer; }
.tbl.cat tr.crow td { padding: 8px 7px; vertical-align: middle; }
.tbl.cat tr.crow td:first-child { box-shadow: inset 3px 0 0 var(--c); }
.tbl.cat tr.crow.open td { background: #f4f7fb; border-bottom-color: #e3e9f1; }
.tbl.cat td.fold { color: var(--ink-2); width: 24px; text-align: center; }
.tbl.cat tr.cdet > td { padding: 0 0 10px 24px; background: #f7f9fc; }
.cbox { border-left: 2px solid var(--c, #c6dbfb); padding: 4px 0 0 10px; }
.cbar { padding: 4px 0 6px; }
.cbar a { margin-right: 14px; font-size: 11.5px; }
table.inner { background: #fff; border: 1px solid var(--line-2); border-radius: 8px; overflow: hidden; }
table.inner th { position: static; }
.tbl tr.q td:first-child { box-shadow: inset 3px 0 0 var(--warn); }
.tbl tr.gm td { background: #fbfcfe; }
.tbl tr.grep td { background: #fff; }
.gfold { display: inline-block; width: 16px; color: var(--ink-2); }
.gline { display: inline-block; width: 16px; height: 10px; border-left: 1px solid #cbd5e1; border-bottom: 1px solid #cbd5e1; margin: 0 2px 3px 6px; vertical-align: middle; }
.gcount { display: inline-block; margin-left: 6px; font-size: 10.5px; line-height: 16px; padding: 0 6px; border-radius: 99px; background: #eef2ff; color: #4f46e5; white-space: nowrap; }
.ranges { font-family: var(--mono); font-size: 10.5px; }
/* 同一原因合成一行摘要 */
.tbl tr.grep td { background: #fbfcff; }
.gn { display: inline-flex; align-items: center; justify-content: center; min-width: 26px; height: 20px; padding: 0 6px; border-radius: 99px; background: #eef2ff; color: #4f46e5; font-weight: 600; font-size: 11.5px; }
.gsum { color: var(--ink); line-height: 1.5; }
.gsum b { font-family: var(--mono); font-weight: 600; color: #4338ca; margin-right: 4px; }
.gids { max-width: 420px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-family: var(--mono); font-size: 10.5px; }
.gids a { font-family: var(--sans); margin-left: 4px; }
.rrc { display: flex; align-items: center; gap: 6px; }
.btn.rr1 { white-space: nowrap; }
.short { color: var(--ink); font-weight: 500; }
.idc .mono { font-weight: 600; }
.pic { font-style: normal; font-size: 10px; margin-left: 2px; padding: 0 3px; border-radius: 3px; background: #eef2f7; color: var(--ink-2); }
tr.ghead td { background: #f6f8fc; }
.tbl.dsp tr.gfirst td { border-top: 1px solid #e1e7ef; }
.tbl.dsp td[rowspan] { background: #fbfcfe; vertical-align: top; }

/* ---------- 标签 ---------- */
.tag { display: inline-block; font-size: 11px; line-height: 17px; padding: 0 6px; border-radius: 5px; border: 1px solid; white-space: nowrap; vertical-align: middle; }
.tag.xs { font-size: 10.5px; line-height: 15px; padding: 0 4px; }
.tag.blue { color: #2563eb; background: var(--pri-2); border-color: #d6e4fd; }
.tag.green { color: #15803d; background: var(--ok-2); border-color: #cdeedd; }
.tag.orange { color: #b26b00; background: var(--warn-2); border-color: #f5e2bd; }
.tag.red { color: var(--err); background: var(--err-2); border-color: #f9d3d4; }
.tag.gray { color: var(--muted); background: var(--gray-2); border-color: #e5e7eb; }
.tag.purple { color: #6d28d9; background: #f5f1ff; border-color: #e1d6fd; }
.tag i.by { font-style: normal; font-size: 9.5px; margin-left: 4px; opacity: .8; }
/* 分类：颜色来自 config/categories.json */
.ctag { display: inline-flex; align-items: center; gap: 5px; font-size: 11px; line-height: 18px; padding: 0 7px 0 6px; border-radius: 99px; white-space: nowrap; vertical-align: middle; color: var(--c); background: color-mix(in srgb, var(--c) 10%, #fff); border: 1px solid color-mix(in srgb, var(--c) 28%, #fff); font-weight: 500; }
.ctag::before { content: ""; width: 6px; height: 6px; border-radius: 50%; background: var(--c); }
/* 判定等级 */
.lv { display: inline-flex; align-items: center; gap: 5px; white-space: nowrap; font-size: 11px; color: var(--ink-2); margin-left: 4px; }
.lv::before { content: ""; width: 7px; height: 7px; border-radius: 50%; background: var(--c); box-shadow: 0 0 0 3px color-mix(in srgb, var(--c) 18%, transparent); }
/* 复核：√ 复核人 时间 */
.rv { display: inline-flex; align-items: center; gap: 4px; white-space: nowrap; color: #15803d; font-size: 11px; }
.rv i { font-style: normal; width: 15px; height: 15px; border-radius: 50%; background: var(--ok); color: #fff; display: inline-flex; align-items: center; justify-content: center; font-size: 10px; }
.rv small { color: var(--muted); font-size: 10.5px; }
/* 编号 */
.seq { display: inline-block; min-width: 22px; text-align: center; font-family: var(--mono); font-size: 11px; color: var(--ink); background: #eef1f6; border-radius: 5px; padding: 0 4px; line-height: 18px; }
.seq sup { font-size: 9px; color: var(--warn); }
.mtag { display: inline-block; font-size: 10px; line-height: 14px; padding: 0 4px; border-radius: 3px; margin-left: 4px; color: var(--c); border: 1px solid color-mix(in srgb, var(--c) 35%, #fff); background: color-mix(in srgb, var(--c) 8%, #fff); vertical-align: 1px; }
.pill { display: inline-block; padding: 1px 9px; border-radius: 99px; background: #fff; color: #1e3a8a; font-weight: 600; font-size: 11.5px; }
.pill.sm { background: #eef4ff; color: #1d4ed8; font-size: 11px; padding: 0 7px; }
.pill.ghost { background: #ffffff1f; color: #dbe7ff; border: 1px solid #ffffff33; font-weight: 400; }

/* ---------- 统计卡片（导入页） ---------- */
.kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(120px, 1fr)); gap: 6px; margin-bottom: 8px; }
.kpi { background: #fff; border-radius: 8px; padding: 7px 11px; border: 1px solid var(--line-2); border-left: 3px solid var(--c, var(--pri)); text-align: left; }
.kpi b { display: block; font-size: 17px; font-weight: 600; color: var(--ink); }
.kpi span { color: var(--muted); font-size: 11.5px; }

/* ---------- 抽屉、对话框 ---------- */
.mask { position: fixed; inset: 0; background: rgba(15, 27, 45, .38); z-index: 40; display: none; }
.mask.open { display: block; }
.drawer { position: fixed; top: 0; right: 0; bottom: 0; width: min(820px, 96vw); background: #fff; z-index: 41; transform: translateX(100%); transition: transform .22s; display: flex; flex-direction: column; box-shadow: -8px 0 30px rgba(15, 27, 45, .14); }
.drawer.open { transform: none; }
.drawer header, .dlg header { padding: 10px 14px; border-bottom: 1px solid var(--line-2); display: flex; align-items: center; gap: 8px; }
.drawer header h4, .dlg header h4 { margin: 0; font-size: 13px; font-weight: 600; display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
.drawer header .x, .dlg header .x { margin-left: auto; border: none; background: none; font-size: 18px; color: var(--muted); }
.drawer .db { flex: 1; overflow-y: auto; padding: 10px 14px; }
.drawer footer, .dlg footer { padding: 8px 14px; border-top: 1px solid var(--line-2); display: flex; gap: 6px; justify-content: flex-end; align-items: center; }
.dlg { position: fixed; left: 50%; top: 8vh; transform: translateX(-50%); width: min(640px, 94vw); max-height: 84vh; background: #fff; border-radius: 12px; z-index: 42; display: none; flex-direction: column; box-shadow: 0 24px 60px -24px #0f1b2d; }
.dlg.open { display: flex; }
.dlg .db { padding: 12px 14px; overflow-y: auto; line-height: 1.6; }

.sec { margin-bottom: 14px; }
.sec > h5 { margin: 0 0 6px; font-size: 12.5px; color: var(--ink); font-weight: 600; display: flex; gap: 6px; align-items: center; flex-wrap: wrap; }
.sn { width: 18px; height: 18px; border-radius: 50%; background: var(--pri); color: #fff; font-size: 11px; display: inline-flex; align-items: center; justify-content: center; }
.logbox { margin: 0; padding: 8px 10px; font-family: var(--mono); font-size: 11px; white-space: pre-wrap; word-break: break-word; max-height: 360px; overflow: auto; line-height: 1.55; background: #0f1b2d; color: #d5deea; border-radius: 8px; }
.logbox mark { background: #fde68a; color: #111; }
.logbox.loading { color: #8a94a6; }
.lb-sys { display: block; white-space: pre-wrap; background: #1e2f4a; border-left: 3px solid #fbbf24; padding: 5px 8px; margin: -2px 0 8px; border-radius: 4px; color: #fff; }
.lb-sys b { display: block; font-family: var(--sans); font-size: 11px; color: #fbbf24; font-weight: 500; }
.kv { display: grid; grid-template-columns: 76px minmax(0, 1fr); gap: 6px 12px; font-size: 12px; margin: 0; }
.kv dt { color: var(--muted); padding-top: 1px; }
.kv dd { margin: 0; word-break: break-word; }
.kv .why { color: var(--ink-2); margin-top: 2px; }
.kv ul { margin: 4px 0; padding-left: 18px; color: var(--ink-2); }
.kvrow { display: flex; gap: 6px; margin-top: 4px; flex-wrap: wrap; }
.hist { display: inline-flex; gap: 3px; margin-left: 8px; vertical-align: middle; }
.hist i { width: 10px; height: 10px; border-radius: 3px; background: #cbd5e1; }
.hist i.pass { background: var(--ok); } .hist i.fail { background: var(--err); }
.ev { border: 1px solid var(--line-2); border-radius: 6px; margin: 6px 0; }
.ev .eh { padding: 5px 9px; background: var(--th); font-size: 11.5px; color: var(--ink-2); }
.ev pre { margin: 0; padding: 6px 9px; font-family: var(--mono); font-size: 11px; white-space: pre-wrap; word-break: break-word; max-height: 240px; overflow: auto; line-height: 1.5; }
mark { background: #fde68a; padding: 0 1px; border-radius: 2px; }
.verdict { border: 1px solid #d6e4fd; background: var(--pri-2); border-radius: 7px; padding: 6px 10px; line-height: 1.6; font-size: 12px; margin: 6px 0; }
.verdict.sus { border-color: #f5e2bd; background: var(--warn-2); }
.verdict.err { border-color: #f9d3d4; background: var(--err-2); color: var(--err); }
.verdict.info { border-color: #e5e9f0; background: #f8fafc; }
/* 截图 */
.shots { display: flex; gap: 8px; flex-wrap: wrap; }
.shot { width: 150px; border: 1px solid var(--line-2); border-radius: 7px; padding: 4px; background: #fff; }
.shot img { width: 100%; height: 88px; object-fit: cover; object-position: top left; cursor: zoom-in; display: block; border-radius: 4px; }
.shot .hint { word-break: break-all; line-height: 1.35; margin-top: 3px; }
.shot.add { display: flex; align-items: center; justify-content: center; height: 116px; border-style: dashed; color: var(--ink-2); text-align: center; cursor: pointer; font-size: 11.5px; }
.shot.add:hover { border-color: var(--pri); color: var(--pri); }
.see2 { display: grid; grid-template-columns: 1fr 1fr; gap: 6px; }
.see-f { margin: 0; border: 1px solid var(--line-2); border-radius: 6px; padding: 3px; background: #fff; }
.see-img { position: relative; line-height: 0; }
.see-img img { width: 100%; cursor: zoom-in; }
.see-box { position: absolute; border: 2px solid var(--err); border-radius: 2px; pointer-events: none; }
.see-cell { position: absolute; background: rgba(229, 72, 77, .22); pointer-events: none; }
.see-f figcaption { font-size: 11px; color: var(--muted); margin-top: 3px; line-height: 1.4; }

/* ---------- 导入 ---------- */
.imp2 { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1.3fr); gap: 8px; }
.drop { border: 1.5px dashed #c3cad6; border-radius: 8px; padding: 12px; text-align: center; color: var(--ink-2); background: #fafcff; display: flex; flex-direction: column; justify-content: center; gap: 3px; }
.drop.over { border-color: var(--pri); background: var(--pri-2); }
.drop b { font-size: 12.5px; color: var(--ink); }
.map { display: grid; grid-template-columns: repeat(auto-fill, minmax(240px, 1fr)); gap: 6px 18px; }
.map label { display: grid; grid-template-columns: 96px minmax(0, 1fr); align-items: center; gap: 6px; }
.map label span { color: var(--ink-2); }
.map label span i { color: var(--err); font-style: normal; }
.map .sel { min-width: 0; width: 100%; }
.urlrow { display: flex; gap: 6px; margin-bottom: 8px; padding: 7px 9px; border: 1px solid #d6e4fd; background: var(--pri-2); border-radius: 8px; }
.urlrow .urlh { white-space: nowrap; align-self: center; color: var(--ink); }
.urlrow textarea.ta { flex: 1; min-width: 0; resize: vertical; min-height: 26px; }
.urlrow a.nw { align-self: center; }
.runs .pr { display: flex; align-items: center; gap: 6px; }
.runs .pr .hb { flex: 1; }

/* ---------- 分派 ---------- */
.dispatch { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 8px; margin-bottom: 10px; }
.dp { border: 1px solid var(--line-2); border-radius: 10px; padding: 9px 12px; background: #fff; text-align: left; }
.dp:hover { border-color: #c7d9fb; }
.dp.on { border-color: var(--pri); box-shadow: 0 0 0 3px #3b82f61f; background: #f7faff; }
.dp.zero { opacity: .55; }
.dp-h { display: flex; align-items: baseline; gap: 6px; margin-bottom: 4px; }
.dp-h .num { font-size: 20px; font-weight: 600; color: var(--ink); margin-left: auto; background: none; }
.dp-cats { display: flex; flex-wrap: wrap; gap: 4px 8px; color: var(--ink-2); }

/* ---------- Jira ---------- */
.jlay { display: grid; grid-template-columns: 220px minmax(0, 1fr); gap: 10px; align-items: start; }
.jlist { padding: 6px; max-height: calc(100vh - 200px); overflow-y: auto; margin: 0; }
.ji { display: flex; align-items: center; gap: 5px; padding: 6px; border-radius: 6px; cursor: pointer; border-bottom: 1px solid var(--line-2); }
.ji:hover { background: #f5f7fa; }
.ji.on { background: var(--pri-2); box-shadow: inset 3px 0 0 var(--pri); }
.ji .mono { font-weight: 600; color: var(--ink); }
.jform { margin: 0; min-width: 0; }
.jchk { display: grid; gap: 4px; margin: 6px 0 8px; }
.flow { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 10px; }
.step { border: 1px solid var(--line-2); border-radius: 10px; padding: 10px 12px; background: var(--th); display: flex; flex-direction: column; }
.step h6 { margin: 0 0 6px; font-size: 13px; font-weight: 600; display: flex; align-items: center; gap: 8px; }
.step p { margin: 0 0 6px; color: var(--ink-2); line-height: 1.6; flex: 1; }
.step .n { display: inline-grid; place-items: center; width: 20px; height: 20px; border-radius: 50%; font-size: 11px; color: #fff; background: var(--muted); }
.step .n.auto { background: var(--ok); } .step .n.you { background: var(--pri); } .step .n.later { background: var(--muted); }
@media (max-width: 900px) { .flow { grid-template-columns: minmax(0, 1fr); } }
.jc { font-size: 12px; padding: 4px 9px; border-radius: 6px; display: flex; gap: 6px; align-items: center; }
.jc.err { background: var(--err-2); color: var(--err); }
.jc.sus { background: var(--warn-2); color: #8a5a00; cursor: pointer; }
.jc.dup { background: #f4f6fa; color: var(--ink-2); }
.frow { display: grid; grid-template-columns: 120px minmax(0, 1fr); gap: 8px; align-items: start; margin-bottom: 7px; }
.frow > span { padding-top: 4px; color: var(--ink-2); }
.fgrid { display: grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 0 14px; }
.cfg2 { display: grid; grid-template-columns: repeat(auto-fit, minmax(400px, 1fr)); gap: 0 24px; }
.cfg2 h5 { margin: 6px 0 8px; font-size: 12.5px; }
table.ptbl { width: 100%; border-collapse: collapse; font-size: 12px; margin-bottom: 8px; border: 1px solid var(--line-2); }
.ptbl tr.ph td { background: #f1f5fb; font-weight: 600; color: var(--ink); padding: 5px 8px; border-top: 1px solid #e1e7ef; }
.ptbl th.pk { width: 120px; background: var(--th); color: var(--ink-2); font-weight: 500; text-align: left; vertical-align: top; padding: 4px 8px; border-bottom: 1px solid var(--line-2); }
.ptbl td.pv { padding: 4px 8px; border-bottom: 1px solid var(--line-2); vertical-align: top; word-break: break-word; }
.ptbl td.pv.pre { white-space: pre-wrap; }
.ptbl td.wiki { padding: 6px 10px; line-height: 1.6; }
.wiki p { margin: 2px 0; } .wiki ul { margin: 2px 0; padding-left: 18px; } .wiki h4 { margin: 8px 0 4px; font-size: 12.5px; }
.wiki pre { background: #f5f7fa; padding: 6px; font-size: 11px; white-space: pre-wrap; margin: 2px 0; max-height: 200px; overflow: auto; }
.wiki img.pimg { max-width: 240px; max-height: 140px; border: 1px solid var(--line-2); margin: 2px 6px 2px 0; cursor: zoom-in; vertical-align: top; }
.seg { display: inline-flex; border: 1px solid var(--pri); border-radius: 6px; overflow: hidden; }
.seg button { border: none; background: #fff; color: var(--pri); height: 23px; padding: 0 10px; font-size: 11.5px; }
.seg button.on { background: var(--pri); color: #fff; }
.seg button[disabled] { color: #c0c4cc; cursor: not-allowed; }

/* ---------- 配置 ---------- */
pre.json { max-height: calc(100vh - 260px); overflow: auto; margin: 0; padding: 8px 10px; background: #f7f9fc; border: 1px solid var(--line-2); border-radius: 6px; font-size: 12px; white-space: pre-wrap; word-break: break-all; }
.cu { border: 1px solid var(--line-2); border-radius: 8px; padding: 8px 10px; margin-bottom: 8px; }
.cu.off { opacity: .55; }
.cu .cu-h { display: flex; gap: 8px; align-items: center; }
.cu .cond { font-size: 12px; color: var(--muted); margin-top: 4px; line-height: 1.7; }
.cu .cond code, .tbl code { background: #f2f4f7; padding: 0 4px; border-radius: 3px; color: #333; font-family: var(--mono); font-size: 11px; }
.cgrid { display: grid; grid-template-columns: 1fr 1fr; gap: 8px 12px; }
.cgrid label > div:first-child { margin-bottom: 3px; }
.cgrid .full { grid-column: 1 / -1; }
.catg { display: grid; grid-template-columns: repeat(auto-fill, minmax(300px, 1fr)); gap: 10px; }
.catc { border: 1px solid var(--line-2); border-top: 3px solid var(--c); border-radius: 10px; padding: 9px 11px; background: linear-gradient(180deg, color-mix(in srgb, var(--c) 5%, #fff), #fff 40%); }
.catc-h { display: flex; gap: 6px; align-items: center; margin-bottom: 6px; }
.catc-b { color: var(--ink-2); line-height: 1.6; margin-top: 4px; }
.catc-b b { display: inline-block; min-width: 58px; color: var(--ink); font-weight: 500; }
.catc-f { display: flex; gap: 10px; flex-wrap: wrap; margin-top: 6px; color: var(--muted); font-size: 11.5px; align-items: center; }
.ocrbar { font-size: 12px; color: var(--muted); display: inline-flex; align-items: center; }
.head .snap { color: var(--ink-2); }

/* 判断规则：紧凑表格 */
.rt-note { background: #fdf8ee; border: 1px solid #f5e6c6; color: #7a5200; border-radius: 7px; padding: 6px 10px; margin: 0 0 8px; line-height: 1.6; font-size: 12px; }
.rt-note code { background: #fff2d6; font-family: var(--mono); padding: 0 3px; border-radius: 3px; }
.rt-wrap { max-height: calc(100vh - 230px); }
table.rt { table-layout: fixed; width: 100%; min-width: 980px; }
table.rt td { padding: 5px 6px; border-right: 1px solid var(--line-2); vertical-align: top; }
table.rt td:last-child { border-right: none; }
table.rt tr.rg td { background: #f1f5fb; color: var(--ink); font-weight: 600; font-size: 12.5px; padding: 6px 8px; border-top: 1px solid #e1e7ef; position: sticky; top: 28px; z-index: 1; }
table.rt tr.rg td a { font-weight: 400; margin-left: 10px; font-size: 11.5px; }
table.rt tr.chg td:first-child { box-shadow: inset 3px 0 0 var(--warn); }
.tbl tr.off td { opacity: .5; }
.rt-no { white-space: nowrap; }
.rt-no .mono { display: block; font-size: 12px; }
.rt-sub { display: inline-block; min-width: 64px; color: var(--muted); font-size: 11px; margin-right: 4px; }
.rt-kws { line-height: 1.9; }
.rt-kws + .rt-kws { border-top: 1px solid var(--line-2); margin-top: 3px; padding-top: 2px; }
.rt-fix { color: var(--ink-2); }
.rt-nums { display: flex; gap: 12px; flex-wrap: wrap; }
.rt-nums .inp { width: 70px; min-width: 0; }
.rt-chg { color: #166534; background: #dcfce7; padding: 0 3px; border-radius: 2px; }
.rt-st { margin-left: 5px; font-size: 11px; color: var(--muted); }
.rt-st.c { color: var(--ok); } .rt-st.s { color: #c27c0e; } .rt-st.k { color: #c2410c; }
.rt-n { text-align: right; font-family: var(--mono); color: var(--ink); font-weight: 600; }
.kw { display: inline-block; font-family: var(--mono); font-size: 11px; line-height: 16px; padding: 0 5px; margin: 1px 4px 1px 0; border-radius: 3px; background: var(--gray-2); border: 1px solid #e5e7eb; color: var(--ink); word-break: break-all; }
.kw i { font-style: normal; color: var(--muted); margin-right: 1px; }
.kw.add { background: #dcfce7; border-color: #bbf7d0; color: #166534; }
.kw.del { background: #fdeeee; border-color: #f9d3d4; color: #b42318; text-decoration: line-through; }
.kw.hit { outline: 2px solid #fcd34d; }

#toast { position: fixed; left: 50%; top: 14px; transform: translateX(-50%); background: #fff; border: 1px solid #cdeedd; color: #15803d; padding: 8px 16px; border-radius: 8px; box-shadow: 0 8px 24px -10px rgba(15, 27, 45, .3); opacity: 0; pointer-events: none; transition: opacity .2s; z-index: 120; font-size: 12px; }
#toast.show { opacity: 1; }
#toast.err { color: var(--err); border-color: #f9d3d4; }
/* 图形的悬停提示 */
#tip { position: fixed; z-index: 110; pointer-events: none; background: #0f1b2d; color: #e5edf8; font-size: 11.5px; line-height: 1.55; padding: 6px 9px; border-radius: 7px; max-width: 320px; opacity: 0; transition: opacity .12s; box-shadow: 0 8px 24px -10px #0f1b2d; }
#tip.show { opacity: 1; }

/* ================= 工作台 ================= */
.dash { margin-bottom: 12px; }
.db-n { font-variant-numeric: normal; }
/* 顶部：结论 + 仪表 */
.hero { position: relative; display: grid; grid-template-columns: minmax(0, 1.25fr) minmax(0, 1fr); gap: 18px; padding: 20px 22px; border-radius: 16px; color: #fff; overflow: hidden; margin-bottom: 12px;
  background: radial-gradient(700px 300px at 100% 0, #4f46e566, transparent 60%), radial-gradient(600px 280px at 0 100%, #0ea5e955, transparent 60%), linear-gradient(135deg, #0f1b2d, #17305a 55%, #1d3f78); box-shadow: 0 18px 40px -26px #0f1b2d; }
.hero::before { content: ""; position: absolute; inset: 0; pointer-events: none; background-image: linear-gradient(#ffffff0d 1px, transparent 1px), linear-gradient(90deg, #ffffff0d 1px, transparent 1px); background-size: 28px 28px; -webkit-mask: radial-gradient(circle at 70% 30%, #000, transparent 70%); mask: radial-gradient(circle at 70% 30%, #000, transparent 70%); }
.hero > * { position: relative; }
.hero-k { display: flex; gap: 6px; align-items: center; flex-wrap: wrap; }
.hero .hint-l { color: #a9bddb; font-size: 11.5px; margin-left: 4px; }
.hero h2 { margin: 8px 0 4px; font-size: 20px; font-weight: 600; letter-spacing: .01em; }
.hero-h { margin: 0 0 14px; color: #d4e0f2; line-height: 1.7; font-size: 12.5px; max-width: 720px; }
.hero-f { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 10px; }
.hf { background: #ffffff12; border: 1px solid #ffffff1f; border-radius: 12px; padding: 9px 12px; cursor: pointer; transition: background .2s, transform .2s; }
.hf:hover { background: #ffffff1f; transform: translateY(-1px); }
.hf b { display: block; font-size: 24px; font-weight: 600; line-height: 1.2; }
.hf b.r { color: #fda4af; } .hf b.o { color: #fcd34d; } .hf b.g { color: #86efac; }
.hf span { color: #b9c9e2; font-size: 11.5px; }
.hf .dl { display: block; margin-top: 2px; }
.dl { font-size: 11px; color: #b9c9e2; white-space: nowrap; }
.dl.up { color: #86efac; } .dl.down { color: #fda4af; }
.hero-g { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 8px; align-items: center; }
.gauge { position: relative; text-align: center; background: #ffffff0d; border: 1px solid #ffffff1a; border-radius: 14px; padding: 10px 6px 10px; cursor: default; }
.gauge[data-go] { cursor: pointer; }
.gauge[data-go]:hover { background: #ffffff17; }
.gauge svg { width: 100%; max-width: 150px; display: block; margin: 0 auto; }
.g-bg { fill: none; stroke: #ffffff1f; stroke-width: 10; stroke-linecap: round; }
.g-fg { fill: none; stroke-width: 10; stroke-linecap: round; transition: stroke-dasharray 1.4s cubic-bezier(.2, .8, .2, 1); filter: drop-shadow(0 0 6px currentColor); }
.g-tick line { stroke: #ffffff40; stroke-width: 1.2; }
.g-v { margin-top: -30px; font-size: 24px; font-weight: 600; }
.g-v small { font-size: 12px; color: #b9c9e2; margin-left: 1px; }
.g-l { color: #dbe6f6; font-size: 12px; margin-top: 2px; }
.g-s { color: #a9bddb; font-size: 11px; margin-top: 3px; display: flex; gap: 6px; justify-content: center; flex-wrap: wrap; }
/* 顶部周期统计 */
.hero .seg { border-color: #ffffff33; background: #ffffff0d; border-radius: 99px; }
.hero .seg button { background: transparent; color: #c7d5ec; height: 24px; padding: 0 12px; font-size: 11.5px; transition: background .2s, color .2s; }
.hero .seg button:hover { color: #fff; }
.hero .seg button.on { background: #fff; color: #17305a; font-weight: 600; }
.hero .seg + .seg { margin-left: 4px; }
.hero h2 .h2-s { font-size: 12px; font-weight: 400; color: #a9bddb; margin-left: 10px; letter-spacing: 0; }
.hero-h b { color: #fff; font-weight: 600; }
.mix { margin-top: 12px; }
.mix-b { display: flex; gap: 2px; height: 8px; border-radius: 99px; overflow: hidden; background: #ffffff14; }
.mix-b i { min-width: 3px; }
.mix-l { display: flex; flex-wrap: wrap; gap: 4px 14px; margin-top: 7px; color: #c7d5ec; font-size: 11.5px; }
.mix-l span { display: inline-flex; align-items: center; gap: 5px; }
.mix-l i { width: 8px; height: 8px; border-radius: 2px; }
.mix-l b { color: #fff; font-weight: 600; }
.hero-t { grid-column: 1 / -1; display: grid; grid-template-columns: auto repeat(3, minmax(0, 1fr)); gap: 8px; align-items: stretch; border-top: 1px solid #ffffff1a; padding-top: 12px; }
.ht-h { color: #a9bddb; font-size: 11.5px; align-self: center; padding-right: 6px; }
.ht { display: grid; grid-template-columns: 20px minmax(0, 1fr) auto; gap: 8px; align-items: center; background: #ffffff0f; border: 1px solid #ffffff1a; border-radius: 10px; padding: 7px 10px; cursor: pointer; transition: background .2s; }
.ht:hover { background: #ffffff1c; }
.ht-r { width: 20px; height: 20px; border-radius: 6px; background: #ffffff1f; display: inline-flex; align-items: center; justify-content: center; font-size: 11px; font-weight: 600; }
.ht-t { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; display: flex; align-items: center; gap: 6px; }
.ht-t i { width: 8px; height: 8px; border-radius: 2px; flex: none; }
.ht-n { color: #b9c9e2; font-size: 11px; white-space: nowrap; }
.ht-n b { color: #fff; font-size: 13px; }
/* 批次详情条：说明下面的卡片是哪一批 */
.bbar { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; background: #fff; border: 1px solid var(--line-2); border-left: 3px solid var(--pri); border-radius: 10px; padding: 8px 12px; margin-bottom: 12px; }
.bbar .bb-k { color: var(--muted); font-size: 11.5px; }
.bbar b { font-size: 13.5px; }
.bbar .sel.sm { height: 25px; max-width: 240px; }
.ins-h { margin: 0 0 9px; line-height: 1.7; color: var(--ink); font-weight: 500; }
@media (max-width: 1280px) { .hero-t { grid-template-columns: 1fr; } }
.empty-hero { grid-template-columns: 1fr; }
.flow3 { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 10px; margin: 4px 0 16px; }
.flow3 > div { background: #ffffff12; border: 1px solid #ffffff1f; border-radius: 12px; padding: 10px 12px; font-weight: 600; }
.flow3 b { display: inline-flex; width: 22px; height: 22px; border-radius: 50%; background: #3b82f6; align-items: center; justify-content: center; margin-right: 8px; font-size: 12px; }
.flow3 span { display: block; color: #b9c9e2; font-weight: 400; font-size: 11.5px; margin-top: 4px; }

/* 卡片网格 */
.db-grid { display: grid; gap: 12px; grid-template-columns: repeat(12, minmax(0, 1fr)); }
.db-grid > .db-card { grid-column: span 4; }
.db-grid > .db-card.ins, .db-grid > .db-card.dist { grid-column: span 6; }
.db-grid > .db-card.wide { grid-column: span 12; }
.db-card { background: #fff; border: 1px solid var(--line-2); border-radius: 14px; padding: 13px 15px; position: relative; min-width: 0; box-shadow: 0 1px 2px rgba(15, 27, 45, .03), 0 10px 26px -22px #1b3a6b66; transition: box-shadow .2s, transform .2s; }
.db-card:hover { box-shadow: 0 1px 2px rgba(15, 27, 45, .04), 0 16px 34px -22px #1b3a6b88; }
.db-anim .db-card, .db-anim .hero { animation: db-rise .6s cubic-bezier(.2, .8, .2, 1) both; animation-delay: var(--d, 0s); }
@keyframes db-rise { from { opacity: 0; transform: translateY(10px); } }
.db-h { display: flex; align-items: center; gap: 8px; margin-bottom: 11px; }
.db-h b { font-size: 13px; color: var(--ink); }
.db-tag { font-size: 10.5px; color: var(--muted); border: 1px solid var(--line-2); border-radius: 99px; padding: 0 7px; }
.db-empty { padding: 18px 0; text-align: center; }
.lgd { color: var(--muted); font-size: 11px; display: inline-flex; align-items: center; gap: 4px; }
.lgd i { display: inline-block; width: 9px; height: 9px; border-radius: 2px; margin-left: 8px; }
.lgd i.p { background: #dfe7f1; } .lgd i.f { background: linear-gradient(90deg, #e5484d, #6a5ae0, #f0883e); }
[data-go] { cursor: pointer; }

/* 分析洞察 */
.spark-i { font-style: normal; color: #7c5cff; margin-right: 6px; }
.ins { background: linear-gradient(160deg, #f7f5ff, #fff 55%); }
.ins-l { list-style: none; margin: 0; padding: 0; display: grid; gap: 7px; }
.ins-l li { display: grid; grid-template-columns: 22px minmax(0, 1fr); gap: 8px; align-items: start; line-height: 1.6; color: var(--ink); padding: 6px 8px; border-radius: 9px; background: #ffffffb3; border: 1px solid #eceafb; }
.ins-l li i { font-style: normal; width: 22px; height: 22px; border-radius: 7px; display: inline-flex; align-items: center; justify-content: center; background: #ede9fe; color: #6d28d9; font-size: 12px; }
.ins-l li.k-dev i { background: #fde8e8; color: #e5484d; } .ins-l li.k-new i { background: #fff1e6; color: #f0883e; }
.ins-l li.k-persist i { background: #f3e8ff; color: #7c3aed; } .ins-l li.k-rerun i { background: #e0f2fe; color: #0284c7; }
.ins-l li.k-prev i { background: #eef2f7; color: #475569; } .ins-l li.k-flaky i { background: #fef3c7; color: #b45309; }

/* 失败原因分布 */
.dist-b { display: grid; grid-template-columns: 150px minmax(0, 1fr); gap: 16px; align-items: center; }
.donut { position: relative; width: 150px; height: 150px; }
.donut svg { width: 100%; height: 100%; display: block; }
.dn-bg { fill: none; stroke: #eef1f6; stroke-width: 14; }
.dn-s { fill: none; stroke-width: 14; transition: stroke-dasharray 1.2s cubic-bezier(.2, .8, .2, 1); cursor: pointer; }
.dn-s:hover { stroke-width: 17; }
.dn-c { position: absolute; inset: 0; display: flex; flex-direction: column; align-items: center; justify-content: center; font-size: 26px; font-weight: 600; pointer-events: none; }
.dn-c small { font-size: 11px; color: var(--muted); font-weight: 400; }
.dist-l { display: grid; gap: 3px; }
.dl-r { display: grid; grid-template-columns: 10px minmax(0, auto) minmax(0, 1fr) 30px 36px; gap: 8px; align-items: center; padding: 4px 8px; border-radius: 7px; cursor: pointer; }
.dl-r:hover { background: #f5f8fc; }
.dl-r i { width: 10px; height: 10px; border-radius: 3px; }
.dl-r .dl-n { color: var(--ink); white-space: nowrap; }
.dl-r .hint { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 10.5px; }
.dl-r b { text-align: right; font-size: 13px; }

/* 执行时间线 */
.tl { position: relative; display: flex; gap: 2px; height: 34px; align-items: stretch; padding-top: 12px; }
.tl i { flex: 1 1 0; min-width: 2px; border-radius: 3px; background: #dfe7f1; }
.tl i.f { background: var(--c); cursor: pointer; }
.tl i:hover { filter: brightness(1.15); transform: scaleY(1.25); }
.tl-cliff { position: absolute; top: 0; bottom: -4px; border-left: 2px solid #e5484d; }
.tl-cliff span { position: absolute; top: -6px; left: 4px; font-size: 10.5px; color: #e5484d; white-space: nowrap; background: #fff; padding: 0 4px; border-radius: 4px; font-weight: 500; }
.tl-ax { display: flex; justify-content: space-between; color: var(--muted); font-size: 10.5px; margin-top: 4px; font-family: var(--mono); }

/* 横条 */
.hb { display: block; height: 7px; border-radius: 99px; background: #eef1f6; overflow: hidden; }
.hb i { display: block; height: 100%; border-radius: 99px; transition: width 1.2s cubic-bezier(.2, .8, .2, 1); }
.topg { display: grid; gap: 2px; }
.tg { display: grid; grid-template-columns: 22px minmax(0, 1fr) 28px; gap: 8px; align-items: center; padding: 6px; border-radius: 8px; cursor: pointer; }
.tg:hover { background: #f5f8fc; }
.tg-r { font-family: var(--mono); color: var(--muted); font-size: 11px; }
.tg-t { display: flex; gap: 6px; align-items: center; min-width: 0; }
.tg-t > span:last-child { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; color: var(--ink); }
.tg-b { margin: 5px 0 2px; }
.tg .hint { font-family: var(--mono); font-size: 10.5px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.tg > b { text-align: right; font-size: 15px; }

/* 判定来源 */
.lvbar { display: flex; gap: 2px; height: 16px; border-radius: 6px; overflow: hidden; margin: 4px 0 10px; }
.lvbar i { display: block; min-width: 3px; }
.lvl { display: flex; flex-wrap: wrap; gap: 6px 14px; color: var(--ink-2); }
.lvl i { display: inline-block; width: 8px; height: 8px; border-radius: 50%; margin-right: 5px; }
.lvnote { margin-top: 10px; padding-top: 8px; border-top: 1px solid var(--line-2); color: var(--ink-2); line-height: 1.6; }

/* 处理进度 */
.prog { display: grid; gap: 11px; }
.pg { cursor: pointer; padding: 2px 4px; border-radius: 6px; }
.pg:hover { background: #f8fafd; }
.pg-h { display: flex; gap: 8px; align-items: baseline; margin-bottom: 4px; }
.pg-h span:first-child { color: var(--ink); flex: 1; }
.pg-h b { font-size: 13px; }

/* 和历史批次比 */
.xr { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; }
.xr-c { border: 1px solid var(--line-2); border-left: 3px solid var(--c); border-radius: 9px; padding: 7px 9px; }
.xr-c > b { font-size: 20px; color: var(--ink); margin-right: 6px; }
.xr-c > span { color: var(--ink-2); }
.xr-n { display: flex; flex-wrap: wrap; gap: 3px; margin-top: 5px; }
.xr-n a { font-family: var(--mono); font-size: 10.5px; background: #f1f4f8; color: var(--ink-2); padding: 0 5px; border-radius: 4px; }
.xr-n a:hover { background: var(--pri-2); color: var(--pri); }

/* 趋势：两张图，各自一个纵轴 */
.trend { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: 22px; }
.spark { width: 100%; height: auto; display: block; overflow: visible; }
.sp-grid line { stroke: #edf0f5; stroke-width: 1; }
.sp-grid text, .sp-x { fill: #9aa3b2; font-size: 8px; font-family: var(--mono); }
.sp-area { opacity: .1; }
.sp-line { fill: none; stroke-width: 2; stroke-linejoin: round; stroke-linecap: round; }
.sp-pt circle { fill: #fff; stroke-width: 2; }
.sp-pt.cur circle { fill: currentColor; }
.sp-pt:hover circle { r: 5; }
.sp-end { font-size: 9px; font-weight: 600; fill: var(--ink); }
.cols { display: flex; gap: 6px; align-items: flex-end; height: 92px; padding-top: 6px; }
.col { flex: 1; display: flex; flex-direction: column; align-items: center; height: 100%; cursor: default; }
.col-b { flex: 1; width: 100%; max-width: 30px; display: flex; flex-direction: column; justify-content: flex-end; gap: 2px; }
.col-b i { display: block; width: 100%; transition: height 1.1s cubic-bezier(.2, .8, .2, 1); }
.col-b i.a { background: var(--ok); border-radius: 0 0 2px 2px; } .col-b i.q { background: var(--warn); border-radius: 4px 4px 0 0; }
.col span { font-size: 10px; color: var(--muted); margin-top: 3px; font-family: var(--mono); }
.col.cur span { color: var(--ink); font-weight: 600; }
.col:hover .col-b { filter: brightness(1.08); }

/* 各系统最新一批 */
.sysb { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 10px; }
.sb { display: grid; grid-template-columns: auto minmax(0, 1fr); gap: 4px 10px; align-items: center; border: 1px solid var(--line-2); border-radius: 10px; padding: 9px 11px; cursor: pointer; }
.sb:hover { border-color: #c7d9fb; }
.sb.cur { border-color: var(--pri); box-shadow: 0 0 0 3px #3b82f61a; }
.sb > b { font-size: 14px; }
.sb .hb { grid-column: 1 / -1; }

@media (max-width: 1280px) { .db-grid > .db-card { grid-column: span 6; } .hero { grid-template-columns: 1fr; } }
@media (max-width: 900px) { .db-grid > .db-card, .db-grid > .db-card.ins, .db-grid > .db-card.dist { grid-column: span 12; } .hero-f { grid-template-columns: repeat(2, minmax(0, 1fr)); } .trend { grid-template-columns: 1fr; } .jlay, .imp2 { grid-template-columns: minmax(0, 1fr); } .app { grid-template-columns: 150px minmax(0, 1fr); } }
@media (prefers-reduced-motion: reduce) { .dash *, .hero { animation: none !important; transition: none !important; } }
@media print { .db-card { break-inside: avoid; } .rt-wrap { max-height: none; overflow: visible; } table.rt tr.rg td { position: static; } }
/* 从工作台跳过来的那一组：闪一下 */
.tbl tr.flash td { animation: rowflash 2.4s ease-out 1; }
@keyframes rowflash { 0%, 35% { background: #fff4d6; } 100% { background: inherit; } }
/* —— 顶部周期统计：紧凑版（约占首屏三分之一，下面的卡片要露出来） —— */
.dash .hero { grid-template-columns: minmax(0, 1.35fr) minmax(0, 1fr); grid-template-areas: "l g" "l t"; column-gap: 16px; row-gap: 8px; padding: 12px 16px; border-radius: 14px; margin-bottom: 10px; }
.dash .hero-l { grid-area: l; display: flex; flex-direction: column; min-width: 0; }
.dash .hero-g { grid-area: g; gap: 6px; }
.dash .hero-t { grid-area: t; grid-column: auto; grid-template-columns: minmax(0, 1fr); gap: 4px; border-top: none; padding-top: 0; }
.dash .hero h2 { margin: 6px 0 2px; font-size: 16px; }
.dash .hero-h { margin: 0 0 8px; font-size: 12px; line-height: 1.55; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
.dash .hero-f { gap: 6px; }
.dash .hf { padding: 5px 10px; border-radius: 9px; }
.dash .hf b { font-size: 18px; line-height: 1.25; }
.dash .hf span { font-size: 11px; }
.dash .hf .dl { margin-top: 0; font-size: 10.5px; }
.dash .mix { margin-top: 8px; }
.dash .mix-l { margin-top: 5px; }
.dash .gauge { padding: 4px 4px 5px; border-radius: 10px; }
.dash .gauge svg { max-width: 92px; }
.dash .g-v { margin-top: -20px; font-size: 16px; }
.dash .g-v small { font-size: 10px; }
.dash .g-l { font-size: 11px; margin-top: 0; }
.dash .g-s { display: none; }
.dash .ht-h { font-size: 11px; padding: 0; }
.dash .ht { padding: 3px 8px; border-radius: 7px; grid-template-columns: 16px minmax(0, 1fr) auto; }
.dash .ht-r { width: 16px; height: 16px; font-size: 10px; border-radius: 4px; }
.dash .hero .seg button { height: 22px; padding: 0 10px; }
@media (max-width: 1100px) { .dash .hero { grid-template-columns: minmax(0, 1fr); grid-template-areas: "l" "g" "t"; } }
.logo .ver { margin-left: 6px; font-size: 10px; font-weight: 500; padding: 1px 6px; border-radius: 99px; background: #ffffff22; color: #c7d5ec; letter-spacing: 0; }

/* ===================== 配置 → 判断依据（业务化版式） ===================== */
.bz-head { display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 18px; align-items: center; background: #fff; border: 1px solid var(--line-2); border-radius: 12px; padding: 14px 18px; margin-bottom: 10px; }
.bz-ht h3 { margin: 0 0 4px; font-size: 17px; font-weight: 600; color: var(--ink); }
.bz-ht p { margin: 0; color: var(--ink-2); line-height: 1.7; max-width: 760px; }
.bz-stats { display: grid; grid-template-columns: repeat(4, minmax(92px, auto)); gap: 8px; }
.bz-stats > div { background: var(--th); border: 1px solid var(--line-2); border-radius: 10px; padding: 7px 12px; text-align: left; }
.bz-stats b { display: block; font-size: 19px; line-height: 1.25; font-weight: 600; color: var(--ink); }
.bz-stats b.sm { font-size: 14px; line-height: 1.7; }
.bz-stats b.g { color: var(--ok); } .bz-stats b.r { color: var(--err); }
.bz-stats span { font-size: 11px; color: var(--muted); }
.bz-tabs { display: inline-flex; gap: 4px; background: #e9edf4; border-radius: 10px; padding: 3px; margin-bottom: 10px; }
.bz-tabs button { border: none; background: transparent; height: 30px; padding: 0 16px; border-radius: 8px; font-size: 13px; color: var(--ink-2); display: inline-flex; align-items: center; gap: 6px; cursor: pointer; }
.bz-tabs button:hover { color: var(--ink); }
.bz-tabs button.on { background: #fff; color: var(--pri); font-weight: 600; box-shadow: 0 1px 3px #1f29371f; }
.bz-tabs button i { font-style: normal; font-size: 10.5px; line-height: 16px; padding: 0 6px; border-radius: 99px; background: #dde3ee; color: var(--ink-2); font-weight: 500; }
.bz-tabs button i.o { background: var(--warn-2); color: #b26b00; } .bz-tabs button i.r { background: var(--err-2); color: var(--err); }
.bz-body { padding: 14px 16px; }
.bz-tool { display: flex; gap: 6px; align-items: center; margin-bottom: 12px; }
.bz-tool .inp { width: 360px; max-width: 50vw; }
.btn.ghost { background: transparent; border-color: transparent; color: var(--pri); }
.btn.ghost:hover { background: var(--pri-2); }
.bz-sec { border: 1px solid var(--line-2); border-radius: 10px; margin-bottom: 12px; overflow: hidden; }
.bz-sec.team { border-color: #cfe0fb; }
.bz-sh { display: flex; align-items: center; gap: 10px; padding: 9px 12px; background: var(--th); border-bottom: 1px solid var(--line-2); }
.bz-sec.team .bz-sh { background: var(--pri-2); }
.bz-sh b { font-size: 13.5px; color: var(--ink); }
.bz-no { width: 22px; height: 22px; border-radius: 6px; background: #fff; border: 1px solid var(--line); display: inline-flex; align-items: center; justify-content: center; font-size: 11.5px; font-weight: 600; color: var(--ink-2); }
.bz-sec .tbl-wrap { border: none; border-radius: 0; }
.tbl.bz th { background: #fff; color: var(--muted); font-weight: 500; font-size: 11.5px; }
.tbl.bz td { vertical-align: top; padding-top: 8px; padding-bottom: 8px; line-height: 1.6; }
.tbl.bz td b { font-weight: 600; color: var(--ink); }
.tbl.bz tr.chg td:first-child { box-shadow: inset 3px 0 0 var(--warn); }
.tbl.bz tr.aux td { color: var(--ink-2); }
.bz-n { text-align: center; }
.bz-n b { color: var(--pri); }
.bz-fix { color: var(--ink-2); }
.bz-alt { margin-top: 3px; font-size: 11.5px; color: var(--muted); line-height: 1.5; }
.bz-lv { display: inline-block; margin-left: 6px; font-size: 10.5px; line-height: 17px; padding: 0 6px; border-radius: 99px; vertical-align: 1px; }
.bz-lv.c { background: var(--ok-2); color: #15803d; } .bz-lv.s { background: var(--warn-2); color: #b26b00; } .bz-lv.k { background: #f5f1ff; color: #6d28d9; }
.kw-more { font-size: 11px; margin-left: 2px; white-space: nowrap; }
.bz-intro { display: flex; gap: 16px; align-items: center; justify-content: space-between; background: linear-gradient(135deg, #f3f7ff, #f8f5ff); border: 1px solid #dfe7fb; border-radius: 10px; padding: 14px 16px; margin-bottom: 12px; }
.bz-intro.slim { background: var(--th); border-color: var(--line-2); padding: 10px 14px; }
.bz-intro b { font-size: 14px; color: var(--ink); }
.bz-intro p { margin: 4px 0 0; color: var(--ink-2); line-height: 1.7; max-width: 820px; }
.bz-ex { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 10px; }
.bz-ex span { font-size: 11.5px; background: #fff; border: 1px dashed #c9d6f3; color: var(--ink-2); border-radius: 99px; padding: 2px 10px; cursor: pointer; }
.bz-ex span:hover { border-color: var(--pri); color: var(--pri); }
.bz-card { border: 1px solid var(--line-2); border-radius: 10px; padding: 10px 14px; margin-bottom: 8px; background: #fff; transition: border-color .15s, box-shadow .15s; }
.bz-card:hover { border-color: #cbd8ef; box-shadow: 0 4px 14px -10px #1f293755; }
.bz-card.sub { background: #fcfdff; }
.bz-ch { display: flex; align-items: center; gap: 10px; }
.bz-desc { font-size: 13px; font-weight: 500; color: var(--ink); line-height: 1.6; }
.bz-hit { font-size: 11.5px; color: var(--muted); white-space: nowrap; } .bz-hit b { color: var(--pri); }
.bz-cw { margin-top: 6px; color: var(--ink-2); line-height: 1.7; }
.bz-arrow { color: var(--muted); margin-right: 4px; }
.bz-cm { margin-top: 4px; font-size: 11px; }
.bz-subh { margin: 16px 0 8px; font-size: 12px; color: var(--muted); font-weight: 500; }
.bz-lab { font-weight: 600; margin-bottom: 6px; color: var(--ink); }
.ta.bz-in { width: 100%; font-size: 13px; line-height: 1.7; }
.bz-prev { margin-top: 10px; padding: 9px 12px; border-radius: 8px; background: var(--th); border: 1px solid var(--line-2); line-height: 1.8; min-height: 40px; }
.bz-prev .ok-l { color: #15803d; font-weight: 600; } .bz-prev .warn-l { color: #b26b00; font-weight: 600; }
.bz-log { position: relative; padding-left: 6px; }
.bz-li { display: grid; grid-template-columns: 14px minmax(0, 1fr) auto; gap: 10px; padding: 8px 0; border-bottom: 1px dashed var(--line-2); }
.bz-dot { width: 9px; height: 9px; border-radius: 50%; background: var(--pri); margin-top: 6px; box-shadow: 0 0 0 3px var(--pri-2); }
.bz-lt b { font-weight: 500; color: var(--ink); line-height: 1.6; }
.bz-lm { text-align: right; font-size: 11px; color: var(--muted); line-height: 1.6; white-space: nowrap; }
@media (max-width: 1100px) { .bz-head { grid-template-columns: minmax(0, 1fr); } .bz-stats { grid-template-columns: repeat(2, minmax(0, 1fr)); } }

'''[1:-1]
FILES["core.js"] = r'''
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

'''[1:-1]
FILES["home.js"] = r'''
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
      if (!M.tapReady) { A.toast("TAP 接口还没配置：浏览器 F12 里复制取用例那条请求的 cURL，在命令行运行 python scripts/ta.py tap setup", true); return; }
      keep(); A.toast("正在从 TAP 读取 " + ids.length + " 个执行记录…");
      parse(v, { tap: ids }, "TAP " + ids[0] + (ids.length > 1 ? " 等" + ids.length + "个" : ""));
    };
    $("#tapGo").onclick = goTap;
    $("#tapIds").onkeydown = e => { if (e.key === "Enter") { e.preventDefault(); goTap(); } };
    $("#tapHow").onclick = () => A.dialog("从 TAP 读取执行结果", (M.tapReady ? "" : '<p class="orange" style="margin-top:0"><b>接口还没配置。</b>浏览器打开 TAP 报告，F12 → Network → Fetch/XHR，找载荷里有 logId、响应是用例列表的那条请求，右键 Copy as cURL，然后在命令行运行 <code>python scripts/ta.py tap setup</code>，重新打开助手。配置只在本机，页面上不显示地址。</p>') +
      "<ol style=\"margin-top:0;line-height:1.9;padding-left:18px\"><li>在 TAP 打开这次执行记录，找到它的 <b>logId</b>（执行记录编号）</li><li>填进左边的框，多个用逗号隔开，点 <b>从 TAP 读取</b></li><li>取回的用例在下面确认字段对应后导入</li></ol>" +
      "<p class=\"hint\">提示“要登录 / 凭证过期”时：重新复制 cURL，运行一次 <code>python scripts/ta.py tap setup</code>。凭证只存在本机环境变量里，不写进文件。</p>", [{ t: "知道了" }]);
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

'''[1:-1]
FILES["triage.js"] = r'''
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

'''[1:-1]
FILES["rerun.js"] = r'''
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

'''[1:-1]
FILES["jira.js"] = r'''
/* 页面：Jira 提报（起草与审核、提交与导出）。草稿内容、检查、CSV、提交都由本机服务完成。 */
(function () {
  const A = APP, S = A.S, M = A.M, esc = A.esc, $ = A.$, $$ = A.$$;
  const SRC = { 脚本: "blue", AI: "purple", 人工: "orange" };
  const ST = { draft: ["待审核", "orange"], approved: ["已审核", "blue"], submitted: ["已提交", "green"], discarded: ["已放弃", "gray"] };
  const caseOf = d => S.byUid[d.uids[0]];
  const caseId = d => { const c = caseOf(d); return c ? "No." + c.seq + " " + c.id + (c.parent ? "（第2次）" : "") : "-"; };
  const upd = (d, act, data, msg) => A.act("/api/jira/update", { id: d.id, act, data: data || {} }, msg);

  /* ============================== 起草与审核 ============================== */
  function draftPage(root, v) {
    const C = S.jira;
    if (!S.runs.length) return A.noData(root);
    v.run = S.runs.find(r => r.id === v.run) ? v.run : A.lastRun(); v.st = v.st || "open";
    const used = new Set(); S.drafts.filter(d => d.status !== "discarded").forEach(d => d.uids.forEach(u => used.add(u)));
    const avail = A.failed(v.run).filter(c => !used.has(c.uid) && c.rerun !== "pass").sort((a, b) => a.seq - b.seq || (a.parent ? 1 : -1));
    const skipped = A.failed(v.run).filter(c => c.rerun === "pass").length;
    if (!v.pick || v.pickRun !== v.run) { v.pick = avail.filter(c => C.draftCats.includes(c.final)).map(c => c.uid); v.pickRun = v.run; }
    v.pick = v.pick.filter(u => avail.some(c => c.uid === u));
    const drafts = S.drafts.filter(d => d.run === v.run && (v.st === "all" || (v.st === "open" ? ["draft", "approved"].includes(d.status) : d.status === v.st)))
      .sort((a, b) => ((caseOf(a) || {}).seq || 0) - ((caseOf(b) || {}).seq || 0));
    if (!v.cur || !drafts.find(d => d.id === v.cur)) v.cur = drafts[0] ? drafts[0].id : null;
    if (v.availOpen === undefined) v.availOpen = !drafts.length;
    let html = '<div class="card"><div class="form"><label class="fi"><span>批次</span>' + A.runSelect("jRun", v.run) + "</label>" +
      '<span class="hint">可起草 <b class="ink">' + avail.length + "</b> 条" + (skipped ? "；重跑通过 " + skipped + " 条不提单" : "") + '</span><span class="sp"></span><a id="jAvail">' + (v.availOpen ? "收起" : "选择用例（已选 " + v.pick.length + "）") + '</a><button class="btn sm pri" id="jGen"' + (v.pick.length ? "" : " disabled") + ">起草选中的 " + v.pick.length + " 个</button></div>";
    if (v.availOpen) html += '<div style="margin-top:8px"><div class="bar"><span class="hint">默认勾选：' + C.draftCats.map(k => M.CATS[k].name).join("、") + '</span><span class="sp"></span><button class="btn sm" id="jCats">起草范围</button><button class="btn sm" id="jPickAll">全选</button><button class="btn sm" id="jPickNone">全不选</button></div>' +
      (avail.length ? '<div class="tbl-wrap" style="max-height:300px"><table class="tbl"><thead><tr><th class="ck"></th><th>编号</th><th>用例ID</th><th>分类</th><th>判定依据</th><th>判定</th><th>重跑</th></tr></thead><tbody>' + avail.map(c => '<tr class="' + (v.pick.includes(c.uid) ? "sel" : "") + '"><td class="ck"><input type="checkbox" data-jp="' + c.uid + '"' + (v.pick.includes(c.uid) ? " checked" : "") + '></td><td class="nw">' + A.seqLabel(c) + '</td><td class="mono nw" title="' + esc(c.name || "") + '">' + esc(c.id) + A.tagChips(c) + "</td><td>" + A.catTag(c.final) + '</td><td class="basis">' + esc(c.short) + '</td><td class="nw">' + A.levelTag(c) + A.reviewMark(c) + '</td><td class="nw">' + A.planTag(c) + "</td></tr>").join("") + "</tbody></table></div>" : A.emptyBlock("没有可起草的用例")) + "</div>";
    html += "</div>";
    html += '<div class="jlay"><div class="card jlist"><div class="subtabs">' + [["open", "进行中"], ["submitted", "已提交"], ["discarded", "已放弃"], ["all", "全部"]].map(([k, n]) => '<button data-jst="' + k + '" class="' + (v.st === k ? "on" : "") + '">' + n + "</button>").join("") + "</div>" +
      (drafts.length ? drafts.map(d => { const c = caseOf(d); return '<div class="ji' + (d.id === v.cur ? " on" : "") + '" data-jd="' + d.id + '" title="' + esc(d.f.summary) + '">' + (c ? A.seqLabel(c) : "") + '<span class="mono">' + esc(c ? c.id : "?") + "</span>" + A.catTag(c ? c.final : d.cat) + '<span class="sp"></span>' + (d.status === "draft" && d.val.errs.length ? '<span class="tag red">' + d.val.errs.length + "</span>" : "") + '<span class="tag ' + ST[d.status][1] + '">' + ST[d.status][0] + "</span></div>"; }).join("") : '<div class="empty">没有草稿</div>') + "</div>";
    const d = v.cur ? S.drafts.find(x => x.id === v.cur) : null;
    html += '<div class="card jform">' + (d ? form(d, v) : A.emptyBlock("请选择左侧的草稿")) + "</div></div>";
    root.innerHTML = html;
    $("#jRun").onchange = e => { v.run = e.target.value; v.cur = null; A.render(); };
    $("#jAvail").onclick = () => { v.availOpen = !v.availOpen; A.render(); };
    if ($("#jCats")) $("#jCats").onclick = () => catsDialog(v);
    if ($("#jPickAll")) $("#jPickAll").onclick = () => { v.pick = avail.map(c => c.uid); A.render(); };
    if ($("#jPickNone")) $("#jPickNone").onclick = () => { v.pick = []; A.render(); };
    $$("[data-jp]", root).forEach(cb => cb.onchange = () => { const u = cb.dataset.jp; v.pick = cb.checked ? v.pick.concat(u) : v.pick.filter(x => x !== u); A.render(); });
    $("#jGen").onclick = async () => {
      const r = await A.api("/api/jira/new", { uids: v.pick }).catch(e => { A.toast(e.message, true); return null; });
      if (!r) return;
      v.st = "open"; v.cur = r.ids[0]; v.tab = "preview"; v.availOpen = false;
      await A.refresh(); A.toast("已起草 " + r.ids.length + " 张");
    };
    $$("[data-jst]", root).forEach(b => b.onclick = () => { v.st = b.dataset.jst; v.cur = null; A.render(); });
    $$("[data-jd]", root).forEach(el => el.onclick = () => { v.cur = el.dataset.jd; v.tab = "preview"; A.render(); });
    if (d) bindForm(root, d, v);
  }
  function catsDialog(v) {
    const C = S.jira;
    A.dialog("起草范围", '<p style="margin-top:0">默认勾选哪些分类？</p>' + A.CAT_ORDER.map(k => '<label style="display:flex;gap:8px;align-items:center;margin:6px 0"><input type="checkbox" data-dcat="' + k + '"' + (C.draftCats.includes(k) ? " checked" : "") + ">" + A.catTag(k) + '<span class="hint">' + (A.cat(k).jira ? "通常要提单" : "") + "</span></label>").join(""),
      [{ t: "取消" }, { t: "保存", pri: true, fn: () => { v.pick = null; return A.act("/api/jira/cfg", { cfg: { draftCats: $$("[data-dcat]").filter(x => x.checked).map(x => x.dataset.dcat) } }, "已保存"); } }]);
  }

  const srcTag = s => '<span class="tag ' + (SRC[s] || "gray") + ' xs">' + (s || "脚本") + "</span>";
  function form(d, v) {
    v.tab = v.tab || "preview";
    const c = caseOf(d), lock = d.status === "submitted";
    let h = '<div class="bar"><span class="tag ' + ST[d.status][1] + '">' + ST[d.status][0] + "</span>" + (d.issueKey ? '<span class="tag green">' + esc(d.issueKey) + "</span>" : "") + '<span class="hint">起草于 ' + esc(d.created) + (d.reviewedAt ? " · 审核于 " + esc(d.reviewedAt) : "") + '</span><span class="sp"></span>' +
      '<div class="seg"><button data-jt="preview" class="' + (v.tab === "preview" ? "on" : "") + '">① 预览</button><button data-jt="edit" class="' + (v.tab === "edit" ? "on" : "") + '"' + (lock || d.v !== 2 ? " disabled" : "") + ">② 编辑</button></div></div>";
    if (c) h += '<div class="verdict info">' + A.seqLabel(c) + ' <b class="mono">' + esc(c.id) + "</b>" + (c.parent ? '<span class="tag orange">重跑第2次的新问题</span>' : c.rerun === "fail" ? '<span class="tag orange">重跑仍失败</span>' : "") + " " + A.catTag(c.final) + A.levelTag(c) + " " + esc(c.short) + ' <a data-jopen="' + c.uid + '">看证据</a></div>';
    if (v.tab !== "edit" || lock || d.v !== 2) return h + preview(d) + checksBlock(d, lock) + actions(d, lock);
    const C = S.jira, dis = lock ? " disabled" : "";
    const row = (k, input, extra) => '<label class="frow"><span>' + M.JIRA_FIELDS[k] + " " + srcTag(d.src[k]) + "</span><div>" + input + (extra || "") + "</div></label>";
    const txt = (k, ph) => '<input class="inp" style="width:100%" data-jf="' + k + '" value="' + esc(d.f[k]) + '" placeholder="' + esc(ph || "") + '"' + dis + ">";
    const sel = (k, opts) => '<select class="sel" data-jf="' + k + '"' + dis + ">" + opts.map(o => "<option" + (d.f[k] === o ? " selected" : "") + ">" + o + "</option>").join("") + "</select>";
    h += '<div class="sec"><h5>1. Title</h5>' + row("summary", txt("summary"), '<div class="hint">' + d.f.summary.length + " / 255</div>") + "</div>";
    h += '<div class="sec"><h5>2. Description <span class="sp"></span><button class="btn sm" id="jAI">复制给 AI 润色</button><button class="btn sm" id="jPaste">粘贴 AI 结果</button></h5>' +
      row("desc", '<textarea class="ta" rows="' + Math.min(14, Math.max(6, d.f.desc.split("\n").length + 1)) + '" data-jf="desc"' + dis + ">" + esc(d.f.desc) + "</textarea>") +
      row("data", '<textarea class="ta" rows="3" data-jf="data" placeholder="agent code: 48100"' + dis + ">" + esc(d.f.data) + "</textarea>") + "</div>";
    h += '<div class="sec"><h5>3. Details</h5><div class="form" style="margin-bottom:8px"><label class="fi"><span>提交方式</span><select class="sel" id="jMode"><option value="create"' + (d.mode === "create" ? " selected" : "") + '>新建 Jira 单</option><option value="comment"' + (d.mode === "comment" ? " selected" : "") + ">追加评论到已有单</option></select></label>" +
      (d.mode === "comment" ? '<label class="fi"><span>已有单号</span><input class="inp" id="jTarget" value="' + esc(d.target) + '" placeholder="ROTQA-5339"></label>' : "") + '<span class="hint">项目 ' + esc(C.project) + "</span></div>" +
      '<div class="fgrid">' + row("issueType", sel("issueType", Array.from(new Set([C.issueType, C.issueTypeEnv, "Bug", "Task"])))) +
      row("priority", sel("priority", ["Highest", "High", "Medium", "Low", "Lowest"]), d.meta ? '<div class="hint">' + esc(d.meta.priorityWhy) + "</div>" : "") +
      row("system", txt("system")) + row("components", txt("components")) + row("labels", txt("labels")) + "</div>" +
      row("environment", '<textarea class="ta" rows="4" data-jf="environment">' + esc(d.f.environment) + "</textarea>") + "</div>";
    return h + checksBlock(d, lock) + actions(d, lock);
  }
  // 提交前只留必要的提示：必须改的错误一行一条；没确认分类要勾“已看过”；可能重复一行
  function checksBlock(d, lock) {
    const val = d.val, sus = val.warns.find(w => w.k === "sus"), dup = val.warns.find(w => /重复|同一原因还有/.test(w.t));
    return (val.errs.length || sus || dup ? '<div class="jchk">' +
      val.errs.map(e => '<div class="jc err">✗ ' + esc(e) + (/个人信息/.test(e) && !lock ? ' <a id="jMask">一键脱敏</a>' : "") + "</div>").join("") +
      (sus && !lock ? '<label class="jc sus"><input type="checkbox" id="jAck"' + (d.ack ? " checked" : "") + ">" + esc(sus.t) + "，我已看过证据</label>" : "") +
      (dup ? '<div class="jc dup">⚠ ' + esc(dup.t) + "</div>" : "") + "</div>" : "") +
      (d.history.length ? '<details class="sec"><summary class="hint">记录（' + d.history.length + '）</summary><div class="hint">' + d.history.slice(-8).map(esc).join("<br>") + "</div></details>" : "");
  }
  function actions(d, lock) {
    let h = '<div class="acts-row">';
    if (lock || d.v !== 2) h += '<button class="btn" id="jCopy">复制 Description</button>';
    else {
      h += '<button class="btn dang" id="jDiscard">' + (d.status === "discarded" ? "恢复草稿" : "放弃这张单") + '</button><button class="btn" id="jRefresh">按最新分诊刷新</button><button class="btn" id="jCopy">复制 Description</button>';
      h += d.status === "approved" ? '<button class="btn" id="jUnapprove">撤回审核</button><button class="btn pri" data-go="jira" data-opts=\'{"sub":"submit"}\'>去提交</button>' : d.status === "draft" ? '<button class="btn pri" id="jApprove"' + (d.val.ok ? "" : " disabled") + ">审核通过</button>" : "";
    }
    return h + "</div>";
  }
  function bindForm(root, d, v) {
    A.bindGo(root);
    $$("[data-jt]", root).forEach(b => b.onclick = () => { v.tab = b.dataset.jt; A.render(); });
    $$("[data-jopen]", root).forEach(a => a.onclick = () => A.openCase(a.dataset.jopen));
    $$("[data-pimg]", root).forEach(img => img.onclick = () => { A.dialog("截图", '<img src="' + img.src + '" style="max-width:100%">', [{ t: "关闭" }]); $("#dlg").style.width = "90vw"; });
    $$("[data-jf]", root).forEach(el => el.onchange = () => { if (d.f[el.dataset.jf] !== el.value) upd(d, "fields", { f: { [el.dataset.jf]: el.value } }); });
    if ($("#jMode")) $("#jMode").onchange = e => upd(d, "mode", { mode: e.target.value, target: d.target });
    if ($("#jTarget")) $("#jTarget").onchange = e => upd(d, "mode", { mode: d.mode, target: e.target.value });
    if ($("#jAck")) $("#jAck").onchange = e => upd(d, "ack", { ack: e.target.checked });
    if ($("#jMask")) $("#jMask").onclick = () => upd(d, "mask", null, "已脱敏");
    if ($("#jAI")) $("#jAI").onclick = async () => { const r = await A.api("/api/jira/ai", { id: d.id }).catch(e => A.toast(e.message, true)); if (r) A.showText("给 AI 润色的材料", r.text); };
    if ($("#jPaste")) $("#jPaste").onclick = () => A.dialog("粘贴 AI 结果", '<textarea class="ta" id="jAiIn" rows="14" placeholder="按【Title cause】【Description】格式返回的内容"></textarea>',
      [{ t: "取消" }, { t: "填入", pri: true, fn: async () => (await A.act("/api/jira/aifill", { id: d.id, text: $("#jAiIn").value }, "已填入，请核对")) ? true : false }]);
    $("#jCopy").onclick = () => A.copy(d.wiki);
    if ($("#jRefresh")) $("#jRefresh").onclick = () => upd(d, "refresh", null, "已刷新；改过的字段没有变");
    if ($("#jDiscard")) $("#jDiscard").onclick = () => upd(d, "discard");
    if ($("#jUnapprove")) $("#jUnapprove").onclick = () => upd(d, "unapprove");
    if ($("#jApprove")) $("#jApprove").onclick = () => A.dialog("审核通过", '<p style="margin-top:0">确认：原因有证据、没有编造、没有个人信息。</p>',
      [{ t: "取消" }, { t: "确认通过", pri: true, fn: async () => !!(await upd(d, "approve", {}, "已审核通过")) }]);
  }

  function renderWiki(t, srcOf) {
    const out = []; let list = null, inNo = false, pre = [];
    const inline = s => esc(s).replace(/\{\{(.+?)\}\}/g, "<code>$1</code>").replace(/\*([^*\n]+)\*/g, "<b>$1</b>")
      .replace(/!([^!|]+)\|thumbnail!/g, (_, n) => { const src = srcOf(n.replace(/&amp;/g, "&")); return src ? '<img class="pimg" src="' + src + '" data-pimg alt="" title="' + n + '">' : '<span class="tag gray">截图 ' + n + "</span>"; });
    const close = () => { if (list) { out.push("</ul>"); list = null; } };
    String(t || "").split("\n").forEach(l => {
      if (l.trim() === "{noformat}") { if (inNo) { out.push("<pre>" + esc(pre.join("\n")) + "</pre>"); pre = []; } else close(); inNo = !inNo; return; }
      if (inNo) { pre.push(l); return; }
      let m;
      if ((m = /^h(\d)\.\s*(.*)/.exec(l))) { close(); out.push("<h4>" + inline(m[2]) + "</h4>"); }
      else if ((m = /^[*#]\s+(.*)/.exec(l))) { if (!list) { out.push("<ul>"); list = "ul"; } out.push("<li>" + inline(m[1]) + "</li>"); }
      else { close(); if (l.trim()) out.push("<p>" + inline(l) + "</p>"); }
    });
    if (inNo && pre.length) out.push("<pre>" + esc(pre.join("\n")) + "</pre>");
    close();
    return out.join("");
  }
  const base = p => String(p || "").split(/[\\/]/).pop().trim();
  function preview(d) {
    const C = S.jira, c = caseOf(d), pool = c ? c.shots.concat(c.shots2) : [];
    const srcOf = n => { const s = pool.find(x => base(x.name) === n); return s && s.src; };
    const det = [["Project", C.project], ["Issue Type", d.f.issueType], ["Priority", d.f.priority], ["Labels", d.labelsAll.join(", ")], ["Components", d.f.components], ["System", d.f.system], ["Root Cause", (c ? c.final : d.cat) + (C.rootCauseField ? "" : "（未配置字段 ID，不随单提交）")]]
      .concat(C.envMode === "field" ? [["Environment", d.f.environment]] : []).concat([["提交方式", d.mode === "comment" ? "追加评论到 " + d.target : "新建"], ["附件", (d.meta ? d.meta.attach : []).join(", ") || "无"]]);
    return '<table class="ptbl"><tr class="ph"><td colspan="2">1. Title</td></tr><tr><th class="pk">Summary</th><td class="pv"><b>' + esc(d.f.summary) + "</b></td></tr>" +
      '<tr class="ph"><td colspan="2">2. Description</td></tr><tr><td class="pv wiki" colspan="2">' + renderWiki(d.wiki, srcOf) + "</td></tr>" +
      '<tr class="ph"><td colspan="2">3. Details</td></tr>' + det.map(([k, val]) => '<tr><th class="pk">' + k + '</th><td class="pv pre">' + esc(val) + "</td></tr>").join("") + "</table>";
  }

  /* ============================== 提交与导出 ============================== */
  function submitPage(root, v) {
    const C = S.jira, ready = S.drafts.filter(d => d.status === "approved");
    v.sel = (v.sel || ready.map(d => d.id)).filter(id => ready.find(d => d.id === id));
    const pick = ready.filter(d => v.sel.includes(d.id)), sub = S.drafts.filter(d => d.status === "submitted");
    const creates = pick.filter(d => d.mode === "create");
    let html = '<div class="kpis">' + [["待审核", S.drafts.filter(d => d.status === "draft").length, "#e6a23c"], ["已审核待提交", ready.length, "#409eff"], ["已提交", sub.length, "#67c23a"], ["已放弃", S.drafts.filter(d => d.status === "discarded").length, "#909399"]]
      .map(([l, n, c]) => '<div class="kpi" style="--c:' + c + '"><b>' + n + "</b><span>" + l + "</span></div>").join("") + "</div>";
    html += '<div class="card"><div class="card-h"><b>已审核待提交</b><span class="sp"></span><button class="btn sm" data-go="jira" data-opts=\'{"sub":"draft"}\'>回到起草</button></div>' +
      (ready.length ? '<div class="tbl-wrap"><table class="tbl"><thead><tr><th class="ck"><input type="checkbox" id="sAll"' + (pick.length === ready.length ? " checked" : "") + "></th><th>用例</th><th>标题</th><th>方式</th><th>Priority</th><th>附件</th><th>操作</th></tr></thead><tbody>" +
        ready.map(d => '<tr><td class="ck"><input type="checkbox" data-ss="' + d.id + '"' + (v.sel.includes(d.id) ? " checked" : "") + '></td><td class="mono nw">' + esc(caseId(d)) + '</td><td class="nm2">' + esc(d.f.summary) + "</td><td>" + (d.mode === "create" ? '<span class="tag blue">新建</span>' : '<span class="tag purple">追加到 ' + esc(d.target) + "</span>") + "</td><td>" + esc(d.f.priority) + "</td><td>" + (d.meta ? d.meta.attach.length : 0) + '</td><td class="ops nw"><a data-sopen="' + d.id + '">查看</a><a data-skey="' + d.id + '">回填单号</a></td></tr>').join("") + "</tbody></table></div>"
        : A.emptyBlock("没有已审核的单")) + "</div>";
    html += '<div class="card"><div class="card-h"><b>提交方式</b><span class="hint">已选 ' + pick.length + " 张</span></div><div class=\"flow\">" +
      '<div class="step"><h6><span class="n ' + (M.jiraEnv ? "auto" : "later") + '">A</span>直接提交到 Jira</h6><p>' + (M.jiraEnv ? "先预检（查重、确认单号存在），确认后建单并上传截图，单号自动回填。" : "需要在本机环境变量设置 JIRA_BASE_URL、JIRA_API_TOKEN" + (C.deploy === "cloud" ? "、JIRA_EMAIL" : "") + "，然后重新打开助手。") + '</p><div class="acts-row l"><button class="btn sm" id="sPayload"' + (pick.length ? "" : " disabled") + '>查看请求内容</button><button class="btn sm pri" id="sSubmit"' + (pick.length && M.jiraEnv ? "" : " disabled") + ">预检</button></div></div>" +
      '<div class="step"><h6><span class="n you">B</span>导出 Jira CSV</h6><p>Jira 外部系统导入 → CSV。截图建单后手动上传。只含“新建”的单。</p><div class="acts-row l"><button class="btn sm" id="sCsv"' + (creates.length ? "" : " disabled") + ">导出 CSV</button></div></div>" +
      '<div class="step"><h6><span class="n you">C</span>复制到 Jira 网页</h6><p>复制标题和描述（Jira 文本格式）。</p><div class="acts-row l"><button class="btn sm" id="sCopyAll"' + (pick.length ? "" : " disabled") + ">复制全部</button></div></div></div></div>";
    html += '<div class="card"><div class="card-h"><b>已提交的单</b></div>' + (sub.length ? '<div class="tbl-wrap"><table class="tbl"><thead><tr><th>单号</th><th>用例</th><th>标题</th><th>提交时间</th></tr></thead><tbody>' + sub.map(d => '<tr><td class="mono">' + (C.baseUrl && d.issueKey ? '<a href="' + esc(C.baseUrl.replace(/\/$/, "") + "/browse/" + d.issueKey) + '" target="_blank" rel="noopener">' + esc(d.issueKey) + "</a>" : esc(d.issueKey || "-")) + '</td><td class="mono nw">' + esc(caseId(d)) + '</td><td class="nm2">' + esc(d.f.summary) + "</td><td>" + esc(d.submittedAt || "") + "</td></tr>").join("") + "</tbody></table></div>" : '<p class="hint" style="margin:0">还没有。</p>') +
      (S.jiraLog.length ? '<details style="margin-top:8px"><summary class="hint">提交记录（' + S.jiraLog.length + '）</summary><div class="tbl-wrap"><table class="tbl mini"><thead><tr><th>时间</th><th>方式</th><th>单数</th><th>结果</th><th>操作人</th></tr></thead><tbody>' + S.jiraLog.slice().reverse().map(l => "<tr><td>" + esc(l.at) + "</td><td>" + esc(l.how) + "</td><td>" + l.n + "</td><td>" + esc(l.result) + "</td><td>" + esc(l.by || "") + "</td></tr>").join("") + "</tbody></table></div></details>" : "") + "</div>";
    root.innerHTML = html;
    A.bindGo(root);
    $$("[data-ss]", root).forEach(cb => cb.onchange = () => { const id = cb.dataset.ss; v.sel = cb.checked ? v.sel.concat(id) : v.sel.filter(x => x !== id); A.render(); });
    if ($("#sAll")) $("#sAll").onchange = e => { v.sel = e.target.checked ? ready.map(d => d.id) : []; A.render(); };
    $$("[data-sopen]", root).forEach(a => a.onclick = () => { const d = S.drafts.find(x => x.id === a.dataset.sopen); A.go("jira", { sub: "draft", run: d.run, cur: d.id, st: "open", tab: "preview" }); });
    $$("[data-skey]", root).forEach(a => a.onclick = () => keyDialog(S.drafts.find(x => x.id === a.dataset.skey)));
    const ids = pick.map(d => d.id);
    $("#sCsv").onclick = async () => { const r = await A.act("/api/jira/csv", { ids: creates.map(d => d.id) }); if (r) A.download("jira_import_" + new Date().toISOString().slice(0, 10) + ".csv", r.text, "text/csv;charset=utf-8"); };
    $("#sCopyAll").onclick = () => A.showText("标题和描述", pick.map((d, i) => "#" + (i + 1) + " " + caseId(d) + (d.mode === "comment" ? " 追加评论到 " + d.target : "") + "\nSummary: " + d.f.summary + "\nPriority: " + d.f.priority + "\nLabels: " + d.labelsAll.join(", ") + (C.envMode === "field" ? "\nEnvironment:\n" + d.f.environment : "") + "\n\nDescription:\n" + d.wiki).join("\n\n====================\n\n"));
    $("#sPayload").onclick = async () => { const r = await A.api("/api/jira/payload", { ids }).catch(e => A.toast(e.message, true)); if (r) A.showText("提交到 Jira 的内容", JSON.stringify(r.items, null, 2)); };
    $("#sSubmit").onclick = () => submit(ids, true);
  }
  function resultTable(list, dry) {
    return '<div class="tbl-wrap"><table class="tbl"><thead><tr><th>用例</th><th>结果</th><th>说明</th></tr></thead><tbody>' + list.map(r => { const d = S.drafts.find(x => x.id === r.draftId) || { uids: [] };
      return '<tr><td class="mono">' + esc(caseId(d)) + "</td><td>" + (r.error ? '<span class="tag red">失败</span>' : r.duplicateOf ? '<span class="tag orange">疑似重复</span>' : r.key ? '<span class="tag green">' + esc(r.key) + "</span>" : dry ? '<span class="tag blue">可以提交</span>' : "-") + "</td><td>" + esc(r.error || (r.duplicateOf ? "已有 " + r.duplicateOf + "（" + (r.duplicateSummary || "") + "）" : r.message || "")) + "</td></tr>"; }).join("") + "</tbody></table></div>";
  }
  async function submit(ids, dry) {
    A.toast(dry ? "正在预检…" : "正在提交…");
    const r = await A.act("/api/jira/submit", { ids, dryRun: dry });
    if (!r) return;
    const res = r.results;
    if (dry) {
      const ok = res.filter(x => !x.error && !x.key).map(x => x.draftId);
      A.dialog("预检结果（还没有写入 Jira）", resultTable(res, true) + '<p class="hint">疑似重复的单可以回到起草页改为“追加评论”。</p>', [{ t: "取消" }].concat(ok.length ? [{ t: "正式提交 " + ok.length + " 张", pri: true, fn: () => { setTimeout(() => submit(ok, false), 50); } }] : []));
    } else A.dialog("提交结果", resultTable(res, false), [{ t: "关闭" }]);
  }
  function keyDialog(d) {
    A.dialog("回填 Jira 单号", '<p style="margin-top:0">' + esc(caseId(d)) + " · " + esc(d.f.summary) + '</p><label class="fi"><span>单号</span><input class="inp" id="kIn" value="' + esc(d.mode === "comment" ? d.target : d.issueKey || "") + '" placeholder="ROTQA-5339"></label>',
      [{ t: "取消" }, { t: "保存", pri: true, fn: async () => !!(await upd(d, "key", { key: $("#kIn").value }, "已回填")) }]);
  }

  A.composite("jira", [["draft", "起草与审核", draftPage, () => S.drafts.filter(d => d.status === "draft").length], ["submit", "提交与导出", submitPage, () => S.drafts.filter(d => d.status === "approved").length]]);
})();

'''[1:-1]
FILES["config.js"] = r'''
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

'''[1:-1]
