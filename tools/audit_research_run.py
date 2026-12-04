"""Read-only reconciliation of a frozen research run, original evidence and its exact provider receipts."""
from collections import Counter,defaultdict
from contextlib import closing
from datetime import datetime
from decimal import Decimal
import argparse,hashlib,json,sqlite3,sys
from pathlib import Path
from zoneinfo import ZoneInfo
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from d2d import batch_audit
from d2d.ai.usage import db_path,share
from d2d.snapshots import pinned_pair
from d2d.disclosure_evidence import currency_codes
from d2d.research_resolution import pinned_text,valid_span
from grade_independent_discovery import read_sealed

def ro(path):
    return closing(sqlite3.connect(Path(path).resolve().as_uri()+'?mode=ro',uri=True))
def costs(reservations,ledger,extra_ids=()):
    unique=set(extra_ids);by_ticker=defaultdict(Counter);by_day=defaultdict(Counter)
    n=0;reserved=0;known_reservations=0
    if reservations.is_file():
        with ro(reservations) as db:
            for event,state,charge in db.execute('SELECT origin_id,state,charge FROM reservation'):
                unique.add(event);n+=1;reserved+=charge
    if not unique:return dict(provider_calls=0,reported_input=0,reported_output=0,unknown_usage=0,
        estimated_provider_fee_usd='0',uncertain_provider_fee_count=0,per_stock={},per_day={},reservations=0,event_ids=[])
    totals=Counter();events=[]
    with ro(ledger) as db:
        db.row_factory=sqlite3.Row
        for event in sorted(unique):
            row=db.execute("SELECT * FROM llm_event WHERE id=?",(event,)).fetchone()
            if not row:raise ValueError('missing central usage receipt '+str(event))
            if row['basis']=='local':
                totals['cache_hit' if row['state']=='cache_hit' else 'suppressed']+=1
                continue
            symbols=json.loads(row['tickers']);day=datetime.fromisoformat(row['started']).astimezone(ZoneInfo('Asia/Shanghai')).date().isoformat()
            if not symbols or not row['task']:raise ValueError('unattributed provider call')
            amounts={'provider_calls':1,'reported_input':row['input_tokens'] if row['input_basis']=='reported' else 0,
                     'reported_output':row['output_tokens'] if row['output_basis']=='reported' else 0,
                     'unknown_usage':int(row['basis']!='reported'),'cost_nusd':row['cost_nusd'] or 0,
                     'uncertain_provider_fee_count':int(row['cost_nusd'] is None)}
            totals.update(amounts);by_day[day].update(amounts)
            for i,t in enumerate(symbols):
                by_ticker[t].update({k:share(v,i,len(symbols)) for k,v in amounts.items()})
            events.append(dict(id=event,symbols=symbols,day=day,task=row['task'],state=row['state'],reported_input=amounts['reported_input'],
                               reported_output=amounts['reported_output'],cost_nusd=row['cost_nusd'],provider=row['provider'],
                               requested_model=row['requested_model'],returned_model=row['returned_model']))
    if n!=totals['provider_calls']:raise ValueError('reservation/attempt count mismatch')
    if not totals['unknown_usage'] and reserved!=totals['reported_input']+totals['reported_output']:
        raise ValueError('reservation and actual tokens differ')
    return dict(totals,estimated_provider_fee_usd=(None if totals['uncertain_provider_fee_count'] else str(Decimal(totals['cost_nusd']).scaleb(-9))),
                reservations=n,per_stock={k:dict(v) for k,v in by_ticker.items()},per_day={k:dict(v) for k,v in by_day.items()},events=events)
