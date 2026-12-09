"""自检：导入、工作区、纠错样本、自定义规则、Jira 起草、本机服务。不需要 Windows，也不会碰真实的 workspace/ 和 config/。

用法（在 skill 目录下）：python evals/selftest.py
全部通过输出“自检通过”，返回 0；否则列出失败项，返回 1。ta.py check 只查规则；改了 scripts/ 里的代码后跑这个。
"""
from __future__ import annotations

import base64
import json
import os
import re
import shutil
import sys
import tempfile
import threading
import traceback
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import ta_engine as E  # noqa: E402
import ta_import as I  # noqa: E402
import ta_jira as J  # noqa: E402
import ta_shot as S  # noqa: E402
import ta_store as T  # noqa: E402

PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==") + b"\0" * 300
URI = "data:image/png;base64," + base64.b64encode(PNG).decode()
LOCK = ("frmPTDAdv (COM 2 Bermuda) window wait success 09/08/2047 Validation Error: Contract is currently used by other user\n"
        "Traceback (most recent call last): File \"common\\BeautifulReport\\BeautifulReport.py\", line 554, in _wrap File \"test_case\\las_test_case_all.py\", line 909, in test_27_TC_LAS_PaidToDateAdvance_01 "
        "File \"system_view\\LAS_view\\las_functions_page.py\", line 1502, in las_paid_to_date_advance Exception: job cannot submit successfully")
DESK = "RuntimeError: There is no active desktop required for moving mouse cursor"
HTML = f"""<html><body><table>
<tr><th>CaseId</th><th>Name</th><th>Result</th><th>Log</th></tr>
<tr><td>TC01</td><td>test_01_TC_LAS_Surrender_01</td><td>Failed</td><td>{LOCK.replace(chr(10), '<br>')}<img src="{URI}"></td></tr>
<tr><td colspan="4">detail line for TC01</td></tr>
<tr><th>CaseId</th><th>Name</th><th>Result</th><th>Log</th></tr>
<tr><td>TC02</td><td>test_02</td><td>Passed</td><td>ok</td></tr>
<tr><td>TC03</td><td>test_03</td><td>Failed</td><td>{DESK}</td></tr>
<tr><td>TC04</td><td>test_04</td><td>Failed</td><td>Exception: Policy is being edited by batch job</td></tr>
</table></body></html>"""

fails = []


def check(name, cond, info=""):
    if not cond:
        fails.append(name + (("：" + str(info)) if info else ""))


def t_import():
    p = I.parse_file("r.html", HTML.encode("utf-8"))
    t = p["tables"][0]["rows"]
    check("网页表格行数（跳过重复表头、合并详细日志行）", len(t) == 4, len(t))
    check("内嵌截图", len(p["images"]) == 1 and t[0].get("截图") == "img#1", t[0].get("截图"))
    check("详细日志行并入上一行", "detail line" in t[0].get("详细日志", ""))
    check("单元格保留换行", "\n" in t[0]["Log"])
    m = I.guess_mapping(I.columns_of(t))
    check("字段对应", m.get("id") == "CaseId" and m.get("result") == "Result" and m.get("name") == "Name", m)
    mh = ("MIME-Version: 1.0\r\nContent-Type: multipart/related; boundary=\"B\"\r\n\r\n--B\r\nContent-Type: text/html\r\nContent-Transfer-Encoding: quoted-printable\r\n\r\n"
          "<table><tr><th>id</th><th>result</th></tr><tr><td>A1</td><td>failed<img src=3D\"http://x/a.png\"></td></tr></table>\r\n"
          "--B\r\nContent-Type: image/png\r\nContent-Transfer-Encoding: base64\r\nContent-Location: http://x/a.png\r\n\r\n" + base64.b64encode(PNG).decode() + "\r\n--B--\r\n")
    p = I.parse_file("r.mhtml", mh.encode())
    check("MHTML 截图", len(p["images"]) == 1 and p["tables"][0]["rows"][0].get("截图") == "img#1", p["tables"][0]["rows"])
    x = I.parse_file("j.xml", b'<testsuite name="s"><testcase name="a" classname="c"><failure message="boom" type="AssertionError">trace</failure></testcase><testcase name="b"/></testsuite>')
    check("JUnit", [r["status"] for r in x["tables"][0]["rows"]] == ["failed", "passed"])
    c = I.parse_file("a.csv", "id,result,msg\n1,failed,\"a,b\"\n2,passed,\n".encode("gbk"))
    check("CSV（GBK、引号）", c["tables"][0]["rows"][0]["msg"] == "a,b")
    a = I.parse_file("x.json", json.dumps({"uuid": "u", "name": "n", "status": "failed", "statusDetails": {"message": "m"}, "start": 1700000000000, "stop": 1700000001000}).encode())
    check("Allure", a["tables"][0]["rows"][0]["duration(ms)"] == "1000")


