<!-- 把下面内容复制进 .github/copilot-instructions.md（VS Code）或 C:\Users\<你>\.copilot\copilot-instructions（Copilot CLI） -->

## 工具结果压缩规则（token-optimizer MCP）

当工具输出/命令结果/文件内容**超过约 4000 字符**时，禁止把全文直接贴进对话。改为：

1. 调用 `compress_result`，把全文传给它，`name` 写清来源（如 "build log"、"test output"）。
2. 只把返回的**压缩摘要**用于分析讨论；牢记返回的 `spill_id`。
3. 需要查看被省略的原文时，用 `retrieve_spill` 按 `spill_id` 取回（大文本用 `char_offset`/`char_length` 分段取，每次 ≤ 20000 字符）。
4. 引用原文细节给用户时，先用 `retrieve_spill` 核对，不要凭压缩摘要猜测被省略的内容。
5. 读取大文件（> 4000 字符）优先用 `compress_file` 而不是整文件读入。
6. 讨论中引用某个压缩结果时，注明 `spill_id`，方便之后回溯。
