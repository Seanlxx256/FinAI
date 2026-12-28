"""Run bounded US common-stock dividend research without event URLs, labels or shared snapshots."""
import argparse
from collections import Counter
from datetime import date, datetime, timezone, timedelta
from zoneinfo import ZoneInfo
import hashlib
try:
    import fcntl
except ImportError:
    fcntl = None
import sqlite3
import time
from contextlib import closing, contextmanager
import json
import os
import signal
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from d2d import us_batch, batch_audit
from d2d.research_agent import investigate, LIMITS as RESEARCH_LIMITS
from d2d.research_resolution import build_cases,publish_research_states,review_work
from d2d.ai.shared_client import SharedClient,WEB_SEARCH_RESERVATION,cumulative_allowance
from d2d.ai.local_client import LocalResearchClient
from d2d.ai.config import configure
from d2d.discovery_isolation import isolated_inputs
from d2d.disclosure_search import BRAVE_HOST, brave_opener
from d2d.implementation import fingerprint
from d2d.net import Fetcher, Recorder, SourceAccessBatch
from d2d.snapshots import atomic_write
from d2d.research_tools import issuer_fetcher_factories
from d2d.us_discovery import discover
from d2d.disclosure_evidence import collect_listing_source
from d2d.us_review import enqueue_discovery, setup
from d2d.us_store import connect

LIMITS = dict(max_filings=3, max_docs=2, max_ir_links=3, max_ir_pages=2, max_archive_pages=1)

@contextmanager
def discovery_deadline(seconds):
    """Use the process runner's deadline on platforms without interval alarms."""
    if not hasattr(signal, "SIGALRM"):
        yield
        return

    def expire(*_args):
        raise TimeoutError("discovery deadline")

    previous = signal.signal(signal.SIGALRM, expire)
    try:
        signal.alarm(seconds)
        yield
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, previous)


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
    identities = registry/'watchlist.json'
    merged, manual_ir = registry/'ir_merged.json', registry/'ir.json'
    # Prefer the auto-discovered + reviewed registry; fall back to the manual seed.
    source = os.environ.get('CA_IR_SOURCE', 'auto')
    archives = merged if (source != 'manual' and merged.exists()) else manual_ir
    ciks = json.loads(identities.read_bytes())['issuers'] if identities.exists() else {}
    ciks=builtin|ciks
    homes=builtin_homes|(json.loads(archives.read_bytes()) if archives.exists() else {})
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
        if directory := homes.get(t,{}).get('publisher_directory'):
            from d2d.distribution_directory import allowed, DIRECTORY
            if not allowed(directory, DIRECTORY):raise ValueError('invalid registered publisher directory')
            entry[t]['publisher_directory']=directory
    return ids, entry

def _core_fields_complete(result):
    """True when discovery already resolved the dividend's core fields.

    The research loop is the expensive part (LLM planner plus many fetches);
    once a candidate states the amount and both event dates, additional research
    cannot change the answer, so it is skipped.
    """
    try:
        candidates = result["securities"][0].get("candidates") or []
    except (KeyError, IndexError):
        return False
    for candidate in candidates:
        names = {s.get("field") for s in (candidate.get("field_suggestions") or [])}
        if {"distribution_amount", "currency", "record_date", "pay_date"} <= names:
            return True
    return False


