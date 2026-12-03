const customerColors = ["#5470c6","#91cc75","#fac858","#ee6666","#73c0de","#3ba272","#fc8452","#9a60b4",
  "#ea7ccc","#7794c1","#a3b65e","#ca7835","#bd6577","#447f93","#517d61","#997bcd","#cd8596","#615da5","#60a8b1","#75864c"];

document.querySelector("[data-customer-site]")?.addEventListener("change", event => {
  let hash = window.location.hash;
  if (typeof siteViewHash === "function") {
    hash = "#" + siteViewHash();
    window.history.replaceState(null, "", hash);
  }
  window.location.assign(event.target.value + hash);
});
window.addEventListener("pageshow", () => {
  const picker = document.querySelector("[data-customer-site]");
  if (picker) picker.selectedIndex = [...picker.options].findIndex(option => option.defaultSelected);
});

function customerChartOption(option) {
  const axis = option => ({
    ...option,
    axisLine: {show: true, lineStyle: {color: "#7d8999"}},
    axisLabel: {color: "#586579", fontSize: 11, hideOverlap: true, ...option.axisLabel},
    splitLine: {show: option.type === "value", lineStyle: {color: "#e0e7f0"}, ...option.splitLine},
    nameTextStyle: {color: "#586579", fontSize: 11}
  });
  const {legend, tooltip, grid, xAxis, yAxis, series, ...rest} = option;
  return {
    animation: false, color: customerColors,
    textStyle: {fontFamily: "Microsoft YaHei, Arial, sans-serif", color: "#586579"},
    ...rest,
    ...(legend ? {legend: {...legend, type: "scroll", bottom: 4, itemWidth: 16, itemHeight: 8,
      textStyle: {fontSize: 11, color: "#586579"}, pageIconColor: "#245596"}} : {}),
    tooltip: {backgroundColor: "#fff", borderColor: "#d6e2ef", textStyle: {color: "#19304d", fontSize: 12},
      ...tooltip, confine: true},
    ...(xAxis && yAxis ? {
      grid: {...grid, left: 12, right: 18, top: 30, bottom: 40, containLabel: true},
      xAxis: axis(xAxis), yAxis: axis(yAxis)
    } : {}),
    series: series.map(item => item.type !== "line" ? item : {
      ...item, smooth: false, connectNulls: false, symbol: "emptyCircle", symbolSize: 6,
      lineStyle: {width: 1.8, ...item.lineStyle}
    })
  };
}

function initCustomerLegacyChart(target) {
  const chart = echarts.init(target);
  return {setOption: option => chart.setOption(customerChartOption(option)), resize: () => chart.resize()};
}
