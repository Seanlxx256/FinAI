"""Run daily, source-scoped discovery checks without assuming event ground truth."""

import argparse
import os
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from time import perf_counter
from uuid import uuid4
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from ai_batch import ARCHIVE, FAMILIES, STAGE3, archive_candidate, family_for, file_hash, measurement
from ai_batch_provider import official_domains, propose, usage_totals
from ca_lifecycle import OUTPUT as LIFECYCLE, persist_activity, prior_session, write_report
from ca_overview import build_overview
from fetch import ROOT
from stage3 import index, key
from stage3_collect import Collector, collect, jobs_for, load_universe, put_json, read_json


OUTPUT = ROOT / "runs/daily-matrix"
MARKET_TIME_ZONE = "America/New_York"
USABLE = {"ARCHIVED", "UNCHANGED"}
TERMINAL = {"PYTHON_VERIFIED", "AI_VERIFIED", "SEARCHED_UNDETECTED"}


def market_day(timestamp):
    try:
        return timestamp.astimezone(ZoneInfo(MARKET_TIME_ZONE)).date()
    except ZoneInfoNotFoundError as error:
        raise RuntimeError("Install tzdata in the active Python environment before running the daily matrix.") from error


def source_batch_for_day(batch, day, allow_next_day_receipt=False, disclosure_day=None):
    if not batch:
        return {}
    eligible_days = {day, day + timedelta(days=1)} if allow_next_day_receipt else {day}
    if disclosure_day:
        eligible_days.add(disclosure_day)
    if (batch.get("mode") != "incremental" or batch.get("candidate_followup")
            or batch.get("historical_shards") or market_day(datetime.fromisoformat(batch["finished_at"])) not in eligible_days):
        raise ValueError("Source batch must be an incremental base refresh completed on the selected market date.")
    return {(row["ticker"], row["role"]): row["status"] for row in batch["sources"]}


def official_release_in_window(event, lower, upper):
    if event["status"] != "VERIFIED" or event.get("as_of", "9999-12-31") > upper:
        return False
    return any(doc.get("availability") == "ARCHIVED" and lower <= doc.get("published_date", "") <= upper
               for doc in event.get("documents", []))


def build_cells(universe, events, candidates, batch, day, lookback_days, index_ready=True,
                allow_next_day_receipt=False, disclosure_day=None):
    lower = (day - timedelta(days=lookback_days - 1)).isoformat()
    upper = day.isoformat()
    disclosure_upper = disclosure_day.isoformat() if disclosure_day else upper
    receipts = source_batch_for_day(batch, day, allow_next_day_receipt, disclosure_day)
    grouped = defaultdict(list)
    lessons = defaultdict(list)
    filing_counts = Counter()
    for event in events:
        if event["event_type"] in FAMILIES:
            dates = [doc.get("published_date", "") for doc in event.get("documents", [])]
            if any(lower <= value <= upper for value in [event["effective_anchor"], *dates]):
                grouped[event["ticker"], event["event_type"]].append(event)
    for row in candidates:
        if row["source"] != "SEC_INDEX" or not lower <= row.get("filed", "") <= disclosure_upper:
            continue
        filing_counts[row["ticker"]] += 1
        if family := family_for(row.get("label")):
            lessons[row["ticker"], family].append({k: row[k] for k in ("id", "url", "filed", "form", "label")})
    sources = defaultdict(list)
    for ticker, role, url in jobs_for(universe):
        sources[ticker].append({"role": role, "url": url, "status": receipts.get((ticker, role), "NOT_RUN"),
                                "required": role != "dividend_facts"})
    cells = []
    for security in universe["securities"]:
        ticker = security["ticker"]
        checks = sources[ticker]
        is_checked = index_ready and all(s["status"] != "NOT_RUN" for s in checks if s["required"])
        complete_sources = is_checked and all(not s["required"] or s["status"] in USABLE for s in checks)
        for family in FAMILIES:
            matched = grouped[ticker, family]
            confirmed = [event["event_id"] for event in matched if is_checked and
                         official_release_in_window(event, lower, upper)]
            # Current historical table rows and SEC descriptions can raise leads.
            # They do not stand in for a dated official verification decision.
            ids = [event["event_id"] for event in matched]
            verified_urls = {doc["url"] for event in matched if event["event_id"] in confirmed
                             for doc in event.get("documents", []) if doc.get("availability") == "ARCHIVED"}
            leads = [lead for lead in lessons[ticker, family] if lead["url"] not in verified_urls]
            pending = [event_id for event_id in ids if event_id not in confirmed]
            ai_required = not confirmed or bool(pending or leads)
            state = "PYTHON_VERIFIED" if not ai_required else (
                "PENDING_VERIFICATION" if (pending or leads) else "NOT_COMPLETED"
            )
            cells.append({
                "cell_id": key(upper, ticker, family)[:24], "ticker": ticker, "family": family,
                "check_date": upper, "search_window": [lower, upper], "sources": checks,
                "python_executed": is_checked, "python_sources_complete": complete_sources,
                "python_event_ids": confirmed, "related_event_ids": ids, "unverified_event_ids": pending,
                "typed_filing_leads": leads[:5], "sec_filing_count_in_window": filing_counts[ticker],
                "ai_required": ai_required, "ai_search_executed": False,
                "ai": {"outcome": "NOT_RUN" if ai_required else "SKIPPED_PYTHON_VERIFIED"},
                "has_lineage_lead": bool(ids or leads), "state": state,
            })
    return cells


