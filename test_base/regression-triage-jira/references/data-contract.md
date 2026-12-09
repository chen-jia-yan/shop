# 数据格式

所有文件都是 UTF-8 JSON，在本机。

## 1. 工作区 `workspace/`

```
workspace/
  runs/<批次编号>/run.json      批次和用例
  runs/<批次编号>/shots/        截图文件
  ocr.json                     截图文字识别结果
  history.json                 历史记忆：人工确认过的报错 → 分类
  baselines.json               人工指定的正常截图
  drafts.json                  Jira 草稿
  jira_log.json                导出、提交记录
  settings.json                个人设置（复核人、自动退出时间、上次的字段对应）
  reports/<批次名>/测试分析报告.html
```

### run.json

```json
{"id": "R1731760000000", "name": "LAS HK 回归 20261030", "system": "LAS", "plan": "TestPlan000015", "device": "RGT_AVD_11", "env": "U401",
 "file": "report.mhtml", "at": "2026-11-16 21:00:00", "total": 60,
 "cases": [ { 用例 }, ... ]}
```

`system` 是 `categories.json` 的 `systems` 之一（NBS / LAS / Smart / Claims），导入时指定或按批次名、文件名、用例名自动识别，页面批次表“改信息”可改。

用例：原始字段（导入时取出） + 人工记录。分析结果不保存，每次读取时用当前规则重新算。

| 字段 | 说明 |
|---|---|
| `uid` | `<批次>#<序号>`；重跑报错不同产生的第 2 次记录是 `<批次>#<序号>#2` |
| `seq`、`id`、`name`、`result`、`failed` | 编号（批次里的执行顺序 1、2、3…）、用例ID、名称、执行结果、是否失败 |
| `error`、`stack`、`exceptionRaw`、`pageText`、`start`、`module`、`device` | 报错、日志、异常类型、页面/弹窗文字、开始时间、模块、设备 |
| `screenshot` | 报告里写的截图路径或网址（内嵌截图已存成文件，不在这里） |
| `shots` / `shots2` | 第 1 次 / 重跑的截图：`[{name, file, sha}]` |
| `parent`、`attempt` | 第 2 次记录指向第 1 次的 `uid` |
| `obs` | 截图观察 `{kind, text, by, at}`，`kind` 见 `ta_engine.OBS_KINDS`；`text` 是截图上的原文；`by: "AI"` 表示 AI 看图写入 |
| `ai` | AI 判断 `{cat, reason, quote, short, at, inferred}`：`quote` 是支撑结论的原文（能在截图文字 / 日志里找到 → AI 确认）；`inferred` 表示照同组代表用例写入 |
| `dataCheck`、`dataNote` | 人工核查结果（见 `ta_engine.CHECK_KINDS`）和说明 |
| `override` | 人工改判 `{cat, reason, by, at}`（改判同时自动打 √） |
| `review` | 复核 `{by, at}`：页面上的 √ 标识 |
| `planSet` | 人工设置的重跑安排 `{b: go|fix|no|other, note, by, at}`，优先于助手建议；`other` 必须写 `note` |
| `rerun`、`rerunNote`、`rerunReq`、`r2` | 重跑结果 `pass`/`fail`、说明、发起时间、第 2 次信息 `{start, screenshot, error, same}` |

### history.json

```json
{"<报错指纹>|<截图原文指纹>": {"cat": "Deployment", "by": "张三", "at": "2026-12-03 10:20", "case": "No.9", "run": "LAS HK 回归 20261030"}}
```

人工确认（√）或改判时写入。以后同一个键的用例规则没能确认时，直接套用（判定等级“历史确认”）。笼统的报错（掩盖型、找不到窗口、控件灰色…）没有截图原文时不套用。证据抽屉里“不再套用”删除一条。

### ocr.json

```json
{"tool": "ta-ocr-index", "v": 1, "images": {"<sha256>": {"w": 1920, "h": 1080, "langs": [{"lang": "en-US", "lines": [{"t": "文字", "b": [x, y, w, h]}]}]}}}
```

识别失败的图记为 `{"error": "..."}`，不会反复识别。`tools/识别截图.bat` 手动生成的 `截图识别结果.ocr.json`（`"tool": "ta-ocr"`）可以拖进导入页，或 `ta.py ocr --import`。

## 2. 分析结果（`ta.py show --json`）

每个失败用例：

