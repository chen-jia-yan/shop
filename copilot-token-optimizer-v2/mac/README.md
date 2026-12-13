# copilot-token-optimizer（Mac / Linux 版）

GitHub Copilot CLI 的自动省 token 工具，复刻 DeepSeek Harness 插件 dsh-token-optimizer。
只用系统自带的 bash、awk、shasum（Mac 改 MCP 配置时用系统自带的 osascript），不需要 Node.js。

## 安装（装一次，之后照常用 copilot）

```bash
cd mac 文件夹
bash test.sh            # 自测，应显示 0 failed
bash cto.sh install     # 安装
# 重新打开终端
bash ~/.copilot/token-optimizer/cto.sh doctor
```

打开 copilot，让它跑一条输出很长的命令；结果末尾出现 `[SPILL_ID: ...]` 就是生效了。

其它命令：`bash ~/.copilot/token-optimizer/cto.sh stats`（节省统计）、`... uninstall`（卸载，加 `--purge` 连存档一起删）。

## 配置

改 `~/.copilot/token-optimizer/config.sh`，立即生效（`TO_ENABLED=0` 临时关闭）。

## 说明

- 提前压缩阈值写在 `~/.zshrc`（和已有的 `~/.bashrc`）里，标记之间的一段，卸载时会删掉。
- Linux 没有 osascript：没有 `~/.copilot/mcp-config.json` 时直接创建；已有时用 `copilot mcp add` 添加；都不行就提示你手动添加，压缩照常工作。
