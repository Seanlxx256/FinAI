"""Compare sealed research cases with separately supplied provisional positives (no discovery access)."""
import argparse
from datetime import date
from decimal import Decimal, InvalidOperation
import hashlib
import json
from pathlib import Path
import sys

from grade_independent_discovery import expected_terms,read_sealed
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from d2d.snapshots import pinned_pair,url_base

def matches(refs,cases,window):
    by={c['ticker']:c for c in cases}
    if len(cases)!=len(by):raise ValueError('duplicate securities')
    rows=[]
    for ref in refs:
        t=ref['ticker']
        if t not in by or ref['event_type']!='cash_dividend' or not window[0]<=ref['disclosed_on']<=window[1]:continue
        alternate = {(item['url'],item['published']) for item in ref.get('equivalent_publications', [])
                     if window[0]<=item['published']<=window[1]}
        reference_urls = {ref['url'], *(url for url,_ in alternate)}
        expected=expected_terms(ref);strict=[];partial=[];same_url=False
        for doc in by[t]['documents']:
            same_url |= doc['url'] in reference_urls
            if not expected or (doc.get('publication_date')!=ref['disclosed_on']
                                and (doc['url'],doc.get('publication_date')) not in alternate):
                continue
            full=set();three=set()
            if any(issue in doc.get('issues',[]) for issue in ('missing_or_changed_evidence','unmatched_document_identity')):continue
            # Compare whole tuples per source event. Never combine different model/rule segments or releases.
            for r in doc['rule_events']+doc['model_events']:
                if set(r.get('issues',[]))-{'component_needs_review'}:continue
                v={k:f['value'] for k,f in r['fields'].items()}
                try:
                    n=Decimal(str(v['amount']));rec=date.fromisoformat(v['record_date']);pay=date.fromisoformat(v['pay_date'])
                    if not n.is_finite() or n<=0:continue
                except (ValueError,KeyError,TypeError,InvalidOperation):continue
                three.add((n,rec,pay))
                currency=v.get('currency') or (r.get('currency_corroboration') or {}).get('value')
                if currency and not r.get('issues'):full.add((n,currency,rec,pay))
            if expected<=full:strict.append(doc['sha256'])
            if {(n,r,p) for n,_,r,p in expected}<=three:partial.append(doc['sha256'])
        rows.append(dict(ticker=t,event_id=ref['event_id'],url_found=same_url,expected_terms_evaluable=bool(expected),
                         same_publication_three_terms=partial,same_publication_four_terms=strict))
    return dict(reference_records=len(rows),reference_securities=len({r['ticker'] for r in rows}),
        evaluable_terms=sum(r['expected_terms_evaluable'] for r in rows),same_url=sum(r['url_found'] for r in rows),
        same_publication_three_terms=sum(bool(r['same_publication_three_terms']) for r in rows),
        same_publication_four_terms=sum(bool(r['same_publication_four_terms']) for r in rows),
        accuracy=None,recall_against_signed_population=None,rows=rows)

def score(root,reference,replay=None):
    frozen=(root/'predictions.sha256').read_text().strip()
    pred=read_sealed(root/'predictions.json',frozen)
    prot=read_sealed(root/'protocol.json',pred['protocol_sha256'])
    if replay:
        seal=replay.with_suffix('.sha256').read_text().strip()
        payload=read_sealed(replay,seal)
        if payload['predictions_sha256']!=frozen:raise ValueError('case replay is for other predictions')
        cases=payload['cases']
    else:
        seal=pred['case_results_sha256'];cases=read_sealed(root/'case-results.json',seal)
    if {c['ticker'] for c in cases}!=set(prot['tickers']) or any(c['window']!=prot['window'] for c in cases):raise ValueError('case scope mismatch')
    data=reference.read_bytes()
    return dict(predictions_sha256=frozen,case_results_sha256=seal,reference_sha256=hashlib.sha256(data).hexdigest(),
        scope='Matched provisional US common-stock dividend positives only; no independent negative population.',
        **matches(json.loads(data),cases,prot['window']))