```json
{"uid": "...", "case_id": "No.23", "name": "...", "attempt": 1,
 "category": "Data-Issue", "category_name": "测试数据问题", "auto_category": "Data-Issue", "status": "confirmed",
 "level": "rule", "level_name": "规则确认", "reviewed": false, "in_queue": false,
 "rule_id": "DATA-LOCK", "rule_name": "数据被占用", "short": "保单被占用", "brief": "一句话结论", "why": ["依据，带证据编号"], "need": ["下一步"],
 "flags": ["失败时截图失败"], "tags": ["persist"], "reason_code": null, "check_kind": "lock", "phase": null, "from_ocr": false,
 "ai_used": false, "history_used": false,
 "evidence": [{"id": "E1", "kind": "sys", "label": "系统提示原文", "text": "..."}],
 "rerun_plan": {"advice": "fix", "reason": "..."}, "signature": "...", "group": "Data-Issue|data:lock"}
```

- `category` 是最终分类（人工改判 > 历史记忆 > AI 判断 > 规则）。
- `level`：`rule` / `history` / `ai` / `shot` / `manual` / `suggest` / `pending`（见 `taxonomy.md`）；`in_queue` 为真表示“待你看”。
- `group`：同一分类、同一报错指纹的用例相同，用来归组。`tags`：`new` / `persist` / `flaky` / `known`。

`show --json` 另有 `insights`（`headline` 一句话结论 + `items` 几条发现）和 `groups`（每组的代表用例和编号）。

## 3. `config/categories.json`

```json
{"tool": "ta-categories", "v": 1, "systems": ["NBS", "LAS", "Smart", "Claims"], "platform": "TAP",
 "items": [{"code": "Deployment", "name": "部署问题", "en": "Deployment issue", "group": "系统问题", "color": "#0e9fb5", "owner": "部署", "rerun": "fix", "jira": true,
            "humanOnly": false, "pending": false, "criteria": "判别标准", "evidence": "常见证据", "todo": "下一步"}],
 "tags": {"new": {"name": "新出现", "color": "#e5484d", "desc": "..."}},
 "alias": {"ENVIRONMENT": "Environment"}}
```

`humanOnly`：最高只到“建议”，必须人确认；`pending`：待判断那一类。内置判断用到的 9 个 code 不要改。

## 4. `config/rules.json`

```json
{"tool": "ta-rules", "v": 3,
 "rules": {"env_patterns": ["..."], "noise_popups": ["..."], "mass_min_cases": 5, ...},
 "lexicon": [{"id": "L7", "text": "Policy is being edited", "cat": "Data-Issue", "level": "confirm", "system": "LAS", "check": "", "short": "保单被编辑锁定", "note": "", "by": "", "at": ""}],
 "custom": [{"id": "U1", "enabled": true, "name": "批处理锁单",
             "when": {"in": ["log", "popup"], "any": ["being edited by batch"], "all": [], "none": [], "exceptions": []},
             "then": {"category": "Data-Issue", "status": "confirmed", "brief": "", "need": "", "rerun": "fix"},
             "note": "为什么加", "by": "维护人", "at": "2026-11-16 21:30"}],
 "removed": {"noise_popups": ["团队删掉的默认关键字"]},
 "requests": [{"id": "B1", "text": "LAS 弹窗提示 “Policy is being edited” 时判为测试数据问题", "status": "done", "kind": "lexicon", "result": "L9", "how": "自动识别", "by": "张三", "at": "2026-12-06 10:00"},
              {"id": "B2", "text": "登录页一直转圈的判成环境问题", "status": "pending", "missing": ["系统提示的原文…"]}],
 "changelog": [{"at": "2026-11-16 21:30", "by": "张三", "what": "自定义规则：新增 U1“批处理锁单”", "note": "LAS 批处理"}]}
```

- `rules` 里缺少的项用 `rules.default.json` 补上；默认清单以后新增的关键字自动合并进来，`removed` 里记着团队删掉的，不会再加回。
- `lexicon` 是团队的提示词库，和 `rules.default.json` 里的默认词库合并：同一条原文以团队的为准，`"off": true` 停用一条默认词条。`text` 至少 6 个字，`re:` 开头是模糊匹配；`level` 是 `confirm`（直接确认）或 `suggest`（建议）；`check` 可选，命中后还要人工核查（`CHECK_KINDS` 之一）。

## 5. `config/corrections.json`

```json
{"tool": "ta-corrections", "v": 1,
 "items": [{"id": "C001", "expect": {"category": "Deployment"}, "reason": "为什么是这个分类", "by": "张三", "at": "2026-12-03 10:20", "auto": true,
            "from": {"run": "批次名", "case_id": "No.9", "uid": "R1#9", "was": {"category": "TBD", "rule": "MASK1"}},
            "case": {"id": "No.9", "error": "...", "obs": {...}, "ocrText": "...", "system": "LAS"},
            "suggest": {"type": "lexicon", "item": {"text": "Requested value 'LHK' was not found", "cat": "Deployment", "level": "confirm", "system": "LAS"}},
            "adopted": "2026-12-03 10:30"}]}
```

