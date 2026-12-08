---
name: policy-pdf-compare
description: 直接比对新旧两版保单 PDF（一个或多个 case），找出内容差异、精确截图、AI 逐条核对，用户在可交互的审核页确认后生成 Word、Excel 交付文档。不依赖 difference_after_ignore.html。用户说“对比新旧 PDF / 保单对比 / 出差异文档”且给的是 PDF 文件夹或 PDF 文件时使用。
version: "0.4.1"
---

# policy-pdf-compare（新旧保单 PDF 直接对比）

**分工：** 找差异、定位、截图全部由工具完成，结果可复现。AI 负责逐条核对、看截图、写标题和说明。

**AI 不能做的事：**
- 不自己写代码比对；
- 不改 `.pdfcmp` 里的任何文件；
- 不删差异。

数据只在本机，不上传。

工具在本 skill 的 `scripts/pdfcmp` 文件夹。下文用 `<T>` 代表这个文件夹的完整路径。

## 第 0 步：第一次使用（或更新 skill 后）

```
pip install pymupdf python-docx openpyxl
python "<T>" selftest
```

必须看到 `自测：N/N 通过`。有 ✗，就停下来，把输出原样给用户，不要继续。

## 第 1 步：对比

```
python "<T>" run --old "<旧版文件夹或PDF>" --new "<新版文件夹或PDF>" [--out "<输出文件夹>"] [--cases 1,3]
```

- 文件夹里按文件名中的 `Case<编号>` 配对，旧版和新版编号要一致。单个 case、多个 case 用同一条命令。
- 不写 `--out` 时，输出放在新版文件夹旁边的 `对比结果` 文件夹。

输出里要看三样：
- 每个 case 的**自检是否通过**。不通过就停下，运行 `python "<T>" diag`，把输出给用户；diag 的输出只有统计数字。
- **要交付候选**条数和**已过滤**条数。
- `for_ai.json` 的路径。

## 第 2 步：AI 核对（必须做完）

读 `for_ai.json`。**下面所有判断都用每条的 `id`，不用 D / F 编号。**

这些是测试用例生成的保单，用于版本回归对比；`for_ai.json` 里的姓名、地址、邮箱、证件号、电话、长串数字已经替换成 `[NAME]` `[ADDRESS]` `[EMAIL]` `[ID]` `[PHONE]` `[NUMBER]`。你的任务只是比较两版文字有没有不同，**不需要、也不要去 PDF 原文或截图里读取个人信息，更不要把它们写进 ai.json**。说明里引用文字时，照 `for_ai.json` 里的写法抄（包括这些占位符）；保单信息页的变化只写字段名，例如 `Policy issue date is different`。万一写进了，`edit` 会自动换成占位符并提示。

### 交付规则（和同事现有的交付一致，工具已自动处理）

- **版本号**：页脚版本号变了的每一种（例如 `V042024H → V062025H`），只交付一条，截一张带版本号的页。一份 PDF 有两种以上版本号变化，就有两条以上。
- **版本号页范围里的其他改动**：工具认为是版本号变化带来的，**归到那一条版本号里，不单独交付、不单独截图**。它们在 `for_ai.json` 的 `covered_by_range` 里，不需要你判断。版本号那一条的 desc 要写清楚页范围，例如 `Pages 3–60: version code V042024H → V062025H. Other differences on these pages are caused by the version change.`（页范围见那一条的 `covers.page_range`）。
- **整页新增 / 删除**（例如新版多了几页 Endorsement）：一条，截两组整页图：新增开始的那一页、和旧版重新一致的那一页。desc 写 `New pages X–Y added (…), before old page Z`。这几页里的文字改动也归到这一条。
- **版本号范围以外的改动**（例如金额、措辞）：照常单独交付、截图。

### 2.1 逐条判断 `differences`

每条包含：
- `changes`：每个改动的旧 → 新；
- `old_paragraph` / `new_paragraph`：两边的整段原文；
- `section`：所在章节；
- `cases` / `in_cases`：出现在哪些 case；
- 两张截图的路径。

1. **是不是真的内容变化**（写进 `judge`）。逐字比 `old_paragraph` 和 `new_paragraph`。
   - 只要有一个词、数字、标点不同，就是真变化：`{"real": true, "evidence": "照 changes 抄的一个旧词或新词"}`。**evidence 必须是这一条 changes 里的原文**，工具会检查；写不出来说明没看这一条，验收不会通过。每一条都要单独看、单独写，不能批量套用。
   - 文字其实一样（工具误判），写 `{"real": false, "reason": "具体原因"}`。拿不准一律写 true。
2. **看两张截图**（写进 `shot_ok`）。打开 `screenshot_old` 和 `screenshot_new`，确认三点：
   - 两张图是同一处内容；
   - 红框框住了改动的词，或者虚线标出了插入位置；
   - 没有截到别的段落。
   
   全部满足写 `true`；否则写一句原因，交付时这条会标“截图需人工核对”。
