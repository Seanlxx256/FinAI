"""Make a one-row-per-security report from a sealed JGLO research run."""
import argparse
from collections import defaultdict
from decimal import Decimal, InvalidOperation
from contextlib import closing
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import sys

from grade_independent_discovery import read_sealed

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from d2d.ai.usage import share

CORE = ('amount','record_date','pay_date')

def number(value):
    try:
        parsed=Decimal(str(value))
        return parsed.normalize() if parsed.is_finite() else None
    except InvalidOperation:
        return None

def latest_reference(rows):
    day=max((r['disclosed_on'] for r in rows),default=None)
    return [r for r in rows if r['disclosed_on']==day]

def expected(rows):
    keys=set()
    for row in rows:
        dates,terms=row['dates'],row['terms']
        amounts=terms.get('amount_per_installment',[terms.get('amount_per_share')])
        records,pays=dates.get('record_date',[]),dates.get('pay_date',[])
        if not len(amounts)==len(records)==len(pays) or terms.get('pay_date_qualifier'):
            return set()
        for amount,record,pay in zip(amounts,records,pays):
            value=number(amount)
            if value is None or not record or not pay:return set()
            keys.add((value,record,pay,terms.get('currency')))
    return keys

def latest_events(documents):
    events=[]
    for doc in documents:
        review=(doc.get('document_review') or {}).get('status')
        if review=='completed_historical' or {'unmatched_document_identity','missing_or_changed_evidence'} & set(doc['issues']):
            continue
        for event in doc['rule_events']+doc['model_events']:
            if set(event.get('issues',[]))-{'component_needs_review'}:continue
            fields={k:v['value'] for k,v in event['fields'].items()}
            if number(fields.get('amount')) is None:continue
            proof=event.get('currency_corroboration')
            if proof:fields['currency']=proof['value']
            events.append(dict(day=doc['publication_date'],fields=fields,component=event['component'],
                               url=doc['url'],currency_urls=[p['url'] for p in (proof or {}).get('sources',[])]))
    day=max((e['day'] for e in events),default=None)
    return [e for e in events if e['day']==day]

def comparison(events,refs):
    targets=expected(refs)
    day=events[0]['day'] if events else None
    if not refs:return '无同期参考',False,False,False
    if not targets:return '参考字段不足',False,False,False
    if not day:return '未提取事件',True,False,False
    if day>refs[0]['disclosed_on']:return '更新事件待独立复核',False,False,False
    if day<refs[0]['disclosed_on']:return '只找到较早事件',True,False,False
    evidence={tuple(x.get(k) if k!='amount' else number(x[k]) for k in (*CORE,'currency'))
              for e in events for x in [e['fields']] if all(x.get(k) for k in CORE)}
    triples={e[:3] for e in evidence}
    exact_three=triples=={t[:3] for t in targets}
    exact_four=exact_three and targets<=evidence and not (evidence-targets-{(*t[:3],None) for t in targets})
    name='四字段一致' if exact_four else '三字段一致，币种待核' if exact_three else '字段不完整或不一致'
    return name,True,exact_three,exact_four

def show(values,numeric=False):
    unique=sorted({str(v) for v in values if v is not None and v!=''})
    return None if not unique else float(unique[0]) if numeric and len(unique)==1 else '\n'.join(unique)

def batch_times(research):
    durations=defaultdict(lambda:[0,0])
    model={d['digest']:d for d in research['model']}
    for doc in research['documents']:
        owners=sorted({link['ticker'] for link in doc['links']})
        for i,ticker in enumerate(owners):
            durations[ticker][0]+=share(doc['elapsed_ms'] or 0,i,len(owners))
            durations[ticker][1]+=share((model.get(doc['digest']) or {}).get('elapsed_ms') or 0,i,len(owners))
    return durations

def probe_usage(run):
    log=run.with_name(run.name+'.log')
    if not log.is_file():return dict(calls=0,tokens=0,cost=0)
    paths=re.findall(r'^Saved report: (.+model-check-[^/\n]+\.json)$',log.read_text(),re.M)
    checks=[Path(value).resolve() for value in dict.fromkeys(paths)]
    ids=set()
    for path in checks:
        if path.parent!=run.resolve().parent:continue
        probe=json.loads(path.read_text()).get('smoke_test',{})
        if probe.get('usage_event_id'):ids.add(probe['usage_event_id'])
    if not ids:return dict(calls=0,tokens=0,cost=0)
    ledger=(run.resolve().parent/'llm-usage.sqlite').as_uri()+'?mode=ro'
    with closing(sqlite3.connect(ledger,uri=True)) as db:
        rows=[db.execute("""SELECT input_tokens,output_tokens,cost_nusd FROM llm_event
                           WHERE id=? AND task='model-check' AND tickers='[]'""",(key,)).fetchone() for key in ids]
    rows=[row for row in rows if row]
    return dict(calls=len(rows),tokens=None if any(None in row[:2] for row in rows) else sum(i+o for i,o,_ in rows),
                cost=None if any(row[2] is None for row in rows) else sum(row[2] for row in rows)/1e9)

