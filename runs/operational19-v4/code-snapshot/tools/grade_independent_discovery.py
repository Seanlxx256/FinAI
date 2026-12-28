"""Score a frozen discovery run against provisional external observations, outside the runner."""
import argparse
from collections import defaultdict
from datetime import date
from decimal import Decimal, InvalidOperation
import hashlib
import json
from pathlib import Path

def read_sealed(path, expected):
    data=path.read_bytes()
    if hashlib.sha256(data).hexdigest()!=expected:raise ValueError(f'changed artifact: {path.name}')
    return json.loads(data)

def key(amount, currency, record, pay):
    try:
        n=Decimal(str(amount))
        if n.is_finite() and n>0 and currency:
            return (n,currency,date.fromisoformat(record),date.fromisoformat(pay))
    except (ValueError,TypeError,InvalidOperation):
        pass
    return None

def expected_terms(ref):
    dates,terms=ref['dates'],ref['terms']
    amounts=terms.get('amount_per_installment',[terms.get('amount_per_share')])
    records,pays=dates.get('record_date',[]),dates.get('pay_date',[])
    if not amounts or not len(amounts)==len(records)==len(pays):return None
    values=[key(a,terms.get('currency'),r,p) for a,r,p in zip(amounts,records,pays)]
    return set(values) if all(values) and len(set(values))==len(values) else None

def terms_by_document(research):
    by_doc=defaultdict(set)
    for doc in research['documents']:
        result=doc['result'] or {}
        for link in doc['links']:
            for ev in result.get('rules_by_publication_date',{}).get(link['published'],[]):
                if ev.get('field_errors') or ev.get('grounding_rejections'):continue
                fields={k:v.get('value') for k,v in ev['field_evidence'].items()}
                ident=key(*(fields.get(k) for k in ('amount','currency','record_date','pay_date')))
                if ident:by_doc[link['ticker'],doc['digest']].add(ident)
    return by_doc

def grade(root,refs):
    prediction=read_sealed(root/'predictions.json',(root/'predictions.sha256').read_text().strip())
    protocol=read_sealed(root/'protocol.json',prediction['protocol_sha256'])
    research=read_sealed(root/'research.json',prediction['research_sha256'])
    rows={}
    for row in prediction['rows']:
        t=row['ticker']
        source=read_sealed(root/'issuers'/f'{t}.json',row['evidence_log_sha256'])['securities'][0]
        if source['ticker']!=t or source['candidates']!=row['candidates'] or t in rows:raise ValueError('candidate log mismatch')
        rows[t]=row
    if set(rows)!=set(protocol['tickers']):raise ValueError('missing issuer results')
    if research['real_model_calls'] or (research.get('mode')=='pinned_sources_live_model' and
            any(m['status'] in {'done','uncertain','in_flight'} for m in research.get('model',[]))):
        raise ValueError('this scorer measures rules only; register a combined scorer before a live-model evaluation')
    terms=terms_by_document(research)
    start,end=protocol['window']
    ref_bytes=refs.read_bytes()
    positives=[r for r in json.loads(ref_bytes) if r['ticker'] in rows and r['event_type']=='cash_dividend'
               and start<=r['disclosed_on']<=end]
    records=[]
    for r in positives:
        t=r['ticker']; exp=expected_terms(r)
        candidates=rows[t]['candidates']
        matching=[c['sha256'] for c in candidates if exp and exp<=terms[t,c['sha256']]]
        records.append(dict(ticker=t,event_id=r['event_id'],expected_url=r['url'],
                    candidate_with_reference_url=any(c['url']==r['url'] for c in candidates),
                    matched_bound_terms=bool(matching) if exp else None,matching_document_digests=matching))
    return dict(scope='US cash dividend declarations in the window; provisional positive controls only',
                reference_sha256=hashlib.sha256(ref_bytes).hexdigest(),predictions_sha256=(root/'predictions.sha256').read_text().strip(),
                positive_reference_records=len(records),positive_reference_tickers=len({r['ticker'] for r in records}),
                reference_urls_found=sum(r['candidate_with_reference_url'] for r in records),
                records_with_evaluable_terms=sum(r['matched_bound_terms'] is not None for r in records),
                records_with_matching_bound_terms=sum(r['matched_bound_terms'] is True for r in records),
                latest_or_no_event_accuracy=None,rows=records)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--run',type=Path,required=True)
    p.add_argument('--reference',type=Path,required=True);p.add_argument('--out',type=Path,required=True)
    a=p.parse_args();result=grade(a.run,a.reference)
    a.out.parent.mkdir(parents=True,exist_ok=True)
    with a.out.open('x') as f:json.dump(result,f,indent=2)
    print(json.dumps({k:v for k,v in result.items() if k!='rows'}))
