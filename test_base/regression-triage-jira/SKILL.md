---
name: regression-triage-jira
description: 分析自动化回归测试（TAP 平台上的 NBS / LAS / Smart / Claims）的失败用例。导入执行结果（TAP 执行记录 logId、报告链接、cURL、报告网页 .html/.mhtml、JSON、CSV、JUnit、Allure），日志和截图一起看（截图文字识别、自动看图、AI 看图、提示词库、历史记忆），把每个失败用例归入 Environment / Deployment / Popup_Interference / Automation_script / Data-Issue / Valid_Change / PreventProdIncident / Not-an-Issue（证据不足为 TBD 待判断），同一报错归成一组，给出判定等级和重跑建议；在本机页面上复核（√）、安排重跑、分派，按 ROTQA 格式起草 Jira，人工审核后导出或提交。用于：回归跑完有失败用例、“分析本次回归失败”“这些 case 为什么挂了”“帮我把失败用例提 Jira”“这个弹窗是哪来的”“打开测试分析助手”。
compatibility: Windows + Python 3.10+（只用 Python 自带的库，不用 pip 安装）。截图文字识别用 Windows 自带 OCR。提交 Jira 需要本机环境变量 JIRA_BASE_URL、JIRA_API_TOKEN（Cloud 还要 JIRA_EMAIL）。
metadata:
  owner: IT QA team (Guangzhou)
  version: "3.5.0"
  jira-project: ROTQA
---

# 回归失败分诊与 Jira 起草（测试分析助手）

skill 自带一个本机页面（只有一份：`scripts/ta_assets.py`），只负责显示和操作；**分析、导入、截图识别、Jira 起草和提交全部由 `scripts/` 的 Python 完成**，页面和命令行同一套判断。服务只监听 127.0.0.1，数据不出本机。

## 怎么用

| 场景 | 做法 |
|---|---|
| 测试同事日常使用 | 双击桌面的“测试分析助手”（第一次运行 `python scripts/ta.py shortcut` 创建），或双击 `打开测试分析助手.bat`。页面立即打开，数据在后台加载 |
| 用户把报告交给 AI 分析 | 按下面“AI 分析的三步”走。**最终产物是分析报告 `测试分析报告.html`**（就是助手页面，数据和截图都在这一个文件里，可以转发） |
| 导入重跑结果 | 页面“数据导入”选“重跑结果”；或 `ta.py analyze <文件> --rerun-of <批次>`。会自动对比：通过 → 偶发；同一报错 → 必现；报错不同 → 第 2 次单独分析 |
| 改规则、改代码之后 | `python scripts/ta.py check`；改了 scripts/ 代码再跑 `python evals/selftest.py` |

## 最终产物（固定，每次必须有）

**每次分析都必须产出分析报告 `workspace/reports/<批次名>/测试分析报告.html`，并把这个路径发给用户。** 它就是助手页面本身（工作台、失败分诊、重跑、分派、Jira、配置），数据、截图、日志都在这一个文件里，双击就能打开，可以转发给别人看。

