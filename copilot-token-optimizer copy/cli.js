#!/usr/bin/env node
'use strict';
// 用法（Windows / macOS / Linux 相同）：
//   node cli.js install [--threshold 0.625] [--no-compaction]   安装 / 更新
//   node cli.js uninstall [--purge]                              卸载（--purge 同时删除存档）
//   node cli.js doctor                                           检查安装是否生效
//   node cli.js stats                                            查看节省统计
const fs = require('fs');
const path = require('path');
const os = require('os');
const cp = require('child_process');
const core = require('./core');

const { COPILOT_HOME, ROOT } = core;
const HOOK_FILE = path.join(COPILOT_HOME, 'hooks', 'token-optimizer.json');
const OLD_HOOK = path.join(COPILOT_HOME, 'hooks', 'token-saver.json');      // 之前 bash 版本
const MCP_FILE = path.join(COPILOT_HOME, 'mcp-config.json');
const INS_FILE = path.join(COPILOT_HOME, 'copilot-instructions.md');
const ENV_NAME = 'COPILOT_BACKGROUND_COMPACTION_THRESHOLD';
const FILES = ['core.js', 'hook.js', 'mcp-server.js', 'cli.js', 'instructions.md', 'test.js', 'README.md'];
const RC_START = '# >>> copilot-token-optimizer >>>';
const RC_END = '# <<< copilot-token-optimizer <<<';
const isWin = process.platform === 'win32';

const log = (s) => console.log(s);
const args = process.argv.slice(2);
const flag = (n) => args.includes(n);
const opt = (n) => { const i = args.indexOf(n); return i >= 0 ? args[i + 1] : undefined; };

function stripBlock(text, start, end) {
  const re = new RegExp('\\n?' + start.replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + '[\\s\\S]*?' + end.replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + '\\n?', 'g');
  const out = text.replace(re, '\n');
  return out === text ? text : out.replace(/\n{3,}/g, '\n\n');
}
const readText = (f) => { try { return fs.readFileSync(f, 'utf8'); } catch (_) { return null; } };

function writeJson(file, obj) {
  fs.mkdirSync(path.dirname(file), { recursive: true });
  fs.writeFileSync(file, JSON.stringify(obj, null, 2) + '\n', 'utf8');
}

// ---------- 提前压缩阈值（环境变量）----------
const SKIP_ENV = process.env.TOKEN_OPTIMIZER_SKIP_ENV === '1';   // 自测用：不改真实的环境变量
function setEnv(value) {
  if (SKIP_ENV) return '（自测模式，已跳过）';
  if (isWin) {
    cp.execFileSync('setx', [ENV_NAME, String(value)], { stdio: 'ignore' });
    return '用户环境变量（setx）';
  }
  const done = [];
  for (const rc of ['.zshrc', '.bashrc']) {
    const f = path.join(os.homedir(), rc);
    const exists = fs.existsSync(f);
    if (!exists && !(rc === '.zshrc' && process.platform === 'darwin')) continue;
    let t = stripBlock(readText(f) || '', RC_START, RC_END).replace(/\s*$/, '\n');
    t += `${RC_START}\nexport ${ENV_NAME}=${value}\n${RC_END}\n`;
    fs.writeFileSync(f, t.replace(/^\n+/, ''), 'utf8');
    done.push('~/' + rc);
  }
  return done.join('、') || '（没找到 .zshrc/.bashrc，请手动设置）';
}
function unsetEnv() {
  if (SKIP_ENV) return;
  if (isWin) {
    try { cp.execFileSync('reg', ['delete', 'HKCU\\Environment', '/v', ENV_NAME, '/f'], { stdio: 'ignore' }); } catch (_) {}
    return;
  }
  for (const rc of ['.zshrc', '.bashrc']) {
    const f = path.join(os.homedir(), rc);
    const t = readText(f);
    if (t !== null && t.includes(RC_START)) fs.writeFileSync(f, stripBlock(t, RC_START, RC_END), 'utf8');
  }
}