def score_negative_documents(root,reference):
    """Distinguish cases read cleanly from negative documents never reached."""
    seal=(root/'predictions.sha256').read_text().strip()
    predictions=read_sealed(root/'predictions.json',seal)
    cases=read_sealed(root/'case-results.json',predictions['case_results_sha256'])
    case_by_ticker={c['ticker']:c for c in cases}
    attempts={row['ticker']:read_sealed(root/'issuers'/f"{row['ticker']}.json",row['evidence_log_sha256'])
              ['securities'][0]['attempts'] for row in predictions['rows']}
    data=reference.read_bytes()
    rows=[]
    for ref in json.loads(data):
        ticker,url=ref['ticker'],ref['url']
        case=case_by_ticker[ticker]
        if not case['window'][0]<=ref['published']<=case['window'][1]:
            raise ValueError('negative reference outside frozen window')
        kind=ref['kind']
        if kind not in ('no_new_declaration','excluded_share_class'):
            raise ValueError('unknown negative reference kind')
        forbidden=Decimal(ref['amount']) if kind=='excluded_share_class' else None
        status='unexamined'
        cache=root/'snapshots'
        try:
            if not any(a['url']==url and a['outcome'] in ('OK','CACHED') for a in attempts[ticker]):
                raise ValueError('document was not successfully requested in this run')
            sha=json.loads(url_base(cache,url).with_suffix('.json').read_bytes())['sha256']
            pinned_pair(cache,url,sha)
            from d2d.us_review import _read_snapshot
            _read_snapshot(dict(url=url,sha256=sha),cache)
        except (OSError,ValueError,KeyError,TypeError):
            pass
        else:
            status='no_wrong_event_emitted'
            for doc in case['documents']:
                if doc['url']!=url or doc['sha256']!=sha:continue
                for event in doc['rule_events']+doc['model_events']:
                    fields=event['fields']
                    if (not {'amount','record_date','pay_date'}<=fields.keys() or
                            set(event.get('issues',[]))-{'component_needs_review'}):
                        continue
                    if forbidden is None or Decimal(str(fields['amount']['value']))==forbidden:
                        status='wrong_event_emitted'
        rows.append(dict(ticker=ticker,url=url,kind=kind,status=status))
    return dict(reference_sha256=hashlib.sha256(data).hexdigest(),rows=rows,
                evaluated=sum(r['status']!='unexamined' for r in rows),
                wrong_event_emitted=sum(r['status']=='wrong_event_emitted' for r in rows))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    group=p.add_mutually_exclusive_group(required=True)
    group.add_argument('--run',type=Path);group.add_argument('--assessment',type=Path)
    for k in ('reference','out'):p.add_argument('--'+k,required=True,type=Path)
    p.add_argument('--case-replay',type=Path)
    p.add_argument('--negative-reference',type=Path)
    a=p.parse_args()
    if a.assessment:
        if a.case_replay:raise ValueError('a case replay is already included in the assessment')
        seal=a.assessment.with_suffix('.sha256').read_text().strip();assessment=read_sealed(a.assessment,seal)
        ref=a.reference.read_bytes()
        r=dict(comparison_sha256=assessment['comparison_sha256'],assessment_sha256=seal,reference_sha256=hashlib.sha256(ref).hexdigest(),
               **matches(json.loads(ref),assessment['cases'],assessment['window']))
    else:r=score(a.run,a.reference,a.case_replay)
    if a.negative_reference:
        if not a.run or a.case_replay:p.error('negative reference requires the original sealed run')
        r['negative_documents']=score_negative_documents(a.run,a.negative_reference)
    a.out.parent.mkdir(parents=True,exist_ok=True)
    with a.out.open('x') as f:json.dump(r,f,indent=2)
    print(json.dumps({k:v for k,v in r.items() if k!='rows'}))