def prior_live_run(output, day):
    for pointer in sorted(output.glob("????-??-??/latest.json"), reverse=True):
        if pointer.parent.name >= day.isoformat():
            continue
        folder = pointer.parent / read_json(pointer)["run_id"]
        manifest = read_json(folder / "run_manifest.json")
        if manifest.get("source_run_started_at") and manifest.get("index_ready"):
            return folder
    return None


def source_watermarks(output, day, universe):
    needed = {(ticker, role, url) for ticker, role, url in jobs_for(universe)
              if role != "dividend_facts"}
    cursors = {}
    for pointer in sorted(output.glob("????-??-??/latest.json"), reverse=True):
        checked = pointer.parent.name
        if checked >= day.isoformat():
            continue
        folder = pointer.parent / read_json(pointer)["run_id"]
        receipt = folder / "source-run.json"
        if not receipt.is_file() or not read_json(folder / "run_manifest.json").get("index_ready"):
            continue
        for row in read_json(receipt)["sources"]:
            source = (row["ticker"], row["role"], row.get("url"))
            if source in needed and row["status"] in USABLE:
                cursors.setdefault(source, checked)
        if needed <= cursors.keys():
            break
    return [{"ticker": ticker, "role": role, "url": url, "last_success": cursors.get((ticker, role, url))}
            for ticker, role, url in sorted(needed)]


def tracking_context(folder, lower, upper):
    tracked = defaultdict(list)
    if folder and (folder / LIFECYCLE).is_file():
        lifecycle = read_json(folder / LIFECYCLE)
        for row in [*lifecycle.get("verification_queue", []), *lifecycle["watchlist"], *lifecycle["unresolved"]]:
            due = row.get("date")
            if not due or lower <= due <= upper:
                queue = tracked[row["ticker"], row["family"]]
                if any(task["event_id"] == row["event_id"] for task in queue):
                    continue
                queue.append({
                    "event_id": row["event_id"], "role": row.get("role"), "date": due,
                    "dates": row["dates"], "sources": [s["url"] for s in row["sources"][:2]],
                    "terms": row["terms"], "verification_gaps": row.get("verification_gaps", []),
                })
    return tracked


