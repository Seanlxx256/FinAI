"""Resumable, offline US dividend research over pinned public snapshots."""

from collections import Counter
from contextlib import contextmanager
from dataclasses import asdict
from datetime import date, datetime
import fcntl
import hashlib
import json
from pathlib import Path
import sqlite3
import time
from urllib.parse import urlsplit

from . import batch_audit
from .ai import CHUNK_SELECTION_VERSION
from .ai.chunks import select_chunks
from .ai.client import FixtureClient, estimate_tokens
from .ai.usage import scope
from .ai.references import (REFERENCE_PROMPT_VERSION, REFERENCE_SCHEMA_VERSION,
                            ReferenceInput, build_reference_prompt, resolve_reference_output,
                            rule_reference_reviews)
from .content import PARSER_VERSION
from .content.quality import USABLE
from .model import Outcome, SourceDocument, SourceType
from .net import Fetcher, Recorder, normalize_url
from .sources.issuer import load_registry
from .sources.sec import SecAdapter
from .us_discovery import discover
from .us_review import _read_snapshot, _sha256
from .us_store import _json
from .implementation import fingerprint

_OUTPUT_LIMIT = 512
_POLICY_VERSION = "us-batch-6"
_REPLAY_MANIFEST_MODES = {"replay", "monitor-capture", "holdout-sec-snapshot", "holdout-evaluation-replay"}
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
_SEC_HOSTS = {"www.sec.gov", "data.sec.gov"}
_DISCOVERY_LIMITS = {"max_filings": 10, "max_docs": 3, "max_ir_links": 5,
                     "max_ir_pages": 3, "max_archive_pages": 4}


class _PinnedCache(Fetcher):
    def _paths(self, url):
        key = self._key(url)
        base = self.cache_dir / key[:2] / key
        return base.with_suffix(".body"), base.with_suffix(".json")

    def _read_cache(self, url):
        self.pin_error = None
        cached = super()._read_cache(url)
        if cached is None:
            if self.cache_pin_invalid:
                self.pin_error = "snapshot_pin_invalid"
            return None
        raw, meta = cached
        try:
            fetched = datetime.fromisoformat(meta["fetched_at"])
            if (fetched.tzinfo is None or type(meta["http_status"]) is not int
                    or meta["url"] != url or hashlib.sha256(raw).hexdigest() != meta["sha256"]
                    or not isinstance(meta.get("content_type", ""), str)
                    or not isinstance(meta.get("content_encoding", ""), str)):
                raise ValueError("inconsistent snapshot metadata")
        except (ValueError, KeyError, TypeError):
            self.pin_error = "snapshot_pin_invalid"
            return None
        return raw, meta


def _has_pdf_header(path):
    try:
        with Path(path).open("rb") as source:
            return source.read(5) == b"%PDF-"
    except OSError:
        return False


def _valid_sec_index(data, step):
    if not isinstance(data, dict) or not data:
        return False
    if step == "sec_ticker_mapping":
        return all(isinstance(row, dict) and type(row.get("cik_str")) is int
                   and isinstance(row.get("ticker"), str) for row in data.values())
    if step == "sec_submissions":
        filings = data.get("filings")
        recent = filings.get("recent") if isinstance(filings, dict) else None
        if not isinstance(recent, dict):
            return False
        forms = recent.get("form")
        if not isinstance(forms, list):
            return False
        keys = ("form", "filingDate", "accessionNumber", "primaryDocument", "items")
        for key in keys:
            if key == "items" and key not in recent:
                continue
            values = recent.get(key)
            if not isinstance(values, list) or len(values) != len(forms) or any(
                    not isinstance(value, str) for value in values):
                return False
        try:
            for value in recent["filingDate"]:
                date.fromisoformat(value)
        except ValueError:
            return False
        return True
    if step == "sec_filing_index":
        directory = data.get("directory")
        items = directory.get("item") if isinstance(directory, dict) else None
        return isinstance(items, list) and all(
            isinstance(row, dict) and isinstance(row.get("name"), str) for row in items)
    return True


