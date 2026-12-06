"""sessionStart 钩子：会话开始时，把“这次会话特有的信息”注入上下文：模式、当前项目要点、本次修改范围、
上次的交接、项目地图概览、已验证的记忆。

控制 token 的做法（2.2）：
- 通用规则（红线、一次做完、删数据怎么做、怎么用能力）只写在 copilot-instructions.md（instructions/personal.md）里，
  这里不再重复一遍。注入的内容之后每一次调用都会重新发送，重复的部分等于每次白付一份；
- 能力目录默认不再整段注入（模型需要时看 /skills 或消息末尾的本地匹配提示），想恢复：
  kit.config.json 里 capabilities.inject_catalog = true；
- 换新对话时带上交接说明和项目地图概览（都由本地脚本生成，不花额度），不用把代码重新翻一遍；
- 内容不含时间戳等每次都变的东西（交接里的时间只精确到分钟，且一个会话里不变），方便前缀缓存命中；
- 记忆只注入“引用位置仍然有效”的条目。
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

import kitlib  # 必须在上一行把 tools 目录加进 sys.path 之后再导入
import mem

TOOLS = kitlib.KIT_ROOT / "tools"

MODE_RULES = {
    "chat": "随手问：直接回答，给出处；不主动改文件，要改先问。",
    "workbench": "工作台：在当前目录里放手做；改动大或有风险时先给 3~5 行方案。",
    "project": ("项目开发：开发类需求按 /kit-autopilot 走（方案 → 用户回复“确认” → 执行 → 验证 → 评审）；"
                "提问、查代码直接回答，不走流程。"),
}

CAPABILITY_RULES = (
    "用能力的规矩：只读的（查、解释、评审、出方案）判断合适就直接用；会改文件或运行命令的先问一句。"
    "消息末尾的“[ai-dev-kit 提示]”只是本地关键词匹配，不合适就忽略。"
)


def _tool(name: str) -> str:
    return f"python \"{TOOLS / name}\""


def _project_lines(project: dict[str, Any], cfg: dict[str, Any]) -> list[str]:
    lines: list[str] = []
    if project.get("_auto"):
        checks = project.get("checks", {})
        lines.append(f"项目：{project.get('name')}（{project.get('path')}，未登记，已按目录自动识别）")
        lines.append("验收命令：" + ("、".join(f"{k}={' '.join(v)}" for k, v in checks.items() if k != "collect") or "无")
                     + f"；一键验证：{_tool('run_checks.py')}")
        return lines
    lines.append(f"项目：{project.get('name')}（{project.get('path')}）")
    if project.get("style_pack"):
        lines.append(f"风格包：写代码或评审前先加载技能 /{project['style_pack']}。")
    if project.get("checks"):
        lines.append(f"一键验证：{_tool('run_checks.py')} --project {project.get('name')}")
    shared, shared_allow = kitlib.shared_areas(project)
    if shared:
        state = kitlib.read_shared_state(project)
        base = state.get("baseline") or {}
        status = (f"已记录基线（通过 {base.get('passed', 0)}，失败 {base.get('failed', 0)}）" if base
                  else f"还没有基线（{_tool('run_checks.py')} --project {project.get('name')} --shared-baseline）")
        lines.append("共享模块（可以改，保持接口兼容）：" + "、".join(shared) + f"；{status}")
        if shared_allow:
            lines.append("其中不需要基线就能改：" + "、".join(shared_allow))
    locked = project.get("locked_areas", [])
    if locked:
        lines.append("锁定区域（不能改）：" + "、".join(locked))
    for note in project.get("notes", [])[:8]:
        lines.append(f"注意：{note}")
    return lines


def _catalog_lines(cfg: dict[str, Any]) -> list[str]:
    try:
        import kit_catalog

        text = kit_catalog.digest(kit_catalog.load(), max_chars=1400)
    except Exception as exc:  # 目录坏了不影响会话
        kitlib.log_event("session_start", {"where": "catalog", "error": repr(exc)[:200]})
        return []
    if not text:
        return []
    return ["可以用的技能和代理：", text, CAPABILITY_RULES]


def _resume_lines(project: dict[str, Any] | None, cfg: dict[str, Any]) -> list[str]:
    """换了新对话也能接着做：上次的交接 + 项目地图概览。都是本地文件，不花额度。"""
    tok = cfg.get("token", {}) or {}
    if not project:
        return []
    lines: list[str] = []
    root = Path(project.get("git_root") or project.get("path") or ".")
    if tok.get("handoff", True):
        try:
            import kit_handoff

            text = kit_handoff.render(root, max_chars=int(tok.get("handoff_max_chars", 700)))
        except Exception as exc:
            kitlib.log_event("session_start", {"where": "handoff", "error": repr(exc)[:200]})
            text = ""
        if text:
            lines.append("[接着上次做] 下面是上个对话留下的交接，直接接着做，不用把代码重新熟悉一遍；"
                         "用户说的是新任务就忽略它：")
            lines.append(text)
    if tok.get("project_map", True):
        try:
            import kit_map

            map_root = Path(project.get("path") or root)
            # 已经有地图时顺手增量更新（只看修改时间，变了的文件才重新解析）；第一次生成留给模型按提示运行，不拖慢会话启动
            data = kit_map.load(map_root, project, refresh=kit_map.map_path(map_root).exists())
            text = kit_map.overview(data, max_chars=int(tok.get("map_max_chars", 600)))
        except Exception as exc:
            kitlib.log_event("session_start", {"where": "map", "error": repr(exc)[:200]})
            text = ""
        tool = _tool("kit_map.py")
        if text:
            lines.append(f"项目地图（本地生成，按目录列出主要的类）：\n{text}")
            lines.append(f"找代码先查地图，不要整目录 grep、整文件读：{tool} find <类名或函数名> 直接给出 文件:行号，"
                         f"{tool} show <目录> 列出每个文件的函数和行号，然后只读需要的那几十行。"
                         f"上次以来改过的文件：{tool} changed。")
        else:
            lines.append(f"找代码前先生成项目地图（几秒，不花额度）：{tool} build，之后用 find / show 定位到 文件:行号 再读。")
    return lines


def build_context(cwd: str, cfg: dict[str, Any]) -> str:
    profile = kitlib.get_profile(cfg, os.environ.get("AI_DEV_KIT_PROFILE"))
    info = kitlib.current_mode(cfg, cwd)
    kind = info["kind"]
    project = info.get("project")
    lines: list[str] = ["[ai-dev-kit 会话信息]（通用规则见个人规则，这里只写这次会话特有的）"]
    source = "用户手动指定" if info["source"] == "manual" else "按位置自动判断"
    lines.append(f"模式：{info['label']}（{source}）。{MODE_RULES[info['mode']]}")
    if profile.get("token_mode", "full") == "lean":
        lines.append("输出：省 token。只给结论、改动摘要、命令关键输出行和核对表；不要复述代码。")

    if project:
        lines.extend(_project_lines(project, cfg))
    elif kind == "other":
        lines.append("当前不在 git 仓库里：写文档、整理资料、写脚本都可以直接做。")

    scope_root, scope = kitlib.find_scope(cwd)
    if scope:
        files = list(scope.get("files", [])) + list(scope.get("globs", []))
        lines.append(f"本次任务：{scope.get('task', '（未填写）')}")
        lines.append("本次只允许修改：" + ("、".join(files[:20]) if files else "（名单为空：不允许修改任何文件）")
                     + ("……" if len(files) > 20 else ""))

    lines.extend(_resume_lines(project, cfg))

    caps = cfg.get("capabilities", {}) or {}
    if caps.get("auto_suggest", True) and caps.get("inject_catalog", False):
        lines.extend(_catalog_lines(cfg))

    mem_cfg = cfg.get("memory", {}) or {}
    project_name = project.get("name") if project and not project.get("_auto") else None
    project_path = project.get("path") if project else cwd
    digest = mem.digest(project_name, project_path, max_chars=int(mem_cfg.get("digest_max_chars", 1200)),
                        max_items=int(mem_cfg.get("digest_max_items", 8)))
    if digest:
        lines.append("相关记忆（已核对引用仍有效）：")
        lines.append(digest)

    text = "\n".join(lines)
    limit = int((cfg.get("session_context", {}) or {}).get("max_chars", 3000))
    if len(text) > limit:
        text = text[:limit] + "\n……（摘要已截断）"
    return text


def main() -> int:
    result: dict[str, Any] = {}
    kitlib.heartbeat("sessionStart")
    try:
        raw = sys.stdin.buffer.read().decode("utf-8", errors="replace")
        payload = json.loads(raw) if raw.strip() else {}
        cfg = kitlib.load_config()
        cwd = str(payload.get("cwd") or os.getcwd())
        try:  # 告诉桌面机器人：新会话在哪里开始（失败不影响会话）
            import kit_status

            kit_status.remember_session(cwd, cfg)
        except Exception as exc:
            kitlib.log_event("session_start", {"where": "status", "error": repr(exc)[:200]})
        try:
            import kit_metrics

            kit_metrics.record("session_start", payload, cwd=cwd)
        except Exception as exc:
            kitlib.log_event("session_start", {"where": "metrics", "error": repr(exc)[:200]})
        kitlib.reads_reset(str(payload.get("sessionId") or payload.get("session_id") or ""))
        if (cfg.get("session_context", {}) or {}).get("enabled", True):
            result = {"additionalContext": build_context(cwd, cfg)}
    except Exception as exc:  # 注入失败不影响会话启动
        kitlib.log_event("session_start", {"error": repr(exc)[:300]})
        result = {}
    sys.stdout.write(json.dumps(result, ensure_ascii=False))
    sys.stdout.flush()
    return 0


if __name__ == "__main__":
    if "--preview" in sys.argv:
        kitlib.setup_console()
        text = build_context(os.getcwd(), kitlib.load_config())
        print(text)
        print(f"\n（共 {len(text)} 字，约 {int(len(text) / 1.6)} token；这段内容之后每次调用都会重新发送）")
        sys.exit(0)
    sys.exit(main())
