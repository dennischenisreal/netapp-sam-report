const model = typeof loadedCustomerModel === "undefined" ?
  JSON.parse(document.querySelector("#report-data").textContent) : loadedCustomerModel;
const app = document.querySelector("#app");
const latest = model.batches.length - 1;
const names = {...model.modules, dashboard:"总览", evidence:"批次证据"};
const nav = ["dashboard", "nodes", "volumes", "network_ports", "fg_groups", "fabricpool", "evidence"];
const defaults = {nodes:"cpu_mean",volumes:"iops_mean",network_ports:"combined_utilization_mean",
  fg_groups:"iops_cv",fg_members:"iops_mean",fg_nodes:"iops_normalized",fabricpool:"throughput_mean"};
const chartMetrics = {nodes:["cpu_mean","cpu_interval_p95","iops_mean","throughput_mean","latency_mean"],
  volumes:["iops_mean","throughput_mean","latency_mean","latency_interval_p95"],
  network_ports:["combined_utilization_mean","rx_utilization_mean","tx_utilization_mean","rx_utilization_peak","tx_utilization_peak"],
  fg_groups:["iops_mean","iops_cv","hottest_iops_share","skew_minutes"],
  fg_members:["iops_mean","throughput_mean","latency_mean"],fg_nodes:["iops_normalized","throughput_normalized"],
  fabricpool:["throughput_mean","iops_mean","latency_mean"]};
const state = {page:"dashboard",batch:latest, range:"12",metric:"cpu_mean",cluster:"",query:"",
  purpose:"业务",command:"PUT",limit:10,chartLimit:10,view:latest?"trend":"snapshot",preferredView:"trend",tablePage:0, object:null};
let charts = [];
let chartDomain;
const portableOptions = {range:["12","all"],purpose:["","业务","intercluster","集群","管理","未知"],
  command:["","PUT","GET","GET_MULTIRANGE","UNKNOWN_COMMAND"],limit:[5,10,20,50,100],chartLimit:[5,10,20]};
function restoreSiteView(hash) {
  const view = new URLSearchParams(hash.slice(1));
  const page = view.get("page");
  if (page && Object.hasOwn(names,page)) {
    state.page=page;
    const metrics=model.metricInfo[page]||{};
    const metric=view.get("metric");
    const primary=defaults[page];
    state.metric=Object.hasOwn(metrics,metric)?metric:Object.hasOwn(metrics,primary)?primary:Object.keys(metrics)[0]||"";
    if (metric && metric!==state.metric) state.unavailableMetric=metric;
  }
  for (const [field,allowed] of Object.entries(portableOptions)) {
    const value=allowed.find(candidate=>String(candidate)===view.get(field));
    if (value!==undefined) state[field]=value;
  }
  if (["trend","snapshot"].includes(view.get("view"))) state.preferredView=view.get("view");
  state.view=latest?state.preferredView:"snapshot";
}
function siteViewHash() {
  return new URLSearchParams({page:state.page,metric:state.unavailableMetric||state.metric,view:state.preferredView,
    ...Object.fromEntries(Object.keys(portableOptions).map(field=>[field,state[field]]))}).toString();
}
if (model.siteLinks || model.customerNavigation) restoreSiteView(window.location.hash);
const escaped = value => String(value ?? "").replace(/[&<>"']/g, char => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"})[char]);
const indexOf = new Map(model.objects.map((object, index) => [object,index]));
const date = value => value ? value.replace("T"," ").replace("+08:00","") : "—";
const metricLabel = (type, key) => model.metricInfo[type]?.[key]?.label || key;
const batchLabel = index => model.batches[index].sample[2];
const point = object => object.points[state.batch];
const display = object => point(object).display || object;
const snapshot = () => state.view==="snapshot";
const change = object => point(object).metrics[state.metric] || {};
const formats = (value, unit) => {
  if (value == null) return "—";
  if (unit === "ratio") return (value * 100).toFixed(2) + "%";
  if (unit === "MiB/s") return value > 1000 ? (value/1024).toFixed(2) + " GiB/s" : value.toFixed(2) + " MiB/s";
  if (unit === "ops/s" || unit === "count") return Math.round(value).toLocaleString("en-US") + (unit === "ops/s" ? " IOPS" : "");
  return value.toFixed(2) + (unit && unit !== "dimensionless" ? " " + unit : "");
};
const delta = m => m.absolute_change == null ? "—" : (m.absolute_change > 0 ? "+" : "") +
  (m.unit === "ratio" ? m.percentage_point_change.toFixed(2) + " 个百分点" : formats(m.absolute_change,m.unit));
const badge = m => m.status ? '<span class="tag '+m.status+'">'+model.status[m.status]+'</span>' : "—";
const textRow = (headers, rows) => '<div class="scroll"><table><thead><tr>'+headers.map(h=>'<th>'+h+'</th>').join("")+
  '</tr></thead><tbody>'+rows.map(row=>'<tr>'+row.map((cell,i)=>'<td'+(cell?.number ? ' class="number"' : '')+'>'+(cell?.number ? cell.value : cell)+'</td>').join("")+'</tr>').join("")+'</tbody></table></div>';
const num = value => ({number:true,value});
const select = (label,key,values) => '<label>'+label+'<select aria-label="'+escaped(label)+'" data-field="'+key+'">'+values.map(([value,name])=>
  '<option value="'+escaped(value)+'"'+(String(state[key])===String(value)?' selected':'')+'>'+escaped(name)+'</option>').join("")+'</select></label>';
