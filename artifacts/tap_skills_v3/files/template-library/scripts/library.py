# -*- coding: utf-8 -*-
"""
模板库管理：扫描文件夹 → 生成总目录 catalog.json；新增 / 下线 / 恢复；检查。

模板库靠“文件夹”增删，不靠改代码：
  cards/<skill>/<名称>/card.json + card.svg            一张卡片（单页版式）
  templates/<skill>/<名称>/manifest.json [+ template.pptx/.docx/.xlsx] [+ thumbs/]
                                                       一套成品模板

用法：
  python library.py build                       扫描并生成 catalog.json（前端只读这个文件）
  python library.py check                       只检查不写文件
  python library.py list [--all]                列出（默认只列 active）
  python library.py copy ppt.kpi_cards ppt.kpi_cards_tint   以现有卡片 / 模板为底复制一份新的
  python library.py retire ppt.journey [--reason 原因]       下线（不删除，可恢复）
  python library.py restore ppt.journey
  python library.py confirm ppt.business_review --by 张三   设计 / 业务确认后才进入画廊（见 README）

只用 Python 标准库。
"""
import argparse
import datetime
import json
import os
import re
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOKEN = re.compile(r"\{\{([A-Za-z0-9_.]+)\}\}")
FILE_EXT = {"ppt": ".pptx", "word": ".docx", "excel": ".xlsx"}