class _DiscoveryReplay:
    """Each lookup can recover from another configured cache without network access."""

    mode = "replay"

    def __init__(self, fetchers, recorder):
        self.fetchers = fetchers
        self.recorder = recorder
        self.decisions = []

    def _lookup(self, url, *, index, **kwargs):
        source = kwargs["source_type"]
        step = kwargs["step"]
        parts = urlsplit(url)
        if source == SourceType.REGULATOR and (parts.scheme != "https" or parts.netloc not in _SEC_HOSTS):
            self.recorder.add(step, source.value, url, Outcome.ACCESS_DENIED, 0, detail="outside SEC scope")
            self.decisions.append({"step": step, "url": url, "action": "defer", "reason": "outside_sec_scope"})
            return None, SourceDocument("", url, source, "", None, False, error="outside SEC scope")
        for slot, reader in enumerate(self.fetchers, 1):
            try:
                doc = reader.fetch(url, **kwargs)
                reason = reader.pin_error
            except (OSError, UnicodeError) as exc:
                reason = type(exc).__name__
                doc = SourceDocument("", url, source, "", None, False, error=reason)
            data = None
            if reason is None:
                if not doc.ok:
                    reason = doc.error or "snapshot_http_status"
                elif doc.content_quality != USABLE and not (
                        source == SourceType.ISSUER and step in {"official_ir_home","official_ir_archive_page"}
                        and doc.content_quality in {"js_shell","template_shell"}):
                    reason = "snapshot_unusable"
                elif index:
                    try:
                        data = json.loads(doc.text)
                    except ValueError:
                        pass
                    if not _valid_sec_index(data, step):
                        reason = "index_payload_invalid"
            alternate = None
            if doc.sha256 and doc.content_quality in ("js_shell","template_shell"):
                alternate = "render"
            elif doc.sha256 and doc.content_quality == "binary_unhandled" and (
                    urlsplit(url).path.lower().endswith(".pdf") or doc.snapshot_path and
                    _has_pdf_header(doc.snapshot_path)):
                alternate = "ocr"
            self.decisions.append({"step": step, "url": url, "cache_slot": slot,
                                   "action": "try_next_approved_cache" if reason and slot < len(self.fetchers)
                                   else "selected" if not reason else "defer",
                                   "reason": reason, "sha256": doc.sha256 or None,
                                   "content_quality": doc.content_quality or None,
                                   **({"offline_review":alternate} if alternate else {})})
            if not reason:
                return data, doc
        doc.ok = False
        return None, doc

    def fetch(self, url, **kwargs):
        return self._lookup(url, index=False, **kwargs)[1]

    def fetch_json(self, url, **kwargs):
        return self._lookup(url, index=True, **kwargs)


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
                db.executescript(_SCHEMA + batch_audit.SCHEMA)
            yield db
        finally:
            db.close()


