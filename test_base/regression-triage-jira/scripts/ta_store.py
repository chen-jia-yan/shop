"""工作区：保存导入的批次、人工记录、截图、Jira 草稿；规则、自定义规则、纠错样本的读写和修改记录。

页面（经 ta_server）和命令行（ta.py）都通过这里读写，分析一律调用 ta_engine。
文件位置（都在本机）：
    workspace/runs/<批次>/run.json   批次信息和用例（原始字段 + 人工记录）
    workspace/runs/<批次>/shots/     截图
    workspace/ocr.json              截图文字识别结果和画面特征（按图片内容 sha256）
    workspace/baselines.json        人工指定的正常截图（按用例编号；没指定时用这个用例通过时的截图）
    workspace/history.json          历史记忆：人工确认过的“报错指纹 → 分类”，以后同样的报错直接套用
    workspace/drafts.json           Jira 草稿；workspace/jira_log.json 提交记录；workspace/settings.json 个人设置
    config/categories.json          分类（团队共用）
    config/rules.json               判断规则 + 提示词库 + 自定义规则 + 修改记录（团队共用）
    config/corrections.json         纠错样本（团队共用）
"""
from __future__ import annotations

import base64
import copy
import hashlib
import json
import os
import re
import shutil
import threading
import time
from datetime import datetime
from html import escape as html_escape
from pathlib import Path

import ta_engine as E
import ta_import as I
import ta_jira as J
import ta_ocr
import ta_shot

ROOT = E.ROOT
_s = E._s
CORR_FILE = ROOT / "config" / "corrections.json"
JIRA_FILE = ROOT / "config" / "jira.json"
TAP_FILE = ROOT / "config" / "tap.json"   # TAP 接口地址：只放本机，不随 skill 分享（见 config/tap.example.json）
RAW = ("uid", "run", "seq", "id", "name", "result", "error", "stack", "exceptionRaw", "pageText", "screenshot", "start",
       "module", "device", "failed", "parent", "attempt")
HUMAN = ("obs", "ai", "dataCheck", "dataNote", "override", "rerun", "rerunNote", "rerunReq", "r2", "review", "planSet")
IMG_EXT = {"image/png": ".png", "image/jpeg": ".jpg", "image/jpg": ".jpg", "image/gif": ".gif", "image/bmp": ".bmp", "image/webp": ".webp"}
SYS_RE = re.compile(r"(?<![A-Za-z])(" + "|".join(re.escape(s) for s in E.SYSTEMS) + r")(?![A-Za-z])", re.I)


def detect_system(*texts) -> str:
    """从批次名、文件名、测试计划、用例名里认出系统（NBS / LAS / Smart / Claims），认不出返回空。"""
    cnt = {}
    for t in texts:
        for m in SYS_RE.finditer(str(t or "")):
            k = next(s for s in E.SYSTEMS if s.lower() == m.group(1).lower())
            cnt[k] = cnt.get(k, 0) + 1
    return max(cnt, key=cnt.get) if cnt else ""


def now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _ts(s) -> float:
    """“2026-10-30 21:00(:00)” → 时间戳；认不出返回 0。"""
    s = str(s or "").strip()[:19]
    for f in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return datetime.strptime(s[:len(datetime.now().strftime(f))], f).timestamp()
        except ValueError:
            continue
    return 0.0


def read_json(p: Path, default):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return default


def write_json(p: Path, data, indent=None) -> None:
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=indent), encoding="utf-8")
    tmp.replace(p)


def safe_name(s: str, n=40) -> str:
    return re.sub(r"[^\w.\-]+", "_", str(s))[:n].strip("_") or "x"


class UserError(Exception):
    """可以直接显示给用户的错误。"""


