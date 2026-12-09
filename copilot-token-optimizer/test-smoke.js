#!/usr/bin/env node
// Smoke test: speak MCP JSON-RPC to server.js over stdio.
'use strict';
const { spawn } = require('child_process');
const path = require('path');

const env = { ...process.env, TOKEN_OPTIMIZER_SPILL_DIR: path.join(__dirname, '.openclaw/tmp/spill-test') };
const child = spawn('node', [path.join(__dirname, 'server.js')], { env, stdio: ['pipe', 'pipe', 'ignore'] });

let buf = '';
const pending = new Map();
child.stdout.on('data', (d) => {
  buf += d;
  let idx;
  while ((idx = buf.indexOf('\n')) >= 0) {
    const line = buf.slice(0, idx); buf = buf.slice(idx + 1);
    if (!line.trim()) continue;
    const msg = JSON.parse(line);
    if (msg.id && pending.has(msg.id)) { pending.get(msg.id)(msg); pending.delete(msg.id); }
  }
});

let nextId = 1;
function rpc(method, params) {
  return new Promise((res) => {
    const id = nextId++;
    pending.set(id, res);
    child.stdin.write(JSON.stringify({ jsonrpc: '2.0', id, method, params }) + '\n');
  });
}

function assert(cond, label) {
  console.log((cond ? 'PASS' : 'FAIL') + ' - ' + label);
  if (!cond) process.exitCode = 1;
}

(async () => {
  const init = await rpc('initialize', { protocolVersion: '2025-06-18', capabilities: {}, clientInfo: { name: 'test', version: '1' } });
  assert(init.result && init.result.serverInfo.name === 'copilot-token-optimizer', 'initialize handshake');
  child.stdin.write(JSON.stringify({ jsonrpc: '2.0', method: 'notifications/initialized' }) + '\n');

  const list = await rpc('tools/list', {});
  assert(list.result.tools.length === 4, 'tools/list returns 4 tools');

  // large synthetic content: 38,500 chars with recognizable head & tail
  const big = 'HEAD-MARKER line 1\n' + 'x'.repeat(38470) + '\nTAIL-MARKER last line';
  const c1 = await rpc('tools/call', { name: 'compress_result', arguments: { content: big, name: 'big log' } });
  const t1 = c1.result.content[0].text;
  assert(c1.result.isError === false, 'compress_result ok');
  assert(t1.includes('HEAD-MARKER line 1'), 'compressed keeps head');
  assert(t1.includes('TAIL-MARKER last line'), 'compressed keeps tail');
  assert(t1.includes('omitted'), 'compressed omits middle');
  assert(t1.length < 5000, 'compressed is small (got ' + t1.length + ')');
  const id = t1.match(/spill=([0-9a-f-]{36})/);
  assert(!!id, 'spill id present');
  const spillId = id && id[1];

  // determinism: same input → identical compressed output (ids/paths aside)
  const c2 = await rpc('tools/call', { name: 'compress_result', arguments: { content: big, name: 'big log' } });
  const norm = (s) => s.replace(/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/g, 'UUID');
  assert(norm(c2.result.content[0].text) === norm(t1), 'compression is deterministic');

  // recovery
  const r1 = await rpc('tools/call', { name: 'retrieve_spill', arguments: { spill_id: spillId, char_offset: 0, char_length: 50000 } });
  const rt = r1.result.content[0].text;
  assert(rt.startsWith('HEAD-MARKER line 1'), 'retrieve_spill recovers exact text');
  assert(rt.includes('TAIL-MARKER last line'), 'retrieve covers whole text');
  const r2 = await rpc('tools/call', { name: 'retrieve_spill', arguments: { spill_id: spillId, char_offset: 0, char_length: 10 } });
  assert(r2.result.content[0].text.startsWith('HEAD-MARKER') === false && r2.result.content[0].text.startsWith('HEAD-MARKE'), 'slice retrieval works');
  const r3 = await rpc('tools/call', { name: 'retrieve_spill', arguments: { spill_id: '../../etc/passwd' } });
  assert(r3.result.isError === true, 'invalid spill id rejected');

  const ls = await rpc('tools/call', { name: 'list_spills', arguments: {} });
  assert(ls.result.content[0].text.includes('big log'), 'list_spills shows entry');

  child.stdin.end();
  console.log('done');
})();
