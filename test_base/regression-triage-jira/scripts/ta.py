"""测试分析助手（命令行入口）。页面和命令行用的是同一套分析，结果相同。

    python scripts/ta.py triage 报告链接或文件 [...]    一条命令跑完：导入 → 识别截图 → 分析 → 生成报告 → 后台打开页面 → 打印结论和要看的代表截图
          --name 批次名 --plan 测试计划 --device 设备 --env 环境 --system NBS|LAS|Smart|Claims（不写会自动识别）；--no-open 不打开页面
    python scripts/ta.py open                      打开页面（本机服务，只监听 127.0.0.1；已开着时直接打开页面）；--bg 后台启动后立即返回
    python scripts/ta.py shortcut                  在桌面创建快捷方式（双击打开，不出现命令行窗口）
    python scripts/ta.py analyze 报告链接或文件 [...]   只导入和分析（参数同 triage）；--rerun-of <批次编号> 导入重跑结果
    python scripts/ta.py list                      已导入的批次
    python scripts/ta.py show [批次编号] [--json]   结论、按原因归组的失败用例（--json 给 AI 或其他程序读取）
    python scripts/ta.py shots [批次编号] [--all]   要看截图的用例（同组只列代表一条）、看图清单、截图完整路径（JSON，给 AI 看图用）
    python scripts/ta.py record ai.json            AI 写入看图结果（obs）和判断（ai），写完重新分析、更新报告，打印前后变化
    python scripts/ta.py export [批次编号] --out 失败分诊.csv
    python scripts/ta.py probe 报告链接或文件   读不到用例时排查：只输出结构和统计，不含用例内容
    python scripts/ta.py report [批次编号] [--out 文件] [--open]   生成分析报告：一个 HTML 文件，就是助手页面（数据和截图都在里面），双击打开、可转发
    python scripts/ta.py ocr [--import 结果.ocr.json]   识别还没识别的截图 / 导入手动识别的结果
    python scripts/ta.py check                     改规则或代码后运行：规则写法、提示词库、纠错样本、基准样本（日志 + 截图）
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
if sys.stdout is None or sys.stderr is None:
    # 用 pythonw 启动（没有窗口）时，输出写到 workspace/server.log
    _ws = Path(__file__).resolve().parent.parent / "workspace"
    _ws.mkdir(exist_ok=True)
    _log = open(_ws / "server.log", "a", encoding="utf-8", buffering=1)
    sys.stdout, sys.stderr = sys.stdout or _log, sys.stderr or _log
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # Windows 命令行显示中文

import ta_engine as E  # noqa: E402
import ta_store as T  # noqa: E402


def _run(st, rid):
    if not st.runs:
        raise T.UserError("还没有导入任何批次")
    r = st.run_of(rid) if rid else st.runs[-1]
    if not r:
        raise T.UserError("没有批次 " + str(rid) + "，用 list 查看")
    return r


IDLE_MIN = 240  # 页面关掉这么多分钟后自动退出（默认 4 小时；页面“配置”里可以改，0 = 不自动退出；正在识别截图时不退出）


def _running(port):
    """已经开着的助手的端口（再次双击时直接打开页面，不重复启动）。
    开着的如果是旧版本或别的目录里的助手（升级后旧服务还没退出），先把它关掉，不然页面还是旧的。"""
    import ta_server
    me = str(E.ROOT.resolve())
    for p in range(port, port + 20):
        base = "http://127.0.0.1:" + str(p)
        try:
            with urllib.request.urlopen(base + "/api/ping", timeout=0.5) as r:
                info = json.loads(r.read())
        except (OSError, ValueError):
            continue
        if info.get("tool") != "ta-server":
            continue
        if info.get("v") == ta_server.VERSION and os.path.normcase(info.get("root") or "") == os.path.normcase(me):
            return p
        print("发现正在运行的旧版助手（" + str(info.get("v") or "旧版本") + (("，" + info["root"]) if info.get("root") else "") + "），先关掉它再打开新版")
        try:
            req = urllib.request.Request(base + "/api/quit", data=b"{}", method="POST", headers={"X-TA": "1", "Content-Type": "application/json"})
            urllib.request.urlopen(req, timeout=2).read()
        except (OSError, ValueError):
            pass
        for _ in range(20):   # 等它真正退出、端口释放
            time.sleep(0.25)
            try:
                urllib.request.urlopen(base + "/api/ping", timeout=0.3).read()
            except (OSError, ValueError):
                break
    return None


def cmd_open(a):
    import ta_server
    p = _running(a.port)
    if p:
        url = "http://127.0.0.1:" + str(p) + "/"
        print("测试分析助手已经在运行：" + url)
        if not a.no_browser:
            webbrowser.open(url)
        return
    if a.bg:
        # 给 AI 用：在后台启动服务后立即返回，不占住终端
        exe = Path(sys.executable)
        if os.name == "nt" and exe.with_name("pythonw.exe").exists():
            exe = exe.with_name("pythonw.exe")
        args = [str(exe), str(Path(__file__).resolve()), "open", "--port", str(a.port)] + (["--no-browser"] if a.no_browser else [])
        kw = {"creationflags": 0x00000008 | 0x00000200 | 0x08000000} if os.name == "nt" else {"start_new_session": True}
        subprocess.Popen(args, cwd=str(E.ROOT), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True, **kw)
        for _ in range(40):
            time.sleep(0.25)
            p = _running(a.port)
            if p:
                print("测试分析助手已在后台启动：http://127.0.0.1:" + str(p) + "/")
                return
        raise T.UserError("后台启动没有成功，请双击“测试分析助手”打开；日志在 workspace/server.log")
    # 先开服务、马上打开页面；批次、截图对照、分析在后台进行（页面上显示“正在加载”）
    st = T.Store(lazy=True)
    srv, port = ta_server.serve(st, a.port)
    url = "http://127.0.0.1:" + str(port) + "/"
    print(time.strftime("%Y-%m-%d %H:%M:%S") + " 测试分析助手已启动：" + url)
    st.last_seen = time.time()
    st.idle_min = IDLE_MIN
    if not a.no_browser:
        threading.Thread(target=webbrowser.open, args=(url,), daemon=True).start()

    def watchdog():
        st.ready.wait(300)
        try:
            st.idle_min = int(st.settings.get("idleMin", IDLE_MIN))
        except (TypeError, ValueError):
            st.idle_min = IDLE_MIN
        prev = time.time()
        while True:
            time.sleep(30)
            t = time.time()
            if t - prev > 120:
                # 两次检查之间隔了很久：电脑睡眠 / 休眠刚醒，不算页面关掉了
                st.last_seen = t
            prev = t
            if a.keep or not st.idle_min or st.ocr_state.get("running"):
                continue
            if t - st.last_seen > st.idle_min * 60:
                print(time.strftime("%Y-%m-%d %H:%M:%S") + " 页面已关闭 " + str(st.idle_min) + " 分钟，自动退出")
                srv.shutdown()
                return
    threading.Thread(target=watchdog, daemon=True).start()

    def later_ocr():
        st.ready.wait(300)
        time.sleep(8)   # 页面先加载完，再接着识别上次没识别完的截图
        st.ocr_async()
    threading.Thread(target=later_ocr, daemon=True).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


def cmd_shortcut(a):
    """在桌面创建“测试分析助手”快捷方式：用 pythonw 启动，不出现命令行窗口。"""
    if os.name != "nt":
        raise T.UserError("只有 Windows 能创建快捷方式")
    pyw = Path(sys.executable).with_name("pythonw.exe")
    if not pyw.exists():
        raise T.UserError("找不到 pythonw.exe（" + str(pyw) + "）")
    ps = ("$d=[Environment]::GetFolderPath('Desktop'); $s=(New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path $d '测试分析助手.lnk')); "
          "$s.TargetPath=$env:TA_PYW; $s.Arguments='\"'+$env:TA_SCRIPT+'\" open'; $s.WorkingDirectory=$env:TA_ROOT; $s.Description='测试分析助手'; $s.Save()")
    env = dict(os.environ, TA_PYW=str(pyw), TA_SCRIPT=str(Path(__file__).resolve()), TA_ROOT=str(E.ROOT))
    r = subprocess.run(["powershell.exe", "-NoProfile", "-EncodedCommand", base64.b64encode(ps.encode("utf-16-le")).decode()], env=env, capture_output=True)
    if r.returncode:
        raise T.UserError("创建失败：" + (r.stderr or b"").decode("gbk", "replace")[-300:])
    print("已在桌面创建“测试分析助手”，以后双击它即可（不会出现命令行窗口）")


def cmd_analyze(a):
    st = T.Store(auto_ocr=False)
    info = {"name": a.name or "", "plan": a.plan or "", "device": a.device or "", "env": a.env or "", "system": a.system or ""}
    if a.rerun_of:
        info.update(mode="rerun", rerunOf=a.rerun_of)
    res = st.import_paths(list(a.files), info, a.tap)
    print(res["msg"])
    print(st.ocr_sync())
    if not a.rerun_of:
        a.run, a.json = res["run"], False
        cmd_show(a, st)
    # 每次分析都要产出分析报告（就是助手页面本身）
    p = st.write_report(res["run"], None, _running(8765) or 8765)
    print("\n分析报告：" + str(p.resolve()))


def cmd_list(a):
    st = T.Store(auto_ocr=False)
    cs = st.analyzed()
    for r in st.runs:
        f = [c for c in cs if c["run"] == r["id"] and c.get("failed") and not c.get("parent")]
        print(r["id"], r["at"], r.get("system") or "-", r["name"], "总数", r["total"], "失败", len(f), "待处理", len([c for c in f if c.get("queue")]))
    if not st.runs:
        print("还没有导入任何批次")


def _gline(g):
    c = g["rep"]
    nos = E.seq_ranges(x["seq"] for x in g["cases"])
    lv = "、".join(sorted({E.LEVELS.get(x.get("level"), "") for x in g["cases"]}))
    return "  No." + nos + "（" + str(g["n"]) + " 条，用例ID " + "、".join(str(x["id"]) for x in g["cases"][:6]) + ("…" if g["n"] > 6 else "") + "）[" + lv + " · " + E.PLAN[c["plan"]["b"]] + "] " + c.get("short", "")


def cmd_show(a, st=None):
    st = st or T.Store(auto_ocr=False)
    r = _run(st, a.run)
    cs = [c for c in st.analyzed() if c["run"] == r["id"] and c.get("failed")]
    if a.json:
        gs = E.groups_of(cs)
        print(json.dumps({"run": {k: v for k, v in r.items() if k != "cases"}, "insights": st._insights(st.analyzed()).get(r["id"]),
                          "groups": [{"category": g["cat"], "short": g["rep"].get("short"), "n": g["n"], "seq": [x["seq"] for x in g["cases"]], "case_ids": [x["id"] for x in g["cases"]],
                                      "uids": [x["uid"] for x in g["cases"]]} for g in gs],
                          "cases": [dict({"uid": c["uid"], "seq": c["seq"], "case_id": c["id"], "name": c.get("name"), "attempt": 2 if c.get("parent") else 1}, **E.result_of(c)) for c in cs]},
                         ensure_ascii=False, indent=1))
        return
    ins = st._insights(st.analyzed()).get(r["id"]) or {}
    print("批次", r["id"], r["name"], ("· " + r["system"]) if r.get("system") else "")
    print(ins.get("headline", ""))
    for it in ins.get("items") or []:
        print("  - " + it["t"])
    gs = E.groups_of(cs)
    for k in E.CAT_ORDER:
        mine = [g for g in gs if g["cat"] == k]
        if not mine:
            continue
        n = sum(g["n"] for g in mine)
        print("\n【" + E.CATS[k]["name"] + " · " + k + "】" + str(n) + " 条 · 处理方：" + E.CATS[k]["owner"])
        for g in mine:
            print(_gline(g))


def cmd_export(a):
    st = T.Store(auto_ocr=False)
    r = _run(st, a.run)
    out = Path(a.out or "失败分诊_" + re.sub(r"[^\w\-]+", "_", r["name"]) + ".csv")
    out.write_text(st.cases_csv(r["id"]), encoding="utf-8")
    print("已导出", out)


def _probe_json(I, data):
    """接口返回的 JSON：列出里面的列表、条数、字段名，和自动对应结果（不输出内容）。"""
    try:
        obj = json.loads(I.decode_text(data))
    except ValueError:
        print("  不是 JSON")
        return
    if isinstance(obj, dict):
        print("  最外层字段：" + ", ".join(list(obj)[:12]) + ("（code=" + str(obj.get("code")) + "）" if "code" in obj else ""))
    arrs = I.find_arrays(obj)
    if not arrs:
        print("  里面没有列表")
    for a in sorted(arrs, key=lambda a: -len(a["arr"]))[:6]:
        rows = [I.flatten(x) for x in a["arr"]]
        m = I.guess_mapping(I.columns_of(rows))
        print("  列表 " + a["path"] + "：" + str(len(rows)) + " 条；字段 " + ", ".join(I.columns_of(rows)[:15]) +
              "；自动对应：用例编号=" + (m.get("id") or "无") + "，执行结果=" + (m.get("result") or "无") + "；" + ("像用例列表" if I.case_like(rows) else "不像用例列表"))


API_STR = re.compile(r"""["'`]((?:/?api)?/?[\w\-./{}$]*?(?:report|share|case|result|log|task|execut|record|detail|class|step|screenshot|attach)[\w\-./{}$]*)["'`]""", re.I)
STR_LIT = re.compile(r"""["'`]([^"'`\s<>]{3,120})["'`]""")


def api_paths(js):
    """页面代码里的接口路径：开头带不带 / 都算（代码里常写成 'task/share/class/list' 再拼上前缀）；
    另外把已知接口 share/class/list 附近的路径字符串也列出来，同一组接口通常写在一起。"""
    bad = lambda p: re.search(r"\.(js|css|png|svg|jpg|gif|vue|less|scss|html?)$|^https?:|^\.\.?/|node_modules", p) or p.count("/") < 1
    out = [p for p in API_STR.findall(js) if not bad(p)]
    for m in re.finditer(r"share/class/list|class/list|api/task/share", js):
        seg = js[max(0, m.start() - 4000):m.end() + 4000]
        out += [p for p in STR_LIT.findall(seg) if "/" in p and re.match(r"^/?[\w\-{}$]+(/[\w\-{}$.]+)+/?$", p) and not bad(p)]
    return sorted(dict.fromkeys(out), key=lambda p: (not re.search(r"share", p, re.I), not re.search(r"api", p, re.I), p))


# 只调用“读”的接口：路径里带这些词的一律不碰
WRITE_WORD = re.compile(r"delete|remove|\bdel\b|update|save|\badd|create|edit|modify|refresh|rerun|retry|\brun\b(?!/log)|execute|\bstop|\bstart|upload|import|export|send|batch|copy|move|sync|reset|clear|cancel|submit|approve|close|login|logout|password|token|auth|permission|setting|config|template|logo", re.I)
READ_WORD = re.compile(r"list|get|detail|info|log|query|page|tree|result|case|step|record|report", re.I)


def _report_params(url):
    """报告链接里的参数：logIdList 常被编码两次（%255B%2522…），解两次再按 JSON 读。"""
    q = {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlparse(url).query, keep_blank_values=True).items()}
    for k, v in list(q.items()):
        for _ in range(2):
            if "%" in v:
                v = urllib.parse.unquote(v)
        try:
            q[k] = json.loads(v) if v[:1] in "[{" else v
        except ValueError:
            q[k] = v
    return q


