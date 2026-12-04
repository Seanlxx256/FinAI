import fs from "node:fs/promises";
import path from "node:path";
import { Workbook, SpreadsheetFile } from "@oai/artifact-tool";

const [source, destination, previewDir] = process.argv.slice(2);
if (!source || !destination) throw new Error("Expected a sealed report payload and output path");
const input = JSON.parse(await fs.readFile(source, "utf8"));
if (input.rows.length !== 46) throw new Error("The table requires 46 securities");

const workbook = Workbook.create();
const sheet = workbook.worksheets.add("46股派息核对");
sheet.showGridLines = false;
sheet.tabColor = "#213C57";
const strong = "#213C57";
const text = "#152C42";
const muted = "#475B70";
const metrics = "#EDF3F8";
const statuses = {
  needs_evidence: "待取证", human_review_required: "待人工复核",
  awaiting_event_signoff: "待独立签核", independent_review_recorded: "已记录人工复核",
};
const continuity = {
  ready: "有未查路径", waiting_sources: "等待可读来源", scope_review: "需判断覆盖",
};
const component = { regular: "常规", special: "特别", supplemental: "额外", unknown: "待确认" };
const columns = [
  ["股票代码", "ticker", 91], ["公告日 NY", "date", 104, "date"],
  ["每股金额", "amount", 100, "amount"], ["币种", "currency", 72],
  ["除息日", "ex_date", 99, "date"], ["登记日", "record_date", 103, "date"], ["支付日", "pay_date", 103, "date"],
  ["派息类别", "component", 104, component], ["案件状态", "case_state", 120, statuses],
  ["正式核验结果", "verdict", 126], ["参考对照", "comparison", 190],
  ["参考公告日 NY", "reference_date", 112, "date"], ["参考每股金额", "reference_amount", 108, "amount"],
  ["参考登记日", "reference_record", 112, "date"], ["参考支付日", "reference_pay", 112, "date"],
  ["API 调用", "calls", 90, "count"], ["输入 token", "input", 106, "count"],
  ["输出 token", "output", 106, "count"], ["估算 USD", "cost", 119, "money"],
  ["取证秒", "acquire_seconds", 95, "seconds"], ["正文处理秒", "read_seconds", 111, "seconds"],
  ["案件复核秒", "review_seconds", 111, "seconds"], ["逐股调研秒", null, 112, "seconds"],
  ["续查状态", "hunt_status", 129, continuity], ["取证动作", "actions", 90, "count"],
  ["可评估", "comparable", 89, "count"], ["三字段命中", "triad", 111, "count"],
  ["四字段命中", "complete", 111, "count"], ["未解决事项", "unresolved", 260],
  ["官方证据", "sources", 420], ["独立参考原文", "reference_sources", 420],
];
function col(n) {
  let label="";
  for (n+=1; n>0; n=Math.floor((n-1)/26)) label=String.fromCharCode(65+(n-1)%26)+label;
  return label;
}
function display(value,type) {
  if (type==="date" && typeof value==="string" && /^\d{4}-\d{2}-\d{2}$/.test(value)) {
    return new Date(value+"T00:00:00Z");
  }
  if (type && typeof type==="object" && typeof value==="string") {
    return value.split("\n").map(x=>type[x]??x).join("\n");
  }
  if (typeof value==="string" && value.startsWith("=")) return "'"+value;
  return value??null;
}

const header=12;
const first=header+1;
const last=first+input.rows.length-1;
const lastCol=col(columns.length-1);
const body=sheet.getRange(`A2:${lastCol}${last}`);
body.format.font={name:"Arial",size:10,color:text};
body.format.verticalAlignment="center";
sheet.getRange("A2").values=[["JGLO 46 股最新派息核对"]];
sheet.getRange("A2").format.font={name:"Arial",size:16,bold:true,color:strong};
sheet.getRange("A2:L2").format.rowHeight=25;
sheet.getRange("A2:L2").format.borders={bottom:{style:"thin",color:"#99AFC3"}};
const model=input.model??"无外部模型（离线对照）";
sheet.getRange("A3").values=[[`${input.window[0]} 至 ${input.window[1]}（纽约时间） · ${model}`]];
sheet.getRange("A3").format.font={name:"Arial",size:10,italic:true,color:muted};
sheet.getRange("A8").values=[["三字段为金额、登记日、支付日。四字段另含明确币种。总体准确率暂无独立全量真值。"]];
sheet.getRange("A9").values=[["单股耗时合计包含取证、正文处理与案件复核。全批墙钟还包括批次调度及封存。"]];
sheet.getRange("A10").values=[["发现晚于参考的事件单独待复核。缺证和待人工由案件列显示，正式核验状态由项目裁决提供。"]];
const probe=input.probe??{calls:0};
if (probe.calls) {
  const usage=probe.tokens==null?"token 无完整回执":`${probe.tokens} token`;
  const cost=probe.cost==null?"费用未知":`估算 ${probe.cost.toFixed(6)} USD`;
  sheet.getRange("A11").values=[[`另有 ${probe.calls} 次启动探针，${usage}，${cost}。逐股调研不含启动探针。`]];
}
sheet.getRange("A8:L11").format.font={name:"Arial",size:10,italic:true,color:muted};
sheet.getRange("A8:L11").format.rowHeight=16;

