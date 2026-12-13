# retrieve.awk —— 从存档里按字符位置取一段原文，输出 JSON 转义后的文本（不含外层引号）
# 用法：LC_ALL=C awk -v off=起始字符 -v lim=字符数 -v sid=sha256:... -f retrieve.awk 存档文件
# 按 Unicode 字符（code point）计数，和 Windows 版、原插件一致。
BEGIN { RS = "\001"; BS = "\\"; CONT = "[\200-\277]"; off += 0; lim += 0 }
{ s = s (NR > 1 ? RS : "") $0 }

function clen(x,   c) { c = x; return length(x) - gsub(CONT, "", c) }
function charcut(x, k,   i, m, cnt) {
  m = length(x); i = 1; cnt = 0
  while (i <= m && cnt < k) { i++; while (i <= m && substr(x, i, 1) ~ CONT) i++; cnt++ }
  return substr(x, 1, i - 1)
}
function dropchars(x, k,   i, m, cnt) {      # 去掉前 k 个字符
  m = length(x); i = 1; cnt = 0
  while (i <= m && cnt < k) { i++; while (i <= m && substr(x, i, 1) ~ CONT) i++; cnt++ }
  return substr(x, i)
}
function repl(x, from, to,   o, i, fl) {
  o = ""; fl = length(from)
  while ((i = index(x, from)) > 0) { o = o substr(x, 1, i - 1) to; x = substr(x, i + fl) }
  return o x
}
function esc(x,   i, c) {
  x = repl(x, BS, BS BS); x = repl(x, "\"", BS "\"")
  x = repl(x, "\n", BS "n"); x = repl(x, "\r", BS "r"); x = repl(x, "\t", BS "t")
  for (i = 1; i < 32; i++) { c = sprintf("%c", i); if (index(x, c)) x = repl(x, c, sprintf("\\u%04x", i)) }
  return x
}

END {
  total = clen(s)
  if (off < 0) off = 0
  if (lim < 1) lim = 8192
  if (lim > 65536) lim = 65536
  ret = total - off; if (ret < 0) ret = 0; if (ret > lim) ret = lim
  more = (off + ret < total)
  printf "%s", esc("{\"spillId\":\"" sid "\",\"offset\":" off ",\"returnedChars\":" ret ",\"totalChars\":" total ",\"hasMore\":" (more ? "true" : "false") ",\"nextOffset\":" (more ? off + ret : "null") "}\n")
  if (ret == 0) exit 0
  m = split(s, L, "\n"); pos = 0; need = ret
  for (k = 1; k <= m && need > 0; k++) {
    seg = L[k] (k < m ? "\n" : "")
    full = clen(seg)
    if (pos + full > off) {
      cl = full
      if (off > pos) { seg = dropchars(seg, off - pos); cl = full - (off - pos) }
      if (cl > need) { seg = charcut(seg, need); cl = need }
      printf "%s", esc(seg)
      need -= cl
    }
    pos += full
  }
}