def _tap_try(I, url, apis, limit=30):
    """TAP 这类分享报告：用链接里的参数，依次只读调用代码里找到的分享接口，看哪个返回用例列表。只输出结构。"""
    q = _report_params(url)
    if not q:
        return
    root = "{0.scheme}://{0.netloc}".format(urllib.parse.urlparse(url))
    prefixes = [p.rstrip("/") + "/" for p in apis if re.match(r"^/?api/[\w/-]*share/?$", p)]
    frags = [p.strip("/") for p in apis if not p.lstrip("/").startswith("api") and p.count("/") <= 3]
    cands = [p for p in apis if p.lstrip("/").startswith("api") and "${" not in p and not p.endswith("/")]
    cands += [pre + f for pre in prefixes for f in frags]
    cands = [("/" + c.lstrip("/")) for c in dict.fromkeys(cands) if READ_WORD.search(c) and not WRITE_WORD.search(c) and "${" not in c and "{" not in c]
    cands.sort(key=lambda c: (not re.search(r"log-report|automation", c, re.I), not re.search(r"task/share", c), not re.search(r"class/|method|log|result|detail", c, re.I), c))
    known = [pre + "class/list" for pre in prefixes if "task/share" in pre] or ["/api/task/share/class/list"]   # 浏览器里已经确认会调用的接口，放第一个，用来确认参数对不对
    cands = known + [c for c in cands if c not in known]
    body = {k: v for k, v in q.items() if v not in ("", None)}
    hd = {"Content-Type": "application/json;charset=UTF-8", "Accept": "application/json"}
    # 平台要求请求头 Saas-Id（链接里叫 saasId）；时区也一起带上
    if q.get("saasId"):
        hd["Saas-Id"] = str(q["saasId"])
    if q.get("timezone"):
        hd["Timezone"] = hd["Time-Zone"] = str(q["timezone"])
    print("  用链接里的参数（" + ", ".join(body) + "）只读调用 " + str(min(limit, len(cands))) + " 个接口（共找到 " + str(len(cands)) + " 个候选；不调用增删改、重跑这类接口）：")
    for c in cands[:limit]:
        for method in ("POST", "GET"):
            try:
                if method == "POST":
                    data, ct, _ = I.fetch(root + c, timeout=20, method="POST", headers=hd, body=json.dumps(body))
                else:
                    data, ct, _ = I.fetch(root + c + "?" + urllib.parse.urlencode({k: (json.dumps(v) if isinstance(v, (list, dict)) else v) for k, v in body.items()}), timeout=20, headers=hd)
            except ValueError as e:
                res = str(e)[:40]
                continue
            res = None
            break
        if res is not None:
            print("    " + c + "：" + res)
            continue
        try:
            obj = json.loads(I.decode_text(data))
        except ValueError:
            print("    " + c + "（" + method + "）：返回的不是 JSON")
            continue
        arrs = sorted(I.find_arrays(obj), key=lambda a: -len(a["arr"]))
        top = ("code=" + str(obj.get("code")) + " " if isinstance(obj, dict) and "code" in obj else "") + (str(obj.get("message") or obj.get("msg") or "")[:30] if isinstance(obj, dict) else "")
        if not arrs:
            print("    " + c + "（" + method + "）：" + top + "，没有列表")
            continue
        a = arrs[0]
        rows = [I.flatten(x) for x in a["arr"]]
        print("    " + c + "（" + method + "）：" + top + " 列表 " + a["path"] + " " + str(len(rows)) + " 条；字段 " + ", ".join(I.columns_of(rows)[:14]) +
              ("  ← 像用例列表" if I.case_like(rows) else ""))


