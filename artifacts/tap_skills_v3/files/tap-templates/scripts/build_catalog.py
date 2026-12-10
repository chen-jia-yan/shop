#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""模板库 / 卡片库的校验与目录生成工具。

用法：
    python scripts/build_catalog.py            # 校验 + 生成 catalog.json
    python scripts/build_catalog.py --check    # 只校验，不写文件

校验内容：
    1. 每个模板 manifest 引用的卡片都有对应 card.json；
    2. 卡片 id 与目录名、format 前缀一致；
    3. 卡片 / 模板的 category、scene、format、status 都是 taxonomy.json 里的合法 key；
    4. 卡片必填字段齐全；
    5. 每个模板 content.json 存在。（卡片里的 fragment 只作展示示例，不作强校验。）

产出 catalog.json：给前端的画廊目录——只收录 status 为 active 的模板和卡片。
色系选项不在这里生成，前端直接读 tap-config/themes.json。
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def main():
    check_only = "--check" in sys.argv
    tax = load(os.path.join(ROOT, "taxonomy.json"))
    valid_cat = {c["key"] for c in tax["card_categories"]}
    valid_scene = {s["key"] for s in tax["scenes"]}
    valid_fmt = {f["key"] for f in tax["formats"]}
    valid_status = set(tax["status"].keys())

    errors = []

    # ---- 收集卡片 ----
    cards = []
    for path in sorted(os.listdir(os.path.join(ROOT, "cards"))):
        fmt_dir = os.path.join(ROOT, "cards", path)
        if not os.path.isdir(fmt_dir):
            continue
        for cid in sorted(os.listdir(fmt_dir)):
            cf = os.path.join(fmt_dir, cid, "card.json")
            if not os.path.isfile(cf):
                continue
            card = load(cf)
            cards.append(card)

            for k in ("id", "format", "name", "category", "summary",
                      "use_when", "avoid_when", "slots", "fragment", "status"):
                if k not in card:
                    errors.append(f"{card.get('id', cid)}: 缺字段 {k}")
            exp = f"{card.get('format', '')}.{cid}"
            if card.get("id") != exp:
                errors.append(f"{cid}: id 应为 {exp}，实际 {card.get('id')}")
            if card.get("category") not in valid_cat:
                errors.append(f"{card.get('id')}: 非法 category {card.get('category')}")
            if card.get("format") not in valid_fmt:
                errors.append(f"{card.get('id')}: 非法 format {card.get('format')}")
            if card.get("status") not in valid_status:
                errors.append(f"{card.get('id')}: 非法 status {card.get('status')}")

    card_by_id = {c["id"]: c for c in cards}

    # ---- 收集模板 ----
    templates = []
    for path in sorted(os.listdir(os.path.join(ROOT, "templates"))):
        fmt_dir = os.path.join(ROOT, "templates", path)
        if not os.path.isdir(fmt_dir):
            continue
        for tid in sorted(os.listdir(fmt_dir)):
            mf = os.path.join(fmt_dir, tid, "manifest.json")
            if not os.path.isfile(mf):
                continue
            tpl = load(mf)
            templates.append(tpl)

            if tpl.get("format") not in valid_fmt:
                errors.append(f"{tpl.get('id')}: 非法 format {tpl.get('format')}")
            for s in tpl.get("scenes", []):
                if s not in valid_scene:
                    errors.append(f"{tpl.get('id')}: 非法 scene {s}")
            if tpl.get("status") not in valid_status:
                errors.append(f"{tpl.get('id')}: 非法 status {tpl.get('status')}")
            for c in tpl.get("cards", []):
                if c not in card_by_id:
                    errors.append(f"{tpl.get('id')}: 引用了不存在的卡片 {c}")
            if not os.path.isfile(os.path.join(fmt_dir, tid, "content.json")):
                errors.append(f"{tpl.get('id')}: 缺 content.json")

    if errors:
        print("校验失败：")
        for e in errors:
            print("  -", e)
        sys.exit(1)

    print(f"校验通过：卡片 {len(cards)} 张、模板 {len(templates)} 套。")

    if check_only:
        return

    # ---- 生成 catalog.json（只收录 active）----
    catalog = {
        "taxonomy": tax,
        "cards": [{"id": c["id"], "name": c["name"], "format": c["format"],
                   "category": c["category"], "summary": c["summary"],
                   "use_when": c["use_when"], "avoid_when": c["avoid_when"]}
                  for c in cards if c.get("status") == "active"],
        "templates": [{"id": t["id"], "name": t["name"], "format": t["format"],
                       "scenes": t["scenes"], "tags": t.get("tags", []),
                       "summary": t["summary"], "size": t.get("size", ""),
                       "audience": t.get("audience", "")}
                      for t in templates if t.get("status") == "active"],
    }
    out = os.path.join(ROOT, "catalog.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(catalog, f, ensure_ascii=False, indent=1)
        f.write("\n")
    print(f"已生成 catalog.json：{len(catalog['cards'])} 张卡片、{len(catalog['templates'])} 套模板")


if __name__ == "__main__":
    main()
