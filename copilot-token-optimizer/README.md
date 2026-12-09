# copilot-token-optimizer —— 在 Copilot 里用的"工具结果压缩器"

把 dsh-token-optimizer 的核心能力（**确定性压缩 + 原文存档 + 精确回取**）移植成了一个独立的 MCP server。
**零依赖**，只需要 Node.js ≥ 18。不需要安装任何 npm 包。

它提供 4 个工具：

| 工具 | 作用 |
|---|---|
| `compress_result` | 把大段文本（命令输出、日志、大文件内容）压缩：保留开头+结尾，中间省略；**原文完整存档**，返回一个 `spill_id` |
| `retrieve_spill` | 之后任何时候用 `spill_id` 精确取回原文（可按字符偏移分段取） |
| `list_spills` | 列出所有存档记录 |
| `compress_file` | 直接压缩一个大文件 |

压缩是**确定性**的：同样的输入永远得到同样的压缩结果（已自动化测试）。
原文存档默认放在 `C:\Users\<你>\.copilot-token-optimizer\spill\`，可用环境变量 `TOKEN_OPTIMIZER_SPILL_DIR` 改。

---

## 第 0 步：确认有 Node.js

打开 PowerShell，输入：

```powershell
node -v
```

显示 `v18` 或更高即可（Copilot CLI 本身就是 npm 装的，一般都有）。
没有的话去 https://nodejs.org 下载 LTS 版安装，装完重开终端再试。

## 第 1 步：把文件放到电脑上

把整个 `copilot-token-optimizer` 文件夹放到一个固定位置，例如：

```
C:\tools\copilot-token-optimizer\server.js
```

放好后在 PowerShell 里手动验证一下（这一步是自查，30 秒）：

```powershell
cd C:\tools\copilot-token-optimizer
node server.js
```

光标不动、没有报错 = 正常（它在等待连接）。按 `Ctrl+C` 退出。

## 第 2 步：接入 VS Code 的 Copilot Agent Mode

1. 在你的**项目根目录**新建文件 `.vscode\mcp.json`（没有 `.vscode` 文件夹就新建一个）。
2. 写入以下内容（注意是 **`servers`** 这个键，路径用正斜杠或双反斜杠）：

```json
{
  "servers": {
    "token-optimizer": {
      "type": "stdio",
      "command": "node",
      "args": ["C:/tools/copilot-token-optimizer/server.js"]
    }
  }
}
```

3. 保存后，打开 Copilot Chat → 切换到 **Agent** 模式。
4. 点输入框下方的 **工具/扳手图标（Tools）**，找到 `token-optimizer`，把 4 个工具勾选启用（第一次可能显示 "Start"，点一下启动）。
5. 验证：对 Copilot 说——

   > 把这段文字用 compress_result 压缩：<随便贴一大段文字>

   它调用成功并返回 `spill_id` 就说明通了。

> 想对**所有项目**生效，而不是每个项目配一次：按 `Ctrl+Shift+P` → 输入 `MCP: Open User Configuration`，
> 在打开的用户级 `mcp.json` 里写同样的 `servers` 配置即可。

## 第 3 步：接入 Copilot CLI

1. 用记事本打开（没有就新建）：

   ```
   C:\Users\234393\.copilot\mcp-config.json
   ```

2. 写入以下内容（注意这里是 **`mcpServers`** 这个键，和 VS Code 的写法**不一样**）：

```json
{
  "mcpServers": {
    "token-optimizer": {
      "command": "node",
      "args": ["C:/tools/copilot-token-optimizer/server.js"]
    }
  }
}
```

   如果文件里已有其他内容，就把 `"token-optimizer": {...}` 这一段并进已有的 `"mcpServers": {...}` 大括号里，别把别人的配置覆盖掉。

3. **重启 Copilot CLI**（退出再进），然后在会话里输入：

   ```
   /mcp show
   ```

   能看到 `token-optimizer` 即成功。

> 另一种方式：直接在 Copilot CLI 会话里输入 `/mcp add`，按提示填 command=`node`、args=`C:/tools/copilot-token-optimizer/server.js`，效果一样。
> 你看到的 `AppData\Local\copilot\mcp-tools` 是它的内部缓存目录，**不要手动改**，配置不在那里。

## 第 4 步：让 Copilot 主动使用（强烈建议）

工具装好了，还要告诉模型"什么时候用"。把下面这段规则加进指令文件（两个都加最好）：

- Copilot CLI：打开 `C:\Users\234393\.copilot\copilot-instructions`，追加下面内容
- VS Code：在项目根目录建 `.github\copilot-instructions.md`，写入下面内容

（片段见 `copilot-instructions-snippet.md`，直接复制粘贴。）

## 常见问题

- **工具列表里看不到 token-optimizer**：99% 是 JSON 写错（多/少逗号、引号）。把文件内容贴进 https://jsonlint.com 检查；注意 VS Code 用 `"servers"`，CLI 用 `"mcpServers"`。
- **报错 `Cannot find module ... server.js`**：`args` 里的路径不对，确认 `server.js` 真实位置，用正斜杠 `C:/tools/...`。
- **Windows 上 command 写 `node` 不生效**：改写成 `node.exe`，或写 node 的完整路径（PowerShell 里 `where.exe node` 查看）。
- **原文存在哪、会不会丢**：存在用户目录 `.copilot-token-optimizer\spill\`，不会随会话删除；`index.json` 是台账。
- **跑自检**：`node test-smoke.js`（在 server.js 同目录），14 项全 PASS 即健康。

## 和原版 dsh-token-optimizer 的差异（诚实说明）

- 原版是 DSH 插件，能在 **harness 层自动拦截**所有工具结果并自动 compaction；Copilot 不开放这个层。
- 所以本移植版是 **MCP 工具形态**：由模型主动调用 `compress_result`，配合指令规则使用。
- 原版的"缓存感知压缩""62.5% 自动压缩""Web 仪表盘"绑定 DSH 内部契约，无法移植，已放弃。

License: MIT（核心思路来自 Snow-ea/dsh-token-optimizer, MIT）。
