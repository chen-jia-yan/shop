// 示例样本数据，均为虚构
const I = {
  shield:'<path d="M12 3l7 3v5c0 4.5-3 8.2-7 10-4-1.8-7-5.5-7-10V6z"/><path d="M9 12l2 2 4-4"/>',
  heart:'<path d="M12 20s-7-4.4-7-10a4 4 0 0 1 7-2.6A4 4 0 0 1 19 10c0 5.6-7 10-7 10z"/>',
  pulse:'<path d="M3 12h4l2-5 3 10 2-5h7"/>',
  hosp:'<rect x="4" y="5" width="16" height="15" rx="2"/><path d="M12 9v6M9 12h6"/>',
  doc:'<path d="M7 3h7l4 4v14H7z"/><path d="M14 3v4h4M10 12h5M10 16h5"/>',
  clock:'<circle cx="12" cy="12" r="8"/><path d="M12 8v4l3 2"/>',
  search:'<circle cx="11" cy="11" r="6"/><path d="M20 20l-4.5-4.5"/>',
  coin:'<circle cx="12" cy="12" r="8"/><path d="M9.5 9h5M9.5 12h5M12 9v7"/>',
  user:'<circle cx="12" cy="8" r="3.6"/><path d="M5 20c.8-3.6 3.6-5.5 7-5.5s6.2 1.9 7 5.5"/>',
  team:'<circle cx="9" cy="9" r="3"/><circle cx="16.5" cy="10" r="2.4"/><path d="M3.5 19c.6-3 2.8-4.6 5.5-4.6S14 16 14.5 19M14 15c2.6-.4 5.6.8 6.5 4"/>',
  phone:'<rect x="7" y="3" width="10" height="18" rx="2"/><path d="M11 18h2"/>',
  check:'<circle cx="12" cy="12" r="8"/><path d="M8.5 12l2.5 2.5 4.5-5"/>',
  chart:'<path d="M4 20h16M7 16v-5M12 16V7M17 16v-8"/>',
  wallet:'<rect x="3.5" y="6" width="17" height="13" rx="2"/><path d="M16 12.5h4.5M3.5 9h17"/>',
  umb:'<path d="M3 12a9 9 0 0 1 18 0z"/><path d="M12 12v6a2 2 0 0 1-4 0"/>',
  warn:'<path d="M12 4l9 16H3z"/><path d="M12 10v4M12 17v.5"/>'
};
const ic = (k, extra='') => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" ${extra}>${I[k]}</svg>`;

const THEMES = [
  {id:'orange', name:'橙白活力', sw:'#E87722', main:true, use:'默认 · 产品介绍、培训、客户沟通', state:'保留'},
  {id:'warm', name:'暖阳渐变', sw:'linear-gradient(135deg,#E87722,#FED141)', use:'启动会、团队激励、客户活动', state:'保留'},
  {id:'soft', name:'淡雅米橙', sw:'#E9D6C7', use:'长时间阅读、制度宣导、高净值客户', state:'新增'},
  {id:'minimal', name:'简约商务', sw:'linear-gradient(90deg,#E87722 0 30%,#fff 30%)', use:'内部汇报、合规、工作汇报', state:'保留'},
  {id:'premium', name:'尊享深绿', sw:'#183028', use:'管理层汇报、年度总结', state:'保留'},
  {id:'blue', name:'信赖科技蓝', sw:'linear-gradient(135deg,#18304F,#2B6BE0)', use:'经营分析、数字化/系统项目、监管沟通', state:'新增'},
  {id:'teal', name:'康护青绿', sw:'#1E8C7E', use:'健康险、医疗服务、理赔服务', state:'新增'}
];

const TOTAL = 17;
const frame = (no, sec, secName, title, kicker, body, opt = {}) => `
  <div class="s-in">
    <div class="eyebrow"><b></b><span>${sec}</span>${secName}</div>
    <div class="brand">富卫人寿<i>FWD</i></div>
    <div class="ttl">${title}</div>
    ${kicker ? `<div class="kck">${kicker}</div>` : ''}
    <div class="body" ${opt.bodyStyle ? `style="${opt.bodyStyle}"` : ''}>${body}</div>
    ${opt.take ? `<div class="take">${opt.take}</div>` : ''}
    ${opt.src ? `<div class="src">数据来源：${opt.src}</div>` : ''}
    ${opt.wm ? `<div class="wm">示例样本</div>` : ''}
    ${opt.extra || ''}
    <div class="prog"><i style="width:${no / TOTAL * 100}%"></i></div>
    <div class="foot"><span>富卫人寿 ｜ Q3 个险经营汇报</span><span class="pg">${String(no).padStart(2, '0')}</span></div>
  </div>`;

