"""Deterministic event-disjoint splits. GT stays in evaluation manifests only."""
import argparse
from collections import defaultdict,Counter
import hashlib
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from tools.freeze_ca_gt import verify,read,write

def build(root,out,seed='ca-frozen-split-v1'):
    root=Path(root);out=Path(out);m=verify(root);gt=read(root/m['announcement_gt']);life=read(root/m['lifecycle_gt'])
    groups=defaultdict(list)
    for r in gt['references']:
        if r['engine_applicable']:groups[r['economic_event_id']].append(r)
    rank=lambda eid:hashlib.sha256((seed+'|'+eid).encode()).hexdigest()
    by_type=defaultdict(list)
    for eid,rs in groups.items():by_type[rs[0]['action_type']].append(eid)
    holdout=set();regression=set()
    for action,eids in by_type.items():
        ordered=sorted(eids,key=rank);cut=max(1,round(len(eids)*.2))
        holdout.update(ordered[:cut]);regression.update(ordered[cut:cut+3])
    development=set(groups)-holdout
    assert not development&holdout and regression<=development
    splits={}
    for name,eids in [('development',development),('regression',regression),('holdout',holdout),('full',set(groups))]:
        references=[r for r in gt['references'] if r['economic_event_id'] in eids]
        jobs=sorted({(r['ticker'],r['announcement_date']) for r in references})
        splits[name]=dict(event_ids=sorted(eids),reference_ids=[r['reference_id'] for r in references],event_count=len(eids),reference_count=len(references),search_job_count=len(jobs),by_action=dict(Counter(r['action_type'] for r in references)))
        # No GT action, values, source URLs or expected event identifiers reach runtime.
        write(out/f'{name}-runtime-jobs.json',dict(schema_version='ca-runtime-jobs-v1',jobs=[dict(ticker=t,date=d) for t,d in jobs]))
    cases=[c for c in life['events'] if c['event_key'] in development]
    priority=lambda c:(0 if c.get('can_complete_within_window') or c.get('full_required_complete') else 1 if c.get('followup_disclosures') else 2,rank(c['event_key']))
    chosen=[]
    for action in sorted({c['action_type'] for c in cases}):
        candidates=sorted([c for c in cases if c['action_type']==action],key=priority)
        if candidates:chosen.append(candidates[0]['event_key'])
    for c in sorted(cases,key=priority):
        if len(chosen)>=12:break
        if c['event_key'] not in chosen:chosen.append(c['event_key'])
    manifest=dict(schema_version='ca-test-splits-v1',freeze_id=m['freeze_id'],seed=seed,split_unit='economic_event_id',splits=splits,daily_small_event_ids=chosen,
        scope='Frozen GT holdout is event-disjoint. Daily cases are development only. Unresolved GT stays separately reported by evaluator; not-run cases never count as passes.')
    write(out/'manifest.json',manifest);return manifest
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--repo',type=Path,default=ROOT);p.add_argument('--out',type=Path,required=True);a=p.parse_args();m=build(a.repo,a.out);print(json.dumps({k:{x:v[x] for x in ('event_count','reference_count','search_job_count')} for k,v in m['splits'].items()}))
