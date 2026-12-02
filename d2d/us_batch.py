"""Resumable, offline US dividend research over pinned public snapshots."""

from collections import Counter
from contextlib import contextmanager
from datetime import date
import fcntl
import json
from pathlib import Path
import sqlite3
import time
from urllib.parse import urlsplit

from .ai import CHUNK_SELECTION_VERSION
from .ai.chunks import select_chunks
from .ai.client import FixtureClient, estimate_tokens
from .ai.references import (REFERENCE_PROMPT_VERSION, REFERENCE_SCHEMA_VERSION,
                            ReferenceInput, build_reference_prompt, resolve_reference_output,
                            rule_reference_reviews)
from .content import PARSER_VERSION
from .model import SourceDocument, SourceType
from .net import Fetcher, Recorder, normalize_url
from .sources.issuer import load_registry
from .sources.sec import SecAdapter
from .us_discovery import discover
from .us_review import _read_snapshot, _sha256
from .us_store import _json

_OUTPUT_LIMIT = 512
_POLICY_VERSION = "us-batch-1"
_REPLAY_MANIFEST_MODES = {"replay", "holdout-sec-snapshot", "holdout-evaluation-replay"}
_VERSIONS = [_POLICY_VERSION, PARSER_VERSION, CHUNK_SELECTION_VERSION,
             REFERENCE_PROMPT_VERSION, REFERENCE_SCHEMA_VERSION]

_SCHEMA = """
CREATE TABLE IF NOT EXISTS batch (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    config TEXT NOT NULL, model_calls INTEGER NOT NULL, model_tokens INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS discovery (
    ticker TEXT PRIMARY KEY, supplied TEXT, result TEXT, elapsed_ms INTEGER
);
CREATE TABLE IF NOT EXISTS document (
    digest TEXT PRIMARY KEY, status TEXT NOT NULL DEFAULT 'pending', result TEXT,
    elapsed_ms INTEGER
);
CREATE TABLE IF NOT EXISTS occurrence (
    digest TEXT REFERENCES document(digest), ticker TEXT REFERENCES discovery(ticker),
    url TEXT NOT NULL, source_type TEXT NOT NULL, published TEXT NOT NULL,
    PRIMARY KEY(digest, ticker, url, source_type, published)
);
CREATE TABLE IF NOT EXISTS model (
    digest TEXT PRIMARY KEY REFERENCES document(digest), status TEXT NOT NULL DEFAULT 'pending',
    prepared TEXT, estimated_input INTEGER NOT NULL, priority INTEGER NOT NULL, charge INTEGER NOT NULL DEFAULT 0,
    result TEXT, elapsed_ms INTEGER
);
"""
_MODEL_ROUTES = ("incomplete_or_ambiguous", "bounded_inventory", "no_rule_event", "audit_sample")


@contextmanager
def _connect(path, *, writer=False, create=False):
    path = Path(path).resolve()
    if create:
        path.parent.mkdir(parents=True, exist_ok=True)
    elif not path.is_file():
        raise ValueError("batch database has not been initialized")
    with path.with_suffix(path.suffix + ".lock").open("a") as lock:
        if writer:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise ValueError("another worker owns this batch") from exc
        db = sqlite3.connect(path)
        try:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            if create:
                db.execute("PRAGMA journal_mode=WAL")
                db.executescript(_SCHEMA)
            yield db
        finally:
            db.close()


def initialize(path, tickers, start, end, caches, *, manifests=(), issuer_registry=None,
               simulate_model=False):
    start, end = date.fromisoformat(start), date.fromisoformat(end)
    tickers = sorted({ticker.strip().upper() for ticker in tickers if ticker.strip()})
    if not tickers or start > end:
        raise ValueError("provide a nonempty universe and an ordered date window")
    caches = list(dict.fromkeys(str(Path(cache).resolve()) for cache in caches))
    if not caches or any(not Path(cache).is_dir() for cache in caches):
        raise ValueError("snapshot directories must exist")
    supplied = {}
    for manifest in manifests:
        if manifest.get("mode") not in _REPLAY_MANIFEST_MODES or (manifest["start"], manifest["end"]) != (
                start.isoformat(), end.isoformat()):
            raise ValueError("imported discovery must be replay for the same window")
        for row in manifest["securities"]:
            ticker = row["ticker"].strip().upper()
            if ticker not in tickers:
                raise ValueError(f"imported ticker outside the batch universe: {ticker}")
            if ticker in supplied and supplied[ticker] != row:
                raise ValueError(f"conflicting discovery manifests for {ticker}")
            supplied[ticker] = row
    config = _json({"start": start.isoformat(), "end": end.isoformat(), "caches": caches,
                    "registry": load_registry(issuer_registry) if issuer_registry else {},
                    "simulate_model": simulate_model, "versions": _VERSIONS})
    seeds = [(ticker, _json(supplied[ticker]) if ticker in supplied else None) for ticker in tickers]
    with _connect(path, writer=True, create=True) as db, db:
        existing = db.execute("SELECT config FROM batch").fetchone()
        if existing is not None:
            if existing[0] != config or [tuple(row) for row in db.execute(
                    "SELECT ticker,supplied FROM discovery ORDER BY ticker")] != seeds:
                raise ValueError("batch definition differs; use a new database for a new window or policy")
            return
        db.execute("INSERT INTO batch VALUES (1,?,0,0)", (config,))
        db.executemany("INSERT INTO discovery(ticker,supplied) VALUES (?,?)", seeds)