const total=(letter)=>`=SUM(${letter}${first}:${letter}${last})`;
const countVerdict=(status)=>`=COUNTIFS(J${first}:J${last},"${status}")`;
const summary = [
  ["A4","票池",`=COUNTA(A${first}:A${last})`],
  ["B4","有参考事件",input.reference_tickers],
  ["C4","可对照股票",total("Z")],
  ["D4","三字段命中",total("AA")],
  ["E4","四字段命中",total("AB")],
  ["F4","三字段命中率",`=IF(C5=0,"",D5/C5)`,"0.0%"],
  ["G4","VERIFIED",countVerdict("VERIFIED")],
  ["H4","BLOCKED",countVerdict("BLOCKED")],
  ["I4","INDICATIVE",countVerdict("INDICATIVE")],
  ["J4","全批实耗秒",input.wall_seconds,"0.00"],
  ["K4","API 调用",total("P")],
  ["L4","估算费用 USD",input.unknown_usage ? "见逐股已知费用" : total("S"),"0.000000"],
  ["M4","输入 token",total("Q"),"#,##0"],
  ["N4","输出 token",total("R"),"#,##0"],
];
for (const [address,label,value,format] of summary) {
  const valueAddress=address.replace(/4$/,"5");
  sheet.getRange(address).values=[[label]];
  const cell=sheet.getRange(valueAddress);
  if (typeof value==="string" && value.startsWith("=")) cell.formulas=[[value]];
  else cell.values=[[value]];
  if (format) cell.setNumberFormat(format);
}
sheet.getRange("A4:N5").format.fill=metrics;
sheet.getRange("A5:N5").format.font={name:"Arial",size:10,bold:true,color:strong};
sheet.getRange("A4:N5").format.rowHeight=20;
sheet.getRange("A4:N5").format.horizontalAlignment="center";

const matrix=input.rows.map(row=>columns.map(([,key,,kind])=>key?display(row[key],kind):null));
sheet.getRange(`A${header}:${lastCol}${header}`).values=[columns.map(([label])=>label)];
sheet.getRange(`A${first}:${lastCol}${last}`).values=matrix;
for (let row=first;row<=last;row++) {
  sheet.getRange(`W${row}`).formulas=[[`=IF(COUNT(T${row}:V${row})<3,"",SUM(T${row}:V${row}))`]];
}
const table=sheet.tables.add(`A${header}:${lastCol}${last}`,true,"DividendResearch46");
table.style="TableStyleMedium2";
table.showFilterButton=true;
const head=sheet.getRange(`A${header}:${lastCol}${header}`);
head.format.fill=strong;
head.format.font={name:"Arial",size:10,bold:true,color:"#FFFFFF"};
head.format.horizontalAlignment="center";
head.format.rowHeight=24;
sheet.getRange(`A${first}:${lastCol}${last}`).format.rowHeight=20;
columns.forEach(([, ,width,kind],i)=>{
  const letter=col(i);
  const column=sheet.getRange(`${letter}${header}:${letter}${last}`);
  column.format.columnWidthPx=width;
  const format={date:"yyyy-mm-dd",amount:"0.0000",count:"#,##0",seconds:"0.00",money:"0.000000"}[kind];
  if (format) sheet.getRange(`${letter}${first}:${letter}${last}`).setNumberFormat(format);
});
sheet.freezePanes.freezeRows(header);
sheet.freezePanes.freezeColumns(1);

workbook.recalculate();
const checks=await workbook.inspect({kind:"region",sheetId:sheet.name,range:"A4:N5",maxChars:3500});
console.log(checks.ndjson);
if (sheet.getRange("A5").values[0][0]!==46) throw new Error("Workbook universe formula failed");
const errors = await workbook.inspect({
  kind:"match", searchTerm:"#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A|#NUM!|#NULL!|#SPILL!|#CALC!",
  options:{useRegex:true,maxResults:20}, summary:"Formula error scan",
});
if (/"type":"match"/.test(errors.ndjson)) throw new Error(errors.ndjson);
if (previewDir) {
  await fs.mkdir(previewDir,{recursive:true});
  for (const [name,range] of [["overview","A2:N20"],["audit-columns","P12:AB22"]]) {
    const image=await workbook.render({sheetName:sheet.name,range,scale:1,format:"png"});
    await fs.writeFile(path.join(previewDir,name+".png"),new Uint8Array(await image.arrayBuffer()));
  }
}
await fs.mkdir(path.dirname(destination),{recursive:true});
const output=await SpreadsheetFile.exportXlsx(workbook);
await output.save(destination);