// ---------- 安装 ----------
function install() {
  const major = parseInt(process.versions.node, 10);
  if (major < 16) { log(`需要 Node.js 16 或更高版本，当前是 ${process.versions.node}`); process.exit(1); }

  // 1. 复制程序文件到 ~/.copilot/token-optimizer
  fs.mkdirSync(ROOT, { recursive: true });
  if (path.resolve(__dirname) !== path.resolve(ROOT)) {
    for (const f of FILES) {
      const src = path.join(__dirname, f);
      if (fs.existsSync(src)) fs.copyFileSync(src, path.join(ROOT, f));
    }
  }
  const cfgFile = path.join(ROOT, 'config.json');
  if (!fs.existsSync(cfgFile)) {
    const d = Object.assign({}, core.DEFAULTS);
    writeJson(cfgFile, d);
  }
  const cfg = core.loadConfig();

  // 2. postToolUse hook：用 exec 直接运行 node，不经过 shell，Windows 路径带空格也没问题
  writeJson(HOOK_FILE, {
    version: 1,
    hooks: {
      postToolUse: [{ type: 'command', exec: process.execPath, args: [path.join(ROOT, 'hook.js')], timeoutSec: 15 }]
    }
  });
  if (fs.existsSync(OLD_HOOK)) fs.renameSync(OLD_HOOK, OLD_HOOK + '.disabled');

  // 3. MCP 服务器：提供 retrieve_spill
  let mcpMsg;
  const rawMcp = readText(MCP_FILE);
  let mcp = { mcpServers: {} };
  let mcpOk = true;
  if (rawMcp !== null && rawMcp.trim()) {
    try { mcp = JSON.parse(rawMcp); } catch (_) { mcpOk = false; }
    if (mcpOk && !fs.existsSync(MCP_FILE + '.bak')) fs.writeFileSync(MCP_FILE + '.bak', rawMcp, 'utf8');
  }
  if (mcpOk) {
    mcp.mcpServers = mcp.mcpServers || {};
    mcp.mcpServers['token-optimizer'] = {
      type: 'local', command: process.execPath, args: [path.join(ROOT, 'mcp-server.js')], env: {}, tools: ['*']
    };
    writeJson(MCP_FILE, mcp);
    mcpMsg = MCP_FILE;
  } else {
    mcpMsg = `跳过：${MCP_FILE} 不是合法 JSON，没有改动它。模型仍可按标记里的文件路径读取原文。`;
  }

  // 4. 说明文件：只替换标记之间的一段，保留用户原有内容
  let ins = readText(INS_FILE) || '';
  ins = stripBlock(ins, '<!-- token-saver:start -->', '<!-- token-saver:end -->');
  ins = stripBlock(ins, '<!-- token-optimizer:start -->', '<!-- token-optimizer:end -->').replace(/\s*$/, '');
  const block = fs.readFileSync(path.join(ROOT, 'instructions.md'), 'utf8').trim();
  fs.writeFileSync(INS_FILE, (ins ? ins + '\n\n' : '') + block + '\n', 'utf8');

  // 5. 提前自动压缩对话
  let envMsg = '未设置（--no-compaction）';
  if (!flag('--no-compaction')) {
    const v = Number(opt('--threshold') || cfg.compactionThreshold || 0.625);
    if (!(v > 0 && v < 1)) { log('--threshold 必须在 0 和 1 之间'); process.exit(1); }
    try { envMsg = `${ENV_NAME}=${v} -> ${setEnv(v)}`; } catch (e) { envMsg = `设置失败：${e.message}，请手动设置 ${ENV_NAME}=${v}`; }
  } else {
    unsetEnv();
  }

  log('安装完成：');
  log(`  工具结果压缩 hook : ${HOOK_FILE}`);
  log(`  取回原文 MCP 工具 : ${mcpMsg}`);
  log(`  省 token 说明     : ${INS_FILE}（只改动标记之间的一段）`);
  log(`  提前压缩对话       : ${envMsg}`);
  log(`  配置 / 存档 / 统计 : ${ROOT}`);
  log('请关闭并重新打开终端，然后重新启动 copilot。可以运行下面的命令检查：');
  log(`  node "${path.join(ROOT, 'cli.js')}" doctor`);
}

// ---------- 卸载 ----------
function uninstall() {
  if (fs.existsSync(HOOK_FILE)) fs.unlinkSync(HOOK_FILE);
  const raw = readText(MCP_FILE);
  if (raw) {
    try {
      const m = JSON.parse(raw);
      if (m.mcpServers && m.mcpServers['token-optimizer']) { delete m.mcpServers['token-optimizer']; writeJson(MCP_FILE, m); }
    } catch (_) { log(`${MCP_FILE} 不是合法 JSON，请手动删除 token-optimizer 一项`); }
  }
  const ins = readText(INS_FILE);
  if (ins !== null) fs.writeFileSync(INS_FILE, stripBlock(ins, '<!-- token-optimizer:start -->', '<!-- token-optimizer:end -->').trim() + '\n', 'utf8');
  unsetEnv();
  if (flag('--purge')) fs.rmSync(ROOT, { recursive: true, force: true });
  log('已卸载。' + (flag('--purge') ? '' : `存档和统计保留在 ${ROOT}，加 --purge 可一并删除。`));
}

