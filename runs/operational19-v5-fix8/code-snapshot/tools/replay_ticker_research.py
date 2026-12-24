"""Replay the ticker-only production pipeline from raw transport snapshots, without earlier candidates or plans."""
import argparse
from datetime import date
import fcntl
import hashlib
import json
from pathlib import Path
from run_independent_discovery import ROOT,RESEARCH_LIMITS,_work,reference_data,save
from d2d.ai.config import configure
from d2d.ai.local_client import LocalResearchClient
from d2d.discovery_isolation import isolated_inputs
from d2d.snapshots import atomic_write,pinned_pair,preserve,url_base

def stage(sources,out):
    snapshots=out/'snapshots';snapshots.mkdir();robots=out/'robots';robots.mkdir()
    aliases={};policies={};parents=[]
    for src in sources:
        src=src.resolve()
        if not src.is_relative_to(ROOT/'runs') or src.is_relative_to(out) or out.is_relative_to(src):
            raise ValueError('use separate sealed project capture directories')
        seal=next((p for p in (src/'predictions.sha256',src/'comparison.sha256') if p.is_file()),None)
        if not seal:raise ValueError('source capture must be sealed')
        checksum=seal.read_text().strip()
        if hashlib.sha256(seal.with_suffix('.json').read_bytes()).hexdigest()!=checksum:raise ValueError('invalid parent seal')
        parents.append(checksum)
        for side in sorted((src/'snapshots').glob('??/*.json')):
            if side.is_symlink() or side.parent.is_symlink():raise ValueError('symlinked snapshot')
            meta=json.loads(side.read_bytes());u,h=meta['url'],meta['sha256']
            if url_base(src/'snapshots',u).with_suffix('.json')!=side:raise ValueError('invalid source alias')
            if u in aliases:continue
            raw,m,_=pinned_pair(src/'snapshots',u,h);target=url_base(snapshots,u)
            preserve(target,raw,m);atomic_write(target.with_suffix('.body'),raw);save(target.with_suffix('.json'),m);aliases[u]=h
        for meta in sorted((src/'robots').glob('*.json')):
            txt=meta.with_suffix('.txt')
            if not txt.is_file() or meta.name in policies:continue
            if meta.is_symlink() or txt.is_symlink():raise ValueError('symlinked robot policy')
            a,b=meta.read_bytes(),txt.read_bytes()
            atomic_write(robots/meta.name,a);atomic_write(robots/txt.name,b)
            policies[meta.name]=[hashlib.sha256(a).hexdigest(),hashlib.sha256(b).hexdigest()]
    return save(out/'source-inventory.json',dict(parents=parents,aliases=aliases,robots=policies,
                            conflict_policy='first supplied sealed corpus wins for a given URL'))
def main(a):
    if a.start>a.end or min(a.max_model_calls,a.max_model_tokens)<0:raise ValueError('invalid window or budget')
    expected=getattr(a,'openai_model',None)
    if expected:
        if a.local_model or a.research_policy!='agent':raise ValueError('OpenAI replay requires the agent policy and one provider')
        model,cfg=configure(getattr(a,'model_env',None) or ROOT/'.env.ca-evidence')
        if not model or model.model_id!=expected or cfg.get('endpoint_host')!='api.openai.com':
            raise ValueError('the required OpenAI model is unavailable or differs from the configured model')
        a.expected_model=expected
    else:
        model=LocalResearchClient(a.local_model) if a.local_model else None
        cfg={'configuration':'ready_local' if model else 'disabled'}
    symbols=a.symbols.read_text().split()
    root=a.out.resolve();root.mkdir(parents=True,exist_ok=False)
    with (root/'worker.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        a.raw_replay_sha256=stage(a.source,root)
        with isolated_inputs(ROOT,root,model.usage_store.path if model else None):
            ids,homes=reference_data(symbols,None)
            _work(a,model,cfg,ids,homes,root,False,'off',None)
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('out','symbols'):p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--source',type=Path,action='append',required=True)
    for k in ('start','end'):p.add_argument('--'+k,type=date.fromisoformat,required=True)
    p.add_argument('--local-model');p.add_argument('--research-policy',choices=('baseline','rules','agent'),default='agent')
    p.add_argument('--openai-model',help='explicit model for a paid replay of frozen source pages')
    p.add_argument('--model-env',type=Path)
    p.add_argument('--search-index',choices=('issuer','gdelt'),default='issuer')
    p.add_argument('--planning-trigger',choices=('evidence','menu'),default='evidence')
    p.add_argument('--planner-max-calls',type=int)
    p.add_argument('--planner-max-tokens',type=int)
    p.add_argument('--max-research-actions',type=int,default=RESEARCH_LIMITS['max_actions'])
    p.add_argument('--max-research-seconds',type=int,default=RESEARCH_LIMITS['max_seconds'])
    p.add_argument('--research-rounds',type=int,default=1)
    p.add_argument('--max-model-calls',type=int,default=24);p.add_argument('--max-model-tokens',type=int,default=90000)
    main(p.parse_args())