function siteSelect() {
  if (!(model.siteLinks?.length>1)) return "";
  return '<label class="site-picker">站点<select aria-label="站点" data-switch-site>'+
    model.siteLinks.map(item=>'<option value="'+escaped(item.file)+'"'+(item.site===model.site?' selected':'')+'>'+
      escaped(item.site)+'</option>').join("")+'</select></label>';
}
const openObject = (object,batch) => '<button class="object" data-object="'+indexOf.get(object)+'"'+
  (batch==null?"":' data-source-batch="'+batch+'"')+'>'+
  escaped((batch==null?display(object):object.points[batch].display||object).name)+'</button>';
const summaryHeaders = ["专题","首次观测","当前观测","共同观测","仅首批观测","仅当前批观测"];
const ink = ["#08796f","#2457a9","#98412d","#78549b","#996300","#a23068","#376a27","#136b8b","#6f4836","#873fba",
  "#bf4c16","#435c89","#8e2040","#238460","#7c6c26","#b3378a","#41566c","#7554a1","#3e731f","#996138"];
const topOptions = values => values.map(n=>[n,"TOP "+n]);
const overviewTrends = [
  ["nodes","cpu_mean","节点平均 CPU"],
  ["volumes","iops_mean","业务卷平均 IOPS"],
  ["network_ports","combined_utilization_mean","业务口平均合计带宽比"],
  ["fg_groups","iops_cv","FlexGroup 成员 IOPS CV"],
  ["fabricpool","throughput_mean","FabricPool PUT 平均吞吐","PUT"]
];
function graphIndexes() {
  const start = state.range === "all" ? 0 : Math.max(0,state.batch-11);
  return model.batches.slice(start,state.batch+1).map((_,i)=>start+i);
}
function metricAt(object,key,index) {
  return object.points[index].metrics[key] || {};
}
function validPoint(object,key,index) {
  return Number.isFinite(metricAt(object,key,index).current) &&
    Number.isFinite(Date.parse(object.points[index].ref?.window.start));
}
function trendCard(kind,key,title,objects,options={}) {
  const indexes = graphIndexes();
  const {command, page=false} = options;
  const candidates = objects.filter(o=>!command || o.command===command);
  const value = (object,index) => metricAt(object,key,index).current;
  const top = index => candidates.filter(o=>validPoint(o,key,index))
    .sort((a,b)=>value(b,index)-value(a,index));
  const current = top(state.batch);
  const changed = current.filter(o=>Number.isFinite(metricAt(o,key,state.batch).absolute_change))
    .sort((a,b)=>Math.abs(metricAt(b,key,state.batch).absolute_change)-Math.abs(metricAt(a,key,state.batch).absolute_change));
  const independent = kind==="fabricpool" && !candidates.some(object=>indexes.some(index=>
    Number.isFinite(metricAt(object,key,index).absolute_change)));
  const historicalRanks = indexes.filter(i=>i!==state.batch).reverse().slice(0,state.chartLimit).map(top);
  const byBatch = [current,...historicalRanks];
  const candidatesInOrder = independent
    ? Array.from({length:state.chartLimit},(_,rank)=>byBatch.map(rows=>rows[rank])).flat()
    : [changed[0],...current,...historicalRanks.flat()];
  const chosen = [...new Set(candidatesInOrder.filter(Boolean))].slice(0,state.chartLimit);
  const subtitle = (independent ? "各批高值独立展示" : "当前高值与最大绝对变化")+
    " · "+chosen.length+" / "+state.chartLimit+" 个";
  const index = charts.push({key,indexes,objects:chosen,independent,globalAxis:true})-1;
  return '<article class="trend-card"><div class="trend-title"><h3>'+escaped(title)+'</h3>'+
    (page?'<button class="jump" data-page="'+kind+'">查看专题 <span aria-hidden="true">›</span></button>':'')+'</div>'+
    '<p class="trend-scope">'+escaped(subtitle)+'</p>'+
    (chosen.length?'<canvas data-chart="'+index+'" role="img" aria-label="'+escaped(title)+'采样趋势"></canvas>'+
      (model.customerNavigation?'<details class="trend-readings"><summary>查看对象与采样值</summary>':"")+
      '<ul class="trend-legend" aria-label="对象与采样值">'+chosen.map((object,i)=>{
        const observations=indexes.filter(j=>validPoint(object,key,j));
        const last=observations.at(-1);
        const point=metricAt(object,key,last);
        const first=observations.at(0);
        const isCurrent=last===state.batch;
        const palette=model.customerNavigation?customerColors:ink;
        return '<li data-series="'+i+'"><span class="legend-dot" style="background:'+palette[i]+'" aria-hidden="true"></span>'+openObject(object)+
          '<span class="legend-values">'+(first!==last?'<small title="'+escaped(date(object.points[first].ref.window.start))+'">'+
          escaped(formats(value(object,first),point.unit))+' <span aria-hidden="true">→</span></small> ':'')+
          '<strong title="'+escaped(date(object.points[last].ref.window.start))+'">'+escaped(formats(point.current,point.unit))+'</strong>'+
          ((!isCurrent || independent)?' <small>'+escaped(object.points[last].ref.window.start.slice(5,10))+'</small>':'')+'</span>'+
          (isCurrent && point.absolute_change!=null && observations.length>1?
            '<small class="legend-delta" title="'+escaped(date(point.previous_window?.start))+'">较上次 '+escaped(delta(point))+'</small>':'')+'</li>';
      }).join("")+'</ul>'+(model.customerNavigation?"</details>":""):'<p class="empty trend-empty">所选范围暂无有效观测。</p>')+'</article>';
}
function cloudBatchCard(key,title,objects,command,{page=false}={}) {
  const indexes=graphIndexes();
  const candidates=objects.filter(object=>object.command===command);
  const winners=indexes.map(index=>candidates.filter(object=>validPoint(object,key,index))
    .sort((a,b)=>metricAt(b,key,index).current-metricAt(a,key,index).current)[0]);
  const points=[];
  for (const [position,index] of indexes.entries()) {
    const winner=winners[position];
    const current=winner?.points[index];
    const preceding=points[index-1]?.ref;
    const chronological=preceding?.window.start<current?.ref.window.start;
    points[index]=current?{ref:current.ref,metrics:{[key]:{...current.metrics[key],
      status:chronological?"descriptive_only":"baseline_only"}}}:{metrics:{}};
  }
  const chart=charts.push({objects:[{points}],key,indexes,globalAxis:true})-1;
  return '<article class="trend-card cloud-batch-card"><div class="trend-title"><h3>'+escaped(title)+'</h3>'+
    (page?'<button class="jump" data-page="fabricpool">查看专题 <span aria-hidden="true">›</span></button>':'')+'</div>'+
    '<p class="trend-scope">每批取该命令各有效记录中此指标的最高值。点代表采样统计，来源对象可随批次变化。</p>'+
    (winners.some(Boolean)?'<canvas data-chart="'+chart+'" role="img" aria-label="'+escaped(title)+'批次最高值趋势"></canvas>'+
      '<ul class="cloud-batch-values">'+indexes.map((index,position)=>{
        const winner=winners[position], metric=winner && metricAt(winner,key,index);
        const label=escaped(model.batches[index].starts.join("、") || batchLabel(index));
        return '<li><small>'+label+'</small>'+(winner?
          '<strong>'+escaped(formats(metric.current,metric.unit))+'</strong>'+
          '<span title="'+escaped(date(winner.points[index].ref.window.start))+'">'+openObject(winner,index)+'</span>':
          '<span class="muted">本批未见有效观测</span>')+'</li>';
      }).join("")+'</ul>':'<p class="empty">所选批次没有该命令的有效观测。</p>')+'</article>';
}
function snapshotCard(kind,key,title,objects,options={}) {
  const ranked=objects.filter(o=>(!options.command || o.command===options.command) &&
    point(o).ref && (kind!=="volumes" || point(o).hotspot) && Number.isFinite(changeValue(o,key)))
    .sort((a,b)=>changeValue(b,key)-changeValue(a,key));
  const chosen=ranked.slice(0,state.limit);
  const maximum=Math.max(0,...chosen.map(o=>Math.abs(changeValue(o,key))));
  return '<article class="trend-card snapshot-card"><div class="trend-title"><h3>'+escaped(title)+'</h3>'+
    (options.page?'<button class="jump" data-page="'+kind+'">查看专题 <span aria-hidden="true">›</span></button>':'')+'</div>'+
    '<p class="trend-scope">本批排名 · '+chosen.length+' / '+ranked.length+' 个有值对象</p>'+
    (chosen.length?'<ol class="snapshot-bars">'+chosen.map(o=>{
      const metric=metricAt(o,key,state.batch);
      const width=maximum?Math.abs(metric.current)/maximum*100:0;
      return '<li>'+openObject(o)+'<strong>'+escaped(formats(metric.current,metric.unit))+
        '</strong><span class="snapshot-track" aria-hidden="true"><span style="width:'+width+'%"></span></span></li>';
    }).join("")+'</ol>':'<p class="empty">本批筛选暂无有效数值。</p>')+'</article>';
}
const changeValue = (object,key) => metricAt(object,key,state.batch).current;
function snapshotSection(title,cards) {
  return '<section class="trend-section snapshot-section" aria-label="'+escaped(title)+'"><div class="section-head"><div><h2>'+
    escaped(title)+'</h2><p class="muted">'+escaped(model.batches[state.batch].starts.join("、"))+
    ' 批次采样。每张图按本批所选指标排名。</p></div></div><div class="trend-grid">'+cards.join("")+'</div></section>';
}
function chartSection(title,cards,description) {
  return '<section class="trend-section" aria-label="'+escaped(title)+'"><div class="section-head"><div><h2>'+
    escaped(title)+'</h2><p class="muted">'+escaped(description)+'</p></div>'+
    '<div class="chart-key"><span><i></i>可比</span>'+
    (model.customerNavigation?'<span><i class="soft"></i>浅色线 · 仅描述</span>':'<span><i class="dash"></i>仅描述</span>')+
    '<span><i class="dot"></i>独立观测</span></div>'+
    '</div><div class="trend-grid">'+cards.join("")+'</div></section>';
}
function dashboard() {
  if (snapshot()) {
    const cards=overviewTrends.map(([kind,key,title,command])=>snapshotCard(kind,key,title,
      model.objects.filter(o=>o.module===kind && (kind!=="network_ports" || matchesPort(o,"业务"))),
      {command,page:true}));
    const counts=model.batches[state.batch].counts;
    return '<div class="highlights snapshot-counts">'+[["nodes","节点"],["volumes","逻辑卷"],["network_ports","网络端口"],
      ["fg_groups","FlexGroup 大卷"]].map(([key,label])=>'<div class="card"><span>'+label+'</span><strong>'+
      (counts[key]||0).toLocaleString()+'</strong></div>').join("")+'</div>'+snapshotSection("单批性能总览",cards)+
      '<section class="card"><h2>采样来源</h2><p>'+escaped(model.batches[state.batch].file)+
      '</p><button data-page="evidence">查看批次证据</button></section>';
  }
  const first = 0;
  const coverage = Object.entries(model.modules).map(([key,label]) => {
    const objects = model.objects.filter(o=>o.module===key);
    const prior = objects.filter(o=>o.points[first].ref).length;
    const current = objects.filter(o=>point(o).ref).length;
    const same = objects.filter(o=>o.points[first].ref && point(o).ref).length;
    return [escaped(label),num(prior),num(current),num(same),num(prior-same),num(current-same)];
  });
  const counts = {};
  for (const object of model.objects) for (const metric of Object.values(point(object).metrics))
    counts[metric.status] = (counts[metric.status] || 0) + 1;
  const nodes = model.objects.filter(o=>o.module==="nodes" && point(o).metrics.cpu_mean.current != null);
  const top = [...nodes].sort((a,b)=>point(b).metrics.cpu_mean.current-point(a).metrics.cpu_mean.current)[0];
  const rising = [...nodes].filter(o=>point(o).metrics.cpu_mean.absolute_change > 0)
    .sort((a,b)=>point(b).metrics.cpu_mean.absolute_change-point(a).metrics.cpu_mean.absolute_change)[0];
  const panels=overviewTrends.map(([kind,key,title,command])=>{
    const objects=model.objects.filter(o=>o.module===kind &&
      (kind!=="volumes" || o.points.slice(0,state.batch+1).some(p=>p.hotspot)) &&
      (kind!=="network_ports" || matchesPort(o,"业务")));
    return kind==="fabricpool"?cloudBatchCard(key,title+" · 批次最高值",objects,command,{page:true}):
      trendCard(kind,key,title,objects,{page:true});
  });
  return '<div class="overview"><div class="highlights">'+(top?'<div class="card"><span>当前最高平均 CPU</span><strong>'+
      formats(point(top).metrics.cpu_mean.current,"ratio")+'</strong>'+openObject(top)+'</div>':'')+
    (rising?'<div class="card"><span>平均 CPU 最大增加</span><strong>'+
      delta(point(rising).metrics.cpu_mean)+'</strong>'+openObject(rising)+' '+badge(point(rising).metrics.cpu_mean)+'</div>':'')+
    '<div class="card"><span>当前批描述性差值</span><strong>'+(counts.descriptive_only||0).toLocaleString()+'</strong>'+
    '<small>严格可比 '+(counts.comparable||0).toLocaleString()+' 项</small></div></div>'+
    chartSection("跨批次趋势",panels,"横轴为各对象实际采样起点（UTC+08:00）。缺测与不可比区间留断点。")+'</div>'+
    '<section class="card"><h2>比较资格</h2><p class="note">采样值反映各自短窗口。比较资格取决于身份、有效窗、计算口径及校准证据。</p>'+
    '<div class="cards">'+
    '<div class="card"><strong>指标比较资格</strong><br>'+Object.entries(model.status).map(([key,label])=>
      label+' '+(counts[key]||0).toLocaleString()).join('　')+'</div></div></section>'+
    '<section class="card"><h2>对象覆盖</h2><p class="muted">按稳定身份统计；云端未确认归属的记录保留为各批独立观察。各对象层级不相加。</p>'+
    textRow(summaryHeaders,coverage)+'</section>';
}
function evidence() {
  const rows = model.batches.map((batch,i)=>[escaped(batchLabel(i)),escaped(batch.starts.join("、")),
    escaped(date(batch.start)),escaped(date(batch.end)),escaped(batch.file),'<code>'+escaped(batch.sha)+'</code>']);
  return '<section class="card"><h2>批次与源文件</h2><p class="muted">时区 UTC+08:00。表内首末时间概括分散采样，各对象窗见趋势下钻。</p>'+
    textRow(["批次","实际开采日期","最早开始","最晚结束","源 PA 报告","SHA-256"],rows)+'</section>'+
    '<section class="card"><h2>身份待核对</h2><p class="muted">名称相同而身份不同的候选保留原 ID。云端命令需有后端映射证据才能跨期连线。</p>'+
    textRow(["专题","源对象","命令","前批","后批"],model.identityCandidates.map(row=>[escaped(names[row.module]),
      escaped(row.display_key.join(" / ")),escaped(row.command),escaped(row.previous_sample[2]),escaped(row.current_sample[2])]))+'</section>';
}
function visibleObjects() {
  const query = state.query.trim().toLowerCase();
  return model.objects.filter(o=>o.module===state.page && (!snapshot() || point(o).ref) &&
    (!state.cluster || display(o).cluster===state.cluster) &&
    (!query || [display(o).name,o.id,display(o).svm].some(value=>value.toLowerCase().includes(query))) &&
    (o.module!=="network_ports" || !state.purpose || matchesPort(o)) &&
    (o.module!=="fabricpool" || !state.command || o.command===state.command));
}
function matchesPort(object,purposeFilter=state.purpose) {
  const p = point(object).ref ? point(object) : object.points.slice(0,state.batch).reverse().find(prior=>prior.ref);
  const purpose = String(p?.purpose || "").toLowerCase();
  const role = String(p?.role || "").toLowerCase();
  if (purposeFilter === "业务") return purpose ? /业务|\bdata\b/.test(purpose) && !/未确认/.test(purpose) : role==="data";
  if (purposeFilter === "intercluster") return purpose.includes("intercluster");
  if (purposeFilter === "集群") return /集群|^cluster$/.test(purpose || role) && !purpose.includes("intercluster");
  if (purposeFilter === "管理") return /管理|mgmt/.test(purpose || role);
  return !purpose && !["data","cluster","node-mgmt","cluster-mgmt"].includes(role) ||
    /未知|未确认|unknown|其他/.test(purpose);
}
function statTable(title,objects) {
  return '<section class="card"><h3>'+title+'</h3>'+(!objects.length?'<p class="empty">当前筛选下无记录。</p>':
    textRow(["对象","上次有效","当前","采样差","间隔","比较资格"],objects.map(o=>{const m=change(o);
      const days=m.interval?.elapsed_days;
      return [openObject(o),num(formats(m.previous,m.unit)),num(formats(m.current,m.unit)),num(delta(m)),
        num(days==null?"—":Number(days.toFixed(2))+" 天"),badge(m)];})))+'</section>';
}
function modulePage() {
  const info = model.metricInfo[state.page] || {};
  const clusters = [...new Set(model.objects.filter(o=>o.module===state.page && (!snapshot() || point(o).ref))
    .map(o=>display(o).cluster))].filter(Boolean).sort();
  const objects = visibleObjects();
  const graphObjects = objects.filter(o=>o.module!=="volumes" || o.points.slice(0,state.batch+1).some(p=>p.hotspot));
  const metricKeys = [...new Set([state.metric,...(chartMetrics[state.page]||[])])].filter(key=>info[key]);
  const commands = state.page==="fabricpool" && !state.command ? ["PUT","GET","GET_MULTIRANGE"] : [state.command];
  const panel = snapshot() ? snapshotCard : trendCard;
  const panels = commands.flatMap(command=>metricKeys.map(key=>panel(state.page,key,
    (state.page==="fabricpool"?command+" ":"")+metricLabel(state.page,key),graphObjects,
    {command:state.page==="fabricpool"?command:undefined})));
  const cloudSection=!snapshot() && state.page==="fabricpool" && state.command!=="UNKNOWN_COMMAND"
    ? chartSection("FabricPool 批次统计趋势",commands.flatMap(command=>metricKeys.map(key=>
      cloudBatchCard(key,command+" · "+metricLabel(state.page,key),graphObjects,command))),
      "PUT、GET、GET_MULTIRANGE 分开统计。虚线连接各批统计最高值，缺测留断点。云端延迟待同窗校准。") : "";
  const rankable = objects.filter(o=>change(o).current!=null && (o.module!=="volumes" || point(o).hotspot));
  const rankingTables=commands.map(command=>{
    const ranked=state.page==="fabricpool"?rankable.filter(o=>o.command===command):rankable;
    const prefix=state.page==="fabricpool"?command+" · ":"";
    const top=[...ranked].sort((a,b)=>change(b).current-change(a).current).slice(0,state.limit);
    const movements=ranked.filter(o=>change(o).absolute_change!=null && change(o).absolute_change!==0)
      .sort((a,b)=>Math.abs(change(b).absolute_change)-Math.abs(change(a).absolute_change)).slice(0,state.limit);
    return '<div class="split">'+statTable(prefix+"当前批 TOP "+state.limit,top)+
      statTable(prefix+"绝对变化 TOP "+state.limit,movements)+'</div>';
  }).join("");
  const count = Math.max(1,Math.ceil(objects.length/25));
  const subnav = state.page.startsWith("fg_") ? '<nav aria-label="FlexGroup 层级">'+
    ["fg_groups","fg_members","fg_nodes"].map(key=>'<button data-page="'+key+'" aria-current="'+(key===state.page)+'">'+names[key]+'</button>').join("")+'</nav>' : "";
  const note = {network_ports:"合计带宽比按单向线速作分母。共用端口进入业务和 intercluster 筛选。方向值与错误增量分开查看。",
    fabricpool:"云端命令分别展示。批内句柄未确认跨期后端身份，云端延迟待同窗校准。",volumes:"热点榜保留业务卷。高延迟与 IOPS、吞吐一并复核。",
    fg_groups:"实收成员与共同窗口变化会限制大卷分布对照。选中大卷可查看成员与承载节点。",nodes:"CPU P95 为有效时长加权的原生区间分位点。"}[state.page];
  return '<section class="card"><h2>'+escaped(names[state.page])+'</h2>'+subnav+(note?'<p class="muted note">'+note+'</p>':'')+
    (state.unavailableMetric?'<p class="muted note">本站未提供上一站所选指标。'+
      (state.metric?'当前显示 '+escaped(metricLabel(state.page,state.metric))+'。':'')+'</p>':'')+
    '<div class="topic-filters" role="group" aria-label="专题筛选"><div class="filters topic-scope">'+
    select("集群","cluster",[["","全部集群"],...clusters.map(s=>[s,s])])+
    '<label class="topic-search">对象搜索<input type="search" data-field="query" placeholder="名称、SVM 或 ID" value="'+
    escaped(state.query)+'"></label></div><div class="filters topic-metrics">'+
    select("指标","metric",Object.entries(info).map(([k,v])=>[k,v.label]))+
    (state.page==="network_ports"?select("端口用途","purpose",["","业务","intercluster","集群","管理","未知"].map(s=>[s,s||"全部"])):"")+
    (state.page==="fabricpool"?select("命令","command",["PUT","GET","GET_MULTIRANGE","UNKNOWN_COMMAND",""].map(s=>[s,s||"全部"])):"")+
    '</div></div></section>'+
    (snapshot()?snapshotSection("专题单批数值",panels):
      cloudSection+chartSection(state.page==="fabricpool"?"云端对象观测":"专题趋势",panels,
        state.page==="fabricpool"?"批内对象点保留各自的来源，具备连续后端身份和比较资格时显示对象线。":
        "图例可滚动。悬停或聚焦对象名可突出对应线条，点击查看采样证据。")+
      rankingTables)+
    '<section class="card"><h3>全量对象 <small>'+objects.length+'</small></h3>'+
    textRow(snapshot()?["对象","集群","本批值","请求开始","请求结束"]:
      ["对象","集群","上次有效","当前","采样差","比较资格","热点状态"],objects.slice(state.tablePage*25,state.tablePage*25+25).map(o=>{
      const m=change(o);
      if (snapshot()) return [openObject(o),escaped(display(o).cluster),num(formats(m.current,m.unit)),
        escaped(date(point(o).ref.window.start)),escaped(date(point(o).ref.window.end))];
      const key=[o.module,state.metric,o.command,state.cluster].join("/");
      const flags=state.batch===latest && state.limit===10 && !state.query &&
        (o.module!=="network_ports" || !state.purpose) ? model.topMembership[key]||{} : {};
      const status=Object.entries({persistent:"持续上榜",entered:"新上榜",left:"退出榜",not_observed:"本批未观测"}).find(([flag])=>flags[flag]?.includes(o.id));
      return [openObject(o),escaped(display(o).cluster),num(formats(m.previous,m.unit)),num(formats(m.current,m.unit)),num(delta(m)),badge(m),status?.[1]||"—"]; }))+
    '<div class="pager"><button data-turn="-1" '+(!state.tablePage?'disabled':'')+'>上一页</button>'+
    (state.tablePage+1)+' / '+count+'<button data-turn="1" '+(state.tablePage+1>=count?'disabled':'')+'>下一页</button></div></section>';
}
function objectDetail(object) {
  const current=point(object);
  const parent=display(object);
  const relevant=model.objects.filter(o=>display(o).parent===object.id && o!==object && (!snapshot() || point(o).ref));
  const related = object.module==="fg_groups" ? relevant : [];
  const linked = related.length?'<details><summary>大卷成员与承载节点（'+related.length+'）</summary>'+
    textRow(["对象","层级","当前 IOPS","当前吞吐"],related.map(o=>[openObject(o),escaped(names[o.module]),
      num(formats(point(o).metrics.iops_mean?.current,"ops/s")),num(formats(point(o).metrics.throughput_mean?.current,"MiB/s"))]))+'</details>':"";
  const detailHead='<section class="card" id="object"><div class="object-tools"><button data-close>关闭对象</button>'+
    (latest?'<button data-view="'+(snapshot()?"trend":"snapshot")+'">'+(snapshot()?"查看此对象的跨批趋势":"查看此对象的单批数值")+
    '</button>':"")+'</div><h2>'+escaped(parent.name)+'</h2>';
  if (snapshot()) {
    const ref=current.ref;
    if (!ref) return detailHead+'<p class="empty">所选批次未观测到此对象。</p></section>';
    return detailHead+'<p class="muted">'+escaped(parent.cluster)+'　'+escaped(parent.svm)+'</p>'+
      '<p>'+escaped(date(ref.window.start))+' 至 '+escaped(date(ref.window.end))+'（UTC+08:00）</p>'+
      '<p class="muted">'+escaped(model.batches[state.batch].file+' / '+ref.source.sheet+' / 第 '+ref.source.row+' 行')+'</p>'+
      (current.assessment?'<p>'+escaped(current.assessment)+'</p>':'')+
      (object.module==="network_ports"?'<p>端口用途 '+escaped(current.purpose || "未知")+'　物理 Role '+escaped(current.role || "未知")+'</p>':'')+
      textRow(["指标","本批值","有效分钟","缺测原因"],Object.entries(current.metrics).map(([key,metric])=>
        [escaped(metricLabel(object.module,key)),num(formats(metric.current,metric.unit)),num(current.minutes[key]??"—"),
          metric.current==null?escaped(metric.reasons.join("、")):"—"]))+linked+'</section>';
  }
  const indexes = graphIndexes();
  const metrics = [...new Set([...(object.module===state.page?[state.metric]:[]),...(chartMetrics[object.module]||[])])]
    .filter(key=>indexes.some(i=>object.points[i].metrics[key]?.current!=null));
  const firstChart=charts.length;
  charts.push(...metrics.map(key=>({objects:[object],key,indexes})));
  return detailHead+
    '<p class="muted">'+escaped(parent.cluster)+'　'+escaped(parent.svm)+'　空心点表示仅描述。缺测或不可比时不连线。</p>'+
    '<div class="charts">'+metrics.map((key,i)=>'<div class="card"><h3>'+escaped(metricLabel(object.module,key))+'</h3>'+
      '<canvas data-chart="'+(firstChart+i)+'" role="img" aria-label="'+escaped(metricLabel(object.module,key))+'采样趋势"></canvas>'+
      '<details><summary>数值与来源</summary>'+textRow(["请求开始","请求结束","有效分钟","值","上次有效值","差异","资格与原因","来源"],indexes.map(j=>{
        const p=object.points[j],m=p.metrics[key]||{},ref=p.ref;
        return [escaped(date(ref?.window.start)),escaped(date(ref?.window.end)),num(p.minutes[key]??"—"),num(formats(m.current,m.unit)),
          num(formats(m.previous,m.unit)),num(delta(m)),badge(m)+' '+escaped((m.reasons||[]).join("、")),
          escaped(ref?model.batches[j].file+' / '+ref.source.sheet+' / '+ref.source.row:batchLabel(j))];
      }))+'</details></div>').join("")+'</div>'+linked+'</section>';
}
function drawCharts(canvasToDraw) {
  if (typeof drawCustomerCharts==="function") {drawCustomerCharts(canvasToDraw);return;}
  const canvases=canvasToDraw?[canvasToDraw]:app.querySelectorAll("canvas");
  if (!canvases.length) return;
  function timeDomain(objects,indexes) {
    let start=Infinity,end=-Infinity;
    for (const object of objects) for (const index of indexes) {
      const time=Date.parse(object.points[index].ref?.window.start);
      if (Number.isFinite(time)) {start=Math.min(start,time);end=Math.max(end,time);}
    }
    return [start,end];
  }
  const pageDomain=chartDomain ||= timeDomain(model.objects,graphIndexes());
  for (const canvas of canvases) {
    const {objects,key,indexes,independent,globalAxis}=charts[Number(canvas.dataset.chart)];
    const series=objects.map(object=>indexes.map(index=>({metric:metricAt(object,key,index),
      time:Date.parse(object.points[index].ref?.window.start),valid:validPoint(object,key,index),index})));
    const usable=series.flat().filter(mark=>mark.valid);
    if (!usable.length) continue;
    const w=canvas.clientWidth,h=canvas.clientHeight,scale=window.devicePixelRatio||1;
    canvas.width=Math.round(w*scale);canvas.height=Math.round(h*scale);
    const ctx=canvas.getContext("2d");
    ctx.scale(scale,scale);ctx.font="11px Segoe UI";
    const unit=usable[0].metric.unit;
    const values=usable.map(mark=>mark.metric.current);
    const min=Math.min(0,...values);
    const peak=Math.max(key.startsWith("cpu_")&&unit==="ratio"?1:0,...values);
    const max=peak===min?1:peak;
    const [start,end]=globalAxis?pageDomain:timeDomain(objects,indexes);
    const ticks=[min,(min+max)/2,max];
    const left=Math.max(...ticks.map(value=>ctx.measureText(formats(value,unit)).width))+11;
    const right=w-18,top=13,bottom=h-27;
    const x=time=>end===start?(left+right)/2:left+(right-left)*(time-start)/(end-start);
    const y=value=>bottom-(bottom-top)*(value-min)/(max-min);
    ctx.textBaseline="middle";
    for (const tick of ticks) {
      const py=y(tick);
      ctx.fillStyle="#526477";ctx.fillText(formats(tick,unit),0,py);
      ctx.strokeStyle="#e1e9ed";ctx.beginPath();ctx.moveTo(left,py);ctx.lineTo(right,py);ctx.stroke();
    }
    const dateLabel = time => new Date(time+28800000).toISOString().slice(0,10);
    const labels = [...new Set(usable.map(mark=>dateLabel(mark.time)))].sort();
    const tickLabels = labels.length>3?[labels[0],labels[Math.floor(labels.length/2)],labels.at(-1)]:labels;
    ctx.textAlign="center";
    let lastLabelX=-Infinity;
    for (const label of tickLabels) {
      const first=usable.find(mark=>dateLabel(mark.time)===label);
      const px=Math.max(left,Math.min(w-28,x(first.time)));
      if(px-lastLabelX<42) continue;
      ctx.fillText(label.slice(5),px,bottom+15);
      lastLabelX=px;
    }
    let links=0;
    const highlighted=canvas.dataset.highlight==null ? -1 : Number(canvas.dataset.highlight);
    const order=series.map((_,index)=>index).filter(index=>index!==highlighted);
    if (highlighted!==-1) order.push(highlighted);
    for (const seriesIndex of order) {
      const marks=series[seriesIndex];
      let previous=null;
      for (const mark of marks) {
        if (!mark.valid) {previous=null;continue;}
        const px=x(mark.time),py=y(mark.metric.current);
        const descriptive=mark.metric.status==="descriptive_only";
        ctx.globalAlpha=highlighted!==-1 && seriesIndex!==highlighted ? .13 : 1;
        ctx.strokeStyle=ink[seriesIndex];ctx.lineWidth=seriesIndex===highlighted?3:2;
        if (!independent && previous && ["comparable","descriptive_only"].includes(mark.metric.status)) {
          ctx.setLineDash(descriptive?[5,4]:[]);
          ctx.beginPath();ctx.moveTo(previous[0],previous[1]);ctx.lineTo(px,py);ctx.stroke();ctx.setLineDash([]);
          links++;
        }
        ctx.beginPath();ctx.arc(px,py,4,0,Math.PI*2);
        ctx.fillStyle=descriptive?"#ffffff":ink[seriesIndex];ctx.fill();ctx.stroke();
        previous=[px,py];
      }
    }
    canvas.dataset.links=links;
    canvas.dataset.points=usable.length;
  }
}
function render() {
  if (typeof disposeCustomerCharts==="function") disposeCustomerCharts();
  charts=[];
  chartDomain=null;
  app.innerHTML='<header>'+(model.home?'<a class="home-link" href="'+escaped(model.home)+'">‹ 站点首页</a>':"")+
    '<p>NetApp ONTAP Performance Archive</p><h1>'+escaped(model.site)+' PA 性能趋势</h1>'+
    '<p>'+model.batches.length+' 个独立采样批次</p></header><main><nav aria-label="趋势专题">'+nav.map(key=>
      '<button data-page="'+key+'" aria-current="'+(key===state.page || key==="fg_groups"&&state.page.startsWith("fg_"))+'">'+
      (key==="fg_groups"?"FlexGroup":escaped(names[key]))+'</button>').join("")+'</nav>'+
    '<div class="filters batch-controls">'+siteSelect()+
    '<div class="mode-control" role="group" aria-label="报告视图">'+
    [["trend","跨批趋势"],["snapshot","单批数值"]].map(([value,label])=>
      '<button data-view="'+value+'" aria-pressed="'+(state.view===value)+'"'+(!latest && value==="trend"?' disabled title="已有一批采样，新增批次后可查看变化"':"")+'>'+label+'</button>').join("")+'</div>'+
    select(snapshot()?"查看批次":"查看截至批次","batch",model.batches.map((batch,i)=>[i,batchLabel(i)+'（'+batch.starts.join("、")+'）']))+
    (state.page!=="evidence" && !snapshot()?select("趋势图对象数","chartLimit",topOptions([5,10,20]))+
      select("趋势图范围","range",[["12","最近 12 批"],["all","全部批次"]]):"")+
    (state.page!=="evidence" && (snapshot() || state.page!=="dashboard")?select("榜单条数","limit",topOptions([5,10,20,50,100])):"")+'</div>'+
    (model.customerNavigation || model.siteLinks?.length>1?'<p class="compare-note muted">各站点按自身采样日期显示。横向对照时请结合读数与采样时间，CPU 比例图使用统一纵轴基准。</p>':"")+
    (!latest?'<p class="baseline-note">已有一批采样。新增独立批次后可查看跨批变化。</p>':"")+
    (state.page==="dashboard"?dashboard():state.page==="evidence"?evidence():modulePage())+
    (state.object==null?"":objectDetail(model.objects[state.object]))+'</main>';
  drawCharts();
}
app.addEventListener("click",event=>{
  const button=event.target.closest("button");
  if (!button) return;
  if (button.dataset.page) {
    state.page=button.dataset.page;state.metric=defaults[state.page]||"";state.cluster="";state.query="";state.object=null;state.tablePage=0;
    delete state.unavailableMetric;
  }
  const withinObject=button.closest("#object");
  if (button.dataset.view) {
    state.view=button.dataset.view;state.tablePage=0;
    state.preferredView=state.view;
    if (!withinObject) state.object=null;
  }
  if (button.dataset.turn) state.tablePage+=Number(button.dataset.turn);
  if (button.dataset.sourceBatch!=null) {state.batch=Number(button.dataset.sourceBatch);state.tablePage=0;}
  if (button.dataset.object!=null) state.object=Number(button.dataset.object);
  if (button.hasAttribute("data-close")) state.object=null;
  render();
  if (button.dataset.object!=null || button.dataset.view && withinObject) document.querySelector("#object").scrollIntoView({block:"start"});
  if (button.dataset.page || button.dataset.view && !withinObject) window.scrollTo(0,0);
});
app.addEventListener("change",event=>{
  if (event.target.matches("[data-switch-site]")) {
    const target=model.siteLinks?.find(item=>item.file===event.target.value);
    if (target && target.site!==model.site) {
      const hash="#"+siteViewHash();
      window.history.replaceState(null,"",hash);
      window.location.assign(target.file+hash);
    }
    return;
  }
  const {field}=event.target.dataset;
  if (!field) return;
  state[field]=["batch","limit","chartLimit"].includes(field)?Number(event.target.value):event.target.value;
  if (field==="metric") delete state.unavailableMetric;
  if (field==="batch" && state.cluster && !model.objects.some(o=>o.module===state.page &&
    point(o).ref && display(o).cluster===state.cluster)) state.cluster="";
  state.tablePage=0;
  render();
});
app.addEventListener("keydown",event=>{if(event.key==="Enter"&&event.target.dataset.field==="query"){event.target.blur();}});
function emphasizeSeries(event,enter) {
  const row=event.target.closest(".trend-legend [data-series]");
  if (!row || row.contains(event.relatedTarget)) return;
  const canvas=row.closest(".trend-card").querySelector("[data-chart]");
  if (!canvas) return;
  if (typeof customerSeriesName==="function") {
    const {objects}=charts[Number(canvas.dataset.chart)];
    echarts.getInstanceByDom(canvas)?.dispatchAction({type:enter?"highlight":"downplay",seriesName:customerSeriesName(objects,Number(row.dataset.series))});
    return;
  }
  if (enter) canvas.dataset.highlight=row.dataset.series;
  else delete canvas.dataset.highlight;
  drawCharts(canvas);
}
app.addEventListener("pointerover",event=>emphasizeSeries(event,true));
app.addEventListener("pointerout",event=>emphasizeSeries(event,false));
app.addEventListener("focusin",event=>emphasizeSeries(event,true));
app.addEventListener("focusout",event=>emphasizeSeries(event,false));
window.addEventListener("resize",()=>drawCharts());
render();