- `ta.py triage`、`ta.py analyze`（含导入重跑结果）、`ta.py record` 都会自动生成 / 更新报告，并打印“分析报告：<路径>”。
- 用户已经在页面里导入和分析的，最后运行 `python scripts/ta.py report <批次>` 生成报告。
- 结束前检查命令输出里有“分析报告：”这一行；没有就运行 `ta.py report`。**没有报告不算完成。** 不要另外手写 HTML、Markdown 报告或别的页面代替它。
- **只用本 SKILL.md 所在目录里的脚本**：命令写成 `python <本 SKILL.md 所在目录>/scripts/ta.py …`，不要用电脑上别处的旧副本，也不要沿用以前对话里的路径。每条命令第一行会打印 `测试分析助手 v<版本> · <目录>`，**版本必须和本文件开头的 version 一致、目录必须是本 skill 的目录**，不一致就停下来告诉用户“电脑上有旧版 skill 在运行”。第二行如果是 `✗ 页面文件和 SKILL.md 版本不一致`，说明 `scripts/ta_assets.py`（页面）缺失或是旧的（这时不会生成报告），把这段提示原样告诉用户，让用户把新版的 `scripts/` 和 `SKILL.md` 一起复制过去，不要自己改页面文件或另做页面。skill 目录里如果还有以前的 `assets/` 文件夹，不用管，程序不会读它。
- **只发本次命令打印的报告路径**：不要打开 `workspace/reports/` 里以前生成的报告，也不要自己写 HTML 页面。打开的页面左上角会显示 v<版本>，和本文件一致才对。
- 报告默认显示这一批，同时带着这一批之前 90 天内的批次（只有列表数据，不含截图和日志），工作台的周期统计、趋势、各系统对比才完整。报告只能查看；要确认、改分类、重跑、提 Jira，在助手里操作（报告右上角“在助手中打开”）。

## 判断原则：日志和截图合起来看

1. **日志能确认原因时以日志为准**（例如 `There is no active desktop`、`Contract is currently used by other user`、`ElementAmbiguousError`）。
2. **日志只是现象时，截图上逐字读到的系统提示就是原因**：`'NoneType' object…`、`'bool' object has no attribute`（掩盖型）、找不到窗口、控件灰色、`Exception: job cannot submit` 这类日志只说明“没做成”，要看截图上弹了什么。例如截图上是 `Database … is currently unavailable` → Environment；`Requested value 'LHK' was not found` → Deployment；`Warning / Assignment Policy` 弹窗 → Popup_Interference；`All short date format are in mm/dd/yyyy` → Data-Issue。
3. 截图原文怎么对应分类，写在**提示词库**（`config/rules.json` 的 `lexicon`，页面“配置 → 判断依据”里能看到全部），按系统（NBS / LAS / Smart / Claims）区分。新原文第一次遇到时人工改判，助手会自动生成候选依据，在“判断依据 → 纠错样本”一键采纳；也可以在“判断依据 → 新增依据”写一句话（例如：LAS 弹窗提示 “Policy is being edited” 时判为测试数据问题），能认出原文和分类的马上生效。
4. 同一个报错（加同一段截图原文）**以前人工确认过的，直接套用**（历史记忆，等级“历史确认”）。

## 判定等级：决定要不要人看

| 等级 | 含义 | 要不要人看 |
|---|---|---|
| 规则确认 | 日志里的报错直接说明原因 | 不用 |
| 历史确认 | 同样的报错以前人工确认过 | 不用 |
| AI 确认 | AI 看截图后判断，且引用的原文在截图文字 / 日志里能找到 | 不用（可抽查） |
| 截图确认 | 自动看图找到的弹窗原文 / 锁屏画面说明了原因 | 不用 |
| 人工改判 | 人改过分类 | 已看过 |
| **建议** | 只有线索；**Valid_Change、PreventProdIncident 最高只到这一档，必须人确认** | **要** |
| **待判断** | 证据不足 | **要** |

页面上“建议 / 待判断”且没打 √ 的，就是“待你看”。点“确认”打上 √（复核人 + 时间）；改分类会自动存成纠错样本并记进历史记忆。

## AI 分析的三步

规则只认关键字、看不到图片。AI 负责补两块：**看截图**、**读懂报错的意思**。