def t_script(tmp: Path):
    """BeautifulReport 这类报告：用例和截图在页面脚本里；另有截图以文件链接给出。"""
    (tmp / "rep" / "shots").mkdir(parents=True)
    (tmp / "rep" / "shots" / "b.png").write_bytes(PNG)
    data = {"testPass": 1, "testResult": [
        {"className": "las_test_case_all.Las", "methodName": "test_27_TC_LAS_PaidToDateAdvance_01", "description": "提前缴费", "spendTime": "12 s", "status": "失败",
         "log": [LOCK, '<img src="' + URI + '" width="600">']},
        {"className": "las_test_case_all.Las", "methodName": "test_28_TC_LAS_Surrender_01", "description": "退保", "spendTime": "8 s", "status": "失败",
         "log": [DESK], "screenshot": "shots/b.png"},
        {"className": "las_test_case_all.Las", "methodName": "test_29_TC_LAS_Loan_01", "description": "贷款", "spendTime": "5 s", "status": "成功", "log": ["ok"]}]}
    page = ("<html><body><table><tr><th>名称</th><th>值</th></tr><tr><td>用例总数</td><td>3</td></tr><tr><td>通过</td><td>1</td></tr><tr><td>失败</td><td>2</td></tr></table>"
            "<script>var resultData = " + json.dumps(data, ensure_ascii=False) + ";\nfunction show(){}</script></body></html>")
    (tmp / "rep" / "report.html").write_text(page, encoding="utf-8")
    p = I.parse_many([("report.html", page.encode("utf-8"), str(tmp / "rep"))])
    t = p["tables"][0] if p["tables"] else {"rows": []}
    check("脚本数据：读到用例列表并排在最前", t.get("script") and len(t["rows"]) == 3, [x.get("path") for x in p["tables"]])
    rows = t["rows"]
    check("脚本数据：内嵌截图", rows and rows[0].get("截图", "").startswith("img#") and rows[0]["截图"] in p["images"], rows[:1] and rows[0].get("截图"))
    check("脚本数据：日志去掉图片标签", rows and "<img" not in rows[0].get("log", "") and "Contract is currently used" in rows[0].get("log", ""))
    check("链接形式的截图按报告位置读取", len(rows) > 1 and rows[1].get("截图", "").startswith("img#") and p["images"].get(rows[1]["截图"], (0, b""))[1] == PNG, rows[1:2] and rows[1].get("截图"))
    check("链接截图有提示", any("取到 1 张" in n for n in p["notes"]), p["notes"])
    m = I.guess_mapping(I.columns_of(rows))
    check("BeautifulReport 字段对应", m.get("id") == "methodName" and m.get("result") == "status" and m.get("name") == "description" and m.get("screenshot") == "截图", m)
    mh = ("MIME-Version: 1.0\r\nSnapshot-Content-Location: http://127.0.0.1:9/report.html\r\nContent-Type: multipart/related; boundary=\"B\"\r\n\r\n--B\r\nContent-Type: text/html\r\n\r\n"
          "<table><tr><th>id</th><th>result</th></tr><tr><td>A1</td><td>failed</td></tr><tr><td>A2</td><td>passed</td></tr></table>\r\n--B--\r\n")
    q = I.parse_many([("r.mhtml", mh.encode())])
    check("MHTML 没截图时提示改用链接", any("报告链接" in n for n in q["notes"]), q["notes"])
    try:
        I.parse_url("http://127.0.0.1:9/report.html")
        check("打不开的链接要报错", False)
    except ValueError as e:
        check("打不开的链接要报错", "打不开链接" in str(e), e)


def _ocr(lines, w=1920, h=1080, px=None):
    o = {"w": w, "h": h, "v": 2, "langs": [{"lang": "en-US", "lines": [{"t": t, "b": b} for t, b in lines]}]}
    if px:
        o["px"] = px
    return o


PAGE = [("File Edit View Help", [10, 5, 300, 20]), ("Policy Maintenance", [20, 60, 400, 24]), ("Policy No 12345678", [20, 100, 380, 22])]
DLG = [("Warning", [760, 420, 120, 22]), ("Contract is currently used by other user", [700, 460, 520, 22]), ("OK", [930, 520, 60, 24])]
GRID = lambda ch: {"g": ch * 576, "gw": 32, "gh": 18, "mean": 128, "std": 40, "dom": 0.3}


def t_shot():
    """自动看图（不用 AI）：弹窗、白屏、和正常截图对比、证据明确才直接定结论、同类截图分组。"""
    rules = E.default_rules()
    d = S.find_dialog(_ocr(PAGE + DLG), rules)
    check("自动看图：找到弹窗", d and d["title"] == "Warning" and "currently used by other user" in d["text"] and d["buttons"] == ["OK"], d)
    check("自动看图：页面上没有按钮就不算弹窗", S.find_dialog(_ocr(PAGE), rules) is None)
    st, _ = S.screen_state(_ocr([]), {"g": "f" * 576, "gw": 32, "gh": 18, "mean": 250, "std": 2, "dom": 0.98}, rules)
    check("自动看图：白屏", st == "white", st)
    st, _ = S.screen_state(_ocr([("Loading...", [900, 500, 120, 20])]), GRID("8"), rules)
    check("自动看图：加载中", st == "loading", st)
    cmp = S.compare(_ocr(PAGE + [("Contract is currently used by other user", [700, 460, 520, 22])]), GRID("8"), _ocr(PAGE), GRID("8"))
    check("自动看图：和正常截图对比", cmp["sim"] == 1.0 and cmp["newText"] == ["Contract is currently used by other user"], cmp)

    def case(uid, seen, err="ElementNotFoundError: {'title': 'Contract Change', 'control_type': 'Window'}"):
        c = E.make_case({"uid": uid, "run": "R1", "seq": int(uid.split("#")[1]), "id": "TC" + uid.split("#")[1], "result": "Failed", "error": err, "failed": True}, rules)
        c["seen"] = seen
        return c
    sn = lambda o, px=None, base=None: S.observe([(o, px, {"i": 0, "src": "x"})], base, rules)
    cs = [case("R1#1", sn(_ocr(PAGE + DLG))), case("R1#2", sn(_ocr(PAGE + DLG))),
          case("R1#3", sn(_ocr(PAGE + [("Contract is currently used by other user", [700, 460, 520, 22])]), GRID("8"), (_ocr(PAGE), GRID("8"), {"src": "y", "from": "通过时的"}))),
          case("R1#4", sn(_ocr([]), {"g": "f" * 576, "gw": 32, "gh": 18, "mean": 250, "std": 2, "dom": 0.98})),
          case("R1#5", sn(_ocr(PAGE + DLG)), "Traceback (most recent call last):\n  File \"x.py\", line 1, in t\nConnectionResetError: An existing connection was forcibly closed by the remote host")]
    E.classify_all(cs, rules)
    S.groups(cs)
    a1 = cs[0]["auto"]
    check("自动看图：弹窗文字命中清单、和日志不矛盾 → 直接确定", cs[0]["final"] == "Data-Issue" and a1["status"] == "confirmed" and "自动看图" in a1["flags"], (cs[0]["final"], a1["status"], a1["rule"], a1["flags"]))
    check("自动看图：证据写进依据", any("自动看图" in w for w in a1["why"]) and any(e["kind"] == "obs" and "弹窗" in e["text"] for e in a1["ev"]), a1["why"])
    check("自动看图：只靠新出现的文字 → 建议", cs[2]["final"] == "Data-Issue" and cs[2]["auto"]["status"] == "suspected", (cs[2]["final"], cs[2]["auto"]["status"]))
    check("自动看图：白屏 → 疑似环境、建议重跑", cs[3]["auto"]["rule"] == "SHOT-BLANK" and cs[3]["final"] == "Environment" and cs[3]["plan"]["b"] == "go", (cs[3]["auto"]["rule"], cs[3]["plan"]))
    check("自动看图：日志已确认时以日志为准", cs[4]["final"] == "Environment" and cs[4]["auto"]["status"] == "confirmed", (cs[4]["final"], cs[4]["auto"]["rule"]))
    g = cs[0].get("shotGroup")
    check("自动看图：同一个弹窗归成一组", g and g["n"] == 3 and cs[1].get("shotGroup", {}).get("id") == g["id"] and cs[4].get("shotGroup", {}).get("id") == g["id"], g)


