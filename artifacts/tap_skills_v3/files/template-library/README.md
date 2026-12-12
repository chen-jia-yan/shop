# 模板库（template-library）

Word / Excel / PPT 三个生成能力共用的**成品模板与卡片库**。模板和卡片都是文件，可以随时增删。前端只负责展示，Python 只做“填空”，不再每次从头排版。

```
template-library/
├── palettes.json          色系（12 个颜色角色）和字体，新增色系在这里加一项
├── catalog.json           总目录（library.py build 自动生成），前端只读这个文件
├── cards/<ppt|word|excel>/<名称>/
│     card.json            名称、分类、什么时候用 / 不用、槽位（字数上限）、示例内容
│     card.svg             卡片图片：直接显示、换色、填字；也是设计师做 Office 模板的底稿
│     thumbs/              （可选）生成好的缩略图
├── templates/<ppt|word|excel>/<名称>/
│     manifest.json        一套成品：用哪几张卡片、每页的示例内容、默认色系
│     template.pptx 等     （可选）设计师做好的 Office 模板文件，有了它就能直接出可编辑文件
│     thumbs/              （可选）缩略图
├── scripts/
│     library.py           生成目录、检查、复制、下线 / 恢复、确认
│     render_card.py       填内容、换色系 → SVG / PNG 预览图
│     fill_office.py       填 Office 模板文件：文字、色系、选页、换图、图表数据
├── docs/authoring.md      怎么做一个新模板 / 新卡片（给设计师、业务）
├── docs/tap-api.md        TAP 后端（FastAPI）和前端怎么接
└── preview.html           本地预览页（只用于审核和演示，不是 TAP 前端）
```

## 三层，互相独立

| 层 | 是什么 | 怎么增删 |
|---|---|---|
| **色系** | 7 套：经典橙白、淡雅蓝、信赖科技蓝、深蓝稳重、康护青绿、尊享深绿、淡雅米橙 | 在 `palettes.json` 里加一项 |
| **卡片** | 20 张：PPT 15、Word 3、Excel 2，覆盖流程、统计、对比、保单、产品、功能、合规 | 加 / 删一个文件夹 |
| **成品模板** | 11 套：经营汇报、客户方案、产品介绍、业务介绍、理赔服务、条款宣导（PPT）；理赔指引、操作手册、问答话术（Word）；合规台账、经营月报（Excel） | 加 / 删一个文件夹 |

任何模板都能换任何色系，因为卡片和模板文件里只用 12 个颜色角色，不写死颜色。

## 出文件的两条路

| 情况 | 怎么出 | Python 做什么 |
|---|---|---|
| 模板文件夹里**有** Office 文件 | `fill_office.py` 直接填 | 只填空：文字、换色、选页、换图、图表数据 |
| **还没有** Office 文件（目前 11 套都是这样） | 先用原来的渲染引擎（kb-to-ppt / word / excel）出文件，沿用同一套色系和结构 | 照旧排版 |
| 只要图片（长图、海报、插入 PPT 的页面） | `render_card.py --png` | 只做字符串替换 |

**目标是逐步把第二种换成第一种**：设计师把卡片 SVG 拖进 PowerPoint，一键“转换为形状”，微调后另存为模板（见 `docs/authoring.md`，一张卡片大约 10 分钟）。之后这套模板就不再需要写代码。

## 日常维护

```bash
python scripts/library.py copy ppt.kpi_cards ppt.kpi_cards_tint   # 以现有卡片为底复制（状态 draft）
#   改 card.json / card.svg …
python scripts/library.py confirm ppt.kpi_cards_tint --by 张三     # 设计 / 业务确认后才进画廊
python scripts/library.py retire ppt.journey --reason "改用新版"    # 下线，不删除
python scripts/library.py build                                    # 检查 + 重新生成 catalog.json
python scripts/render_card.py thumbs --png                         # 重新生成缩略图（可选）
```

`build` 会检查：
- 图片里的每个 `{{槽位}}` 在 card.json 里都有定义
- 模板引用的卡片都存在
- 示例内容没有超出字数上限
- 写了 Office 文件的模板文件确实存在

## 个性化的三级

1. **参数**：色系、字体、Logo（`selection.json` 的 palette / font / images），不用改模板。
2. **结构**：
   - 选页、调顺序（PPT 的 `pages`）
   - 换卡片：同类卡片的槽位相似，可以互换
   - 改文字（`values` / `page_values`）
3. **自由组合**：模板库里没有合适的版式时，模型可以：
   - 用原渲染引擎生成新页面
   - 或复制一张相近的卡片修改

   效果好的经确认后入库（`copy` → 修改 → `confirm`），下次直接选用。**卡片库靠积累扩充，不用一次画完。**

> 脚本在当前环境**还没实际跑过**；卡片图片和目录文件已检查过格式和槽位一致性。
