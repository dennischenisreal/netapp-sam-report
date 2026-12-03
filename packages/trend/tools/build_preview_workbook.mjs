import fs from "node:fs/promises";
import path from "node:path";
import {createRequire} from "node:module";
import {pathToFileURL} from "node:url";

const [modelPath, siteSlug, outputDir, runtimeDir] = process.argv.slice(2);
const runtimeRequire = createRequire(path.join(path.resolve(runtimeDir), "entry.cjs"));
const {Workbook, SpreadsheetFile} = await import(pathToFileURL(runtimeRequire.resolve("@oai/artifact-tool")).href);
const payload = JSON.parse(await fs.readFile(modelPath, "utf8"));
const site = payload.sites.find(item => item.slug === siteSlug);
if (!site) throw new Error("Unknown site slug");
const workbook = Workbook.create();
const fontFamily = "Arial";
const renderDir = path.join(outputDir, "qa", siteSlug);
await fs.mkdir(renderDir, {recursive:true});
const verification = [];
const missing = "n.a.";
const decimalFormat = '[>=0.001]#,##0.000;[<=-0.001]-#,##0.000;0.00E+00';

function columnName(index) {
  let remaining = index + 1;
  let name = "";
  while (remaining > 0) {
    remaining--;
    name = String.fromCharCode(65 + remaining % 26) + name;
    remaining = Math.floor(remaining / 26);
  }
  return name;
}

function cellValue(value, header) {
  if (typeof value !== "string") return value;
  if (/日期|开始|结束|时点/.test(header) && /^\d{4}-\d\d-\d\d[T ]\d\d:\d\d/.test(value)) {
    return new Date(value.replace(" ", "T").replace(/\+08:00$/, "") + "Z");
  }
  return /^[=+@]/.test(value) ? "'" + value : value;
}

