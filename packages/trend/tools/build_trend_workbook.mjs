import fs from "node:fs/promises";
import path from "node:path";
import {createRequire} from "node:module";
import {pathToFileURL} from "node:url";

const [modelPath, target, review, runtime] = process.argv.slice(2);
const resolve = createRequire(path.join(path.resolve(runtime), "entry.cjs"));
const {Workbook, SpreadsheetFile} = await import(pathToFileURL(resolve.resolve("@oai/artifact-tool")).href);
const {site, tables, customer=false} = JSON.parse(await fs.readFile(modelPath, "utf8"));
const workbook = Workbook.create();
const font = customer ? "微软雅黑" : "Arial";
const dates = new Set(["最早开始", "最晚结束", "请求开始", "请求结束", "上次请求开始", "上次请求结束"]);
const widths = {"批次":14,"集群":22,"对象":36,"指标":29,"单位":13,"比较资格":15,
  "原因码":71,"相对差缺失原因":25,"端口用途":30,"物理 Role":18,"云命令":25,
  "对象 ID":61,"父大卷 ID":61,"来源 SHA-256":72,"实际采样日期":34,"PA 源文件":42,"专题":23,
  "本次来源":25,"上次来源":25,"来源登记 ID":25,"绝对差或百分点":18,"本批未观测对象":18};
const renders = [];
for (const [index, table] of tables.entries()) {
  const sheet = workbook.worksheets.add(table.name);
  sheet.showGridLines = false;
  const width = table.headers.length;
  const end = 6 + table.rows.length;
  const block = sheet.getRangeByIndexes(1, 1, end - 1, width);
  block.format.font = {name:font, size:10, color:"#233B50"};
  block.format.verticalAlignment = "center";
  block.format.rowHeight = 14;
  sheet.getRange("A:A").format.columnWidth = 2.625;
  sheet.getRange("B2").values = [[site + " PA 性能趋势"]];
  sheet.getRange("B2").format.font = {name:font,size:14,bold:true,color:"#233B50"};
  sheet.getRange("B2").format.rowHeight = 22;
  sheet.getRangeByIndexes(1,1,1,width).format.borders = {bottom:{style:"thin",color:"#A9C2D0"}};
  sheet.getRange("B3").values = [[table.name]];
  sheet.getRange("A5:B5").values = [["x",table.note]];
  sheet.getRange("A5").format.font = {name:font,size:10,color:"#899AA6"};
  sheet.getRange("B5").format.font = {name:font,size:10,italic:true,color:"#45677B"};
  const values = table.rows.map(row => row.map((value, column) => {
    if (value === null || value === undefined) return null;
    if (dates.has(table.headers[column])) return new Date(value.replace(/\+08:00$/, "Z"));
    return typeof value === "string" && /^[=+@]/.test(value) ? "'" + value : value;
  }));
  const header = sheet.getRangeByIndexes(5,1,1,width);
  header.values = [table.headers];
  header.format = {fill:customer?"#BDD7EE":"#F2F2F2",font:{name:font,size:10,bold:true,color:"#233B50"},
    horizontalAlignment:"center",verticalAlignment:"center",rowHeight:14};
  for (let start = 0; start < values.length; start += 1000) {
    const batch = values.slice(start,start+1000);
    sheet.getRangeByIndexes(6+start,1,batch.length,width).values = batch;
  }
  if (values.length) {
    const data = sheet.getRangeByIndexes(5,1,values.length+1,width);
    const nativeTable = sheet.tables.add(data.address.split("!").at(-1), true, "TrendTable" + index);
    nativeTable.showFilterButton = true;
    nativeTable.style = "TableStyleLight9";
  }
  for (const [column, heading] of table.headers.entries()) {
    sheet.getRangeByIndexes(1,1+column,end-1,1).format.columnWidth = dates.has(heading) ? 25 :
      widths[heading] || (customer && heading.length>8 ? Math.min(42,heading.length*1.85+4) : 15);
    if (!values.length) continue;
    const data = sheet.getRangeByIndexes(6,1+column,values.length,1);
    if (dates.has(heading)) data.setNumberFormat("yyyy-mm-dd hh:mm:ss");
    if (table.formats?.[heading]) data.setNumberFormat(table.formats[heading]);
    if (heading === "相对变化") data.setNumberFormat("0.00%");
    if (["当前值","上次有效值","绝对差或百分点","间隔天数","有效分钟"].includes(heading)) {
      data.setNumberFormat("#,##0.00##");
      data.format.horizontalAlignment = "right";
    }
  }
  if (index > 0) {
    sheet.freezePanes.freezeRows(6);
    sheet.freezePanes.freezeColumns(4);
  }
  renders.push({sheetName:table.name,range:index === 0 ? "A1:I19" : "A1:K15",scale:1,format:"png"});
}
workbook.recalculate();
const inspection = await workbook.inspect({kind:"region",sheetId:"总览",range:"B6:I10",maxChars:1600});
console.log(inspection.ndjson);
const file = await SpreadsheetFile.exportXlsx(workbook);
await file.save(target);
for (const [index, options] of renders.entries()) {
  const picture = await workbook.render(options);
  await fs.writeFile(path.join(review, "sheet-" + index + ".png"), new Uint8Array(await picture.arrayBuffer()));
}
