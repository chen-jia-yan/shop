#!/bin/bash
# Mac 版自测：bash test.sh
# 在临时目录里运行，不会碰你真实的 ~/.copilot。没有 shasum 时会退回到一个仅供测试的假哈希。
cd "${0%/*}" 2>/dev/null || true
HERE="$(pwd)"
TMPROOT="${TMPDIR:-/tmp}/cto-test-$$-$RANDOM"
mkdir -p "$TMPROOT" || exit 1
export COPILOT_HOME="$TMPROOT/copilot home"     # 故意带空格
export TOKEN_OPTIMIZER_HOME="$COPILOT_HOME/token-optimizer"
mkdir -p "$TOKEN_OPTIMIZER_HOME"
if ! { shasum -a 256 /dev/null >/dev/null 2>&1 || sha256sum /dev/null >/dev/null 2>&1; }; then
  export TO_SHA_CMD="$TMPROOT/fakesha.sh"
  cat > "$TO_SHA_CMD" <<'EOF'
#!/bin/bash
LC_ALL=C awk 'BEGIN{RS="\001"} {s=s (NR>1?RS:"") $0} END{ n=length(s); a=n; t=s; b=gsub(/e/,"",t); t=s; c=gsub(/[0-9]/,"",t); t=s; d=gsub(/\n/,"",t); t=s; e=gsub(/[A-Z]/,"",t); t=s; f=gsub(/[\200-\377]/,"",t); g=index(s,"Error"); h=index(s,"x"); printf "%08x%08x%08x%08x%08x%08x%08x%08x %s\n", a,b,c,d,e,f,g,h, FILENAME }' "$1"
EOF
  echo "（没有可用的 shasum，测试改用假哈希；真实安装会用 shasum）"
fi

pass=0; fail=0
ok() { if [ "$1" = 0 ]; then pass=$((pass+1)); echo "PASS $2"; else fail=$((fail+1)); echo "FAIL $2 ${3:-}"; fi; }
T="$TMPROOT/work"; mkdir -p "$T"

same_file() {   # 逐字节比较两个文件
  LC_ALL=C awk 'BEGIN{RS="\001"} FNR==1{f++} {x[f]=x[f] (FNR>1?RS:"") $0} END{ exit (x[1]==x[2] ? 0 : 1) }' "$1" "$2"
}

# ---------- 生成测试输入 ----------
LC_ALL=C awk -v dir="$T" 'BEGIN{
  e = sprintf("%c", 27)
  t = e "[32m> npm test" e "[0m\n"
  for (i = 0; i < 300; i++) t = t "Downloading " i "%\r"; t = t "Downloaded\n"
  for (i = 0; i < 2000; i++) t = t "PASS src/mod" i ".test.ts (" i "ms)\n"
  for (i = 0; i < 50; i++) t = t "npm warn deprecated pkg\n"
  t = t "FAIL src/auth.test.ts\n  Expected: \"ok\" path C:\\tmp\\new 中文报错 🚀\n\tat login (auth.ts:42)\n"
  for (i = 0; i < 150; i++) t = t "info line " i " " substr("xxxxxxx", 1, i % 7) "\n"
  t = t "Tests: 1 failed, 2000 passed"
  printf "%s", t > (dir "/expected.txt")
  j = t; gsub(/\\/, "\\\\", j); gsub(/"/, "\\\"", j); gsub(/\n/, "\\n", j); gsub(/\r/, "\\r", j); gsub(/\t/, "\\t", j); gsub(e, "\\u001b", j)
  sub(/中文报错/, "\\u4e2d\\u6587\\u62a5\\u9519", j); sub(/🚀/, "\\ud83d\\ude80", j)
  printf "{\"sessionId\":\"s1\",\"timestamp\":1,\"cwd\":\"/x\",\"toolName\":\"bash\",\"toolArgs\":{\"command\":\"npm test\"},\"toolResult\":{\"resultType\":\"success\",\"textResultForLlm\":\"%s\"}}", j > (dir "/big.json")
  printf "{\"toolName\":\"bash\",\"toolResult\":{\"resultType\":\"success\",\"textResultForLlm\":\"short\"}}" > (dir "/small.json")
  printf "{\"toolName\":\"edit\",\"toolResult\":{\"resultType\":\"success\",\"textResultForLlm\":\"%s\"}}", j > (dir "/edit.json")
  printf "{\"toolName\":\"bash\",\"toolResult\":{\"resultType\":\"failure\",\"textResultForLlm\":\"%s\"}}", j > (dir "/failure.json")
  printf "{\"hook_event_name\":\"PostToolUse\",\"session_id\":\"\",\"tool_name\":\"bash\",\"tool_input\":{},\"tool_result\":{\"result_type\":\"success\",\"text_result_for_llm\":\"%s\"}}", j > (dir "/snake.json")
}'