def _load(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def _save(obj, p):
    with open(p, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
        f.write("\n")


def _rel(p):
    return os.path.relpath(p, ROOT).replace(os.sep, "/")


def scan():
    """返回 (cards, templates)，每项带 _dir。"""
    cards, templates = {}, {}
    for kind, fn, bucket in (("cards", "card.json", cards), ("templates", "manifest.json", templates)):
        base = os.path.join(ROOT, kind)
        if not os.path.isdir(base):
            continue
        for skill in sorted(os.listdir(base)):
            sd = os.path.join(base, skill)
            if not os.path.isdir(sd):
                continue
            for name in sorted(os.listdir(sd)):
                p = os.path.join(sd, name, fn)
                if os.path.isfile(p):
                    obj = _load(p)
                    obj["_dir"] = os.path.dirname(p)
                    bucket[obj.get("id") or "%s.%s" % (skill, name)] = obj
    return cards, templates


def check(cards, templates, palettes):
    errs, warns = [], []
    for cid, c in cards.items():
        svg = os.path.join(c["_dir"], "card.svg")
        if not os.path.isfile(svg):
            errs.append("%s：缺 card.svg" % cid)
            continue
        with open(svg, encoding="utf-8") as f:
            toks = set(TOKEN.findall(f.read()))
        slots, sample = c.get("slots", {}), c.get("sample", {})
        for t in sorted(toks):
            if t == "font" or t.startswith("c."):
                if t.startswith("c.") and t[2:] not in palettes["roles"]:
                    errs.append("%s：颜色角色 %s 不在 palettes.json 的 roles 里" % (cid, t))
                continue
            if t not in slots:
                errs.append("%s：card.svg 用了 {{%s}}，card.json 没有定义这个槽位" % (cid, t))
            if t not in sample:
                warns.append("%s：槽位 %s 没有示例内容" % (cid, t))
        for s in slots:
            if s not in toks:
                warns.append("%s：槽位 %s 在 card.svg 里没有用到" % (cid, s))
    for tid, t in templates.items():
        if t.get("default_palette") not in palettes["palettes"]:
            errs.append("%s：default_palette 不存在" % tid)
        for i, pg in enumerate(t.get("pages", []), 1):
            c = cards.get(pg.get("card"))
            if c is None:
                errs.append("%s 第 %d 页：卡片 %s 不存在" % (tid, i, pg.get("card")))
                continue
            if c.get("status") == "retired":
                warns.append("%s 第 %d 页：卡片 %s 已下线" % (tid, i, pg["card"]))
            for k, v in (pg.get("values") or {}).items():
                if k not in c.get("slots", {}):
                    errs.append("%s 第 %d 页：%s 不是卡片 %s 的槽位" % (tid, i, k, pg["card"]))
                mx = c.get("slots", {}).get(k, {}).get("max")
                if mx and isinstance(v, str) and len(v) > mx:
                    warns.append("%s 第 %d 页：%s 有 %d 字，超过上限 %d" % (tid, i, k, len(v), mx))
        f = t.get("file")
        if f and not os.path.isfile(os.path.join(t["_dir"], f)):
            errs.append("%s：manifest 写了 file=%s，但文件不存在" % (tid, f))
        if not f:
            warns.append("%s：还没有 Office 模板文件（可预览，暂时由原渲染引擎出文件）" % tid)
    return errs, warns


def _thumbs(d):
    td = os.path.join(d, "thumbs")
    if not os.path.isdir(td):
        return []
    return [_rel(os.path.join(td, x)) for x in sorted(os.listdir(td)) if x.lower().endswith((".png", ".jpg", ".svg"))]


def build_catalog(cards, templates, palettes):
    def pub(o):
        return {k: v for k, v in o.items() if not k.startswith("_")}
    out_cards = []
    for cid, c in cards.items():
        d = pub(c)
        d.pop("sample", None)
        d.update(svg=_rel(os.path.join(c["_dir"], "card.svg")), json=_rel(os.path.join(c["_dir"], "card.json")),
                 thumbs=_thumbs(c["_dir"]))
        out_cards.append(d)
    out_tpls = []
    for tid, t in templates.items():
        d = pub(t)
        d.update(manifest=_rel(os.path.join(t["_dir"], "manifest.json")), thumbs=_thumbs(t["_dir"]),
                 file=_rel(os.path.join(t["_dir"], t["file"])) if t.get("file") else "",
                 page_cards=[p["card"] for p in t.get("pages", [])])
        d.pop("pages", None)
        out_tpls.append(d)
    return {
        "_说明": "由 scripts/library.py build 自动生成，不要手改。前端读本文件展示；status=active 的才展示。",
        "generated": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
        "palettes": [{"id": k, "name": v["name"], "primary": v["primary"], "tint": v["tint"]} for k, v in palettes["palettes"].items()],
        "fonts": [{"id": k, "name": v["name"]} for k, v in palettes["fonts"].items()],
        "templates": out_tpls,
        "cards": out_cards,
    }


def _find(oid, cards, templates):
    if oid in cards:
        return cards[oid], "card.json"
    if oid in templates:
        return templates[oid], "manifest.json"
    sys.exit("找不到：%s" % oid)


def main():
    ap = argparse.ArgumentParser(description="模板库管理")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("build")
    sub.add_parser("check")
    p = sub.add_parser("list")
    p.add_argument("--all", action="store_true")
    p = sub.add_parser("copy")
    p.add_argument("src")
    p.add_argument("new_id")
    for name in ("retire", "restore"):
        p = sub.add_parser(name)
        p.add_argument("id")
        p.add_argument("--reason", default="")
    p = sub.add_parser("confirm")
    p.add_argument("id")
    p.add_argument("--by", required=True)
    a = ap.parse_args()

    palettes = _load(os.path.join(ROOT, "palettes.json"))
    cards, templates = scan()

    if a.cmd in ("build", "check"):
        errs, warns = check(cards, templates, palettes)
        for w in warns:
            print("  提示：" + w)
        for e in errs:
            print("  错误：" + e)
        print("卡片 %d 张，模板 %d 套；错误 %d，提示 %d" % (len(cards), len(templates), len(errs), len(warns)))
        if errs:
            sys.exit(2)
        if a.cmd == "build":
            _save(build_catalog(cards, templates, palettes), os.path.join(ROOT, "catalog.json"))
            print("已写入 catalog.json")
    elif a.cmd == "list":
        for kind, bucket in (("模板", templates), ("卡片", cards)):
            print("== " + kind)
            for oid, o in bucket.items():
                if a.all or o.get("status", "active") == "active":
                    print("  %-28s %-14s %s" % (oid, o.get("name", ""), o.get("status", "active")))
    elif a.cmd == "copy":
        src, fn = _find(a.src, cards, templates)
        skill, _, name = a.new_id.partition(".")
        if not name:
            sys.exit("新编号要写成 <skill>.<名称>，如 ppt.kpi_cards_tint")
        dst = os.path.join(os.path.dirname(os.path.dirname(src["_dir"])), skill, name)
        if os.path.exists(dst):
            sys.exit("已存在：%s" % _rel(dst))
        shutil.copytree(src["_dir"], dst, ignore=shutil.ignore_patterns("thumbs"))
        p = os.path.join(dst, fn)
        obj = _load(p)
        obj.update(id=a.new_id, name=obj.get("name", "") + "（副本）", version="0.1", status="draft", confirmed_by="")
        _save(obj, p)
        print("已复制到 %s（状态 draft，改好后 confirm 再 build）" % _rel(dst))
    else:
        obj, fn = _find(a.id, cards, templates)
        p = os.path.join(obj["_dir"], fn)
        data = _load(p)
        if a.cmd == "retire":
            data.update(status="retired", retired_reason=a.reason)
        elif a.cmd == "restore":
            data["status"] = "active"
            data.pop("retired_reason", None)
        else:
            data.update(status="active", confirmed_by=a.by,
                        confirmed_at=datetime.date.today().strftime("%Y-%m-%d"))
        _save(data, p)
        print("%s → %s。记得再运行 build 更新 catalog.json" % (a.id, data["status"]))


if __name__ == "__main__":
    main()