def initialize(path, tickers, start, end, caches, *, manifests=(), issuer_registry=None,
               simulate_model=False, live_model_id=None, cohort=None):
    if simulate_model and live_model_id:
        raise ValueError("choose a simulated or live model")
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
    registration = {}
    registry = load_registry(issuer_registry) if issuer_registry else {}
    if cohort:
        raw = Path(cohort).read_bytes()
        scope = json.loads(raw)
        windows = {(w["start"],w["end"]) for w in scope["windows"]}
        if (scope.get("market") != "US" or (start.isoformat(),end.isoformat()) not in windows
                or set(tickers).difference(scope["issuers"])):
            raise ValueError("batch must be inside its registered US cohort and window")
        ciks = {ticker:scope["issuers"][ticker] for ticker in tickers}
        if any(type(cik) is not int or cik <= 0 for cik in ciks.values()):
            raise ValueError("registered cohort requires positive numeric CIKs")
        registration = {"cohort_sha256":hashlib.sha256(raw).hexdigest(),"registered_ciks":ciks}
        if "issuer_archives" in scope:
            frozen = scope["issuer_archives"]
            if any(not isinstance(frozen.get(t),str) or urlsplit(frozen[t]).scheme!="https" for t in tickers):
                raise ValueError("missing registered official issuer archive")
            if issuer_registry and any(registry.get(t,{}).get("ir_home")!=frozen[t] for t in tickers):
                raise ValueError("issuer archive differs from pre-registration")
            registry = {t:{**registry.get(t,{}),"ir_home":frozen[t]} for t in tickers}
        if scope.get("closed_windows_only"):
            registration["closed_windows_only"] = True
    config = _json({"start": start.isoformat(), "end": end.isoformat(), "caches": caches, **registration,
                    "registry": registry, "implementation_sha256":fingerprint(),
                    "simulate_model": simulate_model, "versions": _VERSIONS,
                    **({"live_model_id": live_model_id} if live_model_id else {}),
                    "discovery_limits": _DISCOVERY_LIMITS})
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
        batch_audit.append(db, "batch_initialized", config_sha256=batch_audit.digest(json.loads(config)),
                           universe=tickers, seeds_sha256=batch_audit.digest(seeds),
                           manifest_seed_count=len(supplied), versions=_VERSIONS,
                           real_model_allowed=bool(live_model_id), network_allowed=bool(live_model_id))


def _stage_discovery(db, row, result, config, elapsed_ms):
    ticker = row["ticker"]
    summary = {key: value for key, value in result.items() if key not in {"attempts", "candidates"}}
    summary.update(origin="manifest" if row["supplied"] is not None else "cache_discovery",
                   candidate_links=0, rejected_links=0)
    links = []
    rejected = []
    for candidate in result["candidates"]:
        if not isinstance(candidate, dict):
            summary["rejected_links"] += 1
            rejected.append({"reason": "candidate must be an object"})
            continue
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
        except (ValueError, KeyError, TypeError) as exc:
            summary["rejected_links"] += 1
            rejected.append({"url": candidate.get("url"), "sha256": candidate.get("sha256"),
                             "reason": str(exc)})
            continue
        db.execute("INSERT OR IGNORE INTO document(digest) VALUES (?)", (digest,))
        count = db.execute("INSERT OR IGNORE INTO occurrence VALUES (?,?,?,?,?)",
                           (digest, ticker, url, source.value, published)).rowcount
        summary["candidate_links"] += count
        links.append({"url": url, "digest": digest, "new_occurrence": bool(count)})
    sec = summary.get("sec", {})
    ir = summary.get("ir", {})
    gaps = [key for key in ("start_precedes_recent", "budget_limited") if sec.get(key)]
    if sec.get("status") != "examined":
        gaps.append(sec.get("status", "sec_scope_unavailable"))
    if ir.get("status") == "home_unavailable" or ir.get("budget_limited") or ir.get("archive_stop") == "page_unavailable":
        gaps.append("ir_snapshot_or_budget_gap")
    if any(item["action"] == "defer" for item in summary.get("recovery_decisions", [])):
        gaps.append("source_attempt_deferred")
    if summary.get("review_leads") or ir.get("unresolved_articles") or ir.get("unresolved_navigation"):
        gaps.append("unresolved_discovery_leads")
    if sec.get("archive_page_gaps") or sec.get("archive_page_limit_reached"):
        gaps.append("sec_archive_gap")
    # A failure in the first cache can be repaired by a later approved cache.
    # Replay records the final decision for each lookup. Live manifests instead
    # report the transport attempts directly.
    if "recovery_decisions" not in result and any(
            a.get("outcome") not in {"OK","CACHED"} for a in result.get("attempts",[])):
        gaps.append("source_attempt_incomplete")
    if rejected:
        gaps.append("candidate_rejected")
    summary["coverage_gaps"] = gaps
    if summary["candidate_links"]:
        summary["discovery_outcome"] = "candidate_found"
    elif gaps:
        summary["discovery_outcome"] = "source_gap"
    else:
        summary["discovery_outcome"] = "no_candidate_in_examined_scope"
    db.execute("UPDATE discovery SET result=?, elapsed_ms=? WHERE ticker=?",
               (_json(summary), elapsed_ms, ticker))
    batch_audit.append(db, "discovery_recorded", ticker=ticker, summary=summary, candidate_links=links,
                       rejected=rejected, attempts=result.get("attempts", []))


