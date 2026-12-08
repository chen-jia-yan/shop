#!/bin/bash
# Copilot CLI postToolUse hook: 自动压缩 bash 工具的长输出，再交给模型。
# 短输出原样放行；长输出去掉颜色码/进度条、合并重复行，只保留开头、结尾和报错附近的行。
# 完整输出（去掉颜色码后）存到临时文件，压缩结果里会告诉模型路径，需要时它可以自己 grep 查看。
# 只依赖 bash + awk，不需要 jq / python / node。

TS_MIN_CHARS="${TS_MIN_CHARS:-6000}"  # 输出短于这个字符数就不处理
TS_HEAD="${TS_HEAD:-30}"              # 保留开头行数
TS_TAIL="${TS_TAIL:-80}"              # 保留结尾行数
TS_MAX_LINE="${TS_MAX_LINE:-2000}"    # 单行最长字符数（比如压缩过的 JSON）
TS_LOG_DIR="${TS_LOG_DIR:-${TMPDIR:-/tmp}/copilot-token-saver}"

mkdir -p "$TS_LOG_DIR" 2>/dev/null
ts="$(date +%Y%m%d-%H%M%S 2>/dev/null)"
logfile="$TS_LOG_DIR/out-${ts:-x}-$$-${RANDOM}.log"
# 删掉 3 天前的旧日志（find 不可用时忽略）
find "$TS_LOG_DIR" -name 'out-*.log' -mtime +3 -delete 2>/dev/null
: > "$logfile" 2>/dev/null || logfile=""

awk -v min="$TS_MIN_CHARS" -v head="$TS_HEAD" -v tail="$TS_TAIL" \
    -v maxline="$TS_MAX_LINE" -v logfile="$logfile" '
function restore(s, rep,   i) {   # 把占位符 \001 换回反斜杠
  while ((i = index(s, PH)) > 0) s = substr(s, 1, i - 1) rep substr(s, i + 1)
  return s
}
function plain(s) {               # JSON 转义 -> 普通文本（写日志文件用）
  gsub(/\\"/, "\"", s); gsub(/\\t/, "\t", s); gsub(/\\\//, "/", s)
  return restore(s, BS)
}
function iserr(s) {
  return s ~ /([Ee]rror|ERROR|[Ee]xception|FAIL|[Ff]ailed|[Pp]anic|[Tt]raceback|[Ff]atal|[Ww]arning|WARN|[Uu]ndefined|[Nn]ot found|[Cc]annot|[Dd]enied|[Ee]xpected|[Aa]ssert)/
}
{ s = s (NR > 1 ? "\n" : "") $0 }
END {
  BS = sprintf("%c", 92); PH = sprintf("%c", 1)
  # 先定位 toolResult，避免命令参数里恰好出现同名字段
  if (match(s, /"tool_?[Rr]esult"[ \t\r\n]*:/)) s = substr(s, RSTART)
  if (!match(s, /"(textResultForLlm|text_result_for_llm)"[ \t\r\n]*:[ \t\r\n]*"/)) exit 0
  start = RSTART + RLENGTH; p = start
  while (1) {                     # 找到字符串结尾那个没被转义的引号
    q = index(substr(s, p), "\"")
    if (q == 0) exit 0
    pos = p + q - 1; k = 0
    while (pos - 1 - k >= start && substr(s, pos - 1 - k, 1) == BS) k++
    if (k % 2 == 0) break
    p = pos + 1
  }
  body = substr(s, start, pos - start)
  if (length(body) < min) exit 0

  gsub(/\\\\/, PH, body)          # 先把转义的反斜杠换成占位符，避免误拆 \n
  n = split(body, raw, /\\n/)
  m = 0; prevkey = ""; run = 0
  for (i = 1; i <= n; i++) {
    t = raw[i]
    gsub(/\\u001[bB]\[[0-9;?]*[a-zA-Z]/, "", t)   # 颜色码
    sub(/\\r$/, "", t)
    sub(/.*\\r/, "", t)                             # 进度条：只留最后一次刷新
    sub(/([ ]|\\t)+$/, "", t)
    if (logfile != "") print plain(t) > logfile
    if (length(t) > maxline) {
      c = substr(t, 1, maxline); tl = substr(c, length(c) - 5); b = 0
      for (j = 1; j <= length(tl); j++) if (substr(tl, j, 1) == BS) b = j
      if (b) c = substr(c, 1, length(c) - 6 + b - 1)
      t = c " ...[line truncated, " length(t) " chars]"
    }
    key = t; gsub(/[0-9]+/, "#", key)
    if (key == "" && prevkey == "" && m > 0) continue        # 连续空行只留一行
    if (m > 0 && key == prevkey) { run++; last = t; continue } # 相同或只差数字的行
    if (run > 0) {
      if (run > 1) { m++; L[m] = "... [" run - 1 " similar lines]" }
      m++; L[m] = last
    }
    m++; L[m] = t; prevkey = key; run = 0
  }
  if (run > 0) { if (run > 1) { m++; L[m] = "... [" run - 1 " similar lines]" }; m++; L[m] = last }
  if (logfile != "") close(logfile)

  out = ""; kept = 0
  if (m <= head + tail) {
    for (i = 1; i <= m; i++) { out = out (i > 1 ? "\\n" : "") L[i]; kept++ }
  } else {
    for (i = 1; i <= head; i++) { out = out (i > 1 ? "\\n" : "") L[i]; kept++ }
    skip = 0; ctx = 0; errs = 0
    for (i = head + 1; i <= m - tail; i++) {
      if ((iserr(L[i]) && errs < 60) || ctx > 0) {
        if (iserr(L[i])) { ctx = 3; errs++ } else ctx--
        if (skip) { out = out "\\n... [" skip " lines omitted]"; skip = 0 }
        out = out "\\n" L[i]; kept++
      } else skip++
    }
    if (skip) out = out "\\n... [" skip " lines omitted]"
    for (i = m - tail + 1; i <= m; i++) { out = out "\\n" L[i]; kept++ }
  }
  out = restore(out, BS BS)
  if (length(out) > length(body) * 0.8) exit 0   # 省不到 20% 就不改

  note = "[token-saver] Output compressed from " n " to " kept " lines."
  if (logfile != "") note = note " Full output saved at " logfile " - grep or view it if you need omitted lines."
  printf "{\"modifiedResult\":{\"resultType\":\"success\",\"textResultForLlm\":\"%s\\n%s\"}}\n", note, out
}'
exit 0
