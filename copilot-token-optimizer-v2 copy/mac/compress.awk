# compress.awk —— 按 dsh-token-optimizer 的规则压缩工具结果
# 用法：LC_ALL=C awk -v n=原文字符数 -v id=sha256 -v file=存档路径 -v jsonout=输出文件 [阈值参数] -f compress.awk 原文文件
# 成功：把 Copilot 需要的 JSON 写到 jsonout，stdout 打印 "OK<TAB>模式<TAB>压缩后字符数<TAB>节省字符数"
# 不需要压缩：stdout 打印 "SKIP"
BEGIN {
  RS = "\001"; BS = "\\"; CONT = "[\200-\277]"
  if (small == "") small = 1200; if (large == "") large = 12000
  if (mhead == "") mhead = 4096; if (mtail == "") mtail = 1024
  if (preview == "") preview = 1000; if (keep == "") keep = 40; if (similar == "") similar = 1
}
{ s = s (NR > 1 ? RS : "") $0 }

function clen(x,   c) { c = x; return length(x) - gsub(CONT, "", c) }
function charcut(x, k,   i, m, cnt) {        # 前 k 个字符
  m = length(x); i = 1; cnt = 0
  while (i <= m && cnt < k) { i++; while (i <= m && substr(x, i, 1) ~ CONT) i++; cnt++ }
  return substr(x, 1, i - 1)
}
function lastchars(x, k,   j, cnt) {         # 后 k 个字符
  j = length(x); cnt = 0
  while (j >= 1 && cnt < k) { while (j > 1 && substr(x, j, 1) ~ CONT) j--; j--; cnt++ }
  return substr(x, j + 1)
}
# 字面替换（不用 split：Mac 自带 awk 用反斜杠作分隔符时会把换行也当分隔符）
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
function iserr(l,   t) {
  t = tolower(l)
  if (t ~ /(^|[^a-z])(errors?|exception|fail|failed|failure|failing|panic|traceback|fatal|assert|assertion|denied|cannot|undefined|not found|warn|warning)([^a-z]|$)/) return 1
  return index(l, "错误") || index(l, "失败") || index(l, "异常") || index(l, "警告")
}
function keyof(l,   k) { k = l; if (similar) gsub(/[0-9]+/, "#", k); return k }

END {
  if (n + 0 < small + 0) { print "SKIP"; exit 0 }
  # 1. 规范化：去颜色码、统一换行、进度条只留最后一次刷新、去行尾空白
  m = split(s, R, "\n")
  for (i = 1; i <= m; i++) {
    l = R[i]
    gsub(/\033\[[0-?]*[ -\/]*[@-~]/, "", l)
    gsub(/\033\][^\007\033]*(\007|\033\\)/, "", l)
    gsub(/\033[@-Z\\-_]/, "", l)
    sub(/\r$/, "", l)
    if (match(l, /\r[^\r]*$/)) l = substr(l, RSTART + 1)
    sub(/[ \t]+$/, "", l)
    R[i] = l
  }
  # 2. 合并：连续空行 -> 一行；3 行以上相同 -> [line repeated xN]；只差数字 -> 首行 + [... N similar lines] + 末行
  c = 0; i = 1
  while (i <= m) {
    key = keyof(R[i]); j = i + 1
    while (j <= m && keyof(R[j]) == key) j++
    cnt = j - i
    if (R[i] == "") { L[++c] = "" }
    else if (cnt >= 3) {
      same = 1; for (k = i + 1; k < j; k++) if (R[k] != R[i]) { same = 0; break }
      if (same) { L[++c] = R[i]; L[++c] = "[line repeated x" cnt "]" }
      else { L[++c] = R[i]; L[++c] = "[... " (cnt - 2) " similar lines]"; L[++c] = R[j - 1] }
    } else for (k = i; k < j; k++) L[++c] = R[k]
    i = j
  }
  st = 1; while (st <= c && L[st] == "") st++
  en = c; while (en >= st && L[en] == "") en--
  total = 0
  for (i = st; i <= en; i++) { LEN[i] = clen(L[i]); total += LEN[i] + 1 }
  if (total > 0) total--

  mode = (n + 0 >= large + 0) ? "large" : "medium"
  if (mode == "medium") { H = mhead + 0; T = mtail + 0; kk = 0 }
  else { H = int(preview * 0.6 + 0.5); T = preview - H; kk = keep + 0 }

  # 3. 按行保留头尾
  if (total <= H + T) {
    body = ""; for (i = st; i <= en; i++) body = body (i > st ? "\n" : "") L[i]
  } else if (st == en) {
    body = charcut(L[st], H) "\n[... 1 lines (" (LEN[st] - H - T) " chars) omitted ...]\n" lastchars(L[st], T)
  } else {
    acc = 0; hi = st; head = ""
    while (hi <= en && acc + LEN[hi] + 1 <= H) { head = head (hi > st ? "\n" : "") L[hi]; acc += LEN[hi] + 1; hi++ }
    if (hi == st) { head = charcut(L[st], H); hi = st + 1 }
    acc = 0; ti = en + 1; tail = ""
    while (ti - 1 >= hi && acc + LEN[ti - 1] + 1 <= T) { ti--; tail = L[ti] (tail != "" || acc > 0 ? "\n" : "") tail; acc += LEN[ti] + 1 }
    if (ti == en + 1) { tail = lastchars(L[en], T); ti = en }
    omc = total - clen(head) - clen(tail); if (omc < 0) omc = 0
    note = "[... " (ti - hi > 0 ? ti - hi : 1) " lines (" omc " chars) omitted ...]"
    keys = ""; kc = 0
    for (i = hi; i < ti && kc < kk; i++) {
      if (!iserr(L[i])) continue
      x = (LEN[i] > 300) ? charcut(L[i], 300) " …" : L[i]
      if (x == lastkey) continue
      keys = keys "\n" x; lastkey = x; kc++
    }
    body = head "\n" note (kc ? "\n[key lines from the omitted part]" keys : "") "\n" tail
  }

  # 4. 结尾标记，saved 取真实节省量
  bl = clen(body); saved = 0
  for (k = 0; k < 6; k++) {
    mk = "[SPILL_ID: sha256:" id "; mode=" mode "; original=" n "; saved=" saved "] Content was trimmed, not lost. Retrieve the complete original with retrieve_spill(spillId=\"sha256:" id "\") (supports offset/limit). If that tool is unavailable, view or grep this file instead: " file
    fin = bl + 2 + clen(mk); ns = n - fin
    if (ns == saved) break
    saved = ns
  }
  if (fin >= n + 0) { print "SKIP"; exit 0 }
  printf "{\"modifiedResult\":{\"resultType\":\"success\",\"textResultForLlm\":\"%s\"}}", esc(body "\n\n" mk) > jsonout
  close(jsonout)
  print "OK\t" mode "\t" fin "\t" (n - fin)
}