def _verified_audit(db, config):
    audit = batch_audit.read(db)
    if audit["status"] == "legacy_unavailable":
        return audit
    entries = audit["entries"]
    seeds = [tuple(row) for row in db.execute("SELECT ticker,supplied FROM discovery ORDER BY ticker")]
    if (not entries or entries[0].get("config_sha256") != batch_audit.digest(config)
            or entries[0].get("seeds_sha256") != batch_audit.digest(seeds)):
        raise ValueError("batch inputs do not match the audit trail")
    specifications = (
        ("discovery", "ticker", "discovery_recorded"),
        ("document", "digest", "document_recorded"),
        ("model", "digest", "model_recorded"),
    )
    for table, key, action in specifications:
        recorded = {
            entry[key]: (batch_audit.digest(entry["summary"]) if table == "discovery"
                         else entry["result_sha256"])
            for entry in entries if entry["action"] == action
        }
        stored = {row[0]: batch_audit.digest(json.loads(row[1])) for row in db.execute(
            f"SELECT {key},result FROM {table} WHERE result IS NOT NULL")}
        if recorded != stored:
            raise ValueError(f"{table} results do not match the audit trail")
    return audit


def _read_document(db, digest, fetchers):
    links = [dict(row) for row in db.execute(
        "SELECT ticker,url,source_type,published FROM occurrence WHERE digest=? ORDER BY url,ticker", (digest,))]
    failures = []
    attempts = []
    for url in dict.fromkeys(link["url"] for link in links):
        for slot, fetcher in enumerate(fetchers, 1):
            attempt = {"url": url, "cache_slot": slot, "expected_sha256": digest}
            attempts.append(attempt)
            try:
                parsed = _read_snapshot({"url": url, "sha256": digest}, fetcher.cache_dir,
                                        parse_snapshot=fetcher.parse_snapshot)
            except FileNotFoundError:
                failures.append("missing")
                attempt["outcome"] = "missing"
                continue
            except ValueError:
                failures.append("invalid")
                attempt["outcome"] = "invalid"
                continue
            except OSError:
                failures.append("unreadable")
                attempt["outcome"] = "unreadable"
                continue
            attempt["outcome"] = "selected"
            source_type = next(link["source_type"] for link in links if link["url"] == url)
            publication_dates = sorted({link["published"] for link in links})
            evidence_dates = {link["published"] for link in links if link["url"] == url and link["published"]}
            doc = SourceDocument(digest, url, SourceType(source_type), "", 200, True,
                                 sha256=digest, text=parsed["text"],
                                 published_at=next(iter(evidence_dates)) if len(evidence_dates) == 1 else None)
            # Document-level selection is independent of ticker and vendor claim.
            chunks = select_chunks(doc.text, doc.doc_id)
            prepared = ReferenceInput(chunks, *build_reference_prompt(doc, chunks, parsed["tables"]))
            reviews, unresolved = {}, {}
            for day in publication_dates:
                trace = []
                reviews[day] = rule_reference_reviews(prepared, day, diagnostics=trace)
                if not reviews[day] and trace:
                    unresolved[day] = [{"source": t["source"], "field_errors": t["field_errors"],
                                        "declaration_recognized": t["declaration"]["recognized"],
                                        "rate_spans": [m["span"] for m in t["rate"]["matches"]],
                                        "date_roles": sorted(t["date_fields"])} for t in trace]
            result = {"evidence_url": url, "rules_by_publication_date": reviews,
                      "unresolved_rules_by_publication_date": unresolved,
                      "omitted_rows": prepared.omitted_rows, "references": len(prepared.sources),
                      "snapshot_attempts": attempts}
            return result, prepared
    return {"snapshot_failures": dict(Counter(failures)), "snapshot_attempts": attempts}, None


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


