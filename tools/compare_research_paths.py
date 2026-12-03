"""Evaluate alternative research paths from identical initial observations; optional live fill is explicit."""
import argparse
from collections import Counter
from contextlib import closing
from datetime import date
import hashlib
import json
from pathlib import Path
import sqlite3
import sys
import time
from urllib.parse import urlsplit
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from d2d import batch_audit
from d2d.ai.local_client import LocalResearchClient
from d2d.ai.shared_client import SharedClient,cumulative_allowance
from d2d.implementation import fingerprint
from d2d.net import Fetcher,Recorder
from d2d.research_agent import investigate,LIMITS
from d2d.snapshots import atomic_write,pinned_pair,url_base,preserve
from grade_independent_discovery import read_sealed
from run_independent_discovery import save

class Pool(Fetcher):
    """Only open raw captures by URL requested by the running policy."""
    def __init__(self,*args,corpus,**kw):
        super().__init__(*args,**kw);self.corpus=corpus
    def pin(self,url,sha=None):
        for d in self.corpus:
            try:
                base=url_base(d,url);h=sha or json.loads(base.with_suffix('.json').read_bytes())['sha256']
                body,meta,_=pinned_pair(d,url,h)
                target=url_base(self.cache_dir,url)
                preserve(target,body,meta);atomic_write(target.with_suffix('.body'),body);save(target.with_suffix('.json'),meta)
                return body,meta
            except (ValueError,TypeError,OSError,KeyError):continue
        return None
    def _read_cache(self,url):
        return super()._read_cache(url) or self.pin(url)