const spark = (vals, w = 100, h = 30) => {
  const mn = Math.min(...vals), mx = Math.max(...vals);
  const p = vals.map((v, i) => [i / (vals.length - 1) * w, h - 3 - (v - mn) / (mx - mn) * (h - 8)]);
  const d = p.map((q, i) => (i ? 'L' : 'M') + q[0].toFixed(1) + ' ' + q[1].toFixed(1)).join(' ');
  const last = p[p.length - 1];
  return `<svg class="spark" viewBox="0 0 ${w} ${h}" preserveAspectRatio="none">
    <path d="${d} L${w} ${h} L0 ${h}Z" style="fill:var(--main-l);opacity:.7"/>
    <path d="${d}" fill="none" style="stroke:var(--main)" stroke-width="2" vector-effect="non-scaling-stroke"/>
    <circle cx="${last[0]}" cy="${last[1]}" r="2.6" style="fill:var(--main)"/></svg>`;
};

const SLIDES = [
/* 1 封面 */
{nm:'封面', tag:'up', ds:'7 套主题各有封面装饰：光晕、同心圆、竖条、网格光、波浪、柔和圆形；右侧图标按主题词自动匹配。', smart:'标题过长自动换行缩字号；图标按主题自动选',
 cls:'cover', html:() => `
  <div class="deco d-glow"></div><div class="deco d-glow2"></div><div class="deco d-rings"></div><div class="deco d-band"></div>
  <div class="deco d-vbar"></div><div class="deco d-dot"></div><div class="deco d-grid"></div>
  <svg class="deco d-wave" viewBox="0 0 100 16" preserveAspectRatio="none"><path d="M0 9 C15 3 30 15 50 9 S80 3 100 8 V16 H0Z" fill="rgba(255,255,255,.10)"/><path d="M0 12 C20 7 35 16 55 12 S85 8 100 11 V16 H0Z" fill="rgba(255,255,255,.12)"/></svg>
  <div class="deco d-icon">${ic('chart','stroke-width="1"')}</div>
  <div class="cv-logo">富卫人寿 <i>FWD</i></div>
  <div class="cv-cat">经营分析 · 2026 Q3</div>
  <div class="cv-t">2026 年第三季度<br>个险渠道经营汇报</div>
  <div class="cv-line"></div>
  <div class="cv-sub">新单保费 15.00 亿元，达成率 107.1%</div>
  <div class="cv-meta"><span>战略规划部</span><span>2026 年 10 月</span><span>内部资料</span></div>`},
/* 2 目录 */
{nm:'目录 · 含讲述时长', tag:'up', ds:'每章显示页数和预计讲述时长，合计时长在页脚；超出会议时长会提示删页。', smart:'按讲稿字数估算时长（约 220 字 / 分钟）',
 html:() => frame(2, '00', '目录', '三个部分，约 <em>16 分钟</em>', '', `
  <div class="ag">
   ${[['01','经营概览','规模、达成、人力与继续率；一页执行摘要',3,4],['02','区域与产品','区域达成差异、增长来源、产品结构与价值率',5,8],['03','下季度计划','三项重点举措、责任人与时间表',3,4]].map(a=>`
   <div class="ag-c"><div class="n">${a[0]}</div><h4>${a[1]}</h4><p>${a[2]}</p><div class="meta"><span><b>${a[3]}</b> 页</span><span>约 <b>${a[4]}</b> 分钟</span></div></div>`).join('')}
  </div>`, {bodyStyle:'top:10.6cqw'})},
/* 3 章节 */
{nm:'章节页 · 导航', tag:'keep', ds:'大号章节编号，右侧章节导航高亮当前章，左下显示本章页数与时长。', smart:'',
 cls:'sect', html:() => `
  <div class="sc-no">02</div><div class="sc-t">区域与产品</div>
  <div class="sc-s">华东未完成目标，增长重心向华南转移；年金险规模大但价值率偏低</div>
  <div class="sc-nav"><div><span>01</span>经营概览</div><div class="on"><span>02</span>区域与产品</div><div><span>03</span>下季度计划</div></div>
  <div class="sc-time">本章 5 页 · 约 8 分钟</div>`},
/* 4 执行摘要 */
{nm:'执行摘要', tag:'new', ds:'把每页标题（结论）串成一页，点右侧页码可跳到对应页；管理层先看这一页。', smart:'由各页结论标题自动汇总，不需要另写',
 html:() => frame(4, '01', '经营概览', '三季度超额完成目标，<em>华东和价值率</em>是两个短板', '一页看完本次汇报的 5 个结论', `
  <div class="ex">
   <div class="ex-l">
    ${[['1','新单保费 15.00 亿元，达成率 107.1%','同比 +13.1%，连续两个季度回升','P05'],
      ['2','超额 1.0 亿元主要来自华南和华北','两区合计贡献 +0.9 亿元','P07'],
      ['3','华东是唯一未完成目标的区域','达成率 89.7%，同比 −4.1%','P06',1],
      ['4','增长重心南移：华南同比 +28%','西南、华中保持两位数增长','P08'],
      ['5','年金险占新单 28%，价值率仅 8%','拉低整体价值率至 21.3%','P10',1]].map(x=>`
    <div class="ex-i ${x[4]?'bad':''}"><div class="k">${x[0]}</div><div><b>${x[1]}</b><small>${x[2]}</small></div><div class="go">→ ${x[3]}</div></div>`).join('')}
   </div>
   <div class="ex-r"><h5>需要决策</h5><div class="big">2<small>项</small></div>
    <p>① 华东网点重建方案是否在 Q4 启动<br>② 年金险是否调整费用政策以引导价值</p>
    <p style="font-size:.95cqw;color:var(--t-mute)">详见 P16 行动计划</p></div>
  </div>`, {src:'经营看板.xlsx（示例样本）'})},
/* 5 KPI */
{nm:'指标卡 · 趋势与基准', tag:'up', ds:'指标卡带迷你趋势、进度环、预警线三种辅助图；涨跌颜色按指标方向（赔付率等下降为好）。', smart:'数字直接取自 Excel 工作簿，口径与看板一致',
 html:() => frame(5, '01', '经营概览', '新单保费 15.00 亿元，<em>达成率 107.1%</em>', '同比 <b>+13.1%</b>，连续两个季度回升；继续率逼近预警线', `
  <div class="kp">
   <div class="kp-c"><div class="ic">${ic('coin')}</div><small>新单保费</small><div class="v">15.00<u>亿元</u></div><div class="d up">▲ 13.1% 同比</div>${spark([13.2,11.8,12.1,13.4,15.0])}</div>
   <div class="kp-c"><div class="ic">${ic('chart')}</div><small>目标达成率</small><div class="v">107.1<u>%</u></div><div class="d up">超额 1.0 亿元</div>
     <div class="ring" style="background:conic-gradient(var(--main) 0 100%,var(--t-line) 0)"><span>目标 14.0</span></div></div>
   <div class="kp-c"><div class="ic">${ic('team')}</div><small>有效人力</small><div class="v">11,800<u>人</u></div><div class="d" style="color:var(--t-soft)">人均产能 12.7 万元</div>${spark([10900,11200,11050,11500,11800])}</div>
   <div class="kp-c al"><div class="ic" style="color:var(--hl)">${ic('warn')}</div><small>13 个月继续率</small><div class="v">86.4<u>%</u></div><div class="d dn">▼ 0.8pct 环比</div>
     <div class="bench"><div class="tr"><i style="width:86.4%"></i><em style="left:85%"></em></div>预警线 85% · 华东已低于</div></div>
  </div>`, {src:'经营看板.xlsx · 机构明细（示例样本）', take:'规模与达成良好；<b>继续率</b>是下季度需要盯住的指标。'})},
/* 6 柱图 + 智能标注 */
{nm:'图表 · 智能标注', tag:'up', ds:'自动标出目标线、最高 / 最低项和差距，右侧关键发现栏；需要突出的一项用强调色，其余灰色。', smart:'按数据自动找出异常项并生成标注与标题建议',
 html:() => {
  const d=[['华北',120.0],['华南',113.9],['华中',110.3],['西南',103.8],['华东',89.7]];
  return frame(6, '02', '区域与产品', '华东是唯一<em>未完成目标</em>的区域', '各区域目标达成率', `
  <div class="ch"><div class="cols">
    <div class="tline" style="bottom:calc(3.2cqw + (100% - 6.2cqw) * ${100/130})"><span>目标 100%</span></div>
    ${d.map(x=>`<div class="col ${x[0]==='华东'?'hl':(x[0]==='华北'?'top':'')}"><b>${x[1].toFixed(1)}%</b><i style="height:${x[1]/130*100}%"></i><span>${x[0]}</span></div>`).join('')}
    <div class="callout" style="right:2.2cqw;top:4.6cqw">差 10.3pct · 约 0.3 亿元</div>
  </div>
  <div class="ins"><h5>关键发现</h5>
    <div data-n="1">四个区域超额完成，<b>华北 120%</b> 最高</div>
    <div data-n="2">华东达成率 <b>89.7%</b>，同比 −4.1%，是唯一负增长区域</div>
    <div data-n="3">主因：两家合作网点调整，有效人力环比 −6%</div></div></div>`, {src:'经营看板.xlsx · 机构明细（示例样本）'});}},
/* 7 瀑布 */
{nm:'瀑布图 · 差异归因', tag:'new', ds:'从目标到实际逐项拆解增减，回答“多出来 / 少掉的钱来自哪里”。', smart:'按差值自动排序并标出最大贡献项',
 html:() => {
  const lo=13, rg=2.5; let cur=14;
  const items=[['目标',14,'tot'],['华南',0.5],['华北',0.4],['华中',0.3],['西南',0.1],['华东',-0.3],['实际',15.0,'tot']];
  const bars=items.map(([n,v,t])=>{
    let a,b,cls;
    if(t){a=lo;b=v;cls='tot';cur=v;} else {a=cur;b=cur+v;cur=b;cls=v>=0?'up':'dn';}
    const y0=Math.min(a,b), y1=Math.max(a,b);
    const lab=t?v.toFixed(1):(v>0?'+':'')+v.toFixed(1);
    return `<div class="w ${cls}"><i style="bottom:${(y0-lo)/rg*100}%;height:${(y1-y0)/rg*100}%"></i><b style="bottom:calc(${(y1-lo)/rg*100}% + .4cqw)">${lab}</b><span>${n}</span></div>`;
  }).join('');
  const ax=[13,13.5,14,14.5,15,15.5].map(v=>`<span style="bottom:${(v-lo)/rg*100}%">${v}</span>`).join('');
  return frame(7, '02', '区域与产品', '超额 1.0 亿元主要来自<em>华南和华北</em>', '新单保费：从目标到实际（亿元）', `
   <div class="wf"><div class="ax">${ax}</div>${bars}</div><div class="brk">纵轴自 13 亿元起</div>`, {src:'经营看板.xlsx · 机构明细（示例样本）', bodyStyle:'right:24cqw', extra:`<div class="ins" style="position:absolute;right:4.5cqw;top:11.8cqw;width:17.5cqw;bottom:6.4cqw"><h5>拆解</h5><div data-n="+">四区超额合计 <b>+1.3</b></div><div data-n="−">华东缺口 <b>−0.3</b></div><div data-n="=">净超额 +1.0 亿元</div></div>`});}},
/* 8 区域地图 */
{nm:'区域分布 · 方块地图', tag:'new', ds:'按区域相对位置排布的方块地图，颜色深浅表示指标高低，负值用强调色；右侧排名。', smart:'自动选色阶并标注负值',
 html:() => {
  const R={'华北':[9.1,'1/2/2/4'],'华中':[16.8,'2/2/3/4'],'华东':[-4.1,'2/4/4/5'],'西南':[12.0,'3/1/4/3'],'华南':[28.1,'4/2/5/4']};
  const tile=(n)=>{const [v,a]=R[n];const pct=v<0?0:Math.round(18+v/28.1*72);
    const bg=v<0?'#FBE7E5':`color-mix(in srgb, var(--main) ${pct}%, var(--card))`; const fg=v<0?'var(--bad)':(pct>55?'#fff':'var(--t-ink)');
    return `<div class="tl" style="grid-area:${a};background:${bg};color:${fg}"><b>${n}</b><span>${v>0?'+':''}${v.toFixed(1)}%</span></div>`;};
  return frame(8, '02', '区域与产品', '增长重心南移：<em>华南同比 +28%</em>', '各区域新单保费同比增速', `
   <div class="mp"><div><div class="tiles">
     <div class="tl ghost" style="grid-area:1/1/3/2"></div><div class="tl ghost" style="grid-area:1/4/2/5"></div>
     ${['华北','华中','华东','西南','华南'].map(tile).join('')}</div>
     <div class="lg">低 <i style="background:linear-gradient(90deg,color-mix(in srgb,var(--main) 18%,var(--card)),var(--main))"></i> 高 <i style="width:1.6cqw;background:#FBE7E5"></i> 负增长</div></div>
   <div class="rk">${[['华南',28.1],['华中',16.8],['西南',12.0],['华北',9.1],['华东',-4.1]].map(x=>`<div class="${x[1]<0?'neg':''}"><span>${x[0]}</span><div class="tr"><i style="width:${Math.abs(x[1])/28.1*100}%"></i></div><b style="${x[1]<0?'color:var(--bad)':''}">${x[1]>0?'+':''}${x[1].toFixed(1)}%</b></div>`).join('')}
    <p style="font-size:1cqw;color:var(--t-soft);line-height:1.6;margin:1cqw 0 0">示意布局，非精确地图；省份级可换成分省方块。</p></div></div>`, {src:'经营看板.xlsx · 机构明细（示例样本）'});}},
/* 9 保障责任一览 */
{nm:'保障责任一览', tag:'new', ds:'一张保单的保障责任：核心责任深色突出，可选责任虚线框；金额、病种数一眼可见。', smart:'从条款中逐项提取责任与比例，缺项标【请确认】',
 html:() => frame(9, '02', '产品介绍', '一张保单覆盖<em>重、中、轻症与身故</em>', '示例重大疾病保险 · 保障责任', `
  <div class="cvg">
   <div class="c key"><div class="ic">${ic('shield')}</div><div><h5>重大疾病</h5><div class="amt">100%<small>基本保额</small></div><p>120 种，确诊即赔，限 1 次</p></div></div>
   <div class="c"><div class="ic">${ic('pulse')}</div><div><h5>中症</h5><div class="amt">60%<small>基本保额</small></div><p>25 种，最多 2 次</p></div></div>
   <div class="c"><div class="ic">${ic('heart')}</div><div><h5>轻症</h5><div class="amt">30%<small>基本保额</small></div><p>50 种，最多 3 次</p></div></div>
   <div class="c"><div class="ic">${ic('umb')}</div><div><h5>身故 / 全残</h5><div class="amt">100%<small>基本保额</small></div><p>18 周岁后；与重疾责任共用保额</p></div></div>
   <div class="c"><div class="ic">${ic('wallet')}</div><div><h5>保费豁免</h5><div class="amt">免交<small>后续保费</small></div><p>首次确诊轻症或中症后</p></div></div>
   <div class="c opt"><div class="ic">${ic('hosp')}</div><div><h5>可选 · 特定疾病额外</h5><div class="amt">+50%<small>基本保额</small></div><p>【请确认：附加险名称与疾病范围】</p></div></div>
  </div>`, {src:'《示例重大疾病保险条款》第 2 章（示例样本）', wm:1})},
/* 10 案例 */
{nm:'客户案例 · 方案推演', tag:'new', ds:'客户画像 → 保障缺口 → 配置方案 → 结果，适合培训和客户说明；不写收益承诺。', smart:'缺口和保费按输入参数计算；对外版自动加示例水印',
 html:() => frame(10, '02', '培训案例', '35 岁家庭支柱：用约 <em>4% 的收入</em>补齐 150 万保障缺口', '示例案例 · 人物与数字均为虚构', `
  <div class="cs">
   <div class="who"><div class="av">${ic('user')}</div><h5>张先生 · 35 岁</h5>
    <div class="tg"><span class="chip">家庭支柱</span><span class="chip">有房贷</span><span class="chip grey">一个孩子</span></div>
    <dl><dt>年收入</dt><dd>30 万元</dd><dt>房贷余额</dt><dd>120 万元</dd><dt>现有保障</dt><dd>团险 30 万</dd><dt>家庭支出</dt><dd>15 万元 / 年</dd></dl></div>
   <div><div class="flow4">
     <div class="st4"><div class="lb">① 风险缺口</div><h5>收入中断 5 年</h5><div class="big">150<small>万元</small></div><p>房贷 120 万 + 5 年家庭支出 75 万 − 现有保障 30 万 − 储蓄 15 万</p></div>
     <div class="st4"><div class="lb">② 配置方案</div><h5>重疾 50 万 + 定寿 100 万</h5><div class="big">1.2<small>万元 / 年</small></div><p>重疾覆盖治疗与收入损失；定期寿险覆盖房贷</p></div>
     <div class="st4 res"><div class="lb">③ 结果</div><h5>缺口补齐</h5><div class="big">4%<small>年收入</small></div><p>保障总额 180 万元；保费在家庭可承受范围内</p></div>
    </div>
    <div class="gap"><b style="font-size:1.1cqw">保障结构</b>
     <div class="bar2"><div style="width:16.7%;background:var(--grey-bar);color:var(--t-ink)">团险 30</div><div style="width:27.8%;background:var(--main-m)">重疾 50</div><div style="width:55.5%;background:var(--main)">定期寿险 100</div></div>
     <small>单位：万元 · 本案例仅用于说明保障配置思路，具体以保险合同条款为准</small></div></div>
  </div>`, {wm:1})},
/* 11 旅程 */
{nm:'服务旅程 · 痛点', tag:'new', ds:'按客户经历的环节排开，情绪曲线 + 每步时效 + 痛点，适合理赔、保全、投诉分析。', smart:'痛点和时效可直接取自 Excel 投诉台账的统计',
 html:() => {
  const emo=[4,3,1.4,2,4.5], pts=emo.map((v,i)=>[10+i*20, 90-v/5*80]);
  let d=`M${pts[0][0]} ${pts[0][1]}`; for(let i=1;i<pts.length;i++){const [x0,y0]=pts[i-1],[x1,y1]=pts[i];const cx=(x0+x1)/2;d+=` C${cx} ${y0} ${cx} ${y1} ${x1} ${y1}`;}
  return frame(11, '02', '服务分析', '客户的不满集中在<em>审核环节</em>', '理赔服务旅程 · 结合三季度 16 件投诉', `
  <div class="jr"><div class="jr-line"></div>
   <div class="jr-steps">
    ${[['phone','报案','线上 / 热线 · 即时'],['doc','提交材料','平均 2.1 次补件',1],['search','审核','平均 9.5 天',1],['clock','调查（如需）','约 15% 案件'],['check','赔付','结案后 1 天到账']].map(s=>`
    <div class="js ${s[3]?'pain':''}"><div class="ic">${ic(s[0])}</div><h5>${s[1]}</h5><small>${s[2]}</small></div>`).join('')}
   </div>
   <div class="emo-lb">客户感受</div>
   <svg class="emo" viewBox="0 0 100 100" preserveAspectRatio="none">
     <line x1="0" y1="50" x2="100" y2="50" style="stroke:var(--t-line)" stroke-dasharray="2 2" vector-effect="non-scaling-stroke"/>
     <path d="${d}" fill="none" style="stroke:var(--main)" stroke-width="2.4" vector-effect="non-scaling-stroke"/>
   </svg>
   <div class="pains">
    <div class="pn"><b>体验较好</b>线上报案 3 分钟完成</div>
    <div class="pn bad"><b>材料要求不一</b>同一案件多次补件，客户往返</div>
    <div class="pn bad"><b>进度不透明</b>只告知“审核中”，5 件投诉指向此环节</div>
    <div class="pn"><b>沟通不足</b>调查前未提前告知原因</div>
    <div class="pn"><b>到账快</b>但扣减金额缺少说明</div>
   </div></div>`, {src:'客户投诉处理台账.xlsx（示例样本）'});}},
/* 12 雷达 */
{nm:'方案对比 · 雷达 + 对比表', tag:'new', ds:'雷达图看整体轮廓，右侧对比表看具体差异；推荐项写适用人群而不是“最好”。', smart:'推荐项措辞自动过合规词表',
 html:() => {
  const ax=['保额','病种覆盖','轻中症赔付','增值服务','保费友好'], S=[[3,3,2,1,5],[4,4,4,3,4],[5,5,5,5,2]];
  const pt=(i,v)=>{const a=-Math.PI/2+i*2*Math.PI/5, r=v/5*38;return [50+r*Math.cos(a),50+r*Math.sin(a)];};
  const poly=(vals)=>vals.map((v,i)=>pt(i,v).map(n=>n.toFixed(1)).join(',')).join(' ');
  const grid=[1,2,3,4,5].map(l=>`<polygon points="${poly([l,l,l,l,l])}" fill="none" style="stroke:var(--t-line)" stroke-width=".4"/>`).join('');
  const spokes=ax.map((_,i)=>{const [x,y]=pt(i,5);return `<line x1="50" y1="50" x2="${x}" y2="${y}" style="stroke:var(--t-line)" stroke-width=".4"/>`;}).join('');
  const labs=ax.map((t,i)=>{const [x,y]=pt(i,6.2);return `<text x="${x}" y="${y}" text-anchor="middle" dominant-baseline="middle" font-size="3.6" style="fill:var(--t-soft)">${t}</text>`;}).join('');
  const cols=['var(--grey-bar)','var(--main)','var(--sec)'];
  const shapes=S.map((s,k)=>`<polygon points="${poly(s)}" style="fill:${cols[k]};fill-opacity:${k===1?.28:.08};stroke:${cols[k]}" stroke-width="${k===1?1.2:.7}" ${k===2?'stroke-dasharray="2 1.4"':''}/>`).join('');
  return frame(12, '02', '产品介绍', '尊享版在<em>保障与保费</em>之间最均衡', '三个版本对比 · 示例数据', `
  <div class="rd"><div class="rd-box"><svg viewBox="0 0 100 100">${grid}${spokes}${shapes}${labs}</svg></div>
   <div><table class="rt"><tr><th>对比项</th><th>基础版</th><th class="rec">尊享版<small>★ 多数家庭适用</small></th><th>臻享版</th></tr>
    <tr><td>重疾保额</td><td class="num">30 万</td><td class="rec num">50 万</td><td class="num">100 万</td></tr>
    <tr><td>轻 / 中症</td><td>—</td><td class="rec">✓ 各 3 / 2 次</td><td>✓ 各 5 / 3 次</td></tr>
    <tr><td>就医绿通</td><td>✗</td><td class="rec">✓</td><td>✓ 含海外</td></tr>
    <tr><td>示例年交保费</td><td class="num">10,328</td><td class="rec num">12,150</td><td class="num">24,600</td></tr></table>
    <div class="lgd"><span><i style="background:var(--grey-bar)"></i>基础版</span><span><i style="background:var(--main)"></i>尊享版</span><span><i style="background:var(--sec)"></i>臻享版</span></div></div></div>`, {src:'产品对比 + 试算.xlsx（示例样本）', wm:1});}},
/* 13 路线图 */
{nm:'路线图 · 泳道', tag:'new', ds:'按业务线分泳道、按季度排期，菱形为里程碑，竖线标出当前时间；适合项目进展和年度计划。', smart:'可直接读取 Excel 整改 / 项目跟踪表生成',
 html:() => {
  const L=[['产品',[[0.2,1.5,'新版重疾上线',1]],[[1.5]]],['渠道',[[0,1.8,'华东网点重建'],[2,3.8,'银保渠道扩容']],[[1.8]]],['服务',[[0.4,2.2,'理赔进度可视化',1],[1.2,2.2,'']],[[2.2]]],['系统',[[1.2,3.2,'双录智能质检'],[2.6,4,'数据中台二期']],[[3.2]]]];
  return frame(13, '03', '下季度计划', '2027 年四条线并行，<em>Q2 是关键交付期</em>', '重点项目路线图', `
  <div class="rm"><div></div><div class="q"><span class="now">2027 Q1</span><span>Q2</span><span>Q3</span><span>Q4</span></div>
   ${L.map(([n,bks,ms])=>`<div class="ln"><i></i>${n}</div><div class="tr">${bks.filter(b=>b[2]).map(b=>`<div class="bk ${b[3]?'k':''}" style="left:${b[0]/4*100}%;width:${(b[1]-b[0])/4*100}%">${b[2]}</div>`).join('')}${ms.map(m=>`<div class="ms" style="left:${m[0]/4*100}%"></div>`).join('')}</div>`).join('')}
  </div>`, {take:'◆ 为里程碑；深色块为 <b>管理层重点关注</b> 的两个项目。'});}},
/* 14 问答话术 */
{nm:'问答话术 · 培训', tag:'new', ds:'客户高频问题 → 规范回答 → 避免说法，培训和销售支持常用；避免说法自动取自合规词表。', smart:'“避免说”栏由合规词表自动匹配',
 html:() => frame(14, '02', '培训 · 销售话术', '三个高频问题的<em>规范回答</em>', '代理人培训 · 示例重大疾病保险', `
  <div class="qa">
   <div class="qa-c"><div class="q">这个保险能保本吗？</div><div class="a">这是保障型产品，主要作用是确诊后给付保险金。提前退保只能退还现金价值，可能低于已交保费，具体见合同现金价值表。</div><div class="x">“保本”“稳赚不赔”“比存款划算”</div></div>
   <div class="qa-c"><div class="q">以前得过病还能买吗？</div><div class="a">需要如实告知健康情况，由核保判断是否承保或附加条件。未如实告知可能影响理赔。</div><div class="x">“不用告知”“随便填都能赔”</div></div>
   <div class="qa-c"><div class="q">确诊后多久能拿到钱？</div><div class="a">材料齐全后，一般在规定时限内完成审核并赔付；复杂案件可能需要调查，会提前告知原因和进度。</div><div class="x">“三天必到账”“一定能赔”</div></div>
  </div>`, {src:'《销售行为合规指引》《示例重大疾病保险条款》（示例样本）'})},
/* 15 风险提示 */
{nm:'风险提示 · 对外自动插入', tag:'new', ds:'对外版本自动在结尾前插入；条目来自合规配置，按产品类型选择（保障型 / 年金 / 万能）。', smart:'对外文件自动插入，缺少时质检不通过',
 cls:'rk-pg', html:() => `<div class="s-in"><div class="brand">富卫人寿<i>FWD</i></div><div class="auto">对外版本自动插入</div>
  <div class="rp"><h3>${ic('shield')}重要提示</h3><ol>
   <li>本材料仅供参考，不构成保险合同的一部分，<b>具体保险责任以保险合同条款为准</b>。</li>
   <li>本产品为保障型产品，<b>不具有储蓄或投资收益承诺</b>；提前退保可能导致经济损失。</li>
   <li>投保时请如实告知健康状况，未如实告知可能影响合同效力和理赔。</li>
   <li>您享有 <b>15 天犹豫期</b>，犹豫期内退保可退还全部已交保费。</li>
   <li>案例及数据均为示例，不代表实际承保或理赔结果。</li></ol>
   <div class="sig">富卫人寿 ｜ 材料编号【待补充】｜ 审核日期【待补充】</div></div>
  <div class="prog"><i style="width:${15/TOTAL*100}%"></i></div><div class="foot"><span>富卫人寿 ｜ Q3 个险经营汇报</span><span class="pg">15</span></div></div>`},
/* 16 行动 */
{nm:'行动计划', tag:'up', ds:'三件事用卡片突出（第一项强调），下方明细表列责任人和时间；状态胶囊色。', smart:'可回写到 Excel 跟踪表，会后直接跟进',
 html:() => frame(16, '03', '下季度计划', '下季度三件事：<em>补华东、提价值、稳继续率</em>', '', `
  <div class="ac">
   <div class="ac-c"><div class="n">01</div><h5>华东网点重建</h5><p>补充 2 家合作网点，恢复有效人力至二季度水平</p><div class="own"><span>负责 <b>华东区域</b></span><span>12 月 31 日</span></div></div>
   <div class="ac-c"><div class="n">02</div><h5>引导价值型产品</h5><p>调整年金险费用政策，提高重疾、终身寿占比</p><div class="own"><span>负责 <b>产品部</b></span><span>11 月 30 日</span></div></div>
   <div class="ac-c"><div class="n">03</div><h5>继续率专项</h5><p>13 个月继续率低于 85% 的机构逐月回访</p><div class="own"><span>负责 <b>客户服务部</b></span><span>持续</span></div></div>
  </div>
  <table class="mt"><tr><th>需要决策</th><th>提出</th><th>建议</th><th>状态</th></tr>
   <tr><td>华东网点重建方案 Q4 启动</td><td>华东区域</td><td>同意，预算 【请确认】</td><td><span class="chip bad">待决策</span></td></tr>
   <tr><td>年金险费用政策调整</td><td>产品部</td><td>先在两个区域试点</td><td><span class="chip">评估中</span></td></tr></table>`, {bodyStyle:'top:9.6cqw'})},
/* 17 结束 */
{nm:'结束页', tag:'keep', ds:'沿用封面配色；可放联系人、问答提示。', smart:'',
 cls:'endp', html:() => `
  <div class="deco d-glow"></div><div class="deco d-rings"></div><div class="deco d-band"></div><div class="deco d-vbar"></div><div class="deco d-dot"></div><div class="deco d-grid"></div>
  <svg class="deco d-wave" viewBox="0 0 100 16" preserveAspectRatio="none"><path d="M0 9 C15 3 30 15 50 9 S80 3 100 8 V16 H0Z" fill="rgba(255,255,255,.10)"/></svg>
  <div class="cv-logo">富卫人寿 <i>FWD</i></div>
  <div class="en-t">谢谢</div><div class="en-s">欢迎提问与讨论</div>
  <div class="en-c"><div>汇报人<b>战略规划部</b></div><div>联系<b>【待补充】</b></div></div>`}
];

