const report = JSON.parse(document.getElementById("report-data").textContent);
const root = document.getElementById("app");
const escapeHtml = value => String(value ?? "").replace(/[&<>"']/g, character => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[character]));
const numberText = (value, unit) => {
  if (value === null || value === undefined) return "n.a.";
  if (unit === "ratio") return (value * 100).toLocaleString("zh-CN", {maximumFractionDigits:2}) + "%";
  if (unit === "ops/s" || unit === "count") return value.toLocaleString("zh-CN", {maximumFractionDigits:0});
  if (unit === "MiB/s") return (value > 1000 ? value / 1024 : value).toLocaleString("zh-CN",
    {minimumFractionDigits:2,maximumFractionDigits:2}) + (value > 1000 ? " GiB/s" : " MiB/s");
  if (unit === "ms") return value.toLocaleString("zh-CN", {minimumFractionDigits:2,maximumFractionDigits:2});
  if (value !== 0 && Math.abs(value) < 0.001) return value.toExponential(2);
  return value.toLocaleString("zh-CN", {maximumFractionDigits:unit === "count" ? 0 : 3});
};
const metricValue = (record, name) => record?.metrics[name]?.value ?? null;
const site = report.sites[0];
let moduleName = "overview";
let cluster = "";
let search = "";
let metricName = "cpu_mean";
let cloudCommand = "PUT";
let topCount = 10;
let page = 0;
let parentFilter = null;
let networkRole = "data";
let flexgroupId = "";
let flexgroupStatus = "";
let memberMetric = "iops_mean";
const pageSize = 30;
const navigation = [["overview","性能总览"],...Object.entries(report.sections).filter(([key])=>!["fg_members","fg_nodes"].includes(key)).map(([key,value]) => [key,key==="fg_groups"?"Flexgroup":value.title]),["method","采样与口径"]];
const networkRoles = [["data","业务网口（含共用）"],["cluster","集群网口"],["intercluster","intercluster（含共用）"],["management","管理网口"],["unknown","未知 / 用途未确认"],["all","全部端口"]];
const defaultMetric = table => table === "network_ports" ? "combined_utilization_mean" : report.sections[table]?.charts[0] || "";
const metricHeader = spec => spec.unit === "MiB/s" ? spec.header.replace(/MiB\/s/g, "（自动单位）") : spec.header;
const unitLabel = unit => unit === "MiB/s" ? "MiB/s 或 GiB/s" : unit;
const portPurpose = record => record.source_values["端口用途"] ?? record.source_values["端口用途（Role）"] ?? "未知";

function portRoles(record) {
  const enriched = record.source_values["端口用途"];
  const raw = String(portPurpose(record)).toLowerCase();
  const roles = new Set();
  for (const part of raw.split(/\s*\+\s*/)) {
    const role = part.trim().split(/[（(\s]/)[0];
    if (role === "data" && (enriched === undefined || !part.includes("未确认"))) roles.add("data");
    if (["cluster","intercluster"].includes(role)) roles.add(role);
    if (["node-mgmt","cluster-mgmt","management","mgmt"].includes(role)) roles.add("management");
  }
  return roles.size ? [...roles] : ["unknown"];
}

function viewState() {
  return new URLSearchParams({module:moduleName,metric:metricName,top:String(topCount),
    role:networkRole,command:cloudCommand,member:memberMetric,status:flexgroupStatus}).toString();
}

function restoreView() {
  moduleName = "overview";
  metricName = "cpu_mean";
  topCount = 10;
  networkRole = "data";
  cloudCommand = "PUT";
  memberMetric = "iops_mean";
  flexgroupStatus = "";
  cluster = "";
  search = "";
  parentFilter = null;
  flexgroupId = "";
  page = 0;
  const state = new URLSearchParams(location.hash.slice(1));
  const selectedModule = state.get("module");
  if (!navigation.some(([key])=>key===selectedModule)) return;
  moduleName = selectedModule;
  metricName = defaultMetric(moduleName);
  const allowed = report.sections[moduleName];
  const metrics = allowed ? [defaultMetric(moduleName),...allowed.charts,
    ...(moduleName==="network_ports"?["rx_utilization_mean","tx_utilization_mean"]:[])] : [];
  if (metrics.includes(state.get("metric"))) metricName = state.get("metric");
  if ([5,10,20].includes(Number(state.get("top")))) topCount = Number(state.get("top"));
  if (networkRoles.some(([key])=>key===state.get("role"))) networkRole = state.get("role");
  if (["PUT","GET","GET_MULTIRANGE"].includes(state.get("command"))) cloudCommand = state.get("command");
  if (["iops_mean","throughput_mean","latency_mean"].includes(state.get("member"))) memberMetric = state.get("member");
  if (["","skew","normal","low","unknown"].includes(state.get("status"))) flexgroupStatus = state.get("status");
}

function renderIndex() {
  root.innerHTML = `<header><div class="eyebrow">PERFORMANCE TREND REPORT</div><h1>性能趋势 · 首月基线</h1><p>${escapeHtml(report.period)} 采样档案 · 四站点独立范围 · HTML＋Excel 预览</p></header><main class="index"><div class="notice">${escapeHtml(report.limitations[0])} 各site可能重叠，不提供跨site性能加总。</div><h2>选择站点</h2><p class="muted">先看负载分布，再下钻至对象、采样窗口与源行。所有页面与图表均可离线打开。</p><div class="site-grid">${report.sites.map(item => `<article class="panel"><h2>${escapeHtml(item.site)}</h2><span class="muted">${item.clusters.length} 集群 · ${escapeHtml(report.period)}</span><div class="counts"><div><b>${item.counts.nodes}</b><small>节点</small></div><div><b>${item.business_volumes}</b><small>非根逻辑卷</small></div><div><b>${item.counts.fg_groups}</b><small>FG大卷</small></div><div><b>${item.counts.network_ports}</b><small>网络端口</small></div></div><p class="subtle muted">云端：PUT ${item.cloud_states.PUT || 0} / GET ${item.cloud_states.GET || 0} / GET_MULTIRANGE ${item.cloud_states.GET_MULTIRANGE || 0} 条命令记录；${item.cloud_states.unknown || 0} 条未知占位</p><div class="site-links"><a href="${item.slug}.html">查看站点报告</a><a href="${item.slug}.xlsx">Excel全量明细</a></div></article>`).join("")}</div><footer>预览版，不替代PA/SAM原报告。Aggregate深度分析、跨报告关联及Zombie专题暂缓。</footer></main>`;
}

function records(table, businessOnly = false) {
  return site.records.filter(record => record.object_type === table && (!cluster || record.cluster === cluster)
    && (!search || (record.name + " " + record.cluster + " " + record.object_id + " " + (record.source_values.SVM || "")).toLocaleLowerCase().includes(search.toLocaleLowerCase()))
    && (!businessOnly || record.business_hotspot_eligible)
    && (!parentFilter || record.parent_id === parentFilter || record.object_id === parentFilter)
    && (table !== "network_ports" || networkRole === "all" || portRoles(record).includes(networkRole)));
}

function ranked(table, metric, commandFilter = null) {
  return records(table, table === "volumes").filter(record => metricValue(record, metric) !== null
    && (!commandFilter || record.command === commandFilter))
    .sort((first, second) => metricValue(second, metric) - metricValue(first, metric) || first.key.localeCompare(second.key));
}

function bars(table, metric, count = topCount, commandFilter = null) {
  const rankedRows = ranked(table, metric, commandFilter);
  const selected = rankedRows.slice(0, count);
  const spec = report.sections[table].metrics.find(item => item.name === metric);
  if (!selected.length) return `<div class="empty">当前筛选没有有效数值。缺测不补0；本窗口未见活动不代表没有配置。</div>`;
  const maximum = Math.max(...selected.map(record => metricValue(record, metric)), 0);
  return `<div class="bars">${selected.map(record => `<div class="bar-row"><button class="bar-name" data-object="${record.key}" title="${escapeHtml(record.cluster + " / " + record.name)}">${escapeHtml(record.name)}</button><div class="track"><div class="fill" style="width:${maximum > 0 ? metricValue(record, metric) / maximum * 100 : 0}%"></div></div><div class="bar-value">${numberText(metricValue(record, metric), spec.unit)}</div></div>`).join("")}</div><p class="chart-caption">0为条形起点 · ${escapeHtml(unitLabel(spec.unit))} · ${selected.length}/${rankedRows.length} 个有值对象${table === "volumes" ? "（根卷已排除）" : ""}。条长按统一原始单位计算；横向比较各自采样统计，不合并窗口。</p>`;
}

function summary() {
  const counts = Object.fromEntries(Object.keys(report.sections).map(table => [table, table === "network_ports" ?
    site.records.filter(record=>record.object_type===table && (!cluster || record.cluster===cluster) &&
      (!search || (record.name+" "+record.cluster+" "+record.object_id).toLocaleLowerCase().includes(search.toLocaleLowerCase()))).length : records(table).length]));
  const business = records("volumes", true).length;
  return `<div class="cards"><div class="card"><small>节点</small><strong>${counts.nodes}</strong><span>独立采样窗口</span></div><div class="card"><small>非根逻辑卷</small><strong>${business}</strong><span>含FG大卷，不含FG成员</span></div><div class="card"><small>网络端口</small><strong>${counts.network_ports}</strong><span>方向负载与计数器分开</span></div><div class="card"><small>FlexGroup大卷</small><strong>${counts.fg_groups}</strong><span>${counts.fg_members} 实收成员 · ${counts.fg_nodes} 节点分布行</span></div></div>
    <div class="grid"><section class="panel"><h3>节点平均CPU TOP5</h3>${bars("nodes","cpu_mean",5)}</section><section class="panel"><h3>业务卷平均IOPS TOP5</h3>${bars("volumes","iops_mean",5)}</section></div>
    <section class="panel"><h3>首月观察与阅读路径</h3><div class="grid"><div><p>本范围保留 ${counts.volumes} 条逻辑卷记录，其中 ${counts.volumes-business} 条根卷仅在全量明细中展示。TOP随集群与搜索条件更新。</p><p>Flexgroup页集中查看大卷、成员和承载节点。优先标出源报告已触发的采样窗不均；低负载或证据不足不强判严重。</p></div><div><p>FabricPool有 ${records("fabricpool").filter(record=>record.command).length} 条实际命令记录、${records("fabricpool").filter(record=>!record.command).length} 条未知占位。命令记录不是独立后端计数。</p><p>网络默认业务网口、平均合计带宽比，同时保留RX/TX方向负载。无精确分母时不展示自造错误率。</p></div></div><a href="${site.slug}.xlsx">下载本site Excel全量明细（9个页签）</a></section>`;
}

function fgAssessment(record) {
  const source = String(record.source_values["观察结论"] || "");
  if (source === "采样窗口相对不均") return {kind:"skew",label:"重点复核 · 采样窗不均",order:0};
  if (source.includes("低负载")) return {kind:"low",label:"低负载 · 不判偏斜",order:2};
  if (source === "未见明显相对热点") return {kind:"normal",label:"本窗未触发",order:1};
  return {kind:"unknown",label:"证据不足 · 不判偏斜",order:3};
}

function fgBadge(record) {
  const assessment = fgAssessment(record);
  return `<span class="status ${assessment.kind}">${escapeHtml(assessment.label)}</span>`;
}

function metricCell(record, name) {
  const metric = record?.metrics[name];
  return `<td class="num ${metric?.value == null?"na":""}">${numberText(metric?.value,metric?.unit)}</td>`;
}

function fgRows(table, parentId) {
  return site.records.filter(record=>record.object_type===table && record.parent_id===parentId);
}

function flexgroupView() {
  const searchText = search.toLocaleLowerCase();
  const groups = site.records.filter(record=>record.object_type==="fg_groups" && (!cluster || record.cluster===cluster)
    && (!search || [record,...fgRows("fg_members",record.object_id),...fgRows("fg_nodes",record.object_id)]
      .some(item=>(item.name+" "+item.cluster+" "+item.object_id+" "+(item.source_values.SVM || "")).toLocaleLowerCase().includes(searchText))));
  const counts = Object.fromEntries(["skew","normal","low","unknown"].map(kind=>[kind,groups.filter(record=>fgAssessment(record).kind===kind).length]));
  const filtered = groups.filter(record=>!flexgroupStatus || fgAssessment(record).kind===flexgroupStatus)
    .sort((first,second)=>fgAssessment(first).order-fgAssessment(second).order ||
      (metricValue(second,"skew_minutes") ?? -1)-(metricValue(first,"skew_minutes") ?? -1) ||
      (metricValue(second,"iops_mean") ?? -1)-(metricValue(first,"iops_mean") ?? -1) || first.key.localeCompare(second.key));
  if (!filtered.some(record=>record.object_id===flexgroupId)) flexgroupId=filtered[0]?.object_id || "";
  const selected = filtered.find(record=>record.object_id===flexgroupId);
  const logical = selected ? site.records.find(record=>record.object_type==="volumes" && record.object_id===selected.object_id) : null;
  const members = selected ? fgRows("fg_members",selected.object_id).sort((first,second)=>
    (metricValue(second,memberMetric) ?? -Infinity)-(metricValue(first,memberMetric) ?? -Infinity) || first.key.localeCompare(second.key)) : [];
  const nodes = selected ? fgRows("fg_nodes",selected.object_id) : [];
  const groupTable = `<div class="table-wrap"><table id="fg-groups"><thead><tr><th>大卷 / 集群 / SVM</th><th>不均衡观察</th><th>大卷平均IOPS<br>逻辑卷源值</th><th>大卷吞吐<br>自动单位</th><th>大卷延迟<br>ms</th><th>实收 / 共同成员</th><th>共同覆盖</th><th>最热IOPS占比</th><th>最热吞吐占比</th><th>偏斜 / 最长<br>分钟</th><th>全部指标</th></tr></thead><tbody>${filtered.map(record=>{
    const parent=site.records.find(item=>item.object_type==="volumes" && item.object_id===record.object_id);
    return `<tr class="${fgAssessment(record).kind==="skew"?"flagged":""} ${record.object_id===flexgroupId?"selected":""}"><td><button data-fg="${escapeHtml(record.object_id)}">${escapeHtml(record.name)}</button><br><span class="muted">${escapeHtml(record.cluster)} / ${escapeHtml(record.source_values.SVM)}</span></td><td>${fgBadge(record)}<br><span class="muted">${escapeHtml(record.source_values["观察结论"] || "未知")}</span></td>${metricCell(parent,"iops_mean")}${metricCell(parent,"throughput_mean")}${metricCell(parent,"latency_mean")}<td class="num">${numberText(metricValue(record,"received_members"),"count")} / ${numberText(metricValue(record,"common_members"),"count")}</td>${metricCell(record,"coverage")}${metricCell(record,"hottest_iops_share")}${metricCell(record,"hottest_throughput_share")}<td class="num">${numberText(metricValue(record,"skew_minutes"),"minute")} / ${numberText(metricValue(record,"skew_longest_minutes"),"minute")}</td><td><button data-object="${record.key}">分布指标 / 来源</button></td></tr>`;
  }).join("") || `<tr><td colspan="11">没有匹配大卷；请清除搜索或观察筛选。</td></tr>`}</tbody></table></div>`;
  const memberSpecs = ["iops_mean","iops_peak","throughput_mean","latency_mean","latency_interval_p95","iops_peer_ratio","throughput_peer_ratio","hotspot_minutes"];
  const nodeSpecs = ["member_count","iops_mean","throughput_mean","iops_share","throughput_share","iops_normalized","throughput_normalized"];
  const headers = (table,names)=>names.map(name=>{const spec=report.sections[table].metrics.find(item=>item.name===name);return `<th>${escapeHtml(metricHeader(spec))}<br>${escapeHtml(unitLabel(spec.unit))}</th>`;}).join("");
  const maximum = Math.max(...members.map(record=>metricValue(record,memberMetric) ?? 0),0);
  const memberUnit = report.sections.fg_members.metrics.find(spec=>spec.name===memberMetric).unit;
  const selectedDetail = selected ? `<section class="panel" id="fg-selected"><div class="fg-heading"><div><h3>${escapeHtml(selected.name)}</h3><p class="muted">${escapeHtml(selected.cluster)} / ${escapeHtml(selected.source_values.SVM)} · 关联按资源ID</p></div>${fgBadge(selected)}</div>
    <div class="cards"><div class="card"><small>大卷平均IOPS（逻辑卷）</small><strong>${numberText(metricValue(logical,"iops_mean"),"ops/s")}</strong><span>共同分布窗 ${numberText(metricValue(selected,"iops_mean"),"ops/s")} ops/s</span></div><div class="card"><small>大卷平均吞吐（自动单位）</small><strong>${numberText(metricValue(logical,"throughput_mean"),"MiB/s")}</strong><span>共同分布窗 ${numberText(metricValue(selected,"throughput_mean"),"MiB/s")}</span></div><div class="card"><small>大卷平均延迟 ms</small><strong>${numberText(metricValue(logical,"latency_mean"),"ms")}</strong><span>保留源值，不平均成员延迟</span></div><div class="card"><small>共同覆盖 / 有效分钟</small><strong>${numberText(metricValue(selected,"coverage"),"ratio")}</strong><span>${numberText(selected.source_values["共同有效 分钟"],"minute")} 分钟 · ${members.length} 条实收成员</span></div></div>
    <p class="section-note">大卷逻辑统计与成员共同分布窗可能不同，不要求两者相加核对。实收成员不代表配置全集。${metricValue(selected,"coverage")===null || metricValue(selected,"coverage")<0.9 ? "当前覆盖不足90%或未知，不能判断整个请求窗持续不均。" : "覆盖达90%仍只代表本次采样，不代表整月。"}</p>
    <div class="links">${logical?`<button class="btn" data-object="${logical.key}">大卷全部性能指标</button>`:""}<button class="btn" data-object="${selected.key}">分布 / CV / 来源</button></div></section>
    <section class="panel"><div class="metric-controls"><label>成员负载图<select id="member-metric">${["iops_mean","throughput_mean","latency_mean"].map(name=>`<option value="${name}" ${name===memberMetric?"selected":""}>${escapeHtml(report.sections.fg_members.metrics.find(spec=>spec.name===name).header)}</option>`).join("")}</select></label></div><h3>成员对比 · 全部 ${members.length} 条</h3><p class="section-note">同一大卷内比较；条形为各成员源统计。热点仅沿用源规则，点击成员查看读写、IO大小、延迟与有效窗。</p><div class="bars">${members.map(record=>`<div class="bar-row"><button class="bar-name" data-object="${record.key}">${escapeHtml(record.name)}</button><div class="track"><div class="fill" style="width:${maximum>0?(metricValue(record,memberMetric) ?? 0)/maximum*100:0}%"></div></div><div class="bar-value">${numberText(metricValue(record,memberMetric),memberUnit)}</div></div>`).join("") || `<div class="empty">未收到关联成员；不按0负载处理。</div>`}</div>
    <div class="table-wrap member-table"><table id="fg-members"><thead><tr><th>成员 / 承载节点</th><th>源热点标记</th>${headers("fg_members",memberSpecs)}</tr></thead><tbody>${members.map(record=>`<tr class="${["IOPS / 吞吐热点","IOPS热点","吞吐热点","区间相对热点"].includes(record.source_values["相对热点标记"])?"flagged":""}"><td><button data-object="${record.key}">${escapeHtml(record.name)}</button><br><span class="muted">${escapeHtml(record.source_values["节点"])}</span></td><td>${escapeHtml(record.source_values["相对热点标记"] || "未知")}</td>${memberSpecs.map(name=>metricCell(record,name)).join("")}</tr>`).join("") || `<tr><td colspan="10">未收到关联成员</td></tr>`}</tbody></table></div></section>
    <details class="panel" id="fg-node-panel"><summary>承载节点分布（${nodes.length}行，辅助判断成员数量差异）</summary><p class="section-note">节点总负载高可能只因成员更多；归一化倍数以全组每成员为1。此处不单独评定严重偏斜。</p><div class="table-wrap"><table id="fg-nodes"><thead><tr><th>承载节点</th>${headers("fg_nodes",nodeSpecs)}</tr></thead><tbody>${nodes.map(record=>`<tr><td><button data-object="${record.key}">${escapeHtml(record.source_values["承载节点"])}</button></td>${nodeSpecs.map(name=>metricCell(record,name)).join("")}</tr>`).join("") || `<tr><td colspan="8">未收到关联节点分布</td></tr>`}</tbody></table></div></details>` : `<div class="empty">没有匹配大卷，缺测不补0。</div>`;
  return `<h2>Flexgroup</h2><p class="section-note">先在大卷清单定位负载不均，再查看同页成员指标；承载节点分布作为辅助下钻。</p><div class="cards">${[["skew","重点复核"],["normal","本窗未触发"],["low","低负载不判断"],["unknown","证据不足"]].map(([kind,label])=>`<div class="card"><small>${label}</small><strong>${counts[kind]}</strong><span>当前集群 / 搜索范围</span></div>`).join("")}</div>
    <details class="panel"><summary>如何识别不均衡，为什么不直接叫“严重”</summary><p>沿用PA规则：至少2个实收成员、共同窗至少30分钟；IOPS或吞吐高于其他成员均值的2倍，且该维度大卷负载达到1000 IOPS或10 MiB/s。均值或5分钟格触发，保留热点与偏斜时长。低负载不因CV大而报警。</p><p>红色标记为源报告“采样窗口相对不均”，是重点复核项，不等于已证实持续严重不均。覆盖不足90%不推断整个请求窗；严重等级及跨批持续性留待评审与后续真实采样。</p></details>
    <section class="panel"><div class="metric-controls"><label>观察筛选<select id="fg-status"><option value="">全部观察</option>${[["skew","重点复核 · 源触发不均"],["normal","本窗未触发"],["low","低负载不判断"],["unknown","证据不足"]].map(([kind,label])=>`<option value="${kind}" ${kind===flexgroupStatus?"selected":""}>${label}</option>`).join("")}</select></label><label>查看大卷<select id="fg-select">${filtered.map(record=>`<option value="${escapeHtml(record.object_id)}" ${record.object_id===flexgroupId?"selected":""}>${escapeHtml(record.cluster+" / "+record.name)}</option>`).join("")}</select></label></div><h3>大卷清单 · ${filtered.length} 条</h3><p class="section-note">重点复核优先排列。点击大卷名称更新下方成员；“全部指标”打开源指标抽屉。</p>${groupTable}</section>${selectedDetail}`;
}

function detailTable() {
  const section = report.sections[moduleName];
  let selected = records(moduleName);
  selected.sort((first,second) => (metricValue(second,metricName) ?? -Infinity) - (metricValue(first,metricName) ?? -Infinity) || first.key.localeCompare(second.key));
  const specs = section.metrics;
  const shown = [...new Set([metricName,...(moduleName==="network_ports"?["rx_utilization_mean","tx_utilization_mean","rx_utilization_peak","tx_utilization_peak","link_speed"]:section.charts.slice(0,5)),...(moduleName === "fabricpool" ? ["throughput_mean","iops_mean","latency_mean"] : [])])].map(name => specs.find(item=>item.name===name)).filter(Boolean);
  const pages = Math.max(1,Math.ceil(selected.length/pageSize));
  page = Math.min(page,pages-1);
  return `<div class="panel"><h3>全量对象明细</h3><p class="section-note">保留全部 ${selected.length} 条筛选内记录${moduleName==="volumes" ? "（含根卷，根卷不参与上方业务TOP）" : ""}；点对象查看全部指标、有效分钟、缺测原因和来源。</p>
    <div class="table-wrap"><table><thead><tr><th>对象 / 集群</th><th>${moduleName==="fabricpool"?"命令 / 活动状态":moduleName==="network_ports"?"ASUP端口用途 / 物理Role":"源观察 / 类型"}</th>${shown.map(spec=>`<th>${escapeHtml(metricHeader(spec))}<br>${escapeHtml(unitLabel(spec.unit))}</th>`).join("")}<th>来源</th></tr></thead>
    <tbody>${selected.slice(page*pageSize,(page+1)*pageSize).map(record=>`<tr><td><button data-object="${record.key}">${escapeHtml(record.name)}</button><br><span class="muted">${escapeHtml(record.cluster)}</span></td>
    <td>${escapeHtml(moduleName==="network_ports" ? portPurpose(record) : record.command || record.source_values["观察结论"] || record.source_values["相对热点标记"] || record.source_values["卷类型"] || (moduleName==="fabricpool"?"未见有效非零活动":"采样观察"))}${moduleName==="network_ports"?`<br><span class="muted">物理Role：${escapeHtml(record.source_values["ASUP 物理 Role"] ?? record.source_values["端口用途（Role）"] ?? "未知")}</span>`:""}</td>
    ${shown.map(spec=>`<td class="num ${metricValue(record,spec.name)===null?"na":""}" title="${escapeHtml(record.metrics[spec.name]?.missing_reason || "")}">${numberText(metricValue(record,spec.name),spec.unit)}</td>`).join("")}<td>${escapeHtml(record.source.sheet)}:${record.source.row}</td></tr>`).join("") || `<tr><td colspan="${shown.length+3}">没有匹配对象；请清除搜索或父大卷筛选。</td></tr>`}</tbody></table></div>
    <div class="pager"><span class="muted">${page+1}/${pages} 页，每页${pageSize}条</span><div><button class="btn" id="previous" ${page===0?"disabled":""}>上一页</button> <button class="btn" id="next" ${page===pages-1?"disabled":""}>下一页</button></div></div></div>`;
}

function moduleView() {
  if (moduleName === "fg_groups") return flexgroupView();
  const section = report.sections[moduleName];
  const commandControl = moduleName === "fabricpool" ? `<label>图表命令<select id="cloud-command">${["PUT","GET","GET_MULTIRANGE"].map(value=>`<option ${value===cloudCommand?"selected":""}>${value}</option>`).join("")}</select></label>` : "";
  const networkControl = moduleName === "network_ports" ? `<label>端口用途<select id="network-role">${networkRoles.map(([value,label])=>`<option value="${value}" ${value===networkRole?"selected":""}>${label}</option>`).join("")}</select></label>` : "";
  const notes = moduleName === "network_ports" ? `<div class="notice">合计带宽比 =（RX＋TX）比特速率 / 单向链路速率，全双工可超过100%。例如10Gb/s端口RX 6、TX 4Gb/s时合计100%，并非某一方向已满；请结合RX/TX平均与峰值。<br>用途直接读取新版PA的ASUP映射字段，物理Role单独保留。共用端口可同时出现在业务与intercluster筛选中，显示的是同一端口总流量，不拆分、不相加。data（用途未确认）归入未知。旧版仅有物理Role时沿用旧标签，证据见抽屉。配置时点不是PA流量同窗；空筛选不代表没有配置。</div>` : moduleName === "nodes" ? `<details class="panel"><summary>CPU平均、P95、峰值如何计算？</summary><p>先对每个有效原生区间计算CPU = Δcpu_busy / Δcpu_elapsed_time × 100%（通常约5秒）。平均CPU = 所有有效区间Δbusy之和 / Δelapsed之和 × 100%，按计数器elapsed加权，不直接平均显示后的百分比。</p><p>P95：把区间CPU从低到高排序，累加各区间有效秒数，第一次达到总有效秒数95%时的CPU就是P95。同样长的100个区间取第95个数；不做线性插值，也不是去掉最高5%后求平均。峰值 = 全部有效区间CPU中的最大值，不是瞬时值或最忙单核。</p><p>假设平均40%、P95 60%、峰值80%：整体平均40%，至少95%的有效时长不超过60%，最高一个原生区间为80%。缺测时段不补0，P95按区间时长加权而平均按elapsed计数器加权，两者权重不混用。</p></details>` : "";
  return `<h2>${escapeHtml(section.title)}</h2><p class="section-note">${escapeHtml(section.note)}</p>${parentFilter ? `<p class="notice">当前只看选定大卷关联对象。<button class="btn" id="clear-parent">清除关联筛选</button></p>` : ""}
    ${notes}<section class="panel"><div class="metric-controls">${networkControl}<label>TOP指标<select id="metric">${[...new Set([defaultMetric(moduleName),...section.charts,...(moduleName==="network_ports"?["rx_utilization_mean","tx_utilization_mean"]:[])])].map(name=>`<option value="${name}" ${name===metricName?"selected":""}>${escapeHtml(metricHeader(section.metrics.find(spec=>spec.name===name)))}</option>`).join("")}</select></label><label>TOP数量<select id="top">${[5,10,20].map(value=>`<option ${value===topCount?"selected":""}>${value}</option>`).join("")}</select></label>${commandControl}</div>${moduleName==="fabricpool"?`<h3>${escapeHtml(cloudCommand)} ${cloudCommand==="PUT"?"云端写入（下沉相关，归属待确认）":"云端读取"}</h3>`:""}${bars(moduleName,metricName,topCount,moduleName==="fabricpool"?cloudCommand:null)}</section>${detailTable()}`;
}

function methodView() {
  return `<h2>采样与口径</h2><section class="panel"><ul class="source-notes">${report.limitations.map(text=>`<li>${escapeHtml(text)}</li>`).join("")}</ul><p>对象抽屉显示源SHA、Sheet和原行号、每指标有效分钟及校准状态。行级有效开始/结束不是每个指标的有效边界。</p><p>缺测原因：${Object.entries(report.missing_reasons).map(([code,text])=>`${escapeHtml(code)} = ${escapeHtml(text)}`).join("；")}</p></section><section class="panel"><h3>节点请求采样窗（+08:00）</h3><div class="table-wrap"><table><thead><tr><th>节点</th><th>集群</th><th>请求开始</th><th>请求结束</th></tr></thead><tbody>${records("nodes").map(record=>`<tr><td><button data-object="${record.key}">${escapeHtml(record.name)}</button></td><td>${escapeHtml(record.cluster)}</td><td>${escapeHtml(record.window.start)}</td><td>${escapeHtml(record.window.end)}</td></tr>`).join("")}</tbody></table></div></section>`;
}

function bindObjects(container) {
  container.querySelectorAll("[data-object]").forEach(button=>button.onclick=()=>openObject(button.dataset.object));
}

function openObject(key) {
  const record = site.records.find(item=>item.key===key);
  const dialog = document.getElementById("object-dialog");
  const parentId = record.parent_id || (record.object_type==="fg_groups" || (record.object_type==="volumes" && record.source_values["卷类型"]==="FlexGroup") ? record.object_id:null);
  const related = parentId ? site.records.filter(item=>item.key!==record.key && (item.parent_id===parentId || item.object_id===parentId)) : [];
  const metrics = Object.entries(record.metrics).map(([name,metric])=>`<tr>
    <td>${escapeHtml(metric.unit==="MiB/s"?metric.source_header.replace(/MiB\/s/g,"（自动单位）"):metric.source_header)}</td>
    <td class="num" title="${escapeHtml(metric.value === null ? "缺测" : String(metric.value)+" "+metric.unit)}">${numberText(metric.value,metric.unit)} ${metric.unit==="MiB/s"?"":escapeHtml(metric.unit)}</td>
    <td>${numberText(metric.valid_minutes,"minute")}<br><span class="muted">${escapeHtml(metric.duration_header || "未声明专属分母")}</span></td>
    <td>${escapeHtml(metric.missing_reason ? report.missing_reasons[metric.missing_reason] || metric.missing_reason : "有值")}<br>${escapeHtml(record.metric_status[name])}<br>${escapeHtml(metric.calibration_status)}</td></tr>`).join("");
  dialog.innerHTML = `<div class="drawer-head"><div><h2>${escapeHtml(record.name)}</h2><p class="muted">${escapeHtml(record.cluster)} · ${escapeHtml(report.sections[record.object_type].title)} · ${escapeHtml(record.period)}</p></div><button class="btn" id="close-object">关闭</button></div>
    <div class="drawer-body"><p class="section-note">${escapeHtml(report.sections[record.object_type].note)}</p>
    <p class="identity">对象ID：${escapeHtml(record.object_id)}<br>身份：${escapeHtml(record.identity_status)}<br>请求窗口：${escapeHtml(record.window.start)} 至 ${escapeHtml(record.window.end)}<br>行级有效窗：${escapeHtml(record.window.source_valid_start || "未知")} 至 ${escapeHtml(record.window.source_valid_end || "未知")}（不等同逐指标有效窗）</p>
    ${parentId ? `<h3>FG关联对象</h3><div class="links"><button class="btn" data-related="fg_groups">大卷分布</button><button class="btn" data-related="fg_members">成员（${related.filter(item=>item.object_type==="fg_members").length}）</button><button class="btn" data-related="fg_nodes">承载节点（${related.filter(item=>item.object_type==="fg_nodes").length}）</button></div><p class="subtle muted">关联按源ID，不按名称猜测。点击跳转到完整关联明细。</p>`:""}
    <h3>全部指标与有效分钟</h3><p class="subtle muted">IOPS为整数、延迟两位小数；吞吐超过1000MiB/s按1024换算GiB/s。鼠标悬停数值可看未舍入原值。</p>
    <div class="table-wrap"><table><thead><tr><th>源指标</th><th>值 / 单位</th><th>有效分钟</th><th>缺测 / 比较 / 校准</th></tr></thead><tbody>${metrics}</tbody></table></div>
    <details><summary>原始补充字段、源观察和口径（未舍入证据）</summary><table><tbody>${Object.entries(record.source_values).map(([header,value])=>`<tr><td>${escapeHtml(header)}</td><td>${escapeHtml(value ?? "源空白")}</td></tr>`).join("")}</tbody></table></details>
    <p class="identity">来源SHA256：${escapeHtml(record.source.sha256)}<br>源Sheet：${escapeHtml(record.source.sheet)}；原行：${record.source.row}；原表头行：${record.source.header_row}<br>批次：${escapeHtml(record.batch_id)}；修订：${record.revision}<br>源软件/计算版本：${escapeHtml(record.versions.source_software)} / ${escapeHtml(record.versions.source_calculation)}</p></div>`;
  dialog.querySelector("#close-object").onclick=()=>dialog.close();
  dialog.querySelectorAll("[data-related]").forEach(button=>button.onclick=()=>{
    moduleName="fg_groups"; flexgroupId=parentId; flexgroupStatus=""; parentFilter=null; page=0; search=""; dialog.close(); renderSite();
    const target=button.dataset.related==="fg_nodes"?"fg-node-panel":button.dataset.related==="fg_members"?"fg-members":"fg-selected";
    const element=document.getElementById(target);
    if(element?.tagName==="DETAILS") element.open=true;
    element?.scrollIntoView({block:"start"});
  });
  if(!dialog.open) dialog.showModal();
}

function renderSite() {
  root.innerHTML = `<header><div class="eyebrow">PERFORMANCE TREND REPORT</div><h1>${escapeHtml(site.site)} · 性能基线</h1><p>${escapeHtml(report.period)} 采样窗口 · 首月预览 · <a class="navback" href="index.html">返回所有site</a></p></header><div class="layout"><aside>${navigation.map(([key,title])=>`<button data-module="${key}" class="${moduleName===key?"active":""}">${escapeHtml(title)}</button>`).join("")}<a href="${site.slug}.xlsx">Excel全量明细</a><small>总览 → 集群 → 对象<br>离线图表，无外部资源<br>开发预览，非正式发布</small></aside><main><div class="toolbar"><label>site<select id="site">${report.site_links.map(item=>`<option value="${item.slug}" ${item.slug===site.slug?"selected":""}>${escapeHtml(item.site)}</option>`).join("")}</select></label><label>集群<select id="cluster"><option value="">全部集群（${site.clusters.length}）</option>${site.clusters.map(value=>`<option value="${escapeHtml(value)}" ${cluster===value?"selected":""}>${escapeHtml(value)}</option>`).join("")}</select></label><label>对象 / SVM / ID搜索<input id="search" value="${escapeHtml(search)}" placeholder="输入名称、SVM或资源ID"></label></div><div class="notice">仅首月基线，无月环比或预测。各对象采样窗可能不同；缺测不补0，云端延迟待同窗校准。</div><div id="content">${moduleName==="overview"?summary():moduleName==="method"?methodView():moduleView()}</div><footer>源PA为短窗口采样统计。Aggregate深度分析、跨报告关联与Zombie专题未纳入本预览。</footer></main></div><dialog id="object-dialog"></dialog>`;
  root.querySelectorAll("[data-module]").forEach(button=>button.onclick=()=>{
    moduleName=button.dataset.module; metricName=defaultMetric(moduleName); parentFilter=null;page=0;renderSite();
  });
  document.getElementById("site").onchange=event=>{
    if (report.site_links.some(item=>item.slug===event.target.value)) location.href=event.target.value+".html#"+viewState();
  };
  document.getElementById("cluster").onchange=event=>{cluster=event.target.value;page=0;parentFilter=null;renderSite();};
  document.getElementById("search").onchange=event=>{search=event.target.value;page=0;renderSite();};
  if(moduleName==="fg_groups") {
    document.getElementById("fg-status").onchange=event=>{flexgroupStatus=event.target.value;renderSite();};
    document.getElementById("fg-select").onchange=event=>{flexgroupId=event.target.value;renderSite();};
    root.querySelectorAll("[data-fg]").forEach(button=>button.onclick=()=>{flexgroupId=button.dataset.fg;renderSite();document.getElementById("fg-selected")?.scrollIntoView({block:"start"});});
    if(document.getElementById("member-metric")) document.getElementById("member-metric").onchange=event=>{memberMetric=event.target.value;renderSite();};
  } else if(report.sections[moduleName]) {
    document.getElementById("metric").onchange=event=>{metricName=event.target.value;page=0;renderSite();};
    document.getElementById("top").onchange=event=>{topCount=Number(event.target.value);renderSite();};
    if(document.getElementById("cloud-command")) document.getElementById("cloud-command").onchange=event=>{cloudCommand=event.target.value;renderSite();};
    if(document.getElementById("network-role")) document.getElementById("network-role").onchange=event=>{networkRole=event.target.value;page=0;renderSite();};
    document.getElementById("previous").onclick=()=>{page--;renderSite();};
    document.getElementById("next").onclick=()=>{page++;renderSite();};
    if(document.getElementById("clear-parent")) document.getElementById("clear-parent").onclick=()=>{parentFilter=null;page=0;renderSite();};
  }
  bindObjects(root);
  if (["http:","https:","file:"].includes(location.protocol)) history.replaceState(null,"","#"+viewState());
}
if(report.page==="index") renderIndex(); else {
  restoreView();
  renderSite();
  window.addEventListener("hashchange",()=>{restoreView();renderSite();});
}