def run(a, *, model_client=None):
    started=time.monotonic()
    src=a.capture; out=a.out;out.mkdir(parents=True,exist_ok=False)
    pred=read_sealed(src/'predictions.json',(src/'predictions.sha256').read_text().strip())
    prot=read_sealed(src/'protocol.json',pred['protocol_sha256'])
    reg=json.loads((src/'issuer-registry.json').read_bytes())
    if prot.get('registry_sha256'):
        if batch_audit.digest(reg)!=prot['registry_sha256']:raise ValueError('changed origin registry')
    elif (set(reg)!=set(prot['source_registry']) or
          any(r!=({'ir_home':prot['source_registry'][t][1]} if prot['source_registry'][t][1] else {}) for t,r in reg.items())):
        raise ValueError('origin differs from the original baseline protocol')
    universe=prot['tickers'];rows={r['ticker']:r for r in pred['rows']}
    syms=a.symbols.read_text().split() if a.symbols else universe
    if not syms or len(set(syms))!=len(syms) or set(syms)-set(universe):raise ValueError('invalid comparison scope')
    base=[src/'snapshots',*a.extra_corpus];cache=out/'snapshots';cache.mkdir()
    if model_client is not None and a.local_model:
        raise ValueError('choose exactly one model transport')
    transport=model_client if model_client is not None else LocalResearchClient(a.local_model) if a.local_model else None
    source_has_agent=bool(prot.get('research_policy') and prot['research_policy']!='baseline')
    cap=a.max_model_calls if a.max_model_calls is not None else prot['model_calls_cap']
    tokens=a.max_model_tokens if a.max_model_tokens is not None else prot['model_token_cap']
    if min(cap,tokens)<0:raise ValueError('negative comparison budget')
    limits=prot.get('research_limits',LIMITS);network='live' if a.fill_missing else 'replay'
    save(out/'protocol.json',dict(input_sha256=(src/'predictions.sha256').read_text().strip(),implementation=fingerprint(),
        mode=a.policy,network=network,universe=syms,window=prot['window'],limits=limits,model=getattr(transport,'model_id',None),
        raw_corpus=[str(x.resolve()) for x in base],source_has_agent=source_has_agent,
        planner_allocation='cumulative_per_security',model_call_cap=cap if transport else 0,model_token_cap=tokens if transport else 0))
    index=Pool(cache,Recorder('comparison-index'),mode=network,content_parse=False,allowed_hosts={'api.gdeltproject.org'},
               corpus=base,timeout=6) if prot.get('search_index')=='gdelt' else None
    records=[]
    for position,t in enumerate(syms,1):
        model=(SharedClient(out/'budget.sqlite',transport,cumulative_allowance((cap*2+1)//3,position,len(syms)),
                        cumulative_allowance(tokens*2//3,position,len(syms))) if transport else None)
        old=read_sealed(src/'issuers'/f'{t}.json',rows[t]['evidence_log_sha256'])['securities'][0]
        if source_has_agent:
            init=read_sealed(src/'initial'/f'{t}.json',(src/'initial'/f'{t}.sha256').read_text().strip())
            with closing(sqlite3.connect(f"file:{src/'case-journals'/(t+'.sqlite')}?mode=ro",uri=True)) as db:
                prior=batch_audit.read(db)
            if (prior['head']!=old['research_agent']['audit_head'] or
                prior['entries'][0]['definition']['input_sha256']!=batch_audit.digest(init['securities'][0])):
                raise ValueError('initial observations do not match sealed run')
        else:init=read_sealed(src/'issuers'/f'{t}.json',rows[t]['evidence_log_sha256'])
        rec=Recorder('comparison');fs={}
        for u in [reg[t].get('ir_home'),*reg[t].get('official_archives',[])]:
            if not u:continue
            host=urlsplit(u).netloc
            f=Pool(cache,rec,mode=network,allowed_hosts={host},corpus=base,timeout=6,content_parse=True);fs[host]=f
            txt,meta=f.robots._paths(host)
            for file in (txt,meta):
                from_path=src/'robots'/file.name
                if from_path.is_file():atomic_write(file,from_path.read_bytes())
            if meta.is_file() and txt.is_file():
                info=json.loads(meta.read_bytes());body=txt.read_text()
                from d2d.robots import looks_like_policy
                state=info.get('state')
                if info.get('host')==host:
                    f.robots._apply(host,body,'not_a_policy' if state=='parsed' and not looks_like_policy(body,info.get('content_type')) else state)
            for name in ('archive_pages','dated_articles'):
                for page in init['securities'][0]['ir'].get(name,[]):f.pin(page['url'],page['sha256'])
        result=investigate(init,entry=reg[t],fetchers=fs,mode=a.policy,model=model,limits=limits,
                            db_path=out/'case-journals'/f'{t}.sqlite',index_fetcher=index)
        save(out/'issuers'/(t+'.json'),result)
        row=result['securities'][0];state=row['research_agent']
        records.append(dict(ticker=t,initial=state['initial_candidates'],added=state['added_candidates'],
                       actions=state['actions'],model_selections=state['model_selections'],
                       missing_counterfactual_snapshots=sum(x.get('outcome')=='NO_SNAPSHOT' and x.get('step','').startswith('research_') for x in row['attempts']),
                       candidates=[[c['url'],c['sha256']] for c in row['candidates']],audit_head=state['audit_head']))
    result=dict(cases=len(records),wall_seconds=round(time.monotonic()-started,2),initial=sum(x['initial'] for x in records),added=sum(x['added'] for x in records),
                actions=sum(x['actions'] for x in records),model_selections=sum(x['model_selections'] for x in records),
                missing_snapshots=sum(x['missing_counterfactual_snapshots'] for x in records),rows=records)
    sha=save(out/'comparison.json',result);atomic_write(out/'comparison.sha256',(sha+'\n').encode())
    print(json.dumps({k:v for k,v in result.items() if k!='rows'}))
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--capture',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True);p.add_argument('--policy',choices=['rules','agent'],required=True)
    p.add_argument('--local-model');p.add_argument('--symbols',type=Path);p.add_argument('--extra-corpus',action='append',type=Path,default=[])
    p.add_argument('--max-model-calls',type=int);p.add_argument('--max-model-tokens',type=int)
    p.add_argument('--fill-missing',action='store_true');run(p.parse_args())