`auto`：人工改判时自动加入。`suggest`：候选规则（有截图 / 弹窗原文 → 提示词库词条；否则 → 自定义规则），页面“纠错样本”一键采纳。`expect.rule` 可选：有就要求命中同一条规则。样本单独分析（不含整批规律）。

## 6. `config/jira.json`

字段配置见页面“配置 → Jira 与接口”。账号不在这里：`JIRA_BASE_URL`、`JIRA_EMAIL`（Cloud）、`JIRA_API_TOKEN` 只放环境变量。
## 6.1 `config/tap.json`（TAP 接口，只放本机）

```json
{"url": "http://tap.公司域名/实际接口路径", "exact": true, "method": "POST",
 "body": {"logId": "{{logId:int}}", "pageSize": 2000},
 "headers": {"Workspace-Id": "…", "Project-Id": "…", "Saas-Id": "…"},
 "secretHeaders": {"x-Auth-Token": "TA_TAP_TOKEN", "Csrf-Token": "TA_TAP_CSRF", "Cookie": "TA_TAP_COOKIE"}}
```

由 `ta.py tap setup` 从浏览器复制的 cURL 生成（`I.tap_from_curl`）：请求体里放 logId 的位置写成 `{{logId}}`（`:int` 按数字发；写成 `["{{logId}}"]` 表示一次传全部 logId，否则逐个请求再合并）；`headers` 是固定请求头；`secretHeaders` 是“登录凭证请求头 → 环境变量名”，值只在环境变量里，请求时从环境变量读进内存（`I.tap_plan`）。旧写法 `{"url": "https://tap.xxx", "tokenHeader": "Authorization"}` 仍然可用：`exact` 不为 true 时 `url` 只取域名、接上 `/api/task/automation/test/result/list`，POST `{"logIdList": [...]}`，凭证 `TA_TAP_TOKEN`。返回取最长的用例列表（`data` 是字符串、分页 `data.records` 都行）。**这个文件不发给页面、不进分析报告、不写进 jira.json**，页面只知道“配没配好”（`meta.tapReady`）；不要随 skill 分享（已在 .gitignore）。
`system` 是默认值，批次有系统时用批次的；`rootCauseField` 填了就把分类代码写进这个字段。`rerunUrl` 填了之后，“一键重跑”会 POST `{"run": 批次名, "cases": [用例ID]}`。
每张单自动加两个标签：`triage-<草稿编号>`（防止重复提交同一张草稿）、`tasig-<报错指纹>`（提交前查有没有未关闭的同一报错的单）。

## 7. 本机服务接口（`ta_server.py`）

只能本机访问；POST 必须带请求头 `X-TA: 1`。服务启动后先返回页面，数据在后台加载，接口等加载完再响应。

| 接口 | 作用 |
|---|---|
| `GET /api/ping` | 心跳（`ready`：数据是否加载完） |
| `GET /api/state` | 全部数据和分析结果（列表不含完整日志） |
| `GET /api/case/detail?uid=` | 证据抽屉：完整日志、证据、截图识别文字、自动看图 |
| `POST /api/parse` → `/api/parse/preview` → `/api/import` | 解析文件、预览字段对应、导入（`tap: [logId]` 从 TAP 接口取；`info.mode = "rerun"` 导入重跑结果；`info.system` 指定系统） |
| `POST /api/run/update`、`/api/run/delete` | 改批次信息、删除批次 |
| `POST /api/case` | 写人工记录 `{uids, set: {obs | ai | dataCheck | override | review | planSet | rerun | ...}, by}` |
| `POST /api/history/forget` | 删除一条历史记忆 |
| `POST /api/shots/add`、`/del`、`/match` | 补截图 |
| `POST /api/rules/save`、`/reset`、`/import`；`GET /api/rules/file` | 判断规则 |
| `POST /api/lexicon/save` | 提示词库（团队的） |
| `POST /api/custom/save`、`/test` | 自定义规则 |
| `POST /api/basis/parse`、`/add`、`/apply`、`/toggle`、`/delete` | 新增依据：预览识别结果、新增、AI 写回转换结果、停用 / 启用、删除 |
| `POST /api/corrections/add`、`/adopt`、`/delete` | 纠错样本、采纳候选规则 |
| `POST /api/jira/new`、`/update`、`/csv`、`/payload`、`/submit`、`/cfg` | Jira |
| `POST /api/rerun/send` | 发起重跑 |
| `POST /api/settings` | 个人设置（`reviewer`、`idleMin`） |
| `GET /api/export/cases.csv?run=`、`/api/report.html?run=` | 导出失败分诊、下载分析报告 |
