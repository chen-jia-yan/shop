# copilot-token-optimizer

给 GitHub Copilot CLI 用的自动省 token 工具，参考 DeepSeek Harness 插件 dsh-token-optimizer 的设计。
Windows / macOS / Linux 通用，只需要 Node.js 16+，没有其他依赖。

## 安装（装一次，之后照常用 copilot）

```
cd 这个文件夹
node test.js          # 先自测，应显示 0 failed
node cli.js install   # 安装
node cli.js doctor    # 检查
```

重开终端、重启 copilot 后生效。

## 功能对照

| dsh-token-optimizer | 这里 |
| --- | --- |
| tools/post-execute 结果压缩：small 原样 / medium 头 4096 + 尾 1024 / large 首尾预览 1000 | postToolUse hook，相同阈值和规则 |
| 去 ANSI、统一换行、合并空行、3 行以上重复行折叠为 `[line repeated xN]` | 相同；另外合并只差数字的行、large 模式保留中间的报错行（可在 config.json 关闭） |
| SPILL_ID = 原文 SHA-256，marker 写明 trimmed, not lost 和真实节省量 | 相同 |
| 先存档再替换，存档失败就保留原文 | 相同 |
| retrieve_spill(spillId, offset, limit)，按 Unicode 字符精确分页，校验哈希 | 本地 MCP 工具，相同参数 |
| 62.5% 提前自动压缩对话 | 环境变量 COPILOT_BACKGROUND_COMPACTION_THRESHOLD=0.625（Copilot 默认约 80%） |
| 会话 token / 缓存统计面板 | `node cli.js stats` 看节省量；缓存和上下文用 copilot 里的 /context |
| 跨会话拒绝取回、fork 继承 | 没做：Copilot 不会把会话 ID 传给 MCP 工具。SPILL_ID 是 64 位哈希，只有见过这段输出才知道 |

## 配置

`~/.copilot/token-optimizer/config.json`（Windows 是 `%USERPROFILE%\.copilot\token-optimizer\config.json`）。
设 `"enabled": false` 可临时关闭压缩。改完立即生效，不用重装。

## 卸载

```
node "~/.copilot/token-optimizer/cli.js" uninstall          # 保留存档
node "~/.copilot/token-optimizer/cli.js" uninstall --purge  # 全部删除
```