def register_ai(cell, outcome, attempt):
    cell["ai"] = outcome
    if not attempt.get("completed_web_searches"):
        return
    cell["ai_search_executed"] = True
    if outcome["outcome"] == "INCONCLUSIVE":
        cell["state"] = "PENDING_VERIFICATION" if cell["python_sources_complete"] else "COVERAGE_INSUFFICIENT"
        return
    valid = outcome["outcome"] in {"ABSTAINED", "PROPOSAL_REVIEW"}
    if not valid:
        return
    if outcome.get("candidates") or cell["unverified_event_ids"] or cell["typed_filing_leads"]:
        cell["has_lineage_lead"] = True
        cell["state"] = "PENDING_VERIFICATION"
    elif not cell["python_sources_complete"]:
        cell["state"] = "COVERAGE_INSUFFICIENT"
    else:
        cell["state"] = "SEARCHED_UNDETECTED"


def daily_metrics(cells, attempts, universe, day):
    searched = [row for row in cells if row["state"] == "PYTHON_VERIFIED" or row["ai_search_executed"]]
    eligible = [row for row in cells if row["ai_required"]]
    states = Counter(row["state"] for row in cells)
    return {
        "check_date": day, "time_zone": MARKET_TIME_ZONE,
        "universe_name": universe.get("universe_name", "CA stock universe"),
        "securities": len(universe["securities"]), "event_families": list(FAMILIES), "states": dict(states),
        "expected": len(cells), "python_executed": sum(row["python_executed"] for row in cells),
        "python_sources_complete": sum(row["python_sources_complete"] for row in cells),
        "search_execution": measurement(len(searched), len(cells)),
        "closed": measurement(sum(states[s] for s in TERMINAL), len(cells)),
        "lead_rate": measurement(sum(row["has_lineage_lead"] for row in searched), len(searched)),
        "python_direct": measurement(states["PYTHON_VERIFIED"], len(cells)),
        "python_verified_event_count": len({event for row in cells for event in row["python_event_ids"]}),
        "ai_completion": measurement(sum(row["ai_search_executed"] for row in eligible), len(eligible)),
        "ai_proposals": sum(len(row["ai"].get("candidates", [])) for row in cells),
        "token_usage": usage_totals(attempts),
    }