def _stage_document(db, digest, result, prepared, enable_model, elapsed_ms, *, live=False):
    decision = "snapshot_unavailable"
    if prepared is not None:
        result["model_route"] = _model_route(digest, result, prepared)
        decision = result["model_route"] or ("no_usable_references" if not prepared.sources else "rule_only")
        if result["model_route"]:
            result["review_next_step"] = "queue_model_review" if enable_model else "manual_evidence_review"
        if enable_model and result["model_route"]:
            bundle = {"system": prepared.system, "user": prepared.user,
                      "sources": list(prepared.sources.values())}
            prompt = prepared.system + prepared.user
            estimate = len(prompt.encode("utf-8")) + 128 if live else estimate_tokens(prompt)
            db.execute("INSERT INTO model(digest,prepared,estimated_input,priority) VALUES (?,?,?,?)",
                       (digest, _json(bundle), estimate,
                        _MODEL_ROUTES.index(result["model_route"])))
    db.execute("UPDATE document SET status=?,result=?,elapsed_ms=? WHERE digest=?",
               ("done" if prepared is not None else "snapshot_unavailable", _json(result), elapsed_ms, digest))
    batch_audit.append(db, "document_recorded", digest=digest, decision=decision,
                       snapshot_attempts=result["snapshot_attempts"], result_sha256=batch_audit.digest(result),
                       model_enqueued=bool(prepared is not None and enable_model and result["model_route"]))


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


def _live_model(bundle, client, timeout):
    response = client.complete(system=bundle["system"], user=bundle["user"],
                               max_output_tokens=_OUTPUT_LIMIT, timeout=timeout)
    if response.skipped:
        return {"deferred":response.error_kind or "model_unavailable"}
    if not response.ok:
        raise OSError(response.error_kind or "provider_error")
    sources = {(source["paragraph_id"],) if "paragraph_id" in source else
               (source["table_id"], source["row_id"]): (source, context, table)
               for source, context, table in bundle["sources"]}
    if response.finish_reason != "stop":
        valid, errors, events = False, ["incomplete_model_response"], []
    else:
        valid, errors, events = resolve_reference_output(response.text, sources)
    return {"model_id": response.model_id, "usage_event_id": response.usage_event_id,
            "usage_basis": "cached" if response.cached else "reported" if response.usage_known else "reserved",
            "input_tokens": response.input_tokens, "output_tokens": response.output_tokens,
            "schema_ok": valid, "errors": errors, "events": events}


def _run_one_model(db, limits, deadline, client=None, *, task_id=None):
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
    charge = row["estimated_input"] + _OUTPUT_LIMIT
    with db:
        db.execute("UPDATE model SET status='in_flight',charge=? WHERE digest=?",
                   (charge, row["digest"]))
        batch_audit.append(db, "model_reserved", actor="scheduler", digest=row["digest"],
                           charge=charge, estimated_input=row["estimated_input"], output_limit=_OUTPUT_LIMIT,
                           prompt_sha256=batch_audit.digest(bundle), provider=client.model_id if client else "fixture")
    try:
        timeout = max(0, deadline - time.monotonic())
        if client:
            symbols = [r[0] for r in db.execute("SELECT DISTINCT ticker FROM occurrence WHERE digest=?",
                                                (row["digest"],))]
            with scope(task="us-batch", task_id=task_id, document_id=row["digest"], tickers=symbols):
                result = _live_model(bundle, client, timeout)
        else:
            result = _fixture_model(bundle, timeout)
    except OSError as exc:
        with db:
            db.execute("UPDATE model SET status='uncertain',prepared=NULL WHERE digest=?", (row["digest"],))
            batch_audit.append(db, "model_uncertain", actor="scheduler", digest=row["digest"],
                               charge=charge, reason=type(exc).__name__)
        return "worked"
    if result.get("deferred"):
        with db:
            db.execute("UPDATE model SET status='pending',charge=0 WHERE digest=?",(row["digest"],))
            batch_audit.append(db,"model_deferred",actor="scheduler",digest=row["digest"],reason=result["deferred"])
        return result["deferred"]
    with db:
        db.execute("""UPDATE model SET status='done',prepared=NULL,charge=?,result=?,elapsed_ms=?
                      WHERE digest=?""",
                   (charge if result["usage_basis"] == "reserved" else result["input_tokens"] + result["output_tokens"], _json(result),
                    round((time.monotonic() - start) * 1000), row["digest"]))
        batch_audit.append(db, "model_recorded", actor="live_model" if client else "fixture_model", digest=row["digest"],
                           result_sha256=batch_audit.digest(result), usage_basis=result["usage_basis"],
                           input_tokens=result["input_tokens"], output_tokens=result["output_tokens"],
                           schema_ok=result["schema_ok"])
    return "worked"


