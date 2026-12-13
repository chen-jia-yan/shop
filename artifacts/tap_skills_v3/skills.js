// 每个 skill 的交付信息。完成一个就更新这里的 status 和说明。
// deps：下载该 skill 时一并打包的其他目录（tap-config、tools 总是自动带上）
window.SKILLS = [
  {
    id: "kb-to-word", no: "①", name: "知识生成 Word", status: "done",
    tagline: "先读懂需求、按保险文档蓝图设计结构、逐章查证，再用蓝色系版式排版，最后过合规、质量和内容体检三道检查。默认淡雅蓝，数据类与制度类用商务蓝；字体按文档类型自动选专业方案。",
    highlights: [
      ["六阶段工作流", "需求卡片 → 文档蓝图 → 证据台账 → 内容 → 排版 → 质检，前一步不达标不进入下一步"],
      ["蓝色系为主的 6 套风格", "淡雅蓝（默认）/ 商务蓝 / 深蓝稳重，橙色系三套保留可选；封面浅底留白，主色只做强调"],
      ["专业字体方案", "modern：微软雅黑 + Arial；formal：黑体标题 + 宋体正文 + Times New Roman，制度、通知、合规自动使用并首行缩进"],
      ["版式细节", "三号 / 四号 / 小四 / 五号标准字号，1.5 倍行距；一级标题左竖条 + 浅底纹；三线表 / 浅表头两种表格，数字列右对齐、涨跌自动着色；页脚带文档编号"],
      ["28 种元素", "新增执行摘要、要素表、进度条；另有数据卡片、流程图、时间线、责任结构图、四象限、对比卡片、8 种图表、提示框、FAQ、清单、签批栏等"],
      ["内容体检", "提示套话、话题式标题、内容单薄、缺数字、结论不先行、要点只有关键词、重复表述；写作规范新增“拒绝空洞”五条硬标准"],
      ["合规质检", "收益承诺、存款类比、绝对化用语；按文档类型检查犹豫期、等待期、责任免除等必备要素（词表在 compliance.json）"]
    ],
    run: [
      "pip install -U python-docx matplotlib",
      "python scripts/render_docx.py examples/product_manual.json out/产品说明书.docx",
      "python scripts/render_docx.py examples/q3_analysis.json out/经营分析.docx",
      "python scripts/render_docx.py examples/service_policy.json out/管理办法.docx",
      "python scripts/render_docx.py examples/claims_guide.json out/理赔指引.docx --style blue",
      "python scripts/render_docx.py examples/product_manual.json out/产品说明书_橙色.docx --style classic",
      "python scripts/review_docx.py out/产品说明书.docx --doc-type product"
    ],
    todo: [
      ["evaluations/cases.md", "脚本还没实际跑过：按清单逐项核对封面、标题底纹、表格、执行摘要、进度条和内容体检"],
      ["tap-config/brand.json", "品牌部核对机构名称、蓝色系色值（tb_ / wd_ 开头）和两套字体方案"],
      ["tap-config/rules.json → word.content", "按公司文风调整套话词表和体检阈值"],
      ["reference/retrieval.md", "填写 Retrieval 链路的接口名、参数和返回字段"],
      ["tap-config/compliance.json", "合规部审定禁用词和各类文档的必备要素"],
      ["运行环境", "图表用本机已装字体渲染：装微软雅黑或思源黑体，否则中文会显示为方块"]
    ]
  },
  { id: "kb-to-excel", no: "②", name: "知识生成 Excel", status: "done",
    tagline: "数据先完整保留，再在上面做汇总：原始记录一行一条原样入表，视图、仪表盘、提醒规则全部由公式引用原始数据，改数据自动更新；新旧版本 Excel 都能用。还能读取已有表格做分析，并把结果回写到指定列。",
    highlights: [
      ["原始数据不丢", "检索到几条就写几条、字段一个不删、原文一字不改；行数不符、多出的值、主键重复都会拒绝渲染，质检再按主键逐格核对"],
      ["字段与视图", "13 种字段类型（单选、日期、人员、链接、公式、智能列……）；列表视图按条件筛选排序、看板按状态分列，点主键跳回原始行"],
      ["智能科技感仪表盘", "指标卡带进度圆环、公式拼出的洞察句、月度趋势组合图、交叉热力、分组进度、异常清单，数据一改全部重算"],
      ["自动提醒", "超时、临近、未分派、缺信息等规则直接在表里写标记、着色，可逐条停用、看命中数；只在表里标记，不发消息"],
      ["智能辅助", "先给字段清单确认再建表；公式附一句话说明；智能摘要 / 分类另起一列并标注依据，与人工字段不一致自动标紫"],
      ["读取 · 分析 · 回写", "读出已有工作簿的全部记录，分析后按主键只回写白名单列，另存新文件；也可把旧表升级成新结构"],
      ["表格原生样式", "蓝色系（默认）/ 淡色系 / 橙色系，结构一致只换颜色；颜色和字体都在共享配置里"]
    ],
    run: [
      "pip install -U openpyxl",
      "python scripts/render_xlsx.py examples/complaints_tracker.json out/投诉台账.xlsx",
      "python scripts/render_xlsx.py examples/complaints_tracker.json out/投诉台账_淡色.xlsx --style soft",
      "python scripts/render_xlsx.py examples/branch_dashboard.json out/经营看板.xlsx",
      "python scripts/render_xlsx.py examples/compliance_tracker.json out/整改跟踪.xlsx",
      "python scripts/render_xlsx.py examples/product_compare.json out/对比试算.xlsx",
      "python scripts/render_xlsx.py examples/claims_checklist.json out/材料清单.xlsx",
      "python scripts/review_xlsx.py out/投诉台账.xlsx --content examples/complaints_tracker.json",
      "python scripts/read_xlsx.py read out/投诉台账.xlsx -o work/data.json"
    ],
    todo: [
      ["Excel 新旧版本各打开一次", "按 evaluations/cases.md 的预期值核对：视图条数、提醒命中数、仪表盘指标、联动测试"],
      ["tap-config/brand.json → tb_*", "三套色系的颜色；想换蓝色深浅或加一套色系，改这里和 themes.json"],
      ["examples/product_compare.json", "费率表、版本系数为示例样本，接入时必须换成知识库中的正式费率"],
      ["旧内容 JSON", "旧版的 cover、dashboard 两种工作表已停用，渲染会提示改法；其余旧类型照常可用"],
      ["运行环境（可选）", "安装 LibreOffice 后可用 --recalc 自动检查公式错误值"]
    ]
  },
  { id: "kb-to-ppt", no: "③", name: "知识生成 PPT", status: "done", deps: ["kb-to-excel"],
    tagline: "先搭故事线、每页一句结论，再用 26 种图示和 41 个矢量图标把结论画出来。封面、章节页都是浅底留白，主色只做强调；7 套色系用户自选，目录、执行摘要、重要提示自动生成，图表自动标出问题项。",
    highlights: [
      ["7 套色系", "橙白活力（默认）/ 暖阳渐变 / 淡雅米橙 / 简约商务 / 信赖科技蓝 / 康护青绿 / 尊享深绿；除尊享深绿外都是浅底，按汇报类型自动推荐，也可 --theme 指定"],
      ["10 种页面", "封面、目录（带页数和时长）、执行摘要、章节、内容、总结（行动 + 待决策）、重要提示、结束等，按需自动插入"],
      ["26 种图示", "原有 18 种之外新增：瀑布图、区域方块地图、保障责任图、案例演示、客户旅程、雷达对比、路线图、问答话术"],
      ["图表会说话", "目标线、问题项自动换色、差距标注；指标卡带趋势线、进度环、基准条；数据可直接引用 Excel 看板"],
      ["智能检查", "话题式标题、数据页缺数字、强调过多、超出会议时长都会提示；--brief 一键出领导精简版"],
      ["合规", "对外材料自动插入重要提示（按保障型 / 年金 / 万能 / 分红选条目）；问答页自动列出“避免说”"],
      ["动画与图标", "41 个矢量图标按关键词自动匹配；入场动画自动依次播放，每页附演讲备注和预计时长"]
      ["已有 PPT 换风格（新）", "在原文件上直接改：换色系、字体、母版背景、Logo、页脚，选页调序；不提取成 JSON、不重画，图片 / 截图 / SmartArt / 图表一个都不丢。换完逐页核对图片指纹、图表数据、文字、位置、备注，不一致不交付"],
    ],
    run: [
      "pip install -U python-pptx openpyxl",
      "python scripts/render_pptx.py examples/q3_review.json out/经营汇报.pptx",
      "python scripts/render_pptx.py examples/product_training.json out/上市培训.pptx",
      "python scripts/render_pptx.py examples/client_brief.json out/客户说明.pptx",
      "python scripts/render_pptx.py examples/q3_review.json out/经营汇报_橙色.pptx --theme orange",
      "python scripts/render_pptx.py examples/q3_review.json out/经营汇报_精简版.pptx --brief",
      "python scripts/review_pptx.py out/客户说明.pptx --external",
      "python scripts/inspect_pptx.py 原文件.pptx --md work/结构.md                       # 已有 PPT：读结构",
      "python scripts/restyle_pptx.py 原文件.pptx examples/restyle_plan.json -o out/新风格.pptx",
      "python scripts/verify_pptx.py 原文件.pptx out/新风格.pptx --plan examples/restyle_plan.json   # 核对一比一"
    ],
    todo: [
      ["evaluations/cases.md", "脚本还没实际跑过：按清单逐页核对页数、颜色、图表标注和动画；D 部分用一份真实的旧 PPT（含截图、SmartArt、图表）验证换风格和核对"],
      ["tap-config/themes.json", "7 套色系逐一打开看一遍，不满意的颜色在 brand.json 调整"],
      ["tap-config/compliance.json", "合规部审定 risk_notice 重要提示条目和 qa_avoid 避免说法"],
      ["examples/q3_review.json", "Excel 联动页读取 kb-to-excel/examples，两个目录需放在一起"],
      ["运行环境", "演示电脑需安装字体候选链中的任一字体（Windows 自带微软雅黑）"]
    ]
  },
  { id: "change-impact", no: "④", name: "变更影响分析", status: "done", deps: ["kb-to-word", "kb-to-excel"],
    tagline: "脚本负责比对、找候选、初筛和核对，模型按“方法”读原文作判断，人确认风险项。区分新契约与存量保单，给出替换 / 新旧并列 / 生效日切换 / 下线等处置和逐句修订建议稿；处置后还能核验是否改完、改对。文档提交审核时可自动出具预分析，判断越用越准靠沉淀判例，不靠补规则。",
    highlights: [
      ["方法而非规则", "配置里的类别、权重、下限只作初筛先验；模型按四个问题（改了谁的什么、对谁生效、不改会怎样、谁何时做）读原文判断，配置没写到的情况照样能判"],
      ["少量硬护栏", "引文必须能在原文找到、修订稿不得新增数字日期、合规禁用词、越权字段拦截；重大 / 较大、大幅降级、低置信、新类别、下线 / 并列处置自动列入待人工确认"],
      ["存量保单与处置", "每条变更写明对新契约、存量还是全部生效；每篇受影响内容判为过时 / 部分过时 / 对存量仍有效 / 需复核，处置分 6 种并附逐句“原文 → 建议改为”"],
      ["比对盲区提示", "段落拆分合并、同义改写、表格列结构变化自动打复核提示；图片、公式、扫描页写明“未比对”，报告单列分析局限"],
      ["闭环核验", "处置后逐篇销项、全库回归扫描旧口径、问答回测新口径；生效日切换未到期的记为待核验，结果写回跟踪表"],
      ["自动触发", "TAP 文档进入“待审核”时推送 event.json，一键生成工作包和审核前预分析；只挂附件，不改状态、不改知识库、不发通知"],
      ["经验沉淀", "确认过的判断入判例库，相似变更自动作为参考出现；未确认的不参与，过时的停用不删除。下一步可迁入知识图谱，并接向量检索与引用链"]
    ],
    run: [
      "pip install -U python-docx openpyxl matplotlib   # PDF 输入另需 pdfplumber",
      "python scripts/run.py prepare --event examples/event.json --work work/",
      "# 模型读 work/workpack.md，按 reference/methods.md 写 work/judgments.json（可参考 examples/judgments.json）",
      "python scripts/judgments.py check work/prior.json --refs work/refs.json --judgments work/judgments.json",
      "python scripts/run.py finish --work work/ --out-dir out/ --notes examples/notes.json --render",
      "python scripts/verify.py work/scored.json --corpus 修订后导出.jsonl --qa 回测结果.json -o work/verify.json",
      "python scripts/experience.py add work/scored.json --judgments work/judgments.json --confirmed-by 确认人"
    ],
    todo: [
      ["examples/README.md", "脚本还没实际跑过：按“预期结果”表核对变更、处置和待人工确认清单；变更编号以实际输出为准"],
      ["reference/auto-trigger.md", "TAP 平台确认“待审核”钩子、上一生效版本的查询方式和附件回写接口"],
      ["reference/next-steps.md", "与知识图谱、向量检索团队对齐接口：实体与关系类型、doc_id 对应、召回参数"],
      ["tap-config/impact.json → guardrails", "合规确认必须人工确认的情形和越权字段清单（只建议收紧）"],
      ["experience/cases.jsonl", "5 条示例判例为 pending，正式使用前清空，由业务 / 合规确认真实判例后入库"],
      ["reference/impact-search.md", "填写 MySQL 文档版本表、Retrieval / qa_advance 的接口参数"]
    ]
  },
  { id: "template-library", no: "⑤", name: "模板库与卡片", status: "done", latest: true, deps: ["kb-to-ppt", "kb-to-word", "kb-to-excel"],
    tagline: "成品模板和卡片都是文件：一个文件夹就是一张卡片或一套模板，随时增删，不改代码。卡片是可以直接显示的图片（SVG），换色系、换字体、改文字都是字符串替换；设计师在 PowerPoint 里把卡片“转换为形状”就成了可编辑模板，之后出文件只需填空，不再让 Python 每次从头排版。",
    highlights: [
      ["20 张卡片", "PPT 15 张（封面、章节、指标卡组、排名对比、五步流程、服务旅程、方案对比表、新旧对比、保单信息卡、保障责任一览、三大亮点、功能清单、时间轴、总结、结束页），Word 3 张（封面、流程指引、问答话术），Excel 2 张（台账、报表看板）"],
      ["11 套成品模板", "经营汇报、客户保障方案、产品介绍、业务介绍、理赔服务、条款宣导（PPT）；理赔操作指引、功能操作手册、产品问答与话术（Word）；合规事项台账、经营月报（Excel）"],
      ["7 套色系任意换", "卡片和模板只用 12 个颜色角色，不写死颜色；换色系就是整体替换，新增色系只需在 palettes.json 加一项"],
      ["填空而不排版", "fill_office.py 只做文字填充、换色、PPT 选页调序、换 Logo、更新图表数据；排版全部由模板文件决定，新增模板不需要写代码"],
      ["模型选卡有方法", "每张卡片写明什么时候用、什么时候不用，以及每个槽位的字数上限；模型先数要点再选卡，超字数就换卡，不硬塞"],
      ["前端只读一个目录", "catalog.json 由脚本自动生成，TAP 前端只做展示；附 FastAPI 接口建议和本地预览页（可换色、可改字实时预览）"]
    ],
    run: [
      "# 预览：打开 template-library/preview.html（本页下方已嵌入）",
      "python template-library/scripts/library.py build             # 检查 + 生成 catalog.json",
      "python template-library/scripts/render_card.py template ppt.business_review --palette teal -o out/ --png",
      "python template-library/scripts/render_card.py card ppt.coverage --palette fwd_orange --keep-slots -o 底稿.svg   # 给设计师做 PPT 模板",
      "python template-library/scripts/fill_office.py --template template-library/templates/ppt/business_review --selection selection.json -o 成品.pptx",
      "python template-library/scripts/library.py copy ppt.kpi_cards ppt.kpi_cards_v2 && python template-library/scripts/library.py confirm ppt.kpi_cards_v2 --by 张三"
    ],
    todo: [
      ["templates/*/template.pptx 等", "11 套模板目前只有卡片预览，Office 文件待设计师按 docs/authoring.md 制作（一张卡片约 10 分钟）；做好前由原渲染引擎出文件"],
      ["templates/official/", "品牌部官方 .potx / .dotx 拿到后放这里登记"],
      ["docs/tap-api.md", "TAP 前端 / 后端确认接口和字段名；是否在服务器装 LibreOffice（不装也能用）"],
      ["scripts/*.py", "还没实际跑过：先跑 library.py build，再用一套做好的 template.pptx 试 fill_office.py"]
    ]
  },
  { id: "tap-config", no: "⚙", name: "共享配置", status: "done",
    tagline: "四个 skill 共用的一套配置：机构名称、品牌色、字体候选链、版式风格、页面文字、合规词表、阈值与评分口径都在这里，代码里不写死任何一项。改一处，四个 skill 同时生效。",
    highlights: [
      ["五层覆盖", "出厂默认 → 环境变量 → --config → 内容里的 meta.config → 快捷项（机构名、字体），后面的覆盖前面的"],
      ["灵活字体", "每种用途一条候选链；first 模式写入首选、installed 模式用本机已装；--font-scale 整体缩放字号"],
      ["颜色引用", "@primary 这类语义名引用品牌色，也可直接写 #RRGGBB；按 skill 单独覆盖"],
      ["文字全可改", "封面信息、表头、提示语、级别名称、报告措辞都在 labels.json，可整套替换成其他口径"],
      ["按部门叠加", "某条线口径不同（如团险）时叠加一个小配置文件，不改出厂配置"]
    ],
    run: [
      "# 不需要单独运行；各 skill 启动时自动查找同级的 tap-config 目录",
      "export TAP_CONFIG_HOME=/path/to/tap-config        # 放在别处时指定",
      "export TAP_CONFIG=/path/to/公司覆盖.json          # 部署环境统一覆盖",
      "python ../kb-to-word/scripts/render_docx.py in.json out.docx --config 团险口径.json --font-cn \"思源黑体,微软雅黑\" --font-mode installed"
    ],
    todo: [
      ["brand.json", "品牌部核对色值、机构简称和字体"],
      ["compliance.json", "合规部审定禁用词与必备要素"],
      ["impact.json · rules.json", "变更影响分析的类别、权重、阈值由业务与合规共同确认"],
      ["README.md", "部署目录结构与覆盖顺序说明"]
    ]
  }
];