def run(day, lookback_days=3, source_run=None, contact=None, model=None, max_calls=0,
        max_seconds=300, max_fetches=0, output=OUTPUT, reports=STAGE3, resume=False, web_trace=None,
        allow_next_day_receipt=False, t1=False, window_start=None, database=None):
    universe = load_universe()
    started = datetime.now(timezone.utc)
    timer = perf_counter()
    index_seconds = None
    run_id = started.strftime("%Y%m%dT%H%M%SZ") + "-" + uuid4().hex[:10]
    out = output / day.isoformat() / run_id
    out.mkdir(parents=True)
    previous = None
    disclosure_day = None
    watermarks = []
    baseline = prior_live_run(output, day) if t1 or resume else None
    if resume:
        root = output / day.isoformat()
        previous = root / read_json(root / "latest.json")["run_id"]
        prior_manifest = read_json(previous / "run_manifest.json")
        if window_start is None:
            window_start = prior_manifest.get("reporting_window_start")
        allow_next_day_receipt = prior_manifest.get("next_day_receipt_allowed", False)
        if prior_manifest.get("disclosure_through"):
            disclosure_day = date.fromisoformat(prior_manifest["disclosure_through"])
            lookback_days = prior_manifest.get("lookback_days", lookback_days)
            watermarks = prior_manifest.get("source_watermarks_before", [])
            t1 = True
        receipt = previous / "source-run.json"
        source_run = receipt if receipt.is_file() else None
    batch = read_json(source_run) if source_run else None
    if contact and not source_run and not resume:
        today = market_day(started)
        if not t1 and today != day:
            raise ValueError("A live source refresh must target the current US Eastern calendar date.")
        if t1:
            if prior_session(today) != day:
                raise ValueError("Live T-1 must target the previous NYSE session.")
            disclosure_day = today
            watermarks = source_watermarks(output, day, universe)
            known_dates = [row["last_success"] for row in watermarks if row["last_success"]]
            if known_dates:
                oldest = date.fromisoformat(min(known_dates))
                lookback_days = max(lookback_days, (day - oldest).days + 2)
            elif baseline:
                prior_day = date.fromisoformat(baseline.parent.name)
                lookback_days = max(lookback_days, (day - prior_day).days + 2)
        batch = collect(contact, "incremental")
        put_json(out / "source-run.json", batch)
        index_timer = perf_counter()
        index(run=reports, as_of=(disclosure_day or day).isoformat(), window_start=window_start,
              **({"database": database} if database else {}))
        index_seconds = round(perf_counter() - index_timer, 3)
    elif batch:
        put_json(out / "source-run.json", batch)
    report = read_json(reports / "summary.json")
    coverage_run = report["window"]
    index_ready = (coverage_run[0] <= (day - timedelta(days=lookback_days - 1)).isoformat()
                   and day.isoformat() <= coverage_run[1]
                   and (not batch or any(s["started_at"] == batch["started_at"]
                                         for s in report["collection_runs"])))
    cells = build_cells(universe, read_json(reports / "events.json"), read_json(reports / "candidates.json"),
                        batch, day, lookback_days, index_ready=index_ready,
                        allow_next_day_receipt=allow_next_day_receipt, disclosure_day=disclosure_day)
    lower = (day - timedelta(days=lookback_days - 1)).isoformat()
    tracked = tracking_context(baseline, lower, (day + timedelta(days=3)).isoformat()) if t1 else {}
    for row in cells:
        hot = tracked.get((row["ticker"], row["family"]), [])
        if hot:
            row["tracked_events"] = hot
            # A dated event is already available. Search for changes when a source
            # failed, a required date is unknown, or a new typed filing needs review.
            has_issuer = any(source["role"].startswith("ir_") for source in row["sources"])
            if (row["python_sources_complete"] and has_issuer and all(item["date"] for item in hot)
                    and not row["typed_filing_leads"]
                    and not row["unverified_event_ids"]):
                continue
            row["ai_required"] = True
            row["state"] = "PENDING_VERIFICATION"
            row["ai"] = {"outcome": "NOT_RUN"}
    deadline = perf_counter() + max_seconds
    attempts = []
    input_key = key(batch, universe, lookback_days, [
        file_hash(reports / f"{name}.json") for name in ("summary", "events", "candidates")
    ])
    if previous:
        prior = read_json(previous / "run_manifest.json")
        if input_key != prior.get("input_key") or not batch:
            raise ValueError("Resume requires the same daily window, source receipt and Stage 3 inputs.")
        finished = {row["cell_id"]: row for row in read_json(previous / "matrix.json")["cells"]
                    if row["ai_search_executed"]}
        attempts = read_json(previous / "attempts.json")
        for row in cells:
            if saved := finished.get(row["cell_id"]):
                row.update(saved)
    if web_trace:
        import_web_trace(cells, attempts, web_trace)
    calls = fetches = 0
    collector = None
    if contact and max_fetches:
        for folder in ("blobs", "sources", "versions"):
            (ARCHIVE / folder).mkdir(parents=True, exist_ok=True)
        collector = Collector(contact, ARCHIVE, "incremental",
                              content_types=("text/html", "application/pdf", "application/json"))
    # Check one family across the universe before spending the next family budget.
    scheduled = sorted((row for row in cells if row["ai_required"] and not row["ai_search_executed"]),
                       key=lambda row: (not bool(row.get("tracked_events")), not row["has_lineage_lead"],
                                        FAMILIES.index(row["family"]), row["ticker"]))
    for row in scheduled:
        remaining = deadline - perf_counter()
        if not model or not os.environ.get("OPENAI_API_KEY"):
            row["ai"]["reason"] = "MODEL_NOT_CONFIGURED" if not model else "MODEL_CREDENTIAL_MISSING"
            continue
        if calls >= max_calls or remaining < 1:
            row["ai"]["reason"] = "RUN_BUDGET_EXHAUSTED"
            continue
        hot = row.get("tracked_events", [])
        request = {"ticker": row["ticker"], "kind": "EVENT_LEAD", "field": "event_identity",
                   "as_of": (disclosure_day or day).isoformat(),
                   "family": row["family"], "trigger": "daily_search_and_revision_gap" if hot else "daily_search_gap",
                   "search_window": [lower, (disclosure_day or day).isoformat()], "source": {},
                   "event_context": {"verified_event_ids": row["python_event_ids"],
                                     "known_leads": row["typed_filing_leads"],
                                     "tracked_events": hot[:3]}}
        calls += 1
        outcome, attempt = propose(model, request, [], timeout=min(35, remaining))
        register_ai(row, outcome, attempt)
        attempts.append({"cell_id": row["cell_id"], **attempt})
        if attempt.get("http_status") in {401, 403, 429}:
            deadline = perf_counter()
        for candidate in outcome.get("candidates", []):
            if not collector or fetches >= max_fetches:
                break
            fetches += 1
            candidate["archive"] = archive_candidate(request, candidate, collector)
    domains = {security["ticker"]: official_domains(security["ticker"]) for security in universe["securities"]}
    for row in cells:
        if row["state"] == "NOT_COMPLETED" and any(s["required"] and
                s["status"] not in USABLE | {"NOT_RUN"} for s in row["sources"]):
            row["state"] = "COVERAGE_INSUFFICIENT"
        row["official_search_domains"] = domains[row["ticker"]]
    metrics = daily_metrics(cells, attempts, universe, day.isoformat())
    put_json(out / "matrix.json", {"cells": cells})
    put_json(out / "attempts.json", attempts)
    put_json(out / "metrics.json", metrics)
    put_json(out / "run_manifest.json", {"run_id": run_id, "check_date": day.isoformat(),
             "started_at": started.isoformat(), "finished_at": datetime.now(timezone.utc).isoformat(),
             "search_window": cells[0]["search_window"], "stage3_window": coverage_run, "index_ready": index_ready,
             "reporting_window_start": window_start,
             "lookback_days": lookback_days,
             **({"disclosure_through": disclosure_day.isoformat(), "track_t1": True,
                 "source_watermarks_before": watermarks} if disclosure_day else {}),
             "source_run_started_at": batch.get("started_at") if batch else None, "model": model,
             "max_calls": max_calls, "max_seconds": max_seconds, "max_fetches": max_fetches,
             "input_key": input_key, "resumed_from": previous.name if previous else None,
             "interactive_trace_sha256": file_hash(web_trace) if web_trace else None, "new_model_calls": calls,
             "next_day_receipt_allowed": allow_next_day_receipt})
    # Publish the activity snapshot with the same run as its search evidence.
    # A reader following latest.json should only see completed outputs.
    activity = build_overview(ROOT, run_dir=out, reports=reports, universe=universe)
    put_json(out / "ca_activity.json", activity)
    lifecycle = write_report(out, ROOT)
    if database:
        persist_activity(database, activity, lifecycle)
    put_json(out / "timing.json", {"elapsed_seconds": round(perf_counter() - timer, 3),
                                    "index_seconds": index_seconds,
                                    "collection_seconds": ((datetime.fromisoformat(batch["finished_at"])
                                        - datetime.fromisoformat(batch["started_at"])).total_seconds()
                                        if batch else None)})
    put_json(output / day.isoformat() / "latest.json", {"run_id": run_id})
    latest = output / "latest.json"
    if not latest.is_file() or read_json(latest)["day"] <= day.isoformat():
        put_json(latest, {"day": day.isoformat(), "run_id": run_id})
    return out, metrics


