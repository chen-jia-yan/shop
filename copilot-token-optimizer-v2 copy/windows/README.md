# copilot-token-optimizer（Windows 版）

GitHub Copilot CLI 的自动省 token 工具，复刻 DeepSeek Harness 插件 dsh-token-optimizer。
只用 Windows 自带的 PowerShell，不需要 Node.js、npm 或管理员权限。

## 安装（装一次，之后照常用 copilot）

1. 把整个 `windows` 文件夹拷到电脑上任意位置。
2. 双击 `test.cmd` 自测，最后应显示 `0 failed`。
3. 在这个文件夹里打开命令行（地址栏输入 `cmd` 回车），运行：
   ```
   cto.cmd install
   ```
4. 关掉终端重新打开，运行检查：
   ```
   "%USERPROFILE%\.copilot\token-optimizer\cto.cmd" doctor
   ```
5. 打开 copilot，让它跑一条输出很长的命令；结果末尾出现 `[SPILL_ID: ...]` 就是生效了。

其它命令：`cto.cmd stats`（节省统计）、`cto.cmd uninstall`（卸载，加 `-Purge` 连存档一起删）。

## 装了什么

| 位置 | 作用 |
| --- | --- |
| `%USERPROFILE%\.copilot\hooks\token-optimizer.json` | 每次工具执行完自动压缩长结果 |
| `%USERPROFILE%\.copilot\mcp-config.json` 里的 `token-optimizer` | 提供 `retrieve_spill`，按 SPILL_ID 取回原文 |
| `%USERPROFILE%\.copilot\copilot-instructions.md` 标记之间的一段 | 告诉模型怎么省 token、怎么取回原文 |
| 用户环境变量 `COPILOT_BACKGROUND_COMPACTION_THRESHOLD=0.625` | 上下文到 62.5% 就提前压缩对话（默认约 80%） |
| `%USERPROFILE%\.copilot\token-optimizer\` | 程序、`config.json` 配置、`spill\` 存档、`ledger.tsv` 统计 |

原有的 MCP 配置会先备份成 `mcp-config.json.bak`；说明文件里你自己写的内容不会动。

## 配置

改 `%USERPROFILE%\.copilot\token-optimizer\config.json`，立即生效：
- `"enabled": false` 临时关闭压缩
- `smallResultChars` / `largeResultChars` / `mediumHeadChars` / `mediumTailChars` / `previewChars` 与原插件同名同义
- `keepErrorLines`、`collapseSimilar` 是额外功能，可设 `0` / `false` 关闭
- `retentionDays` 存档保留天数（原插件永久保留，设 0 可同样永久保留）

## 公司电脑上可能遇到的问题

- doctor 提示“执行策略被组策略锁死”：公司禁止运行未签名脚本，需要 IT 放行。
- doctor 全部正常，但会话里不出现 SPILL_ID：公司可能禁用了用户级 hook，需要 IT 确认。
- 只是 MCP 被禁用：压缩照常工作，模型会按标记里的文件路径读取原文。

## 速度

安装时会用 Windows 自带的 .NET 编译器（`csc.exe`）把 `hook.cs` 编译成 `hook.exe`。之后每次工具调用直接运行这个小程序，不再启动 PowerShell。
另外编辑文件、问用户这类工具通过 matcher 直接不触发 hook。
如果编译失败，或公司不允许运行这个 exe，安装会自动退回 PowerShell 版；安装输出和 doctor 会显示用的是哪种、试跑用了多少毫秒。

## IT 不放行时：免脚本版（lite 文件夹）

双击 `lite\install-lite.cmd`。它不运行任何 PowerShell 脚本，只做两件事：
1. 把一份省 token 说明复制到 `%USERPROFILE%\.copilot\instructions\token-optimizer.instructions.md`。说明里多了“自己控制输出”的规则：长输出先写到文件，只看结尾和报错行。
2. 设置用户环境变量 `COPILOT_BACKGROUND_COMPACTION_THRESHOLD=0.625`。

没有自动压缩和取回原文，省得比完整版少，但不受脚本限制。卸载：双击 `lite\uninstall-lite.cmd`。
完整版和免脚本版不要同时装：装完整版时会自动删掉免脚本版的说明文件；如果已经装了完整版，免脚本版会提示你先卸载完整版。
