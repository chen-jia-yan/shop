# 可交互的审核页：只在本机 127.0.0.1 上开一个服务，全程只有一个。
# 页面里逐条确认“交付 / 不交付”，最后点按钮生成 交付文档.docx / .xlsx。
import sys, json, time, pathlib, subprocess, webbrowser, urllib.request
from http.server import HTTPServer, BaseHTTPRequestHandler
from common import read_json, write_json, log, VERSION

HOST = "127.0.0.1"
PORTS = range(8765, 8776)
INFO = pathlib.Path.home() / ".pdfcmp" / "server.json"
LAST = pathlib.Path.home() / ".pdfcmp" / "last.json"


def _ping(port, timeout=0.6):
    try:
        with urllib.request.urlopen(f"http://{HOST}:{port}/api/ping", timeout=timeout) as r:
            o = json.loads(r.read().decode("utf-8"))
            return o.get("version") if o.get("app") == "pdfcmp" else False
    except Exception:
        return False


def running():
    """已经开着的审核服务的端口；没有就返回 None。"""
    info = read_json(INFO, {})
    p = info.get("port")
    return p if p and _ping(p) else None


def _out():
    o = read_json(LAST, {}).get("out")
    return pathlib.Path(o) if o else None


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype="text/html; charset=utf-8"):
        b = body if isinstance(body, bytes) else body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(b)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(b)

    def _json(self, o, code=200):
        self._send(code, json.dumps(o, ensure_ascii=False), "application/json; charset=utf-8")

    def _state(self):
        out = _out()
        if not out:
            return None, None
        return out, read_json(out / ".pdfcmp" / "state.json")

    def do_GET(self):
        _last[0] = time.time()
        import export
        if self.path == "/api/ping":
            return self._json(dict(app="pdfcmp", version=VERSION))
        out, st = self._state()
        if self.path.startswith("/shots/"):
            if not out:
                return self._send(404, "")
            name = pathlib.Path(self.path[len("/shots/"):].split("?")[0]).name     # 只允许取 shots 文件夹里的文件名
            f = out / ".pdfcmp" / "shots" / name
            return self._send(200, f.read_bytes(), "image/png") if f.exists() else self._send(404, "")
        if self.path in ("/", "/index.html"):
            if not st:
                return self._send(200, "<meta charset='utf-8'><p>还没有对比结果，先运行 run。</p>")
            return self._send(200, export.render_html(st, out, interactive=True))
        self._send(404, "")

    def do_POST(self):
        _last[0] = time.time()
        if self.path == "/api/stop":
            self._json(dict(ok=True))
            import threading
            threading.Thread(target=self.server.shutdown, daemon=True).start()
            return
        import ai, export
        out, st = self._state()
        if not st:
            return self._json(dict(ok=False, msg="还没有对比结果"), 400)
        n = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(n).decode("utf-8") or "{}") if n else {}
        if self.path == "/api/decide":
            ids = {g["id"] for g in st["diffs"]}
            dec = {i: v for i, v in (body.get("human") or {}).items() if i in ids and v in ("include", "exclude", "")}
            hm = st.setdefault("edits", {}).setdefault("human", {})
            for i, v in dec.items():
                if v:
                    hm[i] = v
                else:
                    hm.pop(i, None)
            st["confirmed"] = False
            write_json(out / ".pdfcmp" / "state.json", st)
            return self._json(dict(ok=True))
        if self.path == "/api/generate":
            return self._json(export.generate(st, out))
        self._json(dict(ok=False), 404)


IDLE_MIN = 120      # 审核页 2 小时没人访问，服务自己退出，不会一直挂在后台
LOG = pathlib.Path.home() / ".pdfcmp" / "server.log"
_last = [time.time()]


def serve():
    """后台运行审核服务（由 open 在后台启动，不开终端窗口）。已有一个在跑就不再开。"""
    if sys.stdout is None or sys.stderr is None:      # pythonw 下没有控制台：输出写日志
        LOG.parent.mkdir(parents=True, exist_ok=True)
        sys.stdout = sys.stderr = open(LOG, "a", encoding="utf-8")
    import threading
    p = running()
    if p and _ping(p) == VERSION:
        log(f"审核服务已经在运行：http://{HOST}:{p}/  （不再另开）")
        return
    for port in PORTS:
        try:
            srv = HTTPServer((HOST, port), H)
        except OSError:
            continue
        write_json(INFO, dict(port=port, at=time.time()))
        log(f"policy-pdf-compare 审核页：http://{HOST}:{port}/（只在本机可访问，{IDLE_MIN} 分钟没人访问自动退出）")

        def idle():
            while True:
                time.sleep(30)
                if time.time() - _last[0] > IDLE_MIN * 60:
                    srv.shutdown(); return
        threading.Thread(target=idle, daemon=True).start()
        try:
            srv.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            srv.server_close()
            write_json(INFO, {})
        return
    log("✗ 8765–8775 端口都被占用了，请关掉占用的程序再试")


def _spawn():
    """在后台启动 serve：不开终端窗口，不占用当前终端，输出写到 ~/.pdfcmp/server.log。"""
    main = str(pathlib.Path(__file__).resolve().parent)
    LOG.parent.mkdir(parents=True, exist_ok=True)
    lf = open(LOG, "a", encoding="utf-8")
    if sys.platform.startswith("win"):
        exe = pathlib.Path(sys.executable)
        pw = exe.with_name("pythonw.exe")           # pythonw 不带控制台窗口
        flags = 0x00000008 | 0x00000200 | 0x08000000  # DETACHED_PROCESS | NEW_PROCESS_GROUP | CREATE_NO_WINDOW
        subprocess.Popen([str(pw if pw.exists() else exe), main, "serve"], creationflags=flags,
                         stdin=subprocess.DEVNULL, stdout=lf, stderr=lf, close_fds=True)
    else:
        subprocess.Popen([sys.executable, main, "serve"], start_new_session=True,
                         stdin=subprocess.DEVNULL, stdout=lf, stderr=lf, close_fds=True)


def open_page(browser=True):
    """打开审核页：已有服务就直接用；没有就在后台启动一个（只会有一个），再打开浏览器。全自动，不需要用户操作终端。"""
    p = running()
    if p and _ping(p) != VERSION:        # 后台还是旧版本的服务（skill 更新过）：先停掉，换成新版
        stop()
        time.sleep(1)
        p = running()
    if not p:
        _spawn()
        for _ in range(60):
            time.sleep(0.25)
            p = running()
            if p:
                break
    if not p:
        log(f"✗ 审核服务没起来，详情见 {LOG}")
        return None
    url = f"http://{HOST}:{p}/"
    if browser:
        webbrowser.open(url)
    log(f"审核页已打开：{url}（后台运行，{IDLE_MIN} 分钟没人访问自动退出；要马上关掉可运行 stop）")
    return url


def stop():
    p = running()
    if not p:
        log("审核服务没有在运行")
        return
    try:
        urllib.request.urlopen(urllib.request.Request(f"http://{HOST}:{p}/api/stop", data=b"{}", method="POST"), timeout=2)
    except Exception:
        pass
    log("审核服务已停止")
