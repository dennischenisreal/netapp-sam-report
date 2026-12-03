function customerSeriesName(objects,index) {
  const name=objects[index].name;
  if (!name) return "批次最高有效值";
  return objects.some((object,i)=>i!==index&&object.name===name)?name+" ["+(index+1)+"]":name;
}

function drawCustomerCharts(only) {
  const targets=only?[only]:app.querySelectorAll("[data-chart]");
  for (let target of targets) {
    const existing=echarts.getInstanceByDom(target);
    if (existing) {
      existing.resize();
      continue;
    }
    const {objects,key,indexes,independent}=charts[Number(target.dataset.chart)];
    const plot=document.createElement("div");
    plot.className="customer-chart";
    plot.dataset.chart=target.dataset.chart;
    plot.setAttribute("role","img");
    plot.setAttribute("aria-label",target.getAttribute("aria-label"));
    target.replaceWith(plot);
    target=plot;
    const series=[];
    const legends=[];
    let unit="",links=0,count=0;
    for (const [objectIndex,object] of objects.entries()) {
      const color=customerColors[objectIndex];
      const name=customerSeriesName(objects,objectIndex);
      legends.push(name);
      const markers=[],comparable=[],descriptive=[];
      let prior=null;
      for (const index of indexes) {
        if (!validPoint(object,key,index)) {prior=null;continue;}
        const row=object.points[index], metric=metricAt(object,key,index);
        const time=Date.parse(row.ref.window.start);
        const coordinates=[time,metric.current,row.ref.window.start,row.ref.window.end];
        unit=metric.unit;
        markers.push({value:coordinates.concat(metric.status)});
        count++;
        if (!independent && prior && ["comparable","descriptive_only"].includes(metric.status)) {
          const segments=metric.status==="descriptive_only"?descriptive:comparable;
          segments.push(prior,coordinates,[null,null]);
          links++;
        }
        prior=coordinates;
      }
      series.push({name,type:"line",lineStyle:{opacity:0},showAllSymbol:true,itemStyle:{color},data:markers});
      for (const [opacity,data] of [[1,comparable],[0.58,descriptive]]) {
        if (data.length) series.push({name,type:"line",data,showSymbol:false,connectNulls:false,silent:true,
          tooltip:{show:false},lineStyle:{color,opacity},itemStyle:{color}});
      }
    }
    target.dataset.points=count;
    target.dataset.links=links;
    if (!count) continue;
    const graph=echarts.init(target);
    const axisUnit = unit === "ratio" ? "%" : unit === "dimensionless" ? "" : unit;
    graph.setOption(customerChartOption({
      useUTC:true,
      legend:{data:legends},
      tooltip:{trigger:"item",confine:true,formatter:p=>escaped(p.seriesName)+"<br>"+
        escaped(formats(p.value[1],unit))+"<br>"+escaped(date(p.value[2]))+" 至 "+escaped(date(p.value[3]))+
        "<br>"+escaped(model.status[p.value[4]] || "")},
      xAxis:{type:"time",axisLabel:{formatter:value=>new Date(value+28800000).toISOString().slice(5,10)}},
      yAxis:{type:"value",name:axisUnit,min:value=>Math.min(0,value.min),
        ...(key.startsWith("cpu_")&&unit==="ratio"?{max:value=>Math.max(1,value.max)}:{}),
        axisLabel:{formatter:value=>unit==="ratio" ? Math.round(value*100) : value.toLocaleString("en-US",{maximumFractionDigits:2})}},
      series
    }));
  }
}

function disposeCustomerCharts() {
  for (const plot of app.querySelectorAll(".customer-chart")) echarts.getInstanceByDom(plot)?.dispose();
}
