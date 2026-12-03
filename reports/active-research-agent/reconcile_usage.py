"""Reconcile provider attempts strictly against the reservation IDs of this timed task's runs."""
from pathlib import Path
import json,sys
from collections import Counter,defaultdict
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1];sys.path.insert(0,str(ROOT/'tools'))
from audit_research_run import costs,db_path

def main():
    base=ROOT/'runs/model-local';events={};runs={};by_day=defaultdict(Counter);by_stock=defaultdict(Counter);by_task=defaultdict(Counter)
    for prefix in sorted(base.glob('research50-*')):
        files=[p for p in (prefix/'budget.sqlite',prefix/'model-budget.sqlite') if p.exists()]
        for p in files:
            r=costs(p,db_path());runs[prefix.name]={k:r[k] for k in ('provider_calls','reported_input','reported_output','unknown_usage','estimated_provider_fee_usd')}
            for e in r.get('events',[]):
                if e['id'] in events:raise ValueError('duplicate provider reservation across experiments')
                if len(e['symbols'])!=1:raise ValueError('expected a single security for these experiments')
                events[e['id']]=e
                v={'provider_calls':1,'input_tokens':e['reported_input'],'output_tokens':e['reported_output'],'cost_nusd':e['cost_nusd']}
                by_day[e['day']].update(v);by_stock[e['symbols'][0]].update(v);by_task[e['task']].update(v)
    totals=sum(by_day.values(),Counter())
    if totals!=sum(by_stock.values(),Counter()) or totals!=sum(by_task.values(),Counter()):raise ValueError('rollups do not reconcile')
    totals['cost_nusd']=sum(e['cost_nusd'] for e in events.values())
    out=dict(scope='All model reservations of the listed project experiments; excludes Codex development usage, test doubles and local compute cost.',
             live_model='qwen2.5:3b',provider='ollama.local',total=totals,per_experiment=runs,per_day_shanghai=by_day,per_stock=by_stock,
             per_task=by_task,receipt_ids=sorted(events))
    (HERE/'usage-total.json').write_text(json.dumps(out,indent=2)+'\n');print(dict(totals))
if __name__=='__main__':main()
