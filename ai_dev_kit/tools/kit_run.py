"""禁删运行器：在“禁删保护”下运行一条命令（跑测试、跑项目脚本时用）。

用法：
    python kit_run.py -- uv run pytest tests/unit -q
    python kit_run.py -- python scripts/import_jp.py --dry-run
    python kit_run.py --check                # 检查保护能不能在当前目录的 Python 环境里生效
    python kit_run.py --allow-delete -- python scripts/cleanup_test_kb.py
                                             # 用户同意删除后才用：删除照常执行，每一次都记日志
    python kit_run.py --full -- uv run pytest -q   # 输出不压缩，原样显示

做的事：把工具包的 runtime 目录放到 PYTHONPATH 最前面，并设置 AI_DEV_KIT_NODELETE=1。
被启动的 Python 进程会自动加载 runtime/sitecustomize.py：neo4j、SQLAlchemy、MySQL 驱动、
requests / httpx、Azure 搜索等客户端的删除操作会被拦下并报 KitDeleteBlocked（见 runtime/kit_nodelete.py），
避免测试或脚本在没人知道的情况下删掉数据。确实需要删除时：先评估风险告诉用户，用户同意后加 --allow-delete
重新运行（守卫会核对用户是否真的同意过这一条命令）。
写入、查询不受影响。退出码原样返回。

省 token：输出很长时（默认超过 80 行），前 40 行照常实时显示，后面只显示失败、报错、汇总和最后几行，
完整输出存到 ~/.ai-dev-kit/runs/ 下的日志文件，需要时按行号去读。模型看到的工具结果因此短得多，
而且这段结果之后每一次调用都会被重新发送，省下来的是“行数 × 之后的调用次数”。
行数在 kit.config.json 的 token.run_output_lines 里改；设成 0 或加 --full 就不压缩。

守卫要求 Copilot 跑测试和项目脚本时都通过本脚本；你自己在命令行运行时不受任何影响。
"""

from __future__ import annotations

import argparse
import os
import re
import shlex
import subprocess
import sys
import time
from pathlib import Path

import kitlib

CHECK_CODE = (
    "import sys, os\n"
    "m = sys.modules.get('kit_nodelete')\n"
    "print('KIT_NODELETE_ACTIVE' if (m and m.is_active()) else 'KIT_NODELETE_INACTIVE')\n"
)
RUNS_DIR = kitlib.DATA_DIR / "runs"
KEEP_LOGS = 30
TAIL_LINES = 25
IMPORTANT = re.compile(
    r"(FAILED|FAILURES|ERROR|Error|Exception|Traceback|KitDeleteBlocked|禁删保护|^E\s|^>\s|assert|"
    r"\bfailed\b|\bpassed\b|\berrors?\b|\bwarnings? summary\b|^=+|^_+ .+ _+$|^\s*File \"|:\d+: )"
)


def split_command(parts: list[str]) -> list[str]:
    """`-- uv run pytest` 这样的多段参数原样使用；只给了一整段带空格的字符串时再拆开。"""
    if len(parts) == 1 and " " in parts[0].strip():
        return shlex.split(parts[0], posix=not kitlib.IS_WINDOWS)
    return parts


def condense(lines: list[str], budget: int) -> tuple[list[str], int]:
    """从实时显示之后的输出里挑出要给模型看的行：失败 / 报错 / 汇总（各带下一行）+ 最后几行。
    返回 (挑出的行, 省略的行数)。挑出的行保持原来的顺序。"""
    if len(lines) <= budget:
        return lines, 0
    tail_from = max(0, len(lines) - TAIL_LINES)
    picked: list[int] = []
    for i, line in enumerate(lines[:tail_from]):
        if IMPORTANT.search(line):
            picked.extend((i, i + 1))
    room = max(0, budget - TAIL_LINES)
    keep = sorted(set(i for i in picked if i < tail_from))[:room]
    keep += list(range(tail_from, len(lines)))
    out: list[str] = []
    last = -1
    for i in keep:
        if i - last > 1:
            out.append(f"…（省略 {i - last - 1} 行）")
        out.append(lines[i])
        last = i
    return out, len(lines) - len(keep)


