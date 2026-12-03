import fs from 'node:fs/promises';
import path from 'node:path';
import { Workbook,SpreadsheetFile } from '@oai/artifact-tool';
const base=process.cwd(),pack=path.join(base,'reports/jglo-us-46/latest-2026-12-03');
const {summary:s,stocks}=JSON.parse(await fs.readFile(path.join(pack,'results.json'),'utf8'));
const wb=Workbook.create(),sh=wb.worksheets.add('逐股验收');
sh.showGridLines=false;
const g=a=>sh.getRange(a),set=(a,v)=>g(a).values=[[v]],form=(a,v)=>g(a).formulas=[[v]], merge=(a,b,v)=>{g(a+':'+b).merge();set(a,v);};
const last=10+stocks.length,all='A1:Q'+last;
g(all).format.font={name:'Arial',size:10,color:'#18324C'};g(all).format.verticalAlignment='center';
[74,175,100,173,360,146,94,108,171,142,182,86,94,94,110,100,128].forEach((w,i)=>sh.getRangeByIndexes(0,i,last,1).format.columnWidthPx=w);
merge('A1','G1','美国公司行动   /   46 只股票的历史研究与系统验收');g('A1:Q1').format.fill='#18354A';g('A1').format.font={name:'Arial',size:19,color:'#FFFFFF',bold:true};g('A1:Q1').format.rowHeight=34;
merge('A2','G2','2026 年 12 月 3 日，美东凌晨截面。每行是一只股票，同日披露的多项行动并列。' +s.older_than_2026+ ' 只仅找到 2026 年以前的记录。');
merge('A3','G3','本周库内有 3 项新披露。今天尚无新 CA 入库。另有 3 项治理日程，未计入 CA。');
merge('A4','G4','90 天自动发现使用 SEC 已存原件和官网轮询。33 条本轮汇集的已知派息中，4 条匹配金额及支付日，其中 3 条也匹配登记日。');
merge('A5','G5','供应商裁决对应列 H 的派息记录。列 I 说明它与列 C–E 的最近公告能否对应。研究记录仍需独立签核。');
merge('A6','G6','独立发现 '+s.discovery.wall_seconds.toFixed(2)+' 秒，取证三轮累计 '+s.all_capture_seconds.toFixed(2)+' 秒，38 条 claim 重跑 '+s.rule_wall_s.toFixed(2)+' 秒。首次完整报告约 23 分钟。');
merge('H2','Q2','项目 API 账本只计项目发出的请求。Codex 会话和网页检索消耗未计量。真实 API 链路'+(s.real_api_calls?'已有调用，请查账本及裁决。':'待验收。'));
merge('H3','Q3','采集器访问 '+s.capture_urls+' 个官方网址，'+s.http_ok+' 个返回成功，'+s.parse_ok+' 个解析器判为可读。官网轮询有 38 家入口不可用，13 家 SEC 目录触及本轮选档上限。');
merge('H4','Q4','准确率未估计。官方参考集没有独立签核，也没有覆盖所有可能事件。验证通过的条数不能当作准确率。');
merge('H5','Q5','无派息 claim 表示没有可交给现有派息核验器的供应商记录。非派息行动保留为研究记录。');
merge('H6','Q6','列 P 是该 claim 的规则处理时间，单位秒。官方来源可点击。日期角色保留在条款和查询库中。');
g('A2:Q6').format.rowHeight=18;g('A2:Q6').format.fill='#EDF4F5';
const labs=['票池','库内 CA 记录','最新披露行数','正式验证 VERIFIED','暂定 INDICATIVE','拦截 BLOCKED','待证据','待人工','无派息 claim','自动候选文档','端到端准确率','API 次数','输入 token','输出 token','预估 USD','规则秒','截至市场日'];
g('A7:Q7').values=[labs];g('A7:Q7').format.font={name:'Arial',size:10,bold:true,color:'#39616D'};g('A7:Q7').format.rowHeight=24;
form('A8','=COUNTA(A11:A'+last+')');set('B8',s.history);set('C8',s.latest_records);
for(let [col,status] of Object.entries({D:'VERIFIED',E:'INDICATIVE',F:'BLOCKED',G:'PENDING_EVIDENCE',H:'REVIEW_REQUIRED',I:'无派息 claim'}))form(col+'8','=COUNTIF(J11:J'+last+',"'+status+'")');
form('J8','=SUM(G11:G'+last+')');set('K8','未独立评估');for (const c of ['L','M','N','O']){if(s.estimated_or_unknown_usage&&c!=='L')set(c+'8',null);else form(c+'8','=SUM('+c+'11:'+c+last+')');}
set('P8',s.rule_wall_s);set('Q8',new Date('2026-12-03T00:00:00Z'));g('Q8').setNumberFormat('yyyy-mm-dd');g('A8:Q8').format.rowHeight=26;g('A8:Q8').format.font={name:'Arial',size:13,bold:true,color:'#173A54'};
g('A10:Q10').values=[['代码','发行人','最近披露日','最近行动类别','官方披露条款','自动发现对应情况','候选数','供应商支付日','是否对应最近派息','供应商派息裁决','原因或材料缺口','API 次数','输入 token','输出 token','预估 USD','规则秒','官方依据']];
const serial=d=>d?new Date(d+'T00:00:00Z'):null;
const order=[...stocks].sort((a,b)=>(b.disclosed||'').localeCompare(a.disclosed||'')||a.ticker.localeCompare(b.ticker));
for(const [i,r] of order.entries()){
 const n=i+11;g('A'+n+':Q'+n).values=[[r.ticker,r.issuer,serial(r.disclosed),r.types,r.terms,r.independent,r.proposals,serial(r.vendor_pay),r.relationship,r.verdict,
 [r.qualification.startsWith('仅找到')?r.qualification:'',r.reason].filter(Boolean).join('\n'),r.api_calls,r.input_tokens,r.output_tokens,r.estimated_usd===null?null:Number(r.estimated_usd),r.claim_elapsed_s,r.urls[0]||'']];
 if(r.urls.length>1)throw Error('Same-day records have different sources; add one link column per source.');
 if(r.urls[0])form('Q'+n,'=HYPERLINK("'+r.urls[0].replaceAll('"','""')+'","公司或 SEC 原文")');
 g('A'+n+':Q'+n).format.rowHeight=r.types.includes('、')?66:54;
}
const tab=sh.tables.add('A10:Q'+last,true,'LatestCA');tab.style='TableStyleLight9';tab.showFilterButton=true;
g('A10:Q10').format={fill:'#245265',font:{name:'Arial',size:10,bold:true,color:'#FFFFFF'},verticalAlignment:'center'};g('A10:Q10').format.rowHeight=28;
for(const c of ['B','D','E','F','I','J','K'])g(c+'11:'+c+last).format.wrapText=true;
for(const c of ['C','H'])g(c+'11:'+c+last).setNumberFormat('yyyy-mm-dd');
g('O8').setNumberFormat('$0.00000000');g('O11:O'+last).setNumberFormat('$0.00000000');g('P8').setNumberFormat('0.00');g('P11:P'+last).setNumberFormat('0.00');
g('Q11:Q'+last).format.font={name:'Arial',size:10,color:'#176C83'};sh.freezePanes.freezeRows(10);
wb.recalculate();
const totals=g('A8:Q8').values[0];if(totals[0]!==46||totals[9]!==s.discovery.candidates||totals[11]!==s.real_api_calls||totals.slice(3,9).reduce((a,b)=>a+b,0)!==46)throw Error('Summary totals failed');
console.log((await wb.inspect({kind:'table',range:'逐股验收!A7:Q8',include:'values,formulas',tableMaxRows:2,tableMaxCols:17})).ndjson.slice(0,280));
const err=await wb.inspect({kind:'match',searchTerm:'#REF!|#DIV/0!|#VALUE!|#NAME\\?|#NUM!|#SPILL!',options:{useRegex:true,maxResults:10}});console.log(err.ndjson.slice(0,300));
const dir=path.join(base,'outputs/jglo-latest-20261203');await fs.mkdir(dir,{recursive:true});
const img=await wb.render({sheetName:'逐股验收',range:'A7:K15',scale:.86,format:'png'});await fs.writeFile(path.join(process.env.TMPDIR||'/tmp','ca-history-qa.png'),new Uint8Array(await img.arrayBuffer()));
await (await SpreadsheetFile.exportXlsx(wb)).save(path.join(dir,'CA-history-46.xlsx'));

const auditDir=path.join(base,'runs/model-local/jglo-latest-enriched/workbook-qa');
await fs.mkdir(auditDir,{recursive:true});
try{await fs.rename(path.join(dir,'CA-history-46.xlsx.inspect.ndjson'),path.join(auditDir,'inspection.ndjson'));}catch(e){if(e.code!=='ENOENT')throw e;}