def _clipboard() -> str:
    """读剪贴板（只在内存里用，不落盘）。Windows 用 PowerShell，macOS 用 pbpaste。"""
    import subprocess
    cmds = ([["powershell", "-NoProfile", "-Command", "[Console]::OutputEncoding=[Text.Encoding]::UTF8; Get-Clipboard -Raw"]] if os.name == "nt"
            else [["pbpaste"], ["xclip", "-o", "-selection", "clipboard"]])
    for c in cmds:
        try:
            r = subprocess.run(c, capture_output=True, timeout=10)
            if r.returncode == 0 and r.stdout.strip():
                return r.stdout.decode("utf-8", errors="replace")
        except (OSError, subprocess.SubprocessError):
            pass
    return ""


def _mask(v: str) -> str:
    v = str(v)
    return (v[:4] + "…" + v[-3:] if len(v) > 12 else "***") + "（" + str(len(v)) + " 个字符）"


def _tap_report(I, r, ids):
    """取到数据后：打印条数和字段对应（只打印结构，不打印用例内容）。返回字段是否够用。"""
    arr = r["arr"]
    cols = I.columns_of([I.flatten(x) for x in arr[:50] if isinstance(x, dict)])
    print("  ✓ 取到 " + str(len(arr)) + " 条用例" + ("（分 " + str(r["requests"]) + " 次请求）" if r["requests"] > 1 else "") +
          "，code=" + str(r.get("code")) + ("  message=" + str(r.get("message"))[:60] if r.get("message") else ""))
    print("  字段：" + "、".join(cols[:30]))
    m = I.guess_mapping(cols)
    names = {f["key"]: f["name"] for f in I.FIELDS}
    for k in ("id", "name", "result", "error", "stack", "start", "module", "screenshot"):
        if k in names:
            print("  " + ("✓" if m.get(k) else "✗") + " " + names[k] + "：" + (m.get(k) or "没认出"))
    if not m.get("result"):
        print("  ✗ 没有“执行结果”（通过 / 失败）\n    → 助手分不出哪些失败。接口有这个字段的话导入时在字段对应里选上；没有的话这条接口不是用例结果，换一条请求")
    if not m.get("error") and not m.get("stack"):
        print("  ✗ 没有“报错 / 日志”\n    → 分析只能靠截图，结论会比较弱；F12 里看看点开单个用例时还有没有别的请求带日志")
    fail = 0
    if m.get("result"):
        fail = sum(1 for x in arr if isinstance(x, dict) and re.search(r"fail|error|broken|失败|错误|异常", str(I.flatten(x).get(m["result"], "")), re.I))
        print("  其中失败 " + str(fail) + " 条 → 和 TAP 页面上这次执行的失败数对一下，一致就说明接对了")
    return bool(m.get("result"))


