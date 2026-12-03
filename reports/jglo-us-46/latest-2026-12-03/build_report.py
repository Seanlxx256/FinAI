"""Build the single-sheet report input from current decisions, primary records and API receipts."""
from collections import Counter,defaultdict
from datetime import datetime,timezone
from decimal import Decimal
from pathlib import Path
import json
import sys
ROOT=Path(__file__).resolve().parents[3];sys.path.insert(0,str(ROOT))
from d2d.ai.usage import db_path,report
from d2d.history import SCHEMA,put,query
import sqlite3
from d2d.snapshots import atomic_write
PACK=Path(__file__).resolve().parent
RUN=ROOT/'runs/model-local'
TYPES={'cash_dividend':'现金派息','repurchase_authorization':'股份回购授权','repurchase_termination':'回购计划终止','stock_split':'拆股','merger_agreement':'并购协议','merger_abandoned':'并购终止','equity_issuance':'普通股发行','accelerated_repurchase':'加速回购协议','warrant_issuance':'认股权证发行'}
def read(p):return json.loads(p.read_bytes())
def desc(r):
    v=r['terms'];d=r['dates'];t=r['event_type']
    if t=='cash_dividend':
        a='每股 $'+v['amount_per_share']
        if len(d['pay_date'])>1:a+='，分两次各 $'+v['amount_per_installment'][0]
        when='预计支付' if 'pay_date_qualifier' in v else '支付'
        return a+'，登记 '+', '.join(d['record_date'])+'，'+when+' '+', '.join(d['pay_date'])
    if 'authorized_usd' in v:return '获授权回购额度 $'+format(int(v['authorized_usd']),',')
    if 'agreement_usd' in v:return '协议金额 $'+format(int(v['agreement_usd']),',')
    if t=='stock_split':return v['ratio']+'，登记 '+', '.join(d['record_date'])
    if t=='merger_agreement':return '拟收购 '+v['target']+'，尚未据此确认交割'
    if t=='merger_abandoned':return '公司宣布不再收购 '+v['target']
    if t=='equity_issuance':return '向 '+v['buyer']+' 发行 '+format(int(v['shares']),',')+' 股'
    if t=='repurchase_termination':return '披露回购计划于 '+v['effective_month']+' 终止'
    return json.dumps(v,ensure_ascii=False)