def t_store(tmp: Path):
    cfg = tmp / "config"
    cfg.mkdir()
    shutil.copy(ROOT / "config" / "rules.json", cfg / "rules.json")
    st = T.Store(ws=tmp / "ws", rules_file=cfg / "rules.json", corr_file=cfg / "corrections.json", jira_file=cfg / "jira.json", auto_ocr=False)
    MAP = {"id": "CaseId", "name": "Name", "result": "Result", "error": "Log", "stack": "详细日志"}
    p = st.parse([("report.html", HTML.encode("utf-8"))])
    check("解析返回字段对应", p["map"].get("id") == "CaseId")
    pv = st.preview(p["token"], 0, MAP)
    check("预览失败数", pv["nFail"] == 3, pv["nFail"])
    r = st.do_import(p["token"], 0, MAP, {"name": "批次1", "env": "U401"})
    rid = r["run"]
    cs = {c["id"]: c for c in st.analyzed()}
    check("锁单判为测试数据", cs["TC01"]["final"] == "Data-Issue", cs["TC01"]["final"])
    check("截图存成文件", len(cs["TC01"]["shots"]) == 1 and (tmp / "ws" / "runs" / rid / "shots" / st.stored(cs["TC01"]["uid"])["shots"][0]["file"]).exists())
    check("桌面不可用判为环境", cs["TC03"]["final"] == "Environment" and cs["TC03"]["level"] == "rule" and not cs["TC03"]["queue"], (cs["TC03"]["final"], cs["TC03"].get("level")))
    u4 = cs["TC04"]["uid"]
    # 人工记录
    st.set_case([u4], {"obs": {"kind": "popup", "text": "Policy is being edited by batch job"}})
    check("截图观察后重新分析", st.case(u4)["auto"]["rule"].startswith("OBS"), st.case(u4)["auto"]["rule"])
    # AI 看图（ta.py record）：分类要变；只是现象（页面正常）→ “建议”
    st.set_case([u4], {"obs": {"kind": "normal", "by": "AI"}})
    c4 = st.case(u4)
    check("AI 看图后重新分类", c4["final"] == "Automation_script" and c4["auto"]["status"] == "suspected" and c4["level"] == "suggest", (c4["final"], c4["auto"]["status"], c4.get("level")))
    st.set_case([u4], {"obs": None, "ai": {"cat": "TEST_DATA", "reason": "批处理占用保单"}})  # 旧分类代码也认
    c4 = st.case(u4)
    check("AI 判断补充规则（没引用原文 → 建议）", c4["final"] == "Data-Issue" and c4["level"] == "suggest" and c4["aiUsed"] and "AI 判断" in c4["auto"]["flags"], (c4["final"], c4["auto"]["flags"]))
    for bad_v in ({"obs": {"kind": "nope"}}, {"ai": {"cat": "NOPE", "reason": "x"}}, {"ai": {"cat": "TEST_DATA", "reason": ""}}):
        try:
            st.set_case([u4], bad_v)
            check("AI 写入内容要检查：" + json.dumps(bad_v, ensure_ascii=False), False)
        except T.UserError:
            pass
    st.set_case([u4], {"ai": None, "obs": {"kind": "popup", "text": "Policy is being edited by batch job"}})
    try:
        st.set_case([u4], {"override": {"cat": "TEST_DATA", "reason": ""}})
        check("改判必须写原因", False)
    except T.UserError:
        pass
    # 纠错样本：现在判错 → 加自定义规则 → 判对
    res = st.add_correction(u4, "TEST_DATA", False, "批处理锁单", "自检")
    check("纠错样本先判错", not res["test"]["ok"], res["test"])
    bad = E.validate_custom([{"id": "X1", "when": {"any": ["ab"]}, "then": {"category": "NOPE"}}])
    check("自定义规则写法检查", len(bad) >= 3, bad)
    rule = {"id": "U1", "enabled": True, "name": "批处理锁单", "when": {"in": ["log", "popup"], "any": ["being edited by batch"]}, "then": {"category": "TEST_DATA", "status": "confirmed", "rerun": "fix"}, "note": "自检"}
    check("试一下命中", st.custom_test(rule)["n"] == 1)
    out = st.save_custom([rule], "自检", "加规则")
    check("加规则后样本判对", all(x["ok"] for x in out["corrections"]), out["corrections"])
    check("自定义规则生效", st.case(u4)["auto"]["rule"] == "U1" and st.case(u4)["plan"]["b"] == "fix")
    check("修改记录", st.doc["changelog"][-1]["what"].startswith("自定义规则"))
    out = st.save_rules({"lock_messages": st.rules["lock_messages"] + ["is held by"]}, "自检", "")
    check("改判断规则写修改记录", "lock_messages" in st.doc["changelog"][-1]["what"])
    try:
        st.save_rules({"env_patterns": ["re:(unclosed"]}, "自检", "")
        check("错误的模糊匹配要拒绝", False)
    except T.UserError:
        pass
    # 重跑结果：TC01 通过，TC03 报错不同
    rr = "<table><tr><th>CaseId</th><th>Result</th><th>Log</th></tr><tr><td>TC01</td><td>Passed</td><td></td></tr><tr><td>TC03</td><td>Failed</td><td>AssertionError: expected 1 but was 2</td></tr></table>"
    p2 = st.parse([("rerun.html", rr.encode())])
    st.do_import(p2["token"], 0, p2["map"], {"mode": "rerun", "rerunOf": rid})
    cs = {c["uid"]: c for c in st.analyzed()}
    u1, u3 = next(u for u, c in cs.items() if c["id"] == "TC01"), next(u for u, c in cs.items() if c["id"] == "TC03" and not c.get("parent"))
    check("重跑通过", cs[u1]["rerun"] == "pass" and cs[u1]["plan"]["b"] == "done")
    check("重跑报错不同生成第2次记录", (u3 + "#2") in cs and cs[u3 + "#2"]["parent"] == u3)
    # Jira
    ids = st.jira_new([u4, u1])
    check("重跑通过的不起草", len(ids) == 1, ids)
    d = st.draft(ids[0])
    check("草稿标题", "TC04" in d["f"]["summary"] and "{" not in d["f"]["summary"], d["f"]["summary"])
    st.jira_update(d["id"], "fields", {"f": {"desc": d["f"]["desc"] + "\ncall 91234567 phone 98765432"}})
    v = st.draft_view(d)["val"]
    check("个人信息检查", any("个人信息" in e for e in v["errs"]), v)
    st.jira_update(d["id"], "mask", {})
    st.jira_update(d["id"], "approve", {})
    check("审核通过", st.draft(d["id"])["status"] == "approved")
    csv_text = st.jira_csv([d["id"]])
    check("Jira CSV", csv_text.startswith("﻿Summary") and "triage-" + d["id"] in csv_text)
    pl = st.jira_payloads([d["id"]])[0]
    check("提交内容", pl["fields"]["project"]["key"] == "ROTQA" and "triage-" + d["id"] in pl["fields"]["labels"])
    check("提交内容：报错指纹标签（查重用）", pl.get("sigLabel", "").startswith("tasig-") and pl["sigLabel"] in pl["fields"]["labels"], pl.get("sigLabel"))
    check("导出 CSV", "TC04" in st.cases_csv(rid))
    # 复核标记 √、重跑安排
    st.set_case([u1], {"review": {"by": "自检"}}, "自检")
    c1 = st.case(u1)
    check("复核：打上 √（复核人、时间）", c1["reviewed"] and c1["review"]["by"] == "自检" and c1["review"].get("at") and not c1["queue"], c1.get("review"))
    st.set_case([u1], {"review": None})
    check("复核：可以取消", not st.case(u1)["reviewed"])
    try:
        st.set_case([u4], {"planSet": {"b": "other"}})
        check("其他安排要写明", False)
    except T.UserError:
        pass
    st.set_case([u4], {"planSet": {"b": "other", "note": "等下周版本"}}, "自检")
    check("重跑安排：人工改为其他安排", st.case(u4)["plan"]["b"] == "other" and "等下周版本" in st.case(u4)["plan"]["why"], st.case(u4)["plan"])
    st.set_case([u4], {"planSet": None})
    # AI 判断引用了日志 / 截图里能找到的原文 → AI 确认（不用人再看）
    st.set_case([u4], {"ai": {"cat": "Data-Issue", "reason": "批处理占用保单", "quote": "Policy is being edited by batch job"}})
    st.save_custom([], "自检", "暂时去掉自定义规则")
    c4 = st.case(u4)
    check("AI 引用原文 → AI 确认", c4["aiUsed"] and c4["level"] == "ai" and not c4["queue"], (c4["final"], c4.get("level"), c4["auto"]["rule"]))
    st.set_case([u4], {"ai": None})
    st.save_custom([rule], "自检", "恢复自定义规则")
    # 人工改判：自动存成纠错样本（带候选规则）+ 历史记忆；候选规则一键采纳
    n0 = len(st.corr["items"])
    st.set_case([u3], {"override": {"cat": "PreventProdIncident", "reason": "自检：假设是产品问题"}}, "自检")
    c3 = st.case(u3)
    check("改判：自动打 √、等级为人工改判", c3["reviewed"] and c3["level"] == "manual", (c3.get("review"), c3.get("level")))
    auto_items = [x for x in st.corr["items"][n0:] if x.get("auto")]
    check("改判：自动存成纠错样本", len(auto_items) == 1 and auto_items[0]["expect"]["category"] == "PreventProdIncident" and auto_items[0].get("suggest"), st.corr["items"][n0:])
    check("改判：写进历史记忆", len(st.history) >= 1 and any(h.get("cat") == "PreventProdIncident" for h in st.history.values()), st.history)
    if auto_items:
        out = st.adopt_correction(auto_items[0]["id"], "自检")
        t = next(x for x in st.test_corrections() if x["id"] == auto_items[0]["id"])
        check("采纳候选规则后样本判对", t["ok"] and out.get("adopted"), (t, out.get("adopted")))
        st.save_custom([rule], "自检", "去掉采纳的规则")
        st.corr["items"] = [x for x in st.corr["items"] if x["id"] != auto_items[0]["id"]]
        st.save_corr()
    st.set_case([u3], {"override": None, "review": None})
    # 证据抽屉：完整日志按需取；列表里不带大段证据
    det = st.case_detail(u1)
    check("证据：完整日志", "currently used by other user" in det["log"] and det["ev"], det.get("log", "")[:80])
    v = next(x for x in st.cases_view() if x["uid"] == u1)
    check("列表不带大段证据、带编号和归组", "ev" not in v["auto"] and v.get("seq") and v.get("grp") and v.get("short"), list(v["auto"]))
    s = st.state()
    json.dumps(s, ensure_ascii=False)
    check("页面数据", len(s["cases"]) >= 5 and s["meta"]["CATS"] and s["meta"]["LEVELS"] and s["corrections"][0]["test"]["ok"])
    check("批次洞察", (s["insights"].get(rid) or {}).get("headline", "").startswith("共执行"), s["insights"].get(rid))
    gs = E.groups_of([c for c in st.analyzed() if c.get("run") == rid])
    check("同一原因归组", gs and all(g["n"] == len(g["cases"]) for g in gs), [(g["key"], g["n"]) for g in gs])
    check("编号区间", E.seq_ranges([15, 16, 17, 18, 19, 21, 22, 30]) == "15–19、21、22、30" or E.seq_ranges([15, 16, 17, 18, 19, 21, 22, 30]).startswith("15–19"), E.seq_ranges([15, 16, 17, 18, 19, 21, 22, 30]))
    # 后台加载：页面先打开，数据加载完再响应
    st3 = T.Store(ws=tmp / "ws", rules_file=cfg / "rules.json", corr_file=cfg / "corrections.json", jira_file=cfg / "jira.json", auto_ocr=False, lazy=True)
    st3.wait_ready()
    check("后台加载", st3.ready.is_set() and len(st3.runs) == 1)
    # 重新打开（读文件）结果相同
    st2 = T.Store(ws=tmp / "ws", rules_file=cfg / "rules.json", corr_file=cfg / "corrections.json", jira_file=cfg / "jira.json", auto_ocr=False)
    check("重新打开结果相同", {c["uid"]: c["final"] for c in st2.analyzed() if c.get("failed")} == {c["uid"]: c["final"] for c in st.analyzed() if c.get("failed")})
    return st, rid