def _tap_save_env(secrets: dict) -> bool:
    """把登录凭证存成本机环境变量（Windows 用 setx 写进当前用户；值不进任何文件、不打印）。"""
    import subprocess
    if os.name != "nt":
        print("  这台电脑不是 Windows，请自己在终端里 export 这些环境变量：" + "、".join(secrets))
        return False
    okall = True
    for k, v in secrets.items():
        try:
            r = subprocess.run(["setx", k, v], capture_output=True, timeout=20)
            okall &= r.returncode == 0
            if r.returncode != 0:
                print("  ✗ " + k + " 没存上（凭证太长时 setx 会失败，超过 1024 个字符就只能每次在 PowerShell 里 $env:" + k + "=\"…\" 临时设置）")
        except (OSError, subprocess.SubprocessError) as e:
            okall = False
            print("  ✗ " + k + " 没存上：" + str(e)[:60])
    return okall


def cmd_tap_setup(a):
    """从浏览器复制的 cURL 配置 TAP 接口：拆出地址 / 请求体 / 固定请求头写进 config/tap.json，登录凭证只放环境变量，先试一次再保存。"""
    import ta_import as I
    st = T.Store(auto_ocr=False, lazy=True)
    print("1. 读取复制的请求（cURL）")
    text = ""
    if a.file:
        text = Path(a.file).read_text(encoding="utf-8", errors="replace")
        print("  从文件读：" + a.file + "（用完请删掉这个文件，里面有登录凭证）")
    else:
        text = _clipboard()
        if text and "curl" in text[:200].lower():
            print("  从剪贴板读到 " + str(len(text)) + " 个字符")
        else:
            print("  剪贴板里没有 cURL。请把 cURL 粘贴到这里，粘贴完按两次回车：")
            lines = []
            while True:
                try:
                    ln = input()
                except EOFError:
                    break
                if not ln.strip() and lines and not lines[-1].strip():
                    break
                lines.append(ln)
            text = "\n".join(lines)
    try:
        got = I.tap_from_curl(text)
    except ValueError as e:
        print("  ✗ " + str(e))
        return 1
    cfg, secrets = got["cfg"], got["secrets"]
    del text
    print("2. 拆出来的内容")
    print("  接口：" + cfg["method"] + " " + cfg["url"])
    if re.search(r"/task/share/|automation-task-report", cfg["url"]) and "/api/" not in cfg["url"]:
        print("  ✗ 这是网页地址，不是接口。F12 → Network 里点 Fetch/XHR，找“载荷 / Payload”里有 logId 的那条再复制")
        return 1
    for k, v in cfg["headers"].items():
        print("  固定请求头 " + k + " = " + v + "（写进 config/tap.json）")
    for k, env in cfg["secretHeaders"].items():
        print("  登录凭证 " + k + " → 环境变量 " + env + "，值 " + _mask(secrets[env]) + "（不写进文件）")
    for n in got["notes"]:
        print("  · " + n)
    ids = [x for x in re.split(r"[\s,，;；]+", a.log_ids or "") if x] or got["sample"]
    if not ids:
        print("  ✗ 没认出 logId，请在命令后面加上：python scripts/ta.py tap setup <logId>")
        return 1
    print("3. 用这次的凭证试一次（logId：" + "、".join(ids[:5]) + "）")
    saved = {k: os.environ.get(k) for k in secrets}
    os.environ.update(secrets)   # 只在这个进程的内存里
    try:
        r = I.tap_fetch(cfg, ids, timeout=20)
    except ValueError as e:
        print("  ✗ " + str(e))
        print("  没有保存任何东西。确认复制的是带 logId 的那条请求，并且浏览器里刚刚刷新过（凭证没过期）")
        return 1
    finally:
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    enough = _tap_report(I, r, ids)
    print("4. 保存")
    st.tap_file.parent.mkdir(parents=True, exist_ok=True)
    T.write_json(st.tap_file, {"_说明": "由 python scripts/ta.py tap setup 生成，只放本机，不要发给别人。登录凭证不在这里，在环境变量里（secretHeaders 写的是变量名）。",
                               **cfg}, 2)
    print("  ✓ 已写 " + str(st.tap_file) + "（地址、请求体、固定请求头；不含凭证）")
    if secrets:
        ans = "y" if a.yes else input("  把登录凭证存成本机环境变量（" + "、".join(secrets) + "）？以后直接用，过期了再运行一次 tap setup [y/N] ").strip().lower()
        if ans in ("y", "yes", "是"):
            if _tap_save_env(secrets):
                print("  ✓ 已存。要关掉这个命令行窗口、重新打开一个，新值才生效（助手已经在运行的话也要退出再打开）")
        else:
            print("  没存。临时用：在 PowerShell 里依次设置 " + "、".join("$env:" + k + "=\"…\"" for k in secrets) + " 再运行")
    print("5. 结论：" + ("接好了。新开命令行后运行 python scripts/ta.py tap " + ids[0] + " 再确认一次；导入页填 logId 点“从 TAP 读取”，或 python scripts/ta.py triage --tap " + ",".join(ids) + " --name 批次名"
                       if enough else "能取到数据，但字段不够分析，见上面 ✗"))
    return 0