/* ---------- 渲染 ---------- */
const deck = document.getElementById('deck');
const TAGS = {new:'新增', up:'升级', keep:'保留'};
let filter = 'all';
function render(){
  deck.innerHTML = SLIDES.map((s,i)=>({s,i})).filter(({s})=>filter==='all'||s.tag===filter).map(({s,i})=>`
   <div class="cell"><div class="slide ${s.cls||''}" data-i="${i}">${s.html()}</div>
    <div class="cap"><span class="no">${String(i+1).padStart(2,'0')}</span><span class="nm">${s.nm}</span><span class="tag ${s.tag}">${TAGS[s.tag]}</span></div>
    <div class="cap ds">${s.ds}</div>${s.smart?`<div class="cap-smart">${s.smart}</div>`:''}</div>`).join('');
}
function setTheme(id){
  document.querySelectorAll('.deck').forEach(d=>d.dataset.theme=id);
  document.querySelectorAll('.th').forEach(b=>b.classList.toggle('on',b.dataset.t===id));
  const t=THEMES.find(x=>x.id===id);
  document.getElementById('tdesc').innerHTML=`<b>${t.name}</b>　${t.use}${t.state==='新增'?'　<span class="tag new">新增主题</span>':''}`;
}
document.getElementById('themes').innerHTML = THEMES.map(t=>`<button class="th" data-t="${t.id}"><i style="background:${t.sw}"></i>${t.name}${t.state==='新增'?'<em>新</em>':''}</button>`).join('');
document.getElementById('themes').addEventListener('click',e=>{const b=e.target.closest('.th'); if(b) setTheme(b.dataset.t);});
document.getElementById('filters').addEventListener('click',e=>{const b=e.target.closest('button'); if(!b) return;
  filter=b.dataset.f; document.querySelectorAll('#filters button').forEach(x=>x.classList.toggle('on',x===b)); render();});
