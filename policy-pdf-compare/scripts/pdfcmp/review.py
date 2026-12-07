# 审核页：本机网页（只监听 127.0.0.1），人工逐条确认 → 一键生成 Word / Excel。
# python <T> review [--out 输出文件夹]      打开审核页（关掉终端窗口就停止）
# 同一个页面也会存一份静态的 差异汇总.html（只能看，不能确认 / 生成）。
import json, time, html, threading, pathlib, webbrowser, os, sys
from http.server import HTTPServer, BaseHTTPRequestHandler
from common import read_json, write_json, log, VERSION
import ai, export, shots

LOCK = threading.Lock()


def _slim_shot(sh):
    out = {}
    for side in ("old", "new"):
        s = (sh or {}).get(side) or {}
        out[side] = dict(png=s.get("png"), page=s.get("page"), note=s.get("note") or "",
                         full=[f["png"] for f in (s.get("full") or [])])
    return out


def data(state, interactive):
    E = state.get("edits", {})
    human, note, J = E.get("human", {}), E.get("note", {}), E.get("judge", {})
    inc, out = ai.final_list(state)
    outw = {g["id"]: w for g, w in out}
    by = {g["id"]: g for g in state["diffs"]}
    absorbed = {m["id"]: g["id"] for g in inc for m in g.get("merged", [])}
    rows = []
    for g in inc + [g for g, _ in out]:
        o = g["occ"][0]
        t, d, src = export.texts(state, g)
        rows.append(dict(id=g["id"], no=g["no"], kind=g["kind"], cat=g["cat"], cases=g["cases"], n_cases=g["n_cases"],
                         suggest="out" if g["id"] in outw else "in", why=outw.get(g["id"], ""), human=human.get(g["id"], ""),
                         note=note.get(g["id"], ""), title=t, desc=d, src=src, section=o.get("section") or "",
                         pages_old=o["pages_old"][:6], pages_new=o["pages_new"][:6],
                         parts=[dict(old=p["old"][:400], new=p["new"][:400]) for p in o["parts"][:30]],
                         merged=[dict(no=m["no"], pages_old=m["occ"][0]["pages_old"][:3], pages_new=m["occ"][0]["pages_new"][:3],
                                      parts=[dict(old=p["old"][:200], new=p["new"][:200]) for p in m["occ"][0]["parts"][:3]]) for m in g.get("merged", [])],
                         cover=export._cover_lines(state, g), covered_by=by[g["covered_by"]]["no"] if g.get("covered_by") in by else "",
                         ai=("" if g["id"] not in J else ("AI：是真变化" if J[g["id"]].get("real") is not False else "AI：不是真变化 · " + J[g["id"]].get("reason", ""))),
                         shot_flag=str(E.get("shot_ok", {}).get(g["id"])) if E.get("shot_ok", {}).get(g["id"]) not in (None, True) else "",
                         pairs=[dict(label=lab, **_slim_shot(sh)) for lab, sh in export.pairs_of(state, g)],
                         extra=len(E.get("extra", {}).get(g["id"], []))))
    man = state.get("built") or {}
    return dict(version=state["version"], interactive=interactive, cases=state["cases"], checks_ok=all(c["ok"] for c in state["checks"].values()),
                rows=rows, built=man, ai_progress=ai.progress(state))


def _save(out, state):
    write_json(pathlib.Path(out) / ".pdfcmp" / "state.json", state)