def cmd_tap(a):
    """检查 TAP 接口能不能用：配置 → 凭证 → 连接 → 返回 → 字段。只打印结构和条数，不打印凭证值和用例内容，结果可以发给维护人看。"""
    import ta_import as I
    if a.log_ids == "setup":
        a.log_ids = a.more
        return cmd_tap_setup(a)
    st = T.Store(auto_ocr=False, lazy=True)
    cfg = st.tap_cfg
    print("1. 配置（" + str(st.tap_file) + "）")
    if not cfg.get("url"):
        print("  ✗ 没有配置\n    → 浏览器 F12 里复制那条请求的 cURL，然后运行 python scripts/ta.py tap setup")
        return 1
    ids = [x for x in re.split(r"[\s,，;；]+", a.log_ids or "") if x]
    try:
        plan = I.tap_plan(cfg, ids or ["0"])
    except ValueError as e:
        print("  ✗ " + str(e))
        return 1
    print("  ✓ 接口 " + plan["method"] + " " + plan["url"])
    for k, v in (cfg.get("headers") or {}).items():
        print("  ✓ 固定请求头 " + k + " = " + str(v))
    print("2. 登录凭证（只从环境变量读）")
    for h in plan["secret"]:
        env = (cfg.get("secretHeaders") or {}).get(h) or ("TA_TAP_TOKEN" if h != "Cookie" else "TA_TAP_COOKIE")
        v = os.environ.get(env, "").strip()
        print("  " + ("✓ " if v else "✗ ") + h + " ← " + env + ("：已设置（" + str(len(v)) + " 个字符）" if v else "：没设置"))
    if plan["missing"]:
        print("    → 没设置的话多半会被拒。重新从浏览器复制 cURL 运行 python scripts/ta.py tap setup，会帮你存好")
    if not plan["secret"]:
        print("  - 没有配置登录凭证，先按不登录试")
    if not ids:
        print("3. 没有给 logId，只检查到这里。用法：python scripts/ta.py tap <logId>")
        return 0
    print("3. 连接并取数据（logId：" + "、".join(ids[:5]) + "）")
    try:
        r = I.tap_fetch(cfg, ids, timeout=20)
    except ValueError as e:
        m = str(e)
        tip = ("接口地址不对：重新从 F12 复制 cURL 运行 tap setup" if "HTTP 404" in m else
               "这个地址不接受这种请求方式：重新从 F12 复制 cURL 运行 tap setup" if "HTTP 405" in m else
               "确认在公司网络 / VPN 里，浏览器能打开 TAP" if "打不开链接" in m else "")
        print("  ✗ " + m + ("\n    → " + tip if tip else ""))
        return 1
    print("4. 返回内容")
    enough = _tap_report(I, r, ids)
    print("5. 结论：" + ("接口可以用。导入页填 logId 点“从 TAP 读取”，或运行 python scripts/ta.py triage --tap " + ",".join(ids) + " --name 批次名" if enough else "能连上，但字段不够，见上面 ✗"))
    return 0


