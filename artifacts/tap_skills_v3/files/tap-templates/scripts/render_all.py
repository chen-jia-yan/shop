#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""批量渲染 21 套模板，验证渲染引擎 + 暴露 bug。

对 tap-templates/templates/{ppt,word,excel}/*/ 的每一套，用对应 skill 的
渲染脚本渲染 content.json，输出到 out_dir/<format>/<模板名>.<扩展名>。
模板的 default_theme / style 决定渲染参数。

用法：
    python scripts/render_all.py [输出目录]   # 默认 /tmp/tap_thumbs
"""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))          # files/
TPL = os.path.join(ROOT, "tap-templates", "templates")

RENDER = {
    "ppt":   {"skill": "kb-to-ppt",   "script": "render_pptx.py",  "ext": ".pptx"},
    "word":  {"skill": "kb-to-word",  "script": "render_docx.py",  "ext": ".docx"},
    "excel": {"skill": "kb-to-excel", "script": "render_xlsx.py",  "ext": ".xlsx"},
}


def main():
    out_dir = sys.argv[1] if len(sys.argv) > 1 else "/tmp/tap_thumbs"
    os.makedirs(out_dir, exist_ok=True)

    ok, fail = [], []
    for fmt in ("ppt", "word", "excel"):
        fmt_dir = os.path.join(TPL, fmt)
        if not os.path.isdir(fmt_dir):
            continue
        cfg = RENDER[fmt]
        script = os.path.join(ROOT, cfg["skill"], "scripts", cfg["script"])
        for tid in sorted(os.listdir(fmt_dir)):
            mf = os.path.join(fmt_dir, tid, "manifest.json")
            if not os.path.isfile(mf):
                continue
            m = json.load(open(mf))
            content = os.path.join(fmt_dir, tid, "content.json")
            out = os.path.join(out_dir, fmt, tid + cfg["ext"])
            os.makedirs(os.path.dirname(out), exist_ok=True)

            theme = m.get("default_theme") or m.get("style") or ""
            cmd = [sys.executable, script, content, out]
            if theme and fmt in ("ppt",):
                cmd += ["--theme", theme]
            elif theme and fmt == "word":
                cmd += ["--style", theme]
            elif theme and fmt == "excel":
                cmd += ["--style", theme]

            r = subprocess.run(cmd, capture_output=True, text=True)
            if r.returncode == 0:
                ok.append(m["id"])
                print(f"OK   {m['id']:24s} {theme}")
            else:
                fail.append(m["id"])
                print(f"FAIL {m['id']:24s} {theme}")
                print("     " + (r.stderr.strip().splitlines()[-1] if r.stderr.strip() else "无 stderr"))
                # 打印更完整的错误尾部
                tail = r.stderr.strip().splitlines()[-5:]
                for line in tail:
                    print("     ", line)

    print("\n==== 结果 ====")
    print(f"成功 {len(ok)} 套，失败 {len(fail)} 套")
    if fail:
        print("失败清单：")
        for f in fail:
            print("  -", f)
    sys.exit(1 if fail else 0)


if __name__ == "__main__":
    main()
