#!/bin/bash
# copilot-token-optimizer（macOS / Linux）管理脚本，只用系统自带工具
#   bash cto.sh install [--threshold 0.625] [--no-compaction]   安装 / 更新
#   bash cto.sh uninstall [--purge]                              卸载（--purge 同时删除存档）
#   bash cto.sh doctor                                           检查是否生效
#   bash cto.sh stats                                            查看节省统计
SRC="${BASH_SOURCE[0]%/*}"; [ "$SRC" = "${BASH_SOURCE[0]}" ] && SRC="."
SRC="$(cd "$SRC" && pwd)"
CH="${COPILOT_HOME:-$HOME/.copilot}"
ROOT="${TOKEN_OPTIMIZER_HOME:-$CH/token-optimizer}"
HOOK_FILE="$CH/hooks/token-optimizer.json"
OLD_HOOK="$CH/hooks/token-saver.json"
MCP_FILE="$CH/mcp-config.json"
INS_FILE="$CH/copilot-instructions.md"
ENV_NAME="COPILOT_BACKGROUND_COMPACTION_THRESHOLD"
RC_START="# >>> copilot-token-optimizer >>>"
RC_END="# <<< copilot-token-optimizer <<<"
FILES="decode.awk compress.awk retrieve.awk hook.sh mcp-server.sh cto.sh mcp-edit.js instructions.md test.sh README.md"

cmd="${1:-help}"; shift 2>/dev/null
threshold=0.625; nocompact=0; purge=0
while [ $# -gt 0 ]; do
  case "$1" in
    --threshold) threshold="$2"; shift 2 ;;
    --no-compaction) nocompact=1; shift ;;
    --purge) purge=1; shift ;;
    *) shift ;;
  esac
done

# 删除文件里 start..end 之间的一段（含标记），保留其它内容
strip_block() {   # $1=文件 $2=开始标记 $3=结束标记
  [ -f "$1" ] || return 0
  LC_ALL=C awk -v a="$2" -v b="$3" '
    index($0, a) { skip = 1; next }
    skip && index($0, b) { skip = 0; next }
    !skip { lines[++n] = $0 }
    END { while (n > 0 && lines[n] == "") n--; for (i = 1; i <= n; i++) print lines[i] }' "$1" > "$1.tmp.$$" && mv -f "$1.tmp.$$" "$1"
}
json_str() { printf '%s' "$1" | LC_ALL=C awk 'BEGIN{RS="\001"} {s=s (NR>1?RS:"") $0} END{ gsub(/\\/,"\\\\",s); gsub(/"/,"\\\"",s); printf "%s", s }'; }
is_mac() { [ "$(uname -s 2>/dev/null)" = Darwin ]; }

mcp_edit() {   # add|remove|has
  if [ -n "$TO_SKIP_MCP" ]; then echo skipped; return 0; fi
  if is_mac && command -v osascript >/dev/null 2>&1; then
    osascript -l JavaScript "$ROOT/mcp-edit.js" "$@" 2>&1
    return $?
  fi
  # Linux：没有 osascript
  case "$1" in
    add)
      if [ ! -s "$MCP_FILE" ]; then
        printf '{\n  "mcpServers": {\n    "token-optimizer": {\n      "type": "local",\n      "command": "/bin/bash",\n      "args": ["%s"],\n      "env": {},\n      "tools": ["*"]\n    }\n  }\n}\n' "$(json_str "$ROOT/mcp-server.sh")" > "$MCP_FILE" && echo ok
      elif grep -q '"token-optimizer"' "$MCP_FILE"; then echo ok
      elif command -v copilot >/dev/null 2>&1 && copilot mcp add token-optimizer -- /bin/bash "$ROOT/mcp-server.sh" >/dev/null 2>&1; then echo ok
      else echo "manual"; return 1
      fi ;;
    has) grep -q '"token-optimizer"' "$MCP_FILE" 2>/dev/null && echo yes || echo no ;;
    remove) echo "manual"; return 1 ;;
  esac
}