def act(state, req):
    """页面上的每个操作。返回错误信息（没有错误返回 ""）。会直接改 state['edits']。"""
    E = state.setdefault("edits", {})
    ids = {g["id"] for g in state["diffs"]}
    i = req.get("id")
    a = req.get("action")
    if a in ("include", "exclude", "reset", "note", "text", "attach", "detach") and i not in ids:
        return "找不到这一条（可能已经重新对比过，刷新页面）"
    if a in ("include", "exclude"):
        E.setdefault("human", {})[i] = a
    elif a == "reset":
        E.setdefault("human", {}).pop(i, None)
    elif a == "note":
        E.setdefault("note", {})[i] = str(req.get("note", ""))[:1000]
    elif a == "text":
        for k in ("title", "desc"):
            if k in req:
                E.setdefault(k, {})[i] = str(req[k])[:4000]
        E.setdefault("text_src", {})[i] = "人工"
    elif a == "accept_all":            # 把“建议交付、还没确认”的全部确认
        human = E.setdefault("human", {})
        inc, _ = ai.final_list(state)
        for g in inc:
            human.setdefault(g["id"], "include")
    elif a == "attach":
        g = next(x for x in state["diffs"] if x["id"] == i)
        c = str(g["occ"][0]["case"])
        po, pn = state.get("files", {}).get(c, [None, None])
        if not po:
            return "找不到这个 case 的 PDF 路径，请重新运行 run"
        try:
            p_old = int(req["old"]) if str(req.get("old", "")).strip() else None
            p_new = int(req["new"]) if str(req.get("new", "")).strip() else None
        except ValueError:
            return "页码要写数字"
        if not p_old and not p_new:
            return "至少写一边的页码"
        lst = E.setdefault("extra", {}).setdefault(i, [])
        stem = f"{i}_x{int(time.time() * 1000) % 10 ** 9}"
        sh = shots.attach(po, pn, p_old, p_new, pathlib.Path(req["_shot_dir"]), stem)
        bad = [s["note"] for s in sh.values() if s.get("png") is None and "没有第" in s.get("note", "")]
        if bad:
            return "；".join(bad)
        lst.append(dict(label=str(req.get("label") or f"Added screenshot: old p.{p_old or '-'} | new p.{p_new or '-'}")[:200], shot=sh))
    elif a == "detach":
        lst = E.get("extra", {}).get(i, [])
        k = int(req.get("k", -1))
        if 0 <= k < len(lst):
            lst.pop(k)
    else:
        return "不认识的操作"
    return ""


def build(state, out):
    """生成 交付文档.docx / .xlsx：只写“确认交付”的。返回 (错误, 结果)。"""
    out = pathlib.Path(out)
    if not all(c["ok"] for c in state["checks"].values()):
        return "自检没通过，这批结果不能用（运行 diag 发给维护者）", None
    items, pending, rest = export.deliver(state)
    if not items:
        return "还没有确认交付的 Difference：先在列表里点“确认交付”", None
    sd = out / ".pdfcmp" / "shots"
    tmp_docx, tmp_xlsx = out / "交付文档.docx.tmp", out / "交付文档.xlsx.tmp"
    try:
        export.write_docx(state, tmp_docx, sd, items)
        export.write_xlsx(state, tmp_xlsx, items, pending, rest)
        tmp_docx.replace(out / "交付文档.docx")
        tmp_xlsx.replace(out / "交付文档.xlsx")
    except PermissionError:
        return "交付文档.docx / .xlsx 正在 Word / Excel 里打开着，关掉再生成", None
    state["built"] = dict(at=time.strftime("%Y-%m-%d %H:%M:%S"), n=len(items), pending=len(pending),
                          ids=[g["id"] for g in items], docx=str(out / "交付文档.docx"), xlsx=str(out / "交付文档.xlsx"))
    write_json(out / ".pdfcmp" / "manifest.json", dict(final=True, by="review", **state["built"]))
    return "", state["built"]


def write_static(state, out):
    pathlib.Path(out, "差异汇总.html").write_text(page(state, False), encoding="utf-8")


def page(state, interactive):
    js = json.dumps(data(state, interactive), ensure_ascii=False).replace("</", "<\\/")
    return PAGE.replace("__DATA__", js)


class _H(BaseHTTPRequestHandler):
    out = None

    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype="application/json; charset=utf-8"):
        b = body if isinstance(body, bytes) else body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(b)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(b)

    def _state(self):
        return read_json(pathlib.Path(self.out) / ".pdfcmp" / "state.json")

    def do_GET(self):
        if not self._local():
            return self._send(403, "{}")
        p = self.path.split("?")[0]
        if p in ("/", "/index.html"):
            with LOCK:
                st = self._state()
            return self._send(200, page(st, True), "text/html; charset=utf-8")
        if p.startswith("/.pdfcmp/shots/"):
            name = pathlib.Path(p).name
            f = pathlib.Path(self.out) / ".pdfcmp" / "shots" / name
            if name.endswith(".png") and f.is_file():
                return self._send(200, f.read_bytes(), "image/png")
        self._send(404, "{}")

    def _local(self):
        return self.headers.get("Host") == f"127.0.0.1:{self.server.server_port}"

    def do_POST(self):
        if not self._local():
            return self._send(403, json.dumps(dict(err="只接受本机审核页的请求")))
        if self.headers.get("Origin") not in (None, f"http://127.0.0.1:{self.server.server_port}"):
            return self._send(403, json.dumps(dict(err="只接受本机审核页的请求")))
        try:
            req = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        except ValueError:
            return self._send(400, json.dumps(dict(err="请求格式不对")))
        with LOCK:
            st = self._state()
            res, err = None, ""
            if self.path == "/api/act":
                req["_shot_dir"] = str(pathlib.Path(self.out) / ".pdfcmp" / "shots")
                err = act(st, req)
            elif self.path == "/api/build":
                err, res = build(st, self.out)
            elif self.path == "/api/open":
                if hasattr(os, "startfile"):
                    os.startfile(str(self.out))
            else:
                return self._send(404, "{}")
            if not err:
                _save(self.out, st)
                write_static(st, self.out)
            self._send(200, json.dumps(dict(err=err, res=res, data=data(st, True)), ensure_ascii=False))


