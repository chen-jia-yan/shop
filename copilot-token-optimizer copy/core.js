'use strict';
// copilot-token-optimizer 核心逻辑：工具结果分级压缩 + 可恢复存档 + 统计
// 参考 dsh-token-optimizer 的设计，改写为 GitHub Copilot CLI 可用的版本。零依赖，Windows/macOS/Linux 通用。
const fs = require('fs');
const path = require('path');
const os = require('os');
const crypto = require('crypto');

const VERSION = '1.0.0';
const COPILOT_HOME = process.env.COPILOT_HOME || path.join(os.homedir(), '.copilot');
const ROOT = process.env.TOKEN_OPTIMIZER_HOME || path.join(COPILOT_HOME, 'token-optimizer');

const DEFAULTS = {
  enabled: true,
  smallResultChars: 1200,   // 短于此长度：原样放行，保持字节一致，不影响前缀缓存
  largeResultChars: 12000,  // 达到此长度：large 模式，只留首尾预览
  mediumHeadChars: 4096,    // medium 模式保留的开头字符数
  mediumTailChars: 1024,    // medium 模式保留的结尾字符数
  previewChars: 1000,       // large 模式首尾预览总预算
  keepErrorLines: 40,       // large 模式额外保留被省略部分中的报错行（原插件没有，可设 0 关闭）
  collapseSimilar: true,    // 合并只有数字不同的连续行（原插件没有，可设 false 关闭）
  retentionDays: 14,        // 存档保留天数（原插件永久保留；设 0 表示永不清理）
  compactionThreshold: 0.625, // 提前自动压缩对话的阈值（通过环境变量生效，见 cli.js）
  archiveRoot: '',          // 留空 = <COPILOT_HOME>/token-optimizer/spill
  // 这些工具的结果不压缩：编辑/创建文件、子代理结果、问用户、取回工具本身
  skipTools: '^(edit|create|write|str_replace_editor|apply_patch|ask_user|update_todo|task|report_intent)$|retrieve_spill|token[-_]optimizer'
};

function loadConfig() {
  let user = {};
  try { user = JSON.parse(fs.readFileSync(path.join(ROOT, 'config.json'), 'utf8')); } catch (_) { /* 用默认值 */ }
  const cfg = Object.assign({}, DEFAULTS, user);
  if (!cfg.archiveRoot) cfg.archiveRoot = path.join(ROOT, 'spill');
  return cfg;
}

const sha256 = (s) => crypto.createHash('sha256').update(s, 'utf8').digest('hex');

// 不在代理对（emoji 等）中间切断
function cutIndex(s, i) {
  if (i <= 0) return 0;
  if (i >= s.length) return s.length;
  const c = s.charCodeAt(i);
  return (c >= 0xDC00 && c <= 0xDFFF) ? i - 1 : i;
}

