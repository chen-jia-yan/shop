# 失败分类标准（Taxonomy）

本文件是分类的唯一标准。分类本身（名称、颜色、判别标准、处理方、默认重跑建议）在 `config/categories.json`，可以扩充；判断只由 `scripts/ta_engine.py` 完成（页面和命令行都调用它）；关键字在 `config/rules.json` 的 `rules`，截图 / 弹窗原文对应分类在 `lexicon`（提示词库），团队自己的规则在 `custom`。改判断逻辑要同时更新本文件和 `ta_engine.py`，并运行 `python scripts/ta.py check`。

## 分类

分类代码同时是 ROTQA Jira 的 Root Cause 值（配置了 Root Cause 字段 ID 时随单提交）。

| 代码 | 名称 | 判别标准 | 处理方 | 默认重跑 | 提 Jira |
|---|---|---|---|---|---|
| `Environment` | 环境问题 | 执行环境本身不可用，和被测功能无关：执行机桌面断开、数据库 / 后台服务不可用或连接中断、浏览器 / 设备起不来、连续多个用例同一报错直到结束 | 测试（联系环境负责人） | 立即重跑 | 否（大面积时建一张环境单） |
| `Deployment` | 部署问题 | 环境可用，但版本、配置、参数、代码值没部署到位：`Requested value 'xxx' was not found`、`Cannot get xxx Config`、`Could not load assembly`、`Invalid object name` | 部署 | 部署后重跑 | 是 |
| `Popup_Interference` | 弹窗干扰 | 流程里出现了脚本没处理的弹窗，挡住后面的操作：公告、会话过期、`Warning / Assignment Policy`、残留窗口 | 测试 | 立即重跑 | 否（反复出现时给脚本加弹窗处理） |
| `Automation_script` | 脚本问题 | 脚本本身不对：定位不准（多个匹配）、时机不对（控件灰色就去点）、流程步骤没走到、选项名写错、测试代码错误 | 测试 | 修好后重跑 | 否 |
| `Data-Issue` | 测试数据问题 | 测试数据不满足用例前提：保单被占用、数据已被消耗、日期或格式不符（`mm/dd/yyyy`）、数据不存在 | 测试 | 换数据后重跑 | 否 |
| `Valid_Change` | 需求变更 | 产品按需求改了，脚本还按旧的写（选项改名、字段 / 界面调整）。**必须人确认** | 测试 | 改脚本后重跑 | 否 |
| `PreventProdIncident` | 疑似产品缺陷 | 被测系统的行为确实错了，自动化提前拦住了线上问题：业务结果和预期不符、未处理异常 / 崩溃、数据核查正常系统仍报错。**必须人确认** | 开发 | 不需要 | 是 |
| `Not-an-Issue` | 不是问题 | 不需要任何人修：重跑通过且什么都没改（偶发）、预期行为、执行被人为中止 | — | 不需要 | 否 |
| `TBD` | 待判断 | 证据不足，或日志和截图真正矛盾 | 待定 | 看清原因再定 | 否 |

**和业界做法的对应**：ReportPortal 的缺陷类型是 Product Bug / Automation Bug / System Issue / No Defect / To Investigate；Allure TestOps 按 Product defect / Test defect / Environment 归类并支持“缺陷自动规则”。这里把 System Issue 拆成 Environment（环境不可用）和 Deployment（没部署到位）两类，因为处理人不同；把 Automation Bug 拆成 Automation_script、Data-Issue、Popup_Interference，因为改的东西不同；Valid_Change 对应“预期结果已过时”，单独列出是为了不把需求变更误报成缺陷。`TBD` 对应 To Investigate。

**新增一类**：在 `categories.json` 照格式加一项（code、name、color、owner、rerun、criteria、evidence），再在提示词库或自定义规则里写上会判成它的条件。旧版本的分类代码（`ENVIRONMENT`、`SCRIPT_ISSUE`、`TEST_DATA`、`PRODUCT_DEFECT`、`POPUP_INTERFERENCE`、`NEEDS_HUMAN`）会自动换成新的（`alias`）。

## 判定等级

每个失败用例除了分类，还有一个判定等级，决定要不要人看：

| 等级 | 什么时候 |
|---|---|
| `rule` 规则确认 | 规则命中、证据直接说明原因（`confirmed`） |
| `history` 历史确认 | 规则没能确认，但同一个报错指纹（有截图原文时加上原文）以前人工确认过；笼统的报错（掩盖型、找不到窗口、控件灰色…）没有截图原文时不套用 |
| `ai` AI 确认 | AI 看截图写的观察让规则得出了确认结论（例如读出 `Database … is currently unavailable`），或 AI 判断引用的原文（quote）在截图文字 / 日志里能找到 |
| `shot` 截图确认 | 自动看图找到弹窗、弹窗原文命中清单，或截图是锁屏 / 黑屏，且日志没确认别的原因 |
| `manual` 人工改判 | 人改过分类 |
| `suggest` 建议 | 只有线索；Valid_Change、PreventProdIncident 不管证据多强都停在这一档 |
| `pending` 待判断 | 分类是 TBD |

“建议 / 待判断”且没被复核（√）的进入“待你看”。

## 判断顺序（先命中先生效）

