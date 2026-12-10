#!/bin/bash
# 本地 MCP 服务器（stdio，macOS / Linux）：给 Copilot 提供 retrieve_spill 工具，按 SPILL_ID 精确取回被压缩前的原文。
# stdout 只输出 JSON-RPC 消息；日志写 stderr。
D="${BASH_SOURCE[0]%/*}"; [ "$D" = "${BASH_SOURCE[0]}" ] && D="."
CH="${COPILOT_HOME:-$HOME/.copilot}"
ROOT="${TOKEN_OPTIMIZER_HOME:-$CH/token-optimizer}"
TO_ARCHIVE=""; TO_RETENTION=14
[ -f "$ROOT/config.sh" ] && . "$ROOT/config.sh"
ARCH="${TO_ARCHIVE:-$ROOT/spill}"
VERSION="1.0.0"

sha_of() {
  if [ -n "$TO_SHA_CMD" ]; then bash "$TO_SHA_CMD" "$1"
  elif command -v shasum >/dev/null 2>&1; then shasum -a 256 "$1"
  else sha256sum "$1"
  fi 2>/dev/null | awk '{print $1}'
}

# 启动时清理过期存档
if [ "${TO_RETENTION:-0}" -gt 0 ] 2>/dev/null; then
  find "$ARCH/artifacts" -type f -name '*.txt' -mtime +"$TO_RETENTION" -exec rm -f {} + 2>/dev/null
  find "$ARCH/sessions" -mindepth 1 -maxdepth 1 -type d -mtime +"$TO_RETENTION" -exec rm -rf {} + 2>/dev/null
fi

TOOLS='{"name":"retrieve_spill","description":"Retrieve the complete original text of a tool result that was trimmed by token-optimizer. Use the spillId from a [SPILL_ID: ...] marker. Returns an exact window of characters; call again with nextOffset while hasMore is true. Prefer small windows around what you need.","inputSchema":{"type":"object","properties":{"spillId":{"type":"string","description":"The id from the marker, e.g. \"sha256:<64 hex>\""},"offset":{"type":"integer","minimum":0,"default":0,"description":"Start position in characters"},"limit":{"type":"integer","minimum":1,"maximum":65536,"default":8192,"description":"Number of characters to return"}},"required":["spillId"]}}'

re_id='"id"[[:space:]]*:[[:space:]]*("[^"]*"|-?[0-9]+)'
re_method='"method"[[:space:]]*:[[:space:]]*"([^"]*)"'
re_pv='"protocolVersion"[[:space:]]*:[[:space:]]*"([^"]*)"'
re_name='"name"[[:space:]]*:[[:space:]]*"([^"]*)"'
re_spill='"spillId"[[:space:]]*:[[:space:]]*"(sha256:[0-9a-f]{64})"'
re_offset='"offset"[[:space:]]*:[[:space:]]*([0-9]+)'
re_limit='"limit"[[:space:]]*:[[:space:]]*([0-9]+)'

tool_error() {   # $1=id $2=纯 ASCII 消息（不含引号）
  printf '{"jsonrpc":"2.0","id":%s,"result":{"content":[{"type":"text","text":"%s"}],"isError":true}}\n' "$1" "$2"
}

while IFS= read -r line || [ -n "$line" ]; do
  [ -n "$line" ] || continue
  [[ $line =~ $re_id ]] || continue          # 没有 id 的是通知，不回复
  id="${BASH_REMATCH[1]}"
  method=""; [[ $line =~ $re_method ]] && method="${BASH_REMATCH[1]}"
  case "$method" in
    initialize)
      pv="2025-06-18"; [[ $line =~ $re_pv ]] && pv="${BASH_REMATCH[1]}"
      printf '{"jsonrpc":"2.0","id":%s,"result":{"protocolVersion":"%s","capabilities":{"tools":{}},"serverInfo":{"name":"token-optimizer","version":"%s"}}}\n' "$id" "$pv" "$VERSION"
      ;;
    ping)
      printf '{"jsonrpc":"2.0","id":%s,"result":{}}\n' "$id"
      ;;
    tools/list)
      printf '{"jsonrpc":"2.0","id":%s,"result":{"tools":[%s]}}\n' "$id" "$TOOLS"
      ;;
    tools/call)
      name=""; [[ $line =~ $re_name ]] && name="${BASH_REMATCH[1]}"
      if [ "$name" != retrieve_spill ]; then
        printf '{"jsonrpc":"2.0","id":%s,"error":{"code":-32602,"message":"Unknown tool"}}\n' "$id"; continue
      fi
      if ! [[ $line =~ $re_spill ]]; then tool_error "$id" 'Invalid spillId; expected sha256:<64 hex>'; continue; fi
      sid="${BASH_REMATCH[1]}"
      off=0; [[ $line =~ $re_offset ]] && off="${BASH_REMATCH[1]}"
      lim=8192; [[ $line =~ $re_limit ]] && lim="${BASH_REMATCH[1]}"
      file="$ARCH/artifacts/${sid#sha256:}.txt"
      if [ ! -f "$file" ]; then tool_error "$id" "Spill not found (it may have expired): $sid"; continue; fi
      if [ "$(sha_of "$file")" != "${sid#sha256:}" ]; then tool_error "$id" "Spill artifact is corrupted (hash mismatch): $sid"; continue; fi
      printf '{"jsonrpc":"2.0","id":%s,"result":{"content":[{"type":"text","text":"' "$id"
      LC_ALL=C awk -v off="$off" -v lim="$lim" -v sid="$sid" -f "$D/retrieve.awk" "$file"
      printf '"}]}}\n'
      ;;
    *)
      printf '{"jsonrpc":"2.0","id":%s,"error":{"code":-32601,"message":"Method not found"}}\n' "$id"
      ;;
  esac
done