// ---------- 规范化 ----------
const ANSI = /\x1b\[[0-?]*[ -\/]*[@-~]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b[@-Z\\-_]/g;

function normalizeLines(text) {
  return text.replace(ANSI, '').replace(/\r\n/g, '\n').split('\n').map((l) => {
    const i = l.lastIndexOf('\r');          // 进度条：只保留最后一次刷新
    if (i >= 0) l = l.slice(i + 1);
    return l.replace(/[ \t]+$/, '');
  });
}

const keyOf = (l, similar) => (similar ? l.replace(/\d+/g, '#') : l);

function collapse(lines, similar) {
  const out = [];
  let i = 0;
  while (i < lines.length) {
    const key = keyOf(lines[i], similar);
    let j = i + 1;
    while (j < lines.length && keyOf(lines[j], similar) === key) j++;
    const n = j - i;
    if (lines[i] === '') {
      out.push('');                          // 连续空行只留一行
    } else if (n >= 3) {
      let same = true;
      for (let k = i + 1; k < j; k++) if (lines[k] !== lines[i]) { same = false; break; }
      if (same) out.push(lines[i], `[line repeated x${n}]`);
      else out.push(lines[i], `[... ${n - 2} similar lines]`, lines[j - 1]);
    } else {
      for (let k = i; k < j; k++) out.push(lines[k]);
    }
    i = j;
  }
  while (out.length && out[0] === '') out.shift();
  while (out.length && out[out.length - 1] === '') out.pop();
  return out;
}

// 按行边界切成 头 / 中 / 尾
function split(t, head, tail) {
  if (t.length <= head + tail) return null;
  let h = cutIndex(t, head);
  const nl = t.lastIndexOf('\n', h);
  if (nl > head * 0.5) h = nl;
  let ts = cutIndex(t, t.length - tail);
  const nl2 = t.indexOf('\n', ts);
  if (nl2 >= 0 && nl2 + 1 < t.length && t.length - (nl2 + 1) > tail * 0.5) ts = nl2 + 1;
  if (ts <= h) return null;
  return { head: t.slice(0, h).replace(/\n+$/, ''), mid: t.slice(h, ts), tail: t.slice(ts).replace(/^\n+/, '') };
}

const omittedNote = (mid) => `[... ${mid.split('\n').length} lines (${mid.length} chars) omitted ...]`;

const ERR = /\b(error|errors|exception|fail|failed|failure|failing|panic|traceback|fatal|assert|assertion|denied|cannot|undefined|not found|warn|warning)\b|错误|失败|异常|警告/i;

function keyLines(mid, max) {
  if (!max) return [];
  const out = [];
  for (const l of mid.split('\n')) {
    if (!ERR.test(l)) continue;
    const s = l.length > 300 ? l.slice(0, cutIndex(l, 300)) + ' …' : l;
    if (out[out.length - 1] !== s) out.push(s);
    if (out.length >= max) break;
  }
  return out;
}

function marker(id, mode, original, saved, file) {
  return `[SPILL_ID: sha256:${id}; mode=${mode}; original=${original}; saved=${saved}] ` +
    `Content was trimmed, not lost. Retrieve the complete original with retrieve_spill(spillId="sha256:${id}") ` +
    `(supports offset/limit). If that tool is unavailable, view or grep this file instead: ${file}`;
}

// ---------- 存档 ----------
function saveArchive(cfg, id, text, sessionId) {
  const dir = path.join(cfg.archiveRoot, 'artifacts');
  fs.mkdirSync(dir, { recursive: true });
  const file = path.join(dir, id + '.txt');
  let ok = false;
  try { ok = sha256(fs.readFileSync(file, 'utf8')) === id; } catch (_) { ok = false; }
  if (!ok) {
    const tmp = `${file}.${process.pid}.${crypto.randomBytes(4).toString('hex')}.tmp`;
    fs.writeFileSync(tmp, text, 'utf8');
    try { fs.renameSync(tmp, file); } catch (e) { try { fs.unlinkSync(tmp); } catch (_) {} if (!fs.existsSync(file)) throw e; }
    if (sha256(fs.readFileSync(file, 'utf8')) !== id) throw new Error('archive verify failed');
  } else {
    const now = new Date();
    try { fs.utimesSync(file, now, now); } catch (_) {}  // 刷新时间，避免被清理
  }
  if (sessionId) {
    const sdir = path.join(cfg.archiveRoot, 'sessions', sha256(String(sessionId)));
    fs.mkdirSync(sdir, { recursive: true });
    fs.appendFileSync(path.join(sdir, 'index.jsonl'), JSON.stringify({ id: 'sha256:' + id, t: Date.now() }) + '\n');
  }
  return file;
}

// ---------- 压缩 ----------
function compressText(text, cfg, sessionId) {
  const n = text.length;
  if (n < cfg.smallResultChars) return null;
  const norm = collapse(normalizeLines(text), cfg.collapseSimilar).join('\n');
  const mode = n >= cfg.largeResultChars ? 'large' : 'medium';
  let body;
  if (mode === 'medium') {
    const p = split(norm, cfg.mediumHeadChars, cfg.mediumTailChars);
    body = p ? `${p.head}\n${omittedNote(p.mid)}\n${p.tail}` : norm;
  } else {
    const hp = Math.round(cfg.previewChars * 0.6);
    const p = split(norm, hp, cfg.previewChars - hp);
    if (!p) {
      body = norm;
    } else {
      const keys = keyLines(p.mid, cfg.keepErrorLines);
      body = `${p.head}\n${omittedNote(p.mid)}` +
        (keys.length ? `\n[key lines from the omitted part]\n${keys.join('\n')}` : '') +
        `\n${p.tail}`;
    }
  }
  const id = sha256(text);
  const file = path.join(cfg.archiveRoot, 'artifacts', id + '.txt');
  let saved = 0;
  let out = '';
  for (let k = 0; k < 6; k++) {          // 让 marker 里的 saved 等于真实节省量
    out = `${body}\n\n${marker(id, mode, n, saved, file)}`;
    const s = n - out.length;
    if (s === saved) break;
    saved = s;
  }
  if (out.length >= n) return null;       // 省不下来就不替换
  saveArchive(cfg, id, text, sessionId);  // 存档失败会抛错 -> 调用方原样放行，绝不丢信息
  return { text: out, mode, original: n, final: out.length, saved: n - out.length, id };
}

function refersToArchive(s, root) {
  const norm = (x) => x.replace(/\\\\/g, '/').replace(/\\/g, '/').toLowerCase();
  return norm(s).includes(norm(root));
}

function appendLedger(e) {
  try {
    fs.mkdirSync(ROOT, { recursive: true });
    fs.appendFileSync(path.join(ROOT, 'ledger.jsonl'), JSON.stringify(e) + '\n');
  } catch (_) { /* 统计失败不影响主流程 */ }
}

// postToolUse hook 入口：返回要写到 stdout 的对象，或 null（不改动）
function handleHook(raw) {
  const cfg = loadConfig();
  if (!cfg.enabled) return null;
  let j;
  try { j = JSON.parse(raw); } catch (_) { return null; }
  if (!j || typeof j !== 'object') return null;
  const tool = String(j.toolName || j.tool_name || '');
  const res = j.toolResult || j.tool_result || {};
  const text = typeof res.textResultForLlm === 'string' ? res.textResultForLlm : res.text_result_for_llm;
  const type = res.resultType || res.result_type || 'success';
  if (typeof text !== 'string' || type !== 'success') return null;
  if (cfg.skipTools && new RegExp(cfg.skipTools, 'i').test(tool)) return null;
  const args = j.toolArgs !== undefined ? j.toolArgs : j.tool_input;
  const argStr = typeof args === 'string' ? args : (JSON.stringify(args) || '');
  if (refersToArchive(argStr, cfg.archiveRoot)) return null;   // 模型在读存档原文，别再压缩
  let r;
  try { r = compressText(text, cfg, j.sessionId || j.session_id); } catch (_) { return null; }
  if (!r) return null;
  appendLedger({ t: Date.now(), tool, mode: r.mode, original: r.original, final: r.final, saved: r.saved, id: r.id });
  return { modifiedResult: { resultType: 'success', textResultForLlm: r.text } };
}

// ---------- 取回 ----------
function retrieve(spillId, offset, limit, cfg) {
  cfg = cfg || loadConfig();
  const m = /^sha256:([0-9a-f]{64})$/.exec(String(spillId || '').trim());
  if (!m) throw new Error('Invalid spillId; expected "sha256:<64 hex>"');
  const file = path.join(cfg.archiveRoot, 'artifacts', m[1] + '.txt');
  let text;
  try { text = fs.readFileSync(file, 'utf8'); } catch (_) { throw new Error('Spill not found (it may have expired): ' + spillId); }
  if (sha256(text) !== m[1]) throw new Error('Spill artifact is corrupted (hash mismatch): ' + spillId);
  const cps = Array.from(text);           // 按 Unicode 字符（code point）计数
  const off = Math.max(0, Math.floor(Number(offset) || 0));
  const lim = Math.min(Math.max(1, Math.floor(Number(limit) || 8192)), 65536);
  const chunk = cps.slice(off, off + lim);
  const hasMore = off + chunk.length < cps.length;
  return {
    spillId: 'sha256:' + m[1], offset: off, limit: lim, totalChars: cps.length,
    returnedChars: chunk.length, hasMore, nextOffset: hasMore ? off + chunk.length : null,
    content: chunk.join('')
  };
}

// ---------- 清理过期存档 ----------
function prune(cfg) {
  cfg = cfg || loadConfig();
  if (!cfg.retentionDays || cfg.retentionDays <= 0) return 0;
  const cutoff = Date.now() - cfg.retentionDays * 86400000;
  let removed = 0;
  for (const sub of ['artifacts', 'sessions']) {
    const dir = path.join(cfg.archiveRoot, sub);
    let names = [];
    try { names = fs.readdirSync(dir); } catch (_) { continue; }
    for (const name of names) {
      const p = path.join(dir, name);
      try {
        if (fs.statSync(p).mtimeMs < cutoff) { fs.rmSync(p, { recursive: true, force: true }); removed++; }
      } catch (_) {}
    }
  }
  return removed;
}

// ---------- 统计 ----------
function stats() {
  let lines = [];
  try { lines = fs.readFileSync(path.join(ROOT, 'ledger.jsonl'), 'utf8').split('\n'); } catch (_) {}
  const dayStart = new Date(); dayStart.setHours(0, 0, 0, 0);
  const agg = () => ({ count: 0, medium: 0, large: 0, original: 0, saved: 0 });
  const all = agg(); const today = agg(); const byTool = {};
  for (const l of lines) {
    if (!l.trim()) continue;
    let e; try { e = JSON.parse(l); } catch (_) { continue; }
    for (const a of e.t >= dayStart.getTime() ? [all, today] : [all]) {
      a.count++; a[e.mode] = (a[e.mode] || 0) + 1; a.original += e.original || 0; a.saved += e.saved || 0;
    }
    const b = byTool[e.tool] || (byTool[e.tool] = agg());
    b.count++; b.saved += e.saved || 0;
  }
  return { all, today, byTool };
}

module.exports = {
  VERSION, COPILOT_HOME, ROOT, DEFAULTS, loadConfig, sha256,
  normalizeLines, collapse, compressText, handleHook, retrieve, prune, stats
};
