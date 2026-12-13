#!/bin/bash
# Copilot CLI postToolUse hook（macOS / Linux）：长工具结果先完整存档，再压缩后交给模型。
# 只用系统自带的 bash / awk / shasum（Linux 用 sha256sum）。任何异常都静默放行，不会打断 Copilot。
D="${BASH_SOURCE[0]%/*}"; [ "$D" = "${BASH_SOURCE[0]}" ] && D="."
CH="${COPILOT_HOME:-$HOME/.copilot}"
ROOT="${TOKEN_OPTIMIZER_HOME:-$CH/token-optimizer}"

# 默认配置，可在 $ROOT/config.sh 里覆盖
TO_ENABLED=1; TO_SMALL=1200; TO_LARGE=12000; TO_MHEAD=6000; TO_MTAIL=2000
TO_PREVIEW=2000; TO_KEEP=60; TO_SIMILAR=1; TO_ARCHIVE=""
TO_SKIP='^(view|grep|glob|edit|create|write|str_replace_editor|apply_patch|ask_user|update_todo|task|report_intent)$|retrieve_spill|token[-_]optimizer'
[ -f "$ROOT/config.sh" ] && . "$ROOT/config.sh"
[ "$TO_ENABLED" = 1 ] || exit 0

input="$(cat)"
[ "${#input}" -lt 1000 ] && exit 0          # 快速放行：短结果连 awk 都不启动

sha_of() {
  if [ -n "$TO_SHA_CMD" ]; then bash "$TO_SHA_CMD" "$1"
  elif command -v shasum >/dev/null 2>&1; then shasum -a 256 "$1"
  else sha256sum "$1"
  fi 2>/dev/null | awk '{print $1}'
}

ARCH="${TO_ARCHIVE:-$ROOT/spill}"
mkdir -p "$ROOT/tmp" "$ARCH/artifacts" 2>/dev/null || exit 0
base="$ROOT/tmp/h.$$.$RANDOM"
trap 'rm -f "$base.in" "$base.orig" "$base.out" "$base.sid"' EXIT
printf '%s' "$input" > "$base.in" || exit 0
unset input

meta="$(LC_ALL=C awk -v out="$base.orig" -v root="$ARCH" -f "$D/decode.awk" "$base.in")" || exit 0
case "$meta" in NOTEXT|"") exit 0 ;; esac
IFS=$'\037' read -r tool rtype sess ref chars <<EOF
$meta
EOF
[ "$rtype" = success ] || exit 0
[ "$ref" = 1 ] && exit 0                     # 模型正在读存档原文，不要再压缩
case "$chars" in ''|*[!0-9]*) exit 0 ;; esac
[ "$chars" -lt "$TO_SMALL" ] && exit 0
shopt -s nocasematch
[[ $tool =~ $TO_SKIP ]] && exit 0
shopt -u nocasematch

id="$(sha_of "$base.orig")"
[ "${#id}" -eq 64 ] || exit 0
art="$ARCH/artifacts/$id.txt"
res="$(LC_ALL=C awk -v n="$chars" -v id="$id" -v file="$art" -v jsonout="$base.out" \
  -v small="$TO_SMALL" -v large="$TO_LARGE" -v mhead="$TO_MHEAD" -v mtail="$TO_MTAIL" \
  -v preview="$TO_PREVIEW" -v keep="$TO_KEEP" -v similar="$TO_SIMILAR" \
  -f "$D/compress.awk" "$base.orig")" || exit 0
case "$res" in OK*) ;; *) exit 0 ;; esac

# 先把完整原文存好并校验，失败就保留原始结果（绝不发布无法恢复的裁剪文本）
if [ ! -f "$art" ] || [ "$(sha_of "$art")" != "$id" ]; then
  cp "$base.orig" "$art.$$.tmp" 2>/dev/null && mv -f "$art.$$.tmp" "$art" 2>/dev/null || exit 0
  [ "$(sha_of "$art")" = "$id" ] || exit 0
else
  touch "$art" 2>/dev/null                   # 刷新时间，避免被过期清理
fi
if [ -n "$sess" ]; then
  printf '%s' "$sess" > "$base.sid"
  sdir="$ARCH/sessions/$(sha_of "$base.sid")"
  mkdir -p "$sdir" 2>/dev/null && printf 'sha256:%s\n' "$id" >> "$sdir/index.txt"
fi

IFS=$'\t' read -r _ mode fin saved <<EOF
$res
EOF
now="$(awk 'BEGIN { srand(); print srand() }')"
printf '%s\t%s\t%s\t%s\t%s\t%s\n' "$now" "${tool:-unknown}" "$mode" "$chars" "$fin" "$saved" >> "$ROOT/ledger.tsv" 2>/dev/null
cat "$base.out"
exit 0
