"""Single-worker durable polling of US disclosure windows."""
from contextlib import closing
from datetime import date, datetime, timedelta
try:
    import fcntl
except ImportError:
    fcntl = None
import json
from pathlib import Path
import sqlite3
import time
from zoneinfo import ZoneInfo

from .net import Fetcher, Recorder, SourceAccessBatch
from urllib.parse import urlsplit
from .sources.issuer import load_registry
from .us_discovery import discover, live_sec_fetcher
from .disclosure_evidence import collect_listing_source
from . import us_batch
from .batch_audit import digest
from .implementation import fingerprint
from .research_agent import investigate as research_window
from .research_resolution import build_cases,current_cases,publish_research_states
from .research_tools import issuer_fetcher_factories
from .us_review import enqueue_discovery, setup
from .us_store import connect, _json

_SCHEMA = """
CREATE TABLE IF NOT EXISTS watch(ticker TEXT PRIMARY KEY, next_day TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS watch_change(seq INTEGER PRIMARY KEY, ticker TEXT NOT NULL, active INTEGER NOT NULL, at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS job(ticker TEXT, day TEXT, state TEXT NOT NULL DEFAULT 'pending',
 tries INTEGER NOT NULL DEFAULT 0, due REAL NOT NULL DEFAULT 0, PRIMARY KEY(ticker,day));
CREATE TABLE IF NOT EXISTS research_slice(batch TEXT PRIMARY KEY,at REAL,error TEXT);
CREATE TABLE IF NOT EXISTS research_cost(batch TEXT PRIMARY KEY, version TEXT, calls INTEGER, tokens INTEGER);
CREATE TABLE IF NOT EXISTS discovery_configuration(ticker TEXT PRIMARY KEY, signature TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS research(ticker TEXT, day TEXT, number INTEGER, batch TEXT UNIQUE,
 state TEXT NOT NULL, PRIMARY KEY(ticker,day,number));
CREATE TABLE IF NOT EXISTS attempt(ticker TEXT, day TEXT, number INTEGER, started REAL NOT NULL,
 finished REAL, report TEXT, cache TEXT, PRIMARY KEY(ticker,day,number));
"""

_RUNNABLE = ("pending","continuation_ready","waiting_sources")

def _continuation_delay(state,number):
    if state=="continuation_ready":
        return 30
    if state=="waiting_sources":
        return min(86400,120*2**min(number-1,10))
    return 0

def _previous_search(db,ticker,day,number,configuration):
    row=db.execute("SELECT cache,report FROM attempt WHERE ticker=? AND day=? AND number=?",
                   (ticker,day,number-1)).fetchone()
    if not row or not row[1]:
        return None
    receipt=json.loads(row[1])
    if receipt.get("search_configuration")!=configuration or not receipt.get("discovery_seed"):
        return None
    cache=Path(row[0])
    if (receipt.get("continuation",{}).get("state")=="ready" or receipt.get("reason")=="worker_interrupted"
        ) and (cache.parent/"research-actions.sqlite").is_file():
        return cache,receipt["discovery_seed"]
    return None


