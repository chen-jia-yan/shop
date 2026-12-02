"""项目地图：把项目里每个 Python 文件“有什么”记成一份小索引，新开对话不用再把代码翻一遍。

为什么省 token：模型自己并不记得上次读过什么。换一个对话（或者上下文被压缩）后，它只能重新 grep、
重新打开文件来熟悉项目，这些内容又会被带进之后的每一次调用。地图由本地脚本生成，**不花额度**：
每个文件一行（行数、第一句说明、类和函数及行号），模型先看地图定位，再按行号只读需要的那一段。

哈希缓存：每个文件记下修改时间、大小和内容哈希。再次生成时，修改时间和大小都没变的文件直接沿用上次的结果，
只有变了的文件才重新解析；“changed” 能列出上次生成以来内容真的变了的文件（只改了时间、内容没变的不算）。

用法（都默认当前目录所在的项目）：
    python kit_map.py build                 # 生成 / 增量更新（只解析变了的文件）
    python kit_map.py show [目录或文件前缀]   # 看地图，例如 show src/tap_ai/api
    python kit_map.py find 名字              # 找类、函数在哪个文件第几行（不区分大小写，部分匹配）
    python kit_map.py changed               # 上次生成以来内容变了的文件
    python kit_map.py overview              # 一屏的概览（会话开头注入用）

索引存在 <项目>/.ai-dev-kit/map/index.json（已加进 .git/info/exclude，不会被提交）。只用标准库。
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import os
import sys
import time
from pathlib import Path
from typing import Any

import kitlib

SKIP_DIRS = {".git", ".venv", "venv", "env", "node_modules", "__pycache__", ".mypy_cache", ".ruff_cache",
             ".pytest_cache", "build", "dist", ".tox", ".nox", ".ai-dev-kit", "site-packages", ".idea", ".vscode"}
MAX_FILES = 4000
MAX_BYTES = 1_500_000
VERSION = 1


def map_path(root: Path) -> Path:
    return root / kitlib.SCOPE_DIRNAME / "map" / "index.json"


def project_root(cwd: str | None = None) -> tuple[Path, dict[str, Any] | None]:
    cfg = kitlib.load_config()
    proj = kitlib.get_project(cfg, cwd or ".")
    if proj:
        return Path(proj["path"]), proj
    return Path(cwd or os.getcwd()).resolve(), None


def _source_roots(root: Path, proj: dict[str, Any] | None) -> list[Path]:
    dirs = list((proj or {}).get("source_dirs") or []) + list((proj or {}).get("test_dirs") or [])
    roots = [root / d for d in dirs if d and d != "." and (root / d).is_dir()]
    return roots or [root]


def _iter_py(roots: list[Path]) -> list[Path]:
    out: list[Path] = []
    for base in roots:
        for folder, dirs, files in os.walk(base):
            dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not d.startswith(".") and not d.endswith(".egg-info"))
            for name in sorted(files):
                if name.endswith((".py", ".pyi")):
                    out.append(Path(folder) / name)
                    if len(out) >= MAX_FILES:
                        return out
    return out


def _first_line(text: str | None) -> str:
    if not text:
        return ""
    line = text.strip().splitlines()[0].strip() if text.strip() else ""
    return line[:80]


def parse(source: str) -> dict[str, Any]:
    """一个文件里有什么：说明、类（含方法）、函数、常量。语法错误时只记行数。"""
    info: dict[str, Any] = {"lines": source.count("\n") + 1, "doc": "", "items": []}
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError):
        info["error"] = "语法错误，无法解析"
        return info
    info["doc"] = _first_line(ast.get_docstring(tree))
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            methods = [n.name for n in node.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
                       and (not n.name.startswith("_") or n.name == "__init__")]
            info["items"].append({"k": "class", "n": node.name, "l": node.lineno, "m": methods[:20],
                                  "d": _first_line(ast.get_docstring(node))})
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            info["items"].append({"k": "def", "n": node.name, "l": node.lineno, "d": _first_line(ast.get_docstring(node))})
        elif isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            for t in targets:
                if isinstance(t, ast.Name) and t.id.isupper() and len(t.id) > 2:
                    info["items"].append({"k": "const", "n": t.id, "l": node.lineno})
    return info


def build(root: Path, proj: dict[str, Any] | None = None, quiet: bool = False) -> dict[str, Any]:
    """生成或增量更新地图：修改时间和大小没变的文件沿用上次结果。"""
    path = map_path(root)
    old = kitlib.load_json(path, {}) or {}
    old_files: dict[str, Any] = old.get("files", {}) if old.get("version") == VERSION else {}
    files: dict[str, Any] = {}
    parsed = reused = 0
    for f in _iter_py(_source_roots(root, proj)):
        rel = kitlib.rel_posix(f, root)
        sig = kitlib.file_sig(f)
        prev = old_files.get(rel)
        if prev and prev.get("sig") == sig:
            files[rel] = prev
            reused += 1
            continue
        try:
            raw = f.read_bytes()
        except OSError:
            continue
        if len(raw) > MAX_BYTES:
            continue
        digest = hashlib.sha1(raw).hexdigest()[:16]
        if prev and prev.get("hash") == digest:  # 只是修改时间变了，内容一样
            files[rel] = dict(prev, sig=sig)
            reused += 1
            continue
        entry = parse(kitlib.decode_bytes(raw))
        entry.update(sig=sig, hash=digest, prev_hash=(prev or {}).get("hash", ""), changed=time.time() if prev else 0)
        files[rel] = entry
        parsed += 1
    data = {"version": VERSION, "root": str(root), "built": time.time(), "files": files}
    if files != old_files or not path.exists():
        kitlib.save_json(path, data)
        git_root = kitlib.find_git_root(root)
        if git_root:
            try:
                import scope

                scope.ensure_excluded(git_root)
            except Exception:  # 写不了 exclude 不影响地图
                pass
    if not quiet:
        print(f"项目地图：{len(files)} 个文件（重新解析 {parsed} 个，沿用 {reused} 个）→ {path}")
    return data


def load(root: Path, proj: dict[str, Any] | None = None, refresh: bool = True) -> dict[str, Any]:
    if refresh:
        return build(root, proj, quiet=True)
    return kitlib.load_json(map_path(root), {}) or {}


def _line(rel: str, e: dict[str, Any]) -> str:
    parts = [f"{rel}（{e.get('lines', 0)} 行）"]
    if e.get("doc"):
        parts.append(e["doc"])
    names: list[str] = []
    for it in e.get("items", []):
        if it["k"] == "class":
            methods = it.get("m") or []
            tail = ("：" + "、".join(methods[:8]) + ("…" if len(methods) > 8 else "")) if methods else ""
            names.append(f"class {it['n']}:{it['l']}{tail}")
        elif it["k"] == "def":
            names.append(f"{it['n']}():{it['l']}")
    if names:
        parts.append("；".join(names[:12]) + ("……" if len(names) > 12 else ""))
    if e.get("error"):
        parts.append(e["error"])
    return " — ".join(parts)


def show(data: dict[str, Any], prefix: str = "", limit: int = 120) -> list[str]:
    prefix = prefix.replace("\\", "/").strip("/")
    rows = [(rel, e) for rel, e in sorted(data.get("files", {}).items()) if not prefix or rel.startswith(prefix)]
    out = [_line(rel, e) for rel, e in rows[:limit]]
    if len(rows) > limit:
        out.append(f"……还有 {len(rows) - limit} 个文件，缩小范围：show <目录>")
    return out


def find(data: dict[str, Any], name: str, limit: int = 40) -> list[str]:
    key = name.lower()
    out: list[str] = []
    for rel, e in sorted(data.get("files", {}).items()):
        for it in e.get("items", []):
            hit = key in it["n"].lower()
            methods = [m for m in it.get("m", []) if key in m.lower()]
            if hit:
                out.append(f"{rel}:{it['l']}  {it['k']} {it['n']}" + (f" — {it['d']}" if it.get("d") else ""))
            for m in methods:
                out.append(f"{rel}  {it['n']}.{m}（在 class {it['n']}:{it['l']} 里）")
            if len(out) >= limit:
                return out
    return out


def changed(data: dict[str, Any]) -> list[str]:
    rows = [(e.get("changed", 0), rel) for rel, e in data.get("files", {}).items() if e.get("changed")]
    return [f"{time.strftime('%m-%d %H:%M', time.localtime(ts))}  {rel}" for ts, rel in sorted(rows, reverse=True)[:40]]


def overview(data: dict[str, Any], max_chars: int = 700) -> str:
    """一屏概览：按目录数文件、列出主要的类。给会话开头注入用，不刷新地图（不拖慢会话启动）。"""
    files = data.get("files", {})
    if not files:
        return ""
    groups: dict[str, list[str]] = {}
    for rel, e in files.items():
        folder = rel.rsplit("/", 1)[0] if "/" in rel else "."
        depth = folder.split("/")
        key = "/".join(depth[:3])
        groups.setdefault(key, []).extend(it["n"] for it in e.get("items", []) if it["k"] == "class")
    counts: dict[str, int] = {}
    for rel in files:
        folder = rel.rsplit("/", 1)[0] if "/" in rel else "."
        key = "/".join(folder.split("/")[:3])
        counts[key] = counts.get(key, 0) + 1
    lines = []
    for key in sorted(groups, key=lambda k: -counts[k]):
        classes = groups[key][:5]
        lines.append(f"{key}（{counts[key]} 个文件）" + ("：" + "、".join(classes) if classes else ""))
    text = "\n".join(lines)
    return text if len(text) <= max_chars else text[:max_chars].rsplit("\n", 1)[0] + "\n……"


def main(argv: list[str] | None = None) -> int:
    kitlib.setup_console()
    parser = argparse.ArgumentParser(description="项目地图（本地生成，不花额度）")
    parser.add_argument("cmd", choices=["build", "show", "find", "changed", "overview"])
    parser.add_argument("arg", nargs="?", default="")
    parser.add_argument("--project", default=".")
    parser.add_argument("--all", action="store_true", help="show 时不限制行数")
    args = parser.parse_args(argv)
    root, proj = project_root(args.project if args.project != "." else None)
    if args.cmd == "build":
        build(root, proj)
        return 0
    data = load(root, proj, refresh=True)
    if args.cmd == "show":
        lines = show(data, args.arg, limit=100000 if args.all else 120)
    elif args.cmd == "find":
        if not args.arg:
            print("用法：kit_map.py find 名字")
            return 2
        lines = find(data, args.arg) or [f"地图里没有叫 {args.arg} 的类或函数（只收录顶层的类、函数和类的公开方法）"]
    elif args.cmd == "changed":
        lines = changed(data) or ["上次生成以来没有内容变化的文件"]
    else:
        lines = [overview(data, max_chars=4000) or "地图是空的"]
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