1. **一条命令完成导入和分析**：`python scripts/ta.py triage <报告链接或文件> --name 批次名 --env U401 --system LAS`（系统不写会自动识别）；从 TAP 直接取用 `python scripts/ta.py triage --tap <logId>[,<logId>…] --name 批次名`（接口配置在本机文件 `config/tap.json`，页面上不显示。还没配置或凭证过期时，让用户在浏览器 F12 → Network 里右键取用例的那条请求 → Copy as cURL，自己在命令行运行 `python scripts/ta.py tap setup`；**不要让用户把 cURL、Token、Cookie 发到对话里**。接不通时先跑 `python scripts/ta.py tap <logId>` 看哪一步有问题）。会导入、识别截图文字、分析、生成报告、后台打开页面，并打印结论和“还要看截图”的清单（同一组只列一张代表截图）。用户已在页面导入的，用 `ta.py list` 找批次，跳到第 2 步。
   - 输出里有“有 N 条新增依据还没转成规则”时：先运行 `python scripts/ta.py basis`，逐条把同事写的描述转成提示词库词条（`lexicon`）或自定义规则（`custom`），转不了的写 `reject` 并说明原因，存成 json 后 `python scripts/ta.py basis apply 文件`。只用描述里写明的原文，不要猜。
2. **看截图**：`python scripts/ta.py shots <批次>` 给出要看的用例、截图完整路径、`checklist`（看图时逐项抄下来的内容）、`categories`（每类的判别标准）。先打开第一张截图确认自己能看图；看不到图片（模型不支持或只拿到文件名）→ 告诉用户“当前模型不能看图”，只依据报错、`ocr_text`、`auto_look` 判断。
   对每条代表截图按 `checklist` 看：**弹窗标题和正文逐字抄**（不翻译、不概括、看不清不写），窗口标题，红字提示，按钮是否灰色，停在哪个窗口。
3. **写入**：存成 `ai.json`，运行 `python scripts/ta.py record ai.json`（会打印前后变化，并更新分析报告）：
   ```json
   [{"uid": "R3#9", "obs": {"kind": "popup", "text": "Requested value 'LHK' was not found."},
     "ai": {"cat": "Deployment", "reason": "截图弹窗：代码值 LHK 在测试环境不存在", "quote": "Requested value 'LHK' was not found", "short": "代码值 LHK 缺失"}, "group": true},
    {"uid": "R3#17", "obs": {"kind": "other"}}]
   ```
   - `obs.kind` 从 `obs_kinds` 选；`obs.text` 是截图上的原文。写了 obs，规则会用原文重新判断（提示词库、环境、锁单、干扰弹窗），很多不用再写 `ai`。
   - 规则仍判不了、AI 能判断的，写 `ai`：`cat` 用分类代码，`reason` 一句依据，**`quote` 照抄截图或日志里支撑结论的原文**（能在截图文字 / 日志里找到 → “AI 确认”，否则 “建议”），`short` 是表格里显示的 4–10 个字的短语。
   - `"group": true`：同组（`same_as`）的用例一起写入 AI 判断。撤销某条写 `"obs": null` 或 `"ai": null`。
   **最后一步（必须）**：确认输出里有“分析报告：<路径>”（`record` 会自动更新；没有就运行 `python scripts/ta.py report <批次>`），把这个路径发给用户。

## 给用户的结论：简洁，按原因归组

不逐条长篇分析。按分类 → 同一原因归组，每组三行以内：

```
批次 LAS-HK-Regression（LAS）：执行 51，失败 40，归为 12 个原因；助手已确认 36 条（90%），待你看 4 条。
■ 环境问题 27 条
  1. 执行机桌面断开（no active desktop）— No.26–51 ｜ 规则确认 ｜ 恢复执行机后重跑
  2. 截图：数据库不可用（Database INGPOSU401 is currently unavailable）— No.4 ｜ AI 确认 ｜ 重跑
■ 部署问题 1 条
  3. 代码值 LHK 缺失（Requested value 'LHK' was not found）— No.9 ｜ AI 确认 ｜ 部署后重跑
■ 待你看
  4. No.14 下拉框没有 'Reversal'：脚本写错还是需求改名？手工打开下拉框核对
报告：workspace/reports/…/测试分析报告.html（页面“失败分诊”里确认 / 改分类，“② 重跑”安排重跑，“③ 分派”复制表格）
```

数字直接用 `ta.py show` / `triage` 打印的结果，不自己算。

## 铁律