install() {
  mkdir -p "$ROOT" "$CH/hooks" || exit 1
  if [ "$SRC" != "$(cd "$ROOT" && pwd)" ]; then
    for f in $FILES; do [ -f "$SRC/$f" ] && cp "$SRC/$f" "$ROOT/$f"; done
  fi
  if [ ! -f "$ROOT/config.sh" ]; then
    cat > "$ROOT/config.sh" <<'EOF'
# copilot-token-optimizer 配置（改完立即生效，不用重装）
TO_ENABLED=1        # 0 = 临时关闭压缩
TO_SMALL=1200       # 短于此字符数原样放行
TO_LARGE=12000      # 达到此字符数用 large 模式（只留首尾预览）
TO_MHEAD=6000       # medium 模式保留开头字符数
TO_MTAIL=2000       # medium 模式保留结尾字符数
TO_PREVIEW=2000     # large 模式首尾预览总字符数
TO_KEEP=60          # large 模式额外保留的报错行数（0 关闭）
TO_SIMILAR=1        # 合并只差数字的连续行（0 关闭）
TO_RETENTION=14     # 存档保留天数（0 = 永久）
TO_ARCHIVE=""       # 存档目录，留空 = ~/.copilot/token-optimizer/spill
EOF
  fi

  # matcher：编辑文件、问用户等工具的结果不会很长，直接不触发 hook
  printf '{\n  "version": 1,\n  "hooks": {\n    "postToolUse": [\n      {\n        "type": "command",\n        "matcher": "(?!(?:view|grep|glob|edit|create|write|str_replace_editor|apply_patch|ask_user|update_todo|task|report_intent)$).*",\n        "exec": "/bin/bash",\n        "args": ["%s"],\n        "timeoutSec": 15\n      }\n    ]\n  }\n}\n' "$(json_str "$ROOT/hook.sh")" > "$HOOK_FILE"
  [ -f "$OLD_HOOK" ] && mv -f "$OLD_HOOK" "$OLD_HOOK.disabled"

  mcp_res="$(mcp_edit add "$MCP_FILE" token-optimizer /bin/bash "$ROOT/mcp-server.sh")"
  case "$mcp_res" in
    ok|skipped) mcp_msg="$MCP_FILE" ;;
    *) mcp_msg="没有自动配置（$mcp_res）。压缩照常工作，模型会按标记里的文件路径读取原文。也可以运行：copilot mcp add token-optimizer -- /bin/bash \"$ROOT/mcp-server.sh\"" ;;
  esac

  touch "$INS_FILE"
  strip_block "$INS_FILE" '<!-- token-saver:start -->' '<!-- token-saver:end -->'
  strip_block "$INS_FILE" '<!-- token-optimizer:start -->' '<!-- token-optimizer:end -->'
  [ -s "$INS_FILE" ] && printf '\n' >> "$INS_FILE"
  cat "$ROOT/instructions.md" >> "$INS_FILE"

  env_msg="未设置（--no-compaction）"
  for rc in .zshrc .bashrc; do
    f="$HOME/$rc"
    if [ -f "$f" ] || { [ "$rc" = .zshrc ] && is_mac; }; then
      touch "$f"; strip_block "$f" "$RC_START" "$RC_END"
      if [ "$nocompact" = 0 ]; then
        printf '\n%s\nexport %s=%s\n%s\n' "$RC_START" "$ENV_NAME" "$threshold" "$RC_END" >> "$f"
        env_msg="$ENV_NAME=$threshold -> ~/$rc"
      fi
    fi
  done

  echo "安装完成："
  echo "  工具结果压缩 hook : $HOOK_FILE"
  echo "  取回原文 MCP 工具 : $mcp_msg"
  echo "  省 token 说明     : $INS_FILE（只改动标记之间的一段）"
  echo "  提前压缩对话       : $env_msg"
  echo "  配置 / 存档 / 统计 : $ROOT"
  echo "请重新打开终端，再启动 copilot。检查：bash \"$ROOT/cto.sh\" doctor"
}

