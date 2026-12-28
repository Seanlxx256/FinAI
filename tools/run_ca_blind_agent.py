#!/usr/bin/env python3
"""Resumable blind-test Workflow B runner for all 11 US Corporate Action families.

Strictly replicates the US cash-dividend crawler + LLM architecture:
  Stage 1 : Deterministic blind multi-source capture (SEC EDGAR across all 11 CA forms,
            registered issuer Q4/IR releases, SEC 12(k) suspension orders) via Fetcher +
            SHA256-pinned snapshots.
  Stage 2a: Blind 11-family CA routing (deterministic signals + Form/Item priors first;
            bounded ~200-token LLM router only when signals are empty or ambiguous).
  Stage 2b: Per-family Dividend-style Observe/Plan/Act research loop
            (d2d.research_agent.investigate(..., task_profile=action_type)) with
            early-stop when core fields are already complete.
  Stage 3 : Local passage semantic check (ca_resolution.ca_semantic_check, 400 output
            tokens max) + deterministic verbatim quote/span grounding veto.
  Stage 4 : Cross-document corroboration, multi-event handling, persistent human holds
            (publish_research_states / review_work in events.sqlite), and engine-spec
            benchmark evaluation.

Entry mode is strictly blind: --action-type only filters which GT tasks are selected
for staged testing and is NEVER passed to capture, routing, research, or resolution.
"""
from __future__ import annotations

