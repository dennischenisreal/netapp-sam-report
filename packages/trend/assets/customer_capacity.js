const capacityData = JSON.parse(document.querySelector("#capacity-data").textContent);
const volumePlot = document.querySelector("#capacity-volume");
const capacityCluster = document.querySelector("#capacity-cluster");
const capacityMetric = document.querySelector("#capacity-metric");
const capacityLimit = document.querySelector("#capacity-limit");
const capacityNumber = new Intl.NumberFormat("zh-CN", {maximumFractionDigits: 2, minimumFractionDigits: 2});
const capacityValue = value => value == null ? "—" : capacityNumber.format(value);

function plotCapacity(target, series, unit, names = {}) {
  const chart = echarts.getInstanceByDom(target) || echarts.init(target);
  chart.setOption(customerChartOption({
    legend: {formatter: name => names[name] || name},
    tooltip: {trigger: "axis", valueFormatter: value => value == null ? "—" : capacityValue(value) + " " + unit},
    xAxis: {type: "category", boundaryGap: false, data: capacityData.periods},
    yAxis: {type: "value", name: unit},
    series: series.map(item => ({...item, type: "line"}))
  }), {notMerge: true});
}

const capacityObserver = new IntersectionObserver(entries => {
  for (const entry of entries) {
    if (!entry.isIntersecting) continue;
    capacityObserver.unobserve(entry.target);
    const {cluster, nodes} = entry.target.dataset;
    const item = capacityData.clusterSeries[Number(cluster ?? nodes)];
    plotCapacity(entry.target, nodes != null ? item.nodes :
      [{name: "总容量", data: item.total}, {name: "已用容量", data: item.used}], "TB");
  }
}, {rootMargin: "240px"});
document.querySelectorAll("[data-cluster], [data-nodes]").forEach(target => capacityObserver.observe(target));

function renderCapacityVolumes() {
  const metric = capacityMetric.value;
  const ranking = row => metric === "inode" ? row.inode.at(-1) : row[metric];
  const rows = capacityData.objects.filter(row => (!capacityCluster.value || row.cluster === capacityCluster.value) &&
    ranking(row) != null && (metric !== "delta" || ranking(row) > 0))
    .sort((a, b) => ranking(b) - ranking(a)).slice(0, Number(capacityLimit.value));
  const body = document.querySelector("#capacity-volume-table tbody");
  body.replaceChildren();
  for (const row of rows) {
    const tr = body.insertRow();
    const identity = tr.insertCell();
    identity.textContent = row.name;
    const sub = document.createElement("small");
    sub.textContent = row.svm + " / " + row.cluster;
    identity.append(sub);
    for (const value of [capacityValue(row.total), capacityValue(row.used),
      row.usage == null ? "—" : (row.usage * 100).toFixed(1) + "%",
      (row.delta > 0 ? "+" : "") + capacityValue(row.delta), capacityValue(row.inode.at(-1))]) {
      tr.insertCell().textContent = value;
    }
  }
  document.querySelector("#capacity-volume-table").hidden = !rows.length;
  document.querySelector("#capacity-volume-empty").hidden = !!rows.length;
  volumePlot.hidden = !rows.length;
  if (!rows.length) return;
  plotCapacity(volumePlot, rows.map(row => ({
    name: row.name + " / " + row.svm + " / " + row.cluster,
    data: metric === "inode" ? row.inode : row.values
  })), metric === "inode" ? "亿" : "TB");
  echarts.getInstanceByDom(volumePlot).resize();
}

for (const field of [capacityCluster, capacityMetric, capacityLimit]) {
  field.addEventListener("change", renderCapacityVolumes);
}
window.addEventListener("resize", () => {
  document.querySelectorAll(".customer-chart").forEach(target => {
    if (target.offsetWidth) echarts.getInstanceByDom(target)?.resize();
  });
});
renderCapacityVolumes();
