#!/usr/bin/env node
'use strict';
// 自测：node test.js
// 在临时目录里运行，不会碰你真实的 ~/.copilot。
const fs = require('fs');
const os = require('os');
const path = require('path');
const cp = require('child_process');

const TMP = fs.mkdtempSync(path.join(os.tmpdir(), 'cto-test-'));
process.env.COPILOT_HOME = path.join(TMP, 'copilot home');   // 故意带空格
const core = require('./core');
const cfg = core.loadConfig();

let pass = 0; let fail = 0;
function t(name, fn) {
  try { fn(); pass++; console.log('PASS', name); } catch (e) { fail++; console.log('FAIL', name, '\n   ', e && e.message); }
}
function ok(cond, msg) { if (!cond) throw new Error(msg || 'assertion failed'); }
const hookInput = (text, tool, args) => JSON.stringify({
  sessionId: 'sess-1', timestamp: 1, cwd: TMP, toolName: tool || 'bash', toolArgs: args || { command: 'npm test' },
  toolResult: { resultType: 'success', textResultForLlm: text }
});
const outText = (o) => o.modifiedResult.textResultForLlm;
const idOf = (s) => /SPILL_ID: (sha256:[0-9a-f]{64})/.exec(s)[1];

t('小结果原样放行', () => {
  ok(core.handleHook(hookInput('hello\nworld')) === null);
  ok(core.handleHook(hookInput('x'.repeat(1199))) === null);
});

t('medium：去颜色码、合并重复行、保留头尾、带 SPILL_ID', () => {
  const text = '\x1b[32mstart\x1b[0m\n' + 'same line\n'.repeat(200) + 'Downloading 10%\rDownloading 100%\n' + 'end of output\n';
  const o = core.handleHook(hookInput(text));
  ok(o, '应该压缩');
  const s = outText(o);
  ok(!s.includes('\x1b'), '颜色码未去掉');
  ok(s.includes('[line repeated x200]'), '重复行未合并');
  ok(s.includes('Downloading 100%') && !s.includes('Downloading 10%'), '进度条未处理');
  ok(s.includes('mode=medium'), '模式不对');
  ok(s.length < text.length, '没有变短');
  ok(s.includes('end of output'), '结尾丢了');
});

t('large：首尾预览 + 保留中间报错行 + saved 数值准确', () => {
  let text = '';
  for (let i = 0; i < 3000; i++) text += `processing item ${i} ok ${'x'.repeat(i % 7)}\n`;
  text = text.replace('processing item 1500 ok', 'Error: database connection refused at item 1500');
  text += 'SUMMARY: 1 failed\n';
  const o = core.handleHook(hookInput(text));
  const s = outText(o);
  ok(s.includes('mode=large'), '模式不对');
  ok(s.includes('database connection refused'), '中间的报错行丢了');
  ok(s.includes('SUMMARY: 1 failed'), '结尾丢了');
  const saved = Number(/saved=(\d+)/.exec(s)[1]);
  ok(saved === text.length - s.length, `saved=${saved}，实际 ${text.length - s.length}`);
  ok(s.length < 3000, '压缩后仍太长：' + s.length);
});

t('取回：分页拼回完整原文（含中文和 emoji）', () => {
  const text = ('中文日志行 🚀 emoji 测试 第N行\n').repeat(2000) + '最后一行';
  const s = outText(core.handleHook(hookInput(text)));
  const id = idOf(s);
  let off = 0; let all = ''; let guard = 0;
  for (;;) {
    const r = core.retrieve(id, off, 5000);
    all += r.content;
    if (!r.hasMore) break;
    off = r.nextOffset;
    if (++guard > 100) throw new Error('死循环');
  }
  ok(all === text, '拼回的内容和原文不一致');
  ok(core.retrieve(id, 0, 10).totalChars === Array.from(text).length, 'totalChars 不对');
});

t('确定性：相同输入得到相同输出', () => {
  const text = 'abc 123\n'.repeat(500) + 'tail';
  ok(outText(core.handleHook(hookInput(text))) === outText(core.handleHook(hookInput(text))));
});

t('存档损坏时拒绝取回', () => {
  const text = 'corrupt test line\n'.repeat(400);
  const id = idOf(outText(core.handleHook(hookInput(text))));
  const file = path.join(cfg.archiveRoot, 'artifacts', id.slice(7) + '.txt');
  fs.writeFileSync(file, 'tampered');
  let threw = false;
  try { core.retrieve(id, 0, 10); } catch (e) { threw = /corrupted/.test(e.message); }
  ok(threw, '应该报 corrupted');
  core.handleHook(hookInput(text));       // 再次出现同样输出时自动修复
  ok(core.retrieve(id, 0, 10).content === text.slice(0, 10), '没有自动修复');
});

t('跳过：编辑类工具、取回工具、读取存档文件、失败结果、非法输入', () => {
  const big = 'y\n'.repeat(5000);
  ok(core.handleHook(hookInput(big, 'edit')) === null, 'edit');
  ok(core.handleHook(hookInput(big, 'token-optimizer-retrieve_spill')) === null, 'retrieve_spill');
  ok(core.handleHook(hookInput(big, 'view', { path: path.join(cfg.archiveRoot, 'artifacts', 'a.txt') })) === null, '读存档');
  ok(core.handleHook(JSON.stringify({ toolName: 'bash', toolResult: { resultType: 'failure', textResultForLlm: big } })) === null, 'failure');
  ok(core.handleHook('not json') === null, '非法 JSON');
  ok(core.handleHook('{}') === null, '空对象');
});

