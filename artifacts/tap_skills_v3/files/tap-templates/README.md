# 模板库与卡片库（一期）

这是 TAP 知识库「成品模板 + 卡片」一期的交付目录。它不替代现有的 Python 渲染引擎，而是作为引擎之上的一层**内容库**：模型只需挑模板、挑卡片、往槽位里填内容，压力更小、质量更稳。

## 目录结构

```
tap-templates/
├── taxonomy.json          # 分类学：格式 / 场景 / 卡片类别 / 状态（前端筛选项的顺序在这里定义）
├── catalog.json           # 由 build_catalog.py 生成，供前端画廊读取（只含 active 项）
├── cards/                 # 卡片库：单页版式，规定好槽位
│   ├── ppt/               #   32 张演示文稿版式
│   ├── word/              #   20 张 Word 版式
│   └── excel/             #   12 张 Excel 版式
├── templates/             # 成品模板：整套结构 + 示例内容
│   ├── ppt/               #   7 套：经营汇报 · 客户方案 · 产品培训 · 业务介绍 · 功能介绍 · 月度简报 · 服务回顾
│   ├── word/              #   7 套：经营分析 · 理赔指引 · 客户方案 · 功能手册 · 管理办法 · 保单服务指南 · 产品说明书
│   └── excel/             #   7 套：经营看板 · 理赔清单 · 投诉台账 · 合规台账 · 保单台账 · 产品对比 · 统计报表
├── scripts/
│   └── build_catalog.py   # 校验 + 生成 catalog.json
└── selections/            # 预留：模板与卡片的「自由组合」方案存放处
```

## 三个概念

- **成品模板**：一套完整的文档结构（`manifest.json` 声明页序、引用的卡片、默认色系）+ 示例内容（`content.json`）。用户在画廊里看缩略图挑选，改内容即可交付。
- **卡片**：单页版式，`card.json` 里用 `slots` 规定好槽位（字段、长度、数量上下限）和 `fragment` 给出一份示例内容。例如「4 个指标」「5 步流程」。
- **主题**：色系、字体、疏密都是变量，沿用现有的共享配置 `tap-config/`。任意模板可换任意色系，`--theme` 或 `--style` 切换。

## 卡片文件规范

每张卡片一个目录，里面一个 `card.json`：

```json
{
  "id": "ppt.kpi_cards",          // 格式.名字，与 manifest 的 cards 引用对齐
  "format": "ppt",                 // ppt / word / excel
  "name": "指标卡组",
  "category": "stats",             // 只能是 taxonomy.json card_categories 里的 key
  "summary": "3-4 个核心指标…",
  "use_when": "…",                 // 什么时候用
  "avoid_when": "…",               // 什么时候别用（可帮助模型选型）
  "slots": [                       // 槽位约束：模型填内容时按这个填
    {"path": "title", "max_chars": 28},
    {"path": "data.items", "min": 2, "max": 4, "fields": {"label": 8, "value": 7}}
  ],
  "fragment": { "type": "content", "title": "…", "data": { … } },  // 示例内容，与渲染引擎的 block 对齐
  "variants": { … },               // 可选：变体
  "sample": true, "status": "active", "version": "1.0", "updated": "2026-12-10", "owner": "", "confirmed_by": ""
}
```

- `category` 的合法值见 `taxonomy.json → card_categories`。
- `status` 三态：`draft`（待审，不进画廊）/ `active`（已上架）/ `retired`（已下线，可恢复）。
- `fragment` 里的 `type` 就是渲染引擎已有的 block type（PPT 的 `content`/`kpi_cards`，Word 的 `exec_summary`/`faq`/`facts_sheet`…，Excel 的 `ledger_table`/`gantt_tracker`…）。**示例内容与真实字段结构一致**，方便模型照着填。

## 模板文件规范

每套模板一个目录，含两个文件：

- `manifest.json`：模板元信息 + `structure`（页序） + `cards`（引用的卡片 id 列表）。
- `content.json`：示例内容，结构与渲染引擎的输入 JSON 完全一致。

## 增删方式（可随时调整）

- **加一张卡片**：在 `cards/{format}/` 下新建目录写 `card.json`，`category` 用 taxonomy 已有的 key（或用新 key，同时加到 taxonomy）。`status` 写 `draft`，确认后再改成 `active`。
- **加一套模板**：在 `templates/{format}/` 下新建目录，写 `manifest.json` + `content.json`。
- **下线**：把 `status` 改成 `retired`，不删文件。
- **新增分类 / 场景**：加进 `taxonomy.json`，前端自动出现对应筛选项。

改完跑一遍校验：

```bash
python scripts/build_catalog.py           # 校验 + 生成 catalog.json
python scripts/build_catalog.py --check   # 只校验不写文件
```

## 关于预览图

画廊里的缩略图应当用**真实渲染出的文件转成图片**，不能另做一套网页仿真，否则用户看到的和下载的会不一致。这需要 TAP 服务端能调用 LibreOffice（或同等工具）把 `.pptx` / `.docx` / `.xlsx` 转成缩略图——具体由 TAP 前端接入时确定，本目录只提供内容与结构，不内置前端实现。

## 待办（一期交接时需要确认的）

- [ ] `selections/` 目录预留给「自由组合方案」，目前为空，等有实际案例再填。
- [ ] 卡片 `owner` / `confirmed_by` 目前为空，上线前由品牌部 / 各业务部门确认签字。
- [ ] 模板 `content.json` 里标注 `【待补充】【请确认】` 的字段，接入知识库时替换为真实口径。
- [ ] Excel 卡片示例里的费率表、公式为演示样本，正式使用时替换为知识库中的正式费率。