def _log_path() -> Path:
    RUNS_DIR.mkdir(parents=True, exist_ok=True)
    old = sorted(RUNS_DIR.glob("run-*.log"))
    for p in old[: max(0, len(old) - KEEP_LOGS + 1)]:  # 只清理本工具自己写的旧日志
        try:
            p.unlink()
        except OSError:
            pass
    return RUNS_DIR / f"run-{time.strftime('%Y%m%d-%H%M%S')}-{os.getpid()}.log"


def run(parts: list[str], cwd: str | None = None, allow_delete: bool = False, full: bool = False) -> int:
    cmd = split_command(parts)
    if not cmd:
        print("用法：python kit_run.py -- <命令>")
        return 2
    env = kitlib.nodelete_env(allow_delete=allow_delete)
    env.setdefault("PYTHONUTF8", "1")
    real = [kitlib.resolve_exe(cmd[0])] + cmd[1:]
    kitlib.log_event("kit_run", {"cmd": kitlib.redact(" ".join(cmd), 200), "cwd": cwd or os.getcwd(), "allow_delete": allow_delete})
    if allow_delete:
        print("ai-dev-kit：本次运行允许删除数据（用户已同意），每一次删除都会记到日志 nodelete-*.jsonl。")
    budget = int((kitlib.load_config().get("token", {}) or {}).get("run_output_lines", 80))
    if full or budget <= 0:
        try:
            return subprocess.call(real, cwd=cwd, env=env, shell=False)
        except FileNotFoundError:
            print(f"找不到命令：{cmd[0]}")
            return 127
        except KeyboardInterrupt:
            return 130
    try:
        proc = subprocess.Popen(real, cwd=cwd, env=env, shell=False, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    except FileNotFoundError:
        print(f"找不到命令：{cmd[0]}")
        return 127
    head = max(10, budget // 2)
    lines: list[str] = []
    log = _log_path()
    try:
        with open(log, "w", encoding="utf-8", newline="\n") as f:
            assert proc.stdout is not None
            for raw in iter(proc.stdout.readline, b""):
                line = kitlib.decode_bytes(raw).rstrip("\r\n")
                f.write(line + "\n")
                lines.append(line)
                if len(lines) <= head:
                    print(line, flush=True)
        code = proc.wait()
    except KeyboardInterrupt:
        proc.kill()
        return 130
    if len(lines) > head:
        shown, skipped = condense(lines[head:], budget - head)
        for line in shown:
            print(line)
        if skipped:
            print(f"ai-dev-kit：输出共 {len(lines)} 行，已省略 {skipped} 行（失败、报错和汇总都在上面）。"
                  f"完整输出：{log}，需要细节时按行号读取这个文件，不要重新运行。")
    return code


def check(cwd: str | None = None) -> int:
    """用当前目录项目的 Python（登记的 python_cmd 或自动识别的）确认保护会生效。"""
    cfg = kitlib.load_config()
    project = kitlib.get_project(cfg, cwd or ".")
    py = kitlib.expand_cmd(list((project or {}).get("python_cmd") or ["{python}"]), kitlib.base_ctx(cfg, project))
    code, out = kitlib.run(py + ["-c", CHECK_CODE], cwd=cwd or (project or {}).get("path"), timeout=180, nodelete=True)
    active = "KIT_NODELETE_ACTIVE" in out
    print(f"Python：{' '.join(py)}")
    print("禁删保护：" + ("已生效" if active else "没有生效"))
    if not active:
        print("输出：" + out.strip()[-400:])
        print("可能原因：该环境会清空 PYTHONPATH，或者项目里已有同名 sitecustomize。把这段输出发给我。")
    return 0 if active else 1


def main(argv: list[str] | None = None) -> int:
    kitlib.setup_console()
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--" in argv:
        i = argv.index("--")
        head, tail = argv[:i], argv[i + 1:]
    else:
        head, tail = argv, []
    parser = argparse.ArgumentParser(description="在禁删保护下运行命令")
    parser.add_argument("--check", action="store_true", help="检查保护能否在当前项目环境里生效")
    parser.add_argument("--cwd", help="在这个目录里运行")
    parser.add_argument("--allow-delete", action="store_true", help="用户同意删除后才用：放行删除并逐条记日志")
    parser.add_argument("--full", action="store_true", help="输出不压缩，原样显示")
    args, rest = parser.parse_known_args(head)
    if args.check:
        return check(args.cwd)
    return run(rest + tail, args.cwd, args.allow_delete, args.full)


if __name__ == "__main__":
    sys.exit(main())