t('非法 spillId 报错', () => {
  let threw = false;
  try { core.retrieve('../../etc/passwd', 0, 10); } catch (_) { threw = true; }
  ok(threw);
});

t('VS Code 格式（snake_case）输入也能处理', () => {
  const o = core.handleHook(JSON.stringify({ hook_event_name: 'PostToolUse', session_id: 's', tool_name: 'bash', tool_input: {}, tool_result: { result_type: 'success', text_result_for_llm: 'z\n'.repeat(3000) } }));
  ok(o && /SPILL_ID/.test(outText(o)));
});

t('统计', () => {
  const s = core.stats();
  ok(s.all.count >= 5 && s.all.saved > 0, JSON.stringify(s.all));
});

t('hook.js 进程端到端', () => {
  const r = cp.spawnSync(process.execPath, [path.join(__dirname, 'hook.js')], { input: hookInput('w\n'.repeat(4000)), encoding: 'utf8', env: process.env });
  ok(r.status === 0, 'exit ' + r.status);
  ok(/SPILL_ID/.test(JSON.parse(r.stdout).modifiedResult.textResultForLlm), r.stdout.slice(0, 200));
  const r2 = cp.spawnSync(process.execPath, [path.join(__dirname, 'hook.js')], { input: 'garbage', encoding: 'utf8', env: process.env });
  ok(r2.status === 0 && r2.stdout === '', '非法输入应静默放行');
});

t('mcp-server.js：initialize / tools/list / tools/call', () => {
  const id = idOf(outText(core.handleHook(hookInput('mcp line\n'.repeat(1000)))));
  const msgs = [
    { jsonrpc: '2.0', id: 1, method: 'initialize', params: { protocolVersion: '2025-06-18', capabilities: {}, clientInfo: { name: 't', version: '1' } } },
    { jsonrpc: '2.0', method: 'notifications/initialized' },
    { jsonrpc: '2.0', id: 2, method: 'tools/list' },
    { jsonrpc: '2.0', id: 3, method: 'tools/call', params: { name: 'retrieve_spill', arguments: { spillId: id, offset: 0, limit: 9 } } },
    { jsonrpc: '2.0', id: 4, method: 'tools/call', params: { name: 'retrieve_spill', arguments: { spillId: 'bad' } } }
  ].map((m) => JSON.stringify(m)).join('\n') + '\n';
  const r = cp.spawnSync(process.execPath, [path.join(__dirname, 'mcp-server.js')], { input: msgs, encoding: 'utf8', env: process.env, timeout: 10000 });
  const out = r.stdout.trim().split('\n').map((l) => JSON.parse(l));
  ok(out.length === 4, '应收到 4 条回复，实际 ' + out.length + '：' + r.stdout + r.stderr);
  ok(out[0].result.serverInfo.name === 'token-optimizer', 'initialize');
  ok(out[1].result.tools[0].name === 'retrieve_spill', 'tools/list');
  ok(out[2].result.content[0].text.endsWith('\nmcp line\n'), 'tools/call 内容：' + JSON.stringify(out[2].result.content[0].text));
  ok(out[3].result.isError === true, '非法 id 应返回 isError');
});

t('cli.js install / doctor 不报错，uninstall 恢复用户原有内容', () => {
  const home = path.join(TMP, 'fake home');
  fs.mkdirSync(path.join(home, '.copilot'), { recursive: true });
  fs.writeFileSync(path.join(home, '.copilot', 'copilot-instructions.md'), '# my rules\n- use pnpm\n');
  fs.writeFileSync(path.join(home, '.copilot', 'mcp-config.json'), JSON.stringify({ mcpServers: { other: { type: 'local', command: 'x' } } }));
  const env = Object.assign({}, process.env, { HOME: home, USERPROFILE: home, COPILOT_HOME: path.join(home, '.copilot'), TOKEN_OPTIMIZER_SKIP_ENV: '1' });
  const run = (...a) => cp.spawnSync(process.execPath, [path.join(__dirname, 'cli.js'), ...a], { encoding: 'utf8', env });
  const i1 = run('install'); ok(i1.status === 0, i1.stderr);
  const i2 = run('install'); ok(i2.status === 0, i2.stderr);
  const ins = fs.readFileSync(path.join(home, '.copilot', 'copilot-instructions.md'), 'utf8');
  ok(ins.includes('use pnpm') && ins.split('token-optimizer:start').length === 2, '说明文件重复或丢失原内容');
  const mcp = JSON.parse(fs.readFileSync(path.join(home, '.copilot', 'mcp-config.json'), 'utf8'));
  ok(mcp.mcpServers.other && mcp.mcpServers['token-optimizer'], 'MCP 配置合并失败');
  const hook = JSON.parse(fs.readFileSync(path.join(home, '.copilot', 'hooks', 'token-optimizer.json'), 'utf8'));
  ok(hook.hooks.postToolUse[0].exec === process.execPath, 'hook 配置不对');
  const u = run('uninstall', '--purge'); ok(u.status === 0, u.stderr);
  const ins2 = fs.readFileSync(path.join(home, '.copilot', 'copilot-instructions.md'), 'utf8');
  ok(ins2.trim() === '# my rules\n- use pnpm', '卸载后说明文件不对：' + JSON.stringify(ins2));
  const mcp2 = JSON.parse(fs.readFileSync(path.join(home, '.copilot', 'mcp-config.json'), 'utf8'));
  ok(mcp2.mcpServers.other && !mcp2.mcpServers['token-optimizer'], '卸载后 MCP 配置不对');
});

fs.rmSync(TMP, { recursive: true, force: true });
console.log(`\n${pass} passed, ${fail} failed`);
process.exit(fail ? 1 : 0);