def serve(out, open_browser=True):
    _H.out = str(out)
    srv = HTTPServer(("127.0.0.1", 0), _H)
    url = f"http://127.0.0.1:{srv.server_port}/"
    log(f"审核页：{url}")
    log("（只在本机打开，别人访问不到。核对完、生成交付文档后，关掉这个窗口或按 Ctrl+C 停止）")
    if open_browser:
        threading.Timer(0.5, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        log("审核页已停止")
    finally:
        srv.server_close()


PAGE = r"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>保单 PDF 差异审核</title>
<style>
:root{--bg:#f4f6f9;--line:#e3e8ef;--line2:#eef1f5;--ink:#1d2533;--ink2:#4c5667;--mu:#8b94a3;--acc:#2a6fd6;--accb:#eaf2fd;--bad:#c4302b;--ok:#1e7b3c;--okb:#e8f5ec;
--mono:"Cascadia Mono",Consolas,"SF Mono",Menlo,monospace;--sans:"Microsoft YaHei","PingFang SC","Segoe UI",sans-serif}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:12.5px/1.55 var(--sans)}
header{display:flex;align-items:center;gap:12px;padding:10px 18px;background:#fff;border-bottom:1px solid var(--line);position:sticky;top:0;z-index:5}
header h1{font-size:15px;margin:0;font-weight:600}.sp{flex:1}.hint{color:var(--mu)}
.btn{font:inherit;border:1px solid var(--line);background:#fff;border-radius:4px;padding:4px 12px;color:var(--ink2);cursor:pointer}
.btn:hover{border-color:var(--acc);color:var(--acc)}.btn.pri{background:var(--acc);border-color:var(--acc);color:#fff}.btn.sm{padding:1px 8px;font-size:11.5px}
.btn.ok{background:var(--ok);border-color:var(--ok);color:#fff}.btn.no{color:var(--bad);border-color:#f1c4c2}.btn[disabled]{opacity:.45;cursor:default}
.stats{display:flex;margin:12px 18px;background:#fff;border:1px solid var(--line);border-radius:6px;flex-wrap:wrap}
.st{padding:8px 16px;border-right:1px solid var(--line2)}.st:last-child{border-right:0}
.st b{display:block;font-size:18px;font-family:var(--mono);font-weight:600}.st span{color:var(--mu)}
.warn{margin:0 18px 10px;background:#fdf6ec;border:1px solid #faecd8;color:#8a5a00;border-radius:4px;padding:6px 10px}
.okm{margin:0 18px 10px;background:var(--okb);border:1px solid #bfe0c9;color:var(--ok);border-radius:4px;padding:6px 10px}
.tabs{display:flex;gap:2px;margin:0 18px;border-bottom:1px solid var(--line)}
.tab{padding:7px 14px;cursor:pointer;color:var(--ink2);border-bottom:2px solid transparent;margin-bottom:-1px}
.tab.on{color:var(--acc);border-color:var(--acc);font-weight:600}.tab i{font-style:normal;font-family:var(--mono);background:var(--line2);border-radius:8px;padding:0 6px;margin-left:4px;font-size:11px}
.view{margin:12px 18px 60px}
.main{display:grid;grid-template-columns:minmax(230px,20fr) minmax(0,80fr);gap:12px}
.panel{background:#fff;border:1px solid var(--line);border-radius:6px;min-width:0}
.chips{display:flex;gap:6px;padding:8px 12px;border-bottom:1px solid var(--line2);flex-wrap:wrap;align-items:center}
.chip{border:1px solid var(--line);border-radius:12px;padding:1px 9px;cursor:pointer;color:var(--ink2);background:#fff;font-size:11.5px}
.chip.on{background:var(--accb);border-color:#b9d3f6;color:var(--acc)}
.list{max-height:calc(100vh - 250px);overflow:auto}
.ty{padding:8px 12px;border-bottom:1px solid var(--line2);cursor:pointer;border-left:3px solid transparent}
.ty:hover{background:#f8fafd}.ty.on{background:var(--accb);border-left-color:var(--acc)}
.ty-h{display:flex;align-items:center;gap:4px 6px;flex-wrap:wrap}.ty-h .no{font-family:var(--mono);color:var(--mu);font-size:11px}
.ty-h .t{font-weight:600;flex-basis:100%;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.ty .ex{margin-top:2px;font-size:11px;color:var(--mu);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.tag{font-size:10px;border:1px solid var(--line);border-radius:3px;padding:0 4px;color:var(--mu)}
.tag.in{color:var(--ok);border-color:#bfe0c9;background:var(--okb)}.tag.out{color:var(--bad);border-color:#f1c4c2;background:#fdf2f1}.tag.wait{color:#b26a00;border-color:#f2d9a8;background:#fff8ea}
.det{padding:12px 16px}.bar{display:flex;gap:8px;align-items:center;flex-wrap:wrap;padding:8px 10px;margin:-2px 0 10px;background:#f8fafd;border:1px solid var(--line2);border-radius:4px;position:sticky;top:46px;z-index:3}
.det input.ti{font:600 14px var(--sans);border:1px solid transparent;border-radius:4px;padding:3px 6px;width:100%;color:var(--ink)}
.det input.ti:hover,.det input.ti:focus,.det textarea:focus,.det input.nt:focus{border-color:var(--line);outline:0}
.det textarea{width:100%;font:inherit;border:1px solid var(--line);border-radius:4px;padding:5px 8px;resize:vertical}
.det input.nt,.pg{font:inherit;border:1px solid var(--line);border-radius:4px;padding:2px 6px}
.sec{margin-top:12px}.sec h4{margin:0 0 6px;font-size:12px;color:var(--ink2);font-weight:600}
.vt{width:100%;border-collapse:collapse;font-size:12px;border:1px solid var(--line)}.vt td,.vt th{border-top:1px solid var(--line2);padding:4px 8px;vertical-align:top;text-align:left}
.vt th{background:#f6f8fb;color:var(--mu);font-weight:500;font-size:11px}.vt td{font-family:var(--mono);word-break:break-word;width:50%}
del{background:#f8c9c9;text-decoration:none;color:#b4232a;border-radius:2px}ins{background:#bfe6c9;text-decoration:none;color:#1e7b3c;border-radius:2px}
.shots2{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:8px;margin-bottom:10px}
.shot{border:1px solid var(--line);border-radius:4px;overflow:hidden;min-width:0;background:#fff}.shot img{display:block;width:100%;cursor:zoom-in}
.shot .cap{padding:3px 8px;background:#f6f8fb;font-size:11px;color:var(--mu);border-bottom:1px solid var(--line2)}
.noshot{padding:16px;color:var(--mu);background:#fafbfc}
.lab{font-size:11.5px;color:var(--ink2);margin:6px 0 4px}
.zoom{position:fixed;inset:0;background:#000c;z-index:20;overflow:auto;cursor:zoom-out;display:flex;justify-content:center;padding:20px}.zoom img{max-width:none;width:min(1100px,96vw);height:auto;align-self:flex-start}
table.t{width:100%;border-collapse:collapse;background:#fff;border:1px solid var(--line)}
table.t th,table.t td{border-bottom:1px solid var(--line2);padding:5px 8px;text-align:left;vertical-align:top}
table.t th{background:#f6f8fb;color:var(--ink2);font-weight:500}table.t td.m{font-family:var(--mono);font-size:11.5px;word-break:break-word}
.ro .act{display:none!important}
@media(max-width:900px){.main{grid-template-columns:minmax(0,1fr)}}
</style></head><body>
<header><h1>保单 PDF 差异审核</h1><span class="hint" id="meta"></span><span class="sp"></span>
<span class="act" id="hb"></span></header>
<div class="stats" id="stats"></div><div id="msgs"></div>
<div class="tabs" id="tabs"></div>
<div class="view" id="v-main"><div class="main"><div class="panel"><div class="chips" id="lf"></div><div class="list" id="list"></div></div><div class="panel det" id="det"></div></div></div>
<script>
let D=__DATA__;
const $=s=>document.querySelector(s),esc=s=>String(s==null?"":s).replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"})[c]);
const RO=!D.interactive;if(RO)document.body.classList.add("ro");
let tab="cand",flt="all",cur=null,msg="",msgOk=false;
const SH=n=>".pdfcmp/shots/"+encodeURIComponent(n);
const state=r=>r.human==="include"?"in":r.human==="exclude"?"out":"wait";
const SN={in:"确认交付",out:"不交付",wait:"待确认"};
const cand=()=>D.rows.filter(r=>r.suggest==="in"||r.human==="include");
const other=()=>D.rows.filter(r=>!(r.suggest==="in"||r.human==="include"));
async function post(url,body){
  if(RO){alert("这是静态页面，只能看。要确认和生成 Word，请在终端运行 review 命令打开审核页。");return null}
  try{const r=await fetch(url,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body||{})});const j=await r.json();
    if(j.data)D=j.data;msg=j.err||"";msgOk=false;return j}catch(e){msg="审核页的服务没在运行（终端窗口是不是关了？）重新运行 review 命令";return null}
}
async function act(id,action,extra){await post("/api/act",Object.assign({id,action},extra||{}));render()}
function head(){
  const C=cand(),n=s=>C.filter(r=>state(r)===s).length;
  $("#meta").textContent=D.cases.length+" 个 case · 工具 "+D.version+(RO?" · 静态页面（只能看）":"");
  $("#stats").innerHTML=`<div class="st"><b>${C.length}</b><span>建议交付</span></div><div class="st"><b style="color:var(--ok)">${n("in")}</b><span>已确认交付</span></div>
   <div class="st"><b style="color:#b26a00">${n("wait")}</b><span>待确认</span></div><div class="st"><b style="color:var(--bad)">${n("out")}</b><span>确认不交付</span></div>
   <div class="st"><b>${other().length}</b><span>没放进交付的（已过滤 / 已归入 / AI 判定）</span></div>`;
  const m=[];if(!D.checks_ok)m.push(`<div class="warn">自检没通过：这批对比结果不能用，请运行 diag 发给维护者</div>`);
  if(msg)m.push(`<div class="${msgOk?"okm":"warn"}">${msg}</div>`);
  if(D.built&&D.built.at)m.push(`<div class="okm">上次生成：${esc(D.built.at)} · ${D.built.n} 条 Difference · ${esc(D.built.docx)}</div>`);
  $("#msgs").innerHTML=m.join("");
  $("#hb").innerHTML=`<button class="btn" id="acc">剩余 ${n("wait")} 条全部确认交付</button> <button class="btn pri" id="bld">生成 Word / Excel（${n("in")} 条）</button>`+(D.built&&D.built.at?` <button class="btn" id="opn">打开文件夹</button>`:"");
  if(!RO){$("#acc").onclick=async()=>{if(!n("wait"))return;if(confirm("把剩下 "+n("wait")+" 条“待确认”全部标成确认交付？\n建议逐条看完截图再确认。"))await act(null,"accept_all")};
   $("#bld").onclick=async()=>{const w=n("wait");if(w&&!confirm("还有 "+w+" 条没确认，不会写进 Word（会列在 Excel 的 Not delivered 里）。继续生成？"))return;
     const j=await post("/api/build");if(j&&!j.err){msg="已生成："+esc(j.res.docx)+"　和　"+esc(j.res.xlsx);msgOk=true}render()};
   if($("#opn"))$("#opn").onclick=()=>post("/api/open")}
  $("#tabs").innerHTML=[["cand","Difference",cand().length],["other","没放进交付的",other().length]].map(([k,t,c])=>`<div class="tab ${k===tab?"on":""}" data-t="${k}">${t}<i>${c}</i></div>`).join("");
  document.querySelectorAll(".tab").forEach(e=>e.onclick=()=>{tab=e.dataset.t;flt="all";cur=null;render()});
}
function rowsNow(){
  if(tab==="cand")return cand().filter(r=>flt==="all"||state(r)===flt);
  return other().filter(r=>flt==="all"||(flt==="cov"?r.covered_by:flt==="ai"?r.why.startsWith("AI"):flt==="flt"?r.why.startsWith("已过滤"):flt==="hum"?r.human:true));
}
function list(){
  const L=rowsNow();
  if(!L.find(r=>r.id===cur))cur=(L[0]||{}).id;
  const F=tab==="cand"?[["all","全部"],["wait","待确认"],["in","已确认交付"],["out","不交付"]]:[["all","全部"],["cov","已归入版本号 / 整页"],["flt","已过滤"],["ai","AI 判定不是真变化"],["hum","人工移出"]];
  $("#lf").innerHTML=F.map(([k,t])=>`<span class="chip ${flt===k?"on":""}" data-f="${k}">${t}</span>`).join("")+`<span class="hint">↑↓ 切换${RO?"":"　Y 确认　N 不交付"}</span>`;
  document.querySelectorAll("#lf .chip").forEach(e=>e.onclick=()=>{flt=e.dataset.f;cur=null;render()});
  $("#list").innerHTML=L.map(r=>{const s=state(r);const p0=(r.parts[0]||{});
    return `<div class="ty ${r.id===cur?"on":""}" data-id="${r.id}"><div class="ty-h"><span class="no">${r.no}</span><span class="tag ${s}">${tab==="cand"?SN[s]:(r.human==="include"?"已加回":"未交付")}</span><span class="tag">${esc(r.cat)}</span><span class="hint">旧 p.${r.pages_old.join(",")||"-"} · 新 p.${r.pages_new.join(",")||"-"}</span><span class="t">${esc(r.title)}</span></div>
    <div class="ex">${tab==="cand"?esc((p0.old||"（无）")+" → "+(p0.new||"（无）")):esc(r.why)}</div></div>`}).join("")||'<div class="hint" style="padding:16px">没有</div>';
  document.querySelectorAll(".ty").forEach(e=>e.onclick=()=>{cur=e.dataset.id;render()});
  const o=document.querySelector(".ty.on");if(o)o.scrollIntoView({block:"nearest"});
}
function shotPair(p,k,r){
  const one=(s,n)=>{if(!s.png)return `<div class="shot noshot">${n}：${esc(s.note||"没有截图")}</div>`;
    const imgs=(s.full.length?s.full:[s.png]);
    return `<div class="shot"><div class="cap">${n} · 第 ${esc(s.page||"-")} 页${s.note?" · "+esc(s.note):""}</div>${imgs.map(f=>`<img src="${SH(f)}" data-z="${SH(f)}" alt="${n}截图">`).join("")}</div>`};
  const isx=k>=r.pairs.length-r.extra;
  return `<div class="lab">${esc(p.label||(k?"第 "+(k+1)+" 组":"截图（Word 里就是这两张整页图，红框是改动）"))}${isx?` <button class="btn sm no act" data-dx="${k-(r.pairs.length-r.extra)}">删除这组</button>`:""}</div><div class="shots2">${one(p.old,"旧版（基线）")}${one(p.new,"新版")}</div>`;
}
function det(){
  const r=D.rows.find(x=>x.id===cur);if(!r){$("#det").innerHTML='<div class="hint" style="padding:20px">没有内容</div>';return}
  const s=state(r);
  $("#det").innerHTML=`<div class="bar act"><span class="tag ${s}" style="font-size:12px;padding:1px 8px">${tab==="cand"?SN[s]:"未交付"}</span>
    <button class="btn ok" id="bi">✓ 确认交付 (Y)</button><button class="btn no" id="bo">✕ 不交付 (N)</button><button class="btn" id="br" ${r.human?"":"disabled"}>↺ 撤销</button>
    <span class="sp"></span><input class="nt" id="nt" placeholder="复核备注（可选，写进 Excel）" value="${esc(r.note)}" style="width:280px"></div>
  ${r.why?`<div class="warn" style="margin:0 0 8px">${esc(r.why)}${r.human==="include"?"（已人工加回）":""}</div>`:""}
  <div class="hint" style="font-family:var(--mono)">${esc(r.no)} · ${esc(r.cat)} · Case ${esc(r.cases.join(", "))}（${r.cases.length}/${r.n_cases}）· 旧 p.${r.pages_old.join(",")||"-"} · 新 p.${r.pages_new.join(",")||"-"}${r.section?" · "+esc(r.section):""}${r.ai?" · "+esc(r.ai):""}</div>
  <div class="sec"><h4>标题和说明 <span class="hint" style="font-weight:400">（${esc(r.src)}写的，可以直接改，离开输入框自动保存）</span></h4>
   <input class="ti" id="ti" value="${esc(r.title)}" ${RO?"readonly":""}><textarea id="de" rows="3" ${RO?"readonly":""}>${esc(r.desc)}</textarea></div>
  ${r.cover.length?`<div class="sec"><h4>页范围</h4>${r.cover.map(x=>`<div>${esc(x)}</div>`).join("")}</div>`:""}
  ${r.parts.length?`<div class="sec"><h4>改了什么（${r.parts.length} 处）</h4><table class="vt"><tr><th>旧版</th><th>新版</th></tr>${r.parts.map(p=>`<tr><td><del>${esc(p.old)||"（无）"}</del></td><td><ins>${esc(p.new)||"（无）"}</ins></td></tr>`).join("")}</table></div>`:""}
  ${r.merged.length?`<div class="sec"><h4>同一条款合并进来的 ${r.merged.length} 处</h4><table class="vt"><tr><th>位置</th><th>改动</th></tr>${r.merged.map(m=>`<tr><td>${esc(m.no)} · 旧 p.${m.pages_old.join(",")} · 新 p.${m.pages_new.join(",")}</td><td>${m.parts.map(p=>"<del>"+esc(p.old||"（无）")+"</del> → <ins>"+esc(p.new||"（无）")+"</ins>").join("<br>")}</td></tr>`).join("")}</table></div>`:""}
  ${r.shot_flag?`<div class="warn" style="margin:10px 0 0">AI 看截图时提出：${esc(r.shot_flag)}</div>`:""}
  <div class="sec"><h4>截图 <span class="hint" style="font-weight:400">点图片放大</span></h4>${r.pairs.map((p,k)=>shotPair(p,k,r)).join("")}
   <div class="act" style="display:flex;gap:6px;align-items:center;flex-wrap:wrap;margin-top:4px"><span class="hint">再加一组整页截图（例如扫描页上的版本号说明）：</span>
    旧版第 <input class="pg" id="xo" style="width:56px"> 页　新版第 <input class="pg" id="xn" style="width:56px"> 页 <input class="pg" id="xl" placeholder="说明（可选）" style="width:200px"> <button class="btn sm" id="xa">添加</button></div></div>`;
  if(RO)return;
  $("#bi").onclick=()=>{act(r.id,"include");next()};$("#bo").onclick=()=>{act(r.id,"exclude");next()};$("#br").onclick=()=>act(r.id,"reset");
  $("#nt").onchange=e=>act(r.id,"note",{note:e.target.value});
  $("#ti").onchange=e=>act(r.id,"text",{title:e.target.value});$("#de").onchange=e=>act(r.id,"text",{desc:e.target.value});
  $("#xa").onclick=()=>act(r.id,"attach",{old:$("#xo").value,new:$("#xn").value,label:$("#xl").value});
  document.querySelectorAll("[data-dx]").forEach(b=>b.onclick=()=>act(r.id,"detach",{k:+b.dataset.dx}));
}
function next(){const L=rowsNow(),i=L.findIndex(r=>r.id===cur);if(tab==="cand"&&flt==="wait"){return}if(i>=0&&i<L.length-1)cur=L[i+1].id}
document.addEventListener("click",e=>{const z=e.target.dataset&&e.target.dataset.z;if(z){const d=document.createElement("div");d.className="zoom";d.innerHTML=`<img src="${z}">`;d.onclick=()=>d.remove();document.body.appendChild(d)}});
document.addEventListener("keydown",e=>{if(/INPUT|TEXTAREA/.test(e.target.tagName))return;const z=document.querySelector(".zoom");if(e.key==="Escape"&&z){z.remove();return}
  const L=rowsNow(),i=L.findIndex(r=>r.id===cur);
  if(e.key==="ArrowDown"&&i<L.length-1){e.preventDefault();cur=L[i+1].id;render()}
  if(e.key==="ArrowUp"&&i>0){e.preventDefault();cur=L[i-1].id;render()}
  if(!RO&&cur&&(e.key==="y"||e.key==="Y")){act(cur,"include");next()}
  if(!RO&&cur&&(e.key==="n"||e.key==="N")){act(cur,"exclude");next()}});
function render(){head();list();det()}
render();
</script></body></html>"""