def source_issues(row):
    counts=defaultdict(int)
    for item in row.get('attempts',[]):
        outcome=item['outcome']
        if outcome in ('ROBOTS_DISALLOWED','ACCESS_DENIED','TIMEOUT','HTTP_ERROR'):
            counts[outcome]+=1
    return [f'{key} × {value}' for key,value in sorted(counts.items())]

def report(run,reference):
    seal=(run/'predictions.sha256').read_text().strip()
    pred=read_sealed(run/'predictions.json',seal)
    protocol=read_sealed(run/'protocol.json',pred['protocol_sha256'])
    cases=read_sealed(run/'case-results.json',pred['case_results_sha256'])
    research=read_sealed(run/'research.json',pred['research_sha256'])
    read_sealed(run/'review-queue.json',pred['review_queue_sha256'])
    audit=json.loads((run/'audit.json').read_text())
    if audit['predictions_sha256']!=seal:raise ValueError('audit and prediction seal differ')
    universe=protocol['tickers']
    expected_pool=(ROOT/'data/watchlists/jglo-us-46/universe.txt').read_text().split()
    if universe!=expected_pool or len(universe)!=46 or len(set(universe))!=46:
        raise ValueError('run is not the fixed 46-stock universe')
    by_case={c['ticker']:c for c in cases}
    metadata={r['ticker']:r for r in pred['rows']}
    refs=defaultdict(list)
    raw=reference.read_bytes()
    for row in json.loads(raw):
        if row['event_type']=='cash_dividend' and protocol['window'][0]<=row['disclosed_on']<=protocol['window'][1]:
            refs[row['ticker']].append(row)
    durations=batch_times(research)
    output=[]
    for ticker in universe:
        case,info=by_case[ticker],metadata[ticker]
        issuer=read_sealed(run/'issuers'/f'{ticker}.json',info['evidence_log_sha256'])
        row=issuer['securities'][0]
        snap=row.get('research_agent',{})
        funds=audit['usage']['per_stock'].get(ticker,{})
        events=latest_events(case['documents'])
        target=latest_reference(refs[ticker])
        label,comparable,triad,complete=comparison(events,target)
        acquire=issuer.get('acquisition_elapsed_ms')
        case_ms=pred.get('case_build_elapsed_ms',{}).get(ticker)
        official=case['official_verdict']
        verdict=official.get('status') if isinstance(official,dict) else official
        cost=None if funds.get('uncertain_provider_fee_count') else funds.get('cost_nusd',0)/1e9
        fields=[e['fields'] for e in events]
        output.append(dict(ticker=ticker,date=events[0]['day'] if events else None,
            amount=show((e.get('amount') for e in fields),numeric=True),currency=show(e.get('currency') for e in fields),
            ex_date=show(e.get('ex_date') for e in fields),record_date=show(e.get('record_date') for e in fields),
            pay_date=show(e.get('pay_date') for e in fields),component=show(e['component'] for e in events),
            case_state=case['state'],verdict=verdict or '未发布',comparison=label,comparable=int(comparable),
            triad=int(triad),complete=int(complete),reference_date=target[0]['disclosed_on'] if target else None,
            reference_amount=show((x[0] for x in expected(target)),numeric=True),
            reference_record=show(x[1] for x in expected(target)),reference_pay=show(x[2] for x in expected(target)),
            calls=funds.get('provider_calls',0),input=funds.get('reported_input',0),output=funds.get('reported_output',0),
            cost=cost,acquire_seconds=None if acquire is None else acquire/1000,
            read_seconds=sum(durations[ticker])/1000,review_seconds=None if case_ms is None else case_ms/1000,
            hunt_status=(snap.get('continuation') or {}).get('state'),actions=snap.get('actions',0),
            sources=show(u for e in events for u in [e['url'],*e['currency_urls']]),
            reference_sources=show(x['url'] for x in target),
            unresolved=show([x['reason'] for x in case['issues']]+source_issues(row))))
    usage=audit['usage']
    assert sum(r['calls'] for r in output)==usage['provider_calls']
    assert sum(r['input'] for r in output)==usage['reported_input']
    assert sum(r['output'] for r in output)==usage['reported_output']
    return dict(rows=output,window=protocol['window'],model=protocol.get('live_model_id'),
        reference_sha256=hashlib.sha256(raw).hexdigest(),predictions_sha256=seal,wall_seconds=audit['capture_seconds'],
        reference_tickers=sum(bool(r['reference_date']) for r in output),budget_calls=protocol['model_calls_cap'],
        budget_tokens=protocol['model_token_cap'],batch_stop=pred['summary']['work_slice']['stop_reason'],
        official_issued=audit['official_verdicts_issued'],unknown_usage=usage.get('unknown_usage',0),probe=probe_usage(run))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--run',type=Path,required=True)
    p.add_argument('--reference',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    a=p.parse_args()
    a.out.parent.mkdir(parents=True,exist_ok=True)
    a.out.write_text(json.dumps(report(a.run,a.reference),ensure_ascii=False,indent=2)+'\n')