def tick(root, tickers, start, *, through=None, max_jobs=10, registry=None, model=None, model_calls=0, model_tokens=0,
         registry_path=None, registered_ciks=None, research_policy="agent", search_index="issuer", web_search="off"):
    root = Path(root).resolve()
    root.mkdir(parents=True, exist_ok=True)
    from .ai.shared_client import SharedClient, WEB_SEARCH_RESERVATION
    if (min(model_calls,model_tokens)<0 or research_policy not in ('baseline','rules','agent')
            or search_index not in ('issuer','gdelt') or web_search not in ('off','openai')):
        raise ValueError('invalid monitor policy or budget')
    if model and not isinstance(model,SharedClient):
        model=SharedClient(root/'model-ledger.sqlite',model,model_calls,model_tokens)
    planner=None
    if model and model_calls and model_tokens:
        planner=SharedClient(model.path,model.client,min(model.calls,model_calls//2),min(model.tokens,model_tokens//2))
    web_model=None
    if web_search=='openai':
        if (research_policy=='baseline' or not planner or planner.calls<1 or planner.tokens<WEB_SEARCH_RESERVATION
                or not callable(getattr(planner.client,'web_search_client',None))):
            raise ValueError('monitor OpenAI search needs a live OpenAI model, an active research policy and a funded search reservation')
        web_model=SharedClient(planner.path,planner.client.web_search_client(),planner.calls,planner.tokens)
    yesterday = datetime.now(ZoneInfo("America/New_York")).date() - timedelta(days=1)
    end = through or yesterday
    if max_jobs < 1 or start > end or end > yesterday or not tickers:
        raise ValueError("provide a nonempty universe and completed US calendar days")
    def configuration_for(ticker):
        return digest([(registry or {}).get(ticker,{}),(registered_ciks or {}).get(ticker),
                       research_policy,search_index,web_search,fingerprint(),getattr(planner,'model_id',None),
                       getattr(planner,'calls',None),getattr(planner,'tokens',None)])

    with (root / "worker.lock").open("a") as lock, closing(sqlite3.connect(root / "monitor.sqlite")) as db:
        if fcntl is not None:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        db.executescript(_SCHEMA)
        with db:
            db.execute("CREATE TABLE IF NOT EXISTS settings(id INTEGER PRIMARY KEY,model TEXT)")
            desired_model = model.model_id if model else ""
            db.execute("INSERT OR IGNORE INTO settings VALUES (1,?)",(desired_model,))
            if db.execute("SELECT model FROM settings WHERE id=1").fetchone()[0] != desired_model:
                raise ValueError("monitor model changed; use a separate root")
            if "active" not in {r[1] for r in db.execute("PRAGMA table_info(watch)")}:
                db.execute("ALTER TABLE watch ADD COLUMN active INTEGER NOT NULL DEFAULT 1")
            requested = set(tickers)
            active = {r[0] for r in db.execute("SELECT ticker FROM watch WHERE active=1")}
            db.executemany("INSERT INTO watch_change(ticker,active,at) VALUES (?,?,?)",
                           [(t,int(t in requested),time.time()) for t in sorted(active ^ requested)])
            db.executemany("UPDATE watch SET active=0 WHERE ticker=?", [(t,) for t in active-requested])
            for ticker in sorted(requested):
                db.execute("INSERT OR IGNORE INTO watch(ticker,next_day) VALUES (?,?)", (ticker, start.isoformat()))
                signature=configuration_for(ticker)
                prior=db.execute("SELECT signature FROM discovery_configuration WHERE ticker=?",(ticker,)).fetchone()
                if prior and prior[0]!=signature:
                    db.execute("""UPDATE job SET state='pending',due=0 WHERE ticker=?
                                  AND state IN ('waiting_sources','continuation_ready')""",(ticker,))
                db.execute("INSERT OR REPLACE INTO discovery_configuration VALUES (?,?)",(ticker,signature))
                cursor = date.fromisoformat(db.execute("SELECT next_day FROM watch WHERE ticker=?", (ticker,)).fetchone()[0])
                # Materialize a bounded catch-up horizon per issuer; the durable cursor
                # advances only for days actually enqueued.
                slice_end = min(end,cursor+timedelta(days=29))
                while cursor <= slice_end:
                    db.execute("INSERT OR IGNORE INTO job(ticker,day) VALUES (?,?)", (ticker,cursor.isoformat()))
                    cursor += timedelta(days=1)
                db.execute("UPDATE watch SET active=1,next_day=? WHERE ticker=?", (cursor.isoformat(),ticker))
            # A released OS lock proves the former worker exited. A GET may be safely retried.
            db.execute("""UPDATE attempt SET finished=?,report=json_set(coalesce(report,'{}'),'$.reason','worker_interrupted')
                          WHERE finished IS NULL""",(time.time(),))
            db.execute("UPDATE job SET state='pending',due=? WHERE state='running'",(time.time(),))
            # Earlier releases stopped discovery after three attempts. Those windows
            # remain open and now use the same cooled-down source retry as new work.
            db.execute("UPDATE job SET state='waiting_sources',due=max(due,?) WHERE state='needs_review'",
                       (time.time()+120,))
        access_batch = SourceAccessBatch()
        index_recorder=Recorder("monitor-search-index")
        index_fetcher=(Fetcher(root/"search-index"/"snapshots",index_recorder,mode="live",allowed_hosts={"api.gdeltproject.org"},
                        timeout=6,content_parse=False,access_batch=access_batch) if search_index=="gdelt" else None)
        for _ in range(max_jobs):
            row = db.execute("""SELECT ticker,day,tries FROM job WHERE state IN (?,?,?) AND due<=?
                              AND ticker IN (SELECT ticker FROM watch WHERE active=1)
                              ORDER BY due,tries,day,ticker LIMIT 1""", (*_RUNNABLE,time.time())).fetchone()
            if not row:
                break
            ticker,day,tries = row
            number = tries+1
            attempt_root=root/"captures"/day/str(number)/ticker
            entry=(registry or {}).get(ticker,{})
            configuration=configuration_for(ticker)
            previous=_previous_search(db,ticker,day,number,configuration)
            cache,seed=previous or (attempt_root/"snapshots",None)
            report={"search_configuration":configuration}
            with db:
                db.execute("UPDATE job SET tries=?,state='running' WHERE ticker=? AND day=?", (number,ticker,day))
                db.execute("INSERT INTO attempt(ticker,day,number,started,cache) VALUES (?,?,?,?,?)",
                           (ticker,day,number,time.time(),str(cache)))
            try:
                recorder = Recorder("us-monitor")
                ir_fetcher = None
                if entry.get("ir_home"):
                    home = urlsplit(entry["ir_home"])
                    if home.scheme != "https" or not home.hostname:
                        raise ValueError("approved issuer homepage must use HTTPS")
                    ir_fetcher = Fetcher(cache,recorder,
                                         allowed_hosts={home.hostname},content_parse=True,access_batch=access_batch)
                sec_fetcher = live_sec_fetcher(cache, recorder, access_batch=access_batch)
                seed = seed or discover(sec_fetcher, [ticker],
                                    date.fromisoformat(day)-timedelta(days=1), date.fromisoformat(day),
                                    issuer_registry=registry, ir_fetcher=ir_fetcher, registered_ciks=registered_ciks, max_archive_pages=4)
                captured=seed
                if research_policy!="baseline":
                    report["discovery_seed"]=seed
                    with db:
                        db.execute("UPDATE attempt SET report=? WHERE ticker=? AND day=? AND number=?",
                                   (_json(report),ticker,day,number))
                    fs={home.netloc:ir_fetcher} if ir_fetcher else {}
                    for u in entry.get("official_archives",[]):
                        host=urlsplit(u).netloc
                        if host and host not in fs:fs[host]=Fetcher(cache,recorder,allowed_hosts={host},timeout=6,content_parse=True,access_batch=access_batch)
                    def source_fetcher(**kwargs):
                        return Fetcher(cache,recorder,access_batch=access_batch,**kwargs)
                    linked_fetcher,confirmed_fetcher=issuer_fetcher_factories(source_fetcher)
                    captured=research_window(captured,entry=entry,fetchers=fs,db_path=cache.parent/"research-actions.sqlite",
                                             mode=research_policy,model=planner,index_fetcher=index_fetcher,evidence_cache=cache,
                                             continue_search=bool(previous),
                                             issuer_fetcher_factory=linked_fetcher,sibling_fetcher_factory=confirmed_fetcher,
                                             sec_fetcher=sec_fetcher,web_model=web_model,
                                             identity_fetcher=source_fetcher(allowed_hosts={"www.nasdaq.com","www.nyse.com"},
                                                                            timeout=6,content_parse=True),
                                             publisher_fetcher=source_fetcher(allowed_hosts={"www.nasdaq.com"},
                                                                       timeout=6,content_parse=True))
                    collect_listing_source(sec_fetcher,captured["securities"][0])
                result = captured["securities"][0]
                with connect(root / "events.sqlite") as store:
                    setup(store)
                    queued = enqueue_discovery(store, captured)
                    if not captured["candidate_count"]:
                        empty=build_cases([result],{"documents":[],"model":[]},cache,[captured["start"],captured["end"]])
                        existing={c['case_id'] for c in current_cases(store,ticker) if c['documents']}
                        publish_research_states(store,[c for c in empty if c['case_id'] not in existing])
                    else:
                        contested=[c for c in result['candidates'] if c.get('discovery_context')]
                        if contested:
                            early=build_cases([{**result,'candidates':contested}],{'documents':[],'model':[]},
                                              cache,[captured['start'],captured['end']])
                            publish_research_states(store,early)
                if queued["queued"] and db.execute("SELECT 1 FROM sqlite_master WHERE name='intake'").fetchone():
                    # Newly captured evidence wakes exhausted claims for this issuer.
                    with db:
                        db.execute("""UPDATE intake SET status='pending',due=0,tries=0 WHERE
                                      status='needs_evidence' AND json_valid(body)
                                      AND json_extract(CAST(body AS TEXT),'$.ticker')=?""",(ticker,))
                sec = result["sec"]
                gaps = (sec["status"] != "examined" or sec.get("budget_limited") or sec.get("start_precedes_recent")
                        or result.get("review_leads") or result["ir"].get("unresolved_navigation") or result["ir"].get("unresolved_articles")
                        or (result.get("research_agent",{}).get("actions") and not result["research_agent"]["coverage_complete"])
                        or sec.get("archive_page_gaps") or sec.get("archive_page_limit_reached")
                        or (ir_fetcher and result["ir"].get("status") == "home_unavailable")
                        or result["ir"].get("budget_limited") or result["ir"].get("archive_stop") == "page_unavailable"
                        or any(a["outcome"] not in ("OK","CACHED") for a in result["attempts"]))
                continuation=result.get("research_agent",{}).get("continuation",{})
                report.update(discovery=captured,review_queue=queued,continuation=continuation)
                if captured["candidate_count"] and continuation.get("state")!="ready":
                    batch = attempt_root / "research.sqlite"
                    attempt_root.mkdir(parents=True,exist_ok=True)
                    us_batch.initialize(batch,[ticker],captured["start"],captured["end"],[cache],
                                        manifests=[dict(captured,mode="monitor-capture")],
                                        issuer_registry=registry_path,live_model_id=desired_model or None)
                    with db:
                        db.execute("INSERT OR IGNORE INTO research VALUES (?,?,?,?,?)",
                                   (ticker,day,number,str(batch),"pending"))
            except (OSError, ValueError, KeyError, IndexError, sqlite3.Error) as exc:
                gaps = True
                report.update(error_type=type(exc).__name__,error=str(exc))
            if report.get("continuation",{}).get("state")=="ready":
                state="continuation_ready"
            elif gaps:
                state="waiting_sources"
            else:
                state="examined_configured_scope"
            with db:
                db.execute("UPDATE attempt SET finished=?,report=? WHERE ticker=? AND day=? AND number=?",
                           (time.time(),_json(report),ticker,day,number))
                db.execute("UPDATE job SET state=?,due=? WHERE ticker=? AND day=?",
                           (state,time.time()+_continuation_delay(state,number),ticker,day))
        # Account for every sibling batch, including reservations made before a crash.
        rows = db.execute("""SELECT r.batch,state,w.active FROM research r JOIN watch w USING(ticker) LEFT JOIN research_slice s ON s.batch=r.batch
                             ORDER BY coalesce(s.at,0),day,ticker,number""").fetchall()
        costs, unknown = {}, set()
        for path,state,_ in rows:
            try:
                costs[path] = _research_cost(db,path,cache_terminal=state=="complete")
            except (sqlite3.Error,OSError) as exc:
                unknown.add(path)
                with db:
                    db.execute("INSERT OR REPLACE INTO research_slice VALUES (?,?,?)",
                               (path,time.time(),"research ledger unavailable: "+type(exc).__name__))
        pending = [(path,state) for path,state,active in rows if active and path not in unknown
                   and state not in ("complete","needs_review")]
        for path,state in pending[:max_jobs]:
            other_calls = sum(v[0] for k,v in costs.items() if k != path)
            other_tokens = sum(v[1] for k,v in costs.items() if k != path)
            allowance = (max(0,model_calls-other_calls), max(0,model_tokens-other_tokens))
            if unknown:
                allowance = (0,0)
            try:
                result = us_batch.run(path,max_jobs=10,model_client=model,
                                      total_model_calls=model_calls,total_model_tokens=model_tokens,
                                      slice_model_ceiling=allowance)
                stalled=result["stop_reason"] in ("model_call_budget","model_token_budget","model_unavailable",
                    "shared_budget_exhausted","previous_request_uncertain","usage_ledger_unavailable")
                if result["stop_reason"]=="idle" or stalled:
                    receipt=db.execute("SELECT a.report,a.cache FROM attempt a JOIN research r USING(ticker,day,number) WHERE r.batch=?",(path,)).fetchone()
                    if receipt and receipt[0]:
                        capture=json.loads(receipt[0]).get("discovery")
                        if capture:
                            final=build_cases(capture["securities"],us_batch.report(path),Path(receipt[1]),
                                              [capture["start"],capture["end"]],model=model if model_calls and model_tokens else None)
                            with connect(root/"events.sqlite") as store:publish_research_states(store,final)
            except (OSError,ValueError,sqlite3.Error) as exc:
                # A provider reservation may have committed before the batch failed.
                # Account for it before allowing another sibling to spend.
                try:
                    costs[path] = _research_cost(db,path,cache_terminal=False)
                except (sqlite3.Error,OSError):
                    unknown.add(path)
                with db:
                    db.execute("INSERT OR REPLACE INTO research_slice VALUES (?,?,?)",(path,time.time(),str(exc)))
                    db.execute("UPDATE research SET state='needs_review' WHERE batch=?",(path,))
                continue
            with db:
                db.execute("INSERT OR REPLACE INTO research_slice VALUES (?,?,NULL)",(path,time.time()))
            try:
                costs[path] = _research_cost(db,path,cache_terminal=result["stop_reason"]=="idle")
            except (sqlite3.Error,OSError):
                unknown.add(path)
            with db:
                db.execute("UPDATE research SET state=? WHERE batch=?",
                           ("complete" if result["stop_reason"]=="idle" else "needs_review" if stalled else result["stop_reason"],path))
        return {"paused_tickers": [r[0] for r in db.execute("SELECT ticker FROM watch WHERE active=0 ORDER BY ticker")],
                "windows":dict(db.execute("SELECT state,count(*) FROM job GROUP BY state")),
                "research":dict(db.execute("SELECT state,count(*) FROM research GROUP BY state")),
                "unreadable_cost_ledgers":sorted(unknown),
                "source_access":access_batch.report(),
                "reserved_or_spent_calls":sum(v[0] for v in costs.values()),
                "reserved_or_spent_tokens":sum(v[1] for v in costs.values())}
def _research_cost(db, path, *, cache_terminal):
    version = []
    for file in (Path(path), Path(path+"-wal")):
        if file == Path(path) or file.exists():
            s = file.stat()
            version.append((s.st_ino,s.st_size,s.st_mtime_ns))
    stamp = _json(version)
    if cache_terminal:
        cached = db.execute("SELECT calls,tokens FROM research_cost WHERE batch=? AND version=?",
                            (path,stamp)).fetchone()
        if cached:
            return cached
    with closing(sqlite3.connect(Path(path).as_uri()+"?mode=ro",uri=True)) as ledger:
        costs = ledger.execute("SELECT count(*),coalesce(sum(charge),0) FROM model WHERE status!='pending'").fetchone()
    if cache_terminal:
        with db:
            db.execute("INSERT OR REPLACE INTO research_cost VALUES (?,?,?,?)",(path,stamp,*costs))
    return costs


def command(args, model=None, investigate=None, prepare=None):
    if min(args.total_model_calls,args.total_model_tokens)<0 or (not model and (args.total_model_calls or args.total_model_tokens)):
        raise ValueError("positive budgets require a configured live model")
    if args.interval is not None and args.interval < 1:
        raise ValueError("interval must be positive")
    import re
    while True:
        tickers = args.universe.read_text().upper().split()
        if any(not re.fullmatch(r"[A-Z0-9][A-Z0-9.-]{0,19}", t) for t in tickers):
            raise ValueError("invalid watchlist ticker")
        from .security_master import defaults
        from .snapshots import atomic_write
        from .batch_audit import digest
        builtin,homes=defaults()
        registered = load_registry(args.issuer_registry) if args.issuer_registry else homes
        registry={t:registered[t] for t in tickers if t in registered}
        # Preserve the origin list used for this iteration. A watchlist update cannot change earlier batches.
        effective_registry=args.root/'registries'/(digest(registry)+'.json')
        if not effective_registry.exists():atomic_write(effective_registry,_json(registry).encode())
        ciks = json.loads(args.cohort.read_text())["issuers"] if args.cohort else {t:builtin[t] for t in tickers if t in builtin}
        if args.cohort and not set(tickers)<=ciks.keys():
            raise ValueError("watchlist ticker missing from registered cohort")
        summary = tick(args.root,tickers,args.start,through=args.through,max_jobs=args.max_jobs,registry=registry, registry_path=effective_registry,model=model,
                              model_calls=args.total_model_calls, model_tokens=args.total_model_tokens,registered_ciks=ciks,
                              research_policy=getattr(args,"research_policy","agent"),search_index=getattr(args,"search_index","issuer"),
                              web_search=getattr(args,"web_search","off"))
        journal = args.decisions_db or args.root / "decisions.sqlite"
        if (args.root/"events.sqlite").is_file():
            from .decision_ops import sync_research_holds
            summary["research_objections"]=sync_research_holds(journal,args.root/"events.sqlite")
        if args.vendor_inbox:
            if not args.vendor_inbox.is_dir():
                raise ValueError("vendor inbox must exist")
            summary["vendor_intake"] = process_inbox(args.root,args.vendor_inbox,journal,args.max_jobs,investigate)
        if journal.is_file() and (args.root / "events.sqlite").is_file():
            from .decision_ops import sync_official_versions
            summary["corrections"] = sync_official_versions(journal,args.root / "events.sqlite")
            if args.reconcile:
                from .decision_ops import sync_reconciliation
                summary["reconciliation"] = sync_reconciliation(journal,args.root / "events.sqlite",*args.reconcile)
        if journal.is_file() and prepare:
            summary["review_packets"] = prepare_holds(args.root,journal,args.max_jobs,prepare)
        if model:
            summary["provider_ledger"] = model.usage()
        print(json.dumps(summary),flush=True)
        if args.interval is None:
            return
        time.sleep(args.interval)


def process_inbox(root, inbox, journal, max_jobs, run_claim):
    """Consume normalized vendor claims. Persist immutable inputs and retry evidence gaps."""
    import hashlib
    root = Path(root)
    with (root / "intake.lock").open("a") as lock, closing(sqlite3.connect(root/"monitor.sqlite")) as db:
        if fcntl is not None:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        db.execute("""CREATE TABLE IF NOT EXISTS intake(
            digest TEXT PRIMARY KEY, name TEXT, body TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pending',
            tries INTEGER NOT NULL DEFAULT 0, due REAL NOT NULL DEFAULT 0, detail TEXT)""")
        with db:
            for file in sorted(Path(inbox).glob("*.json")):
                raw = file.read_bytes()
                digest = hashlib.sha256(raw).hexdigest()
                db.execute("INSERT OR IGNORE INTO intake(digest,name,body) VALUES (?,?,?)",
                           (digest,file.name,raw))
        for digest,raw,tries in db.execute("""SELECT digest,body,tries FROM intake
                WHERE status='pending' AND due<=? ORDER BY tries,rowid LIMIT ?""",(time.time(),max_jobs)).fetchall():
            path = root/"inbox-snapshots"/(digest+".json")
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(raw)
            try:
                incoming = json.loads(raw)
                if not isinstance(incoming,dict) or not isinstance(incoming.get("claim_provenance"),dict):
                    raise ValueError("expected a normalized vendor claim")
                if not incoming.get("claim_provenance",{}).get("source_record"):
                    raise ValueError("a stable vendor record ID and revision are required")
                detail = run_claim(path,journal)
                state = detail["status"]
                if state == "PENDING_EVIDENCE":
                    state = "needs_evidence" if tries >= 2 else "pending"
            except (OSError, ValueError, TypeError, KeyError, sqlite3.Error, ArithmeticError) as exc:
                detail = {"error":str(exc),"type":type(exc).__name__}
                state = "needs_review" if tries>=2 else "pending"
            with db:
                db.execute("UPDATE intake SET status=?,tries=tries+1,due=?,detail=? WHERE digest=?",
                           (state,time.time()+120*2**tries,_json(detail),digest))
        return dict(db.execute("SELECT status,count(*) FROM intake GROUP BY status"))


def inspect_queue(args):
    path = args.root / "monitor.sqlite"
    read_only = args.action in ("status","health")
    with closing(sqlite3.connect(path.resolve().as_uri()+("?mode=ro" if read_only else "?mode=rw"), uri=True)) as db, db:
        db.row_factory = sqlite3.Row
        if args.action=="health":
            return _health(db,args.root)
        if args.action=="status":
            return {"windows":[dict(r) for r in db.execute("SELECT * FROM job ORDER BY day,ticker")],
                    "research":[dict(r) for r in db.execute("SELECT * FROM research ORDER BY day,ticker")],
                    "attempts":[dict(r) for r in db.execute(
                        "SELECT ticker,day,number,started,finished,cache FROM attempt ORDER BY started DESC LIMIT 200")]}
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT state,tries FROM job WHERE ticker=? AND day=?",(args.ticker,args.day)).fetchone()
        if not row or row["state"] not in ("needs_review","waiting_sources","continuation_ready") or not args.reason.strip():
            raise ValueError("requeue requires a waiting window and a reason")
        db.execute("CREATE TABLE IF NOT EXISTS requeue(ticker TEXT,day TEXT,at REAL,reason TEXT)")
        db.execute("INSERT INTO requeue VALUES (?,?,?,?)",(args.ticker,args.day,time.time(),args.reason))
        db.execute("UPDATE job SET state='pending',due=0 WHERE ticker=? AND day=?",(args.ticker,args.day))
        return {"ticker":args.ticker,"day":args.day,"state":"pending"}


def _health(db,root):
    import math
    now = time.time()
    today = datetime.fromtimestamp(now,ZoneInfo("America/New_York")).date()
    states = dict(db.execute("""SELECT state,count(*) FROM job JOIN watch USING(ticker)
                                WHERE active=1 GROUP BY state"""))
    oldest, ready = db.execute("""SELECT min(day),coalesce(sum(due<=?),0) FROM job JOIN watch USING(ticker)
                                  WHERE active=1 AND state IN (?,?,?)""",(now,*_RUNNABLE)).fetchone()
    recent = db.execute("""SELECT finished-started,json_extract(report,'$.reason')
        FROM attempt WHERE finished IS NOT NULL ORDER BY finished DESC LIMIT 1000""").fetchall()
    durations = sorted(max(0,r[0]) for r in recent if r[1]!="worker_interrupted")
    def percentile(fraction):
        return round(durations[math.ceil(fraction*len(durations))-1],3) if durations else None
    ledger = Path(root)/"model-ledger.sqlite"
    usage = []
    if ledger.is_file():
        with closing(sqlite3.connect(ledger.resolve().as_uri()+"?mode=ro",uri=True)) as model:
            usage = [{"state":s,"calls":n,"charged_or_reserved_tokens":t} for s,n,t in model.execute(
                "SELECT state,count(*),sum(charge) FROM reservation GROUP BY state")]
    return {"observed_at":datetime.fromtimestamp(now,ZoneInfo("UTC")).isoformat(),
            "active_securities":db.execute("SELECT count(*) FROM watch WHERE active=1").fetchone()[0],
            "active_window_states":states,"ready_to_run":ready,"oldest_pending_day":oldest,
            "oldest_pending_age_days":(today-date.fromisoformat(oldest)).days if oldest else None,
            "oldest_active_enqueue_cursor":db.execute("SELECT min(next_day) FROM watch WHERE active=1").fetchone()[0],
            "research_states":dict(db.execute("SELECT state,count(*) FROM research GROUP BY state")),
            "attempt_sample":len(recent),"completed_duration_sample":len(durations),
            "elapsed_seconds_p50":percentile(.5),"elapsed_seconds_p95":percentile(.95),
            "interrupted_in_sample":sum(r[1]=="worker_interrupted" for r in recent),
            "shared_model_usage":usage}


def captured_documents(root, claim):
    """Replay the original issuer-scoped captures as additional verifier inputs."""
    from .snapshots import pinned_pair
    from .model import SourceDocument, SourceType
    from .us_review import _read_snapshot, load_review_snapshot
    root = Path(root).resolve()
    if not (root/"monitor.sqlite").is_file():
        return []
    documents = {}
    with closing(sqlite3.connect((root/"monitor.sqlite").as_uri()+"?mode=ro",uri=True)) as db:
        attempts = db.execute("SELECT cache,report FROM attempt WHERE ticker=? AND report IS NOT NULL ORDER BY day DESC,number DESC",
                              (claim.ticker,))
        for cache,raw in attempts:
            capture = json.loads(raw).get("discovery",{})
            for row in capture.get("securities",[]):
                for item in row["candidates"]:
                    url,sha = item["url"], item["sha256"]
                    if (url,sha) in documents or (item["publication_date"] or item["fetched_at"] or "")[:10] > claim.as_of_date:
                        continue
                    store = root/"events.sqlite"
                    if store.is_file():
                        from .batch_audit import digest
                        from .net import normalize_url
                        candidate_id = digest([claim.ticker,normalize_url(url),sha])
                        with closing(sqlite3.connect(store.as_uri()+"?mode=ro",uri=True)) as events:
                            events.row_factory = sqlite3.Row
                            _,parsed = load_review_snapshot(events,candidate_id,cache)
                    else:
                        parsed = _read_snapshot(item,cache)
                    _, _, original = pinned_pair(cache,url,sha)
                    documents[url,sha] = SourceDocument(item["doc_id"],url,SourceType(item["source_type"]),
                        item["fetched_at"],200,True,sha256=sha,snapshot_path=str(original),
                        published_at=item["publication_date"],accession=item["accession"] or "",
                        text=parsed["text"],parser_version=parsed["parser_version"],
                        content_quality=parsed["quality_status"])
    return list(documents.values())

def prepare_holds(root, journal, limit, prepare):
    """Recheck changed cases and stage evidence for a human, preserving the freeze."""
    from .decision_ops import overview
    from .publication import read_current
    root = Path(root)
    with (root/"reviews.lock").open("a") as lock, closing(sqlite3.connect(root/"monitor.sqlite")) as db:
        if fcntl is not None:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        db.execute("""CREATE TABLE IF NOT EXISTS review_packet(
            claim_key TEXT, revision INTEGER, at REAL, path TEXT, error TEXT,
            PRIMARY KEY(claim_key,revision))""")
        staged = 0
        for row in overview(journal):
            if staged>=limit:
                break
            key,rev = row["claim_key"],row["revision"]
            if row["status"]!="REVIEW_REQUIRED" or db.execute(
                    "SELECT 1 FROM review_packet WHERE claim_key=? AND revision=? AND (error IS NULL OR at>?)",
                    (key,rev,time.time()-3600)).fetchone():
                continue
            current = read_current(journal,key)
            if current["coordination"]["revision"]!=rev:
                continue
            claim = current["claim"]
            if not claim.get("source_record"):
                continue
            folder = root/"reviews"/key/str(rev)
            folder.mkdir(parents=True,exist_ok=True)
            original = folder/"claim.json"
            original.write_text(_json({"case_id":claim["case_id"],"ticker":claim["ticker"],
                "event_type":claim["event_type"],"source_url":claim["source_url"],"fields":claim["fields"],
                "as_of_date":claim["as_of"],"claim_provenance":{"source_record":claim["source_record"]}}))
            output = folder/"recheck.json"
            error = None
            try:
                packet = prepare(original,journal)
                if packet["revision"]!=rev:
                    raise ValueError("claim changed while gathering the review packet")
                tmp = folder/"recheck.tmp"
                tmp.write_text(_json(packet))
                tmp.replace(output)
            except (OSError,ValueError,KeyError,TypeError,sqlite3.Error) as exc:
                error = str(exc)
            with db:
                db.execute("INSERT OR REPLACE INTO review_packet VALUES (?,?,?,?,?)",
                           (key,rev,time.time(),str(output) if not error else None,error))
            staged += 1
        return staged
