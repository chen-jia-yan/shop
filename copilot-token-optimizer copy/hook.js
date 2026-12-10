#!/usr/bin/env node
'use strict';
// Copilot CLI postToolUse hook：从 stdin 读工具结果，长结果压缩后写回 stdout。
// 任何异常都静默放行（不输出 = 保持原结果），不会打断 Copilot。
let core;
try { core = require('./core'); } catch (_) { process.exit(0); }

let buf = '';
process.stdin.setEncoding('utf8');
process.stdin.on('data', (d) => { buf += d; });
process.stdin.on('end', () => {
  let data = '';
  try {
    const out = core.handleHook(buf);
    if (out) data = JSON.stringify(out);
  } catch (_) { /* fail open */ }
  process.exitCode = 0;
  // 等输出写完再退出（macOS / Windows 上管道是异步写入，直接 exit 可能截断）
  if (data) process.stdout.write(data);
});
process.stdin.on('error', () => process.exit(0));