import argparse
from contextlib import closing
from datetime import date, datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
import time
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from d2d.ai.config import _KEYS as MODEL_ENV_KEYS, configure as configure_model
from d2d.ai.shared_client import SharedClient
from d2d.ca_action_spec import ACTION_TYPES
from d2d.ca_benchmark import build_pair_tasks, load_references
from d2d.ca_blind_router import (
    blind_initial_capture,
    build_family_seed_report,
    route_ca_families,
)
from d2d.ca_engine_benchmark import evaluate_engine_dataset
from d2d.ca_exchange_notices import (
    discover_special_cash_notice,
    recover_special_cash_prediction,
    should_check_exchange_notice,
)
from d2d.ca_profiles import get_profile, required_fields_complete
from d2d.ca_resolution import build_ca_case
from d2d.net import Fetcher, Recorder, SourceAccessBatch
from d2d.research_agent import LIMITS as RESEARCH_LIMITS, investigate
from d2d.research_resolution import publish_research_states, review_work
from d2d.research_tools import issuer_fetcher_factories
from d2d.security_master import (
    defaults as security_master_defaults,
    historical_identities as security_master_historical,
    merged_ir_origins as security_master_merged_ir,
)
from d2d.snapshots import atomic_write
from d2d.sources.sec import SecAdapter


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _safe_id(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", str(value or "task"))[:120]


def _save_json(path: Path, data) -> str:
    raw = json.dumps(data, indent=2, sort_keys=True, default=str, ensure_ascii=False).encode("utf-8")
    atomic_write(path, raw)
    return hashlib.sha256(raw).hexdigest()


def _append_jsonl(path: Path, obj: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(obj, sort_keys=True, default=str, ensure_ascii=False) + "\n")


def _load_env_file_cross_platform(path: Path) -> dict[str, str]:
    """Read literal CA_EVIDENCE_MODEL_* assignments without failing Windows POSIX mode checks."""
    values: dict[str, str] = {}
    if not path.is_file():
        return values
    content = path.read_text(encoding="utf-8")
    for raw in content.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        name, sep, value = line.partition("=")
        name, value = name.strip(), value.strip()
        if not sep or name not in MODEL_ENV_KEYS:
            continue
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        values[name] = value
    return values


def _build_model_client(args, out_dir: Path):
    if args.model == "off":
        return None, {"configuration": "disabled"}
    env_merged = dict(os.environ)
    env_file = args.model_env or (ROOT / ".env.ca-evidence")
    explicit_env = all(
        os.environ.get(k) for k in ("CA_EVIDENCE_MODEL_API_KEY", "CA_EVIDENCE_MODEL_ID", "CA_EVIDENCE_MODEL_ENDPOINT")
    )
    if not explicit_env and env_file and Path(env_file).is_file():
        file_vals = _load_env_file_cross_platform(Path(env_file))
        for k, v in file_vals.items():
            env_merged.setdefault(k, v)
    env_merged.setdefault("CA_EVIDENCE_MODEL_USAGE_DB", str(out_dir / "model-usage.sqlite"))
    base_client, cfg = configure_model(path=None, environ=env_merged)
    if base_client is None:
        if args.model == "required":
            raise RuntimeError(f"Model configuration incomplete: {cfg}")
        return None, cfg
    shared = SharedClient(
        out_dir / "model-budget.sqlite",
        base_client,
        calls=args.max_model_calls,
        tokens=args.max_model_tokens,
    )
    return shared, cfg


def _load_usage_summary(usage_db: Path, budget_db: Path | None = None) -> dict:
    by_op: dict[str, dict] = {}
    total_calls = 0
    cached_calls = 0
    total_in = 0
    total_out = 0
    if usage_db.exists():
        try:
            with closing(sqlite3.connect(usage_db)) as db:
                cols = {r[1] for r in db.execute("PRAGMA table_info(llm_event)")}
                if cols:
                    rows = db.execute(
                        "SELECT operation, state, coalesce(cache_layer, ''), "
                        "coalesce(input_tokens, 0), coalesce(output_tokens, 0) FROM llm_event"
                    ).fetchall()
                    for op, state, cache_layer, inp, outp in rows:
                        op_key = op or "unknown"
                        bucket = by_op.setdefault(op_key, {"calls": 0, "cached": 0, "skipped": 0, "input_tokens": 0, "output_tokens": 0})
                        if state == "skipped":
                            bucket["skipped"] += 1
                            continue
                        if state == "cached" or cache_layer:
                            bucket["cached"] += 1
                            cached_calls += 1
                            continue
                        bucket["calls"] += 1
                        bucket["input_tokens"] += int(inp or 0)
                        bucket["output_tokens"] += int(outp or 0)
                        total_calls += 1
                        total_in += int(inp or 0)
                        total_out += int(outp or 0)
        except Exception:
            pass
    if total_calls == 0 and budget_db is not None and budget_db.exists():
        try:
            with closing(sqlite3.connect(budget_db)) as db:
                for (raw,) in db.execute("SELECT result FROM reservation WHERE state='done' AND result IS NOT NULL"):
                    res = json.loads(raw)
                    total_calls += 1
                    total_in += int(res.get("input_tokens") or 0)
                    total_out += int(res.get("output_tokens") or 0)
        except Exception:
            pass
    return {
        "calls": total_calls,
        "cached_calls": cached_calls,
        "input_tokens": total_in,
        "output_tokens": total_out,
        "by_operation": by_op,
    }


def _sec_titles_map(sec_adapter: SecAdapter) -> dict[str, str]:
    """Build {company_title: ticker} map from pinned SEC company_tickers.json."""
    try:
        sec_adapter.resolve("AAPL")
    except Exception:
        return {}
    mapping = getattr(sec_adapter, "_map", None) or {}
    out: dict[str, str] = {}
    for ticker, row in mapping.items():
        title = str((row or {}).get("title") or "").strip()
        if title:
            out[title] = ticker
    return out



_DAILY_GENERIC_IR_SEGMENTS = {
    "stock-information", "stock-info", "stock-quote", "stock-quote-and-chart",
    "dividend-history", "dividends", "shareholder-information", "events-and-presentations",
    "events-presentations", "corporate-governance", "financial-information",
    "annual-reports", "annual-report", "sec-filings", "sec-filings-and-reports",
    "investor-information", "news-events", "media-resources", "email-alerts",
}


def _daily_capture_doc_trusted(doc: dict) -> bool:
    """Strict daily capture: keep only dated announcements, not IR landing pages."""
    if doc.get("filed_basis") == "anchor_fallback":
        return False
    if doc.get("form") == "ISSUER_IR" and doc.get("filed_basis") not in ("document_date", "web_search_date_verified"):
        return False
    try:
        path = urlsplit(str(doc.get("url") or "")).path.lower()
    except ValueError:
        return False
    segs = [x for x in path.split("/") if x]
    if any(x in _DAILY_GENERIC_IR_SEGMENTS for x in segs):
        return False
    return not path.endswith(("/dividends", "/dividend-history", "/stock-information", "/stock-info"))

def _run_one_task(
    task,
    *,
    sec_fetcher: Fetcher,
    sec_adapter: SecAdapter,
    titles: dict[str, str],
    builtin_ciks: dict,
    builtin_homes: dict,
    shared_model,
    web_model=None,
    cache_dir: Path,
    out_dir: Path,
    access_batch: SourceAccessBatch,
    args,
) -> dict:
    started = time.monotonic()
    ticker = task.ticker.upper()
    ann_date = task.announcement_date
    entry = dict(builtin_homes.get(ticker) or {})
    daily_runtime = bool(getattr(args, "daily_runtime", False))
    reg_cik = builtin_ciks.get(ticker)

    # On-demand official issuer fetcher factory (Dividend pattern)
    ir_home = entry.get("ir_home") or ""
    ir_host = urlsplit(ir_home).netloc if ir_home else ""
    issuer_cache: dict[str, Fetcher] = {}

    def issuer_factory(host: str) -> Fetcher:
        if host not in issuer_cache:
            factory = getattr(args, "issuer_fetcher_class", Fetcher) if daily_runtime else Fetcher
            issuer_cache[host] = factory(
                cache_dir,
                Recorder("ca-blind-issuer"),
                allowed_hosts={host},
                content_parse=True,
                access_batch=access_batch,
            )
        return issuer_cache[host]

    ir_fetcher = issuer_factory(ir_host) if ir_host else None

    # Stage 1: Blind multi-source deterministic capture (ZERO LLM)
    prepared = getattr(args, "daily_prepared_capture", None) if daily_runtime else None
    if prepared is None:
        capture = blind_initial_capture(
            sec_fetcher,
            ticker,
            ann_date,
            entry=entry,
            registered_cik=reg_cik,
            ir_fetcher=ir_fetcher,
            titles=titles,
            lookback_days=args.lookback_days,
            lookahead_days=args.lookahead_days,
            max_filings=args.max_filings,
            max_docs=args.max_docs,
            include_12k=not args.no_12k,
            include_ir_q4=not args.no_issuer_q4,
            sec_adapter=sec_adapter,
            **({"start": date.fromisoformat(task.window_start),
                "end": date.fromisoformat(ann_date), "daily_runtime": True}
               if daily_runtime else {}),
        )
    else:
        capture = prepared
    if daily_runtime:
        from d2d.ca_daily_runtime import certify_sec_capture
        certify_sec_capture(capture, getattr(sec_fetcher, 'daily_json_reads', {}))
        # Known URL revisions must go through the same route/research/resolve
        # chain. No extraction is performed by the scheduler.
        seen_docs = {(d.get("url"), d.get("sha256")) for d in capture["docs"]}
        for observed in getattr(args, "observed_url_updates", []):
            if (observed.get("url"), observed.get("sha256")) not in seen_docs:
                capture["docs"].append(observed)

    if daily_runtime and prepared is None:
        known = getattr(args, 'daily_known_versions', set())
        capture['docs'] = [d for d in capture['docs'] if hashlib.sha256((d.get('url','')+d.get('sha256','')).encode()).hexdigest() not in known]
        days = {str(d.get('filed') or '')[:10] for d in capture['docs'] if d.get('filed')}
        if days and days != {ann_date}:
            from d2d.ca_daily_runtime import resolve_capture_days
            return resolve_capture_days(task, capture, sec_fetcher=sec_fetcher, sec_adapter=sec_adapter,
                titles=titles, builtin_ciks=builtin_ciks, builtin_homes=builtin_homes,
                shared_model=shared_model, cache_dir=cache_dir, out_dir=out_dir, access_batch=access_batch,args=args)

    if not daily_runtime and not capture["docs"]:
        from d2d.ca_origin_recovery import recover_empty_capture
        capture, recovered_home = recover_empty_capture(capture,cache=cache_dir,
            sec_fetcher=sec_fetcher,issuer_factory=issuer_factory,cutoff=ann_date,
            max_docs=args.max_docs,current_home=ir_home)
        if recovered_home:
            entry={**entry,"ir_home":recovered_home}
            ir_host=urlsplit(recovered_home).netloc
            ir_fetcher=issuer_factory(ir_host)
    if getattr(args, "daily_watch", False) and capture["docs"]:
        before_daily = len(capture["docs"])
        capture["docs"] = [d for d in capture["docs"] if _daily_capture_doc_trusted(d)]
        capture["daily_dropped_docs"] = before_daily - len(capture["docs"])
    if not capture["docs"] and web_model is not None:
        from d2d.ca_web_fallback import discover_web_documents
        from d2d.model import SourceType

        def _fetch_web_result(url, host):
            if host in ("www.sec.gov", "sec.gov", "data.sec.gov"):
                return sec_fetcher.fetch(url, source_type=SourceType.REGULATOR,
                                         step="web_fallback_sec", published_at=ann_date)
            return issuer_factory(host).fetch(url, source_type=SourceType.ISSUER,
                                              step="web_fallback_issuer", published_at=ann_date)

        web_cik = (reg_cik or ((capture.get("report") or {}).get("securities") or [{}])[0]
                   .get("sec", {}).get("cik"))
        web_docs, web_audit = discover_web_documents(
            ticker, capture.get("company_name") or entry.get("name") or ticker,
            ann_date, web_model, _fetch_web_result, cik=web_cik,
            max_searches=int(getattr(args, "web_search_max_searches", 3) or 3),
            strict_daily=bool(getattr(args, "daily_watch", False)))
        _save_json(out_dir / "source-diagnostics" / (task.task_id + ".web-search.json"), web_audit)
        if web_docs:
            capture["docs"].extend(web_docs)
            current_discovery = str(capture.get("discovery") or "NONE")
            if "WEB_SEARCH" not in current_discovery:
                capture["discovery"] = (
                    f"{current_discovery}+WEB_SEARCH"
                    if current_discovery and current_discovery != "NONE" else "WEB_SEARCH")
            print(f"[ca-blind] web fallback added {len(web_docs)} doc(s) for {task.task_id}", flush=True)
    _save_json(out_dir / "source-diagnostics" / (task.task_id + ".json"), capture["report"])

    # Stage 2a: Blind 11-family CA routing (rules + Form/Item priors; tiny LLM router only if empty/ambiguous)
    routing = route_ca_families(
        ticker,
        ann_date,
        capture["docs"],
        model=shared_model,
        case_id=task.task_id,
        max_families=args.max_families,
    )

    # Stage 2b + Stage 3/4: Per-family Dividend-style research loop + resolution
    predictions: list[dict] = []
    cases: list[dict] = []
    family_runs: list[dict] = []

    daily_source_row = capture["report"]["securities"][0]
    daily_confirmations = []
    research_budget = dict(RESEARCH_LIMITS)
    research_budget["max_actions"] = args.max_research_actions
    research_budget["max_plans"] = args.max_research_plans
    research_budget["max_seconds"] = args.max_research_seconds
    research_budget["review_candidates"] = 1 if args.review_candidates else 0
    research_budget["step_critic"] = 1 if args.step_critic else 0
    if "llm_planner" in research_budget:
        research_budget["llm_planner"] = 1 if (shared_model is not None and args.max_research_plans > 0) else 0

    for action_type in routing["families"]:
        from d2d.ca_operational import family_model_client
        family_model = family_model_client(shared_model, action_type, out_dir / "operational-budgets" / _safe_id(task.task_id))
        profile = get_profile(action_type)
        pre_cands = routing["candidates_by_family"].get(action_type) or []
        seed_report = build_family_seed_report(capture, action_type, pre_cands)

        already_complete = required_fields_complete(profile, pre_cands)
        run_research = (
            not args.skip_research
            and not already_complete
            and (args.max_research_actions > 0)
        )
        research_status = "skipped_complete" if already_complete else ("skipped_flag" if args.skip_research else "ran")

        research_error = ""
        if run_research:
            journal_path = out_dir / "case-journals" / f"{_safe_id(task.task_id)}_{action_type}.sqlite"
            journal_path.parent.mkdir(parents=True, exist_ok=True)
            fetchers = {ir_host: ir_fetcher} if (ir_host and ir_fetcher is not None) else {}
            try:
                investigated = investigate(
                    seed_report,
                    entry=entry,
                    fetchers=fetchers,
                    sec_fetcher=sec_fetcher,
                    model=family_model,
                    mode=("agent" if family_model is not None else "rules"),
                    limits=research_budget,
                    db_path=journal_path,
                    issuer_fetcher_factory=issuer_factory,
                    evidence_cache=cache_dir,
                    task_profile=action_type,
                )
            except Exception as exc:
                investigated = seed_report
                research_status = f"error:{type(exc).__name__}"
                research_error = f"{type(exc).__name__}: {exc}"
                print(
                    f"[ca-blind][WARN] investigate failed for {task.task_id}/{ticker}/{action_type}: {research_error}",
                    flush=True,
                )
        else:
            investigated = seed_report

        final_row = investigated["securities"][0]
        if daily_runtime and final_row.get("source_confirmation"):
            daily_confirmations.append(final_row["source_confirmation"])
        # Reuse Dividend's SEC XBRL structured per-payment facts when a regular cash
        # dividend candidate still lacks amount_per_share (zero HTML parsing, zero WAF).
        if action_type == "REGULAR_CASH_DIVIDEND":
            row_cands = final_row.get("candidates") or []
            cik_val = (final_row.get("sec") or {}).get("cik") or reg_cik
            has_amt = any(
                s.get("field") in ("amount_per_share", "distribution_amount") and s.get("value") not in (None, "")
                for c in row_cands for s in (c.get("field_suggestions") or [])
            )
            if cik_val and not has_amt:
                try:
                    from d2d.sources.xbrl import XbrlAdapter
                    xbrl_facts, _ = XbrlAdapter(sec_adapter).facts(int(cik_val))
                    if xbrl_facts:
                        pick = XbrlAdapter.rate_only(xbrl_facts, capture["end"])
                        if pick and pick.get("val") is not None:
                            q = (
                                f"us-gaap:{pick.get('concept')} {pick.get('val')} "
                                f"{pick.get('start')}..{pick.get('end')} filed:{pick.get('filed')}"
                            )
                            sugg = [{"field": "distribution_amount", "value": str(pick["val"]),
                                     "quote": q, "span": [], "extractor": "xbrl_companyconcept_v1"}]
                            if pick.get("currency"):
                                sugg.append({"field": "currency", "value": str(pick["currency"]),
                                             "quote": q, "span": [], "extractor": "xbrl_companyconcept_v1"})
                            if row_cands:
                                for c in row_cands:
                                    c.setdefault("field_suggestions", []).extend(sugg)
                            else:
                                row_cands.append({
                                    "status": "needs_event_review",
                                    "doc_id": f"xbrl-{cik_val}",
                                    "source_type": "REGULATOR",
                                    "url": pick.get("source_url") or "",
                                    "sha256": "",
                                    "accession": None,
                                    "publication_date": pick.get("filed") or ann_date,
                                    "fetched_at": "",
                                    "event_type_hint": "REGULAR_CASH_DIVIDEND",
                                    "event_flags": ["XBRL_FACT"],
                                    "field_suggestions": sugg,
                                })
                                final_row["candidates"] = row_cands
                except Exception:
                    pass
        case, prediction = build_ca_case(
            final_row,
            profile,
            cache_dir,
            (capture["start"], capture["end"]),
            model=family_model,
            company_name=capture.get("company_name"),
            use_semantic_check=(family_model is not None and not args.no_semantic_check),
            announcement_date=ann_date,
        )
        cases.append(case)
        from d2d.ca_runtime_reextract import (
            merged_case_documents,
            repair_predictions_from_case,
        )
        repair_case = {
            **case,
            "ticker": ticker,
            "documents": merged_case_documents(case, capture["docs"]),
        }
        repaired, repair_audit = repair_predictions_from_case(
            prediction, repair_case, cache_dir,
            start=capture["start"], cutoff=ann_date,
        )
        if repair_audit:
            case["runtime_source_reextract"] = repair_audit
        if repaired:
            prediction = repaired[0]
            predictions.extend(repaired)
        family_runs.append({
            "action_type": action_type,
            "seeded_candidates": len(pre_cands),
            "final_candidates": len(final_row.get("candidates") or []),
            "research_status": research_status,
            "research_error": research_error,
            "research_actions": (final_row.get("research_agent") or {}).get("actions", 0),
            "research_stop": (final_row.get("research_agent") or {}).get("stop", "baseline"),
            "case_state": case["state"],
            "issues": [i.get("reason") for i in case["issues"]],
            "fields_found": sorted(
                k for k, v in ((prediction or {}).get("fields") or {}).items()
                if v not in (None, "", [], {})
            ),
        })

    # Targeted failed-case repair: some special-cash announcements are disclosed
    # only through the official OCC/MIAX notice, while the primary filing/IR
    # capture finds nothing (SIGA/ORI/COST/ETD) or omits the exchange-set
    # ex-distribution date (TDG/SWI).  This path is opt-in because it is a
    # source-discovery expansion; the normal successful route is untouched.
    exchange_recovery = None
    if getattr(args, "exchange_notices", False) and should_check_exchange_notice(capture, predictions):
        from dataclasses import asdict
        exchange_recorder = Recorder("ca-blind-exchange")
        exchange_fetcher = Fetcher(
            cache_dir,
            exchange_recorder,
            allowed_hosts={"www.miaxglobal.com"},
            content_parse=True,
            access_batch=access_batch,
        )
        try:
            notice, search_attempts = discover_special_cash_notice(
                ticker,
                capture.get("company_name") or ticker,
                ann_date,
                exchange_fetcher,
            )
            if notice:
                coverage = ((capture.get("report") or {}).get("securities") or [{}])[0].get("sec") or {}
                predictions, audit = recover_special_cash_prediction(
                    predictions,
                    notice,
                    ticker=ticker,
                    company_name=capture.get("company_name") or ticker,
                    cik=(coverage.get("cik") or reg_cik),
                )
                exchange_recovery = {
                    "audit": audit,
                    "search_attempts": search_attempts,
                    "fetcher_attempts": [asdict(a) for a in exchange_recorder.attempts],
                }
                # Keep the official memo in the task's document evidence.  It is
                # appended only after the normal route has completed, so it
                # cannot change the primary routing/research behavior.
                capture.setdefault("docs", []).append({
                    "doc_id": notice.get("doc_id") or "",
                    "url": notice.get("url") or "",
                    "sha256": notice.get("sha256") or "",
                    "form": "EXCHANGE_NOTICE",
                    "items": "",
                    "accession": "",
                    "filed": notice.get("memo_date") or ann_date,
                    "source_type": "EXCHANGE",
                    "fetched_at": notice.get("fetched_at") or "",
                    "title": notice.get("title") or "",
                    "text": notice.get("text") or "",
                    "content_available_at": notice.get("memo_date") or ann_date,
                    "public_published_at": notice.get("memo_date") or ann_date,
                    "exchange_notice": {
                        "memo_number": notice.get("memo_number"),
                        "memo_date": notice.get("memo_date"),
                        "alert_url": notice.get("alert_url"),
                    },
                })
                current_discovery = str(capture.get("discovery") or "")
                if "MIAX_OCC_NOTICE" not in current_discovery:
                    capture["discovery"] = (
                        f"{current_discovery}+MIAX_OCC_NOTICE" if current_discovery and current_discovery != "NONE"
                        else "MIAX_OCC_NOTICE"
                    )
            else:
                exchange_recovery = {
                    "audit": None,
                    "search_attempts": search_attempts,
                    "fetcher_attempts": [asdict(a) for a in exchange_recorder.attempts],
                }
        except Exception as exc:  # a discovery failure must never break the benchmark task
            exchange_recovery = {
                "error": f"{type(exc).__name__}: {exc}",
                "fetcher_attempts": [asdict(a) for a in exchange_recorder.attempts],
            }
        _save_json(
            out_dir / "source-diagnostics" / f"{task.task_id}.exchange-notice.json",
            exchange_recovery or {},
        )

    return {
        "task_id": task.task_id,
        "input": task.as_input(),
        "cohort": task.cohort,
        "completed_at": _now_iso(),
        "duration_s": round(time.monotonic() - started, 2),
        "discovery": capture["discovery"],
        "company_name": capture["company_name"],
        "window": [capture["start"], capture["end"]],
        **({"core_source_row": daily_source_row,
            "core_origin_proofs": capture.get("origin_proofs", {}),
            "core_source_confirmations": daily_confirmations} if daily_runtime else {}),
        "documents": [
            ({k: d.get(k) for k in ("url", "sha256", "form", "filed", "title", "source_type",
                                     "content_available_at", "public_published_at")}
             if daily_runtime else {"url": d.get("url"), "sha256": d.get("sha256"), "form": d.get("form"), "filed": d.get("filed")})
            for d in capture["docs"]
        ],
        "routing": {
            "families": routing["families"],
            "scores": routing["scores"],
            "router_mode": routing["router_mode"],
            "router_receipt": routing["router_receipt"],
            "reasons": routing["reasons"],
        },
        "family_runs": family_runs,
        "predictions": predictions,
        "cases": cases,
    }


def _render_summary_md(args, out_dir: Path, cfg: dict, task_results: list[dict],
                       evaluation: dict, review_queue: list[dict], usage: dict) -> str:
    overall = evaluation.get("overall") or {}
    by_type = evaluation.get("by_action_type") or evaluation.get("by_type") or {}
    from d2d.ca_completeness import render_completeness_markdown
    lines = [
        "# Blind Multi-CA Workflow B Evaluation Summary",
        "",
        f"- **Timestamp (UTC)**: `{_now_iso()}`",
        f"- **Ground Truth**: `{args.groundtruth}`",
        f"- **Output Dir**: `{out_dir}`",
        f"- **Model**: `{cfg.get('model_id') or cfg.get('configuration')}` (host: `{cfg.get('endpoint_host', 'none')}`)",
        f"- **Tasks Run**: `{len(task_results)}`",
        f"- **Open Review Queue Items**: `{len(review_queue)}`",
        "",
        "## Overall Benchmark Metrics",
        "",
        f"- **References Evaluated**: `{overall.get('events', 0)}`",
        f"- **Event Recall**: `{overall.get('event_found', 0)}/{overall.get('events', 0)}` "
        f"({(overall.get('event_recall') or 0) * 100:.1f}%)",
        f"- **Value Accuracy (Contract)**: `{overall.get('value_hits', 0)}/{overall.get('value_total', 0)}` "
        f"({((overall.get('value_accuracy') or 0) * 100):.1f}%)",
        f"- **Value Accuracy (Strict Explicit-Only)**: `{overall.get('strict_explicit_value_hits', 0)}/{overall.get('value_total', 0)}` "
        f"({((overall.get('strict_explicit_value_accuracy') or 0) * 100):.1f}%) "
        f"| direct-evidence events: `{overall.get('direct_evidence_events', 0)}/{overall.get('event_found', 0)}` "
        f"| derived fields: `{overall.get('derived_field_count', 0)}`",
        f"- **Status Accuracy**: `{overall.get('status_hits', 0)}/{overall.get('status_total', 0)}` "
        f"({((overall.get('status_accuracy') or 0) * 100):.1f}%)",
        f"- **Fabricated Fields**: `{overall.get('fabricated_fields', 0)}`",
        "",
        "## Token & LLM Call Telemetry",
        "",
        f"- **Live LLM Calls**: `{usage.get('calls', 0)}` (cached hits: `{usage.get('cached_calls', 0)}`)",
        f"- **Total Input Tokens**: `{usage.get('input_tokens', 0)}`",
        f"- **Total Output Tokens**: `{usage.get('output_tokens', 0)}`",
    ]
    if usage.get("calls"):
        lines.append(
            f"- **Avg Tokens / Call**: input `{usage['input_tokens'] / usage['calls']:.1f}`, "
            f"output `{usage['output_tokens'] / usage['calls']:.1f}`"
        )
    if task_results:
        lines.append(
            f"- **Avg Tokens / Task**: input `{usage.get('input_tokens', 0) / len(task_results):.1f}`, "
            f"output `{usage.get('output_tokens', 0) / len(task_results):.1f}`"
        )
    if usage.get("by_operation"):
        lines.extend(["", "### By Operation", "", "| Operation | Calls | Cached | Input Tokens | Output Tokens |",
                      "|---|---:|---:|---:|---:|"])
        for op, b in sorted(usage["by_operation"].items()):
            lines.append(f"| `{op}` | {b['calls']} | {b['cached']} | {b['input_tokens']} | {b['output_tokens']} |")

    lines.extend([
        "",
        render_completeness_markdown(evaluation),
        "",
        "## Per-CA Family Metrics (field-level diagnostics)",
        "",
        "| CA Action Type | Events | Event Recall | Value Accuracy | Status Accuracy | Fabricated |",
        "|---|---:|---:|---:|---:|---:|",
    ])
    for action, b in sorted(by_type.items()):
        er = f"{b['event_found']}/{b['events']} ({b['event_recall'] * 100:.0f}%)"
        va = f"{b['value_hits']}/{b['value_total']} ({b['value_accuracy'] * 100:.1f}%)" if b.get("value_total") else "N/A"
        sa = f"{b['status_hits']}/{b['status_total']} ({b['status_accuracy'] * 100:.1f}%)" if b.get("status_total") else "N/A"
        lines.append(f"| `{action}` | {b['events']} | {er} | {va} | {sa} | {b['fabricated_fields']} |")

    lines.extend([
        "",
        "## Per-Task Breakdown",
        "",
        "| Task ID | Discovery | Routed Families | Router Mode | Duration (s) | Case States |",
        "|---|---|---|---|---:|---|",
    ])
    for res in task_results:
        fams = ", ".join(res["routing"]["families"]) or "(none)"
        states = ", ".join(f"{r['action_type']}:{r['case_state']}" for r in res["family_runs"]) or "-"
        lines.append(
            f"| `{res['task_id']}` | `{res['discovery']}` | `{fams}` | "
            f"`{res['routing']['router_mode']}` | {res['duration_s']} | `{states}` |"
        )
    return "\n".join(lines) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser(description="Blind multi-CA Workflow B runner (all 11 CA families).")
    ap.add_argument("--groundtruth", type=Path, default=ROOT / "data/ca-engine-groundtruth-v2.1.json")
    ap.add_argument("--out-dir", type=Path, required=True, help="Output directory (must be under workspace runs/)")
    ap.add_argument("--cache-dir", type=Path, default=ROOT / "runs/ca-blind-cache",
                    help="Shared Fetcher/snapshots cache directory inside workspace")
    ap.add_argument("--action-type", action="append", default=[],
                    help="Filter which GT tasks to run by action_type (NEVER passed to the agent!)")
    ap.add_argument("--ticker", action="append", default=[])
    ap.add_argument("--reference-id", action="append", default=[],
                    help="Select exact GT reference ids (selection only; never passed to the agent)")
    ap.add_argument("--cohort", default="")
    ap.add_argument("--limit", type=int, default=0, help="Max number of unique (ticker, date) tasks to run")
    ap.add_argument("--per-type-limit", type=int, default=0,
                    help="Max references per action_type before grouping into blind pair tasks")
    ap.add_argument("--resume", action="store_true", help="Reuse completed per-task checkpoints under out-dir/tasks/")
    ap.add_argument("--model", choices=("auto", "required", "off"), default="auto")
    ap.add_argument("--model-env", type=Path, default=None)
    ap.add_argument("--max-model-calls", type=int, default=200)
    ap.add_argument("--max-model-tokens", type=int, default=400_000)
    ap.add_argument("--lookback-days", type=int, default=0)
    ap.add_argument("--lookahead-days", type=int, default=0)
    ap.add_argument("--max-filings", type=int, default=6)
    ap.add_argument("--max-docs", type=int, default=4)
    ap.add_argument("--max-families", type=int, default=3)
    ap.add_argument("--max-research-actions", type=int, default=3)
    ap.add_argument("--max-research-plans", type=int, default=2)
    ap.add_argument("--max-research-seconds", type=int, default=45)
    ap.add_argument("--critic-reads", type=int, default=1)
    ap.add_argument("--review-candidates", action="store_true")
    ap.add_argument("--step-critic", action="store_true")
    ap.add_argument("--skip-research", action="store_true")
    ap.add_argument("--no-semantic-check", action="store_true")
    ap.add_argument("--no-12k", action="store_true")
    ap.add_argument("--no-issuer-q4", action="store_true")
    ap.add_argument("--exchange-notices", dest="exchange_notices", action="store_true",
                    default=True,
                    help="MIAX/OCC special-cash notice recovery for incomplete captures. "
                         "Default ON after the 2026-12-24 PDF/exchange-notice validation; "
                         "the gate only runs for empty/special-cash-incomplete captures.")
    ap.add_argument("--no-exchange-notices", dest="exchange_notices", action="store_false",
                    help="Disable exchange-notice recovery for a controlled comparison.")
    ap.add_argument("--web-search", dest="web_search", action="store_true", default=True,
                    help="OpenAI Responses web-search fallback for empty captures (default ON; "
                         "three targeted queries and a 60k per-case token cap for web-search runs)")
    ap.add_argument("--no-web-search", dest="web_search", action="store_false",
                    help="Disable the web-search fallback for a controlled comparison")
    ap.add_argument("--max-sec-requests", type=int, default=500)
    ap.add_argument("--ledger-db", type=Path, default=None,
                    help="Optional SQLite path to append 11-CA predictions into d2d.ledger")
    ap.add_argument("--publish-webapp-snapshot", action="store_true",
                    help="Publish this run into reports/ca-11-blind-snapshot/ for durable webapp builds")
    ap.add_argument("--refresh-webapp", action="store_true",
                    help="Rebuild webapp/data.json + webapp/data.js from this run (or published snapshot)")
    args = ap.parse_args()

    out_dir = args.out_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    tasks_dir = out_dir / "tasks"
    tasks_dir.mkdir(parents=True, exist_ok=True)
    cache_dir = args.cache_dir.resolve()
    cache_dir.mkdir(parents=True, exist_ok=True)

    refs = load_references(args.groundtruth)
    if args.action_type:
        want_types = {a.strip().upper() for a in args.action_type}
        unknown = want_types - set(ACTION_TYPES)
        if unknown:
            raise SystemExit(f"Unknown --action-type: {sorted(unknown)}")
        refs = [r for r in refs if str(r.get("action_type") or "").upper() in want_types]
    if args.ticker:
        want_tickers = {t.strip().upper() for t in args.ticker}
        refs = [r for r in refs if str(r.get("ticker") or "").upper() in want_tickers]
    if args.reference_id:
        want_refs = {str(r).strip() for r in args.reference_id if str(r).strip()}
        refs = [r for r in refs if str(r.get("reference_id") or "") in want_refs]
    if args.cohort:
        refs = [r for r in refs if r.get("cohort") == args.cohort]

    if args.per_type_limit and args.per_type_limit > 0:
        counts: dict[str, int] = {}
        capped = []
        for r in refs:
            at = str(r.get("action_type") or "").upper()
            if counts.get(at, 0) < args.per_type_limit:
                capped.append(r)
                counts[at] = counts.get(at, 0) + 1
        refs = capped

    refs_by_id = {str(r["reference_id"]): r for r in refs}
    tasks = build_pair_tasks(refs)
    if args.limit and args.limit > 0:
        tasks = tasks[:args.limit]
    refs = [refs_by_id[rid] for task in tasks for rid in task.reference_ids]
    ref_task_ids = [task.task_id for task in tasks for _ in task.reference_ids]

    shared_model, model_cfg = _build_model_client(args, out_dir)
    web_model = None
    if getattr(args, "web_search", False) and shared_model is not None:
        factory = getattr(shared_model.client, "web_search_client", None)
        if callable(factory):
            try:
                web_model = SharedClient(shared_model.path, factory(), shared_model.calls, shared_model.tokens)
            except Exception as exc:
                print(f"[ca-blind][WARN] web search unavailable: {type(exc).__name__}: {exc}", flush=True)
    builtin_ciks, _builtin_homes = security_master_defaults()
    builtin_homes = security_master_merged_ir()
    builtin_ciks = {**security_master_historical(), **builtin_ciks}

    access_batch = SourceAccessBatch()
    sec_recorder = Recorder("ca-blind-sec")
    sec_fetcher = Fetcher(
        cache_dir,
        sec_recorder,
        allowed_hosts={"www.sec.gov", "data.sec.gov"},
        content_parse=True,
        access_batch=access_batch,
    )
    sec_adapter = SecAdapter(sec_fetcher)
    titles = _sec_titles_map(sec_adapter)

    progress_log = out_dir / "progress.jsonl"
    task_results: list[dict] = []
    all_cases: list[dict] = []
    predictions_by_task: dict[str, list[dict]] = {}

    print(
        f"[ca-blind] starting {len(tasks)} blind tasks ({len(refs)} GT refs) | "
        f"model={model_cfg.get('model_id') or model_cfg.get('configuration')} | out={out_dir}",
        flush=True,
    )

    for idx, task in enumerate(tasks, 1):
        ckpt = tasks_dir / f"{_safe_id(task.task_id)}.json"
        if args.resume and ckpt.exists():
            result = json.loads(ckpt.read_text(encoding="utf-8"))
            reused = True
        else:
            result = _run_one_task(
                task,
                sec_fetcher=sec_fetcher,
                sec_adapter=sec_adapter,
                titles=titles,
                builtin_ciks=builtin_ciks,
                builtin_homes=builtin_homes,
                shared_model=shared_model,
                web_model=web_model,
                cache_dir=cache_dir,
                out_dir=out_dir,
                access_batch=access_batch,
                args=args,
            )
            _save_json(ckpt, result)
            _append_jsonl(progress_log, {
                "at": result["completed_at"],
                "index": idx,
                "total": len(tasks),
                "task_id": result["task_id"],
                "ticker": task.ticker,
                "announcement_date": task.announcement_date,
                "discovery": result["discovery"],
                "routed": result["routing"]["families"],
                "router_mode": result["routing"]["router_mode"],
                "duration_s": result["duration_s"],
                "case_states": [f"{r['action_type']}:{r['case_state']}" for r in result["family_runs"]],
            })
            reused = False

        task_results.append(result)
        predictions_by_task[task.task_id] = result.get("predictions") or []
        all_cases.extend(result.get("cases") or [])
        tag = "CACHED" if reused else f"{result['duration_s']}s"
        print(
            f"[{idx}/{len(tasks)}] {task.task_id} ({tag}) "
            f"disc={result['discovery']} routed={result['routing']['families']} "
            f"mode={result['routing']['router_mode']}",
            flush=True,
        )

    # Publish all cases into events.sqlite using Dividend's exact human-hold state machine
    events_db = out_dir / "events.sqlite"
    with closing(sqlite3.connect(events_db)) as db:
        published_cases = publish_research_states(db, all_cases) if all_cases else []
        queue = review_work(db)

    if args.ledger_db is not None:
        from d2d import ledger as ca_ledger
        run_id = f"ca-blind-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}"
        with closing(ca_ledger.connect(args.ledger_db)) as lconn:
            ca_ledger.run_start(lconn, run_id, args={"groundtruth": str(args.groundtruth), "tasks": len(task_results)})
            recorded = 0
            for res in task_results:
                inp = res.get("input") or {}
                for pred in res.get("predictions") or []:
                    ca_ledger.record_ca_prediction(
                        lconn, run_id, inp.get("ticker", ""), inp.get("announcement_date", ""),
                        pred, model_used=str(model_cfg.get("model_id") or "rules-only"),
                    )
                    recorded += 1
            ca_ledger.run_finish(lconn, run_id, stats={"tasks": len(task_results), "predictions_recorded": recorded})

    evaluation = evaluate_engine_dataset(refs, predictions_by_task, task_ids=ref_task_ids)
    usage = _load_usage_summary(out_dir / "model-usage.sqlite", out_dir / "model-budget.sqlite")

    # Write final artifacts (all inside workspace out_dir)
    pred_lines = [
        json.dumps({"task_id": r["task_id"], "input": r["input"], "predictions": r["predictions"]},
                   default=str, ensure_ascii=False)
        for r in task_results
    ]
    atomic_write(out_dir / "predictions.jsonl", ("\n".join(pred_lines) + ("\n" if pred_lines else "")).encode("utf-8"))
    _save_json(out_dir / "case-results.json", {"cases": published_cases, "task_count": len(task_results)})
    _save_json(out_dir / "review-queue.json", queue)
    _save_json(out_dir / "evaluation.json", {**evaluation, "usage": usage, "model_config": model_cfg})
    summary_md = _render_summary_md(args, out_dir, model_cfg, task_results, evaluation, queue, usage)
    atomic_write(out_dir / "summary.md", summary_md.encode("utf-8"))

    overall = evaluation.get("overall") or {}
    print(
        f"[ca-blind] DONE | recall={overall.get('event_found', 0)}/{overall.get('events', 0)} "
        f"| val_acc={overall.get('value_hits', 0)}/{overall.get('value_total', 0)} "
        f"| strict_explicit={overall.get('strict_explicit_value_hits', 0)}/{overall.get('strict_explicit_value_total', 0)} "
        f"| status_acc={overall.get('status_hits', 0)}/{overall.get('status_total', 0)} "
        f"| fab={overall.get('fabricated_fields', 0)} "
        f"| llm_calls={usage['calls']} in_tok={usage['input_tokens']} out_tok={usage['output_tokens']} "
        f"| review_queue={len(queue)}",
        flush=True,
    )

    blind_webapp_src = out_dir
    if args.publish_webapp_snapshot:
        from tools.publish_ca11_snapshot import DEFAULT_OUT_DIR as CA11_SNAPSHOT_OUT, publish_snapshot
        manifest = publish_snapshot(out_dir, args.groundtruth, CA11_SNAPSHOT_OUT)
        blind_webapp_src = CA11_SNAPSHOT_OUT
        print(
            f"[ca-blind] published webapp snapshot -> {CA11_SNAPSHOT_OUT.relative_to(ROOT)} "
            f"(tasks={manifest['tasks']} events={manifest['overall']['events']})",
            flush=True,
        )
    if args.refresh_webapp:
        from tools.refresh_webapp import refresh_webapp
        refresh_webapp(blind_dir=str(blind_webapp_src))


if __name__ == "__main__":
    main()
