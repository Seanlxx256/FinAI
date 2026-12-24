"""Reassess already sealed, independently acquired evidence. Never change original predictions."""
import argparse
import fcntl
import hashlib
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from d2d.ai.local_client import LocalResearchClient
from d2d.ai.shared_client import SharedClient
from d2d.discovery_isolation import isolated_inputs
from d2d.research_resolution import build_cases,publish_research_states
from d2d.implementation import fingerprint
from d2d.us_store import connect
from d2d.snapshots import atomic_write
from grade_independent_discovery import read_sealed
from run_independent_discovery import save

def main(a):
    root=a.run.resolve()
    client=LocalResearchClient(a.local_model) if a.local_model else None
    with isolated_inputs(ROOT,root,client.usage_store.path if client else None),(root/'worker.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        prediction_sha=(root/'predictions.sha256').read_text().strip()
        pred=read_sealed(root/'predictions.json',prediction_sha);prot=read_sealed(root/'protocol.json',pred['protocol_sha256'])
        research=read_sealed(root/'research.json',pred['research_sha256'])
        if client and client.model_id!=prot['live_model_id']:raise ValueError('model differs from frozen run')
        fn=root/('case-replay-'+fingerprint()[:12]+('-model' if client else '-rules')+'.json')
        seal=fn.with_suffix('.sha256')
        if seal.is_file():
            result=read_sealed(fn,seal.read_text().strip())
            if result['predictions_sha256']!=prediction_sha:raise ValueError('replay source mismatch')
            print(fn);return
        rows=[]
        for item in pred['rows']:
            row=read_sealed(root/'issuers'/(item['ticker']+'.json'),item['evidence_log_sha256'])['securities'][0]
            if row['ticker']!=item['ticker'] or row['candidates']!=item['candidates']:raise ValueError('manifest mismatch')
            rows.append(row)
        if set(prot['tickers'])!={r['ticker'] for r in rows} or len(rows)!=len(prot['tickers']):raise ValueError('incomplete universe')
        model=SharedClient(root/'model-budget.sqlite',client,prot['model_calls_cap'],prot['model_token_cap']) if client else None
        cases=build_cases(rows,research,root/'snapshots',prot['window'],model=model)
        with connect(root/'events.sqlite') as db:cases=publish_research_states(db,cases)
        aggregate=model.usage() if model else []
        sha=save(fn,dict(predictions_sha256=prediction_sha,implementation_sha256=fingerprint(),model_id=a.local_model,
                         shared_usage_after_replay=aggregate,cases=cases))
        atomic_write(seal,(sha+'\n').encode());print(fn)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--run',type=Path,required=True)
    p.add_argument('--local-model');main(p.parse_args())