3. **写标题和说明**（`title` / `desc`），用英文，和同事现有的写法一致。
   - **title**：短句，例如 `"Designated wording removed in note (8)"`、`"Version code is different"`、`"New section added: Supplement Extra Benefits"`。
   - **desc**：一到两句。先写在哪个条款或表格，再逐条写 `“旧” → “新”`（新增写 `added “…”`，删除写 `removed “…”`）。如果只出现在部分 case（`in_cases` 不是全部），写明是哪些 case。最后写 `Please confirm.`。
   - 引号里的文字**必须照抄原文**，工具会检查，抄错不能通过。不要推测原因。
   - **同一种改动只写一次，用完整的短语写。** 工具按词切分改动，同一个改动可能被切成 “of Part 1” 和 “Part 1 of” 两种样子。说明里要合起来写成完整短语，例如 `“Section 7 of the Supplement” → “Section 7 of Part 1 of the Supplement” (also Section 8)`，不要原样列出切碎的片段。
   - 一条里改动很多时（`changes` 超过 5 个），按“同一种改动”归类写，每类一句，不要逐个列出。
   - 不是真变化的，不要写在 desc 里，要用 `judge` 标 false。

### 2.2 确认 `filtered_to_review`

这些是工具过滤掉的“每次生成都会变的值”“只是挪了位置”“读取顺序不同”。逐条看 `filtered_because` 和原文：
- 过滤得对，把 id 放进 `filter_ok`；
- 其实是真变化，写进 `restore`：`{"id": "原因"}`，然后像 2.1 一样补上 `title`、`desc` 和 `shot_ok`。

“只是换行”的那一类文字完全相同，不需要确认。

### 2.3 按条款合并与分组（必须做）

候选里同一个条款的改动常常分散成好几条，交付前要合并、分组。**只用 `merge`、`split`、`group` 三个字段，不删任何一条。**

**第一步：按条款合并（`merge` / `split`）。** 交付的粒度是**一个条款（Provision / Section / 表格）一条 Difference**，和同事现有的交付一致，例如 “Provision 4(b) is different, Sample case 1, 4, 11”。
- 工具已经把同一个条款标题下、页码相近的改动自动合好了，见 `for_ai.json` 的 `merged_groups`：`head` 是组头，`members` 会列在 Word 的 “Also at:” 下面，前 3 处还会附截图。
- **组头的 title / desc 要概括整组。** title 写条款名，例如 `"Provision 4(b) is different"`、`"Benefit Schedule item 3 is different"`。desc 按“同一种改动”分句，每句写 `“旧” → “新”`，最后写涉及的 case 和 `Please confirm.`。
- 自动合并合错了（同一个标题下其实是两个不相干的条款），把不该合的 id 写进 `split`，它会单独成一条。
- 工具没合到、但其实属于同一个条款的（例如条款标题没认出来），用 `merge` 合起来：`[["组头 id", "其他 id", ...]]`。`merge_hints` 是“同一种改法出现在不同位置”的建议，同一个原因的也可以合。
- **不该合的情况：**不同条款；同一条款里原因完全不同、开发需要分别确认的改动；拿不准的。
- 组里每一条仍然要写 `judge`。判为不是真变化的，不会出现在 “Also at” 里。

**第二步：分组（`group`）。** 给每条要交付的 Difference 写一个分组名。Word 会按分组排列，每组前面有组标题；同一组里按页码排列。分组名用编号开头，这样能控制先后顺序：

| 分组名 | 放什么 |
|---|---|
| `1 Version code` | 页眉页脚、版本号 |
| `2 Wording changes` | 措辞修改、条款引用改了（Section / Part 编号等） |
| `3 Added content` | 新增的句子、条款、整节 |
| `4 Removed content` | 删掉的句子、条款 |
| `5 Benefit schedule / amounts` | 保障表、金额、限额、天数等数字 |
| `6 Punctuation / format` | 只改了标点、大小写、写法（HK$ → HKD 等），但确实是变化 |
| `7 To confirm` | 日期 / 编号（待确认）、扫描页变化、看不准的 |

一条同时符合几组时，按改动的主要内容归。同一段里既有新增又有修改的，归 `2 Wording changes`。

### 2.4 写 ai.json 并应用

在输出文件夹里写 `ai.json`，然后运行 `python "<T>" edit "<输出文件夹>/ai.json"`：

```json
{"by": "AI",
 "judge":   {"3f9a1c02e4": {"real": true, "evidence": "designated"}, "5d1e0a9b77": {"real": false, "reason": "both paragraphs read identically"}},
 "shot_ok": {"3f9a1c02e4": true},
 "title":   {"3f9a1c02e4": "Designated wording removed in note (8)"},
 "desc":    {"3f9a1c02e4": "In note (8) of the Benefit Schedule: removed “designated” before “Medical Services”. Please confirm."},
 "filter_ok": ["a1b2c3d4e5"],
 "restore": {},
 "merge": [["a1b2c3d4e5", "f6a7b8c9d0"]],
 "group": {"3f9a1c02e4": "2 Wording changes"}}
```