def t_follow(tmp: Path):
    """报告链接：页面本身没有用例时，到引用的脚本、框架页、Allure 的 data 文件夹里找；都没有时说明页面里有什么。"""
    import functools
    import http.server
    w = tmp / "web"
    (w / "data").mkdir(parents=True)
    (w / "vendor").mkdir()
    (w / "vendor" / "jquery.min.js").write_text("/* lib */", encoding="utf-8")
    (w / "data" / "report_data.js").write_text("// 报告数据\nwindow.reportData = {total: 2, cases: [\n {caseId: 'A1', result: 'failed', msg: 'Can\\'t find window', screenshot: 'shots/a1.png',},\n"
                                               " {caseId: 'A2', result: 'passed', msg: undefined, screenshot: ''},\n]};\n", encoding="utf-8")
    (w / "shots").mkdir()
    (w / "shots" / "a1.png").write_bytes(PNG)
    (w / "shell.html").write_text('<html><head><title>回归报告</title><script src="vendor/jquery.min.js"></script><script src="data/report_data.js"></script></head><body><div id="app"></div></body></html>', encoding="utf-8")
    (w / "frame.html").write_text('<html><body><iframe src="shell.html"></iframe></body></html>', encoding="utf-8")
    (w / "empty.html").write_text('<html><head><title>平台</title><script src="app.js"></script></head><body><div id="app"></div></body></html>', encoding="utf-8")
    al = w / "allure"
    (al / "data" / "test-cases").mkdir(parents=True)
    (al / "data" / "attachments").mkdir()
    (al / "index.html").write_text('<html><head><title>Allure Report</title><script src="app.js"></script></head><body></body></html>', encoding="utf-8")
    (al / "data" / "suites.json").write_text(json.dumps({"uid": "root", "children": [{"name": "s", "uid": "s1", "children": [{"name": "t1", "uid": "u1"}, {"name": "t2", "uid": "u2"}]}]}), encoding="utf-8")
    tc = lambda uid, st, att: {"uid": uid, "name": "test_" + uid, "fullName": "pkg.test_" + uid, "historyId": "h" + uid, "status": st, "statusMessage": "boom" if st == "failed" else "",
                               "time": {"duration": 1200}, "labels": [{"name": "suite", "value": "S"}], "testStage": {"steps": [{"attachments": att}]}}
    (al / "data" / "test-cases" / "u1.json").write_text(json.dumps(tc("u1", "failed", [{"name": "shot", "source": "a1.png", "type": "image/png"}])), encoding="utf-8")
    (al / "data" / "test-cases" / "u2.json").write_text(json.dumps(tc("u2", "passed", [])), encoding="utf-8")
    (al / "data" / "attachments" / "a1.png").write_bytes(PNG)

    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_POST(self):   # 模拟平台接口：要带 token，返回用例列表（截图要带同样的 token 才能取）
            n = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(n) or b"{}")
            if self.path == "/gw/tap/api/log/case/page":   # 模拟公司里的真实写法：路径和文档不同，要带 workspace / project / SaaS id 和登录凭证
                need = {"workspace-id": "ws9", "project-id": "pj7", "saas-id": "fwd", "x-auth-token": "tok123", "csrf-token": "cs456"}
                ok = all(self.headers.get(k) == v for k, v in need.items()) and "SESSION=abc" in (self.headers.get("Cookie") or "")
                if not ok:
                    self.send_response(401)
                    self.end_headers()
                    return
                rows = [{"caseNum": "TC_%03d" % i, "caseName": "用例%d" % i, "caseResult": "FAIL" if i % 3 == 0 else "PASS", "errorMsg": "boom" if i % 3 == 0 else ""}
                        for i in range(1, 7)] if body.get("logId") in (201, 202) else []
                out = json.dumps({"code": 200, "msg": "ok", "data": {"total": len(rows), "records": rows}}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(out)))
                self.end_headers()
                self.wfile.write(out)
                return
            if self.path.endswith("/api/task/automation/test/result/list"):   # 模拟 TAP 接口：data 是字符串（Response<String>）
                ids = body.get("logIdList") or []
                rows = [{"caseName": "保单查询", "caseNum": "TC_LAS_001", "testClass": "TestPolicy", "testMethod": "test_01_query", "testCaseDescription": "查询保单",
                         "caseStartTime": "2026-12-01 10:00:00", "caseResult": "FAIL", "errorMsg": "Contract is currently used by other user"},
                        {"caseName": "退保", "caseNum": "TC_LAS_002", "testClass": "TestSurrender", "testMethod": "test_02_surr", "testCaseDescription": "退保",
                         "caseStartTime": "2026-12-01 10:03:00", "caseResult": "PASS", "errorMsg": ""}]
                if ids == [102]:
                    rows = [{k: v for k, v in r.items() if k not in ("caseResult", "errorMsg")} for r in rows]
                out = json.dumps({"code": "0", "message": "success", "data": json.dumps(rows), "tid": "t1"} if ids in ([101], [102])
                                 else {"code": "500", "message": "logId not found", "data": None, "tid": "t2"}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(out)))
                self.end_headers()
                self.wfile.write(out)
                return
            if self.headers.get("X-Token") != "t0k" or body.get("reportId") != "r1":
                self.send_response(401)
                self.end_headers()
                return
            out = json.dumps({"code": 0, "data": {"menus": [{"id": 1, "name": "m", "status": 1, "path": "/a", "permission": "x", "url": "/a"}] * 3,
                                                  "list": [{"caseId": "T1", "caseName": "保单查询", "status": "FAIL", "errorMsg": "Contract is currently used by other user", "screenshotUrl": "/img/t1.png"},
                                                           {"caseId": "T2", "caseName": "退保", "status": "PASS", "errorMsg": "", "screenshotUrl": ""}]}}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(out)))
            self.end_headers()
            self.wfile.write(out)

        def do_GET(self):
            if self.path.startswith("/img/"):
                ok = self.headers.get("X-Token") == "t0k"
                self.send_response(200 if ok else 401)
                self.send_header("Content-Type", "image/png")
                self.end_headers()
                if ok:
                    self.wfile.write(PNG)
                return
            return super().do_GET()
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(w)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = "http://127.0.0.1:" + str(srv.server_address[1]) + "/"
    try:
        check("JS 对象写法也能读", I.js_to_json("{a: 'x\\'y', b: [1, 2,], c: undefined, /* 注释 */ d: true}") == {"a": "x'y", "b": [1, 2], "c": None, "d": True})
        for page in ("shell.html", "frame.html"):
            p = I.parse_many([], [base + page])
            rows = p["tables"][0]["rows"] if p["tables"] else []
            check("链接 " + page + "：跟到报告脚本里读到用例", len(rows) == 2 and rows[0].get("caseId") == "A1", (p["errors"], [t["path"] for t in p["tables"]]))
            check("链接 " + page + "：截图按报告位置取到", rows and rows[0].get("截图", rows[0].get("screenshot", "")).startswith("img#"), rows[:1])
        p = I.parse_many([], [base + "allure/index.html"])
        rows = p["tables"][0]["rows"] if p["tables"] else []
        check("链接：Allure 报告", len(rows) == 2 and rows[0]["status"] == "failed" and rows[0]["message"] == "boom", (p["errors"], rows[:1]))
        check("链接：Allure 截图", rows and rows[0]["attachments"].startswith("img#") and p["images"][rows[0]["attachments"]][1] == PNG, rows[:1])
        p = I.parse_many([], [base + "empty.html"])
        check("链接：读不到时说明页面情况", not p["tables"] and p["errors"] and "空壳" in p["errors"][0] and "cURL" in p["errors"][0], p["errors"])
        one = "<html><head><title>Allure Report</title></head><body><script>" + "".join(
            "d('" + k + "','" + base64.b64encode(v).decode() + "');" for k, v in {
                "data/suites.json": (al / "data" / "suites.json").read_bytes(), "data/test-cases/u1.json": (al / "data" / "test-cases" / "u1.json").read_bytes(),
                "data/test-cases/u2.json": (al / "data" / "test-cases" / "u2.json").read_bytes(), "data/attachments/a1.png": PNG}.items()) + "</script></body></html>"
        p = I.parse_many([("index.html", one.encode("utf-8"))])
        rows = p["tables"][0]["rows"] if p["tables"] else []
        check("Allure 单文件报告（含截图）", len(rows) == 2 and rows[0]["attachments"] in p["images"], (p["errors"], rows[:1]))
        api = base + "api/report/detail"
        bash = "curl '" + api + "' \\\n  -H 'Accept: application/json' \\\n  -H 'X-Token: t0k' \\\n  -H 'Content-Type: application/json' \\\n  --data-raw '{\"reportId\":\"r1\"}' \\\n  --compressed"
        c = I.parse_curl(bash)
        check("cURL（bash）读懂", c and c["method"] == "POST" and c["headers"].get("X-Token") == "t0k" and json.loads(c["body"]) == {"reportId": "r1"}, c)
        cmd = "curl ^\"" + api + "^\" ^\n  -H ^\"X-Token: t0k^\" ^\n  --data-raw ^\"^{^\\^\"reportId^\\^\":^\\^\"r1^\\^\"^}^\""
        c2 = I.parse_curl(cmd)
        check("cURL（cmd）读懂", c2 and c2["headers"].get("X-Token") == "t0k" and c2["body"] == '{"reportId":"r1"}', c2)
        p = I.parse_many([], [bash])
        rows = p["tables"][0]["rows"] if p["tables"] else []
        check("接口导入：用例列表排在最前、菜单配置不当成用例", len(rows) == 2 and rows[0].get("caseId") == "T1", (p["errors"], [t["path"] for t in p["tables"]]))
        check("接口导入：截图带着同样的凭证取到", rows and rows[0].get("截图", "").startswith("img#") and p["images"][rows[0]["截图"]][1] == PNG, rows[:1])
        m = I.guess_mapping(I.columns_of(rows))
        check("接口导入：字段对应", m.get("id") == "caseId" and m.get("result") == "status" and m.get("name") == "caseName", m)
        check("TAP 地址：填分享链接也行", I.tap_url("http://tap-ctc.fwdasia.intranet/task/share/automation-task-report?reportId=36") == "http://tap-ctc.fwdasia.intranet/api/task/automation/test/result/list"
              and I.tap_url("http://tap-ctc.fwdasia.intranet") == "http://tap-ctc.fwdasia.intranet/api/task/automation/test/result/list"
              and I.tap_url("http://h/gw/api/task/automation/test/result/list") == "http://h/gw/api/task/automation/test/result/list")
        # TAP 接口：按 logId 取，data 是字符串里的 JSON
        p = I.parse_many([], [], {"url": base.rstrip("/"), "logIds": "101"})
        rows = p["tables"][0]["rows"] if p["tables"] else []
        m = I.guess_mapping(I.columns_of(rows))
        check("TAP 接口：按 logId 取到用例（data 是字符串）", len(rows) == 2 and rows[0].get("caseNum") == "TC_LAS_001", (p["errors"], rows[:1]))
        check("TAP 接口：字段对应", m.get("id") == "caseNum" and m.get("name") == "caseName" and m.get("result") == "caseResult" and m.get("module") == "testClass" and m.get("start") == "caseStartTime" and m.get("error") == "errorMsg", m)
        p = I.parse_many([], [], {"url": base + "api/task/automation/test/result/list", "logIds": ["999"]})
        check("TAP 接口：code 不是成功时说明原因", not p["tables"] and p["errors"] and "logId not found" in p["errors"][0], p["errors"])
        p = I.parse_many([], [], {"url": base.rstrip("/"), "logIds": "102"})
        check("TAP 接口：没有执行结果字段时提醒", p["tables"] and any("执行结果" in n for n in p["notes"]), p["notes"])
        # TAP 接口：从浏览器复制的 cURL 配置（路径和文档不同、logId 单个、要带 workspace / project / SaaS id、x-Auth-Token、Csrf-Token、Cookie）
        tc = ("curl '" + base + "gw/tap/api/log/case/page' \\\n  -H 'Accept: application/json, text/plain, */*' \\\n  -H 'Content-Type: application/json;charset=UTF-8' \\\n"
              "  -H 'Workspace-Id: ws9' \\\n  -H 'Project-Id: pj7' \\\n  -H 'Saas-Id: fwd' \\\n  -H 'x-Auth-Token: tok123' \\\n  -H 'Csrf-Token: cs456' \\\n"
              "  -b 'SESSION=abc; lang=zh' \\\n  -H 'User-Agent: Mozilla/5.0' \\\n  --data-raw '{\"logId\":201,\"pageNum\":1,\"pageSize\":20}' \\\n  --compressed")
        g = I.tap_from_curl(tc)
        cfg = g["cfg"]
        flat = json.dumps(cfg, ensure_ascii=False)
        check("TAP setup：凭证拆到环境变量、不进配置", all(s not in flat for s in ("tok123", "cs456", "SESSION=abc"))
              and set(g["secrets"]) == {"TA_TAP_TOKEN", "TA_TAP_CSRF", "TA_TAP_COOKIE"} and g["secrets"]["TA_TAP_TOKEN"] == "tok123", (cfg, list(g["secrets"])))
        check("TAP setup：workspace / project / SaaS id 留作固定请求头", cfg["headers"] == {"Workspace-Id": "ws9", "Project-Id": "pj7", "Saas-Id": "fwd"}, cfg["headers"])
        check("TAP setup：认出 logId 的位置", cfg["body"]["logId"] == "{{logId:int}}" and g["sample"] == ["201"] and cfg["exact"] and cfg["url"].endswith("/gw/tap/api/log/case/page"), cfg)
        check("TAP setup：提醒 pageSize 太小", any("pageSize" in n for n in g["notes"]), g["notes"])
        cfg["body"]["pageSize"] = 2000
        keep = {k: os.environ.get(k) for k in g["secrets"]}
        try:
            for k in g["secrets"]:
                os.environ.pop(k, None)
            try:
                I.tap_fetch(cfg, ["201"])
                msg = ""
            except ValueError as e:
                msg = str(e)
            check("TAP 接口：没设凭证时说清楚是哪个环境变量", "TA_TAP_TOKEN" in msg and "tap setup" in msg, msg)
            os.environ.update(g["secrets"])
            r = I.tap_fetch(cfg, "201,202")
            check("TAP 接口：按 cURL 配置取到（多个 logId 逐个查再合并）", len(r["arr"]) == 12 and r["requests"] == 2, (r["requests"], len(r["arr"])))
            got, _ = I.tap_items(cfg, "201")
            m = I.guess_mapping(I.columns_of([I.flatten(x) for x in json.loads(got[0][1])]))
            check("TAP 接口：分页返回（data.records）也能拆出用例", m.get("result") == "caseResult", m)
            try:
                I.tap_fetch(cfg, ["999"])
                msg = ""
            except ValueError as e:
                msg = str(e)
            check("TAP 接口：logId 不对时说明", "没有返回用例" in msg, msg)
        finally:
            for k, v in keep.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
        check("TAP setup：网页地址不当成接口", "/api/" not in I.tap_from_curl("curl 'http://h/task/share/automation-task-report?reportId=36'")["cfg"]["url"])
        check("字符串里的 JSON 也能读", I.parse_file("x.json", json.dumps({"code": 0, "data": json.dumps([{"caseName": "A", "caseResult": "FAIL"}])}))["tables"][0]["rows"][0]["caseName"] == "A")
        I.HOST_HEADERS.clear()
    finally:
        srv.shutdown()


