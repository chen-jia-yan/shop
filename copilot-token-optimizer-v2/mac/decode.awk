# decode.awk —— 从 Copilot postToolUse hook 的输入 JSON 里取出工具结果原文
# 用法：LC_ALL=C awk -v out=原文输出文件 -v root=存档目录 -f decode.awk 输入.json
# 原文按字节写到 out；stdout 输出一行（字段用 \037 分隔）：工具名 结果类型 会话ID 是否引用存档 字符数
# 全程按字节处理（C locale），中文等 UTF-8 字符原样保留。
BEGIN { RS = "\001"; BS = "\\"; CONT = "[\200-\277]" }
{ s = s (NR > 1 ? RS : "") $0 }

function hexval(h,   i, v, d) {
  v = 0; h = tolower(h)
  for (i = 1; i <= length(h); i++) { d = index("0123456789abcdef", substr(h, i, 1)) - 1; if (d < 0) return -1; v = v * 16 + d }
  return v
}
function utf8(c) {
  if (c <= 0) return ""
  if (c < 128) return sprintf("%c", c)
  if (c < 2048) return sprintf("%c%c", 192 + int(c / 64), 128 + c % 64)
  if (c < 65536) return sprintf("%c%c%c", 224 + int(c / 4096), 128 + int(c / 64) % 64, 128 + c % 64)
  return sprintf("%c%c%c%c", 240 + int(c / 262144), 128 + int(c / 4096) % 64, 128 + int(c / 64) % 64, 128 + c % 64)
}
function clen(x,   c) { c = x; return length(x) - gsub(CONT, "", c) }

# 在 str 里找 re（re 以开引号结尾），找到后 FS0/FS1 为字符串内容的起止（不含引号）
function findstr(str, re,   t, m, k, len, bs) {
  if (!match(str, re)) return 0
  FS0 = RSTART + RLENGTH
  t = substr(str, FS0)
  m = split(t, Q, "\"")
  len = 0
  for (k = 1; k <= m; k++) {
    bs = match(Q[k], /\\+$/) ? RLENGTH : 0
    if (bs % 2 == 0) { len += length(Q[k]); FS1 = FS0 + len; return 1 }
    len += length(Q[k]) + 1
  }
  return 0
}

# JSON 转义还原。dest 非空时直接流式写入文件（处理几 MB 的输出也不会变慢），否则返回字符串
function unesc(raw, dest,   P, n, k, p, c, cp, lo, piece, res) {
  n = split(raw, P, BS)
  res = ""; CHARS = 0
  piece = P[1]; if (dest != "") printf "%s", piece > dest; else res = piece; CHARS += clen(piece)
  k = 2
  while (k <= n) {
    p = P[k]
    if (p == "") {                       # 转义的反斜杠，下一段是普通文本
      piece = BS (k + 1 <= n ? P[k + 1] : ""); k += 2
    } else {
      c = substr(p, 1, 1)
      if (c == "n") piece = "\n" substr(p, 2)
      else if (c == "t") piece = "\t" substr(p, 2)
      else if (c == "r") piece = "\r" substr(p, 2)
      else if (c == "b") piece = "\b" substr(p, 2)
      else if (c == "f") piece = "\f" substr(p, 2)
      else if (c == "u") {
        cp = hexval(substr(p, 2, 4)); piece = substr(p, 6)
        if (cp >= 55296 && cp <= 56319 && piece == "" && k < n && substr(P[k + 1], 1, 1) == "u") {
          lo = hexval(substr(P[k + 1], 2, 4))
          if (lo >= 56320 && lo <= 57343) { cp = 65536 + (cp - 55296) * 1024 + (lo - 56320); k++; piece = substr(P[k], 6) }
        }
        piece = utf8(cp) piece
      } else piece = p                     # \"  \/  等
      k++
    }
    if (dest != "") printf "%s", piece > dest; else res = res piece
    CHARS += clen(piece)
  }
  if (dest != "") close(dest)
  return res
}

function field(str, names,   re) {
  re = "\"(" names ")\"[ \t\r\n]*:[ \t\r\n]*\""
  return findstr(str, re) ? unesc(substr(str, FS0, FS1 - FS0), "") : ""
}

END {
  tool = field(s, "toolName|tool_name")
  sess = field(s, "sessionId|session_id")
  roff = 0; r = s
  if (match(s, /"tool_?[Rr]esult"[ \t\r\n]*:/)) { roff = RSTART - 1; r = substr(s, RSTART) }
  type = field(r, "resultType|result_type"); if (type == "") type = "success"
  if (!findstr(r, "\"(textResultForLlm|text_result_for_llm)\"[ \t\r\n]*:[ \t\r\n]*\"")) { print "NOTEXT"; exit 0 }
  a = roff + FS0; b = roff + FS1
  rest = substr(s, 1, a - 1) substr(s, b)
  ref = (root != "" && index(rest, root) > 0) ? 1 : 0
  unesc(substr(s, a, b - a), out)
  gsub(/[\t\n\r\037]/, " ", tool); gsub(/[\t\n\r\037]/, " ", sess); gsub(/[\t\n\r\037]/, " ", type)
  US = sprintf("%c", 31)
  print tool US type US sess US ref US CHARS
}
