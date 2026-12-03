"""Run bounded US common-stock dividend research without event URLs, labels or shared snapshots."""
import argparse
from collections import Counter
from datetime import date, datetime, timezone, timedelta
from zoneinfo import ZoneInfo
import hashlib
import fcntl
import sqlite3
from contextlib import closing
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from d2d import us_batch, batch_audit
from d2d.research_agent import investigate, LIMITS as RESEARCH_LIMITS
from d2d.research_resolution import build_cases,publish_research_states
from d2d.ai.shared_client import SharedClient,cumulative_allowance
from d2d.ai.local_client import LocalResearchClient
from d2d.ai.config import configure
from d2d.discovery_isolation import isolated_inputs
from d2d.implementation import fingerprint
from d2d.net import Fetcher, Recorder
from d2d.snapshots import atomic_write
from d2d.us_discovery import discover
from d2d.us_review import enqueue_discovery, setup
from d2d.us_store import connect

LIMITS = dict(max_filings=3, max_docs=2, max_ir_links=3, max_ir_pages=2, max_archive_pages=1)

def save(path, value):
    data = json.dumps(value, indent=2, sort_keys=True, default=str, ensure_ascii=False).encode()
    atomic_write(path, data)
    return hashlib.sha256(data).hexdigest()

def reference_data(symbols_path, registry):
    symbols = symbols_path.read_text().split() if isinstance(symbols_path,Path) else list(symbols_path)
    if (not symbols or len(set(symbols)) != len(symbols) or
            any(not re.fullmatch(r'[A-Z][A-Z0-9.-]{0,11}', t) for t in symbols)):
        raise ValueError('expected unique stock symbols')
    registry = registry or (symbols_path.parent if isinstance(symbols_path,Path) else ROOT/'data/security_master')
    from d2d.security_master import defaults
    builtin,builtin_homes=defaults()
    identities, archives = registry/'watchlist.json', registry/'ir.json'
    ciks = json.loads(identities.read_bytes())['issuers'] if identities.exists() else {}
    ciks=builtin|ciks
    homes = builtin_homes|(json.loads(archives.read_bytes()) if archives.exists() else {})
    ids, entry = {}, {}
    for t in symbols:
        url = homes.get(t,{}).get('ir_home')
        if url:
            parts = urlsplit(url)
            if parts.scheme != 'https' or not parts.hostname or parts.username or parts.password:
                raise ValueError('invalid registered issuer origin')
        if t in ciks and (type(ciks[t]) not in (str,int) or int(ciks[t]) < 1):
            raise ValueError('invalid registered CIK')
        ids[t] = int(ciks[t]) if t in ciks else None  # discover() resolves missing identities through EDGAR
        entry[t] = {'ir_home':url} if url else {}
        extra=homes.get(t,{}).get('official_archives',[])
        if not isinstance(extra,list) or len(extra)>5:raise ValueError('invalid alternate archive registry')
        for item in extra:
            parts=urlsplit(item)
            if parts.scheme!='https' or not parts.hostname or parts.username or parts.password:
                raise ValueError('invalid registered alternate archive')
        if extra:entry[t]['official_archives']=extra
    return ids, entry

def run(a):
    if getattr(a,'query','window')=='latest-known':
        a.end=a.end or (datetime.now(ZoneInfo('America/New_York')).date()-timedelta(days=1))
        if not 1<=a.lookback_days<=366:raise ValueError('lookback must be 1..366 days')
        a.start=a.start or a.end-timedelta(days=a.lookback_days-1)
    if a.start is None or a.end is None or a.start > a.end:raise ValueError('missing or reversed disclosure window')
    model, cfg = (None, {'configuration':'disabled'})
    tag=getattr(a,'local_model',None)
    if tag:
        if a.model=='off' or a.model_env:raise ValueError('select one model configuration')
        model,cfg=LocalResearchClient(tag),{'configuration':'ready_local'}
    elif a.model != 'off':
        private = ROOT/'.env.ca-evidence'
        model, cfg = configure(a.model_env or (private if private.is_file() else None))
        if a.model == 'required' and not model: raise ValueError('model configuration incomplete')
    ledger = model.usage_store.path if model else None
    with isolated_inputs(ROOT, a.out, ledger):
        return _capture(a, model, cfg)

