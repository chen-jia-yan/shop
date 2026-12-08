#!/bin/bash
# 一次性安装：之后正常使用 copilot 即可，省 token 自动生效（对所有项目生效）
#   bash install.sh            安装 / 更新
#   bash install.sh uninstall  卸载
set -e
case "$0" in */*) SRC="${0%/*}" ;; *) SRC="." ;; esac
SRC="$(cd "$SRC" && pwd)"
CH="${COPILOT_HOME:-$HOME/.copilot}"
DIR="$CH/token-saver"
HOOK="$CH/hooks/token-saver.json"
INS="$CH/copilot-instructions.md"

remove_block() {   # 删掉之前安装的那段说明，保留用户自己写的内容
  [ -f "$INS" ] || return 0
  sed '/<!-- token-saver:start -->/,/<!-- token-saver:end -->/d' "$INS" > "$INS.tmp"
  mv "$INS.tmp" "$INS"
}

if [ "${1:-}" = "uninstall" ]; then
  remove_block
  [ -f "$HOOK" ] && mv "$HOOK" "$HOOK.disabled"
  echo "已卸载（hook 改名为 $HOOK.disabled，可手动删除；$DIR 可手动删除）"
  exit 0
fi

mkdir -p "$DIR" "$CH/hooks"
cp "$SRC/compress-output.sh" "$DIR/compress-output.sh"

cat > "$HOOK" <<'EOF'
{
  "version": 1,
  "hooks": {
    "postToolUse": [
      {
        "type": "command",
        "matcher": "bash",
        "bash": "bash \"${COPILOT_HOME:-$HOME/.copilot}/token-saver/compress-output.sh\"",
        "timeoutSec": 10
      }
    ]
  }
}
EOF

remove_block
[ -s "$INS" ] && printf '\n' >> "$INS"
cat "$SRC/instructions.md" >> "$INS"

echo "已安装："
echo "  输出压缩 hook  -> $HOOK"
echo "  压缩脚本       -> $DIR/compress-output.sh"
echo "  省 token 说明  -> $INS（只追加了标记之间的一段，原有内容保留）"
echo "重开 copilot 会话后生效。"