def _stage_discovery(db, row, result, config, elapsed_ms):
    ticker = row["ticker"]
    summary = {key: value for key, value in result.items() if key not in {"attempts", "candidates"}}
    summary.update(origin="manifest" if row["supplied"] is not None else "cache_discovery",
                   candidate_links=0, rejected_links=0)
    for candidate in result["candidates"]:
        try:
            digest = _sha256(candidate["sha256"])
            url = normalize_url(candidate["url"])
            source = SourceType(candidate["source_type"])
            published = candidate.get("publication_date") or ""
            if source not in {SourceType.REGULATOR, SourceType.ISSUER} or not url.startswith("https://"):
                raise ValueError("official HTTPS source required")
            if source == SourceType.REGULATOR and urlsplit(url).hostname not in {"www.sec.gov", "data.sec.gov"}:
                raise ValueError("US regulator links must use an SEC host")
            if published and not config["start"] <= date.fromisoformat(published).isoformat() <= config["end"]:
                raise ValueError("candidate outside batch window")
        except (ValueError, KeyError, TypeError):
            summary["rejected_links"] += 1
            continue
        db.execute("INSERT OR IGNORE INTO document(digest) VALUES (?)", (digest,))
        count = db.execute("INSERT OR IGNORE INTO occurrence VALUES (?,?,?,?,?)",
                           (digest, ticker, url, source.value, published)).rowcount
        summary["candidate_links"] += count
    db.execute("UPDATE discovery SET result=?, elapsed_ms=? WHERE ticker=?",
               (_json(summary), elapsed_ms, ticker))


def _read_document(db, digest, fetchers):
    links = [dict(row) for row in db.execute(
        "SELECT ticker,url,source_type,published FROM occurrence WHERE digest=? ORDER BY url,ticker", (digest,))]
    failures = []
    for url in dict.fromkeys(link["url"] for link in links):
        for fetcher in fetchers:
            try:
                parsed = _read_snapshot({"url": url, "sha256": digest}, fetcher.cache_dir,
                                        parse_snapshot=fetcher.parse_snapshot)
            except FileNotFoundError:
                failures.append("missing")
                continue
            except ValueError:
                failures.append("invalid")
                continue
            except OSError:
                failures.append("unreadable")
                continue
            source_type = next(link["source_type"] for link in links if link["url"] == url)
            publication_dates = sorted({link["published"] for link in links})
            evidence_dates = {link["published"] for link in links if link["url"] == url and link["published"]}
            doc = SourceDocument(digest, url, SourceType(source_type), "", 200, True,
                                 sha256=digest, text=parsed["text"],
                                 published_at=next(iter(evidence_dates)) if len(evidence_dates) == 1 else None)
            # Document-level selection is independent of ticker and vendor claim.
            chunks = select_chunks(doc.text, doc.doc_id)
            prepared = ReferenceInput(chunks, *build_reference_prompt(doc, chunks, parsed["tables"]))
            reviews = {day: rule_reference_reviews(prepared, day)
                       for day in publication_dates}
            result = {"evidence_url": url, "rules_by_publication_date": reviews,
                      "omitted_rows": prepared.omitted_rows, "references": len(prepared.sources)}
            return result, prepared
    return {"snapshot_failures": dict(Counter(failures))}, None


def _model_route(digest, result, prepared):
    if not prepared.sources:
        return None
    if prepared.omitted_rows:
        return "bounded_inventory"
    has_empty_context = False
    for events in result["rules_by_publication_date"].values():
        grounded = [event for event in events if "same_event_in_table" not in event["grounding_rejections"]]
        has_empty_context |= not grounded
        if any(event["field_errors"] or event["grounding_rejections"]
               or not {"amount", "record_date", "pay_date"} <= event["field_evidence"].keys()
               for event in grounded):
            return "incomplete_or_ambiguous"
    if has_empty_context:
        return "no_rule_event"
    if int(digest[:8], 16) % 10 == 0:
        return "audit_sample"
    return None


