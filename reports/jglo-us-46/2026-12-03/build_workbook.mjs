import fs from 'node:fs/promises';
import path from 'node:path';
import {Workbook, SpreadsheetFile} from '@oai/artifact-tool';
const base=process.cwd(), source=path.join(base,'reports/jglo-us-46/2026-12-03/run.json');
const {summary:s,securities:stocks}=JSON.parse(await fs.readFile(source,'utf8'));
const dir=path.join(base,'outputs/jglo-46-20261203');
await fs.mkdir(dir,{recursive:true});
const wb=Workbook.create(),sh=wb.worksheets.add('美股监控');
sh.showGridLines=false;
const get=x=>sh.getRange(x), value=(a,v)=>get(a).values=[[v]], formula=(a,v)=>get(a).formulas=[[v]];
const head=['股票','发行人','今日新公告','今日已排期事项','正式核验状态','SEC 新申报数','官网规则读取','排除候选数','派息历史行数','日期复算','输入 token','输出 token','估费 USD','分项用时 秒','SEC CIK','官方依据或目录','发行人来源','供应商派息表'];
const rows=stocks.sort((a,b)=> {
 const order=['TSLA','MS','BURL'];return (order.includes(a.ticker)?order.indexOf(a.ticker):3)-(order.includes(b.ticker)?order.indexOf(b.ticker):3)||a.ticker.localeCompare(b.ticker);
});
const header=10,first=header+1,last=header+rows.length;
get('A1:R56').format.font={name:'Arial',size:10,color:'#243348'};
get('A1:R56').format.verticalAlignment='center';
const widths=[85,240,125,315,150,120,135,108,125,105,100,100,106,120,110,200,190,170];
widths.forEach((v,i)=>sh.getRangeByIndexes(0,i,56,1).format.columnWidthPx=v);
get('A1:R1').format.rowHeight=7;
value('A2','美国公司行动监控   /   2026.12.03');
get('A2').format.font={name:'Arial',size:16,bold:true,color:'#152A48'};get('A2:R2').format.rowHeight=26;
value('A3','固定票池取自 JGLO 7 月 31 日持仓。美东凌晨截面，最后一次机器取证 00:52:54。各来源实际扫描时间不同。');
get('A3:R3').format.rowHeight=21;
const labels=['票池','今日新公告（找到）','今日派息日期命中','治理日程（按公司）','正式核验','SEC 目录','官网规则读取','排除候选','派息历史行','日期复算一致','输入 token','输出 token','估费 USD','机器墙钟 秒','端到端准确率'];
labels.push('调研至首次验表 秒');get('A4:P4').values=[labels];
get('A4:P4').format={fill:'#EDF2F5',font:{name:'Arial',size:10,color:'#334A64',bold:true},verticalAlignment:'center'};get('A4:P4').format.rowHeight=22;
formula('A5','=COUNTA(A11:A56)');value('B5',s.cash_dividend_claims);value('C5',0);value('D5',s.governance_issuer_schedules);value('E5','V 0  /  I 0  /  B 0');value('F5',s.sec_indices);
formula('G5','=COUNTIF(G11:G56,"已读取")');formula('H5','=SUM(H11:H56)');formula('I5','=SUM(I11:I56)');formula('J5','=COUNTIF(J11:J56,"一致")');
for (const k of ['K','L','M'])formula(k+'5','=SUM('+k+'11:'+k+'56)');
value('N5',s.elapsed_seconds);value('O5','不可估计');value('P5',s.research_to_first_checked_report_seconds);
get('A5:P5').format.font={name:'Arial',size:13,bold:true,color:'#123B5B'};get('A5:P5').format.rowHeight=27;get('A5:P5').format.horizontalAlignment='center';
value('A6','V / I / B 表示 VERIFIED / INDICATIVE / BLOCKED。本轮没有进入正式派息核验的 claim。治理事项仅核对原文和排期。');
value('A7','日期复算核对同一供应商快照。8 页明确无历史，38 页有历史。真实 CA 准确率缺少独立签核答案。');
value('A8','用时为首末采集间隔，逐股票秒数为各已完成步骤之和，包含等待且可重叠。费用仅含项目 API，Codex 会话未计量。');
value('A9','官网读取指规则取得入口，未必已查完。未发现表示截至检查时点无匹配；SEC 文件日期与公司首次公告时间分别核对。');
get('A6:R9').format.rowHeight=18;
get('A10:R10').values=[head];
const link=(u,label)=>'=HYPERLINK("'+u.replaceAll('"','""')+'","'+label+'")';
for(let i=0;i<rows.length;i++){
 const r=rows[i],n=first+i,g=r.governance;
 get('A'+n+':R'+n).values=[[r.ticker,r.issuer,'暂未发现',g?g.description:'未发现匹配',g?'治理排期已核对；派息无 claim':'无派息 claim',
 r.sec_forms_today.length,r.ir_result.status==='examined'?'已读取':'入口缺口',r.raw_candidates.length,r.vendor_rows,
 r.vendor_check.agreement?'一致':'需复核',r.input_tokens,r.output_tokens,r.estimated_usd,r.completed_phase_seconds,String(r.cik).padStart(10,'0'),'','','']];
 formula('P'+n,link(g?g.sec:r.sec_url,g?'SEC 代理文件':'SEC 申报目录'));formula('Q'+n,link(g?g.issuer:r.ir_url,g?'发行人代理文件':'发行人网站'));
 formula('R'+n,link(r.vendor_url,'Stock Analysis'));
}
const tab=sh.tables.add('A10:R56',true,'WatchlistResults');tab.style='TableStyleLight9';tab.showFilterButton=true;
get('A10:R10').format={fill:'#294860',font:{name:'Arial',bold:true,color:'#FFFFFF',size:10},horizontalAlignment:'center',verticalAlignment:'center'};get('A10:R10').format.rowHeight=26;
get('A11:R56').format.rowHeight=22;get('D11:E13').format.wrapText=true;get('A11:R13').format.rowHeight=48;
get('D11:D13').format.fill='#DBEFE5';get('M5').setNumberFormat('$0.0000');get('M11:M56').setNumberFormat('$0.0000');
get('N5').setNumberFormat('0.00');get('N11:N56').setNumberFormat('0.00');get('P11:R56').format.font={size:10,name:'Arial',color:'#155777'};
sh.freezePanes.freezeRows(10);
console.log('totals',JSON.stringify(get('A5:O5').values));
const file=await SpreadsheetFile.exportXlsx(wb);
await file.save(path.join(dir,'CA-monitor-2026-12-03.xlsx'));
const img=await wb.render({sheetName:'美股监控',range:'A1:H14',scale:1,format:'png'});
await fs.writeFile('/private/tmp/jglo-46-workbook/preview.png',new Uint8Array(await img.arrayBuffer()));