def _capture(a, model, cfg):
    ids, entry = reference_data(a.symbols, a.registry)
    root = a.out.resolve()
    resume=getattr(a,'resume',False)
    root.mkdir(parents=True, exist_ok=resume)
    with (root/'worker.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        if resume and not (root/'protocol.json').is_file() and any(x.name!='worker.lock' for x in root.iterdir()):
            raise ValueError('cannot resume a directory without an original protocol')
        return _work(a,model,cfg,ids,entry,root,resume)

def _work(a,model,cfg,ids,entry,root,resume):
    start = datetime.now(timezone.utc)
    cache = root/'snapshots'
    corpus=getattr(a,'raw_replay_sha256',None)
    cache.mkdir(exist_ok=resume or bool(corpus))
    def fetcher(**kwargs):
        f=Fetcher(cache,rec,mode='replay' if corpus else 'live',**kwargs)
        if corpus:
            from d2d.robots import looks_like_policy
            for host in kwargs.get('allowed_hosts',set()):
                txt,meta=f.robots._paths(host)
                if not meta.is_file() or not txt.is_file():continue
                m=json.loads(meta.read_bytes());body=txt.read_text();state=m.get('state')
                if m.get('host')==host:
                    f.robots._apply(host,body,'not_a_policy' if state=='parsed' and not looks_like_policy(body,m.get('content_type')) else state)
        return f
    policy=getattr(a,'research_policy','agent')
    max_calls=getattr(a,'max_model_calls',5);max_tokens=getattr(a,'max_model_tokens',24000)
    if min(max_calls,max_tokens)<0:raise ValueError('negative model budget')
    actions=getattr(a,'max_research_actions',RESEARCH_LIMITS['max_actions'])
    limits={**RESEARCH_LIMITS,'max_actions':actions}
    definition = dict(query=getattr(a,'query','window'),window=[str(a.start), str(a.end)], tickers=list(ids),
                    source_registry={t:[ids[t],entry[t].get('ir_home')] for t in ids},registry_sha256=batch_audit.digest(entry),
                    isolation_sha256=hashlib.sha256((ROOT/'d2d/discovery_isolation.py').read_bytes()).hexdigest(),
                    limits=LIMITS,search_index=getattr(a,"search_index","issuer"),research_policy=policy,research_limits=limits,
                    planner_allocation='cumulative_per_security',model_configuration=cfg.get('configuration'),
                    live_model_id=model.model_id if model else None, model_calls_cap=max_calls, model_token_cap=max_tokens,
                    acquisition='frozen raw source replay' if corpus else 'fresh live official sources', implementation_sha256=fingerprint(),
                    runner_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    if corpus:definition['raw_corpus_sha256']=corpus
    if resume and (root/'protocol.json').exists():
        sealed=json.loads((root/'protocol.json').read_bytes())
        if {k:v for k,v in sealed.items() if k!='started'}!=definition:raise ValueError('resume protocol mismatch')
        start=datetime.fromisoformat(sealed['started'])
        protocol_sha=hashlib.sha256((root/'protocol.json').read_bytes()).hexdigest()
        if (root/'predictions.sha256').exists():
            data=(root/'predictions.json').read_bytes()
            if (hashlib.sha256(data).hexdigest()!=(root/'predictions.sha256').read_text().strip()
                    or json.loads(data)['protocol_sha256']!=protocol_sha):raise ValueError('sealed results mismatch')
            print(json.dumps(json.loads(data)['summary']));return
    else:
        protocol_sha = save(root/'protocol.json',dict(definition,started=start.isoformat()))
    worker=SharedClient(root/'model-budget.sqlite',model,max_calls,max_tokens) if model else None
    save(root/'issuer-registry.json', entry)
    rec = Recorder('independent-us-discovery')
    sec = fetcher(allowed_hosts={'www.sec.gov','data.sec.gov'}, timeout=6,content_parse=True)
    index=fetcher(allowed_hosts={'api.gdeltproject.org'},timeout=6,content_parse=False) if getattr(a,'search_index','issuer')=='gdelt' else None
    manifests = []
    with connect(root/'events.sqlite') as db:
        setup(db)
        for pos,t in enumerate(ids,1):  # serial SEC requests share the rate limiter and robots decisions
            home = entry[t].get('ir_home')
            ir = fetcher(allowed_hosts={urlsplit(home).hostname},timeout=6,content_parse=True) if home else None
            captures=root/'initial'/f'{t}.json'
            journal=root/'case-journals'/f'{t}.sqlite'
            initial = len(rec.attempts)
            try:
                if resume and captures.with_suffix('.sha256').is_file() and not captures.is_file():raise RuntimeError('sealed initial capture is missing')
                if resume and captures.exists() and not captures.with_suffix('.sha256').is_file():
                    captures.rename(captures.with_suffix('.unsealed-'+str(datetime.now(timezone.utc).timestamp())))
                if resume and captures.exists():
                    data=captures.read_bytes()
                    if hashlib.sha256(data).hexdigest()!=captures.with_suffix('.sha256').read_text().strip():raise RuntimeError('initial capture modified')
                    result=json.loads(data)
                else:
                    result = discover(sec,[t],a.start,a.end,issuer_registry=entry,registered_ciks=ids,ir_fetcher=ir,**LIMITS)
            except (OSError,ValueError,KeyError,IndexError) as e:
                from dataclasses import asdict
                result = dict(start=str(a.start),end=str(a.end),securities=[dict(ticker=t,
                    sec={'status':'discovery_failed'},ir={'status':'scope_unknown'},review_leads=[],candidates=[],
                    attempts=[asdict(x) for x in rec.attempts[initial:]],error_type=type(e).__name__)],candidate_count=0)
            if not home:
                result['securities'][0]['ir']['unresolved_navigation'] = True
            result['mode']='monitor-capture'
            if not captures.exists() or not resume:
                sha=save(captures,result);atomic_write(captures.with_suffix('.sha256'),(sha+'\n').encode())
            if policy!='baseline':
                planner=SharedClient(root/'model-budget.sqlite',model,cumulative_allowance((max_calls*2+1)//3,pos,len(ids)),
                                     cumulative_allowance(max_tokens*2//3,pos,len(ids))) if model else None
                fs={urlsplit(home).netloc:ir} if home else {}
                for alt in entry[t].get('official_archives',[]):
                    host=urlsplit(alt).netloc
                    if host not in fs:fs[host]=fetcher(allowed_hosts={host},timeout=6,content_parse=True)
                result=investigate(result,entry=entry[t],fetchers=fs,db_path=journal,mode=policy,model=planner,limits=limits,index_fetcher=index)
            save(root/'issuers'/f'{t}.json',result)
            enqueue_discovery(db,result)
            manifests.append(result)
    batch = root/'research.sqlite'
    us_batch.initialize(batch,ids,str(a.start),str(a.end),[cache],manifests=manifests,
                        issuer_registry=root/'issuer-registry.json',live_model_id=model.model_id if model else None)
    work = us_batch.run(batch,max_jobs=len(ids)+len(ids)*(LIMITS['max_filings']*LIMITS['max_docs']+LIMITS['max_ir_links'])+10,
                        max_seconds=300,total_model_calls=max_calls if model else 0,total_model_tokens=max_tokens if model else 0,
                        model_client=worker)
    research = us_batch.report(batch)
    research_sha = save(root/'research.json',research)
    rows = [r['securities'][0] for r in manifests]
    provisional=build_cases(rows,research,cache,[str(a.start),str(a.end)],model=worker)
    with connect(root/'events.sqlite') as db:cases=publish_research_states(db,provisional)
    case_sha=save(root/'case-results.json',cases)
    elapsed=(datetime.now(timezone.utc)-start).total_seconds()
    agents=[r['research_agent'] for r in rows if 'research_agent' in r]
    usage=worker.usage() if worker else []
    context_calls=sum(bool((d.get('context_assessment') or {}).get('called')) for c in cases for d in c['documents'])
    summary = dict(case_states=dict(Counter(c['state'] for c in cases)),context_calls=context_calls,research_policy=policy,initial_candidates=sum(r['initial_candidates'] for r in agents) if agents else sum(len(r['candidates']) for r in rows),
                   new_candidate_documents=sum(r['added_candidates'] for r in agents),research_actions=sum(r['actions'] for r in agents),
                   planner_calls=sum(r['planner_calls'] for r in agents),model_selected_actions=sum(r['model_selections'] for r in agents),
                   shared_model_usage=usage,document_model_calls=research['real_model_calls'],tickers=len(ids),tickers_with_candidates=sum(bool(r['candidates']) for r in rows),
                   candidates=sum(len(r['candidates']) for r in rows), review_leads=sum(len(r['review_leads']) for r in rows),
                   issuer_status=dict(Counter(r['ir']['status'] for r in rows)),wall_seconds=round(elapsed,2),
                   model_configuration=cfg['configuration'],real_model_calls=sum(u['calls'] for u in usage),
                   batch_outcomes=research['summary']['discovery_outcomes'],work_slice=work)
    digest = save(root/'predictions.json',dict(protocol_sha256=protocol_sha,research_sha256=research_sha,case_results_sha256=case_sha,
                   summary=summary,rows=[dict(ticker=r['ticker'],candidates=r['candidates'],
                   review_leads=r['review_leads'],evidence_log_sha256=hashlib.sha256((root/'issuers'/f"{r['ticker']}.json").read_bytes()).hexdigest()) for r in rows]))
    atomic_write(root/'predictions.sha256',(digest+'\n').encode())
    print(json.dumps(summary))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    inputs=p.add_mutually_exclusive_group(required=True);inputs.add_argument('--symbols',type=Path)
    inputs.add_argument('--ticker',dest='tickers',action='append',help='repeat for a list of symbols')
    p.add_argument('--query',choices=('window','latest-known'),default='window')
    p.add_argument('--lookback-days',type=int,default=90)
    p.add_argument('--registry',type=Path,help='issuer identity and IR directory; defaults to the symbols directory')
    p.add_argument('--start',type=date.fromisoformat)
    p.add_argument('--end',type=date.fromisoformat)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--model',choices=('auto','required','off'),default='auto')
    p.add_argument('--model-env',type=Path)
    p.add_argument('--search-index',choices=('issuer','gdelt'),default='issuer')
    p.add_argument('--local-model',help='explicit installed Ollama model tag; loopback only')
    p.add_argument('--research-policy',choices=('baseline','rules','agent'),default='agent')
    p.add_argument('--max-model-calls',type=int,default=5);p.add_argument('--max-model-tokens',type=int,default=24000)
    p.add_argument('--max-research-actions',type=int,default=RESEARCH_LIMITS['max_actions'])
    p.add_argument('--resume',action='store_true')
    args=p.parse_args()
    if args.tickers:args.symbols=[t.strip().upper() for t in args.tickers]
    run(args)
