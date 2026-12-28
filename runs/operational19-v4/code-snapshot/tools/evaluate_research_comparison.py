"""Seal an evidence-bound assessment of a finished path comparison, with its original budget."""
import argparse
from collections import Counter
from datetime import datetime,timezone
import fcntl
import json
from pathlib import Path
import sys
import time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from d2d import batch_audit,us_batch
from d2d.ai.local_client import LocalResearchClient
from d2d.ai.shared_client import SharedClient
from d2d.ai.usage import db_path
from d2d.implementation import fingerprint
from d2d.discovery_isolation import isolated_inputs
from d2d.research_agent import _apply
from d2d.research_resolution import build_cases,publish_research_states
from d2d.snapshots import pinned_pair,atomic_write
from d2d.us_review import enqueue_discovery,setup
from d2d.us_store import connect
from compare_research_paths import Pool
from d2d.net import Recorder
from audit_research_run import costs,ro
from grade_independent_discovery import read_sealed
from run_independent_discovery import save

def run(root,source,local_model):
    started=time.monotonic()
    frozen=(root/'comparison.sha256').read_text().strip()
    trial=read_sealed(root/'comparison.json',frozen)
    protocol=json.loads((root/'protocol.json').read_bytes());source_sha=(source/'predictions.sha256').read_text().strip()
    if protocol['input_sha256']!=source_sha:raise ValueError('wrong source run')
    baseline=read_sealed(source/'predictions.json',source_sha)
    bp=read_sealed(source/'protocol.json',baseline['protocol_sha256']);manifest={r['ticker']:r for r in baseline['rows']}
    universe=protocol['universe'];window=protocol['window']
    if (window!=bp['window'] or set(universe)-manifest.keys() or universe!=[r['ticker'] for r in trial['rows']]
            or len(set(universe))!=len(universe)):raise ValueError('universe or time window mismatch')
    registry=json.loads((source/'issuer-registry.json').read_bytes())
    if (batch_audit.digest(registry)!=bp.get('registry_sha256') if bp.get('registry_sha256') else
        any(v!=({'ir_home':bp['source_registry'][t][1]} if bp['source_registry'][t][1] else {}) for t,v in registry.items())):
        raise ValueError('issuer registry mismatch')
    output=root/'evaluated';seal=output/'assessment.sha256'
    if seal.exists():print(read_sealed(output/'assessment.json',seal.read_text().strip())['summary']);return
    output.mkdir(exist_ok=True);save(output/'registry.json',registry)
    model=LocalResearchClient(local_model) if local_model else None
    if model and model.model_id!=protocol['model']:raise ValueError('cannot change trial model')
    worker=SharedClient(root/'budget.sqlite',model,protocol['model_call_cap'],protocol['model_token_cap']) if model else None
    cache=root/'snapshots';pool=Pool(cache,Recorder('comparison-pins'),mode='replay',corpus=[source/'snapshots'])
    reports=[];event_ids=set();n_selections=0;actions=0
    for info in trial['rows']:
        t=info['ticker']
        base=read_sealed(source/'issuers'/f'{t}.json',manifest[t]['evidence_log_sha256'])
        if 'research_agent' in base['securities'][0]:
            base=read_sealed(source/'initial'/f'{t}.json',(source/'initial'/f'{t}.sha256').read_text().strip())
        row=base['securities'][0];n=len(row['candidates'])
        with ro(root/'case-journals'/f'{t}.sqlite') as db:trail=batch_audit.read(db)
        es=trail['entries']
        if (trail['head']!=info['audit_head'] or es[0]['definition']['input_sha256']!=batch_audit.digest(row)
                or es[-1]['action']!='case_stopped' or es[0]['definition']['window']!=window):raise ValueError('research journal mismatch')
        r=_apply(row,es,es[0]['case_id'],es[-1]['reason'],trail['head'],n);actions+=r['research_agent']['actions']
        n_selections+=r['research_agent']['model_selections']
        if info['candidates']!=[[c['url'],c['sha256']] for c in r['candidates']]:raise ValueError('candidate reassembly mismatch')
        for c in r['candidates']:
            try:pinned_pair(cache,c['url'],c['sha256'])
            except (FileNotFoundError,ValueError):
                if not pool.pin(c['url'],c['sha256']):raise ValueError('original document unavailable')
        for e in es:
            for v in (e.get('planner',{}).get('event_id'),(e.get('observation',{}).get('context_assessment') or {}).get('usage_event_id')):
                if v:event_ids.add(v)
        reports.append({**base,'mode':'monitor-capture','candidate_count':len(r['candidates']),'securities':[r]})
    with isolated_inputs(ROOT,root,db_path()):
        rows=[r['securities'][0] for r in reports];batch=output/'research.sqlite'
        us_batch.initialize(batch,universe,*window,[cache],manifests=reports,issuer_registry=output/'registry.json',
                            live_model_id=worker.model_id if worker else None)
        us_batch.run(batch,max_jobs=len(rows)+sum(len(r['candidates']) for r in rows)*4+20,max_seconds=240,
                     model_client=worker,total_model_calls=worker.calls if worker else 0,total_model_tokens=worker.tokens if worker else 0)
        research=us_batch.report(batch);rs=save(output/'documents.json',research)
        cases=build_cases(rows,research,cache,window,model=worker)
        with connect(output/'events.sqlite') as db:
            setup(db)
            for r in reports:enqueue_discovery(db,r)
            cases=publish_research_states(db,cases)
    for m in research['model']:
        eid=(m.get('result') or {}).get('usage_event_id')
        if eid:event_ids.add(eid)
    for c in cases:
        for d in c['documents']:
            eid=(d.get('context_assessment') or {}).get('usage_event_id')
            if eid:event_ids.add(eid)
    usage=costs(root/'budget.sqlite',db_path(),event_ids)
    summary=dict(tickers=len(rows),tickers_with_candidates=sum(bool(r['candidates']) for r in rows),
            documents=sum(len(r['candidates']) for r in rows),initial=trial['initial'],additional=trial['added'],
            actions=actions,model_selections=n_selections,states=dict(Counter(c['state'] for c in cases)),official_verdicts=0,
            discovery_seconds=trial.get('wall_seconds'),assessment_seconds=round(time.monotonic()-started,2))
    h=save(output/'assessment.json',dict(as_at=datetime.now(timezone.utc).isoformat(),implementation=fingerprint(),
        capture_implementation=protocol['implementation'],comparison_sha256=frozen,input_sha256=source_sha,
        research_sha256=rs,window=window,summary=summary,cases=cases,usage=usage))
    atomic_write(seal,(h+'\n').encode());print(json.dumps(summary))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--comparison',type=Path,required=True);p.add_argument('--source',type=Path,required=True);p.add_argument('--local-model')
    a=p.parse_args()
    with (a.comparison/'evaluate.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);run(a.comparison,a.source,a.local_model)