def t_report(st, rid):
    """工作区里的自动看图、正常截图，和单文件分析报告。"""
    u1 = next(c["uid"] for c in st.analyzed() if c["id"] == "TC01")
    sha = st.stored(u1)["shots"][0]["sha"]
    st.ocr_idx[sha] = _ocr(PAGE + DLG)
    st._view = None
    c1 = st.case(u1)
    check("工作区：识别结果出来后自动看图", (c1.get("seen") or {}).get("dialog") and "找到弹窗" in c1["seen"]["summary"], c1.get("seen"))
    st.set_baseline(u1, "shots", 0)
    v1 = next(c for c in st.cases_view() if c["uid"] == u1)
    check("工作区：设为正常截图", v1.get("baseline") and (st.ws / "baselines.json").exists(), v1.get("baseline"))
    st.set_baseline(u1, clear=True)
    page = st.report_html(rid)
    m = re.search(r"window.TA_SNAPSHOT = (.*?);</script>", page, re.S)
    snap = json.loads(m.group(1)) if m else {}
    shots = [x["src"] for c in (snap.get("state") or {}).get("cases", []) for x in c.get("shots") or []]
    check("分析报告：数据和截图都在文件里", m and shots and all(s.startswith("data:image/") for s in shots) and "<script src=" not in page and "<link rel" not in page, shots[:1])
    check("分析报告：只带这一批和它之前的批次，默认显示这一批", rid in {r["id"] for r in snap["state"]["runs"]} and snap.get("focus") == rid and len(snap["state"]["runs"]) <= 30, [r["id"] for r in snap["state"]["runs"]])
    check("分析报告：别的批次不带截图", all(not c.get("shots") for c in snap["state"]["cases"] if c["run"] != rid))
    det = (snap.get("state") or {}).get("details") or {}
    check("分析报告：带着这一批每条失败用例的完整日志", det and all(c["uid"] in det for c in snap["state"]["cases"] if c.get("failed") and c["run"] == rid), list(det)[:3])
    p = st.write_report(rid)
    check("分析报告：固定位置", p.name == "测试分析报告.html" and p.exists(), p)
    check("页面文件：scripts/ta_assets.py 齐全、版本和 SKILL.md 一致", E.asset_problems() == [], E.asset_problems())
    old_dir = E.ROOT / "assets"
    planted = not old_dir.exists()
    if planted:   # 电脑上还留着以前的 assets/（旧样式）：页面和报告都不能用到它
        old_dir.mkdir()
        for n in E.ASSET_FILES:
            (old_dir / n).write_text("OLD-STYLE 分类与重跑标准", encoding="utf-8")
    try:
        rp = st.report_html(rid)
        check("留着旧的 assets/ 也不会用到：报告是新版页面", "OLD-STYLE" not in rp and "判断依据" in rp and "分类与重跑标准" not in rp)
    finally:
        if planted:
            shutil.rmtree(old_dir, ignore_errors=True)
    check("分析报告：版本号和 SKILL.md 一致", ('>v' + E.SKILL_VERSION + '</span>') in page)
    old = E.SKILL_VERSION
    try:
        E.SKILL_VERSION = "0.0.0-old"
        try:
            st.report_html(rid)
            ok = False
        except T.UserError as e:
            ok = "ta_assets.py" in str(e)
        check("页面文件版本和 SKILL.md 不一致时不生成报告", ok)
    finally:
        E.SKILL_VERSION = old