def build():
    watch=read(ROOT/'data/watchlists/jglo-us-46/watchlist.json')
    # Freeze research scope for this experiment even when the operating history grows.
    research=sqlite3.connect(':memory:');research.executescript(SCHEMA)
    archive=read(PACK/'history.json')
    for v in archive['versions']:
        put(research,[v['payload']],v['observed_at'])
    if any(r['ticker'] not in watch['issuers'] for r in query(research,scope='all')):
        raise ValueError('observation outside report universe')
    try:
        records=query(research);latest=query(research,latest=True)
        ref=query(research,latest=True,event_type='cash_dividend',start='2026-09-05',end='2026-12-03')
        week=query(research,start='2026-11-27',end='2026-12-03');today=query(research,start='2026-12-03',end='2026-12-03')
        occ=query(research,on='occurs',start='2026-12-03',end='2026-12-03')
        gov=query(research,scope='governance',on='occurs',start='2026-12-03',end='2026-12-03')
    finally:research.close()
    refs={r['ticker']:r for r in ref}
    by=defaultdict(list)
    for r in latest:by[r['ticker']].append(r)
    discovery=read(RUN/'jglo-independent-90d/summary.json')
    current=read(RUN/'jglo-latest-enriched/batch.json')
    capture=read(RUN/'jglo-history-captures/capture-log.json')
    receipt={};stocks=[];all_entries=[];aligned=complete=0
    for stock in watch['securities']:
        t=stock['ticker'];recent=sorted(by[t],key=lambda x:x['event_type']);d=recent[0]['disclosed_on'] if recent else None
        cl=PACK/'claims'/(t+'.json');claim=read(cl) if cl.exists() else None
        case=read(RUN/'jglo-latest-enriched'/t/(claim['case_id']+'__v1-playbook.json')) if claim else {}
        audit=RUN/'jglo-latest-review'/t/'audit.json'
        db=Path(read(audit)['ledger_path']) if audit.exists() else db_path()
        caseid=claim['case_id'] if claim else 'no-claim-'+t
        events=report(db,group='events',ticker=t,task='latest-ca-audit',task_id=caseid)['rows']
        calls=[e for e in events if e['basis']!='local'];all_entries+=calls
        daily=report(db,group='day',task='latest-ca-audit',task_id=caseid)['rows']
        stock_usage=report(db,group='ticker',ticker=t,task='latest-ca-audit',task_id=caseid)['rows']
        for k in ('api_attempts','reported_input_tokens','reported_output_tokens'):
            if sum(r[k] for r in daily)!=sum(r[k] for r in stock_usage):raise ValueError('usage mismatch '+t)
        if all(e['estimated_cost_usd'] is not None for e in calls) and (
           sum(Decimal(r['estimated_cost_usd']) for r in daily)!=sum(Decimal(r['estimated_cost_usd']) for r in stock_usage)):
            raise ValueError('cost mismatch '+t)
        if events:receipt[t]={'events':events,'daily':daily,'ticker':stock_usage}
        prob=read(RUN/'jglo-independent-90d/issuers'/(t+'.json'))['securities'][0]
        found=full=False;r=refs.get(t)
        if r:
            for c in prob['candidates']:
                # A candidate only scores if the extracted amount and payment date are
                # unambiguous in this document; never combine fields across documents.
                fs=defaultdict(set)
                for f in c['field_suggestions']:fs[f['field']].add(f['value'])
                if (len(fs['distribution_amount'])==1 and Decimal(next(iter(fs['distribution_amount'])))==Decimal(r['terms']['amount_per_share'])
                    and len(fs['pay_date'])==1 and fs['pay_date']<=set(r['dates']['pay_date'])):
                    found=True
                    full|=len(fs['record_date'])==1 and fs['record_date']<=set(r['dates']['record_date'])
        aligned+=found;complete+=full
        rel='无供应商派息行'
        if claim:
            f=claim['fields'];rel='其他事件或其他期次'
            for v in recent:
                if v['event_type']!='cash_dividend':continue
                for i,pay in enumerate(v['dates']['pay_date']):
                    a=v['terms'].get('amount_per_installment',[v['terms']['amount_per_share']])[i]
                    if f.get('record_date')==v['dates']['record_date'][i] and f.get('pay_date')==pay and Decimal(f['distribution_amount'])==Decimal(a):
                        rel='同一派息分期' if len(v['dates']['pay_date'])>1 else '金额及登记、支付日对应'
        amounts=lambda k:sum(e[k] for e in calls) if all(e[k] is not None for e in calls) else None
        cost=sum(Decimal(e['estimated_cost_usd']) for e in calls) if all(e['estimated_cost_usd'] is not None for e in calls) else None
        stocks.append(dict(stock,disclosed=d,types='、'.join(TYPES[x['event_type']] for x in recent),
            terms='\n'.join(desc(x)for x in recent),urls=list(dict.fromkeys(v['url'] for v in recent)),
            qualification='仅找到较早记录，需补查' if d and d<'2026-01-01' else '研究记录，未独立签核',
            proposals=len(prob['candidates']),independent='三项对应' if full else '金额及支付日对应' if found else '其他候选' if prob['candidates'] else '未提议',
            vendor_pay=claim['fields'].get('pay_date') if claim else None,relationship=rel,
            verdict=case.get('coordination',{}).get('status','无派息 claim'),reason=', '.join(case.get('reason_codes',[])),
            input_tokens=amounts('input_tokens'),output_tokens=amounts('output_tokens'),estimated_usd=str(cost) if cost is not None else None,
            usage_basis=','.join(sorted({e['basis'] for e in calls})) if calls else '无调用',api_calls=len(calls),
            claim_elapsed_s=case.get('elapsed_ms',0)/1000 if case else None))
    summary={'universe':len(stocks),'history':len(records),'latest_records':len(latest),'with_history':len(by),
        'older_than_2026':sum(r['qualification'].startswith('仅找到') for r in stocks),
        'today_disclosed':len(today),'today_occurs':len(occ),'governance_today':len(gov),'week':[(r['ticker'],r['event_type'])for r in week],
        'discovery':discovery,'capture_urls':len(capture['documents']),'http_ok':sum(bool(x.get('ok')) for x in capture['documents']),
        'parse_ok':sum(x.get('quality')=='ok' for x in capture['documents']),'reference_dividends':len(refs),'matched_pay_amount':aligned,'matched_all_three':complete,
        'statuses':dict(Counter(s['verdict']for s in stocks)),'real_api_calls':len(all_entries),
        'input_tokens':sum(e['input_tokens'] for e in all_entries) if all(e['input_tokens'] is not None for e in all_entries) else None,
        'output_tokens':sum(e['output_tokens'] for e in all_entries) if all(e['output_tokens'] is not None for e in all_entries) else None,
        'estimated_usd':str(sum(Decimal(e['estimated_cost_usd'])for e in all_entries)) if all(e['estimated_cost_usd'] is not None for e in all_entries) else None,
        'estimated_or_unknown_usage':any(e['basis']!='reported' for e in all_entries),
        'all_capture_seconds':sum(x['seconds'] for x in {item['started_at']:item for item in [read(f) for f in (RUN/'jglo-history-captures/logs').glob('*.json')]}.values()),
        'capture_wall_s':capture['seconds'],'rule_wall_s':current['seconds'],'reference_accuracy':None,
        'initial_capture_wall_s':read(RUN/'jglo-history-captures/logs/first-pass.json')['seconds'],
        'built_at':datetime.now(timezone.utc).isoformat(),'research_start_utc':'2026-12-03T06:03:19+00:00',
        'first_full_report_utc':'2026-12-03T06:26:27.778266+00:00',
        'seconds_to_first_full_report':(datetime.fromisoformat('2026-12-03T06:26:27.778266+00:00')-datetime.fromisoformat('2026-12-03T06:03:19+00:00')).total_seconds()}
    output={'summary':summary,'stocks':stocks,'ledger_reconciliation':receipt}
    atomic_write(PACK/'results.json',json.dumps(output,indent=2,ensure_ascii=False).encode())
    print(json.dumps(summary,ensure_ascii=False,indent=2))
if __name__=='__main__':build()