uninstall() {
  rm -f "$HOOK_FILE"
  r="$(mcp_edit remove "$MCP_FILE" token-optimizer)" || echo "请手动从 $MCP_FILE 删除 token-optimizer 一项"
  strip_block "$INS_FILE" '<!-- token-optimizer:start -->' '<!-- token-optimizer:end -->'
  for rc in .zshrc .bashrc; do strip_block "$HOME/$rc" "$RC_START" "$RC_END"; done
  if [ "$purge" = 1 ]; then rm -rf "$ROOT"; echo "已卸载，并删除了 $ROOT"
  else echo "已卸载。存档和统计保留在 $ROOT，加 --purge 可一并删除。"; fi
}

doctor() {
  bad=0
  chk() { if [ "$1" = 0 ]; then echo "✓ $2"; else echo "✗ $2"; [ -n "$3" ] && echo "    -> $3"; bad=$((bad+1)); fi; }
  { shasum -a 256 /dev/null >/dev/null 2>&1 || sha256sum /dev/null >/dev/null 2>&1; }; chk $? "shasum / sha256sum 可用" "系统缺少 SHA-256 工具"
  command -v copilot >/dev/null 2>&1; chk $? "copilot 命令：$(command -v copilot 2>/dev/null || echo 找不到)" "确认终端里能运行 copilot"
  [ -f "$HOOK_FILE" ]; chk $? "hook 配置：$HOOK_FILE" "运行 bash cto.sh install"
  [ "$(mcp_edit has "$MCP_FILE" token-optimizer 2>/dev/null)" = yes ]; chk $? "MCP 配置：$MCP_FILE" "压缩仍可用，只是改用文件路径取回原文"
  grep -q 'token-optimizer:start' "$INS_FILE" 2>/dev/null; chk $? "说明文件：$INS_FILE" "运行 bash cto.sh install"
  [ -n "${!ENV_NAME}" ]; chk $? "$ENV_NAME=${!ENV_NAME:-（当前终端未生效）}" "重新打开终端；或用 install --no-compaction 跳过此项"
  sample="$(LC_ALL=C awk 'BEGIN{ printf "{\"sessionId\":\"doctor\",\"toolName\":\"bash\",\"toolArgs\":{},\"toolResult\":{\"resultType\":\"success\",\"textResultForLlm\":\""; for(i=0;i<3000;i++) printf "line %d\\n", i; printf "Error: sample failure\"}}" }')"
  out="$(printf '%s' "$sample" | bash "$ROOT/hook.sh" 2>&1)"
  case "$out" in *SPILL_ID*) r=0 ;; *) r=1 ;; esac
  chk $r "hook 试运行：${#sample} -> ${#out} 字节" "hook 没有输出：${out:0:300}"
  echo
  if [ "$bad" = 0 ]; then echo "全部正常。在 copilot 里跑一条输出很长的命令，结果末尾出现 [SPILL_ID: ...] 就说明在生效。"
  else echo "有 $bad 项需要处理。"; fi
  echo "如果都正常但真实会话里没有生效，可能是公司策略禁用了用户级 hook 或 MCP，需要找管理员确认。"
}

stats() {
  [ -f "$ROOT/ledger.tsv" ] || { echo "还没有压缩记录。"; return; }
  now="$(awk 'BEGIN { srand(); print srand() }')"
  LC_ALL=C awk -F '\t' -v now="$now" '
    { day = ($1 >= now - (now % 86400) - 8 * 3600) ; all++; sv += $6; if ($3 == "large") lg++; else md++
      if ($1 >= now - 86400) { td++; tsv += $6 }
      tc[$2]++; ts[$2] += $6 }
    END {
      printf "最近 24 小时：%d 次压缩，节省 %d 字符 ≈ %d tokens（粗估）\n", td, tsv, tsv / 3
      printf "累计：%d 次压缩（medium %d / large %d），节省 %d 字符 ≈ %d tokens（粗估）\n", all, md, lg, sv, sv / 3
      print "按工具："; for (k in tc) printf "  %s: %d 次，节省 %d 字符\n", k, tc[k], ts[k]
    }' "$ROOT/ledger.tsv"
  echo "缓存命中和上下文占用请在 copilot 里用 /context 查看。"
}

case "$cmd" in
  install) install ;;
  uninstall) uninstall ;;
  doctor) doctor ;;
  stats) stats ;;
  *) echo "用法: bash cto.sh install | uninstall [--purge] | doctor | stats" ;;
esac