def audit(root,ledger,case_replay=None):
    root=Path(root);seal=(root/'predictions.sha256').read_text().strip()
    frozen=read_sealed(root/'predictions.json',seal);proto=read_sealed(root/'protocol.json',frozen['protocol_sha256'])
    if frozen.get('review_queue_sha256'):
        read_sealed(root/'review-queue.json',frozen['review_queue_sha256'])
    if proto.get('raw_corpus_sha256'):
        archive=read_sealed(root/'source-inventory.json',proto['raw_corpus_sha256'])
        for url,sha in archive['aliases'].items():pinned_pair(root/'snapshots',url,sha)
    research=read_sealed(root/'research.json',frozen['research_sha256'])
    with ro(root/'research.sqlite') as db:
        if batch_audit.read(db)['head']!=research['audit']['head']:raise ValueError('batch audit head mismatch')
    cases=None
    if frozen.get('case_results_sha256'):cases=read_sealed(root/'case-results.json',frozen['case_results_sha256'])
    if case_replay:
        rep=read_sealed(case_replay,case_replay.with_suffix('.sha256').read_text().strip())
        if rep['predictions_sha256']!=seal:raise ValueError('case replay intake mismatch')
        cases=rep['cases']
    stats=Counter();events=set();rows=[];labels=set();gaps=Counter();expected={}
    for item in frozen['rows']:
        t=item['ticker'];r=read_sealed(root/'issuers'/f'{t}.json',item['evidence_log_sha256'])['securities'][0]
        if t in labels or r['ticker']!=t or r['candidates']!=item['candidates']:raise ValueError('issuer mismatch')
        labels.add(t);state=r.get('research_agent',{})
        expected[t]={(c['url'],c['sha256'],c['publication_date']) for c in r['candidates']}
        if state:
            with ro(root/'case-journals'/f'{t}.sqlite') as db:trail=batch_audit.read(db)
            initial=read_sealed(root/'initial'/f'{t}.json',(root/'initial'/f'{t}.sha256').read_text().strip())['securities'][0]
            if trail['head']!=state['audit_head'] or trail['entries'][0]['definition']['input_sha256']!=batch_audit.digest(initial):
                raise ValueError('case audit or initial data mismatch')
            checkpoint=None
            for step in trail['entries']:
                if step['action']=='case_stopped':
                    checkpoint=step.get('continuation')
                if step['action']=='search_resumed':
                    if (not checkpoint or checkpoint['state']!='ready' or
                            step['previous_frontier']!=[option['id'] for option in checkpoint['frontier']]):
                        raise ValueError('search resumed without the sealed continuation frontier')
                    stats['search_resumptions']+=1
                if step['action']=='evidence_assessed':
                    assessment=step['assessment']
                    if assessment['status']=='assessed':
                        key=(assessment['url'],assessment['sha256'],assessment['publication_date'])
                        if key not in expected[t]:raise ValueError('in-loop assessment lacks a frozen official candidate')
                        pinned_pair(root/'snapshots',assessment['url'],assessment['sha256'])
                        stats['pinned_in_loop_assessments']+=1
                p=step.get('planner',{})
                if p.get('event_id'):events.add(p['event_id'])
                if step['action']=='observed':
                    o=step['observation'];gaps[o['outcome']]+=1
                    event=(o.get('context_assessment') or {}).get('usage_event_id')
                    if event:events.add(event)
                    if o.get('sha256'):
                        pinned_pair(root/'snapshots',o['url'],o['sha256']);stats['pinned_tool_observations']+=1
        for c in r['candidates']:
            pinned_pair(root/'snapshots',c['url'],c['sha256']);stats['pinned_candidate_documents']+=1
        for lead in r.get('attributed_release_leads',[]):
            if lead['source_role']!='VENDOR' or lead['verdict'] is not None:
                raise ValueError('publisher lead exceeded research authority')
            pinned_pair(root/'snapshots',lead['url'],lead['sha256'])
            identity=lead['security_identity']
            pinned_pair(root/'snapshots',identity['url'],identity['sha256'])
            stats['pinned_attributed_leads']+=1
        row=dict(ticker=t,initial_candidates=state.get('initial_candidates',len(r['candidates'])),candidates=len(r['candidates']),
                 new_documents=state.get('added_candidates',0),actions=state.get('actions',0),stop=state.get('stop'),
                 planner_model_selections=state.get('model_selections',0))
        if followup:=state.get('continuation'):
            row.update(rounds=state['rounds'],continuation=followup['state'],pending_actions=len(followup['frontier']))
        rows.append(row)
    if cases is not None:
        if len(cases)!=len(labels) or {c['ticker'] for c in cases}!=labels or len({c['case_id'] for c in cases})!=len(labels):raise ValueError('invalid case coverage')
        for c in cases:
            if c['official_verdict'] is not None:raise ValueError('research issued business verdict')
            if {(d['url'],d['sha256'],d['publication_date']) for d in c['documents']}!=expected[c['ticker']]:
                raise ValueError('case does not account for every frozen candidate')
            payload={k:v for k,v in c.items() if k!='revision'}
            if batch_audit.digest(payload)!=c['revision']:raise ValueError('case revision hash mismatch')
            with ro(root/'events.sqlite') as db:
                stored=db.execute('SELECT payload FROM research_case_version WHERE case_id=? AND revision=?',(c['case_id'],c['revision'])).fetchone()
                if not stored or json.loads(stored[0])!=payload:raise ValueError('case revision absent from local history')
            for d in c['documents']:
                for event in d['rule_events']+d['model_events']:
                    evidence=list(event.get('currency_corroboration',{}).get('sources',[]))
                    evidence.extend(event.get('currency_conflict',[]))
                    for proof in evidence:
                        text=pinned_text(root/'snapshots',proof['url'],proof['sha256'])
                        if not valid_span(text,proof['quote'],proof['span']) or currency_codes(proof['quote'])!={proof['value']}:
                            raise ValueError('currency proof cannot be reproduced from the pinned official source')
                    if event.get('security_listing'):
                        pin=event['security_listing']
                        pinned_pair(root/'snapshots',pin['url'],pin['sha256'])
                context=d.get('context_assessment') or {}
                if context.get('usage_event_id'):events.add(context['usage_event_id'])
    for m in research['model']:
        if (m['result'] or {}).get('usage_event_id'):events.add(m['result']['usage_event_id'])
    if labels!=set(proto['tickers']):raise ValueError('incomplete universe')
    usage=costs(root/'model-budget.sqlite',ledger,events)
    expected_model=proto.get('expected_model')
    if expected_model and any(
        e['provider']!='api.openai.com' or e['requested_model']!=expected_model
        or (e['state']=='succeeded' and not (e['returned_model']==expected_model or
                 (e['returned_model'] or '').startswith(expected_model+'-')))
        for e in usage.get('events',[])
    ):
        raise ValueError('provider receipts differ from the sealed model requirement')
    return dict(predictions_sha256=seal,protocol_sha256=frozen['protocol_sha256'],sealed_capture_implementation=proto['implementation_sha256'],
                tickers=len(labels),tickers_with_candidates=sum(bool(r['candidates']) for r in rows),flow=dict(stats),
                initial_documents=sum(r['initial_candidates'] for r in rows),additional_documents=sum(r['new_documents'] for r in rows),
                tool_actions=sum(r['actions'] for r in rows),tool_outcomes=dict(gaps),capture_seconds=frozen['summary']['wall_seconds'],
                case_states=dict(Counter(c['state'] for c in cases)) if cases is not None else None,
                official_verdicts_issued=0,usage=usage,by_stock=rows)
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--run',required=True,type=Path)
    p.add_argument('--out',required=True,type=Path);p.add_argument('--case-replay',type=Path)
    p.add_argument('--ledger',type=Path,default=db_path());a=p.parse_args();r=audit(a.run,a.ledger,a.case_replay)
    a.out.parent.mkdir(parents=True,exist_ok=True)
    with a.out.open('x') as f:json.dump(r,f,indent=2)
    print(json.dumps({k:r[k] for k in ['tickers','tickers_with_candidates','additional_documents','tool_actions','case_states']}))