def _stage_document(db, digest, result, prepared, simulate, elapsed_ms):
    if prepared is not None:
        result["model_route"] = _model_route(digest, result, prepared)
        if simulate and result["model_route"]:
            bundle = {"system": prepared.system, "user": prepared.user,
                      "sources": list(prepared.sources.values())}
            db.execute("INSERT INTO model(digest,prepared,estimated_input,priority) VALUES (?,?,?,?)",
                       (digest, _json(bundle), estimate_tokens(prepared.system + prepared.user),
                        _MODEL_ROUTES.index(result["model_route"])))
    db.execute("UPDATE document SET status=?,result=?,elapsed_ms=? WHERE digest=?",
               ("done" if prepared is not None else "snapshot_unavailable", _json(result), elapsed_ms, digest))


def _fixture_model(bundle, timeout):
    sources = {(source["paragraph_id"],) if "paragraph_id" in source else
               (source["table_id"], source["row_id"]): (source, context, table)
               for source, context, table in bundle["sources"]}
    # Exercise the existing schema/grounding path with an artificial selection.
    source = next(iter(sources.values()))[0]
    client = FixtureClient([{"schema_version": REFERENCE_SCHEMA_VERSION,
                             "events": [{**source, "component": "unknown"}]}])
    response = client.complete(system=bundle["system"], user=bundle["user"],
                               max_output_tokens=_OUTPUT_LIMIT, timeout=timeout)
    valid, errors, events = resolve_reference_output(response.text, sources)
    return {"usage_basis": "simulated", "input_tokens": response.input_tokens,
            "output_tokens": response.output_tokens, "schema_ok": valid,
            "errors": errors, "events": events}


def _run_one_model(db, limits, deadline):
    spent = db.execute("SELECT count(*),coalesce(sum(charge),0) FROM model WHERE status!='pending'").fetchone()
    if spent[0] >= limits[0]:
        return "model_call_budget" if db.execute(
            "SELECT 1 FROM model WHERE status='pending' LIMIT 1").fetchone() else "idle"
    remaining = limits[1] - spent[1]
    row = db.execute("""SELECT * FROM model WHERE status='pending' AND estimated_input + ? <= ?
                        ORDER BY priority,digest LIMIT 1""", (_OUTPUT_LIMIT, remaining)).fetchone()
    if row is None:
        return "model_token_budget" if db.execute(
            "SELECT 1 FROM model WHERE status='pending' LIMIT 1").fetchone() else "idle"
    bundle = json.loads(row["prepared"])
    start = time.monotonic()
    if start >= deadline:
        return "time_limit"
    # Record the full reservation before external work. On a crash, preserve it
    # as uncertain and never silently repeat a request.
    with db:
        db.execute("UPDATE model SET status='in_flight',charge=? WHERE digest=?",
                   (row["estimated_input"] + _OUTPUT_LIMIT, row["digest"]))
    result = _fixture_model(bundle, max(0, deadline - time.monotonic()))
    with db:
        db.execute("""UPDATE model SET status='done',prepared=NULL,charge=?,result=?,elapsed_ms=?
                      WHERE digest=?""",
                   (result["input_tokens"] + result["output_tokens"], _json(result),
                    round((time.monotonic() - start) * 1000), row["digest"]))
    return "worked"


