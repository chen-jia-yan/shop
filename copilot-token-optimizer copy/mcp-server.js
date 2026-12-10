#!/usr/bin/env node
'use strict';
// 本地 MCP 服务器（stdio），给 Copilot 提供 retrieve_spill 工具，按 SPILL_ID 精确取回被压缩前的完整原文。
// 日志只写 stderr，stdout 只输出 JSON-RPC 消息。
const readline = require('readline');
const core = require('./core');

try { core.prune(); } catch (_) {}   // 每次启动会话时顺便清理过期存档

const TOOLS = [{
  name: 'retrieve_spill',
  description: 'Retrieve the complete original text of a tool result that was trimmed by token-optimizer. ' +
    'Use the spillId from a [SPILL_ID: ...] marker. Returns an exact window of characters; ' +
    'call again with nextOffset while hasMore is true. Prefer small windows around what you need.',
  inputSchema: {
    type: 'object',
    properties: {
      spillId: { type: 'string', description: 'The id from the marker, e.g. "sha256:<64 hex>"' },
      offset: { type: 'integer', minimum: 0, default: 0, description: 'Start position in characters' },
      limit: { type: 'integer', minimum: 1, maximum: 65536, default: 8192, description: 'Number of characters to return' }
    },
    required: ['spillId']
  }
}];

const send = (o) => process.stdout.write(JSON.stringify(o) + '\n');
const reply = (id, result) => send({ jsonrpc: '2.0', id, result });
const fail = (id, code, message) => send({ jsonrpc: '2.0', id, error: { code, message } });

function handle(m) {
  if (!m || m.id === undefined || m.id === null) return;   // 通知消息不需要回复
  const p = m.params || {};
  switch (m.method) {
    case 'initialize':
      return reply(m.id, {
        protocolVersion: p.protocolVersion || '2025-06-18',
        capabilities: { tools: {} },
        serverInfo: { name: 'token-optimizer', version: core.VERSION }
      });
    case 'ping':
      return reply(m.id, {});
    case 'tools/list':
      return reply(m.id, { tools: TOOLS });
    case 'tools/call': {
      if (p.name !== 'retrieve_spill') return fail(m.id, -32602, 'Unknown tool: ' + p.name);
      const a = p.arguments || {};
      try {
        const r = core.retrieve(a.spillId, a.offset, a.limit);
        const meta = { spillId: r.spillId, offset: r.offset, returnedChars: r.returnedChars, totalChars: r.totalChars, hasMore: r.hasMore, nextOffset: r.nextOffset };
        return reply(m.id, { content: [{ type: 'text', text: JSON.stringify(meta) + '\n' + r.content }] });
      } catch (e) {
        return reply(m.id, { content: [{ type: 'text', text: String(e.message || e) }], isError: true });
      }
    }
    default:
      return fail(m.id, -32601, 'Method not found: ' + m.method);
  }
}

const rl = readline.createInterface({ input: process.stdin });
rl.on('line', (line) => {
  line = line.trim();
  if (!line) return;
  let msg;
  try { msg = JSON.parse(line); } catch (_) { return; }
  try { handle(msg); } catch (e) { process.stderr.write('token-optimizer: ' + (e && e.stack || e) + '\n'); }
});
rl.on('close', () => { process.exitCode = 0; });   // 不强制 exit，让未写完的回复先发出去