# ---------- 测试 ----------
LC_ALL=C awk -v out="$T/orig.txt" -v root=/nope -f decode.awk "$T/big.json" > "$T/meta.txt"
same_file "$T/orig.txt" "$T/expected.txt"; ok $? "解码：JSON 转义（含 \\u 中文、emoji 代理对、反斜杠）逐字节还原"

bash hook.sh < "$T/small.json" > "$T/o1"; [ ! -s "$T/o1" ]; ok $? "短结果原样放行"
bash hook.sh < "$T/edit.json" > "$T/o2"; [ ! -s "$T/o2" ]; ok $? "编辑类工具不压缩"
bash hook.sh < "$T/failure.json" > "$T/o3"; [ ! -s "$T/o3" ]; ok $? "失败结果不压缩"
echo 'garbage that is long enough to pass the length check ...........................................................................................................................................................................................................................................................................................................................................................................................................................................................................................................................................................................................................................................................................................................................................................................................................................................................' | bash hook.sh > "$T/o4"; [ ! -s "$T/o4" ]; ok $? "非法输入静默放行"

bash hook.sh < "$T/big.json" > "$T/out.json"
grep -q '"modifiedResult":{"resultType":"success","textResultForLlm":"' "$T/out.json"; ok $? "长结果输出合法的替换 JSON"
grep -q 'mode=large' "$T/out.json" && grep -q 'FAIL src/auth.test.ts' "$T/out.json" && grep -q 'Tests: 1 failed' "$T/out.json"; ok $? "large 模式保留报错行和结尾"
grep -q '\[line repeated x50\]' "$T/out.json" && grep -q 'similar lines' "$T/out.json"; ok $? "重复行 / 相似行已合并"
LC_ALL=C awk '{ n = gsub(/[\001-\037]/, "&") } END { exit n }' "$T/out.json"; ok $? "输出 JSON 里没有未转义的控制字符"
id="$(grep -o 'SPILL_ID: sha256:[0-9a-f]\{64\}' "$T/out.json" | LC_ALL=C awk '{print substr($0, 18)}')"
art="$TOKEN_OPTIMIZER_HOME/spill/artifacts/$id.txt"
[ -n "$id" ] && same_file "$art" "$T/expected.txt"; ok $? "完整原文已存档"
bash hook.sh < "$T/big.json" > "$T/out2.json"; same_file "$T/out.json" "$T/out2.json"; ok $? "确定性：相同输入相同输出"
bash hook.sh < "$T/snake.json" > "$T/out3.json"; grep -q 'SPILL_ID' "$T/out3.json"; ok $? "VS Code 格式（snake_case、空会话 ID）也能处理"
printf '{"toolName":"view","toolArgs":{"path":"%s"},"toolResult":{"resultType":"success","textResultForLlm":"%s"}}' "$art" "$(LC_ALL=C awk 'BEGIN{for(i=0;i<3000;i++) printf "line\\n"}')" | bash hook.sh > "$T/o5"; [ ! -s "$T/o5" ]; ok $? "读取存档文件时不再压缩"

# MCP 服务器
{
  echo '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"t","version":"1"}}}'
  echo '{"jsonrpc":"2.0","method":"notifications/initialized"}'
  echo '{"jsonrpc":"2.0","id":2,"method":"tools/list"}'
  echo "{\"jsonrpc\":\"2.0\",\"id\":3,\"method\":\"tools/call\",\"params\":{\"name\":\"retrieve_spill\",\"arguments\":{\"spillId\":\"sha256:$id\",\"offset\":0,\"limit\":12}}}"
  echo '{"jsonrpc":"2.0","id":4,"method":"tools/call","params":{"name":"retrieve_spill","arguments":{"spillId":"bad"}}}'
  printf '{"jsonrpc":"2.0","id":"s5","method":"nope"}'
} | bash mcp-server.sh > "$T/mcp.txt" 2> "$T/mcp.err"
[ "$(LC_ALL=C awk 'END{print NR}' "$T/mcp.txt")" = 5 ]; ok $? "MCP：收到 5 条回复（通知不回复）"
grep -q '"serverInfo":{"name":"token-optimizer"' "$T/mcp.txt"; ok $? "MCP initialize"
grep -q '"tools":\[{"name":"retrieve_spill"' "$T/mcp.txt"; ok $? "MCP tools/list"
grep -q '"id":3,"result":{"content":\[{"type":"text","text":".*\\u001b\[32m> npm t"' "$T/mcp.txt"; ok $? "MCP tools/call 返回原文（含颜色码，按字符分页）"
grep -q '"id":4,.*"isError":true' "$T/mcp.txt"; ok $? "MCP 非法 id 返回错误"
grep -q '"id":"s5","error":{"code":-32601' "$T/mcp.txt"; ok $? "MCP 未知方法、字符串 id、最后一行没有换行"

