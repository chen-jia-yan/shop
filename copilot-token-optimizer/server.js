#!/usr/bin/env node
/**
 * copilot-token-optimizer — MCP server (stdio, zero dependency)
 *
 * Ported from the core idea of dsh-token-optimizer (MIT, Snow-ea/dsh-token-optimizer):
 * deterministic, recoverable tool-result compression.
 *
 * Tools:
 *   - compress_result: compress a large text result, archive the full text
 *     as a "spill", return a deterministic compact preview + spill id.
 *   - retrieve_spill:  recover the exact archived text (optionally a slice).
 *   - list_spills:     list archived spills.
 *   - compress_file:   compress a large file the same way.
 *
 * No dependencies. Requires Node.js >= 18.
 */
'use strict';

const fs = require('fs');
const os = require('os');
const path = require('path');
const crypto = require('crypto');
const readline = require('readline');

const SERVER_NAME = 'copilot-token-optimizer';
const SERVER_VERSION = '0.1.0';

// ---------------------------------------------------------------------------
// Spill archive
// ---------------------------------------------------------------------------

const SPILL_DIR =
  process.env.TOKEN_OPTIMIZER_SPILL_DIR ||
  path.join(os.homedir(), '.copilot-token-optimizer', 'spill');
const INDEX_FILE = path.join(SPILL_DIR, 'index.json');

function ensureSpillDir() {
  fs.mkdirSync(SPILL_DIR, { recursive: true });
}

function loadIndex() {
  try {
    return JSON.parse(fs.readFileSync(INDEX_FILE, 'utf8'));
  } catch {
    return [];
  }
}

function saveIndex(entries) {
  ensureSpillDir();
  fs.writeFileSync(INDEX_FILE, JSON.stringify(entries.slice(-500), null, 2));
}

function sha256(text) {
  return crypto.createHash('sha256').update(text, 'utf8').digest('hex');
}

function spillPath(id) {
  if (!/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/.test(id)) {
    throw new Error('invalid spill id');
  }
  return path.join(SPILL_DIR, id + '.txt');
}

function archiveSpill(content, name) {
  ensureSpillDir();
  const hash = sha256(content);
  const id = crypto.randomUUID();
  fs.writeFileSync(spillPath(id), content, 'utf8');
  const entry = {
    id,
    name: String(name || 'unnamed').slice(0, 120),
    sha256: hash,
    chars: content.length,
    lines: content.split('\n').length,
    createdAt: new Date().toISOString(),
    workspace: process.cwd(),
  };
  const index = loadIndex();
  index.push(entry);
  saveIndex(index);
  return entry;
}

// ---------------------------------------------------------------------------
// Deterministic compression
// ---------------------------------------------------------------------------

function estimateTokens(text) {
  // Rough CJK-weighted estimate: CJK char ≈ 0.6 token, others ≈ 0.25 token.
  let cjk = 0;
  let other = 0;
  for (const ch of text) {
    if (/[\u2e80-\u9fff\u3040-\u30ff\uac00-\ud7af\uff00-\uffef]/.test(ch)) cjk++;
    else other++;
  }
  return Math.round(cjk * 0.6 + other * 0.25);
}

function pickMode(content, mode) {
  if (mode && mode !== 'auto') return mode;
  const n = content.length;
  if (n <= 4000) return 'inline';
  if (n <= 40000) return 'medium';
  return 'large';
}

const MODE_BUDGET = {
  inline: { head: Infinity, tail: 0 },
  medium: { head: 1500, tail: 500 },
  large: { head: 2000, tail: 800 },
};

function compressContent(content, requestedMode, name) {
  const mode = pickMode(content, requestedMode);
  const entry = archiveSpill(content, name);
  const stats =
    `chars=${entry.chars} lines=${entry.lines} ` +
    `est_tokens≈${estimateTokens(content)} sha256=${entry.sha256}`;

  if (mode === 'inline') {
    return {
      spillId: entry.id,
      mode,
      compressed:
        `[content is small, no compression | ${stats} | spill=${entry.id}]\n` +
        content,
      savingChars: 0,
    };
  }

  const budget = MODE_BUDGET[mode];
  const head = content.slice(0, budget.head);
  const tail = content.slice(content.length - budget.tail);
  const removed = content.length - head.length - tail.length;

  const text =
    `[compressed tool result | mode=${mode} | ${stats} | spill=${entry.id}]\n` +
    `[full text archived at ${spillPath(entry.id)}]\n` +
    `[recover exact text: retrieve_spill(spill_id="${entry.id}") or a slice ` +
    `with char_offset/char_length]\n` +
    `----- HEAD (${head.length} chars) -----\n` +
    head +
    `\n----- ... ${removed} chars omitted ... -----\n` +
    `----- TAIL (${budget.tail} chars) -----\n` +
    tail;

  return {
    spillId: entry.id,
    mode,
    compressed: text,
    savingChars: removed,
  };
}

// ---------------------------------------------------------------------------
// Tool definitions
// ---------------------------------------------------------------------------