def resolve_web_search(requested, policy, model):
    """Resolve the effective web-search mode.

    "auto" (the CLI default) enables web search for the agent policy only:
    OpenAI web search when the configured model exposes a web_search_client,
    else Brave when BRAVE_SEARCH_API_KEY is set; if neither is available the
    agent fails loudly rather than silently running without search. Rules and
    baseline policies stay offline; an explicit --web-search off always wins.
    """
    requested = (requested or 'auto').lower()
    if requested == 'off':
        return 'off'
    if requested in ('openai', 'brave'):
        return requested
    if requested != 'auto':
        raise ValueError('invalid web-search mode: ' + str(requested))
    if policy != 'agent':
        return 'off'
    if model is not None and callable(getattr(model, 'web_search_client', None)):
        return 'openai'
    if os.environ.get('BRAVE_SEARCH_API_KEY', '').strip():
        return 'brave'
    raise ValueError(
        'research-policy agent enables web search by default, but no web search '
        'is configured: provide an OpenAI-compatible model with web_search_client '
        'or BRAVE_SEARCH_API_KEY, or pass --web-search off explicitly')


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
        explicit_env = all(os.environ.get(name) for name in (
            'CA_EVIDENCE_MODEL_API_KEY', 'CA_EVIDENCE_MODEL_ID', 'CA_EVIDENCE_MODEL_ENDPOINT'))
        model, cfg = configure(a.model_env or (private if private.is_file() and not explicit_env else None))
        if a.model == 'required' and not model: raise ValueError('model configuration incomplete')
    policy = getattr(a, 'research_policy', 'agent')
    a.web_search = resolve_web_search(getattr(a, 'web_search', 'off'), policy, model)
    expected=getattr(a,'expected_model',None)
    if expected and (not model or model.model_id!=expected or cfg.get('endpoint_host')!=getattr(a,'expected_model_host','api.openai.com')):
        raise ValueError('the required model or endpoint differs from the configured model')
    ledger = model.usage_store.path if model else None
    with isolated_inputs(ROOT, a.out, ledger):
        return _capture(a, model, cfg)

def _capture(a, model, cfg):
    ids, entry = reference_data(a.symbols, a.registry)
    web_search = getattr(a, 'web_search', 'off')
    web_opener = None
    if web_search != 'off' and getattr(a, 'research_policy', 'agent') == 'baseline':
        raise ValueError('web search requires an active research policy')
    if web_search == 'openai':
        if getattr(a,'raw_replay_sha256',None):
            raise ValueError('OpenAI web search requires a live search run')
        if not callable(getattr(model,'web_search_client',None)):
            raise ValueError('OpenAI web search needs the configured OpenAI model and credential')
        web_opener = model.web_search_client()
    elif web_search == 'brave':
        if not getattr(a, 'raw_replay_sha256', None):
            key = os.environ.get('BRAVE_SEARCH_API_KEY', '').strip()
            if not key:
                raise ValueError('set BRAVE_SEARCH_API_KEY before enabling Brave Search')
            web_opener = brave_opener(key)
    root = a.out.resolve()
    resume=getattr(a,'resume',False)
    root.mkdir(parents=True, exist_ok=resume)
    with (root/'worker.lock').open('a') as lock:
        if fcntl is not None:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        if resume and not (root/'protocol.json').is_file() and any(x.name!='worker.lock' for x in root.iterdir()):
            raise ValueError('cannot resume a directory without an original protocol')
        return _work(a,model,cfg,ids,entry,root,resume,web_search,web_opener)