for (const [tableIndex, table] of site.tables.entries()) {
  const sheet = workbook.worksheets.add(table.name);
  sheet.showGridLines = false;
  if (tableIndex === 0) sheet.tabColor = "#162D4E";
  if (tableIndex === 8) sheet.tabColor = "#8A99AC";
  const lastColumn = columnName(table.headers.length - 1);
  const lastRow = table.rows.length + 6;
  const all = sheet.getRange(`A1:${lastColumn}${Math.max(lastRow, 12)}`);
  all.format.font = {name:fontFamily, size:10, color:"#263B56"};
  all.format.rowHeight = 24;
  all.format.verticalAlignment = "center";
  all.format.columnWidth = 19;
  sheet.getRange("A2").values = [[`${site.site} · ${table.name}`]];
  sheet.getRange("A2").format.font = {name:fontFamily,size:15,bold:true,color:"#162D4E"};
  sheet.getRange(`A3:${tableIndex === 0 ? "K" : tableIndex === 8 ? "C" : "L"}3`).format.borders =
    {bottom:{style:"thin",color:"#AABBD2"}};
  sheet.getRange("A4").values = [[payload.period + " 首月采样基线；无环比。n.a.不是0。日期按源UTC+08:00钟面显示。"]];
  sheet.getRange("A4").format.font = {name:fontFamily,size:10,color:"#617189"};
  sheet.getRange("A5").values = [[table.note]];
  sheet.getRange("A5").format.font = {name:fontFamily,size:10,color:"#617189"};
  const matrix = [table.headers, ...table.rows.map(row => row.map((value, index) => cellValue(value, table.headers[index])))];
  sheet.getRange(`A6:${lastColumn}${lastRow}`).values = matrix;
  const header = sheet.getRange(`A6:${lastColumn}6`);
  header.format = {fill:"#203D65",font:{name:fontFamily,size:10,bold:true,color:"#FFFFFF"},
    horizontalAlignment:"center",verticalAlignment:"center",wrapText:true,rowHeight:48};
  if (table.rows.length) {
    const nativeTable = sheet.tables.add(`A6:${lastColumn}${lastRow}`, true, `PreviewTable${tableIndex}`);
    nativeTable.showFilterButton = true;
    nativeTable.style = "TableStyleMedium2";
  }
  sheet.getRange(`A7:${lastColumn}${lastRow}`).format.rowHeight = tableIndex === 8 ? 42 : 28;
  sheet.getRange(`A1:A${lastRow}`).format.columnWidth = tableIndex === 0 ? 31 : tableIndex === 8 ? 25 : 24;
  if (tableIndex > 0 && tableIndex < 8) {
    sheet.getRange(`B1:B${lastRow}`).format.columnWidth = 49;
    sheet.getRange(`B7:B${lastRow}`).format.wrapText = true;
    sheet.getRange(`C1:C${lastRow}`).format.columnWidth = 29;
    sheet.getRange(`C7:C${lastRow}`).format.wrapText = true;
    sheet.getRange(`D1:D${lastRow}`).format.columnWidth = 17;
    for (const [indexText, unit] of Object.entries(table.units)) {
      const column = columnName(Number(indexText));
      const range = sheet.getRange(`${column}7:${column}${lastRow}`);
      range.setNumberFormat(unit === "ratio" ? "0.00%" : ["count","ops/s"].includes(unit) ? "#,##0" :
        unit === "MiB/s" ? '#,##0.00" MiB/s"' : ["ms","raw_MiB/s"].includes(unit) ? "#,##0.00" : decimalFormat);
      for (const [rowIndex, displayUnit] of (table.throughput_units?.[indexText] || []).entries()) {
        if (displayUnit === "GiB/s") sheet.getRange(`${column}${rowIndex+7}`).setNumberFormat('#,##0.00" GiB/s"');
      }
      range.format.horizontalAlignment = "right";
      sheet.getRange(`${column}1:${column}${lastRow}`).format.columnWidth = 21;
    }
    for (const [index, title] of table.headers.entries()) {
      const column = columnName(index);
      if (/日期|开始|结束|时点/.test(title)) {
        sheet.getRange(`${column}7:${column}${lastRow}`).setNumberFormat("yyyy-mm-dd hh:mm:ss");
        sheet.getRange(`${column}1:${column}${lastRow}`).format.columnWidth = 27;
      }
      if (/缺测原因|JSON|来源SHA|对象ID|父大卷ID|承载节点ID|说明|备注|用途来源/.test(title)) {
        sheet.getRange(`${column}1:${column}${lastRow}`).format.columnWidth = 55;
      }
      if (/覆盖/.test(title)) sheet.getRange(`${column}7:${column}${lastRow}`).setNumberFormat("0.00%");
    }
    sheet.freezePanes.freezeRows(6);
    sheet.freezePanes.freezeColumns(2);
  } else if (tableIndex === 8) {
    sheet.getRange(`B1:B${lastRow}`).format.columnWidth = 42;
    sheet.getRange(`C1:C${lastRow}`).format.columnWidth = 125;
    sheet.getRange(`C7:C${lastRow}`).format.wrapText = true;
    sheet.freezePanes.freezeRows(6);
  } else {
    sheet.getRange(`B1:B${lastRow}`).format.columnWidth = 30;
    sheet.getRange(`B10:B${lastRow}`).setNumberFormat("#,##0");
    const nodes = site.records.filter(record => record.object_type === "nodes" && record.metrics.cpu_mean.value !== null)
      .sort((first,second) => second.metrics.cpu_mean.value - first.metrics.cpu_mean.value).slice(0,5);
    const helpers = [["编号","节点","平均CPU"], ...nodes.map((record,index) => ["N" + String(index+1).padStart(2,"0"),record.name,record.metrics.cpu_mean.value])];
    sheet.getRange(`A26:C${26+nodes.length}`).values = helpers;
    sheet.getRange(`A26:C${26+nodes.length}`).format.columnWidth = 31;
    sheet.getRange("A26:C26").format = {fill:"#E8EEF7",font:{name:fontFamily,size:10,bold:true,color:"#263B56"}};
    sheet.getRange(`B27:B${26+nodes.length}`).format.wrapText = true;
    sheet.getRange(`A27:C${26+nodes.length}`).format.rowHeight = 32;
    sheet.getRange(`C27:C${26+nodes.length}`).setNumberFormat("0.00%");
    if (nodes.length) {
      const chart = sheet.charts.add("bar", [sheet.getRange(`A26:A${26+nodes.length}`),sheet.getRange(`C26:C${26+nodes.length}`)]);
      chart.title = "节点平均CPU TOP5（各自采样窗）";
      chart.titleTextStyle.typeface = fontFamily;
      chart.titleTextStyle.fontSize = 14;
      chart.hasLegend = false;
      chart.series.items[0].fill = "#4E72D1";
      chart.xAxis = {axisType:"textAxis",textStyle:{typeface:fontFamily,fontSize:11}};
      chart.yAxis = {numberFormatCode:"0%",numberFormatSourceLinked:false,textStyle:{typeface:fontFamily,fontSize:11}};
      chart.setPosition("E6","K22");
    }
    sheet.getRange("A34").values = [["阅读说明"]];
    sheet.getRange("A34").format.font = {name:fontFamily,size:10,bold:true,color:"#263B56"};
    sheet.getRange("A35").values = [["单期只看分布，不画月趋势；云端延迟待同窗校准。"]];
    sheet.getRange("A36").values = [["PUT为下沉相关云端写入，不能证明冷数据下沉。"]];
    sheet.getRange("A37").values = [["逻辑卷、FG成员、节点属于不同层级，不相加。"]];
    sheet.getRange("A38").values = [["明细保留全量；长身份与逐指标JSON可在编辑栏查看。"]];
  }
  verification.push({sheet:table.name,rows:table.rows.length,columns:table.headers.length});
}

workbook.recalculate();
const inspected = await workbook.inspect({kind:"table", range:"性能总览!A6:B21",include:"values,formulas",tableMaxRows:16,tableMaxCols:2,maxChars:2500});
const errors = await workbook.inspect({kind:"match",searchTerm:"#REF!|#DIV/0!|#VALUE!|#NAME\\?|#NUM!|#NULL!|#SPILL!|#CALC!",
  options:{useRegex:true,maxResults:20},maxChars:2500,summary:"unexpected formula errors"});
for (const [index, table] of site.tables.entries()) {
  const range = index === 0 ? "A1:K38" : index === 8 ? "A1:C14" : "A1:J12";
  const image = await workbook.render({sheetName:table.name,range,scale:1,format:"png"});
  await fs.writeFile(path.join(renderDir, `sheet-${index+1}.png`),new Uint8Array(await image.arrayBuffer()));
}
const exported = await SpreadsheetFile.exportXlsx(workbook);
await exported.save(path.join(outputDir,site.slug+".xlsx"));
await fs.writeFile(path.join(renderDir,"artifact-checks.json"), JSON.stringify({
  sheets:verification,inspection:inspected.ndjson,formula_errors:errors.ndjson,missing_marker:missing
},null,2));
console.log(JSON.stringify({site:site.site,slug:site.slug,sheets:verification.length,status:"exported_and_rendered"}));