const TOOLS = [
  {
    name: 'compress_result',
    description:
      'Compress a large text (tool output, log, command result) before it ' +
      'bloats the conversation. The full text is archived losslessly as a ' +
      'spill; a deterministic compact preview plus a spill id is returned. ' +
      'Use retrieve_spill to recover the exact original later. ' +
      'Rules: call this when a text result exceeds ~4000 characters instead ' +
      'of pasting it whole; keep the returned spill id.',
    inputSchema: {
      type: 'object',
      properties: {
        content: { type: 'string', description: 'The full text to compress.' },
        name: { type: 'string', description: 'A short label, e.g. "build log".' },
        mode: {
          type: 'string',
          enum: ['auto', 'inline', 'medium', 'large'],
          description: 'Compression mode. Default: auto (by size).',
        },
      },
      required: ['content'],
    },
  },
  {
    name: 'retrieve_spill',
    description:
      'Recover the exact archived original of a previously compressed result. ' +
      'Optionally fetch only a slice via char_offset (0-based) and char_length. ' +
      'Without slice parameters up to 20000 characters are returned.',
    inputSchema: {
      type: 'object',
      properties: {
        spill_id: { type: 'string', description: 'Spill id from compress_result.' },
        char_offset: { type: 'number', description: '0-based character offset.' },
        char_length: { type: 'number', description: 'Number of characters to return.' },
      },
      required: ['spill_id'],
    },
  },
  {
    name: 'list_spills',
    description: 'List archived spills (id, name, size, time). Newest last.',
    inputSchema: { type: 'object', properties: {} },
  },
  {
    name: 'compress_file',
    description:
      'Read a large file, archive it as a spill and return a compact preview ' +
      'plus spill id. Cheaper than reading a huge file into the conversation.',
    inputSchema: {
      type: 'object',
      properties: {
        path: { type: 'string', description: 'Absolute or relative file path.' },
        mode: { type: 'string', enum: ['auto', 'inline', 'medium', 'large'] },
      },
      required: ['path'],
    },
  },
];

// ---------------------------------------------------------------------------
// Tool handlers
// ---------------------------------------------------------------------------

function ok(text) {
  return { content: [{ type: 'text', text }], isError: false };
}

function fail(err) {
  return {
    content: [{ type: 'text', text: 'Error: ' + (err && err.message ? err.message : String(err)) }],
    isError: true,
  };
}

function callTool(name, args) {
  switch (name) {
    case 'compress_result': {
      if (typeof args.content !== 'string') throw new Error('content must be a string');
      const r = compressContent(args.content, args.mode, args.name);
      return ok(r.compressed);
    }
    case 'retrieve_spill': {
      const file = spillPath(String(args.spill_id));
      if (!fs.existsSync(file)) throw new Error('spill not found: ' + args.spill_id);
      const full = fs.readFileSync(file, 'utf8');
      const offset = Math.max(0, Math.floor(Number(args.char_offset) || 0));
      const hasSlice = args.char_offset !== undefined || args.char_length !== undefined;
      const length = hasSlice
        ? Math.max(0, Math.floor(Number(args.char_length) || 10000))
        : Math.min(full.length, 20000);
      const slice = full.slice(offset, offset + length);
      const note =
        `\n[spill=${args.spill_id} | showing chars ${offset}..${offset + slice.length} ` +
        `of ${full.length} total]`;
      return ok(slice + note);
    }
    case 'list_spills': {
      const index = loadIndex();
      if (!index.length) return ok('No spills archived yet.');
      return ok(JSON.stringify(index, null, 2));
    }
    case 'compress_file': {
      const p = path.resolve(String(args.path));
      const stat = fs.statSync(p);
      if (!stat.isFile()) throw new Error('not a file: ' + p);
      if (stat.size > 20 * 1024 * 1024) throw new Error('file larger than 20MB');
      const content = fs.readFileSync(p, 'utf8');
      const r = compressContent(content, args.mode, path.basename(p));
      return ok(r.compressed);
    }
    default:
      throw new Error('unknown tool: ' + name);
  }
}

// ---------------------------------------------------------------------------
// Minimal MCP stdio transport (newline-delimited JSON-RPC 2.0)
// ---------------------------------------------------------------------------

function send(msg) {
  process.stdout.write(JSON.stringify(msg) + '\n');
}

function handle(msg) {
  const { id, method, params } = msg || {};
  const isRequest = id !== undefined && id !== null;

  // Notifications (no id): acknowledge silently.
  if (!isRequest) return;

  try {
    switch (method) {
      case 'initialize':
        send({
          jsonrpc: '2.0',
          id,
          result: {
            protocolVersion: (params && params.protocolVersion) || '2025-06-18',
            capabilities: { tools: {} },
            serverInfo: { name: SERVER_NAME, version: SERVER_VERSION },
          },
        });
        break;
      case 'ping':
        send({ jsonrpc: '2.0', id, result: {} });
        break;
      case 'tools/list':
        send({ jsonrpc: '2.0', id, result: { tools: TOOLS } });
        break;
      case 'tools/call': {
        const result = callTool((params && params.name) || '', (params && params.arguments) || {});
        send({ jsonrpc: '2.0', id, result });
        break;
      }
      default:
        send({
          jsonrpc: '2.0',
          id,
          error: { code: -32601, message: 'Method not found: ' + method },
        });
    }
  } catch (err) {
    send({ jsonrpc: '2.0', id, result: fail(err) });
  }
}

const rl = readline.createInterface({ input: process.stdin, terminal: false });
rl.on('line', (line) => {
  const trimmed = line.trim();
  if (!trimmed) return;
  try {
    handle(JSON.parse(trimmed));
  } catch (err) {
    send({
      jsonrpc: '2.0',
      id: null,
      error: { code: -32700, message: 'Parse error: ' + err.message },
    });
  }
});
rl.on('close', () => process.exit(0));

process.stderr.write(`${SERVER_NAME} v${SERVER_VERSION} ready (spill dir: ${SPILL_DIR})\n`);