- 可以分几次写，每次只写新增或修改的部分，内容会累加。
- `edit` 会列出还没完成的事项，按提示补完再运行 `edit`，直到出现 `✓ AI 核对完成`。
- 用户说“D3 / F2 加回来”或“D5 去掉”时，写 `{"human": {"<id>": "include"}}` 或 `{"human": {"<id>": "exclude"}}`，再运行 `edit`。

## 第 3 步：审核页（自动打开），交给用户确认

`edit` 显示 `✓ AI 核对完成` 时，工具会**自动**在后台启动审核服务并用浏览器打开审核页，最后一行是 `审核页已打开：http://127.0.0.1:…/`。全程不需要用户敲命令：
- 后台运行，不开终端窗口，不占用你的终端，只在本机 127.0.0.1；已经开着就直接用，始终只有一个；2 小时没人访问自动退出。
- **你不要另外运行 serve，也不要让用户手动启动任何东西。** 只有浏览器没弹出来、或用户说页面关掉了，才运行 `python "<T>" open`（同样是后台、自动打开）。打不开时把 `~/.pdfcmp/server.log` 的最后几行给用户。
- 审核页是可交互的：用户逐条看，不该交付的点“不交付”，“没放进交付的”里需要单独交付的点“加回交付”，最后点 **“确认无误，生成交付 Word / Excel”**。交付文档只在这一步生成。
- AI 不要替用户点按钮、不要自己生成 Word。

告诉用户（两三句话）：
- 审核页已经在浏览器打开；
- 交付几条，各属于哪几类；版本号的页范围；有几处改动归入了版本号 / 整页增删；
- AI 判为“不是真变化”的有哪几条，每条一句原因；
- 哪几条截图需要人工核对；
- 进度那一行原样给用户：`判断 N/N｜过滤确认 N/N｜截图核对 N/N｜标题说明 N/N｜分组 N/N`。

用户说生成好了以后，运行 `python "<T>" check`，必须看到 `✓ 产物齐全，已是最终版`，再把 `交付文档.docx` / `交付文档.xlsx` 的路径告诉用户。服务会自己退出，不用管；用户想马上关掉时运行 `python "<T>" stop`。

Word 是横版，每页一个 Difference：上面是标题、说明、Sample case、位置，下面是旧版 | 新版两张大截图。如果打开后显示成两页并排，那是 Word 的“阅读视图”，点“视图 → 页面视图”。

## 工具怎么判断（回答用户疑问时用）

- **页眉页脚**：页面上下 15% 以内、在很多页上重复出现的行（新旧两份一起统计，用同一套标准）。字母少于 3 个的（条款编号 “1.”“(a)”）不算。和页码挤在同一行的（“6 LBE VHIS-FPC V042024H”）去掉页码后照样认。页眉页脚不参与正文对比，而是整份文档一起比一遍：同一种页脚文字变了（例如版本号），只报一条。页码：单独一个数字、在常见页码高度或比所有正文都更靠页边，不报。
- **对齐方式**：两边各只出现一次的行做锚点，再逐词比较。表格按行读，两栏页先读左栏再读右栏。
- **过滤，但都能在审核页查到**：
  - 只是换行：去掉空格和行尾连字符后完全相同；
  - 读取顺序不同：词完全相同，只是顺序不同，而且跨多行；或者一处改动里删掉的词和新增的词完全一样；
  - 表头 / 标题跨页重复：一处新增或删除全是整行，而且这些行在同一份文档前后 2 页内原样出现过（表格跨页时重复的表头）；
  - 只有标点不同：去掉标点后字母、数字完全一样（例如 “Section 4;” → “Section 4,”）。**这一类不进交付，但 AI 必须逐条确认**，觉得标点改变了意思的，用 restore 加回来；
  - 项目符号（• ● 和字体里的圆点）不算文字，不参与比较；
  - 挪位置：一段 ≥6 个词，原样出现在别处；或者一处删除 / 新增（≥2 个词）里的每个词，在两边附近几页里出现的次数完全一样（表格跨页、表头重复，字没少也没多）；
  - 每次生成都会变的值：日期或纯数字编号，而且满足以下任一条件：同一个旧值 → 新值在本 case 里替换了多处；和文件名里的生成日期、编号一致；多个 case 的同一位置都变了，而且每个 case 的值都不同。
- **永远不过滤**：金额、版本号、措辞。只出现一次、又没有证据证明是生成值的日期或编号，归为“日期 / 编号（待确认）”，留在交付候选里。
  - AI 判断“日期 / 编号（待确认）”时：如果是保单缮发日、打印日、保单号这类每次出单都会变的值，写 `{"real": false, "reason": "generated at each run (policy issue date)"}`；如果是条款里写死的日期（例如生效日、截止日），写 true。
- **扫描页**：图片数据相同就判为没变化；不同的，比较像素后框出差异区域，需要人工看。
- **自检**：各处差异之间“相同”的部分，两边文字必须真的相同，否则不能出交付。