def run(path, *, max_jobs=30, max_seconds=30, total_model_calls=None,
        total_model_tokens=None, retry_snapshots=False):
    if not 1 <= max_jobs or not 0 < max_seconds < float("inf"):
        raise ValueError("work slice limits must be positive and finite")
    start = time.monotonic()
    deadline = start + max_seconds
    done = Counter()
    with _connect(path, writer=True) as db:
        batch = db.execute("SELECT * FROM batch").fetchone()
        config = json.loads(batch["config"])
        if config["versions"] != _VERSIONS:
            raise ValueError("batch policy version changed; initialize a new batch for replay")
        current = (batch["model_calls"], batch["model_tokens"])
        limits = tuple(old if new is None else new for old, new in
                       zip(current, (total_model_calls, total_model_tokens)))
        if any(new < old for old, new in zip(current, limits)):
            raise ValueError("total model budgets can only increase")
        if any(limits) and not config["simulate_model"]:
            raise ValueError("model budgets require a batch initialized with --simulate-model")
        with db:
            db.execute("UPDATE batch SET model_calls=?, model_tokens=?", limits)
            db.execute("UPDATE model SET status='uncertain',prepared=NULL WHERE status='in_flight'")
            if retry_snapshots:
                db.execute("UPDATE document SET status='pending' WHERE status='snapshot_unavailable'")
        fetchers = [Fetcher(cache, Recorder("us-batch"), mode="replay", content_parse=True)
                    for cache in config["caches"]]
        for fetcher in fetchers:
            fetcher.parsed_cache_dir = Path(path).resolve().with_suffix(".parsed")
        sec = SecAdapter(fetchers[0])
        window = [date.fromisoformat(config[key]) for key in ("start", "end")]
        reason = "job_limit"
        while sum(done.values()) < max_jobs:
            started = time.monotonic()
            if started >= deadline:
                reason = "time_limit"
                break
            row = db.execute("SELECT * FROM discovery WHERE result IS NULL ORDER BY ticker LIMIT 1").fetchone()
            if row is not None:
                if row["supplied"] is not None:
                    result = json.loads(row["supplied"])
                else:
                    try:
                        result = discover(fetchers[0], [row["ticker"]], *window,
                                          issuer_registry=config["registry"], sec_adapter=sec)["securities"][0]
                    except (OSError, ValueError, KeyError, IndexError) as exc:
                        result = {"ticker": row["ticker"], "candidates": [],
                                  "sec": {"status": "discovery_failed", "complete": False,
                                          "error_type": type(exc).__name__}}
                with db:
                    _stage_discovery(db, row, result, config, round((time.monotonic() - started) * 1000))
                done["discovery"] += 1
                continue
            row = db.execute("SELECT digest FROM document WHERE status='pending' ORDER BY digest LIMIT 1").fetchone()
            if row is not None:
                result, prepared = _read_document(db, row["digest"], fetchers)
                with db:
                    _stage_document(db, row["digest"], result, prepared, config["simulate_model"],
                                    round((time.monotonic() - started) * 1000))
                done["document"] += 1
                continue
            reason = _run_one_model(db, limits, deadline)
            if reason != "worked":
                break
            done["model"] += 1
            reason = "job_limit"
        return {"stop_reason": reason, "jobs_completed": dict(done),
                "elapsed_ms": round((time.monotonic() - start) * 1000),
                "parse_cache": {"hits": sum(f.parse_cache_hits for f in fetchers),
                                "misses": sum(f.parse_cache_misses for f in fetchers)}}


def report(path):
    with _connect(path) as db, db:
        db.execute("BEGIN")
        batch = db.execute("SELECT * FROM batch").fetchone()
        coverage = [{"ticker": row["ticker"], "status": "pending"} if row["result"] is None else
                    {**json.loads(row["result"]), "elapsed_ms": row["elapsed_ms"]}
                    for row in db.execute("SELECT * FROM discovery ORDER BY ticker")]
        documents = []
        for row in db.execute("SELECT * FROM document ORDER BY digest"):
            entry = dict(row)
            entry["result"] = json.loads(row["result"]) if row["result"] else None
            entry["links"] = [dict(link) for link in db.execute(
                "SELECT ticker,url,source_type,published FROM occurrence WHERE digest=? ORDER BY ticker,url",
                (row["digest"],))]
            documents.append(entry)
        models = []
        for row in db.execute("SELECT digest,status,estimated_input,charge,result,elapsed_ms FROM model ORDER BY digest"):
            models.append({**dict(row), "result": json.loads(row["result"]) if row["result"] else None})
        usage = Counter()
        for row in models:
            if row["status"] == "done":
                usage.update({key: row["result"][key] for key in ("input_tokens", "output_tokens")})
        return {"mode": "offline_replay", "real_model_calls": 0, "config": json.loads(batch["config"]),
                "summary": {
                    "securities": len(coverage),
                    "sec_status": dict(Counter(s.get("sec", {}).get("status", s.get("status", "pinned_documents_only"))
                                               for s in coverage)),
                    "document_jobs": dict(Counter(d["status"] for d in documents)),
                    "occurrences": sum(len(d["links"]) for d in documents),
                    "model_routes": dict(Counter(d["result"]["model_route"] for d in documents
                                                 if d["status"] == "done" and d["result"]["model_route"])),
                    "model_jobs": dict(Counter(row["status"] for row in models)),
                    "simulated_usage": dict(usage),
                    "model_budget": {"total_calls": batch["model_calls"], "total_tokens": batch["model_tokens"],
                                     "reserved_or_spent_calls": sum(row["status"] != "pending" for row in models),
                                     "reserved_or_spent_tokens": sum(row["charge"] for row in models)},
                },
                "coverage": coverage, "documents": documents, "model": models}
