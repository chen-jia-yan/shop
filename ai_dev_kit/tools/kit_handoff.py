"""交接说明：一个任务做到哪了、下一步做什么，写成几行字留给下一个对话。

为什么省 token：沿用一个很长的旧对话，之后每一次调用都要把整段历史重新发一遍（缓存过期后还要按全价算）；
新开对话只带这几行交接 + 项目地图，起步只有几千 token。两者的差距会随着对话变长越拉越大。

内容分两部分：
    手动（模型在任务结束、或者你说“要换对话了”时写）：任务、做完了什么、下一步、注意事项
    自动（每一轮结束时钩子自己记，不花额度）：当前阶段、这次会话改过的文件
会话开始时，钩子把它连同当前分支、未提交的文件一起注入（几百字），新对话直接接着做。

用法（都默认当前目录所在的项目）：
    python kit_handoff.py save --task "重复上传幂等" --done "服务层已改，单测通过" --next "改接口层 + 补接口测试" \
        [--notes "共享模块没动"]
    python kit_handoff.py show       # 看会注入什么
    python kit_handoff.py clear      # 任务彻底做完后清掉

存在 <项目>/.ai-dev-kit/handoff.json（不会被提交）。只用标准库。
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path
from typing import Any

import kitlib

MAX_AGE_DAYS = 14


def handoff_path(root: Path) -> Path:
    return root / kitlib.SCOPE_DIRNAME / "handoff.json"


def project_root(cwd: str | None = None) -> Path | None:
    proj = kitlib.get_project(kitlib.load_config(), cwd or ".")
    if not proj:
        return None
    return Path(proj.get("git_root") or proj["path"])


def load(root: Path) -> dict[str, Any]:
    return kitlib.load_json(handoff_path(root), {}) or {}


def _save(root: Path, data: dict[str, Any]) -> None:
    kitlib.save_json(handoff_path(root), data)
    try:
        import scope

        scope.ensure_excluded(root)
    except Exception:  # 写不了 exclude 不影响交接
        pass


def save_manual(root: Path, task: str, done: str, next_step: str, notes: str = "") -> dict[str, Any]:
    data = load(root)
    data["manual"] = {"task": kitlib.redact(task, 160), "done": kitlib.redact(done, 400),
                      "next": kitlib.redact(next_step, 400), "notes": kitlib.redact(notes, 300), "ts": time.time()}
    _save(root, data)
    return data


def save_auto(cwd: str, session: str, stage: str, task: str, files: list[str]) -> None:
    """每一轮结束时调用（钩子里，不花额度）：记下阶段和这次会话改过的文件。"""
    root = project_root(cwd)
    if root is None:
        return
    rels = []
    for f in files:
        rel = kitlib.rel_posix(f, root)
        if not rel.startswith("/") and ":" not in rel[:3] and kitlib.SCOPE_DIRNAME not in rel:
            rels.append(rel)
    data = load(root)
    old = data.get("auto", {}) or {}
    if old.get("session") == session:
        rels = list(dict.fromkeys(list(old.get("files", [])) + rels))
    if not rels and not task:
        return
    data["auto"] = {"session": session, "stage": stage, "task": kitlib.redact(task, 160), "files": rels[-30:],
                    "ts": time.time()}
    _save(root, data)


def _git_state(root: Path) -> list[str]:
    lines: list[str] = []
    code, branch = kitlib.git(["rev-parse", "--abbrev-ref", "HEAD"], root)
    code2, status = kitlib.git(["status", "--porcelain"], root)
    if code == 0 and branch.strip():
        changed = [ln[3:].strip() for ln in status.splitlines() if ln.strip()] if code2 == 0 else []
        changed = [c for c in changed if kitlib.SCOPE_DIRNAME not in c]
        text = f"当前分支：{branch.strip()}；未提交的改动 {len(changed)} 个文件"
        if changed:
            text += "：" + "、".join(changed[:8]) + ("……" if len(changed) > 8 else "")
        lines.append(text)
    return lines


def render(root: Path, max_chars: int = 700, with_git: bool = True) -> str:
    data = load(root)
    now = time.time()
    lines: list[str] = []
    manual = data.get("manual") or {}
    auto = data.get("auto") or {}
    if manual and now - float(manual.get("ts", 0)) < MAX_AGE_DAYS * 86400:
        when = time.strftime("%m-%d %H:%M", time.localtime(float(manual["ts"])))
        lines.append(f"上次的交接（{when}）：{manual.get('task', '')}")
        if manual.get("done"):
            lines.append(f"做完了：{manual['done']}")
        if manual.get("next"):
            lines.append(f"下一步：{manual['next']}")
        if manual.get("notes"):
            lines.append(f"注意：{manual['notes']}")
    if auto and now - float(auto.get("ts", 0)) < MAX_AGE_DAYS * 86400 and float(auto.get("ts", 0)) > float(manual.get("ts", 0)):
        when = time.strftime("%m-%d %H:%M", time.localtime(float(auto["ts"])))
        head = f"上个对话（{when}，自动记录）" + (f"在做：{auto['task']}" if auto.get("task") else "")
        lines.append(head)
        if auto.get("files"):
            files = list(auto["files"])
            lines.append("改过的文件：" + "、".join(files[:10]) + ("……" if len(files) > 10 else ""))
    if lines and with_git:
        lines.extend(_git_state(root))
    text = "\n".join(lines)
    return text if len(text) <= max_chars else text[:max_chars] + "……"


def main(argv: list[str] | None = None) -> int:
    kitlib.setup_console()
    parser = argparse.ArgumentParser(description="交接说明（换对话时用）")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("save")
    p.add_argument("--task", required=True)
    p.add_argument("--done", default="")
    p.add_argument("--next", default="")
    p.add_argument("--notes", default="")
    p.add_argument("--project", default=".")
    for name in ("show", "clear"):
        sp = sub.add_parser(name)
        sp.add_argument("--project", default=".")
    args = parser.parse_args(argv)
    root = project_root(args.project if args.project != "." else None)
    if root is None:
        print("当前目录不在项目里（不是 git 仓库，也没有登记），交接说明只在项目里用。")
        return 2
    if args.cmd == "save":
        save_manual(root, args.task, args.done, args.next, args.notes)
        print("交接已保存。新开对话后会自动带上，不用再交代背景：\n" + render(root))
    elif args.cmd == "show":
        print(render(root, max_chars=4000) or "还没有交接说明")
    else:
        kitlib.save_json(handoff_path(root), {})
        print("交接说明已清空")
    return 0


if __name__ == "__main__":
    sys.exit(main())