# 分页取回拼回原文
: > "$T/joined.txt"; off=0; pages=0
while :; do
  LC_ALL=C awk -v off="$off" -v lim=7000 -v sid="sha256:$id" -f retrieve.awk "$art" > "$T/c.esc"
  { printf '{"toolResult":{"textResultForLlm":"'; cat "$T/c.esc"; printf '"}}'; } > "$T/c.json"
  LC_ALL=C awk -v out="$T/c.txt" -v root= -f decode.awk "$T/c.json" > /dev/null
  meta="$(LC_ALL=C awk 'NR==1{print; exit}' "$T/c.txt")"
  LC_ALL=C awk 'BEGIN{RS="\001"} {s=s (NR>1?RS:"") $0} END{ i=index(s,"\n"); printf "%s", substr(s,i+1) }' "$T/c.txt" >> "$T/joined.txt"
  pages=$((pages+1))
  case "$meta" in *'"hasMore":true'*) off="$(printf '%s' "$meta" | LC_ALL=C awk '{match($0,/"nextOffset":[0-9]+/); print substr($0,RSTART+13,RLENGTH-13)}')" ;; *) break ;; esac
  [ "$pages" -gt 50 ] && break
done
same_file "$T/joined.txt" "$T/expected.txt"; ok $? "分页取回 $pages 页，拼回后与原文一致"

# 安装 / 卸载（在假的 HOME 里）
FH="$TMPROOT/fake home"; mkdir -p "$FH/.copilot"
printf '# my rules\n- use pnpm\n' > "$FH/.copilot/copilot-instructions.md"
printf 'export FOO=1\n' > "$FH/.zshrc"
( export HOME="$FH" COPILOT_HOME="$FH/.copilot" TOKEN_OPTIMIZER_HOME="$FH/.copilot/token-optimizer" TO_SKIP_MCP=1
  bash cto.sh install >/dev/null 2>&1 && bash cto.sh install > "$T/install.txt" 2>&1 )
ok $? "install 运行两次都成功" "$(LC_ALL=C awk 'NR<=5' "$T/install.txt")"
[ "$(grep -c 'token-optimizer:start' "$FH/.copilot/copilot-instructions.md")" = 1 ] && grep -q 'use pnpm' "$FH/.copilot/copilot-instructions.md"; ok $? "说明文件只有一份，原内容保留"
grep -q '"exec": "/bin/bash"' "$FH/.copilot/hooks/token-optimizer.json"; ok $? "hook 配置已写入"
[ "$(grep -c 'COPILOT_BACKGROUND_COMPACTION_THRESHOLD=0.625' "$FH/.zshrc")" = 1 ] && grep -q 'FOO=1' "$FH/.zshrc"; ok $? "提前压缩阈值写入 .zshrc 一次，原内容保留"
( export HOME="$FH" COPILOT_HOME="$FH/.copilot" TOKEN_OPTIMIZER_HOME="$FH/.copilot/token-optimizer" TO_SKIP_MCP=1
  bash cto.sh uninstall >/dev/null 2>&1 )
[ ! -f "$FH/.copilot/hooks/token-optimizer.json" ] && ! grep -q 'token-optimizer' "$FH/.copilot/copilot-instructions.md" && ! grep -q 'COPILOT_BACKGROUND' "$FH/.zshrc" && grep -q 'use pnpm' "$FH/.copilot/copilot-instructions.md"; ok $? "uninstall 清理干净，原内容保留"

rm -rf "$TMPROOT" 2>/dev/null
echo
echo "$pass passed, $fail failed"
[ "$fail" = 0 ]