document.getElementById('view').addEventListener('click',e=>{const b=e.target.closest('button'); if(!b) return;
  deck.classList.toggle('big',b.dataset.v==='big'); document.querySelectorAll('#view button').forEach(x=>x.classList.toggle('on',x===b));});

document.getElementById('ttable').innerHTML = `<table><tr><th>主题</th><th>色板</th><th>适用</th><th>默认用于</th><th>状态</th></tr>
 ${[['orange','橙白活力',['#E87722','#F2A65A','#FCE9D9','#FED141','#183028'],'产品介绍、培训、客户沟通','产品 / 培训 / 方案（默认）'],
   ['warm','暖阳渐变',['#E87722','#F6A23C','#FED141','#FFFBF6'],'启动会、团队激励、客户活动','启动会 / 客户说明会'],
   ['soft','淡雅米橙',['#C97B4E','#E2AE8C','#F3E5DA','#6F7C85','#FBF9F6'],'长时间阅读、制度宣导、高净值客户','制度宣导、客户说明（可选）'],
   ['minimal','简约商务',['#E87722','#4A5058','#F5F6F7','#FFFFFF'],'内部汇报、合规、工作汇报','工作汇报 / 项目进展'],
   ['premium','尊享深绿',['#183028','#2F5747','#E87722','#FED141'],'管理层汇报、年度总结','年度总结（原经营分析默认，改为可选）'],
   ['blue','信赖科技蓝',['#18304F','#1B4FB0','#2B6BE0','#7FD3E0','#E87722'],'经营分析、数字化 / 系统项目、监管沟通','经营分析 / 变更影响分析（与 Excel 蓝色系一致）'],
   ['teal','康护青绿',['#146B60','#1E8C7E','#6FC1B4','#D6EFEA','#E87722'],'健康险、医疗服务、理赔服务','健康险产品 / 理赔服务']]
  .map(r=>`<tr><td><b>${r[1]}</b></td><td>${r[2].map(c=>`<i style="background:${c};border:1px solid #0001"></i>`).join('')}</td><td>${r[3]}</td><td>${r[4]}</td><td>${THEMES.find(t=>t.id===r[0]).state==='新增'?'<span class="tag new">新增</span>':'<span class="tag keep">保留</span>'}</td></tr>`).join('')}</table>`;

/* 弹窗 */
const lb=document.getElementById('lb'), lbIn=document.getElementById('lbin');
let cur=-1;
function openLb(i){cur=i; const s=SLIDES[i];
  lbIn.innerHTML=`<div class="deck" data-theme="${deck.dataset.theme}"><div class="slide ${s.cls||''}">${s.html()}</div></div>
   <div class="lb-cap"><b>${String(i+1).padStart(2,'0')} · ${s.nm}</b><span>← → 翻页 · Esc 关闭</span></div>`; lb.classList.add('on');}
deck.addEventListener('click',e=>{const s=e.target.closest('.slide'); if(s) openLb(+s.dataset.i);});
lb.addEventListener('click',e=>{if(e.target===lb) lb.classList.remove('on');});
document.addEventListener('keydown',e=>{if(!lb.classList.contains('on')) return;
  if(e.key==='Escape') lb.classList.remove('on');
  if(e.key==='ArrowRight') openLb((cur+1)%SLIDES.length);
  if(e.key==='ArrowLeft') openLb((cur-1+SLIDES.length)%SLIDES.length);});

render(); setTheme('orange');