def t_server(st, rid):
    import ta_server
    srv, port = ta_server.serve(st, 18765)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = "http://127.0.0.1:" + str(port)
    try:
        s = json.loads(urllib.request.urlopen(base + "/api/state", timeout=10).read())
        check("服务：读取数据", len(s["runs"]) == 1)
        html = urllib.request.urlopen(base + "/", timeout=10).read().decode("utf-8")
        check("服务：页面", "测试分析助手" in html)
        check("服务：心跳", json.loads(urllib.request.urlopen(base + "/api/ping", timeout=10).read()).get("tool") == "ta-server")
        u = next(c["uid"] for c in s["cases"] if c.get("failed"))
        dj = json.loads(urllib.request.urlopen(base + "/api/case/detail?uid=" + urllib.parse.quote(u), timeout=10).read())
        check("服务：证据按需取", dj.get("uid") == u and "log" in dj, list(dj))
        req = urllib.request.Request(base + "/api/case", data=b'{"uids":[],"set":{}}', method="POST", headers={"Content-Type": "application/json"})
        try:
            urllib.request.urlopen(req, timeout=10)
            check("服务：没有 X-TA 头要拒绝", False)
        except urllib.error.HTTPError as e:
            check("服务：没有 X-TA 头要拒绝", e.code == 403)
        req = urllib.request.Request(base + "/api/case", data=b'{"uids":[],"set":{"bad":1}}', method="POST", headers={"Content-Type": "application/json", "X-TA": "1"})
        try:
            urllib.request.urlopen(req, timeout=10)
            check("服务：不允许的字段要拒绝", False)
        except urllib.error.HTTPError as e:
            check("服务：不允许的字段要拒绝", e.code == 400 and "不能修改" in json.loads(e.read())["error"])
        f = st.stored(next(c["uid"] for c in st.analyzed() if c.get("shots")))["shots"][0]["file"]
        check("服务：截图", urllib.request.urlopen(base + "/files/" + rid + "/" + f, timeout=10).read() == PNG)
        try:
            urllib.request.urlopen(base + "/files/" + rid + "/..%2F..%2Frun.json", timeout=10)
            check("服务：不能读截图目录以外的文件", False)
        except urllib.error.HTTPError as e:
            check("服务：不能读截图目录以外的文件", e.code == 404)
    finally:
        srv.shutdown()


