// mcp-edit.js —— 用 macOS 自带的 JavaScript（osascript -l JavaScript）安全地修改 ~/.copilot/mcp-config.json
// 用法：osascript -l JavaScript mcp-edit.js add|remove|has 配置文件 服务名 [命令 参数...]
ObjC.import('Foundation');

function readText(p) {
  const s = $.NSString.stringWithContentsOfFileEncodingError(p, $.NSUTF8StringEncoding, null);
  if (!s || s.isNil()) return null;
  return ObjC.unwrap(s);
}
function writeText(p, t) {
  const ok = $.NSString.alloc.initWithUTF8String(t).writeToFileAtomicallyEncodingError(p, true, $.NSUTF8StringEncoding, null);
  if (!ok) throw new Error('cannot write ' + p);
}

function run(argv) {
  const action = argv[0], file = argv[1], name = argv[2];
  const raw = readText(file);
  let cfg = { mcpServers: {} };
  if (raw !== null && raw.trim() !== '') {
    cfg = JSON.parse(raw);                       // 不是合法 JSON 会直接报错，不会覆盖文件
    if (!cfg.mcpServers || typeof cfg.mcpServers !== 'object') cfg.mcpServers = {};
  }
  if (action === 'has') return cfg.mcpServers[name] ? 'yes' : 'no';
  if (action === 'add') {
    if (raw !== null && raw.trim() !== '' && readText(file + '.bak') === null) writeText(file + '.bak', raw);
    cfg.mcpServers[name] = { type: 'local', command: argv[3], args: argv.slice(4), env: {}, tools: ['*'] };
  } else if (action === 'remove') {
    if (raw === null || !cfg.mcpServers[name]) return 'absent';
    delete cfg.mcpServers[name];
  } else {
    throw new Error('unknown action ' + action);
  }
  writeText(file, JSON.stringify(cfg, null, 2) + '\n');
  return 'ok';
}