class Store:
    def __init__(self, ws: Path | None = None, rules_file: Path | None = None, corr_file: Path | None = None, jira_file: Path | None = None, auto_ocr=True, lazy=False):
        self.ws = Path(ws or ROOT / "workspace")
        self.rules_file = Path(rules_file or E.RULES_FILE)
        self.corr_file = Path(corr_file or CORR_FILE)
        self.jira_file = Path(jira_file or JIRA_FILE)
        self.tap_file = self.jira_file.parent / "tap.json" if jira_file else TAP_FILE
        self.auto_ocr = auto_ocr  # 页面：导入后在后台识别；命令行：自己调用 ocr_sync()
        self.lock = threading.RLock()
        self.parsed = {}  # 导入前解析好的文件，key 是 token
        self.ocr_state = {"running": False, "msg": "", "at": ""}
        self._view = None
        self._rules_mtime = None
        self.ready = threading.Event()
        self.load_error = ""
        self.runs, self.drafts, self.jira_log, self.settings, self.baselines, self.history = [], [], [], {}, {}, {}
        if lazy:
            # 页面启动：先把服务开起来、页面打开，数据在后台读和分析（页面上显示“正在加载”）
            threading.Thread(target=self._bg_load, daemon=True).start()
        else:
            self.load()
            self.ready.set()

    def _bg_load(self):
        try:
            self.load()
            self.analyzed()
        except Exception as e:  # noqa: BLE001
            import traceback
            traceback.print_exc()
            self.load_error = str(e)
        finally:
            self.ready.set()

    def wait_ready(self, timeout=120):
        self.ready.wait(timeout)
        if self.load_error:
            raise UserError("数据读取失败：" + self.load_error + "（详细信息在 workspace/server.log）")

    # ------------------------------------------------------------ 读取
    def load(self):
        with self.lock:
            self.runs = []
            rd = self.ws / "runs"
            if rd.exists():
                for p in sorted(rd.glob("*/run.json")):
                    r = read_json(p, None)
                    if r and r.get("id"):
                        self.runs.append(r)
            self.runs.sort(key=lambda r: r.get("at", ""))
            for r in self.runs:
                if not r.get("system"):
                    r["system"] = detect_system(r.get("name"), r.get("file"), r.get("plan"), " ".join(_s(c.get("name")) for c in r.get("cases", [])[:30]))
            self.drafts = read_json(self.ws / "drafts.json", [])
            self.jira_log = read_json(self.ws / "jira_log.json", [])
            self.settings = read_json(self.ws / "settings.json", {})
            self.baselines = read_json(self.ws / "baselines.json", {})
            self.history = read_json(self.ws / "history.json", {})
            self.ocr_idx = ta_ocr.load_index(self.ws / "ocr.json")
            self.load_rules()
            self._view = None

    def load_rules(self):
        self.doc = E.load_rule_doc(self.rules_file)
        self._rules_mtime = self.rules_file.stat().st_mtime if self.rules_file.exists() else None
        self.corr = read_json(self.corr_file, {"tool": "ta-corrections", "v": 1, "items": []})
        self.corr.setdefault("items", [])

    def check_rules_changed(self):
        """规则文件被别人改过（例如同步了团队的新版本）时自动重新读取。"""
        m = self.rules_file.stat().st_mtime if self.rules_file.exists() else None
        if m != self._rules_mtime:
            self.load_rules()
            self._view = None

    @property
    def rules(self):
        return self.doc["rules"]

    @property
    def custom(self):
        return self.doc["custom"]

    @property
    def lexicon(self):
        return self.doc["lexicon"]

    def run_of(self, rid):
        return next((r for r in self.runs if r["id"] == rid), None)

    def stored(self, uid):
        rid = uid.split("#")[0]
        r = self.run_of(rid)
        return next((c for c in r["cases"] if c["uid"] == uid), None) if r else None

    def save_run(self, r):
        write_json(self.ws / "runs" / r["id"] / "run.json", r)
        self._view = None

    def save_drafts(self):
        write_json(self.ws / "drafts.json", self.drafts)

    def save_settings(self):
        write_json(self.ws / "settings.json", self.settings, 1)

    # ------------------------------------------------------------ 分析
    def analyzed(self) -> list[dict]:
        """全部用例（工作副本）跑一遍判断。结果缓存，数据或规则变了才重新分析。"""
        with self.lock:
            self.check_rules_changed()
            if self._view is not None:
                return self._view
            cases = []
            bases = self._baselines()
            for r in self.runs:
                for s in r["cases"]:
                    c = E.make_case(copy.deepcopy(s), self.rules)
                    c["system"] = r.get("system") or ""
                    c["shots"] = [dict(x, src="/files/" + r["id"] + "/" + x["file"]) for x in s.get("shots") or []]
                    c["shots2"] = [dict(x, src="/files/" + r["id"] + "/" + x["file"]) for x in s.get("shots2") or []]
                    if c.get("failed"):
                        t = E.ocr_text([self.ocr_idx.get(x.get("sha")) for x in s.get("shots") or [] if not (self.ocr_idx.get(x.get("sha")) or {}).get("error")])
                        if t:
                            c["ocrText"] = t
                        self._see(c, bases.get(str(c["id"])))
                    cases.append(c)
            E.classify_all(cases, self.rules, self.custom, self.lexicon, self.history)
            ta_shot.groups(cases)
            known = {d.get("sig"): d.get("issueKey") for d in self.drafts if d.get("status") == "submitted" and d.get("issueKey") and d.get("sig")}
            E.cross_run(cases, {r["id"]: {"idx": i, "system": r.get("system") or ""} for i, r in enumerate(self.runs)}, known)
            self._view = cases
            self._by_uid = {c["uid"]: c for c in cases}
            return cases

    def case(self, uid):
        self.analyzed()
        return self._by_uid.get(uid)

    # ------------------------------------------------------------ 自动看图（不用 AI，见 ta_shot）
    def _baselines(self) -> dict:
        """每个用例编号的正常截图：人工指定的优先，其次是最近一次通过（或重跑通过）时的截图。{用例编号: (批次, 截图, 来源)}"""
        out = {}
        for r in self.runs:
            for s in r["cases"]:
                if not s.get("failed") and s.get("shots"):
                    out[str(s["id"])] = (r["id"], s["shots"][-1], "通过时的")
                elif s.get("rerun") == "pass" and s.get("shots2"):
                    out[str(s["id"])] = (r["id"], s["shots2"][-1], "重跑通过时的")
        for k, b in (self.baselines or {}).items():
            if self.run_of(b.get("run")) and (self.ws / "runs" / b["run"] / "shots" / b.get("file", "")).is_file():
                out[k] = (b["run"], b, "人工指定的正常")
        return out

    def _see(self, c, base):
        idx = self.ocr_idx
        ok = lambda x: idx.get(x.get("sha")) and not idx[x["sha"]].get("error")
        shots = [(idx[x["sha"]], idx[x["sha"]].get("px"), {"i": i, "src": x["src"], "name": x.get("name")}) for i, x in enumerate(c["shots"]) if ok(x)]
        b = None
        if base and ok(base[1]) and base[1].get("sha") not in {x.get("sha") for x in c["shots"]}:
            e = idx[base[1]["sha"]]
            b = (e, e.get("px"), {"src": "/files/" + base[0] + "/" + base[1]["file"], "name": base[1].get("name"), "from": base[2]})
        seen = ta_shot.observe(shots, b, self.rules)
        if seen:
            c["seen"] = seen

    def set_baseline(self, uid, which="shots", idx=0, clear=False) -> dict:
        """把某张截图设为这个用例编号的正常截图（以后失败时拿来对比）；clear 取消人工指定。"""
        with self.lock:
            s = self.stored(uid)
            if not s:
                raise UserError("找不到用例")
            k = str(s["id"])
            if clear:
                self.baselines.pop(k, None)
            else:
                lst = s.get(which) or []
                if not 0 <= int(idx) < len(lst):
                    raise UserError("没有这张截图")
                x = lst[int(idx)]
                self.baselines[k] = {"run": s["run"], "file": x["file"], "sha": x.get("sha"), "name": x.get("name"), "at": now()}
            write_json(self.ws / "baselines.json", self.baselines, 1)
            self._view = None
        return {"ok": True}

    # ------------------------------------------------------------ 导入
    def parse(self, files: list, urls=(), tap_ids=None) -> dict:
        """files：(文件名, 内容[, 所在文件夹或网址])；urls：报告链接，直接去取，报告里引用的截图一起取。"""
        urls = [u.strip() for u in (urls or []) if u and u.strip()]
        tap = dict(self.tap_cfg, logIds=tap_ids) if tap_ids else None
        p = I.parse_many(files, urls, tap)
        if not p["tables"]:
            raise UserError("没有读到任何数据行" + ("：" + p["errors"][0] if p["errors"] else ""))
        tok = hashlib.sha1((str(time.time()) + str(len(files) + len(urls)) + str(tap_ids)).encode()).hexdigest()[:12]
        with self.lock:
            self.parsed = {tok: p}  # 只保留最近一次
        return {"token": tok, "kind": p["kind"], "files": p["files"], "errors": p["errors"], "notes": p.get("notes", []), "images": len(p["images"]),
                "tables": [{"path": (t.get("file", "") + " · " if len(p["files"]) > 1 and t.get("file") else "") + t["path"], "cols": I.columns_of(t["rows"]), "nrows": len(t["rows"])} for t in p["tables"]],
                "map": I.guess_mapping(I.columns_of(p["tables"][0]["rows"]), self.settings.get("mapping"))}

    def _parsed(self, tok, ti):
        p = self.parsed.get(tok)
        if not p:
            raise UserError("解析结果已过期，请重新选择文件")
        if not 0 <= ti < len(p["tables"]):
            raise UserError("没有这个列表")
        return p, p["tables"][ti]

    def preview(self, tok, ti, mapping) -> dict:
        p, t = self._parsed(tok, ti)
        cs = E.to_cases(t["rows"], mapping, self.rules, "preview")
        res = {}
        for c in cs:
            k = c["result"] or "(空)"
            res[k] = res.get(k, 0) + 1
        pv = ([c for c in cs if c["failed"]] + [c for c in cs if not c["failed"]])[:200]
        return {"n": len(cs), "nFail": sum(1 for c in cs if c["failed"]), "resVals": sorted(res.items(), key=lambda x: -x[1])[:10],
                "missing": [f["name"] for f in I.FIELDS if f.get("req") and not mapping.get(f["key"])], "map": mapping,
                "rows": [{"seq": c["seq"], "id": c["id"], "name": c["name"], "result": c["result"], "failed": c["failed"], "first": (c["error"] or c["stack"] or "").split("\n")[0][:200]} for c in pv]}

    def _write_shot(self, rid, uid, data: bytes, ext: str, name: str) -> dict:
        d = self.ws / "runs" / rid / "shots"
        d.mkdir(parents=True, exist_ok=True)
        h = hashlib.sha256(data).hexdigest()
        f = safe_name(uid.split("#", 1)[1] if "#" in uid else uid, 20) + "_" + h[:10] + ext
        (d / f).write_bytes(data)
        return {"name": name, "file": f, "sha": h}

    def _attach(self, rid, uid, cid, field, images, n0=0):
        """截图字段：img#k = 报告内嵌的图片（存成文件）；http 地址和文件路径原样保留。返回 (shots, 剩下的路径)。"""
        shots, keep = [], []
        for tk in [s.strip() for s in str(field or "").split(";") if s.strip()]:
            if tk.startswith("img#"):
                if tk in images:
                    mime, data = images[tk]
                    ext = IMG_EXT.get(mime, ".png")
                    shots.append(self._write_shot(rid, uid, data, ext, safe_name(cid, 30) + "_" + str(n0 + len(shots) + 1) + ext))
            else:
                keep.append(tk)
        return shots, "; ".join(keep)

    def do_import(self, tok, ti, mapping, info) -> dict:
        p, t = self._parsed(tok, ti)
        miss = [f["name"] for f in I.FIELDS if f.get("req") and not mapping.get(f["key"])]
        if miss:
            raise UserError("请先对应：" + "、".join(miss))
        with self.lock:
            self.settings["mapping"] = dict(mapping)
            self.save_settings()
            at = now()
            images = p["images"]
            if info.get("mode") == "rerun":
                res = self._import_rerun(t, mapping, info, images, at)
            else:
                rid = "R" + str(int(time.time() * 1000))
                cases = E.to_cases(t["rows"], mapping, self.rules, rid)
                stored, nshot = [], 0
                for c in cases:
                    s = {k: c[k] for k in RAW if k in c}
                    if c["failed"]:
                        s["shots"], s["screenshot"] = self._attach(rid, c["uid"], c["id"], c["screenshot"], images)
                        nshot += 1 if s["shots"] else 0
                    else:
                        # 通过的用例也保存截图：以后这个用例失败时，拿来和失败截图对比
                        s["shots"], s["screenshot"] = self._attach(rid, c["uid"], c["id"], c["screenshot"], images)
                        if not s["shots"]:
                            s.pop("shots")
                    stored.append(s)
                r = {"id": rid, "name": info.get("name") or (p["files"][0].rsplit(".", 1)[0] if p["files"] else "批次" + str(len(self.runs) + 1)),
                     "plan": info.get("plan", ""), "device": info.get("device", ""), "env": info.get("env", ""),
                     "file": "、".join(p["files"])[:200], "at": at, "total": len(stored), "cases": stored}
                sysv = info.get("system") if info.get("system") in E.SYSTEMS else ""
                r["system"] = sysv or detect_system(r["name"], r["file"], r["plan"], " ".join(_s(c.get("name")) for c in stored[:30]))
                self.runs.append(r)
                self.save_run(r)
                nf = sum(1 for c in stored if c.get("failed"))
                res = {"run": rid, "msg": "已导入 " + str(len(stored)) + " 条，其中失败 " + str(nf) + " 条" + ("，" + str(nshot) + " 条带截图" if nshot else "") + ("（系统：" + r["system"] + "）" if r["system"] else "")}
            self.parsed.pop(tok, None)
        self.ocr_async()
        return res

    def _import_rerun(self, t, mapping, info, images, at):
        r = self.run_of(info.get("rerunOf")) or (self.runs[-1] if self.runs else None)
        if not r:
            raise UserError("还没有可以更新的批次")
        rc = E.to_cases(t["rows"], mapping, self.rules, "rerun")
        for x in rc:
            E.prepare(x, self.rules)
        by_id = {x["id"]: x for x in rc}
        sig0 = {c["uid"]: c.get("sig0") for c in self.analyzed() if c.get("run") == r["id"]}
        hit = npass = same = diff = 0
        note = (info.get("name") or "重跑") + " " + at
        for c in [x for x in r["cases"] if x.get("failed") and not x.get("parent")]:
            x = by_id.get(c["id"])
            if not x:
                continue
            hit += 1
            r2uid = c["uid"] + "#2"
            r["cases"] = [y for y in r["cases"] if y["uid"] != r2uid]
            c["rerun"], c["rerunNote"] = ("fail" if x["failed"] else "pass"), note
            c.pop("rerunReq", None)
            err = (x["error"] or x["stack"] or "")[:4000]
            if not x["failed"] or (x.get("sig0") and x["sig0"] == sig0.get(c["uid"])):
                c["shots2"], path = self._attach(r["id"], c["uid"] + "@r2", c["id"] + "_rerun", x["screenshot"], images)
                c["r2"] = {"start": x["start"] or at, "screenshot": path, "same": None if not x["failed"] else True}
                if x["failed"]:
                    c["r2"]["error"] = err
                    same += 1
                else:
                    npass += 1
                continue
            diff += 1
            c["shots2"] = []
            c["r2"] = {"start": x["start"] or at, "screenshot": "", "error": err, "same": False}
            n = {k: x[k] for k in RAW if k in x}
            n.update(uid=r2uid, run=r["id"], seq=c["seq"], id=c["id"], name=c.get("name") or x["name"], parent=c["uid"], attempt=2,
                     module=x["module"] or c.get("module", ""), device=x["device"] or c.get("device", ""), failed=True)
            n["shots"], n["screenshot"] = self._attach(r["id"], r2uid, c["id"] + "_2", x["screenshot"], images)
            r["cases"].append(n)
        self.save_run(r)
        return {"run": r["id"], "rerun": True, "msg": "已匹配 " + str(hit) + " 条重跑结果：通过 " + str(npass) + " 条（偶发），仍失败且同一问题 " + str(same) + " 条（必现），仍失败但报错不同 " + str(diff) + " 条（要重新分诊）",
                "pass": npass, "same": same, "diff": diff}

    def update_run(self, rid, values: dict) -> dict:
        """改批次信息：名称、系统、环境、测试计划、设备。"""
        with self.lock:
            r = self.run_of(rid)
            if not r:
                raise UserError("找不到批次")
            for k in ("name", "system", "env", "plan", "device"):
                if k in values:
                    v = str(values[k] or "").strip()
                    if k == "system" and v and v not in E.SYSTEMS:
                        raise UserError("系统只能是 " + "、".join(E.SYSTEMS))
                    if k == "name" and not v:
                        raise UserError("批次名称不能为空")
                    r[k] = v
            self.save_run(r)
        return {"ok": True}

    def import_paths(self, paths: list, info: dict, tap_ids=None) -> dict:
        """命令行导入：文件、报告链接（http/https），或存着 cURL 命令的文本文件（接口导入）。自动猜字段对应，猜不出必需字段时报错。"""
        urls = [str(x) for x in paths if re.match(r"https?://", str(x), re.I)]
        curl = lambda x: Path(x).suffix.lower() in (".txt", ".sh", ".cmd", ".bat", "") and Path(x).stat().st_size < 2 ** 20 and re.match(r"^\s*curl(\.exe)?\s", Path(x).read_text(encoding="utf-8-sig", errors="replace"), re.I)
        rest = [x for x in paths if str(x) not in urls]
        urls += [Path(x).read_text(encoding="utf-8-sig", errors="replace") for x in rest if curl(x)]
        files = [(Path(x).name, Path(x).read_bytes(), str(Path(x).resolve().parent)) for x in rest if not curl(x)]
        if not files and not urls and not tap_ids:
            raise UserError("请给出报告文件、链接，或 --tap <logId>")
        p = self.parse(files, urls, tap_ids)
        for n in p["notes"]:
            print("  " + n)
        miss = [f["name"] for f in I.FIELDS if f.get("req") and not p["map"].get(f["key"])]
        if miss:
            raise UserError("认不出这些字段：" + "、".join(miss) + "。请用页面导入，手动对应一次（之后会记住）。可用的列：" + "、".join(p["tables"][0]["cols"][:30]))
        return self.do_import(p["token"], 0, p["map"], info)

    def delete_run(self, rid):
        with self.lock:
            self.runs = [r for r in self.runs if r["id"] != rid]
            shutil.rmtree(self.ws / "runs" / rid, ignore_errors=True)
            self.drafts = [d for d in self.drafts if d.get("run") != rid or d.get("status") == "submitted"]
            self.save_drafts()
            self._view = None

    # ------------------------------------------------------------ 人工记录
    def set_case(self, uids, values: dict, by: str = ""):
        """写人工记录。改分类（override）和确认（review）会记进历史记忆；改分类和规则判断不同时自动存成纠错样本。"""
        values = dict(values)
        bad = [k for k in values if k not in HUMAN]
        if bad:
            raise UserError("不能修改：" + "、".join(bad))
        by = by or self.settings.get("reviewer", "")
        ov = values.get("override")
        if ov:
            if not str(ov.get("reason") or "").strip():
                raise UserError("人工改判必须写原因")
            cat = E.norm_cat(ov.get("cat"))
            if not cat:
                raise UserError("分类不正确")
            values["override"] = dict(ov, cat=cat, by=ov.get("by") or by, at=ov.get("at") or now())
        o = values.get("obs")
        if o and o.get("kind") and o["kind"] not in E.OBS_KINDS:
            raise UserError("截图观察的现象只能是：" + "、".join(E.OBS_KINDS))
        ai = values.get("ai")
        if ai:
            cat = E.norm_cat(ai.get("cat"))
            if not cat or not str(ai.get("reason") or "").strip():
                raise UserError("AI 判断要写分类（" + "、".join(E.CATS) + "）和原因")
            values["ai"] = dict(ai, cat=cat)
        ps = values.get("planSet")
        if ps:
            if ps.get("b") not in ("go", "fix", "no", "other"):
                raise UserError("重跑安排只能是：" + "、".join(E.PLAN[k] for k in ("go", "fix", "no", "other")))
            if ps["b"] == "other" and not str(ps.get("note") or "").strip():
                raise UserError("“其他安排”要写明怎么安排")
            values["planSet"] = dict(ps, by=ps.get("by") or by, at=ps.get("at") or now())
        rv = values.get("review")
        if rv:
            values["review"] = {"by": rv.get("by") or by or "未署名", "at": rv.get("at") or now()}
        before = {u: self.case(u) for u in uids} if (ov or rv) else {}
        with self.lock:
            touched = {}
            for u in uids:
                s = self.stored(u)
                if not s:
                    continue
                for k, v in values.items():
                    if v is None or v == "":
                        s.pop(k, None)
                    else:
                        s[k] = v
                if ov and "review" not in values:
                    s["review"] = {"by": values["override"]["by"] or "未署名", "at": values["override"]["at"]}
                touched[s["run"]] = self.run_of(s["run"])
            for r in touched.values():
                self.save_run(r)
        if before:
            self._remember(before, values)
        return len(uids)

    def _remember(self, before: dict, values: dict):
        """人工确认 / 改判后：写历史记忆；改判和规则判断不同 → 自动加纠错样本（带候选规则）。"""
        ov, rv = values.get("override"), values.get("review")
        changed = False
        added = []
        for u, c0 in before.items():
            if not c0 or not c0.get("failed"):
                continue
            cat = ov["cat"] if ov else c0["final"]
            who = (ov or rv or {}).get("by", "")
            k = E.hist_key(c0)
            if c0.get("sig") and (ov or rv):
                self.history[k] = {"cat": cat, "by": who, "at": now()[:16], "case": str(c0["id"]), "run": (self.run_of(c0["run"]) or {}).get("name", "")}
                changed = True
            if ov and cat != c0["auto"]["cat"] and not any((x.get("from") or {}).get("uid") == u for x in self.corr["items"]):
                added.append((u, cat, ov.get("reason") or "", who))
        if changed:
            write_json(self.ws / "history.json", self.history, 1)
            self._view = None
        for u, cat, reason, who in added[:20]:
            try:
                self.add_correction(u, cat, False, reason, who, auto=True)
            except UserError:
                pass

    def forget(self, key) -> dict:
        with self.lock:
            self.history.pop(key, None)
            write_json(self.ws / "history.json", self.history, 1)
            self._view = None
        return {"ok": True}

    def add_shots(self, uid, items: list[dict], which="shots"):
        """items: [{name, data(base64 或 data: 地址)}]"""
        with self.lock:
            s = self.stored(uid)
            if not s:
                raise UserError("找不到用例")
            lst = s.setdefault(which, [])
            for it in items:
                d = it.get("data") or ""
                m = re.match(r"^data:(image/[\w.+-]+);base64,", d)
                mime = m.group(1) if m else "image/png"
                raw = base64.b64decode(d[m.end():] if m else d)
                ext = IMG_EXT.get(mime, ".png")
                name = it.get("name") or safe_name(s["id"], 30) + "_" + str(len(lst) + 1) + ext
                lst.append(self._write_shot(s["run"], uid, raw, ext, name))
            self.save_run(self.run_of(s["run"]))
        self.ocr_async()
        return len(items)

    def del_shots(self, uid, idx=None, which="shots"):
        with self.lock:
            s = self.stored(uid)
            if not s:
                return
            lst = s.get(which) or []
            gone = lst if idx is None else [lst[idx]] if 0 <= idx < len(lst) else []
            s[which] = [x for x in lst if x not in gone]
            used = {x["file"] for c in self.run_of(s["run"])["cases"] for k in ("shots", "shots2") for x in c.get(k) or []}
            for x in gone:
                if x["file"] not in used:
                    (self.ws / "runs" / s["run"] / "shots" / x["file"]).unlink(missing_ok=True)
            self.save_run(self.run_of(s["run"]))

    def match_shots(self, rid, items: list[dict]) -> dict:
        """按截图文件名匹配用例：报告里写的截图文件名，或文件名（含文件夹名）里有用例编号。"""
        r = self.run_of(rid)
        if not r:
            raise UserError("找不到批次")
        cs = sorted([c for c in r["cases"] if c.get("failed") and not c.get("parent")], key=lambda c: -len(str(c["id"])))
        matched, un = 0, []
        for it in items:
            path = str(it.get("name") or "")
            base = path.replace("\\", "/").split("/")[-1].lower()
            c = next((c for c in cs if base in [x.strip().replace("\\", "/").split("/")[-1].lower() for x in str(c.get("screenshot") or "").split(";")]), None) \
                or next((c for c in cs if c["id"] and str(c["id"]).lower() in path.lower()), None)
            if not c:
                un.append(base)
                continue
            self.add_shots(c["uid"], [{"name": base, "data": it["data"]}])
            matched += 1
        return {"matched": matched, "unmatched": un}

    # ------------------------------------------------------------ 截图文字识别（后台）
    def ocr_files(self):
        return [self.ws / "runs" / r["id"] / "shots" / x["file"] for r in self.runs for c in r["cases"]
                for k in ("shots", "shots2") for x in c.get(k) or [] if ta_ocr.stale(self.ocr_idx, x.get("sha"))]

    def ocr_async(self):
        if not self.auto_ocr:
            return
        ok, why = ta_ocr.available()
        if not ok:
            self.ocr_state.update(msg=why)
            return
        with self.lock:
            if self.ocr_state["running"] or not self.ocr_files():
                return
            self.ocr_state.update(running=True, msg="正在识别截图文字…", at=now())

        def work():
            try:
                while True:
                    fs = [f for f in self.ocr_files() if f.exists()]
                    if not fs:
                        break
                    res = ta_ocr.run(fs, self.ws / "ocr.json", log=lambda m: self.ocr_state.update(msg=m))
                    with self.lock:
                        self.ocr_idx = ta_ocr.load_index(self.ws / "ocr.json")
                        self._view = None
                        self.ocr_state.update(msg=res["msg"], at=now())
                    if not res["ok"] or not res["new"]:
                        break
            finally:
                self.ocr_state["running"] = False
        threading.Thread(target=work, daemon=True).start()

    def ocr_sync(self) -> str:
        fs = [f for f in self.ocr_files() if f.exists()]
        if not fs:
            return "没有需要识别的截图"
        res = ta_ocr.run(fs, self.ws / "ocr.json")
        self.ocr_idx = ta_ocr.load_index(self.ws / "ocr.json")
        self._view = None
        return res["msg"]

    def import_ocr_doc(self, doc: dict) -> int:
        """导入手动生成的 .ocr.json（自动识别失败时的备用办法）。"""
        with self.lock:
            idx = ta_ocr.load_index(self.ws / "ocr.json")
            n = ta_ocr.merge_result(idx, doc)
            ta_ocr.save_index(self.ws / "ocr.json", idx)
            self.ocr_idx = idx
            self._view = None
            return n

    # ------------------------------------------------------------ 规则、自定义规则、修改记录
    def _write_rules(self, rules=None, custom=None, entry=None, lexicon=None, removed=None, requests=None):
        data = read_json(self.rules_file, {}) if self.rules_file.exists() else {}
        doc = {"tool": "ta-rules", "_说明": data.get("_说明") or "团队共用的判断规则。在测试分析助手“配置”里修改会自动保存到这里；直接改文件后运行 python scripts/ta.py check。恢复默认用 rules.default.json。",
               "v": 3, "rules": rules if rules is not None else self.rules, "custom": custom if custom is not None else self.custom,
               "lexicon": lexicon if lexicon is not None else self.doc["teamLexicon"], "removed": removed if removed is not None else self.doc.get("removed") or {},
               "changelog": (self.doc["changelog"] + [entry]) if entry else self.doc["changelog"],
               "requests": requests if requests is not None else self.doc.get("requests") or []}
        write_json(self.rules_file, doc, 2)
        self.load_rules()
        self._view = None

    def save_lexicon(self, items: list, by: str, note: str) -> dict:
        """保存团队的提示词库（默认词库在 rules.default.json；团队里同一条原文的词条会盖过默认的，"off": true 表示停用）。"""
        items = [dict(x, cat=E.norm_cat(x.get("cat")) or x.get("cat")) for x in items or []]
        errs = E.validate_lexicon(items)
        if errs:
            raise UserError("；".join(errs[:5]))
        with self.lock:
            old = {str(x.get("text")).lower(): x for x in self.doc["teamLexicon"]}
            new = {str(x.get("text")).lower(): x for x in items}
            what = [("新增 " if k not in old else "修改 ") + str(new[k].get("id") or "") + "“" + str(new[k]["text"])[:30] + "”" for k in new if old.get(k) != new[k]] + \
                   ["删除“" + str(old[k]["text"])[:30] + "”" for k in old if k not in new]
            if not what:
                return {"changed": 0, "corrections": self.test_corrections(), "msg": "没有变化"}
            for x in items:
                if old.get(str(x.get("text")).lower()) != x:
                    x["by"], x["at"] = x.get("by") or by or "", now()[:16]
            before = self._finals()
            self._write_rules(lexicon=items, entry={"at": now()[:16], "by": by or "", "what": "提示词库：" + "；".join(what[:6]), "note": note or ""})
            return self._after_change(before)

    def _finals(self):
        return {c["uid"]: c["final"] for c in self.analyzed() if c.get("failed")}

    def _after_change(self, before):
        after = self._finals()
        changed = [u for u in after if before.get(u) != after[u]]
        return {"changed": len(changed), "corrections": self.test_corrections()}

    def save_rules(self, rules: dict, by: str, note: str) -> dict:
        base = E.default_rules()
        bad = [k for k in rules if k not in base]
        if bad:
            raise UserError("不认识的规则项：" + "、".join(bad))
        for k, v in rules.items():
            if isinstance(base[k], (int, float)):
                if not isinstance(v, (int, float)) or v < 0:
                    raise UserError(k + " 要填非负数字")
            elif not isinstance(v, list) or not all(isinstance(x, str) and x.strip() for x in v):
                raise UserError(k + " 要填文字清单")
            else:
                for x in v:
                    if x.startswith("re:"):
                        try:
                            re.compile(x[3:])
                        except re.error as e:
                            raise UserError(k + " 里的模糊匹配写法有误“" + x + "”（" + str(e) + "）")
        with self.lock:
            old = self.rules
            new = {**old, **rules}
            what = []
            for k in new:
                a, b = old.get(k), new[k]
                if a == b:
                    continue
                if isinstance(b, list):
                    add, rem = [x for x in b if x not in (a or [])], [x for x in (a or []) if x not in b]
                    what.append(k + "（" + ("+" + "、".join(add[:3]) + ("…" if len(add) > 3 else "") if add else "") + (" −" + "、".join(rem[:3]) + ("…" if len(rem) > 3 else "") if rem else "") + "）")
                else:
                    what.append(k + "：" + str(a) + " → " + str(b))
            if not what:
                return {"changed": 0, "corrections": self.test_corrections(), "msg": "规则没有变化"}
            before = self._finals()
            # 默认清单里有、团队删掉的关键字记下来，升级时不再自动加回
            removed = dict(self.doc.get("removed") or {})
            for k, b in base.items():
                if isinstance(b, list) and isinstance(new.get(k), list):
                    gone = sorted(set(b) - set(new[k]))
                    if gone:
                        removed[k] = gone
                    else:
                        removed.pop(k, None)
            self._write_rules(rules=new, removed=removed, entry={"at": now()[:16], "by": by or "", "what": "修改判断规则：" + "；".join(what), "note": note or ""})
            return self._after_change(before)

    def reset_rules(self, by, note) -> dict:
        with self.lock:
            before = self._finals()
            self._write_rules(rules=E.default_rules(), removed={}, entry={"at": now()[:16], "by": by or "", "what": "判断规则恢复默认（提示词库、自定义规则保留）", "note": note or ""})
            return self._after_change(before)

    def import_rules(self, text: str, by: str) -> dict:
        try:
            d = json.loads(text.lstrip("﻿"))
        except ValueError:
            raise UserError("不是 JSON 文件")
        if not isinstance(d, dict) or d.get("tool") != "ta-rules":
            raise UserError("不是测试分析助手的规则文件（rules.json）")
        errs = E.validate_custom(d.get("custom") or []) + E.validate_lexicon(d.get("lexicon") or [])
        if errs:
            raise UserError("规则文件有问题：" + errs[0])
        with self.lock:
            before = self._finals()
            rules = {**E.default_rules(), **(d.get("rules") or {})}
            self._write_rules(rules=rules, custom=d.get("custom") or [], lexicon=d.get("lexicon") or [], removed=d.get("removed") or {},
                              entry={"at": now()[:16], "by": by or "", "what": "导入规则文件（" + str(len(d.get("custom") or [])) + " 条自定义规则，" + str(len(d.get("lexicon") or [])) + " 条提示词）", "note": ""})
            return self._after_change(before)

    def save_custom(self, items: list, by: str, note: str) -> dict:
        errs = E.validate_custom(items)
        if errs:
            raise UserError("；".join(errs[:5]))
        with self.lock:
            old = {u["id"]: u for u in self.custom}
            new = {u["id"]: u for u in items}
            what = [("新增 " if k not in old else "修改 ") + k + "“" + str(new[k].get("name") or "") + "”" for k in new if old.get(k) != new[k]] + \
                   ["删除 " + k + "“" + str(old[k].get("name") or "") + "”" for k in old if k not in new]
            if [u["id"] for u in items] != [u["id"] for u in self.custom] and not what:
                what = ["调整顺序"]
            if not what:
                return {"changed": 0, "corrections": self.test_corrections(), "msg": "没有变化"}
            for u in items:
                if old.get(u["id"]) != u:
                    u["by"], u["at"] = u.get("by") or by or "", now()[:16]
            before = self._finals()
            self._write_rules(custom=items, entry={"at": now()[:16], "by": by or "", "what": "自定义规则：" + "；".join(what), "note": note or ""})
            return self._after_change(before)

    def custom_test(self, item: dict) -> dict:
        """试一下一条自定义规则（不保存）：全部失败用例里会命中哪些。"""
        errs = E.validate_custom([dict(item, id=item.get("id") or "U0")])
        if errs:
            raise UserError(errs[0])
        u = dict(item, enabled=True)
        hits = []
        for c in self.analyzed():
            if not c.get("failed"):
                continue
            m = E.custom_match(c, [u], False) or (E.custom_match(c, [u], True) if c.get("ocrText") and not (c.get("obs") or {}).get("text") else None)
            if m:
                hits.append({"uid": c["uid"], "id": c["id"], "name": c.get("name"), "now": c["final"], "hits": m[1][:3]})
        return {"n": len(hits), "cases": hits[:100]}

    # ------------------------------------------------------------ 新增依据（页面上写一句话描述）
    # 能读出“原文 + 分类”的，马上变成一条提示词库词条（不用 AI）；读不出的记成“待转换”，
    # AI 下次分析时用 ta.py basis 取出来，转成提示词库词条或自定义规则后 ta.py basis apply 写回。
    def _lex_hits(self, item) -> list:
        """当前失败用例里，日志、弹窗、截图文字含这条原文的（系统不同的跳过）。"""
        out = []
        for c in self.analyzed():
            if not c.get("failed") or c.get("parent"):
                continue
            if item.get("system") and c.get("system") and c["system"] != item["system"]:
                continue
            t = "\n".join(_s(x) for x in (c.get("error"), c.get("stack"), c.get("pageText"), (c.get("obs") or {}).get("text"), c.get("ocrText")) if x)
            if t and E.find_any(t, [item["text"]]):
                out.append({"uid": c["uid"], "id": c["id"], "seq": c.get("seq"), "now": c["final"]})
        return out

    def _new_id(self, prefix, items) -> str:
        ids = [int(str(x.get("id"))[1:]) for x in items if re.fullmatch(prefix + r"\d+", str(x.get("id")))]
        return prefix + str(max(ids, default=0) + 1)

    def basis_parse(self, text) -> dict:
        r = E.parse_basis(text)
        if r["item"]:
            errs = E.validate_lexicon([r["item"]])
            if errs:
                r["ok"], r["item"] = False, None
                r["missing"].append(errs[0].split("：", 1)[-1])
            else:
                hits = self._lex_hits(r["item"])
                r["hits"], r["cases"] = len(hits), hits[:20]
        return r

    def basis_add(self, text, by) -> dict:
        text = re.sub(r"\s+", " ", str(text or "")).strip()
        if len(text) < 8:
            raise UserError("请写一句完整的描述，例如：LAS 弹窗提示 “Policy is being edited by batch” 时，判为测试数据问题")
        r = self.basis_parse(text)
        reqs = list(self.doc.get("requests") or [])
        bid = self._new_id("B", reqs)
        req = {"id": bid, "text": text, "by": by or "", "at": now()[:16]}
        if r["ok"]:
            team = list(self.doc["teamLexicon"])
            key = r["item"]["text"].lower()
            old = next((x for x in team if str(x.get("text")).lower() == key), None)
            lid = (old or {}).get("id") or self._new_id("L", self.lexicon + team)
            item = dict(r["item"], id=lid, by=by or "", at=now()[:16], basis=bid)
            req.update(status="done", kind="lexicon", result=lid, how="自动识别")
            with self.lock:
                self._write_rules(requests=reqs + [req])
                out = self.save_lexicon([x for x in team if str(x.get("text")).lower() != key] + [item], by, "新增依据 " + bid + "：" + text)
            cn = E.CATS[item["cat"]]["name"]
            out["msg"] = ("已生效：出现“" + item["text"][:40] + "” → " + cn + "（" + ("直接确认" if item["level"] == "confirm" else "建议，要人确认") + "）" +
                          ("，只对 " + item["system"] if item.get("system") else "") + "；当前有 " + str(out.get("changed", 0)) + " 条用例分类变了")
            return dict(out, basis=req, parsed=r)
        req.update(status="pending", missing=r["missing"])
        with self.lock:
            self._write_rules(requests=reqs + [req], entry={"at": now()[:16], "by": by or "", "what": "新增依据 " + bid + "（待转换）：“" + text[:60] + "”", "note": "缺：" + "；".join(r["missing"])})
        return {"changed": 0, "corrections": self.test_corrections(), "basis": req, "parsed": r,
                "msg": "已记下，暂时不生效：" + "、".join(r["missing"]) + "没认出来。下次 AI 分析时会把它转成规则；也可以改写描述后重新添加"}

    def basis_apply(self, items: list, by: str = "AI") -> dict:
        """AI 把“待转换”的描述转成规则后写回：[{"id": "B2", "lexicon": {...}} | {"id": "B2", "custom": {...}} | {"id": "B2", "reject": "为什么转不了"}]。"""
        reqs = copy.deepcopy(self.doc.get("requests") or [])
        by_id = {x["id"]: x for x in reqs}
        team, custom = list(self.doc["teamLexicon"]), copy.deepcopy(self.custom)
        done, errs = [], []
        for it in items or []:
            q = by_id.get(it.get("id"))
            if not q:
                errs.append("没有新增依据 " + str(it.get("id")))
                continue
            if it.get("lexicon"):
                x = dict(it["lexicon"], cat=E.norm_cat(it["lexicon"].get("cat")) or it["lexicon"].get("cat"))
                x.setdefault("level", "confirm")
                if E.human_only(x.get("cat")):
                    x["level"] = "suggest"
                e = E.validate_lexicon([x])
                if e:
                    errs.append(q["id"] + "：" + e[0])
                    continue
                key = x["text"].lower()
                lid = next((y.get("id") for y in team if str(y.get("text")).lower() == key), None) or self._new_id("L", self.lexicon + team)
                team = [y for y in team if str(y.get("text")).lower() != key] + [dict(x, id=lid, by=by, at=now()[:16], basis=q["id"], desc=q["text"])]
                q.update(status="done", kind="lexicon", result=lid, how=by + " 转换", doneAt=now()[:16])
            elif it.get("custom"):
                u = dict(it["custom"], id=self._new_id("U", custom), enabled=True, basis=q["id"], note=it["custom"].get("note") or q["text"])
                e = E.validate_custom([u])
                if e:
                    errs.append(q["id"] + "：" + e[0])
                    continue
                custom.append(u)
                q.update(status="done", kind="custom", result=u["id"], how=by + " 转换", doneAt=now()[:16])
            elif it.get("reject"):
                q.update(status="rejected", note=str(it["reject"]), doneAt=now()[:16])
            else:
                errs.append(q["id"] + "：要写 lexicon、custom 或 reject")
                continue
            done.append(q["id"])
        if not done:
            return {"changed": 0, "corrections": self.test_corrections(), "done": [], "errors": errs, "msg": "没有写入：" + "；".join(errs[:3])}
        with self.lock:
            self._write_rules(requests=reqs)
            out = self.save_lexicon(team, by, "新增依据转换：" + "、".join(done))
            if custom != self.custom:
                out = self.save_custom(custom, by, "新增依据转换：" + "、".join(done))
        return dict(out, done=done, errors=errs)

    def _basis_target(self, bid):
        q = next((x for x in self.doc.get("requests") or [] if x.get("id") == bid), None)
        if not q:
            raise UserError("没有新增依据 " + str(bid))
        return q

    def basis_toggle(self, bid, by) -> dict:
        """停用 / 启用新增依据生成的那条规则。"""
        q = self._basis_target(bid)
        if q.get("status") != "done":
            raise UserError("这条还没有生效，不用停用")
        if q.get("kind") == "custom":
            items = copy.deepcopy(self.custom)
            u = next((x for x in items if x.get("id") == q["result"]), None)
            if not u:
                raise UserError("规则 " + q["result"] + " 已经不在了")
            u["enabled"] = u.get("enabled") is False
            return self.save_custom(items, by, ("启用" if u["enabled"] else "停用") + "新增依据 " + bid)
        team = copy.deepcopy(self.doc["teamLexicon"])
        x = next((y for y in team if y.get("id") == q["result"] or y.get("basis") == bid), None)
        if not x:
            raise UserError("词条 " + q["result"] + " 已经不在了")
        if x.get("off"):
            x.pop("off")
        else:
            x["off"] = True
        return self.save_lexicon(team, by, ("停用" if x.get("off") else "启用") + "新增依据 " + bid)

    def basis_delete(self, bid, by) -> dict:
        """删除一条新增依据；已经生效的，连同它生成的规则一起删掉。"""
        q = self._basis_target(bid)
        reqs = [x for x in self.doc.get("requests") or [] if x.get("id") != bid]
        with self.lock:
            self._write_rules(requests=reqs, entry=None if q.get("status") == "done" else {"at": now()[:16], "by": by or "", "what": "删除新增依据 " + bid + "：“" + q["text"][:40] + "”", "note": ""})
            if q.get("status") == "done" and q.get("kind") == "custom":
                return self.save_custom([u for u in self.custom if u.get("id") != q["result"]], by, "删除新增依据 " + bid)
            if q.get("status") == "done":
                return self.save_lexicon([y for y in self.doc["teamLexicon"] if y.get("id") != q["result"] and y.get("basis") != bid], by, "删除新增依据 " + bid)
        return {"changed": 0, "corrections": self.test_corrections(), "msg": "已删除"}

    # ------------------------------------------------------------ 纠错样本
    def save_corr(self):
        write_json(self.corr_file, self.corr, 1)

    def add_correction(self, uid, category, keep_rule, reason, by, auto=False) -> dict:
        category = E.norm_cat(category)
        if not category:
            raise UserError("分类不正确")
        if not str(reason or "").strip():
            raise UserError("请写明为什么应该是这个分类")
        c = self.case(uid)
        if not c or not c.get("failed"):
            raise UserError("找不到失败用例")
        with self.lock:
            ids = [int(x["id"][1:]) for x in self.corr["items"] if re.fullmatch(r"C\d+", str(x.get("id")))]
            sid = "C%03d" % (max(ids, default=0) + 1)
            run = self.run_of(c["run"]) or {}
            exp = {"category": category}
            if keep_rule:
                exp["rule"] = c["auto"]["rule"]
            item = {"id": sid, "expect": exp, "reason": reason.strip(), "by": by or "", "at": now()[:16], "auto": bool(auto),
                    "from": {"run": run.get("name", ""), "case_id": c["id"], "uid": uid, "was": {"category": c["auto"]["cat"], "rule": c["auto"]["rule"]}},
                    "case": E.sample_of(c)}
            sg = E.suggest_rule(c, category)
            if sg:
                item["suggest"] = sg
            self.corr["items"].append(item)
            self.save_corr()
            return {"id": sid, "test": next(t for t in self.test_corrections() if t["id"] == sid), "suggest": sg}

    def adopt_correction(self, sid, by) -> dict:
        """采纳纠错样本里的候选规则：加进提示词库或自定义规则，然后重新检查全部纠错样本。"""
        it = next((x for x in self.corr["items"] if x.get("id") == sid), None)
        if not it or not it.get("suggest"):
            raise UserError("这个样本没有候选规则")
        sg = it["suggest"]
        note = "采纳纠错样本 " + sid + "：" + str(it.get("reason") or "")
        if sg["type"] == "lexicon":
            team = list(self.doc["teamLexicon"])
            ids = [int(str(x.get("id"))[1:]) for x in self.lexicon + team if re.fullmatch(r"L\d+", str(x.get("id")))]
            item = dict(sg["item"], id="L%d" % (max(ids, default=0) + 1), by=by or "", at=now()[:16])
            out = self.save_lexicon(team + [item], by, note)
        else:
            items = copy.deepcopy(self.custom)
            ids = [int(str(u.get("id"))[1:]) for u in items if re.fullmatch(r"U\d+", str(u.get("id")))]
            item = dict(sg["item"], id="U%d" % (max(ids, default=0) + 1), enabled=True)
            out = self.save_custom(items + [item], by, note)
        with self.lock:
            it["adopted"] = now()[:16]
            self.save_corr()
        return dict(out, adopted=item.get("id"))

    def del_correction(self, sid):
        with self.lock:
            self.corr["items"] = [x for x in self.corr["items"] if x.get("id") != sid]
            self.save_corr()

    def test_corrections(self, rules=None, custom=None, lex=None):
        return E.test_corrections(self.corr["items"], rules or self.rules, self.custom if custom is None else custom, self.lexicon if lex is None else lex)

    # ------------------------------------------------------------ TAP 接口（只在本机文件里，不发给页面、不进分析报告）
    @property
    def tap_cfg(self) -> dict:
        """config/tap.json：{"url": "https://tap.xxx", "tokenHeader": "Authorization"}；也可以用环境变量 TA_TAP_URL。登录凭证只放环境变量 TA_TAP_TOKEN。"""
        d = read_json(self.tap_file, {}) if self.tap_file.exists() else {}
        d = d if isinstance(d, dict) else {}
        return {"url": str(d.get("url") or os.environ.get("TA_TAP_URL") or "").strip(), "tokenHeader": str(d.get("tokenHeader") or "Authorization").strip()}

    # ------------------------------------------------------------ Jira 草稿
    @property
    def jira_cfg(self):
        return J.load_cfg(self.jira_file)

    def _case_of(self, uid):
        return self.case(uid)

    def draft(self, did):
        d = next((x for x in self.drafts if x["id"] == did), None)
        if not d:
            raise UserError("找不到草稿")
        return d

    def draft_view(self, d) -> dict:
        c = self.case(d["uids"][0])
        return dict(d, val=J.validate(d, c, self.drafts, self._case_of), wiki=J.wiki(d, self.jira_cfg), labelsAll=J.labels_of(d))

    def jira_new(self, uids) -> list[str]:
        cfg = self.jira_cfg
        with self.lock:
            used = {u for d in self.drafts if d["status"] != "discarded" for u in d["uids"]}
            out = []
            for u in uids:
                c = self.case(u)
                if not c or not c.get("failed") or u in used or c.get("rerun") == "pass":
                    continue
                d = J.new_draft(c, self.run_of(c["run"]) or {}, cfg, self._case_of)
                self.drafts.append(d)
                out.append(d["id"])
            self.save_drafts()
            return out

    def jira_update(self, did, act: str, data: dict) -> dict:
        """act: fields（改字段）/ mode / ack / refresh / approve / unapprove / discard / key / ai"""
        cfg = self.jira_cfg
        with self.lock:
            d = self.draft(did)
            if d["status"] == "submitted" and act not in ("key",):
                raise UserError("已提交的单不能再修改")
            hist = lambda m: d["history"].append(now() + " " + m)

            def touched(m=None):
                if d["status"] == "approved":
                    d["status"] = "draft"
                    hist("审核后又修改，需重新审核")
                if m:
                    hist(m)
            if act == "fields":
                for k, v in (data.get("f") or {}).items():
                    if k in J.FIELD_NAMES and d["f"].get(k) != v:
                        d["f"][k], d["src"][k] = v, data.get("src") or "人工"
                touched("填入 AI 结果" if data.get("src") == "AI" else None)
            elif act == "mode":
                d["mode"] = data.get("mode") if data.get("mode") in ("create", "comment") else "create"
                d["target"] = str(data.get("target") or "").strip().upper()
                touched()
            elif act == "ack":
                d["ack"] = bool(data.get("ack"))
            elif act == "refresh":
                c = self.case(d["uids"][0])
                if c:
                    d["cat"], d["sig"] = c["final"], c.get("sig")
                    J.apply_script(d, c, self.run_of(c["run"]) or {}, cfg, self._case_of)
                touched("按最新分诊刷新")
            elif act == "mask":
                for k in d["f"]:
                    m = J.mask(d["f"][k])
                    if m != d["f"][k]:
                        d["f"][k], d["src"][k] = m, "人工"
                touched("一键脱敏")
            elif act == "approve":
                v = J.validate(d, self.case(d["uids"][0]), self.drafts, self._case_of)
                if not v["ok"]:
                    raise UserError("还有必须修改的问题：" + (v["errs"] or ["请先在失败分诊确认这条用例"])[0])
                d.update(status="approved", reviewedAt=now())
                hist("审核通过")
            elif act == "unapprove":
                d["status"] = "draft"
                hist("撤回审核")
            elif act == "discard":
                d["status"] = "draft" if d["status"] == "discarded" else "discarded"
                hist("放弃" if d["status"] == "discarded" else "恢复")
            elif act == "key":
                k = str(data.get("key") or "").strip().upper()
                if not re.fullmatch(r"[A-Z][A-Z0-9]+-\d+", k):
                    raise UserError("单号格式不对，例如 ROTQA-5339")
                d.update(issueKey=k, status="submitted", submittedAt=now())
                hist("回填单号 " + k)
                self.log_jira("手动回填", 1, k)
            else:
                raise UserError("不支持的操作")
            self.save_drafts()
            return self.draft_view(d)

    def ai_prompt(self, did) -> str:
        d = self.draft(did)
        c = self.case(d["uids"][0])
        ev = "\n".join(e["id"] + " " + e["label"] + "：" + (e["text"][:1200] + "…（已截断）" if len(e["text"]) > 1200 else e["text"]) for e in c["auto"]["ev"] if e["kind"] != "shot") if c else ""
        return ("请把下面这张 Jira 单的描述润色成简洁、自然的英文，像测试同事写给开发的留言。要求：\n"
                "1. 第一段一两句话说清楚：哪个功能、出现什么问题、在做什么操作时出现，最后请对方帮忙看；\n"
                "2. 保留 *1st run* / *2nd run* 两段和其中的截图标记（!文件名|thumbnail!），不要改动报错原文；\n"
                "3. 只能使用给出的信息，不要编造步骤、数据或原因；\n4. 标题原因用英文短语，不超过 12 个单词；\n"
                "5. 严格按格式输出，每个【】标记单独一行：\n【Title cause】\n【Description】\n\n"
                "========== 当前草稿 ==========\nTitle: " + d["f"]["summary"] + "\nDescription:\n" + d["f"]["desc"] +
                "\n\n========== 用例证据 ==========\n" + ("Case " + str(c["id"]) + " " + str(c.get("name") or "") + "\n" + ev if c else ""))

    def ai_fill(self, did, text: str) -> dict:
        d = self.draft(did)
        parts, cur = {}, None
        for l in text.split("\n"):
            m = re.match(r"^\s*【(.+?)】\s*(.*)$", l)
            if m:
                cur = m.group(1).strip()
                parts[cur] = [m.group(2)] if m.group(2) else []
            elif cur:
                parts[cur].append(l)
        get = lambda k: "\n".join(parts.get(k) or []).strip()
        f = {}
        cause = get("Title cause")
        if cause:
            s = d["f"]["summary"]
            at = s.rfind(" due to ")
            f["summary"] = s[:at + 8] + cause if at > 0 else s + " - " + cause
        if get("Description"):
            f["desc"] = get("Description")
        if not f:
            raise UserError("没有识别到【】标记，请确认 AI 按格式输出")
        return self.jira_update(did, "fields", {"f": f, "src": "AI"})

    def log_jira(self, how, n, result):
        self.jira_log.append({"at": now(), "how": how, "n": n, "result": result, "by": self.settings.get("reviewer", "")})
        write_json(self.ws / "jira_log.json", self.jira_log)

    def jira_payloads(self, ids) -> list[dict]:
        cfg = self.jira_cfg
        out = []
        for i in ids:
            d = self.draft(i)
            if d["status"] != "approved":
                raise UserError("只有审核通过的单才能导出或提交")
            cs = [c for c in (self.case(u) for u in d["uids"]) if c]
            out.append(J.payload(d, cfg, cs, self.run_of(d["run"]) or {}))
        return out

    def jira_csv(self, ids) -> str:
        ds = [self.draft(i) for i in ids]
        if any(d["status"] != "approved" for d in ds):
            raise UserError("只有审核通过的单才能导出")
        lst = [d for d in ds if d["mode"] == "create"]
        self.log_jira("导出 CSV", len(lst), "已导出，待在 Jira 导入")
        return J.jira_csv(lst, self.jira_cfg)

    def jira_submit(self, ids, dry_run=True) -> list[dict]:
        cfg = self.jira_cfg
        items = self.jira_payloads(ids)
        file_of = lambda f: next((self.ws / "runs" / r["id"] / "shots" / f for r in self.runs if (self.ws / "runs" / r["id"] / "shots" / f).exists()), None)
        try:
            res = J.submit(items, cfg, dry_run, file_of)
        except RuntimeError as e:
            raise UserError(str(e))
        with self.lock:
            if dry_run:
                self.log_jira("预检", len(items), str(sum(1 for r in res if r.get("error"))) + " 个问题")
            else:
                for r in res:
                    if r.get("key"):
                        d = self.draft(r["draftId"])
                        d.update(issueKey=r["key"], status="submitted", submittedAt=now())
                        d["history"].append(now() + " 提交成功 " + r["key"] + ("，附件失败 " + str(r["attachmentsFailed"]) + " 个" if r.get("attachmentsFailed") else ""))
                self.save_drafts()
                self.log_jira("提交到 Jira", len(items), str(sum(1 for r in res if r.get("key"))) + " 张成功")
        return res

    # ------------------------------------------------------------ 重跑
    def rerun_send(self, rid, uids) -> dict:
        r = self.run_of(rid)
        cs = [c for c in (self.stored(u) for u in uids) if c]
        ids = [c["id"] for c in cs]
        url = self.jira_cfg.get("rerunUrl")
        if not url:
            self.set_case(uids, {"rerunReq": now()})
            return {"copied": True, "ids": ids, "msg": "没有配置重跑接口，已复制 " + str(len(ids)) + " 个用例编号，请到平台粘贴重跑"}
        try:
            msg = J.send_rerun(url, (r or {}).get("name", ""), ids)
        except RuntimeError as e:
            raise UserError(str(e))
        self.set_case(uids, {"rerunReq": now()})
        return {"copied": False, "ids": ids, "msg": "已发起重跑 " + str(len(ids)) + " 个（" + msg + "）。重跑完成后导入结果，选“重跑结果”"}

    # ------------------------------------------------------------ 给页面和命令行的数据
    def cases_view(self) -> list[dict]:
        """页面用的用例列表。完整日志和证据不放这里（太大，拖慢打开），点开证据时再取（case_detail）。"""
        out = []
        for c in self.analyzed():
            v = {k: c.get(k) for k in ("uid", "run", "seq", "id", "name", "result", "failed", "module", "device", "start", "parent", "attempt", "system")}
            if c.get("failed"):
                v.update({k: c.get(k) for k in HUMAN + ("screenshot", "exception", "sig", "level", "short", "reviewed", "queue", "grp", "tags", "persistN", "knownKey", "histUsed")})
                v["error1"] = (c.get("error") or c.get("stack") or "").split("\n")[0][:300]
                v["shots"] = [{"name": s["name"], "src": s["src"]} for s in c["shots"]]
                v["shots2"] = [{"name": s["name"], "src": s["src"]} for s in c["shots2"]]
                a = c["auto"]
                v["auto"] = {k: a.get(k) for k in ("cat", "status", "rule", "why", "need", "hits", "flags", "brief", "checkKind", "reason", "phase", "ocr", "custom", "screen", "src", "cliff", "lex")}
                v["final"], v["plan"], v["ruleName"], v["aiUsed"] = c["final"], c["plan"], E.rule_name(c), c.get("aiUsed")
                v["auto"]["seen"] = a.get("seen")
                v["hasOcr"] = bool(c.get("ocrText"))
                if c.get("seen"):
                    v["seen"] = {k: x for k, x in c["seen"].items() if k not in ("fp", "base")}
                v["shotGroup"] = c.get("shotGroup")
                v["baseline"] = (self.baselines.get(str(c["id"])) or {}).get("at")
            out.append(v)
        return out

    def case_detail(self, uid) -> dict:
        """证据抽屉：完整日志、全部证据、截图识别结果。"""
        c = self.case(uid)
        if not c:
            raise UserError("找不到用例")
        if not c.get("failed"):
            return {"uid": uid, "log": "\n".join(x for x in [c.get("error"), c.get("stack")] if x)}
        a = c["auto"]
        return {"uid": uid, "log": "\n".join(x for x in [c.get("error"), c.get("stack")] if x), "hits": a["hits"] + ([c["exception"]] if c.get("exception") else []),
                "ev": [{k: e.get(k) for k in ("id", "kind", "label", "text", "src")} for e in a["ev"] if e["kind"] != "shot"],
                "ocrText": c.get("ocrText") or "", "seen": {k: x for k, x in (c.get("seen") or {}).items() if k != "fp"} or None,
                "histRuns": c.get("histRuns") or [], "histKey": E.hist_key(c) if c.get("histUsed") else ""}

    def _insights(self, cases):
        by = {}
        for c in cases:
            by.setdefault(c["run"], []).append(c)
        out, last = {}, {}
        for r in self.runs:
            k = r.get("system") or r.get("env") or ""
            prev = last.get(k)
            out[r["id"]] = E.insights(r, by.get(r["id"], []), by.get(prev, []) if prev else None)
            last[k] = r["id"]
        return out

    def state(self) -> dict:
        self.wait_ready()
        with self.lock:
            cases = self.cases_view()
            cfg = self.jira_cfg
            return {
                "meta": {"CATS": E.CATS, "CAT_ORDER": E.CAT_ORDER, "LEVELS": E.LEVELS, "LEVEL_COLOR": E.LEVEL_COLOR, "TAGS": E.TAGS, "SYSTEMS": E.SYSTEMS,
                         "PLATFORM": E.CAT_DOC["platform"], "PLAN": E.PLAN, "PLAN_COLOR": E.PLAN_COLOR, "OBS_KINDS": E.OBS_KINDS, "CHECK_KINDS": E.CHECK_KINDS,
                         "RULE_NAMES": E.RULE_NAMES, "REASONS": E.REASONS, "FIELDS": [{k: f.get(k) for k in ("key", "name", "req")} for f in I.FIELDS],
                         "CUSTOM_SOURCES": E.CUSTOM_SOURCES, "JIRA_FIELDS": J.FIELD_NAMES, "DEFAULT_RULES": E.default_rules(), "ocr": ta_ocr.available()[0],
                         "jiraEnv": bool(os.environ.get("JIRA_API_TOKEN")) and bool(os.environ.get("JIRA_BASE_URL") or cfg.get("baseUrl")), "tapReady": bool(self.tap_cfg["url"])},
                "runs": [{k: v for k, v in r.items() if k != "cases"} for r in self.runs],
                "cases": cases, "insights": self._insights(self.analyzed()),
                "rules": self.rules, "custom": self.custom, "lexicon": self.lexicon, "teamLexicon": self.doc["teamLexicon"], "changelog": self.doc["changelog"], "basis": self.doc.get("requests") or [],
                "corrections": [dict({k: x.get(k) for k in ("id", "expect", "reason", "by", "at", "from", "suggest", "adopted", "auto")}, test=t) for x, t in zip(self.corr["items"], self.test_corrections())],
                "history": len(self.history),
                "drafts": [self.draft_view(d) for d in self.drafts], "jira": {k: v for k, v in cfg.items() if not k.startswith("tap")}, "jiraLog": self.jira_log[-100:],
                "settings": self.settings, "ocr": dict(self.ocr_state),
            }

    # ------------------------------------------------------------ 分析报告（单个 HTML 文件）
    def report_html(self, rid, port=8765) -> str:
        """一个批次的分析报告：就是助手页面本身，数据和截图都放进这一个文件，双击就能打开，可以转发。
        报告只能查看；要改分类、重跑、提 Jira，在助手里操作（报告右上角可以直接打开助手）。"""
        r = self.run_of(rid)
        if not r:
            raise UserError("没有批次 " + str(rid))
        bad = E.asset_problems()
        if bad:  # 不生成旧样式的报告：宁可报错让人去覆盖 assets/
            raise UserError("没有生成报告。" + E.asset_hint(bad))
        st = json.loads(json.dumps(self.state(), ensure_ascii=False))
        # 工作台顶部是周期统计、下面有趋势和各系统对比：带上这一批之前 90 天内的批次（最多 30 个，列表数据，不含截图和日志）
        t0 = _ts(r.get("at"))
        keep = [x for x in st["runs"] if x["id"] == rid or (t0 and 0 <= t0 - _ts(x.get("at")) <= 90 * 86400)]
        keep = sorted(keep, key=lambda x: _ts(x.get("at")))[-30:]
        if not any(x["id"] == rid for x in keep):
            keep.append(r if isinstance(r, dict) else {"id": rid})
        ids = {x["id"] for x in keep}
        st["runs"] = [x for x in st["runs"] if x["id"] in ids]
        st["cases"] = [c for c in st["cases"] if c.get("run") in ids]
        for c in st["cases"]:
            if c.get("run") != rid:
                c["shots"], c["shots2"] = [], []
        st["insights"] = {k: v for k, v in (st.get("insights") or {}).items() if k in ids}
        st["drafts"] = [d for d in st["drafts"] if d.get("run") == rid]
        st["jiraLog"], st["ocr"] = [], {}
        st["settings"] = {"reviewer": self.settings.get("reviewer", "")}
        cache = {}

        def inline(src):
            m = re.fullmatch(r"/files/(R\d+)/([\w.\-]+)", src or "")
            if not m:
                return src
            if src not in cache:
                f = self.ws / "runs" / m.group(1) / "shots" / m.group(2)
                mime = next((k for k, v in IMG_EXT.items() if v == f.suffix.lower()), "image/png")
                cache[src] = "data:" + mime + ";base64," + base64.b64encode(f.read_bytes()).decode() if f.is_file() else ""
            return cache[src]
        for c in st["cases"]:
            for k in ("shots", "shots2"):
                for x in c.get(k) or []:
                    x["src"] = inline(x["src"])
        # 报告里不能再向服务要证据：每条失败用例的完整日志和证据一起放进文件
        st["details"] = {}
        for c in st["cases"]:
            if c.get("failed") and c.get("run") == rid:
                d = json.loads(json.dumps(self.case_detail(c["uid"]), ensure_ascii=False))
                if (d.get("seen") or {}).get("base"):
                    d["seen"]["base"]["src"] = inline(d["seen"]["base"].get("src"))
                st["details"][c["uid"]] = d
        snap = {"state": st, "at": now(), "run": r["name"], "focus": rid, "csv": self.cases_csv(rid), "port": port}
        js = lambda s: s.replace("</", "<\\/")
        page = (ROOT / "assets" / "index.html").read_text(encoding="utf-8")
        page = page.replace('<link rel="stylesheet" href="app.css">', "<style>\n" + (ROOT / "assets" / "app.css").read_text(encoding="utf-8") + "\n</style>")
        page = page.replace("<title>测试分析助手</title>", "<title>测试分析报告 · " + html_escape(r["name"]) + "</title>\n<meta name=\"generator\" content=\"" + html_escape("测试分析助手 " + E.SKILL_VERSION + " · " + str(ROOT.resolve())) + "\">")
        page = page.replace('<span class="ver" title="版本">v?</span>', '<span class="ver" title="' + html_escape("版本 " + E.SKILL_VERSION + " · 生成于 " + now()) + '">v' + html_escape(E.SKILL_VERSION) + "</span>")
        page = page.replace('<script src="core.js"></script>', "<script>window.TA_SNAPSHOT = " + js(json.dumps(snap, ensure_ascii=False)) + ";</script>\n" + '<script src="core.js"></script>')
        for name in re.findall(r'<script src="([\w.]+\.js)"></script>', page):
            page = page.replace('<script src="' + name + '"></script>', "<script>\n" + js((ROOT / "assets" / name).read_text(encoding="utf-8")) + "\n</script>")
        return page

    def write_report(self, rid, out=None, port=8765) -> Path:
        r = self.run_of(rid)
        p = Path(out) if out else self.ws / "reports" / safe_name(r["name"] if r else rid, 60) / "测试分析报告.html"
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(p.name + ".tmp")
        tmp.write_text(self.report_html(rid, port), encoding="utf-8")
        tmp.replace(p)
        return p

    def cases_csv(self, rid=None) -> str:
        rows = [["批次", "系统", "编号", "用例ID", "名称", "第几次", "分类", "Root Cause", "判定", "已复核", "复核人", "判定依据", "详细依据", "处理方", "重跑安排", "重跑结果", "标记", "截图观察", "核查结果", "人工改判原因"]]
        runs = {r["id"]: r for r in self.runs}
        for c in self.analyzed():
            if not c.get("failed") or (rid and c["run"] != rid):
                continue
            a, o = c["auto"], c.get("obs") or {}
            r = runs.get(c["run"]) or {}
            rows.append([r.get("name", ""), r.get("system", ""), c["seq"], c["id"], c.get("name", ""), "2" if c.get("parent") else "1", E.CATS[c["final"]]["name"], c["final"],
                         E.LEVELS.get(c.get("level"), ""), "是" if c.get("reviewed") else "", (c.get("review") or {}).get("by", ""), c.get("short", ""), a["brief"], E.CATS[c["final"]]["owner"],
                         E.PLAN[c["plan"]["b"]] + ("（" + (c.get("planSet") or {}).get("note", "") + "）" if (c.get("planSet") or {}).get("note") else ""),
                         {"pass": "通过", "fail": "失败"}.get(c.get("rerun"), ""), "、".join(E.TAGS.get(t, {}).get("name", t) for t in c.get("tags") or []),
                         (E.OBS_KINDS.get(o.get("kind"), "") + (" " + o["text"] if o.get("text") else "")).strip(), E.DATA_CHECK.get(c.get("dataCheck"), ""),
                         (c.get("override") or {}).get("reason", "")])
        return J.to_csv(rows)

    def save_jira_cfg(self, cfg) -> dict:
        try:
            cfg = {k: v for k, v in (cfg or {}).items() if not str(k).startswith("tap")}   # TAP 接口只放 config/tap.json
            return J.save_cfg(self.jira_file, {k: v for k, v in {**self.jira_cfg, **cfg}.items() if not str(k).startswith("tap")})
        except ValueError as e:
            raise UserError(str(e))

    def save_setting(self, k, v):
        if k == "idleMin":
            try:
                v = max(0, int(v))
            except (TypeError, ValueError):
                raise UserError("自动退出时间要填分钟数（0 表示不自动退出）")
            self.idle_min = v
        with self.lock:
            self.settings[k] = v
            self.save_settings()