def cmd_probe(a):
    """看报告链接 / 文件 / cURL 里有什么，用来排查“读不到用例”。只输出结构和统计（字段名、条数、接口路径），不输出用例内容，可以发给维护人看。"""
    import ta_import as I
    for x in a.targets:
        url = bool(re.match(r"https?://", x, re.I))
        try:
            text0 = Path(x).read_text(encoding="utf-8-sig", errors="replace") if not url and Path(x).is_file() and Path(x).stat().st_size < 2 ** 20 else ""
        except OSError:
            text0 = ""
        if re.match(r"^\s*curl(\.exe)?\s", text0, re.I):
            c = I.parse_curl(text0)
            if not c:
                print("cURL：看不懂这段命令（请用“复制为 cURL (bash)”）")
                continue
            print("cURL：" + c["method"] + " " + urllib.parse.urlparse(c["url"]).path + "；请求头 " + ", ".join(c["headers"])[:200] + ("；带请求体" if c["body"] else ""))
            try:
                data, ctype, _ = I.fetch(c["url"], method=c["method"], headers=c["headers"], body=c["body"])
            except ValueError as e:
                print("  打不开：" + str(e)[:200])
                continue
            print("  返回 " + (ctype.split(";")[0] or "未知类型") + "，" + str(max(1, len(data) // 1024)) + " KB")
            _probe_json(I, data)
            continue
        try:
            if url:
                data, ctype, final = I.fetch(x)
                print("链接：" + ("跳转到了别的地址" + ("（像是登录页）" if re.search(r"login|signin|sso|cas", final, re.I) else "") if final.rstrip("/") != x.rstrip("/") else "没有跳转") +
                      "；类型 " + (ctype.split(";")[0] or "未知") + "；" + str(max(1, len(data) // 1024)) + " KB；" + ("带了 TA_REPORT_COOKIE" if os.environ.get("TA_REPORT_COOKIE") else "没有设置 TA_REPORT_COOKIE"))
            else:
                data, final = Path(x).read_bytes(), str(Path(x).resolve().parent)
                print("文件：" + str(max(1, len(data) // 1024)) + " KB")
        except (OSError, ValueError) as e:
            print("打不开：" + str(e)[:200])
            continue
        if re.search(r"\.js(\?|$)", final if url else x, re.I):   # 直接给的是页面代码文件：列出里面的接口路径
            js = I.decode_text(data)
            apis = api_paths(js)
            print("  代码里像取报告数据的接口路径（" + str(len(apis)) + " 个）：")
            for p in apis[:60]:
                print("    " + p)
            if not apis:
                print("  这个文件里没有接口路径（出现 “share” " + str(len(re.findall(r"share", js, re.I))) + " 次、“list” " + str(len(re.findall(r"list", js))) +
                      " 次、请求函数 " + str(len(re.findall(r"\b(?:request|axios|fetch|post)\s*\(", js))) + " 处）。接口多半写在别的文件里：对报告链接本身运行 probe，会把页面引用的代码文件都查一遍")
            continue
        if re.match(r"^\s*[\[{]", I.decode_text(data[:200])):
            _probe_json(I, data)
            continue
        text = I.decode_text(data)
        print("  " + I.describe(text).replace("；", "\n  ").replace("。", "\n  "))
        base = lambda s: (urllib.parse.urlparse(s).path.rsplit("/", 1)[-1] or s)[:40]
        ext = [s for s in I.EXT_JS_RE.findall(text) if not I.LIB_JS.search(s)]
        if ext:
            print("  不是常见库的外部脚本：" + "、".join(base(s) for s in ext[:10]))
        fr = [base(s) for s in I.FRAME_RE.findall(text)]
        if fr:
            print("  框架页：" + "、".join(fr[:6]))
        # 单页应用：在它的脚本里找像“报告 / 用例 / 日志”接口的路径，方便找到真正取数据的那个请求。
        # 页面代码常按需加载（xxx.async.js、chunk），这些文件名也在主脚本里，一起取来看
        if url and ext:
            apis, done, todo = [], set(), [urllib.parse.urljoin(final, s) for s in ext[:8]]
            while todo and len(done) < 40:
                u = todo.pop(0)
                if u in done:
                    continue
                done.add(u)
                try:
                    js = I.decode_text(I.fetch(u, timeout=20)[0])
                except ValueError:
                    continue
                apis += api_paths(js)
                # 和报告 / 分享页有关的按需加载文件
                for ch in re.findall(r"""["'`]([\w./-]*?(?:[Ss]hare|[Rr]eport|[Cc]ase|[Ll]og)[\w.-]*\.(?:async|chunk)\.js)["'`]""", js):
                    todo.append(urllib.parse.urljoin(u, ch))
            apis = sorted(dict.fromkeys(apis), key=lambda p: (not re.search(r"task/share", p, re.I), p.lstrip("/").startswith("api"), not re.search(r"share", p, re.I), p))
            print("  查看了 " + str(len(done)) + " 个页面代码文件")
            if apis:
                print("  代码里像取报告数据的接口路径（" + str(len(apis)) + " 个；task/share 的、和拼在它后面的路径片段排前面，最多列 40 个）：")
                for p in apis[:40]:
                    print("    " + p)
                _tap_try(I, x, apis)
        try:
            p = I.parse_many([] if url else [(Path(x).name, data, final)], [x] if url else [])
        except ValueError as e:
            p = {"tables": [], "errors": [str(e)]}
        for t in p["tables"][:5]:
            m = I.guess_mapping(I.columns_of(t["rows"]))
            print("  读到：" + re.sub(r"[^\w\s\[\]（）.]", "", t["path"])[:60] + "，" + str(len(t["rows"])) + " 行；字段 " + ", ".join(I.columns_of(t["rows"])[:12]) +
                  "；自动对应：用例编号=" + (m.get("id") or "无") + "，执行结果=" + (m.get("result") or "无") + "；" + ("像用例列表" if I.case_like(t["rows"]) else "不像用例列表"))
        for e in p["errors"][:3]:
            print("  没读到：" + e.split("：", 1)[-1][:160])


def cmd_report(a):
    st = T.Store(auto_ocr=False)
    r = _run(st, a.run)
    p = st.write_report(r["id"], a.out, _running(8765) or 8765)
    print("分析报告：" + str(p.resolve()))
    if a.open:
        webbrowser.open(p.resolve().as_uri())


def _need_look(c):
    """还要看截图或 AI 补充判断的用例：判定等级是“建议 / 待判断”且没人复核过。"""
    return bool(c.get("queue"))


LOOK_CHECKLIST = ["窗口标题", "弹窗标题和正文（逐字抄，不要翻译、不要概括）", "页面上的红字 / 提示文字（逐字）", "关键按钮是否可用（灰色的写出来）",
                  "当前停在哪个窗口 / 哪一步", "异常画面：黑屏、锁屏、登录页、报错页、白屏"]


def _look_items(st, rid, everything=False):
    """要看截图的用例，按“同一组截图 / 同一报错”合并：每组只看代表那一条，其余写进 same_as。"""
    cs = [c for c in st.analyzed() if c["run"] == rid and c.get("failed") and (everything or _need_look(c))]
    groups = {}
    for c in cs:
        k = (c.get("shotGroup") or {}).get("id") or (c.get("grp") if not (c.get("shots") or c.get("ocrText")) else c["uid"])
        groups.setdefault(k, []).append(c)
    out = []
    for lst in groups.values():
        lst.sort(key=lambda x: x["seq"])
        c = lst[0]
        files = [str((st.ws / "runs" / rid / "shots" / s["file"]).resolve()) for s in c["shots"] + c["shots2"]]
        out.append({"uid": c["uid"], "seq": c["seq"], "case_id": c["id"], "name": c.get("name"), "category": c["final"], "level": c.get("level"),
                    "short": c.get("short"), "rule": E.rule_name(c), "brief": c["auto"]["brief"], "error": (c.get("error") or c.get("stack") or "")[:600],
                    "screenshots": files, "screenshot_in_report": c.get("screenshot") if not files else None,
                    "obs": c.get("obs"), "ai": c.get("ai"), "ocr_text": (c.get("ocrText") or "")[:600] or None, "auto_look": (c.get("seen") or {}).get("summary"),
                    "same_as": [{"uid": x["uid"], "seq": x["seq"], "case_id": x["id"]} for x in lst[1:]]})
    out.sort(key=lambda x: x["seq"])
    return out, len(cs)


def cmd_shots(a):
    """给 AI 看图用：要看的用例（同类只列代表一条）、当前判断、截图完整路径（JSON）。"""
    st = T.Store(auto_ocr=False)
    r = _run(st, a.run)
    out, n = _look_items(st, r["id"], a.all)
    print(json.dumps({"run": r["id"], "system": r.get("system"), "n_cases": n, "n_to_look": len(out), "checklist": LOOK_CHECKLIST, "obs_kinds": E.OBS_KINDS,
                      "categories": {k: v["name"] + "：" + v.get("criteria", "") for k, v in E.CATS.items()}, "cases": out},
                     ensure_ascii=False, indent=1))


def _post(port, path, body):
    req = urllib.request.Request("http://127.0.0.1:" + str(port) + path, data=json.dumps(body).encode("utf-8"), method="POST",
                                 headers={"Content-Type": "application/json", "X-TA": "1"})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as e:
        raise T.UserError(json.loads(e.read() or b"{}").get("error") or str(e))


def cmd_record(a):
    """AI 看图、分析后写入：[{"uid", "obs": {"kind", "text"}, "ai": {"cat", "reason", "quote", "short"}, "group": true}]，写完重新分析、更新报告，打印前后变化。
    "group": true 时同样写给 shots 里 same_as 列出的同组用例（它们没有单独看图，判定等级是“建议”，除非它们自己的截图文字里也有 quote）。
    页面开着时通过页面的服务写入（否则页面保存时会把命令行写的内容覆盖掉）。"""
    items = json.loads(Path(a.file).read_text(encoding="utf-8-sig"))
    items = items.get("items") if isinstance(items, dict) else items
    port = _running(8765)
    st = T.Store(auto_ocr=False)
    finals = lambda: {c["uid"]: c for c in (json.loads(urllib.request.urlopen("http://127.0.0.1:" + str(port) + "/api/state", timeout=120).read())["cases"] if port else st.cases_view())}
    before, at = finals(), time.strftime("%Y-%m-%d %H:%M")
    done, rids = [], set()
    for it in items:
        u = it.get("uid")
        if u not in before or not before[u].get("failed"):
            print("✗ 没有失败用例 " + str(u) + "（用 ta.py shots 查看 uid）")
            continue
        v = {}
        if "obs" in it:
            v["obs"] = dict(it["obs"], by="AI", at=at) if it["obs"] else None
        if "ai" in it:
            v["ai"] = dict(it["ai"], at=at) if it["ai"] else None
        if not v:
            continue
        uids = [u]
        if it.get("group"):
            b = before[u]
            key = (b.get("shotGroup") or {}).get("id")
            uids += [x["uid"] for x in before.values() if x.get("failed") and x["uid"] != u and x.get("run") == b.get("run") and not x.get("reviewed") and not x.get("override")
                     and ((key and (x.get("shotGroup") or {}).get("id") == key) or (not key and x.get("grp") == b.get("grp")))]
        try:
            # 同组的其他用例只写 AI 判断（它们的截图没看过，不写截图观察）
            _post(port, "/api/case", {"uids": [u], "set": v}) if port else st.set_case([u], v)
            if len(uids) > 1 and v.get("ai"):
                g = {"ai": dict(v["ai"], inferred=u)}
                _post(port, "/api/case", {"uids": uids[1:], "set": g}) if port else st.set_case(uids[1:], g)
            done += uids if v.get("ai") else [u]
            rids.add(before[u].get("run"))
        except T.UserError as e:
            print("✗ " + str(before[u]["id"]) + "：" + str(e))
    after = finals()
    name = lambda c: E.CATS[c["final"]]["name"] + "（" + E.LEVELS.get(c.get("level"), "") + "）"
    for u in dict.fromkeys(done):
        b, n = before[u], after[u]
        print(("  " if b["final"] == n["final"] else "→ ") + "No." + str(n["seq"]) + " " + str(n["id"]) + "：" + (name(b) + " → " if b["final"] != n["final"] or b.get("level") != n.get("level") else "不变 ") + name(n))
    print("已写入 " + str(len(set(done))) + " 条" + ("（页面已同步，刷新即可看到）" if port else ""))
    st = T.Store(auto_ocr=False)   # 重新读一遍（页面服务写的内容也在文件里）
    for rid in rids:
        if st.run_of(rid):
            print("分析报告已更新：" + str(st.write_report(rid, None, port or 8765).resolve()))


def cmd_basis(a):
    """页面“判断依据 → 新增依据”里没能自动识别的描述（待转换）：
    ta.py basis              列出来，附上分类标准和写法，AI 照着转成规则
    ta.py basis apply x.json 写回：[{"id": "B2", "lexicon": {"text", "cat", "level", "system", "short"}} | {"id", "custom": {...}} | {"id", "reject": "原因"}]"""
    port = _running(8765)
    if a.action == "apply":
        if not a.file:
            raise T.UserError("用法：ta.py basis apply 转换结果.json")
        items = json.loads(Path(a.file).read_text(encoding="utf-8-sig"))
        items = items.get("items") if isinstance(items, dict) else items
        r = _post(port, "/api/basis/apply", {"items": items, "by": "AI"}) if port else T.Store(auto_ocr=False).basis_apply(items, "AI")
        for e in r.get("errors") or []:
            print("✗ " + e)
        print("已写入 " + str(len(r.get("done") or [])) + " 条：" + "、".join(r.get("done") or []) + ("；" + str(r.get("changed", 0)) + " 条用例分类有变化" if r.get("done") else "") +
              ("（页面已同步）" if port and r.get("done") else ""))
        bad = [x for x in r.get("corrections") or [] if not x.get("ok")]
        if bad:
            print("✗ 纠错样本有 " + str(len(bad)) + " 条没判对，请检查刚加的规则是否太宽")
        return
    st = T.Store(auto_ocr=False)
    pend = [x for x in st.doc.get("requests") or [] if x.get("status") == "pending"]
    print(json.dumps({
        "pending": [{k: x.get(k) for k in ("id", "text", "by", "at", "missing")} for x in pend],
        "how": "逐条读描述，能确定“原文 → 分类”的写 lexicon（text 照抄描述里的系统原文，至少 6 个字；可用 re: 模糊匹配；level 是 confirm 直接确认 / suggest 建议，"
               "Valid_Change、PreventProdIncident 只能 suggest；system 写 NBS / LAS / Smart / Claims 或留空）；要多个条件才能判断的写 custom（格式同 config/rules.json 的 custom）；"
               "描述本身不清楚、转不了的写 reject 并说明原因。存成 json 后运行 ta.py basis apply 文件。不要猜原文。",
        "categories": {k: v["name"] + "：" + v.get("criteria", "") for k, v in E.CATS.items()}, "systems": E.SYSTEMS,
        "example": [{"id": "B2", "lexicon": {"text": "Policy is being edited by batch", "cat": "Data-Issue", "level": "confirm", "system": "LAS", "short": "批处理锁单"}},
                    {"id": "B3", "reject": "描述里没有系统提示原文，也没有说判为哪一类"}],
    }, ensure_ascii=False, indent=1))
    if not pend:
        print("没有待转换的新增依据")


def cmd_triage(a):
    """一条命令：导入 → 识别截图文字 → 分析 → 生成报告 → 后台打开页面 → 打印结论和 AI 待看清单。"""
    st = T.Store(auto_ocr=False)
    info = {"name": a.name or "", "plan": a.plan or "", "device": a.device or "", "env": a.env or "", "system": a.system or ""}
    res = st.import_paths(list(a.files), info, a.tap)
    print(res["msg"])
    print(st.ocr_sync())
    rid = res["run"]
    a.run, a.json = rid, False
    cmd_show(a, st)
    p = st.write_report(rid, None, _running(8765) or 8765)
    print("\n分析报告：" + str(p.resolve()))
    pend = [x for x in st.doc.get("requests") or [] if x.get("status") == "pending"]
    if pend:
        print("\n有 " + str(len(pend)) + " 条新增依据还没转成规则（页面上写的描述没能自动识别）：运行 python scripts/ta.py basis 查看并转换")
    out, n = _look_items(st, rid)
    if out:
        print("\n还要看截图的 " + str(n) + " 条，合并后只需看 " + str(len(out)) + " 张代表截图（python scripts/ta.py shots " + rid + " 取完整路径）：")
        for x in out:
            print("  No." + str(x["seq"]) + " " + str(x["case_id"]) + "（" + E.CATS[x["category"]]["name"] + " · " + str(x["short"]) + "）" +
                  ("，同组 " + str(len(x["same_as"])) + " 条：No." + E.seq_ranges(y["seq"] for y in x["same_as"]) if x["same_as"] else "") +
                  ("，没有截图" if not x["screenshots"] else ""))
    else:
        print("\n不需要再看截图：全部失败用例都已确认。")
    if not a.no_open:
        a.port, a.no_browser, a.keep, a.bg = 8765, False, False, True
        try:
            cmd_open(a)
        except T.UserError as e:
            print("✗ " + str(e))


def cmd_ocr(a):
    st = T.Store(auto_ocr=False)
    if a.import_file:
        n = st.import_ocr_doc(json.loads(Path(a.import_file).read_text(encoding="utf-8-sig")))
        print("已导入识别结果，新增 " + str(n) + " 张")
        return
    print(st.ocr_sync())


def cmd_check(a) -> int:
    """规则写法 → 自定义规则 → 纠错样本 → 基准样本。全部通过返回 0。"""
    bad = 0
    try:
        doc = E.load_rule_doc()
    except (ValueError, OSError) as e:
        print("✗ 规则文件读不出来：" + str(e))
        return 1
    base = E.default_rules()
    unknown = [k for k in doc["rules"] if k not in base]
    errs = []
    for k, v in doc["rules"].items():
        if k in base and isinstance(base[k], list):
            if not isinstance(v, list):
                errs.append(k + " 应该是清单")
                continue
            for x in v:
                if isinstance(x, str) and x.startswith("re:"):
                    try:
                        re.compile(x[3:])
                    except re.error as e:
                        errs.append(k + "：模糊匹配写法有误“" + x + "”（" + str(e) + "）")
    errs += ["不认识的规则项 " + k for k in unknown] + E.validate_custom(doc["custom"]) + ["提示词库" + x for x in E.validate_lexicon(doc["teamLexicon"])] + \
        ["默认提示词库" + x for x in E.validate_lexicon(E.default_lexicon())]
    miss = [k for k in (E.ENV, E.DEP, E.POP, E.SCR, E.DATA, E.VC, E.DEF, E.NAI, E.TBD) if k not in E.CATS]
    errs += ["分类文件缺少内置分类 " + k for k in miss]
    if errs:
        bad = 1
        print("✗ 规则写法有问题：")
        for e in errs:
            print("   -", e)
    else:
        print("✓ 规则写法正确（" + str(len(doc["rules"])) + " 项规则，" + str(len(doc["lexicon"])) + " 条提示词，" + str(len(doc["custom"])) + " 条自定义规则，" +
              str(len(E.CATS)) + " 个分类；最近修改："
              + ((doc["changelog"][-1]["at"] + " " + doc["changelog"][-1].get("by", "")) if doc["changelog"] else "无记录") + "）")
    corr = T.read_json(T.CORR_FILE, {"items": []}).get("items") or []
    res = E.test_corrections(corr, doc["rules"], doc["custom"], doc["lexicon"])
    fail = [r for r in res if not r["ok"]]
    cn = lambda k: E.CATS.get(E.norm_cat(k) or "", {}).get("name", str(k))
    if fail:
        bad = 1
        print("✗ 纠错样本：" + str(len(res)) + " 条中 " + str(len(fail)) + " 条没有判对（可在页面“配置 → 判断依据 → 纠错样本”里一键采纳候选规则）")
        for r in fail:
            print("   - " + r["id"] + "：应为 " + cn(r["expect"].get("category")) + (" / " + r["expect"]["rule"] if r["expect"].get("rule") else "")
                  + "，现在判为 " + cn(r["got"]["category"]) + " / " + r["got"]["rule"] + "（" + r["got"]["brief"] + "）")
    else:
        print("✓ 纠错样本：" + str(len(res)) + " 条全部判对")
    sys.path.insert(0, str(E.ROOT / "evals"))
    import check_consistency
    n, errs = check_consistency.run()
    if errs:
        bad = 1
        print("✗ 基准样本：" + str(len(errs)) + " 处和标准答案不同（判断逻辑被改动了）：")
        for e in errs[:20]:
            print("   -", e)
        print("   确认是有意的改进后运行 python evals/check_consistency.py --update")
    else:
        print("✓ 基准样本：" + str(n) + " 项与标准答案相同")
    print("全部通过" if not bad else "有问题，请先处理再使用")
    return bad


def main():
    ap = argparse.ArgumentParser(description="测试分析助手")
    sp = ap.add_subparsers(dest="cmd")
    p = sp.add_parser("open")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--no-browser", action="store_true")
    p.add_argument("--keep", action="store_true", help="页面关闭后也不自动退出")
    p.add_argument("--bg", action="store_true", help="在后台启动后立即返回（给 AI 用）")
    sp.add_parser("shortcut")
    for name in ("analyze", "triage"):
        p = sp.add_parser(name)
        p.add_argument("files", nargs="*")
        p.add_argument("--tap", help="TAP 执行记录的 logId，多个用逗号隔开（接口地址在 config/tap.json）")
        for k in ("name", "plan", "device", "env", "system") + (("rerun-of",) if name == "analyze" else ()):
            p.add_argument("--" + k)
        if name == "triage":
            p.add_argument("--no-open", action="store_true", help="不打开页面")
    sp.add_parser("list")
    p = sp.add_parser("show")
    p.add_argument("run", nargs="?")
    p.add_argument("--json", action="store_true")
    p = sp.add_parser("export")
    p.add_argument("run", nargs="?")
    p.add_argument("--out")
    p = sp.add_parser("probe", help="排查报告读不到用例：只输出结构和统计，不含用例内容")
    p.add_argument("targets", nargs="+")
    p = sp.add_parser("report")
    p.add_argument("run", nargs="?")
    p.add_argument("--out")
    p.add_argument("--open", action="store_true", help="生成后用浏览器打开")
    p = sp.add_parser("shots")
    p.add_argument("run", nargs="?")
    p.add_argument("--all", action="store_true", help="包括规则已确认的用例")
    p = sp.add_parser("record")
    p.add_argument("file")
    p = sp.add_parser("ocr")
    p.add_argument("--import", dest="import_file")
    p = sp.add_parser("tap", help="TAP 接口：tap setup 从浏览器复制的 cURL 配置；tap <logId> 检查能不能用")
    p.add_argument("log_ids", nargs="?", help="执行记录的 logId，多个用逗号隔开；写 setup 表示从浏览器复制的 cURL 配置接口")
    p.add_argument("more", nargs="?", help="tap setup 时可选：用来试的 logId（默认用 cURL 里那个）")
    p.add_argument("--file", help="tap setup：从文件读 cURL（默认读剪贴板）；用完请删掉这个文件")
    p.add_argument("-y", "--yes", action="store_true", help="tap setup：不再询问，直接把凭证存成环境变量")
    p = sp.add_parser("basis", help="新增依据：列出待转换的描述，或写回转换结果")
    p.add_argument("action", nargs="?", choices=["list", "apply"], default="list")
    p.add_argument("file", nargs="?")
    sp.add_parser("check")
    a = ap.parse_args()
    fn = {"open": cmd_open, "shortcut": cmd_shortcut, "analyze": cmd_analyze, "triage": cmd_triage, "list": cmd_list, "show": cmd_show, "export": cmd_export,
          "report": cmd_report, "probe": cmd_probe, "shots": cmd_shots, "record": cmd_record, "ocr": cmd_ocr, "basis": cmd_basis, "tap": cmd_tap, "check": cmd_check}.get(a.cmd or "open")
    if not a.cmd:
        a.port, a.no_browser, a.keep, a.bg = 8765, False, False, False
    if (a.cmd or "open") in ("open", "analyze", "triage", "report", "record", "check"):
        # 先说清楚跑的是哪一份 skill：电脑上有旧副本时，页面和报告会是旧样式
        print("测试分析助手 v" + E.SKILL_VERSION + " · " + str(E.ROOT.resolve()))
        bad = E.asset_problems()
        if bad:
            print("✗ " + E.asset_hint(bad))
            if a.cmd == "check":
                print("有问题，请先处理再使用")
                return 1
    try:
        return fn(a) or 0
    except T.UserError as e:
        print("✗ " + str(e))
        return 1


if __name__ == "__main__":
    sys.exit(main())
