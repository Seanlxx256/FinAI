"""Build the portfolio evidence-gap queue and replay matched A/B/C evaluations."""

import argparse
import hashlib
import json
import re
import sqlite3
import sys
from collections import Counter, defaultdict
from contextlib import closing
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from time import perf_counter
from uuid import uuid4

import stage5
from acquisition_audit import acquisition_audit, exhibit_links
from ai_batch_provider import official_domains, propose, safe_candidate, usage_totals
from fetch import HOSTS, ROOT
from stage3 import DATABASE, key, read_source
from stage3_collect import Collector, STORE, atomic_write, put_json, read_json


OUTPUT = ROOT / "runs/ai-batch"
STAGE3 = ROOT / "runs/stage3"
ARCHIVE = ROOT / "data/ai-batch"
FAMILIES = ("CASH_DIVIDEND", "STOCK_SPLIT", "REVERSE_STOCK_SPLIT", "SPIN_OFF", "CASH_MERGER")
KEYWORDS = {
    "CASH_DIVIDEND": r"\b(?:cash dividend|supplemental dividend|special dividend|dividend history)\b",
    "STOCK_SPLIT": r"\b(?:stock split|forward split)\b",
    "REVERSE_STOCK_SPLIT": r"\breverse (?:stock )?split\b",
    "SPIN_OFF": r"\bspin[- ]off\b",
    "CASH_MERGER": r"\b(?:cash merger|cash acquisition|all-cash|completed the acquisition)\b",
}
TASK_TERMS = {
    "ex_date": ("ex dividend", "ex date"),
    "completion_evidence": ("completed", "effected", "stock split"),
    "currency": ("currency", "USD"),
    "legal_effective_date": ("effective", "certificate"),
    "share_conversion_filing": ("conversion", "merger"),
}
PRIORITIES = {
    "CONFLICT": 0, "CONTEXT": 1, "FIELD_GAP": 2, "EVENT_LEAD": 3,
    "SOURCE_GAP": 4, "COVERAGE_GAP": 5,
}