0. **先看整批**：断崖（某个用例之后连续因环境失败到结束，起点之前那条标“环境中断边界”）、通过用例里的同样报错、残留窗口。
1. **自定义规则**（`custom`）。
2. **环境（日志）**：`ENV1`（`env_exceptions`）、`ENV2` / `ENV-DESK`（`env_patterns`：连接中断、数据库不可用、no active desktop、SetCursorPos…）。
3. **环境（截图原文）** `SHOT-ENV`：日志只是现象、截图上的原文命中 `env_patterns`。
4. **大面积同一报错** `ENV3`（建议）：同一报错 ≥ `mass_min_cases` 个、占失败 ≥ `mass_ratio`%，并且执行顺序连续或在 `mass_window_min` 分钟内。
5. **系统提示**（日志里的弹窗 / 校验信息，以及截图原文；先看日志再看截图）：
   - `SYS-EMPTY` → TBD：弹窗出现了但文字没读到，也没有截图原文；
   - `LEX` 提示词库：原文命中词条 → 词条的分类和判定（指定系统的词条先于通用词条）；
   - `DATA-LOCK` → Data-Issue（`lock_messages`）；核查“被本批次前面的用例占用” → `CHK-LOCK1` Automation_script；
   - `SYS-CFG` → Deployment（建议，`config_messages`）；核查：没部署 → Deployment，配置正确仍报错 → PreventProdIncident，本来不支持 → Automation_script（`CHK-CFG`）；
   - `SYS-CRASH` → PreventProdIncident（建议，`crash_messages`）；
   - `OBS-POPN` → Popup_Interference：截图里的弹窗文字在 `noise_popups`。
6. **原生对话框**：`POP1`（干扰清单）→ Popup_Interference；`POP1-未知` → TBD。
7. **业务报错**（`business_errors`）：只凭文字分不清数据还是系统 → `BIZ3` TBD，人工核查数据后：数据有问题 → `BIZ1` Data-Issue；数据正常 → `BIZ2` PreventProdIncident。业务报错弹窗不是干扰。
8. **网页弹框** `POP2` / `POP3` → Popup_Interference。
9. **桌面端控件（pywinauto）**：`MASK1` 掩盖型 → TBD（看截图）；`DSK-AMB` → Automation_script（确认）；`DSK-OPT` 下拉框无此选项 → Automation_script（建议；核对后：改名 → Valid_Change、写错 → Automation_script、本应存在 → PreventProdIncident）；`DSK-DTP` 日期设置失败 → Automation_script（建议；核查日期不符 → Data-Issue）；`DSK-VIS` → Automation_script（建议）；`DSK-DIS`、`DSK-NF`、`GEN1` → TBD（看截图）。
10. **网页脚本**：`SCR2` 定位写错、`SCR3` 测试代码错误 → Automation_script；`SCR1` 找不到元素 / 超时 → Automation_script（建议，截图空白时改为疑似缺陷）。
11. **断言**：`AST1`（有期望值和实际值）→ PreventProdIncident（建议；期望值可能已过时 → Valid_Change）；`AST2` → TBD。
12. 都没命中 → `NONE` TBD。

## 日志和截图怎么合起来

- **日志能确认的（`confirmed` 且不是 TBD）以日志为准**，截图提示的另一种可能写进依据，不改结论。
- **日志只是现象时，截图原文就是原因**：截图原文和日志里的系统提示一起参与第 3、5 步。
- 截图观察（人工 / AI 写的 `obs`）还按现象修正没确认的结论：

| 现象 | 规则 | 结果 |
|---|---|---|
| 页面正常，控件在屏幕上 | `OBS-OK` | Automation_script（人工写的：确认；AI 写的：建议） |
| 有弹窗，没抄文字 | `OBS-POP` | Popup_Interference（建议） |
| 有弹窗，文字不在任何清单 | `OBS-POPU` | TBD（补进提示词库） |
| 页面空白、报错页、一直加载 | `OBS-BLANK` | PreventProdIncident（建议，先重跑） |
| 停在别的窗口 / 页面 | `OBS-OTHER` | Automation_script（建议，先重跑） |
| 控件灰色 | `OBS-DIS` | Automation_script（建议：前置步骤没走到就去点了） |
| 锁屏、黑屏、远程桌面断开 | `OBS-DESK` | Environment（确认） |

- AI 写的观察：读出的**原文**让规则得出确认结论（环境、提示词库直接确认、锁单、干扰弹窗）→ “AI 确认”；只是现象 → “建议”。
- 截图自动识别的文字（`ocrText`）：只在没有人工 / AI 原文时用，用了而结论变了 → 建议。

## 重跑建议

| 建议 | 什么情况 |
|---|---|
| `go` 立即重跑 | Environment（环境恢复后）、Popup_Interference、环境中断边界、可能偶发（找不到窗口 / 元素、控件不可见、读不到文字的弹窗、停在别处、页面空白、断言不一致）、有残留窗口 |
| `fix` 处理后再重跑 | 还没做人工核查的；Deployment（先部署）；Data-Issue；Automation_script；Valid_Change；掩盖型；证据不足 |
| `no` 不需要 | PreventProdIncident、Not-an-Issue、重跑产生的第 2 次记录 |
| `other` 其他安排 | 只能人工设置，要写明怎么安排 |
| `done` 已重跑 | 重跑通过 → 偶发（原因没查清的 TBD 自动归为 Not-an-Issue，不提单）；同一报错 → 必现，两次写进同一张单；报错不同 → 第 2 次单独分析 |

复核时可以改任何一条的重跑安排（人工设置优先）。

## 跨批次标记（不改变分类）

同一系统的同一个用例和之前几批比：`new` 新出现（上一批还通过）、`persist` 持续失败（连续多批同一报错）、`flaky` 不稳定（最近几批时过时不过）、`known` 已知问题（同一报错指纹已经提交过 Jira）。

## 规则维护

见 `maintenance.md`。PreventProdIncident 被误分到其他类别是最严重的错误（会漏掉真实缺陷），加规则时优先检查这一类的纠错样本。