def _work(a,model,cfg,ids,entry,root,resume,web_search,web_opener):
    start = datetime.now(timezone.utc)
    cache = root/'snapshots'
    corpus=getattr(a,'raw_replay_sha256',None)
    cache.mkdir(exist_ok=resume or bool(corpus))
    access_batch = SourceAccessBatch()

    def fetcher(**kwargs):
        f=Fetcher(cache,rec,access_batch=access_batch,mode='replay' if corpus else 'live',**kwargs)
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
    planning_trigger=getattr(a,'planning_trigger','evidence')
    research_rounds=getattr(a,'research_rounds',1)
    if not 1<=research_rounds<=10:raise ValueError('research rounds must be in 1..10')
    max_calls=getattr(a,'max_model_calls',5);max_tokens=getattr(a,'max_model_tokens',24000)
    if min(max_calls,max_tokens)<0:raise ValueError('negative model budget')
    planner_calls=getattr(a,'planner_max_calls',None)
    planner_tokens=getattr(a,'planner_max_tokens',None)
    if planner_calls is None:
        planner_calls=max_calls//2
        if web_search=='openai': planner_calls=max(planner_calls, len(ids))
    if planner_tokens is None:
        planner_tokens=max_tokens//2
        if web_search=='openai': planner_tokens=max(planner_tokens, WEB_SEARCH_RESERVATION*len(ids))
    if not (0<=planner_calls<=max_calls and 0<=planner_tokens<=max_tokens):
        raise ValueError('planner allowance must fit within the global budget')
    if web_search=='openai' and (planner_calls<len(ids) or planner_tokens<WEB_SEARCH_RESERVATION*len(ids)):
        raise ValueError(f'OpenAI discovery needs {len(ids)} planner calls and at least '
                         f'{WEB_SEARCH_RESERVATION*len(ids)} planner tokens to reserve one search per ticker')
    if getattr(a,'expected_model',None) and (policy!='agent' or planner_calls>=max_calls or planner_tokens>=max_tokens):
        raise ValueError('an expected live agent model requires a reserved document-review allowance')
    actions=getattr(a,'max_research_actions',RESEARCH_LIMITS['max_actions'])
    limits={**RESEARCH_LIMITS,'max_actions':actions,
            'max_plans':getattr(a,'max_research_plans',RESEARCH_LIMITS['max_plans']),
            'max_seconds':getattr(a,'max_research_seconds',RESEARCH_LIMITS['max_seconds']),
            'review_candidates':int(getattr(a,'review_candidates',0) or 0),
            'step_critic':int(getattr(a,'step_critic',0) or 0),
            'llm_planner':int(getattr(a,'llm_planner',0) or 0)}
    if not (0<=actions<=200 and 0<=limits['max_plans']<=200 and 0<limits['max_seconds']<=3600):
        raise ValueError('research limits exceed the supported bounds')
    discovery_limits={k:getattr(a,k,v) for k,v in LIMITS.items()}
    if any(not 1<=v<=20 for v in discovery_limits.values()):
        raise ValueError('discovery limits must be in 1..20')
    # The task contract: what a cash-dividend answer must contain. Core fields
    # are required; the rest are extracted when the source states them.
    output_schema = dict(
        family='CASH_DIVIDEND',
        required=['amount_per_share', 'announcement_date', 'record_date', 'payment_date',
                  'ex_date', 'currency'],
        optional=['board_approval_date', 'amount_basis',
                  'pre_split_amount_per_share', 'declaration_total_per_share',
                  'installment_count', 'installment_number'],
        evidence='each field quoted from the source with its span; ex_date may be derived by the audited US T+1 rule')
    target_payment_date = getattr(a, 'target_payment_date', None)
    definition = dict(query=getattr(a,'query','window'),window=[str(a.start), str(a.end)], tickers=list(ids),
                    output_schema=output_schema,
                    source_registry={t:[ids[t],entry[t].get('ir_home')] for t in ids},registry_sha256=batch_audit.digest(entry),
                    isolation_sha256=hashlib.sha256((ROOT/'d2d/discovery_isolation.py').read_bytes()).hexdigest(),
                    limits=discovery_limits,search_index=getattr(a,"search_index","issuer"),research_policy=policy,research_limits=limits,
                    planning_trigger=planning_trigger,
                    research_rounds=research_rounds,
                    planner_allocation='cumulative_per_security',model_configuration=cfg.get('configuration'),
                    planner_calls_cap=planner_calls,planner_tokens_cap=planner_tokens,
                    reserved_document_calls=max_calls-planner_calls,reserved_document_tokens=max_tokens-planner_tokens,
                    expected_model=getattr(a,'expected_model',None),
                    live_model_id=model.model_id if model else None, model_calls_cap=max_calls, model_token_cap=max_tokens,
                    acquisition='frozen raw source replay' if corpus else 'fresh live official sources', implementation_sha256=fingerprint(),
                    runner_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    if corpus:definition['raw_corpus_sha256']=corpus
    if target_payment_date is not None:definition['target_payment_date']=target_payment_date.isoformat()
    if web_search!='off':definition['web_search']=web_search
    if web_search=='openai':definition['planner_allocation']='cumulative_with_one_search_reserved_per_security'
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
    index = (fetcher(allowed_hosts={'api.gdeltproject.org'}, timeout=6, network_retries=0)
             if getattr(a, 'search_index', 'issuer') == 'gdelt' else None)
    web=fetcher(allowed_hosts={BRAVE_HOST},timeout=6,opener=web_opener) if web_search=='brave' else None
    publisher=fetcher(allowed_hosts={'www.nasdaq.com'},timeout=6,content_parse=True) if policy!='baseline' else None
    identity=fetcher(allowed_hosts={'www.nasdaq.com','www.nyse.com'},timeout=6,content_parse=True) if policy!='baseline' else None
    manifests = []
    queue_receipts = {}
    with connect(root/'events.sqlite') as db:
        setup(db)
        for pos,t in enumerate(ids,1):  # serial SEC requests share the rate limiter and robots decisions
            output=root/'issuers'/f'{t}.json'
            if resume and output.with_suffix('.sha256').exists():
                prior=output.read_bytes()
                if hashlib.sha256(prior).hexdigest()!=output.with_suffix('.sha256').read_text().strip():
                    raise RuntimeError('completed issuer manifest changed')
                result=json.loads(prior)
                queue_receipts[t] = enqueue_discovery(db,result)
                manifests.append(result)
                continue
            capture_started=time.monotonic()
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
                    # Discovery has no internal wall clock of its own; a JS-heavy
                    # issuer can otherwise spend minutes rendering pages. Bound it
                    # here and let the normal failure path record the gap.
                    with discovery_deadline(int(getattr(a, 'max_discovery_seconds', 150) or 150)):
                        result = discover(sec,[t],a.start,a.end,issuer_registry=entry,registered_ciks=ids,ir_fetcher=ir,
                                          announcement=getattr(a,'announcement_date',None),**discovery_limits)
            except (OSError,ValueError,KeyError,IndexError) as e:
                from dataclasses import asdict
                import traceback
                frames = traceback.extract_tb(e.__traceback__)
                diagnostic = {"type": type(e).__name__, "frames": [
                    {"file": Path(frame.filename).name, "line": frame.lineno, "function": frame.name}
                    for frame in frames]}
                if isinstance(e, UnicodeError):
                    diagnostic.update(encoding=e.encoding, reason=e.reason, start=e.start, end=e.end)
                print(json.dumps({"stage": "discovery_exception", "ticker": t, "diagnostic": diagnostic}), flush=True)
                result = dict(start=str(a.start),end=str(a.end),securities=[dict(ticker=t,
                    sec={'status':'discovery_failed'},ir={'status':'scope_unknown'},review_leads=[],candidates=[],
                    attempts=[asdict(x) for x in rec.attempts[initial:]],error_type=type(e).__name__,
                    error_diagnostic=diagnostic)],candidate_count=0)
            if not home:
                result['securities'][0]['ir']['unresolved_navigation'] = True
            result['mode']='monitor-capture'
            if not captures.exists() or not resume:
                sha=save(captures,result);atomic_write(captures.with_suffix('.sha256'),(sha+'\n').encode())
            if policy!='baseline':
                call_cap=cumulative_allowance(planner_calls,pos,len(ids))
                token_cap=cumulative_allowance(planner_tokens,pos,len(ids))
                web_model=None
                if web_search=='openai':
                    web_model=SharedClient(root/'model-budget.sqlite',web_opener,call_cap,token_cap)
                    call_cap=max(0,call_cap-1)
                    token_cap=max(0,token_cap-WEB_SEARCH_RESERVATION)
                planner=SharedClient(root/'model-budget.sqlite',model,call_cap,token_cap) if model else None
                fs={urlsplit(home).netloc:ir} if home else {}
                for alt in entry[t].get('official_archives',[]):
                    host=urlsplit(alt).netloc
                    if host not in fs:fs[host]=fetcher(allowed_hosts={host},timeout=6,content_parse=True)
                if directory := entry[t].get('publisher_directory'):
                    host=urlsplit(directory).netloc
                    fs[host]=fetcher(allowed_hosts={host},timeout=8,network_retries=0,content_parse=True)
                bind_linked_origin,bind_corporate_sibling=issuer_fetcher_factories(fetcher)
                seed=result
                if _core_fields_complete(result):
                    # Discovery is already final: stand the research loop down and
                    # keep the round bookkeeping fields the publish path expects.
                    result["securities"][0]["research_agent"] = {
                        "mode": policy, "rounds": research_rounds, "actions": 0, "plans": 0,
                        "initial_candidates": len(result["securities"][0].get("candidates") or []),
                        "new_documents": 0, "added_candidates": 0,
                        "planner_calls": 0, "planner_tokens": 0, "model_selections": 0,
                        "continuation": {"state": "ready", "reason": "core_fields_complete"}}
                    collect_listing_source(sec, result["securities"][0])
                    _task_ann = getattr(a, "announcement_date", None)
                    if _task_ann:
                        for _sec in result.get("securities", []):
                            for _cand in _sec.get("candidates", []):
                                _sug = [x for x in (_cand.get("field_suggestions") or [])
                                        if x.get("field") != "announcement_date"]
                                _sug.append({"field": "announcement_date", "value": str(_task_ann),
                                             "quote": "", "span": [],
                                             "extractor": "task_announcement_date_v1"})
                                _cand["field_suggestions"] = _sug
                    result["acquisition_elapsed_ms"] = round(1000 * (time.monotonic() - capture_started))
                    sha = save(output, result)
                    atomic_write(output.with_suffix(".sha256"), (sha + "\n").encode())
                    queue_receipts[t] = enqueue_discovery(db, result)
                    manifests.append(result)
                    if getattr(a, "progress", False):
                        print(json.dumps(dict(stage="issuer_captured", position=pos, total=len(ids), ticker=t,
                                              candidate_documents=result["candidate_count"],
                                              acquisition_elapsed_ms=result["acquisition_elapsed_ms"],
                                              research="skipped_complete")), flush=True)
                    continue
                continuation=False
                # The per-round budget is a slice of ONE wall-clock envelope, not a
                # fresh allowance per round. Without this a 3-round task could run
                # three full timeouts (15 minutes) before it stopped.
                slice_started=time.monotonic()
                total_seconds=int(limits.get('max_seconds') or 300)
                while True:
                    remaining=total_seconds-(time.monotonic()-slice_started)
                    if remaining<2:break
                    round_limits={**limits,'max_seconds':int(min(limits.get('max_seconds') or 300,remaining))}
                    result=investigate(seed,entry=entry[t],fetchers=fs,db_path=journal,mode=policy,model=planner,
                                       limits=round_limits,index_fetcher=index,publisher_fetcher=publisher,evidence_cache=cache,
                                       web_fetcher=web,web_model=web_model,planning_trigger=planning_trigger,continue_search=continuation,
                                       issuer_fetcher_factory=bind_linked_origin,
                                       sibling_fetcher_factory=bind_corporate_sibling,sec_fetcher=sec,identity_fetcher=identity,
                                       target_payment_date=target_payment_date)
                    checkpoint=result['securities'][0]['research_agent']
                    if checkpoint['continuation']['state']!='ready' or checkpoint['rounds']>=research_rounds:
                        break
                    continuation=True
                collect_listing_source(sec,result['securities'][0])
            # The task supplies the announcement date. A filing published a day
            # later is still the same declaration, so its date must not be
            # scored as the announcement date (WDC: filed 10-22, announced 10-21).
            _task_ann = getattr(a, 'announcement_date', None)
            if _task_ann:
                for _sec in result.get('securities', []):
                    for _cand in _sec.get('candidates', []):
                        _sug = [x for x in (_cand.get('field_suggestions') or [])
                                if x.get('field') != 'announcement_date']
                        _sug.append({"field": "announcement_date", "value": str(_task_ann),
                                     "quote": "", "span": [],
                                     "extractor": "task_announcement_date_v1"})
                        _cand['field_suggestions'] = _sug

            result['acquisition_elapsed_ms']=round(1000*(time.monotonic()-capture_started))
            sha=save(output,result)
            atomic_write(output.with_suffix('.sha256'),(sha+'\n').encode())
            queue_receipts[t] = enqueue_discovery(db,result)
            manifests.append(result)
            if getattr(a,'progress',False):
                print(json.dumps(dict(stage='issuer_captured',position=pos,total=len(ids),ticker=t,
                                      candidate_documents=result['candidate_count'],
                                      acquisition_elapsed_ms=result['acquisition_elapsed_ms'])),flush=True)
    candidate_queue_sha = save(root/'candidate-queue.json', queue_receipts)
    access_sha = save(root/'source-access.json', access_batch.report())
    batch = root/'research.sqlite'
    us_batch.initialize(batch,ids,str(a.start),str(a.end),[cache],manifests=manifests,
                        issuer_registry=root/'issuer-registry.json',live_model_id=model.model_id if model else None)
    jobs=len(ids)+2*sum(m['candidate_count'] for m in manifests)+10
    work=us_batch.run(batch,max_jobs=jobs,max_seconds=300,total_model_calls=max_calls if model else 0,
                      total_model_tokens=max_tokens if model else 0,model_client=worker)
    completed=Counter(work['jobs_completed'])
    while work['stop_reason'] in ('time_limit','job_limit') and any(work['jobs_completed'].values()):
        work=us_batch.run(batch,max_jobs=jobs,max_seconds=300,total_model_calls=max_calls if model else 0,
                          total_model_tokens=max_tokens if model else 0,model_client=worker)
        completed.update(work['jobs_completed'])
    work['jobs_completed']=dict(completed)
    research = us_batch.report(batch)
    research_sha = save(root/'research.json',research)
    rows = [r['securities'][0] for r in manifests]
    timings={}
    provisional=build_cases(rows,research,cache,[str(a.start),str(a.end)],model=worker,timings=timings)
    with connect(root/'events.sqlite') as db:
        cases=publish_research_states(db,provisional)
        queue=review_work(db)
    case_sha=save(root/'case-results.json',cases)
    queue_sha=save(root/'review-queue.json',queue)
    elapsed=(datetime.now(timezone.utc)-start).total_seconds()
    agents=[r['research_agent'] for r in rows if 'research_agent' in r]
    usage=worker.usage() if worker else []
    context_calls=sum(bool((d.get('context_assessment') or {}).get('called')) for c in cases for d in c['documents'])
    summary = dict(case_states=dict(Counter(c['state'] for c in cases)),context_calls=context_calls,research_policy=policy,initial_candidates=sum(r['initial_candidates'] for r in agents) if agents else sum(len(r['candidates']) for r in rows),
                   new_candidate_documents=sum(r['added_candidates'] for r in agents),research_actions=sum(r['actions'] for r in agents),
                   planner_calls=sum(r['planner_calls'] for r in agents),model_selected_actions=sum(r['model_selections'] for r in agents),
                   shared_model_usage=usage,document_model_calls=research['real_model_calls'],tickers=len(ids),tickers_with_candidates=sum(bool(r['candidates']) for r in rows),
                   planner_calls_cap=planner_calls, reserved_document_calls=max_calls-planner_calls,
                   navigation_and_read_actions=dict(sum((Counter(x.get('actions_by_type',{})) for x in agents),Counter())),
                   continuation=dict(Counter(x.get('continuation',{}).get('state','unknown') for x in agents)),
                   attributed_release_leads=sum(len(r.get('attributed_release_leads',[])) for r in rows),
                   review_queue=dict(Counter(item['kind'] for item in queue)),
                   candidates=sum(len(r['candidates']) for r in rows), review_leads=sum(len(r['review_leads']) for r in rows),
                   issuer_status=dict(Counter(r['ir']['status'] for r in rows)),wall_seconds=round(elapsed,2),
                   model_configuration=cfg['configuration'],real_model_calls=sum(u['calls'] for u in usage),
                   batch_outcomes=research['summary']['discovery_outcomes'],work_slice=work)
    digest = save(root/'predictions.json',dict(protocol_sha256=protocol_sha,research_sha256=research_sha,case_results_sha256=case_sha,
                   review_queue_sha256=queue_sha,candidate_queue_sha256=candidate_queue_sha,
                   source_access_sha256=access_sha,case_build_elapsed_ms=timings,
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
    p.add_argument('--target-payment-date', type=date.fromisoformat,
                   help='Find disclosures for this exact planned payment within the publication window')
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--model',choices=('auto','required','off'),default='auto')
    p.add_argument('--model-env',type=Path)
    p.add_argument('--expected-model',help='fail unless this exact model is configured')
    p.add_argument('--expected-model-host', default='api.openai.com',
                   help='expected model API hostname')
    p.add_argument('--search-index',choices=('issuer','gdelt'),default='issuer')
    p.add_argument('--web-search',choices=('auto','off','openai','brave'),default='auto',
                   help='web search fallback: auto (default: enabled for agent when a web-search-capable model or BRAVE_SEARCH_API_KEY is available; off for rules/baseline), off, openai, or brave')
    p.add_argument('--local-model',help='explicit installed Ollama model tag; loopback only')
    p.add_argument('--research-policy',choices=('baseline','rules','agent'),default='agent')
    p.add_argument('--planning-trigger',choices=('evidence','menu'),default='evidence')
    p.add_argument('--max-model-calls',type=int,default=5);p.add_argument('--max-model-tokens',type=int,default=24000)
    p.add_argument('--planner-max-calls',type=int);p.add_argument('--planner-max-tokens',type=int)
    p.add_argument('--max-research-actions',type=int,default=RESEARCH_LIMITS['max_actions'])
    p.add_argument('--max-research-seconds',type=int,default=RESEARCH_LIMITS['max_seconds'])
    p.add_argument('--max-research-plans',type=int,default=RESEARCH_LIMITS['max_plans'])
    p.add_argument('--review-candidates',type=int,default=0,
                   help='1 = let the model confirm or replace each extractor candidate')
    p.add_argument('--step-critic',type=int,default=0,
                   help='1 = review every step and record the verdict in the audit trail')
    p.add_argument('--llm-planner',type=int,default=0,
                   help='1 = the model chooses every step (its reasoning is the audit trail)')
    for key,value in LIMITS.items():p.add_argument('--'+key.replace('_','-'),type=int,default=value)
    p.add_argument('--progress',action='store_true')
    p.add_argument('--max-discovery-seconds',type=int,default=150,
                   help='wall-clock cap on the discovery phase of one ticker')
    p.add_argument('--announcement-date',default=None,
                   help='the task announcement date (YYYY-MM-DD); enables archive index lookup')
    p.add_argument('--research-rounds',type=int,default=3,help='run up to this many slices while untried permitted actions remain')
    p.add_argument('--resume',action='store_true')
    args=p.parse_args()
    if args.tickers:args.symbols=[t.strip().upper() for t in args.tickers]
    run(args)
