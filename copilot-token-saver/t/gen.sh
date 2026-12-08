#!/bin/bash
# 生成一个模拟的 postToolUse 输入（JSON 单行，输出里带颜色码、进度条、重复行、报错和引号/反斜杠）
printf '{"sessionId":"s1","timestamp":1,"cwd":"/x","toolName":"bash","toolArgs":{"command":"npm test"},"toolResult":{"resultType":"success","textResultForLlm":"'
printf '\\u001b[32m> npm test\\u001b[0m\\n'
i=0; while [ $i -lt 300 ]; do printf 'Downloading %d%%\\r' $i; i=$((i+1)); done; printf 'Downloaded\\n'
i=0; while [ $i -lt 200 ]; do printf 'PASS src/mod%d.test.ts (%dms)\\n' $i $i; i=$((i+1)); done
i=0; while [ $i -lt 50 ]; do printf 'npm warn deprecated pkg\\n'; i=$((i+1)); done
printf 'FAIL src/auth.test.ts\\n  Expected: \\"ok\\" path C:\\\\tmp\\\\new\\n  at login (auth.ts:42)\\n  at run (runner.ts:7)\\n'
i=0; while [ $i -lt 150 ]; do printf 'info line %d\\n' $i; i=$((i+1)); done
printf 'Tests: 1 failed, 200 passed"}}'