def file_hash(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def jsonl(path, rows):
    atomic_write(path, "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows).encode())


def quarters(lower, upper):
    first, end = date.fromisoformat(lower), date.fromisoformat(upper)
    start = date(first.year, ((first.month - 1) // 3) * 3 + 1, 1)
    while start <= end:
        following = date(start.year + (start.month == 10), 1 if start.month == 10 else start.month + 3, 1)
        yield max(start, first).isoformat(), min(following - timedelta(days=1), end).isoformat()
        start = following


def family_for(label):
    for family in ("REVERSE_STOCK_SPLIT", "SPIN_OFF", "STOCK_SPLIT", "CASH_MERGER", "CASH_DIVIDEND"):
        if re.search(KEYWORDS[family], label or "", re.I):
            return family
    return None


def task(ticker, kind, field, as_of, family=None, event=None, source=None, trigger=None):
    event_id = event["event_id"] if event else None
    version = key(event_id, json.dumps(event, ensure_ascii=False, sort_keys=True)) if event else None
    context = None
    if event:
        fields = event.get("fields", {})
        scalar = {name: value.get("value", value) if isinstance(value, dict) else value
                  for name, value in fields.items() if name not in {"cash_distributions", "separate_dividend_candidate"}}
        context = {"route": event["route"], "status": event["status"], "anchor": event["effective_anchor"],
                   "fields": scalar, "documents": [{"url": doc["url"], "role": doc["role"]}
                                                    for doc in event.get("documents", [])]}
    source = source or {}
    return {
        "task_id": key(ticker, kind, field, as_of, family, event_id, version, source, trigger)[:24],
        "ticker": ticker, "kind": kind, "field": field, "as_of": as_of, "family": family,
        "event_id": event_id, "evidence_version": version, "event_context": context, "source": source, "trigger": trigger,
        "classification_history": [{"kind": kind, "trigger": trigger}],
        "A": {"outcome": "UNRESOLVED"},
    }


def make_queue(data):
    lower, upper = data["summary"]["window"]
    events = defaultdict(list)
    candidates = defaultdict(list)
    signals = defaultdict(list)
    for row in data["events"]:
        events[row["ticker"]].append(row)
    for row in data["candidates"]:
        candidates[row["ticker"]].append(row)
    for row in data["dividend-signals"]:
        signals[row["ticker"]].append(row)
    tasks, cells = [], []
    for row in data["coverage"]:
        ticker = row["ticker"]
        source = row["sources"]
        sec = source.get("submissions", {})
        filed = [c for c in candidates[ticker] if c.get("filed")]
        event_rows = events[ticker]
        for event in event_rows:
            cutoff = event.get("as_of", upper)
            for field in sorted(set(event.get("missing", [])) | set(event.get("review_fields", []))):
                tasks.append(task(ticker, "FIELD_GAP", field, cutoff, event["event_type"], event,
                                  trigger="missing_field" if field in event.get("missing", []) else "review_field"))
            for field in event.get("conflicts", []):
                tasks.append(task(ticker, "CONFLICT", field, cutoff, event["event_type"], event,
                                  trigger="multiple_values"))
            for flag in event.get("flags", []):
                tasks.append(task(ticker, "CONTEXT", flag, cutoff, event["event_type"], event,
                                  trigger="event_flag"))
        for candidate in candidates[ticker]:
            family = family_for(candidate.get("label"))
            if not family:
                continue
            related = [event for event in event_rows if event["event_type"] == family]
            # A dated lead close to a known event is ambiguous. Preserve it as a lead,
            # requiring explicit identity matching before it can count as a new event.
            tasks.append(task(ticker, "EVENT_LEAD", "event_identity", upper, family,
                              source={k: candidate[k] for k in ("id", "url", "label", "filed") if k in candidate},
                              trigger="official_metadata_keyword" if not related else "compare_to_existing_events"))
        for role, entry in source.items():
            if not entry["has_snapshot"] and role != "dividend_facts":
                tasks.append(task(ticker, "SOURCE_GAP", role, upper, source={
                    "url": entry["url"], "status": entry["state"],
                }, trigger="no_base_snapshot"))
        observed_shards = [shard for entry in source.values() for shard in entry.get("historical_shards", [])]
        for shard in observed_shards:
            if not shard["has_snapshot"]:
                tasks.append(task(ticker, "SOURCE_GAP", "historical_shard", upper,
                                  source=shard, trigger="no_historical_snapshot"))
        for low, high in quarters(lower, upper):
            recent = sec.get("index_latest")
            identity_ok = sec.get("state") not in {"IDENTITY_MISMATCH", "TICKER_NOT_CONFIRMED"}
            sec_metadata = bool(sec.get("has_snapshot") and identity_ok and sec.get("index_earliest")
                                and sec["index_earliest"] <= low and recent and recent >= low
                                and all(shard["has_snapshot"] for shard in observed_shards
                                        if shard["from"] <= high and shard["to"] >= low))
            period_filed = [c for c in filed if low <= c["filed"] <= high]
            for family in FAMILIES:
                period_events = [e["event_id"] for e in event_rows if e["event_type"] == family
                                 and low <= e["effective_anchor"] <= high]
                leads = [c["id"] for c in period_filed if family_for(c.get("label")) == family]
                quarterly = [s["id"] for s in signals[ticker] if family == "CASH_DIVIDEND"
                             and low <= s["period_end"] <= high]
                state = ("SIGNALS_PRESENT" if period_events or leads or quarterly else
                         "NO_SIGNALS_IN_CHECKED_INDEX" if sec_metadata else "COVERAGE_UNKNOWN")
                cells.append({
                    "ticker": ticker, "from": low, "to": high, "family": family, "state": state,
                    "sec_metadata": sec_metadata, "event_ids": period_events, "candidate_ids": leads,
                    "quarterly_signal_ids": quarterly,
                    "body_coverage": "INSUFFICIENT_FOR_ABSENCE_CLAIM",
                    "sources": {name: entry["state"] for name, entry in source.items()},
                })
    for row in data["followups"]:
        if not row["has_snapshot"]:
            tasks.append(task(row["ticker"], "SOURCE_GAP", "filing_body", upper,
                              source={k: row[k] for k in ("url", "status", "error")},
                              trigger="followup_body_unavailable"))
    queued = {row["ticker"] for row in tasks}
    for ticker in sorted(set(row["ticker"] for row in data["coverage"]) - queued):
        tasks.append(task(ticker, "COVERAGE_GAP", "body_coverage", upper, trigger="metadata_only_sample"))
    unique = {row["task_id"]: row for row in tasks}
    return cells, sorted(unique.values(), key=lambda t: (PRIORITIES[t["kind"]],
                                                         len(events[t["ticker"]]), t["ticker"], t["task_id"]))


def find_local(conn, req):
    terms = TASK_TERMS.get(req["field"], ())
    if not terms and req["family"]:
        terms = {
            "CASH_DIVIDEND": ("cash dividend",), "STOCK_SPLIT": ("stock split",),
            "REVERSE_STOCK_SPLIT": ("reverse split",), "SPIN_OFF": ("spin off",),
            "CASH_MERGER": ("merger", "acquisition"),
        }[req["family"]]
    if not terms:
        return []
    query = " OR ".join('"' + phrase + '"' for phrase in terms)
    return [
        {"kind": kind, "url": url, "snippet": snippet}
        for kind, url, snippet in conn.execute(
            """SELECT kind,url,snippet(official_fts,3,'[',']',' … ',22)
               FROM official_fts WHERE official_fts MATCH ? AND ticker=?
               ORDER BY bm25(official_fts), url, rowid LIMIT 3""", (query, req["ticker"])
        )
    ]


def pilot_results(report):
    return {(case["event_id"], case["gap"], case["as_of"]): case for case in report["cases"]}


def evaluate(task_row, local, pilot):
    started = perf_counter()
    b = {"outcome": "LOCAL_CANDIDATES" if local else "UNRESOLVED", "local_hits": local}
    c = {"outcome": "NOT_RUN", "reason": "NO_RECORDED_OR_LIVE_MODEL_DECISION"}
    if pilot:
        rule = pilot["gap_rules"]
        b.update(outcome=rule["outcome"], rule_attempt=rule)
        c = {**pilot["ai"], "origin": "RECORDED_INTERACTIVE_SEARCH",
             "queries": pilot.get("planned_queries", []), "token_usage": None}
        if c["outcome"] == "SUPPORTED" and b["outcome"] != "SUPPORTED":
            supported = [item for item in c["candidates"] if item["outcome"] == "SUPPORTED"]
            if len(supported) == 1:
                saved = supported[0]
                result = stage5.evaluate_doc(saved["role"], saved["url"], pilot["rule_candidate"], pilot, stage5.STORE)
                if result["outcome"] == "SUPPORTED" and result["proof"]["sha256"] == saved["proof"]["sha256"]:
                    c["verified_increment"] = {"kind": "FIELD_COMPLETED", "field": task_row["field"],
                                               "effective_date": result["effective_date"],
                                               "proof": result["proof"], "publication": result["publication"],
                                               "new_per_old": result["new_per_old"]}
                else:
                    c["outcome"] = "RECORDED_EVIDENCE_REPLAY_FAILED"
    task_row.update(B=b, C=c, local_elapsed_ms=round((perf_counter() - started) * 1000, 3))


def measurement(num, den):
    return {"numerator": num, "denominator": den, "value": num / den if den else None}


def adjudicated_metrics(tasks, labels):
    # The optional file labels tasks independently. No unlabeled task enters a denominator.
    methods = {}
    for mode in ("A", "B", "C"):
        rows = [(t, labels[t["task_id"]][mode]) for t in tasks if t["task_id"] in labels
                and mode in labels[t["task_id"]]]
        event_rows = [label for t, label in rows if t["kind"] == "EVENT_LEAD"]
        field_rows = [label for t, label in rows if t["kind"] in {"FIELD_GAP", "CONFLICT"}]
        def score(items, denominator):
            eligible = [item for item in items if item.get(denominator) is True]
            return measurement(sum(item.get("correct") is True for item in eligible), len(eligible))
        audited = [label for _, label in rows if type(label.get("evidence_valid")) is bool]
        automatic = [label for _, label in rows if label.get("automatic") is True
                     and type(label.get("correct")) is bool]
        methods[mode] = {
            "tasks_labeled": len(rows),
            "event_precision": score(event_rows, "submitted"),
            "event_recall": score(event_rows, "expected"),
            "field_precision": score(field_rows, "submitted"),
            "field_correct_fill": score(field_rows, "expected"),
            "evidence_validity": measurement(sum(r["evidence_valid"] for r in audited), len(audited)),
            "automatic_error_rate": measurement(sum(not r["correct"] for r in automatic), len(automatic)),
            "cutoff_violations": (sum(r.get("cutoff_violation") is True for _, r in rows) if rows else None),
        }
    return methods


def summarize(tasks, cells, attempts, labels):
    durations = sorted(round(t["elapsed_ms"], 3) for t in tasks)
    usage = usage_totals(attempts)
    increments = Counter(t["C"]["verified_increment"]["kind"] for t in tasks if t["C"].get("verified_increment"))
    reviewed = {"PROPOSAL_REVIEW", "CONFLICT_REVIEW", "ARCHIVED_REVIEW", "INCONCLUSIVE"}
    network = [a for a in attempts if a["kind"] == "OFFICIAL_FETCH"]
    return {
        "securities": len({cell["ticker"] for cell in cells}), "coverage_cells": len(cells),
        "coverage_states": dict(Counter(cell["state"] for cell in cells)),
        "task_count": len(tasks), "tasks_by_kind": dict(Counter(t["kind"] for t in tasks)),
        "outcomes": {mode: dict(Counter(t[mode]["outcome"] for t in tasks)) for mode in ("A", "B", "C")},
        "C_minus_B_verified": {name: increments[name] for name in ("EVENT_ADDED", "FIELD_COMPLETED", "VALUE_CORRECTED")},
        "token_usage": usage, "token_per_increment": {
            name: usage["total_tokens"] / count if usage["total_tokens"] is not None and count else None
            for name, count in ((name, increments[name]) for name in ("EVENT_ADDED", "FIELD_COMPLETED", "VALUE_CORRECTED"))
        },
        "pending_review": sum(t["C"]["outcome"] in reviewed or t["kind"] in {"CONFLICT", "CONTEXT"} for t in tasks),
        "official_fetches": dict(Counter(a["status"] for a in network)),
        "adjudicated_metrics": adjudicated_metrics(tasks, labels),
        "task_elapsed_ms": {f"p{p}": durations[(len(durations) * p + 99) // 100 - 1] if durations else None
                            for p in (50, 95)},
        "input_scope": "Archived task replay. Independent labels required for accuracy metrics.",
    }


def archive_candidate(req, candidate, collector):
    url = candidate["url"]
    domains = official_domains(req["ticker"])
    if not safe_candidate(url, domains):
        return {"status": "URL_REJECTED", "url": url}
    HOSTS.update(domains)
    role = "candidate_" + key(req["ticker"], url)[:20]
    _, _, status = collector.fetch((req["ticker"], role, url))
    source = read_json(collector.store / "sources" / f"{req['ticker']}-{role}.json")
    snapshot = source.get("snapshot")
    result = {"status": status, "url": url, "error": source.get("error")}
    if not snapshot or not safe_candidate(snapshot["final_url"], domains):
        return result
    excerpt = " ".join((candidate.get("quote") or "").split())
    blob = collector.store / "blobs" / snapshot["sha256"]
    if file_hash(blob) != snapshot["sha256"]:
        return {**result, "status": "CHECKSUM_MISMATCH"}
    if snapshot["content_type"] == "application/pdf":
        excerpt_date = re.fullmatch(r"(?:page\s*)?(\d{1,3})", candidate.get("locator", ""), re.I)
        text = pdf_page_text(blob, int(excerpt_date[1])) if excerpt_date and excerpt else ""
    else:
        _, body = read_source(collector.store, req["ticker"], role)
        text = stage5.normalized_html(body) if snapshot["content_type"] == "text/html" and excerpt else ""
    offset = text.find(excerpt) if excerpt else -1
    result.update(sha256=snapshot["sha256"], byte_count=blob.stat().st_size, content_type=snapshot["content_type"])
    if offset >= 0:
        loc = ({"pdf_page": int(excerpt_date[1]), "normalized_page_chars": [offset, offset + len(excerpt)]}
               if snapshot["content_type"] == "application/pdf" else
               {"normalized_html_chars": [offset, offset + len(excerpt)]})
        result["located_quote"] = {"quote": excerpt, "locator": loc}
    return result


def pdf_page_text(path, page):
    dependencies = stage5.STORE / "dependencies"
    if dependencies.is_dir() and str(dependencies) not in sys.path:
        sys.path.insert(0, str(dependencies))
    try:
        from pypdf import PdfReader
        from pypdf.errors import PdfReadError
    except ImportError:
        return ""
    try:
        with path.open("rb") as stream:
            reader = PdfReader(stream, strict=False)
            if 1 <= page <= min(len(reader.pages), stage5.MAX_PDF_PAGES):
                return " ".join((reader.pages[page - 1].extract_text() or "").split())
    except (PdfReadError, OSError):
        return ""
    return ""


def run(output=OUTPUT, reports=STAGE3, database=DATABASE, labels_file=None, model=None, max_calls=0,
        contact=None, max_fetches=0, max_model_seconds=300, web_trace=None):
    started = datetime.now(timezone.utc)
    model_deadline = perf_counter() + max_model_seconds
    run_id = started.strftime("%Y%m%dT%H%M%SZ") + "-" + uuid4().hex[:10]
    names = ("coverage", "events", "candidates", "dividend-signals", "followups", "summary")
    paths = {name: reports / f"{name}.json" for name in names}
    paths["pilot"] = stage5.REPORT / "comparison.json"
    inputs = {name: file_hash(path) for name, path in paths.items()}
    inputs["local_index"] = file_hash(database)
    provider_version = file_hash(ROOT / "ai_batch_provider.py")
    data = {name: read_json(path) for name, path in paths.items()}
    labels = read_json(labels_file) if labels_file else {}
    cells, tasks = make_queue(data)
    completed_urls = {
        snapshot["url"] for file in (ARCHIVE / "sources").glob("*.json")
        if (snapshot := read_json(file).get("snapshot"))
        and (ARCHIVE / "blobs" / snapshot["sha256"]).is_file()
    }
    findings, audit_summary = acquisition_audit(data, archived_urls=completed_urls)
    audit_tasks = []
    for finding in findings:
        if finding["state"] == "BODY_NOT_ARCHIVED":
            req = task(finding["ticker"], "SOURCE_GAP", "filing_body", data["summary"]["window"][1],
                       source={k: finding[k] for k in ("url", "accession", "form", "score", "filing_index")},
                       trigger="low_score_sec_sample")
        elif finding["state"] in {"POSSIBLE_OMISSION", "REVIEW_POSSIBLE_MATCH"}:
            req = task(finding["ticker"], "EVENT_LEAD", "event_identity", data["summary"]["window"][1],
                       "CASH_DIVIDEND", source={k: finding[k] for k in ("url", "sha256", "locator", "record_date",
                                                                       "pay_date", "amount", "matches")},
                       trigger="independent_issuer_table_audit")
        else:
            continue
        finding["task_id"] = req["task_id"]
        audit_tasks.append(req)
    tasks.extend(audit_tasks)
    interactive = {}
    if web_trace:
        known = {row["task_id"] for row in tasks}
        for group in read_json(web_trace):
            for query in group["queries"]:
                if query["id"] not in known or query["id"] in interactive:
                    raise ValueError("Interactive search study does not match the current historical task queue.")
                interactive[query["id"]] = (query["q"], group["status"], group["returned_titles"])
    # Scheduled SEC samples get their own deterministic position ahead of ordinary
    # follow-ups when an operator explicitly enables a limited download pass.
    if contact and max_fetches:
        tasks.sort(key=lambda row: row["trigger"] != "low_score_sec_sample")
    pilots = pilot_results(data["pilot"])
    attempts = []
    calls = 0
    fetches = Counter()
    seen_tickers = set()
    cache = output / "proposal-cache"
    if model:
        cache.mkdir(parents=True, exist_ok=True)
    collector = None
    if contact and max_fetches:
        for folder in ("sources", "blobs", "versions"):
            (ARCHIVE / folder).mkdir(parents=True, exist_ok=True)
        collector = Collector(contact, ARCHIVE, "backfill",
                              content_types=("text/html", "application/json", "application/pdf"))
    with closing(sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True)) as conn:
        for req in tasks:
            timer = perf_counter()
            req["run_id"] = run_id
            local = find_local(conn, req)
            attempts.append({"run_id": run_id, "task_id": req["task_id"], "stage": "B",
                             "kind": "LOCAL_INDEX", "hits": len(local), "elapsed_ms": (perf_counter() - timer) * 1000})
            pilot = pilots.get((req["event_id"], req["field"], req["as_of"]))
            evaluate(req, local, pilot)
            if (collector and req["kind"] in {"SOURCE_GAP", "EVENT_LEAD"} and req["source"].get("url")
                    and req["trigger"] != "independent_issuer_table_audit"
                    and fetches["B"] < max_fetches):
                first = perf_counter()
                archived = archive_candidate(req, req["source"], collector)
                fetches["B"] += 1
                attempts.append({"run_id": run_id, "task_id": req["task_id"], "stage": "B",
                                 "kind": "OFFICIAL_FETCH", "elapsed_ms": (perf_counter() - first) * 1000, **archived})
                req["B"]["archived_source"] = archived
                if archived.get("sha256"):
                    req["B"]["outcome"] = "ARCHIVED_REVIEW"
                if req["source"].get("filing_index") and fetches["B"] < max_fetches:
                    first = perf_counter()
                    index = archive_candidate(req, {"url": req["source"]["filing_index"]}, collector)
                    fetches["B"] += 1
                    req["B"]["filing_index"] = index
                    if index.get("sha256") and index["content_type"] == "text/html":
                        role = "candidate_" + key(req["ticker"], index["url"])[:20]
                        _, html = read_source(collector.store, req["ticker"], role)
                        index["exhibits"] = exhibit_links(index["url"], html)
                    attempts.append({"run_id": run_id, "task_id": req["task_id"], "stage": "B",
                                     "kind": "OFFICIAL_FETCH", "elapsed_ms": (perf_counter() - first) * 1000, **index})
            if current := interactive.get(req["task_id"]):
                query, status, hits = current
                req["C"] = {"outcome": "INCONCLUSIVE" if status == "EXECUTED" else "MODEL_ERROR",
                            "reason": "The historical AI search has no approved evidence decision for this task.",
                            "origin": "INTERACTIVE_WEB_SEARCH"}
                attempts.append({"run_id": run_id, "task_id": req["task_id"], "stage": "C",
                                 "kind": "RECORDED_SEARCH", "usage": None, "queries": [query],
                                 "batch_result_titles": hits, "search_status": status})
            elif pilot:
                attempts.append({"run_id": run_id, "task_id": req["task_id"], "stage": "C",
                                 "kind": "RECORDED_SEARCH", "usage": None,
                                 "queries": pilot.get("planned_queries", []), "network_replayed": False})
            elif model:
                cache_path = cache / (key(model, provider_version, req["task_id"], local, inputs) + ".json")
                cached = read_json(cache_path) if cache_path.is_file() else {}
                remaining = model_deadline - perf_counter()
                if cached and datetime.fromisoformat(cached["expires_at"]) > started:
                    req["C"] = {**cached["proposal"], "origin": "MODEL_CACHE"}
                    attempts.append({"run_id": run_id, "task_id": req["task_id"], "stage": "C",
                                     "kind": "MODEL_CACHE", "original_run_id": cached["run_id"]})
                elif calls < max_calls and req["ticker"] not in seen_tickers and remaining >= 1:
                    calls += 1
                    seen_tickers.add(req["ticker"])
                    req["C"], attempt = propose(model, req, local, timeout=min(35, remaining))
                    attempts.append({"run_id": run_id, "task_id": req["task_id"], "stage": "C", **attempt})
                    if req["C"]["outcome"] in {"PROPOSAL_REVIEW", "ABSTAINED"}:
                        expiry = started + timedelta(days=7 if req["C"]["outcome"] == "ABSTAINED" else 30)
                        put_json(cache_path, {"expires_at": expiry.isoformat(), "run_id": run_id, "proposal": req["C"]})
                    if attempt.get("http_status") in {401, 403, 429} or attempt["kind"] == "MODEL_SKIPPED":
                        model_deadline = perf_counter()
                else:
                    req["C"]["reason"] = "RUN_OR_SECURITY_MODEL_BUDGET"
                for candidate in req["C"].get("candidates", []):
                    if not collector or fetches["C"] >= max_fetches:
                        break
                    first = perf_counter()
                    archived = archive_candidate(req, candidate, collector)
                    fetches["C"] += 1
                    attempts.append({"run_id": run_id, "task_id": req["task_id"], "stage": "C",
                                     "kind": "OFFICIAL_FETCH", "elapsed_ms": (perf_counter() - first) * 1000, **archived})
                    candidate["archive"] = archived
            req["elapsed_ms"] = (perf_counter() - timer) * 1000
    metrics = summarize(tasks, cells, attempts, labels)
    metrics["acquisition_audit"] = audit_summary
    directory = output / run_id
    directory.mkdir(parents=True)
    manifest = {
        "run_id": run_id, "started_at": started.isoformat(), "finished_at": datetime.now(timezone.utc).isoformat(),
        "window": data["summary"]["window"], "input_sha256": inputs,
        "label_sha256": file_hash(labels_file) if labels_file else None,
        "code_sha256": {name: file_hash(ROOT / name) for name in
                        ("acquisition_audit.py", "ai_batch.py", "ai_batch_provider.py", "stage5.py")},
        "model": model, "max_calls": max_calls, "max_fetches_per_stage": max_fetches,
        "max_model_seconds": max_model_seconds,
        "interactive_trace_sha256": file_hash(web_trace) if web_trace else None,
        "mode": "INTERACTIVE_WEB_SEARCH" if web_trace else
                "MODEL_ASSISTED" if model else "OFFICIAL_FETCH" if collector else "OFFLINE_REPLAY",
    }
    for row in cells:
        row["run_id"] = run_id
    for i, row in enumerate(attempts, 1):
        row["attempt_id"] = i
    jsonl(directory / "coverage.jsonl", cells)
    jsonl(directory / "acquisition_audit.jsonl", ({**row, "run_id": run_id} for row in findings))
    jsonl(directory / "tasks.jsonl", tasks)
    jsonl(directory / "attempts.jsonl", attempts)
    jsonl(directory / "verified_increments.jsonl", ({
        "run_id": run_id, "task_id": t["task_id"], "event_id": t["event_id"],
        "parent_version_id": t["evidence_version"], "as_of": t["as_of"],
        "version_id": key(t["evidence_version"], t["as_of"], t["C"]["verified_increment"]),
        **t["C"]["verified_increment"],
    } for t in tasks if t["C"].get("verified_increment")))
    put_json(directory / "run_manifest.json", manifest)
    put_json(directory / "metrics.json", metrics)
    put_json(output / "latest.json", {"run_id": run_id})
    return directory, metrics


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--labels", type=Path, help="Optional independent task adjudications, keyed by task ID and stage.")
    cli.add_argument("--model", help="Enable a bounded OpenAI Responses API pass.")
    cli.add_argument("--max-calls", type=int, default=0)
    cli.add_argument("--contact", help="Operator contact for optional official source downloads.")
    cli.add_argument("--max-fetches", type=int, default=0)
    cli.add_argument("--max-model-seconds", type=int, default=300)
    cli.add_argument("--web-trace", type=Path, help="Completed interactive searches for this exact task queue.")
    args = cli.parse_args()
    if not 0 <= args.max_calls <= 50 or bool(args.model) != bool(args.max_calls):
        cli.error("Supply --model with --max-calls between 1 and 50, or omit both.")
    if not 0 <= args.max_fetches <= 50 or bool(args.contact) != bool(args.max_fetches):
        cli.error("Supply --contact with --max-fetches between 1 and 50, or omit both.")
    if args.max_model_seconds < 1:
        cli.error("--max-model-seconds must be positive.")
    directory, metrics = run(labels_file=args.labels, model=args.model, max_calls=args.max_calls,
                             contact=args.contact, max_fetches=args.max_fetches, max_model_seconds=args.max_model_seconds,
                             web_trace=args.web_trace)
    print(directory)
    print(json.dumps(metrics, ensure_ascii=False, indent=2))