def run(path, *, max_jobs=30, max_seconds=30, total_model_calls=None,
        total_model_tokens=None, retry_snapshots=False, model_client=None, slice_model_ceiling=None):
    if not 1 <= max_jobs or not 0 < max_seconds < float("inf"):
        raise ValueError("work slice limits must be positive and finite")
    start = time.monotonic()
    deadline = start + max_seconds
    done = Counter()
    with _connect(path, writer=True) as db:
        batch = db.execute("SELECT * FROM batch").fetchone()
        config = json.loads(batch["config"])
        if config.get("closed_windows_only"):
            from zoneinfo import ZoneInfo
            if datetime.now(ZoneInfo("America/New_York")).date() <= date.fromisoformat(config["end"]):
                raise ValueError("registered US disclosure window has not closed")
        if config["versions"] != _VERSIONS:
            raise ValueError("batch policy version changed; initialize a new batch for replay")
        if config.get("implementation_sha256") and config["implementation_sha256"]!=fingerprint():
            raise ValueError("installed implementation differs from the frozen batch; initialize a new replay")
        _verified_audit(db, config)
        current = (batch["model_calls"], batch["model_tokens"])
        limits = tuple(old if new is None else new for old, new in
                       zip(current, (total_model_calls, total_model_tokens)))
        if any(new < old for old, new in zip(current, limits)):
            raise ValueError("total model budgets can only increase")
        live_id = config.get("live_model_id")
        if live_id != getattr(model_client, "model_id", None):
            raise ValueError("run the batch with the model selected at initialization")
        if any(limits) and not (config["simulate_model"] or live_id):
            raise ValueError("model budgets require an enabled batch model")
        with db:
            db.execute("UPDATE batch SET model_calls=?, model_tokens=?", limits)
            batch_audit.append(db, "slice_started", actor="scheduler", max_jobs=max_jobs, max_seconds=max_seconds,
                               max_model_calls=limits[0], max_model_tokens=limits[1],
                               retry_snapshots=retry_snapshots)
            for row in db.execute("SELECT digest,charge FROM model WHERE status='in_flight'"):
                batch_audit.append(db, "model_uncertain", actor="scheduler", digest=row["digest"],
                                   charge=row["charge"], reason="interrupted_before_result_commit")
            db.execute("UPDATE model SET status='uncertain',prepared=NULL WHERE status='in_flight'")
            if retry_snapshots:
                count = db.execute("UPDATE document SET status='pending' WHERE status='snapshot_unavailable'").rowcount
                batch_audit.append(db, "snapshots_requeued", actor="scheduler", documents=count)
        if slice_model_ceiling is not None:
            limits = tuple(min(local,shared) for local,shared in zip(limits,slice_model_ceiling))
            with db:
                batch_audit.append(db,"shared_budget_applied",actor="scheduler",calls=limits[0],tokens=limits[1])
        recorder = Recorder(_POLICY_VERSION)
        fetchers = [_PinnedCache(cache, recorder, mode="replay", content_parse=True)
                    for cache in config["caches"]]
        for fetcher in fetchers:
            fetcher.parsed_cache_dir = Path(path).resolve().with_suffix(".parsed")
        replay = _DiscoveryReplay(fetchers, recorder)
        sec = SecAdapter(replay)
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
                    attempt_start, decision_start = len(recorder.attempts), len(replay.decisions)
                    try:
                        result = discover(replay, [row["ticker"]], *window,
                                          issuer_registry=config["registry"], sec_adapter=sec, registered_ciks=config.get("registered_ciks"),
                                          **config["discovery_limits"])["securities"][0]
                    except (OSError, ValueError, KeyError, IndexError) as exc:
                        result = {"ticker": row["ticker"], "candidates": [],
                                  "sec": {"status": "discovery_failed", "complete": False,
                                          "error_type": type(exc).__name__},
                                  "attempts": [asdict(a) for a in recorder.attempts[attempt_start:]]}
                    result["recovery_decisions"] = replay.decisions[decision_start:]
                with db:
                    _stage_discovery(db, row, result, config, round((time.monotonic() - started) * 1000))
                done["discovery"] += 1
                continue
            row = db.execute("SELECT digest FROM document WHERE status='pending' ORDER BY digest LIMIT 1").fetchone()
            if row is not None:
                result, prepared = _read_document(db, row["digest"], fetchers)
                with db:
                    _stage_document(db, row["digest"], result, prepared, config["simulate_model"] or live_id,
                                    round((time.monotonic() - started) * 1000), live=bool(live_id))
                done["document"] += 1
                continue
            reason = _run_one_model(db, limits, deadline, model_client, task_id=str(Path(path).resolve()))
            if reason != "worked":
                break
            done["model"] += 1
            reason = "job_limit"
        result = {"stop_reason": reason, "jobs_completed": dict(done),
                "elapsed_ms": round((time.monotonic() - start) * 1000),
                "parse_cache": {"hits": sum(f.parse_cache_hits for f in fetchers),
                                "misses": sum(f.parse_cache_misses for f in fetchers)}}
        with db:
            batch_audit.append(db, "slice_stopped", actor="scheduler", **result)
        return result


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
        reported = Counter()
        live = bool(json.loads(batch["config"]).get("live_model_id"))
        for row in models:
            if row["status"] == "done":
                if row["result"]["usage_basis"] == "reserved":
                    continue
                counter = reported if live else usage
                counter.update({key: row["result"][key] for key in ("input_tokens", "output_tokens")})
        return {"mode": "pinned_sources_live_model" if live else "offline_replay",
                "real_model_calls": sum(row["status"] == "done" and row["result"]["usage_basis"]!="cached" for row in models) if live else 0, "config": json.loads(batch["config"]),
                "audit": _verified_audit(db, json.loads(batch["config"])),
                "summary": {
                    "securities": len(coverage),
                    "sec_status": dict(Counter(s.get("sec", {}).get("status", s.get("status", "pinned_documents_only"))
                                               for s in coverage)),
                    "discovery_outcomes": dict(Counter(s.get("discovery_outcome", "pending_or_legacy") for s in coverage)),
                    "document_jobs": dict(Counter(d["status"] for d in documents)),
                    "occurrences": sum(len(d["links"]) for d in documents),
                    "model_routes": dict(Counter(d["result"]["model_route"] for d in documents
                                                 if d["status"] == "done" and d["result"]["model_route"])),
                    "model_jobs": dict(Counter(row["status"] for row in models)),
                    "simulated_usage": dict(usage),
                    **({"reported_usage": dict(reported), "uncertain_model_jobs": sum(
                        row["status"] in ("in_flight", "uncertain") for row in models)} if live else {}),
                    "model_budget": {"total_calls": batch["model_calls"], "total_tokens": batch["model_tokens"],
                                     "reserved_or_spent_calls": sum(row["status"] != "pending" for row in models),
                                     "reserved_or_spent_tokens": sum(row["charge"] for row in models)},
                },
                "coverage": coverage, "documents": documents, "model": models}