def t_basis(st, rid):
    """新增依据：一句话描述 → 能识别的马上变成提示词，识别不了的待转换（AI 写回）。"""
    # TAP 接口地址只在本机文件里：页面数据、分析报告、jira.json 里都没有
    (st.tap_file).write_text(json.dumps({"url": "https://tap.secret.example/x"}), encoding="utf-8")
    s = json.dumps(st.state(), ensure_ascii=False)
    st.save_jira_cfg({"tapUrl": "https://leak.example", "project": "ROTQA"})
    check("TAP 接口：地址不发给页面、不写进 jira.json", "tap.secret.example" not in s and json.loads(s)["meta"]["tapReady"] is True and "leak.example" not in st.jira_file.read_text(encoding="utf-8")
          and st.tap_cfg["url"] == "https://tap.secret.example/x")
    check("TAP 接口：分析报告里没有地址", "tap.secret.example" not in st.report_html(rid))
    st.tap_file.unlink()
    r = E.parse_basis("LAS 弹窗提示 “Policy is being edited by batch” 时，判为测试数据问题")
    check("新增依据：读出原文、分类、系统", r["ok"] and r["item"]["text"] == "Policy is being edited by batch" and r["item"]["cat"] == "Data-Issue" and r["item"].get("system") == "LAS" and r["item"]["level"] == "confirm", r)
    r = E.parse_basis("截图上出现 Your session has expired 判为弹窗干扰")
    check("新增依据：没加引号的英文原文", r["ok"] and r["item"]["text"] == "Your session has expired" and r["item"]["cat"] == "Popup_Interference", r)
    r = E.parse_basis("NBS 提示 “Cannot get Commission Config” 建议判为部署问题，要人确认")
    check("新增依据：写了“建议”→ 需人确认", r["ok"] and r["item"]["level"] == "suggest" and r["item"]["cat"] == "Deployment" and r["item"].get("system") == "NBS", r)
    r = E.parse_basis("“Amount mismatch for premium” 判为疑似产品缺陷")
    check("新增依据：疑似产品缺陷只能是建议", r["ok"] and r["item"]["cat"] == "PreventProdIncident" and r["item"]["level"] == "suggest", r)
    r = E.parse_basis("这个弹窗以后都算脚本的问题吧")
    check("新增依据：没有原文 → 不直接生效", not r["ok"] and r["missing"], r)
    n0 = len(st.doc["teamLexicon"])
    a = st.basis_add("出现 “Policy is being edited by batch job” 判为测试数据问题", "自检")
    b = a["basis"]
    check("新增依据：能识别的马上生效（变成提示词）", b["status"] == "done" and b["kind"] == "lexicon" and len(st.doc["teamLexicon"]) == n0 + 1 and any(x.get("basis") == b["id"] for x in st.doc["teamLexicon"]), a)
    p = st.basis_add("登录页一直转圈的那种，以后判成环境问题", "自检")["basis"]
    check("新增依据：认不出原文 → 待转换", p["status"] == "pending" and p["missing"], p)
    check("新增依据：页面数据里有", any(x["id"] == p["id"] for x in st.state()["basis"]))
    r = st.basis_apply([{"id": p["id"], "lexicon": {"text": "re:Loading\\.{3} please wait", "cat": "Environment", "level": "suggest"}}, {"id": "B999", "reject": "x"}], "AI")
    q = next(x for x in st.doc["requests"] if x["id"] == p["id"])
    check("新增依据：AI 转换后写回", r["done"] == [p["id"]] and q["status"] == "done" and q["kind"] == "lexicon" and r["errors"], (r, q))
    st.basis_toggle(b["id"], "自检")
    check("新增依据：停用", next(x for x in st.doc["teamLexicon"] if x.get("basis") == b["id"]).get("off") is True)
    st.basis_delete(b["id"], "自检")
    st.basis_delete(p["id"], "自检")
    check("新增依据：删除时连同生成的词条", not any(x.get("basis") in (b["id"], p["id"]) for x in st.doc["teamLexicon"]) and not any(x["id"] in (b["id"], p["id"]) for x in st.doc["requests"]))


def t_misc():
    check("卡号识别", J.mask("card 4111 1111 1111 1111") == "card <CARD>")
    check("非卡号不动", J.mask("policy 1234567890123456") == "policy 1234567890123456")
    check("HKID", J.mask("id A123456(7)") == "id <HKID>")


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="ta_selftest_"))
    try:
        for fn in (t_import, t_misc, t_shot, lambda: t_script(tmp), lambda: t_follow(tmp)):
            try:
                fn()
            except Exception:  # noqa: BLE001
                fails.append(getattr(fn, "__name__", "t_script") + " 出错：\n" + traceback.format_exc())
        try:
            st, rid = t_store(tmp)
            t_basis(st, rid)
            t_server(st, rid)
            t_report(st, rid)
        except Exception:  # noqa: BLE001
            fails.append("工作区/服务 出错：\n" + traceback.format_exc())
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    if fails:
        print("自检失败 " + str(len(fails)) + " 项：")
        for f in fails:
            print(" -", f)
        return 1
    print("自检通过")
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