def import_web_trace(cells, attempts, path):
    """Import actual operator-run searches using the same per-cell accounting."""
    from ai_batch_provider import safe_candidate
    trace = read_json(path)
    if trace["window"] != cells[0]["search_window"]:
        raise ValueError("Interactive trace belongs to a different date window.")
    by_pair = {(row["ticker"], row["family"]): row for row in cells}
    for item in trace["checks"]:
        row = by_pair[item["ticker"], item["family"]]
        if not row["ai_required"] or row["ai_search_executed"]:
            raise ValueError("Interactive trace tries to replace a completed or skipped check.")
        queries, outcome = item["queries"], item["outcome"]
        candidates = outcome.get("candidates", [])
        if (not queries or len(candidates) > 2 or outcome["outcome"] not in {"ABSTAINED", "PROPOSAL_REVIEW", "INCONCLUSIVE"}
                or bool(candidates) != (outcome["outcome"] == "PROPOSAL_REVIEW")
                or any(not safe_candidate(candidate["url"], official_domains(row["ticker"]))
                       for candidate in candidates)):
            raise ValueError("Invalid interactive search trace.")
        attempt = {"cell_id": row["cell_id"], "kind": "RECORDED_SEARCH",
                   "engine": trace["engine"], "queries": queries, "official_pages": item.get("official_pages", []),
                   "completed_web_searches": len(queries), "usage": None}
        register_ai(row, outcome, attempt)
        attempts.append(attempt)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    dates = cli.add_mutually_exclusive_group()
    dates.add_argument("--day", type=date.fromisoformat)
    dates.add_argument("--t1", action="store_true", help="Check the previous NYSE session with today's disclosures.")
    cli.add_argument("--lookback-days", type=int, default=3)
    history = cli.add_mutually_exclusive_group()
    history.add_argument("--window-start", type=date.fromisoformat, help="Restrict the history in this run.")
    history.add_argument("--history-days", type=int, help="Rolling number of calendar days through the target date.")
    cli.add_argument("--reports-dir", type=Path, default=STAGE3)
    cli.add_argument("--database", type=Path)
    cli.add_argument("--source-run", type=Path, help="Reuse a real same-day incremental collection receipt.")
    cli.add_argument("--contact", help="Refresh official sources, or enable optional candidate archiving.")
    cli.add_argument("--model")
    cli.add_argument("--max-calls", type=int, default=0)
    cli.add_argument("--max-seconds", type=int, default=300)
    cli.add_argument("--max-fetches", type=int, default=0)
    cli.add_argument("--resume", action="store_true", help="Continue pending AI work from the latest run for this date.")
    cli.add_argument("--web-trace", type=Path, help="Import completed interactive AI webpage searches for this window.")
    cli.add_argument("--next-day-receipt", action="store_true",
                     help="Allow next-day official fetches while retaining the selected event cutoff.")
    args = cli.parse_args()
    if not 1 <= args.lookback_days <= 31 or args.max_seconds < 1:
        cli.error("Supply a 1–31 day lookback and a positive model wall-clock budget.")
    if bool(args.model) != bool(args.max_calls) or not 0 <= args.max_calls <= 250:
        cli.error("Supply --model with --max-calls between 1 and 250, or omit both.")
    if not 0 <= args.max_fetches <= 100 or (args.max_fetches and not args.contact):
        cli.error("Optional candidate downloads require --contact and --max-fetches between 1 and 100.")
    if args.resume and args.source_run:
        cli.error("--resume preserves the earlier source receipt. Omit --source-run.")
    if args.history_days is not None and args.history_days < 1:
        cli.error("--history-days must be positive.")
    today = market_day(datetime.now(timezone.utc))
    target = prior_session(today) if args.t1 else (args.day or today)
    start = target - timedelta(days=args.history_days - 1) if args.history_days else args.window_start
    path, result = run(target, args.lookback_days, args.source_run, args.contact, args.model,
                       args.max_calls, args.max_seconds, args.max_fetches, reports=args.reports_dir,
                       resume=args.resume, web_trace=args.web_trace,
                       allow_next_day_receipt=args.next_day_receipt, t1=args.t1,
                       window_start=start.isoformat() if start else None,
                       database=args.database)
    print(path)
    print(result)