1. **结论必须有证据。** 引用日志或截图原文；证据不足就是 TBD，写明还缺什么，不猜。
2. **日志已确认的结论不改。** AI 只补“建议 / 待判断”的用例（已确认的用例写了 obs 或 ai 也不会改变结论）。日志和截图真正矛盾时写进依据，交给人判断。
3. **原文逐字。** `obs.text`、`quote` 必须是截图 / 日志上的原文；编出来的 quote 不会被认作“AI 确认”。
4. **Valid_Change、PreventProdIncident 只能是建议。** 是不是需求变更、是不是产品缺陷，要人确认后才算数、才提单。
5. **只用 `ta.py record` 写入。** 不直接改 `workspace/` 里的文件；页面开着时 `record` 会通过页面的服务写入。
6. **数据库状态不能推测。** “数据不存在 / 数据正常”只能来自人工核查结果。
7. **业务报错弹窗不是干扰。** 只有 `noise_popups` 和提示词库里归为 Popup_Interference 的才算干扰。
8. **未经人工审核不写入 Jira。** 只有页面上“审核通过”的单才能导出或提交；提交前先预检（按报错指纹标签 `tasig-…` 和用例ID 查重）。
9. **账号只放环境变量。** Jira Token、TAP 凭证（TA_TAP_TOKEN / TA_TAP_CSRF / TA_TAP_COOKIE）不写进页面、配置文件或对话；TAP 接口地址和 Workspace / Project / SaaS id 只在本机 `config/tap.json`，不要在对话或报告里写出来。
10. **每次都交付分析报告。** 最终产物固定是 `测试分析报告.html`（助手页面），用 `ta.py` 生成，不自己另做页面或文档代替；路径必须发给用户。

## 文件

```
打开测试分析助手.bat      双击启动
SKILL.md / README.md
scripts/
  ta_assets.py           页面（唯一一份）：core 框架、home 工作台和导入、triage 分诊和证据、rerun 重跑和分派、jira、config
  ta.py                  命令行：open / triage / analyze / list / show / shots / record / report / export / ocr / basis / tap / check
  ta_engine.py           判断逻辑（唯一一份）：分类、判定等级、日志 + 截图合并、提示词库、归组、跨批次、洞察
  ta_import.py           读取报告：链接、cURL、html/mhtml（含截图）、json、allure、junit、csv
  ta_ocr.py / ta_shot.py 截图文字识别、自动看图（弹窗、白屏 / 黑屏、和正常截图对比、同类截图分组）
  ta_store.py            工作区：批次、人工记录、复核、历史记忆、纠错样本、规则、Jira 草稿
  ta_jira.py             Jira 起草、检查、CSV、提交（urllib）
  ta_server.py           本机服务（127.0.0.1）
config/
  categories.json        分类（代码 = Jira Root Cause；名称、颜色、判别标准、处理方、默认重跑），可扩充
  rules.json             判断规则 + 提示词库 + 自定义规则 + 修改记录（团队共用）
  rules.default.json     默认规则和默认提示词库（升级时新增的自动合并进来）
  corrections.json       纠错样本（团队共用）
  jira.json              Jira 字段配置
  tap.example.json       TAP 接口配置示例（`ta.py tap setup` 从 cURL 生成 tap.json，只放本机，不分享）
evals/                   check_consistency.py（基准样本）、selftest.py（自检）
references/              分类标准、分析方法、维护方法、数据格式、Jira 模板
workspace/               运行时数据（本机）：runs/、history.json（历史记忆）、reports/<批次名>/测试分析报告.html
```

## 参考

- 分类标准：`references/taxonomy.md`
- 分析方法：`references/root-cause-method.md`、`references/evidence-and-screenshots.md`、`references/popup-catalog.md`、`references/pywinauto-desktop.md`
- 维护（提示词库、自定义规则、纠错样本、改代码）：`references/maintenance.md`
- 数据格式：`references/data-contract.md`；Jira 格式：`references/jira-template.md`
