# 和 TAP 对接（FastAPI 后端 + 前端）

模板库交付的是**文件和约定**，前端怎么展示由 TAP 前端团队决定。下面是建议的最小接口，字段名可以按 TAP 规范调整。

## 1. 前端：只读 catalog.json

`catalog.json` 结构：

- `palettes`：色系列表（id、名称、主色、浅色），用来画色块
- `fonts`：字体列表
- `templates`：成品模板
  - id、name、skill、scene（场景，用于分组）、tags、audience、description
  - default_palette、page_cards（每页用的卡片）
  - thumbs（缩略图路径）、file_status（`ready` 表示可直接出 Office 文件）
- `cards`：卡片
  - id、name、skill、category、use_when、svg、json、thumbs

只展示 `status = active` 的项。

**缩略图有两种显示方式，任选：**

1. **用图片**：`thumbs/` 里预先生成的 PNG / SVG（`render_card.py thumbs --png`）。前端最简单，换色系就换一组图。
2. **前端实时渲染**：读取 card.svg，把 `{{c.角色}}` 换成色系颜色、`{{槽位}}` 换成文字，直接插入页面。改字、换色都是实时的，可以参考 `preview.html` 里约 10 行的替换函数。

## 2. 后端接口（建议）

| 接口 | 作用 | 实现 |
|---|---|---|
| `GET /templates/catalog` | 返回 catalog.json | 读文件 |
| `GET /templates/file?path=...` | 返回 svg / json / 缩略图 | 读文件，限定在模板库目录内 |
| `POST /templates/preview` | 入参 selection；返回每页 SVG（或 PNG） | 调 `render_card.py template` |
| `POST /templates/render` | 入参 selection；返回 .pptx / .docx / .xlsx | 有 Office 文件：调 `fill_office.py`；没有：调原渲染引擎 |
| `POST /templates/admin/reload` | 增删模板后刷新目录 | 调 `library.py build` |

`selection` 就是用户在前端的选择，格式见 `scripts/fill_office.py` 顶部：

```json
{"template": "ppt.business_review", "palette": "teal", "font": "modern",
 "pages": [1, 3, 4, 7, 8],
 "values": {"brand": "FWD 富卫"},
 "page_values": {"3": {"title": "三季度新单保费同比增长 12.4%"}},
 "images": {"image1.png": "uploads/logo.png"}}
```

内容一般由模型按卡片的槽位生成（`values` / `page_values`），用户在前端微调后再提交 render。

## 3. 关于 LibreOffice

只有“把用户填好内容的 Office 文件实时转成预览图”这一种情况需要在服务器上安装 LibreOffice（免费，命令行调用 `soffice --headless --convert-to png`）。

**不装也能用**：
- 画廊缩略图和实时预览都用 SVG 卡片，不需要它
- 预先生成的缩略图可以在任何一台装了 LibreOffice 或 cairosvg 的电脑上生成好，再放进模板文件夹

## 4. 安全与边界

- 文件接口只能读模板库目录，路径要做校验，防止 `../` 越界。
- 上传的 Logo 只接受 png / jpg，限制大小。
- render 输出前会跑合规禁用词检查（共享配置 tap-config），有命中时脚本返回码为 1。前端应提示，不要静默交付。
- 示例内容都带“示例样本”标记，正式出文件时应全部被真实内容替换。