// ---------- 检查 ----------
function doctor() {
  let bad = 0;
  const check = (ok, msg, fix) => { log(`${ok ? '✓' : '✗'} ${msg}${ok || !fix ? '' : '\n    -> ' + fix}`); if (!ok) bad++; };
  check(parseInt(process.versions.node, 10) >= 16, `Node.js ${process.versions.node}（${process.execPath}）`, '需要 Node.js 16+');
  const r = cp.spawnSync('copilot', ['--version'], { encoding: 'utf8', shell: isWin, timeout: 20000 });
  check(r.status === 0, `copilot 命令：${r.status === 0 ? (r.stdout || '').trim().split('\n')[0] : '找不到'}`, '先安装 GitHub Copilot CLI，并确认在终端里能运行 copilot');
  check(fs.existsSync(HOOK_FILE), `hook 配置：${HOOK_FILE}`, '运行 node cli.js install');
  let mcpOk = false;
  try { mcpOk = !!JSON.parse(fs.readFileSync(MCP_FILE, 'utf8')).mcpServers['token-optimizer']; } catch (_) {}
  check(mcpOk, `MCP 配置：${MCP_FILE}`, '运行 node cli.js install；公司若禁用了 MCP，压缩仍可用，只是改用文件路径取回');
  const ins = readText(INS_FILE) || '';
  check(ins.includes('token-optimizer:start'), `说明文件：${INS_FILE}`, '运行 node cli.js install');
  const env = process.env[ENV_NAME];
  check(!!env, `${ENV_NAME}=${env || '（当前终端未生效）'}`, '重新打开终端；或用 install --no-compaction 跳过此项');
  // 实际跑一次 hook
  const sample = 'line\n'.repeat(3000) + 'Error: sample failure\n' + 'tail\n'.repeat(50);
  const input = JSON.stringify({ sessionId: 'doctor', toolName: 'bash', toolArgs: { command: 'echo' }, toolResult: { resultType: 'success', textResultForLlm: sample } });
  const h = cp.spawnSync(process.execPath, [path.join(ROOT, 'hook.js')], { input, encoding: 'utf8', timeout: 15000 });
  let hookOk = false; let got = 0;
  try { const o = JSON.parse(h.stdout); got = o.modifiedResult.textResultForLlm.length; hookOk = /SPILL_ID/.test(o.modifiedResult.textResultForLlm); } catch (_) {}
  check(hookOk, `hook 试运行：${sample.length} -> ${got} 字符`, `hook 没有正常输出。stderr: ${(h.stderr || '').slice(0, 300)}`);
  log(bad ? `\n有 ${bad} 项需要处理。` : '\n全部正常。在 copilot 里跑一条输出很长的命令，结果末尾出现 [SPILL_ID: ...] 就说明在生效。');
  log('如果都正常但真实会话里没有生效，可能是公司策略禁用了用户级 hook 或 MCP，需要找管理员确认。');
}

function showStats() {
  const s = core.stats();
  const fmt = (a) => `${a.count} 次压缩（medium ${a.medium || 0} / large ${a.large || 0}），节省 ${a.saved.toLocaleString()} 字符 ≈ ${Math.round(a.saved / 3).toLocaleString()} tokens（粗估）`;
  log('今天：' + fmt(s.today));
  log('累计：' + fmt(s.all));
  const tools = Object.entries(s.byTool).sort((a, b) => b[1].saved - a[1].saved).slice(0, 10);
  if (tools.length) { log('按工具：'); for (const [k, v] of tools) log(`  ${k || '(unknown)'}: ${v.count} 次，节省 ${v.saved.toLocaleString()} 字符`); }
  log('缓存命中和上下文占用请在 copilot 里用 /context 查看。');
}

const cmd = args[0];
if (cmd === 'install') install();
else if (cmd === 'uninstall') uninstall();
else if (cmd === 'doctor') doctor();
else if (cmd === 'stats') showStats();
else log('用法: node cli.js install | uninstall [--purge] | doctor | stats');
