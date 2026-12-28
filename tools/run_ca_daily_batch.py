#!/usr/bin/env python3
"""GT-free US daily watch batch runner.

For one US/Eastern session date and the frozen US pool (218 tickers), this runs
the current blind multi-CA loop (`_run_one_task`) once per ticker with only
(ticker, date) as input.  It is the production daily path: no GT, no answer
dates/families, no offline repairs.

Usage:
  python3 tools/run_ca_daily_batch.py --as-of 2026-12-24 --workers 4
  python3 tools/run_ca_daily_batch.py --limit 3 --snapshot-dir reports/ca-daily-smoke
  python3 tools/run_ca_daily_batch.py --dry-run

The coordinator spawns per-ticker subprocesses (same isolation as the 229
benchmark runner), collects results, builds a daily snapshot, and optionally
rebuilds the webapp Daily Watch data.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import datetime as dt
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from d2d.ca_field_registry import SCHEMA_VERSION as CA_SCHEMA_VERSION
from d2d.ca_field_registry import SUBSTANTIVE_FIELDS  # canonical daily substantive gate
from d2d.ca_field_registry import required_fields_by_region
from tools.build_ca_daily_ledger import write_ledger

DEFAULT_POOL = ROOT / "data/watchlists/us-daily-watch-v1/universe.txt"
DEFAULT_CONFIG = ROOT / "config/ca-daily-us-218-v1"
DEFAULT_SNAPSHOT = ROOT / "reports/ca-daily"
DEFAULT_RUN_ROOT = ROOT / "runs/ca-daily/us-daily-watch-v1"
DEFAULT_BUDGETS = {
    "max_model_calls": 8,
    "max_model_tokens": 60000,
    "max_research_actions": 4,
    "max_research_plans": 2,
    "max_research_seconds": 30,
    "max_requests": 80,
    "process_timeout": 420,
}


def _now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _easter_sunday(year: int) -> dt.date:
    """Anonymous Gregorian Easter algorithm (for Good Friday)."""
    a, b, c = year % 19, year // 100, year % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month = (h + l - 7 * m + 114) // 31
    day = (h + l - 7 * m + 114) % 31 + 1
    return dt.date(year, month, day)


def _nth_weekday(year: int, month: int, weekday: int, n: int) -> dt.date:
    d = dt.date(year, month, 1)
    d += dt.timedelta(days=(weekday - d.weekday()) % 7)
    return d + dt.timedelta(days=7 * (n - 1))


def _last_weekday(year: int, month: int, weekday: int) -> dt.date:
    d = dt.date(year, month + 1, 1) - dt.timedelta(days=1) if month < 12 else dt.date(year, 12, 31)
    d -= dt.timedelta(days=(d.weekday() - weekday) % 7)
    return d


def _observed(d: dt.date) -> dt.date:
    if d.weekday() == 5:
        return d - dt.timedelta(days=1)
    if d.weekday() == 6:
        return d + dt.timedelta(days=1)
    return d


def us_market_holidays(year: int) -> set[dt.date]:
    """NYSE-style regular US equity holidays (observed dates included)."""
    easter = _easter_sunday(year)
    days = {
        _observed(dt.date(year, 1, 1)),
        _nth_weekday(year, 1, 0, 3),          # MLK
        _nth_weekday(year, 2, 0, 3),          # Presidents
        easter - dt.timedelta(days=2),        # Good Friday
        _last_weekday(year, 5, 0),            # Memorial
        _observed(dt.date(year, 6, 19)),      # Juneteenth
        _observed(dt.date(year, 7, 4)),       # Independence
        _nth_weekday(year, 9, 0, 1),          # Labor
        _nth_weekday(year, 11, 3, 4),         # Thanksgiving
        _observed(dt.date(year, 12, 25)),     # Christmas
    }
    return days


def is_us_market_holiday(day: dt.date) -> bool:
    return day in us_market_holidays(day.year)


def latest_us_session(now: dt.datetime | None = None) -> dt.date:
    """Last completed US weekday session at ``now`` (US/Eastern).

    A 09:30 Asia/Shanghai run maps to the previous US evening and thus returns
    that US session date.  Regular NYSE-style holidays are skipped.  Pass
    --as-of to override explicitly.
    """
    from zoneinfo import ZoneInfo
    now_et = (now or dt.datetime.now(dt.timezone.utc)).astimezone(ZoneInfo("America/New_York"))
    day = now_et.date()
    if now_et.weekday() < 5 and (now_et.hour, now_et.minute) >= (16, 0) and not is_us_market_holiday(day):
        return day
    day -= dt.timedelta(days=1)
    while day.weekday() >= 5 or is_us_market_holiday(day):
        day -= dt.timedelta(days=1)
    return day


def _load_config(config_dir: Path) -> tuple[dict, dict]:
    policy = json.loads((config_dir / "policy.json").read_text(encoding="utf-8"))
    runtime = json.loads((config_dir / "runtime.json").read_text(encoding="utf-8"))
    return policy, runtime


def _safe_part(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", str(s)).strip("_") or "x"


def _event_fields(p: dict) -> dict:
    return p.get("fields") if isinstance(p.get("fields"), dict) else {}


def _announcement_date(fields: dict, as_of: str) -> str:
    v = fields.get("announcement_date")
    if v:
        return str(v)[:10]
    ed = fields.get("event_dates")
    if isinstance(ed, dict) and ed.get("announcement_date"):
        return str(ed["announcement_date"])[:10]
    return as_of


def _upcoming_dates(fields: dict, as_of: str, horizon_days: int = 45) -> list[dict]:
    out = []
    try:
        base = dt.date.fromisoformat(as_of)
    except ValueError:
        return out
    for key, value in fields.items():
        if not isinstance(value, str) or not value:
            continue
        if not any(k in key for k in ("date", "pay", "ex_", "effective", "completion", "distribution")):
            continue
        try:
            d = dt.date.fromisoformat(value[:10])
        except ValueError:
            continue
        if 0 <= (d - base).days <= horizon_days:
            out.append({"field": key, "date": d.isoformat(), "days_from_session": (d - base).days})
    out.sort(key=lambda x: (x["date"], x["field"]))
    return out



# SUBSTANTIVE_FIELDS is imported from d2d.ca_field_registry (single source of truth).


def _is_substantive_prediction(p: dict) -> bool:
    fields = _event_fields(p)
    status = p.get("field_status") or {}
    for key in SUBSTANTIVE_FIELDS.get(str(p.get("action_type") or ""), ()):
        value = fields.get(key)
        if value is None or value == "" or str(value) in ("None", "null"):
            continue
        if "NOT_DISCLOSED" in str(status.get(key) or ""):
            continue
        return True
    return False


_GENERIC_IR_SEGMENTS = {
    "stock-information", "stock-info", "stock-quote", "stock-quote-and-chart",
    "dividend-history", "dividends", "shareholder-information", "events-and-presentations",
    "events-presentations", "corporate-governance", "financial-information",
    "annual-reports", "annual-report", "sec-filings", "sec-filings-and-reports",
    "investor-information", "news-events", "media-resources", "email-alerts",
}


def _is_generic_ir_page(url: str) -> bool:
    """IR tool/index pages are not announcements even when fetched on as_of."""
    from urllib.parse import urlsplit
    try:
        parts = urlsplit(url)
    except ValueError:
        return True
    segs = [x.lower() for x in (parts.path or "").split("/") if x]
    if any(x in _GENERIC_IR_SEGMENTS for x in segs):
        return True
    return (parts.path or "").lower().endswith(
        ("/dividends", "/dividend-history", "/stock-information", "/stock-info"))


def _sec_accession_year(url: str) -> int | None:
    m = re.search(r"/(\d{18})/", url) or re.search(r"/(\d{10}-\d{2}-\d{6})/", url)
    if not m:
        return None
    acc = m.group(1).replace("-", "")
    try:
        return 2000 + int(acc[10:12])
    except ValueError:
        return None


def _trusted_source_urls(out_dir: Path, as_of: str = "") -> set[str]:
    """URLs whose publication date was actually verified by capture diagnostics."""
    trusted: set[str] = set()
    diag_dir = out_dir / "source-diagnostics"
    if not diag_dir.exists():
        return trusted
    for fp in diag_dir.glob("*.json"):
        try:
            d = json.loads(fp.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if fp.name.endswith(".web-search.json"):
            for x in d.get("selected") or []:
                if x.get("url"):
                    trusted.add(x["url"])
        elif fp.name.endswith(".exchange-notice.json"):
            a = d.get("audit") or {}
            if a.get("created_prediction") or a.get("changed_fields"):
                if a.get("url"):
                    trusted.add(a["url"])
        else:
            for sec in d.get("securities") or []:
                recovery = sec.get("origin_recovery") or {}
                if as_of and recovery.get("status") == "FOUND" and recovery.get("origin_proof"):
                    receipt = recovery.get("source_receipt") or {}
                    for item in receipt.get("dated_articles") or []:
                        if item.get("url") and str(item.get("published") or "")[:10] == as_of:
                            trusted.add(item["url"])
                for x in (sec.get("ir") or {}).get("dated_articles") or []:
                    if x.get("url"):
                        trusted.add(x["url"])
    return trusted


def _url_has_date_token(url: str, as_of: str) -> bool:
    y, m, d = as_of[:4], str(int(as_of[5:7])), str(int(as_of[8:10]))
    return any(t in (url or "") for t in (as_of, f"{y}/{m.zfill(2)}/{d.zfill(2)}", f"{y}{m.zfill(2)}{d.zfill(2)}"))


def _has_trusted_daily_source(p: dict, trusted: set[str], as_of: str, discovery: str = "") -> bool:
    """Daily primary requires a dated announcement source, not a generic IR page.

    SEC/Q4/dated-IR/web-search-selected URLs qualify; old SEC accessions (more
    than one calendar year before as_of) and IR tool/landing pages do not.
    """
    from urllib.parse import urlsplit
    for src in p.get("sources") or []:
        url = str(src.get("url") or "")
        if not url or _is_generic_ir_page(url):
            continue
        host = (urlsplit(url).hostname or "").lower()
        if host in ("www.sec.gov", "sec.gov", "data.sec.gov"):
            # Web-selected SEC URLs cannot prove their filing date; RWT/UPLD
            # showed old 8-Ks being accepted because they mention as_of as a
            # future record/last-trading date. Accept SEC only from deterministic
            # same-day capture unless the URL itself carries the date.
            if "SEC" not in discovery.upper() and not _url_has_date_token(url, as_of):
                continue
            year = _sec_accession_year(url)
            if year is not None and year < int(as_of[:4]) - 1:
                continue
            return True
        if url in trusted:
            return True
    return False


def _status_for_prediction(p: dict) -> str:
    state = str(p.get("case_state") or "")
    if state == "awaiting_event_signoff":
        return "AWAITING_SIGNOFF"
    if state == "human_review_required":
        return "REVIEW"
    return state.upper() if state else "UNKNOWN"


def _event_record(p: dict, ticker: str, as_of: str) -> dict:
    fields = _event_fields(p)
    ann = _announcement_date(fields, as_of)
    confidence = p.get("confidence")
    level = confidence.get("level") if isinstance(confidence, dict) else confidence
    action_type = str(p.get("action_type") or "UNKNOWN")
    return {
        "event_key": f"{ticker}|{action_type}|{ann}",
        "ticker": ticker,
        "action_type": action_type,
        "announcement_date": ann,
        "observed_session": as_of,
        "status": _status_for_prediction(p),
        "case_state": p.get("case_state"),
        "confidence": level,
        "direct_evidence": p.get("direct_evidence"),
        "fields": fields,
        "field_status": p.get("field_status") or {},
        "quotes": p.get("quotes") or {},
        "sources": p.get("sources") or [],
        "issues": p.get("issues") or [],
        "upcoming": _upcoming_dates(fields, as_of),
        "change": "NEW",
        "first_seen": as_of,
    }


def _previous_snapshot(snapshot_dir: Path, as_of: str) -> dict | None:
    """Get latest known events, including keys absent from intervening sessions."""
    candidates = []
    if snapshot_dir.exists():
        for p in snapshot_dir.glob("*/summary.json"):
            try:
                d = json.loads(p.read_text(encoding="utf-8"))
                day = str(d.get("us_session_date") or "")
                if day and day < as_of and d.get("status") == "COMPLETE":
                    candidates.append((day, d))
            except (OSError, ValueError):
                continue
    if not candidates:
        return None
    prior = {}
    for _, snapshot in sorted(candidates, key=lambda item: item[0]):
        for event in snapshot.get("events") or []:
            if event.get("event_key"):
                prior[event["event_key"]] = event
    return {"events": list(prior.values())}


def _apply_changes(events: list[dict], previous: dict | None, as_of: str) -> None:
    if not previous:
        return
    prev = {e.get("event_key"): e for e in (previous.get("events") or []) if e.get("event_key")}
    for e in events:
        old = prev.get(e["event_key"])
        if old is None:
            e["change"] = "NEW"
            e["first_seen"] = as_of
        else:
            same = (old.get("fields") == e.get("fields") and old.get("field_status") == e.get("field_status"))
            e["change"] = "UNCHANGED" if same else "UPDATED"
            e["first_seen"] = old.get("first_seen") or as_of


def _config_hash(policy: dict, runtime: dict) -> str:
    """Stable fingerprint of the daily contract; changes mean results are not directly comparable."""
    payload = {"schema_version": CA_SCHEMA_VERSION, "policy": policy, "runtime": runtime}
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def select_web_search_tickers(pool: list[str], as_of: str, limit: int,
                                priority: list[str] | tuple[str, ...] = ()) -> list[str]:
    """Choose the bounded web-search candidate set for one daily run.

    ``limit == 0`` means unlimited (all pool tickers).  Otherwise prior-event
    tickers are prioritised first, then the rest are chosen in a deterministic
    session-ordinal rotation so every ticker gets web-search coverage over a
    small number of sessions.  The old behaviour (search every empty capture on
    every run) is available explicitly with ``--web-search-limit 0``.
    """
    if limit is None or int(limit) <= 0 or int(limit) >= len(pool):
        return list(pool)
    n = int(limit)
    ordered: list[str] = []
    seen: set[str] = set()
    for t in priority:
        t = str(t).upper()
        if t in pool and t not in seen and len(ordered) < n:
            ordered.append(t)
            seen.add(t)
    if len(ordered) < n:
        remaining = [t for t in pool if t not in seen]
        offset = dt.date.fromisoformat(as_of).toordinal() % len(remaining) if remaining else 0
        for i in range(n - len(ordered)):
            t = remaining[(offset + i) % len(remaining)]
            if t not in seen:
                ordered.append(t)
                seen.add(t)
    return ordered


def build_snapshot(as_of: str, pool: list[str], per_ticker: list[dict], events: list[dict],
                   previous: dict | None, *, basket_id: str, started_at: str,
                   selected_count: int, pool_count: int | None = None,
                   model_info: dict | None = None, suppressed_events: list[dict] | None = None,
                   raw_events: int | None = None, provenance: dict | None = None) -> dict:
    _apply_changes(events, previous, as_of)
    for e in events:
        e["is_primary"] = (e.get("announcement_date") == as_of or e.get("observed_session") == as_of)
    completed = sum(1 for x in per_ticker if x.get("status") == "COMPLETED")
    failed = sum(1 for x in per_ticker if x.get("status") in ("FAILED", "TIMEOUT"))
    total_pool = pool_count if pool_count is not None else len(pool)
    if selected_count != total_pool:
        overall = "SAMPLE"
    elif failed:
        overall = "PARTIAL"
    else:
        overall = "COMPLETE"
    return {
        "schema_version": "ca-daily-watch-v1",
        "basket_id": basket_id,
        "us_session_date": as_of,
        "generated_at": _now_iso(),
        "started_at": started_at,
        "window": [as_of, as_of],
        "status": overall,
        "summary": {
            "pool": total_pool,
            "attempted": selected_count,
            "completed": completed,
            "failed": failed,
            "events": len(events),
            "raw_predictions": raw_events if raw_events is not None else len(events),
            "suppressed_events": len(suppressed_events or []),
            "new_events": sum(1 for e in events if e.get("change") == "NEW"),
            "updated_events": sum(1 for e in events if e.get("change") == "UPDATED"),
            "tickers_with_events": len({e["ticker"] for e in events}),
            "by_action_type": {},
            "by_change": {},
        },
        "events": events,
        "suppressed_events": suppressed_events or [],
        "per_ticker": per_ticker,
        "model": model_info or {},
        "provenance": {"schema_version": CA_SCHEMA_VERSION, **(provenance or {})},
        "coverage_note": ("One US session, blind ticker+date tasks; primary = announcements observed in the session; "
                          "secondary = ex/record/pay/effective dates in the next 45 days. "
                          "GT-free runtime; no offline repairs." if overall != "SAMPLE"
                          else "SAMPLE run (subset of pool); not a full daily coverage claim."),
    }


def _summary_counts(snapshot: dict) -> None:
    by_type: dict[str, int] = {}
    by_change: dict[str, int] = {}
    by_suppressed: dict[str, int] = {}
    for e in snapshot.get("events") or []:
        by_type[e.get("action_type")] = by_type.get(e.get("action_type"), 0) + 1
        by_change[e.get("change")] = by_change.get(e.get("change"), 0) + 1
    snapshot["summary"]["by_action_type"] = by_type
    snapshot["summary"]["by_change"] = by_change
    for x in snapshot.get("suppressed_events") or []:
        reason = str(x.get("reason") or "unknown")
        by_suppressed[reason] = by_suppressed.get(reason, 0) + 1
    snapshot["summary"]["suppressed_by_reason"] = by_suppressed


# ---------------------------------------------------------------------------
# Worker (per-ticker subprocess)
# ---------------------------------------------------------------------------

def _worker_namespace(model_dir: Path, args, runtime: dict, web_search: bool) -> SimpleNamespace:
    budgets = {**DEFAULT_BUDGETS, **(runtime.get("budgets") or {})}
    return SimpleNamespace(
        model=args.model,
        model_env=str(Path(args.model_env) if args.model_env else ROOT / ".env.ca-evidence"),
        max_model_calls=budgets["max_model_calls"],
        max_model_tokens=budgets["max_model_tokens"],
        lookback_days=0,
        lookahead_days=0,
        max_filings=8,
        max_docs=12,
        max_families=11,
        max_research_actions=budgets["max_research_actions"],
        max_research_plans=budgets["max_research_plans"],
        max_research_seconds=budgets["max_research_seconds"],
        critic_reads=1,
        review_candidates=False,
        step_critic=False,
        skip_research=False,
        no_semantic_check=False,
        no_12k=False,
        no_issuer_q4=False,
        exchange_notices=True,
        web_search=bool(web_search),
        web_search_max_searches=int(getattr(args, "web_search_max_searches", 3) or 3),
        max_sec_requests=budgets.get("max_requests", 80),
        daily_runtime=False,
        daily_watch=True,
        daily_prepared_capture=None,
        daily_known_versions=set(),
        observed_url_updates=[],
        issuer_fetcher_class=None,
    )


def worker_main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="run_ca_daily_batch.py worker")
    ap.add_argument("--ticker", required=True)
    ap.add_argument("--as-of", required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--policy", type=Path, required=True)
    ap.add_argument("--runtime", type=Path, required=True)
    ap.add_argument("--model", choices=("required", "auto", "off"), default="required")
    ap.add_argument("--model-env", default=str(ROOT / ".env.ca-evidence"))
    ap.add_argument("--web-search", dest="web_search", action="store_true", default=True,
                    help="web-search enrichment for empty captures (default ON; use --no-web-search for ablation)")
    ap.add_argument("--no-web-search", dest="web_search", action="store_false")
    ap.add_argument("--web-search-max-searches", type=int, default=3)
    args = ap.parse_args(argv)

    from tools import run_ca_blind_agent as R
    from d2d.ai.shared_client import SharedClient
    from d2d.ca_search_core import SearchTask
    from d2d.net import Fetcher, Recorder, SourceAccessBatch
    from d2d.sources.sec import SecAdapter
    from d2d.security_master import defaults, historical_identities, merged_ir_origins

    ticker = args.ticker.upper()
    as_of = args.as_of
    out_dir = args.out_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    cache_dir = (out_dir.parents[3] / "cache") if len(out_dir.parents) >= 4 else ROOT / "runs/ca-daily/cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    policy = json.loads(args.policy.read_text(encoding="utf-8"))
    runtime = json.loads(args.runtime.read_text(encoding="utf-8"))
    args_ns = _worker_namespace(out_dir, args, runtime, args.web_search)
    args_ns.issuer_fetcher_class = Fetcher

    shared_model, model_cfg = R._build_model_client(args_ns, out_dir)
    web_model = None
    if args_ns.web_search and shared_model is not None:
        factory = getattr(shared_model.client, "web_search_client", None)
        if callable(factory):
            try:
                web_model = SharedClient(shared_model.path, factory(), shared_model.calls, shared_model.tokens)
            except Exception as exc:
                print(f"[daily-worker][WARN] web search unavailable: {type(exc).__name__}: {exc}", flush=True)

    ciks, _ = defaults()
    homes = merged_ir_origins()
    ciks = {**historical_identities(), **{str(k).upper(): v for k, v in ciks.items()}}
    for t, info in (policy.get("issuers") or {}).items():
        if info.get("cik"):
            try:
                ciks[t] = int(str(info["cik"]).lstrip("0") or "0")
            except ValueError:
                pass
        if t not in homes and info.get("approved_hosts"):
            homes[t] = {"ir_home": "https://" + sorted(info["approved_hosts"])[0].strip("/") + "/"}

    access_batch = SourceAccessBatch()
    sec_transport = "windows_curl" if os.name == "nt" else "python"
    sec_opener = None
    if sec_transport == "windows_curl":
        from d2d.ca_daily_runtime import NativeHTTPSReader
        sec_opener = NativeHTTPSReader(cache_dir, {"www.sec.gov", "data.sec.gov"})
    sec_fetcher = Fetcher(cache_dir, Recorder("ca-daily-sec"),
                          allowed_hosts={"www.sec.gov", "data.sec.gov"}, opener=sec_opener,
                          content_parse=True, access_batch=access_batch)
    sec_adapter = SecAdapter(sec_fetcher)
    titles = R._sec_titles_map(sec_adapter)
    task = SearchTask(ticker=ticker, announcement_date=as_of, window_start=as_of,
                      task_id=f"{ticker}-{as_of}")
    started = time.monotonic()
    result = R._run_one_task(
        task, sec_fetcher=sec_fetcher, sec_adapter=sec_adapter, titles=titles,
        builtin_ciks=ciks, builtin_homes=homes, shared_model=shared_model, web_model=web_model,
        cache_dir=cache_dir, out_dir=out_dir, access_batch=access_batch, args=args_ns,
    )
    result["_daily"] = {
        "ticker": ticker, "as_of": as_of, "worker_seconds": round(time.monotonic() - started, 2),
        "model_id": model_cfg.get("model_id"), "web_search": bool(args.web_search),
        "web_search_max_searches": int(getattr(args, "web_search_max_searches", 3) or 3),
        "web_search_available": web_model is not None,
        "sec_transport": sec_transport,
        "model_mode": args.model,
        "policy_version": policy.get("version"),
    }
    (out_dir / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"ticker": ticker, "as_of": as_of, "predictions": len(result.get("predictions") or []),
                      "seconds": result["_daily"]["worker_seconds"]}, ensure_ascii=False), flush=True)
    return 0


# ---------------------------------------------------------------------------
# Coordinator
# ---------------------------------------------------------------------------

def _atomic_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    tmp.replace(path)


def coord_main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description="US daily watch batch coordinator (GT-free)")
    ap.add_argument("--as-of", default="", help="US session date YYYY-MM-DD; default = last completed US session")
    ap.add_argument("--tickers", default="", help="comma separated subset for smoke/targeted runs")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--config-dir", type=Path, default=DEFAULT_CONFIG)
    ap.add_argument("--snapshot-dir", type=Path, default=DEFAULT_SNAPSHOT)
    ap.add_argument("--run-root", type=Path, default=DEFAULT_RUN_ROOT)
    ap.add_argument("--model", choices=("required", "auto", "off"), default="required")
    ap.add_argument("--model-env", default=str(ROOT / ".env.ca-evidence"))
    ap.add_argument("--web-search", dest="web_search", action="store_true", default=True,
                    help="web-search enrichment for empty captures (default ON; use --no-web-search for ablation)")
    ap.add_argument("--no-web-search", dest="web_search", action="store_false")
    ap.add_argument("--web-search-limit", type=int, default=None,
                    help="max tickers allowed to use web-search fallback per run; 0 = unlimited; default from runtime web_search_budget")
    ap.add_argument("--web-search-max-searches", type=int, default=None,
                    help="max web-search queries per ticker; default from runtime web_search_budget")
    ap.add_argument("--force", action="store_true", help="rerun tickers even when result.json exists")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--no-webapp", action="store_true")
    ap.add_argument("--publish", action="store_true",
                    help="after building the snapshot/webapp data, commit and push the daily files")
    ap.add_argument("--process-timeout", type=int, default=0)
    args = ap.parse_args(argv)

    policy, runtime = _load_config(args.config_dir)
    full_pool = [t.strip().upper() for t in DEFAULT_POOL.read_text(encoding="utf-8").split() if t.strip()]
    pool = list(full_pool)
    if args.tickers:
        wanted = {t.strip().upper() for t in args.tickers.split(",") if t.strip()}
        unknown = wanted - set(pool)
        if unknown:
            ap.error(f"tickers not in frozen pool: {sorted(unknown)}")
        pool = [t for t in pool if t in wanted]
    if args.limit > 0:
        pool = pool[:args.limit]
    as_of = args.as_of or latest_us_session().isoformat()
    if dt.date.fromisoformat(as_of).isoformat() != as_of:
        ap.error("Use YYYY-MM-DD")
    if not pool:
        ap.error("Select at least one ticker")
    ws_budget = runtime.get("web_search_budget") or {}
    if args.web_search_limit is None:
        args.web_search_limit = int(ws_budget.get("max_tickers_per_run", 24) or 0)
    if args.web_search_max_searches is None:
        args.web_search_max_searches = int(ws_budget.get("max_searches_per_ticker", 3) or 3)
    args.web_search_max_searches = max(1, int(args.web_search_max_searches))
    per_ticker_token_cap = int((runtime.get("budgets") or {}).get("max_model_tokens", 60000) or 60000)
    run_token_budget = int(ws_budget.get("max_tokens_per_run", 0) or 0)
    if args.web_search_limit > 0 and run_token_budget > 0:
        max_by_tokens = max(1, run_token_budget // per_ticker_token_cap)
        if args.web_search_limit > max_by_tokens:
            print(f"[daily] web-search limit reduced {args.web_search_limit} -> {max_by_tokens} "
                  f"to fit run token budget {run_token_budget}", flush=True)
            args.web_search_limit = max_by_tokens
    previous_for_gate = _previous_snapshot(args.snapshot_dir, as_of)
    prior_event_tickers = sorted({
        str(e.get("ticker") or "").upper()
        for e in (previous_for_gate or {}).get("events", [])
        if e.get("ticker")
    })
    if args.web_search:
        selected_web_search = select_web_search_tickers(
            pool, as_of, args.web_search_limit, priority=prior_event_tickers)
    else:
        selected_web_search = []
    web_search_set = set(selected_web_search)
    run_dir = args.run_root / "runs" / as_of
    log_dir = run_dir / "logs"
    if args.dry_run:
        print(json.dumps({"as_of": as_of, "pool_selected": len(pool), "workers": args.workers,
                          "run_dir": str(run_dir), "snapshot_dir": str(args.snapshot_dir),
                          "web_search": args.web_search,
                          "web_search_limit": args.web_search_limit,
                          "web_search_max_searches": args.web_search_max_searches,
                          "web_search_selected_count": len(selected_web_search),
                          "web_search_selected": selected_web_search,
                          "web_search_priority": prior_event_tickers,
                          "status": "DRY_RUN"}, ensure_ascii=False))
        return 0
    log_dir.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        import msvcrt
    else:
        import fcntl
    lock_file = open(args.run_root / "daily.lock", "w")
    try:
        if os.name == "nt":
            msvcrt.locking(lock_file.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            fcntl.flock(lock_file, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except (BlockingIOError, PermissionError):
        print("[daily] another daily run holds the lock; exiting", flush=True)
        return 2
    budgets = {**DEFAULT_BUDGETS, **(runtime.get("budgets") or {})}
    process_timeout = args.process_timeout or budgets.get("process_timeout", 420)
    started_at = _now_iso()
    worker_script = str(Path(__file__).resolve())

    def run_one(ticker: str) -> dict:
        out_dir = run_dir / "o" / f"{ticker}-{as_of}"
        existing = out_dir / "result.json"
        web_enabled = bool(args.web_search and ticker in web_search_set)
        t0 = time.monotonic()
        if existing.exists() and not args.force:
            try:
                d = json.loads(existing.read_text(encoding="utf-8"))
                prior = d.get("_daily") or {}
                if (prior.get("web_search") != web_enabled or prior.get("model_mode") != args.model
                        or prior.get("as_of") != as_of or prior.get("ticker") != ticker):
                    raise ValueError("Incompatible cached task")
                if ("web_search_max_searches" in prior
                        and int(prior.get("web_search_max_searches") or 0) != args.web_search_max_searches):
                    raise ValueError("Incompatible cached web-search query budget")
                return {"ticker": ticker, "status": "COMPLETED", "cached": True,
                        "seconds": round(time.monotonic() - t0, 2), "out_dir": str(out_dir),
                        "predictions": len(d.get("predictions") or []), "error": ""}
            except (OSError, ValueError):
                pass
        cmd = [sys.executable, worker_script, "worker", "--ticker", ticker, "--as-of", as_of,
               "--out-dir", str(out_dir), "--policy", str(args.config_dir / "policy.json"),
               "--runtime", str(args.config_dir / "runtime.json"),
               "--model", args.model, "--model-env", args.model_env]
        cmd += ["--web-search"] if web_enabled else ["--no-web-search"]
        cmd += ["--web-search-max-searches", str(args.web_search_max_searches)]
        try:
            proc = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace",
                                  env=dict(os.environ, PYTHONIOENCODING="utf-8"), timeout=process_timeout)
            (log_dir / f"{ticker}.log").write_text(
                f"$ {' '.join(cmd)}\n--- stdout ---\n{proc.stdout}\n--- stderr ---\n{proc.stderr}\n",
                encoding="utf-8")
            if proc.returncode == 0 and existing.exists():
                d = json.loads(existing.read_text(encoding="utf-8"))
                return {"ticker": ticker, "status": "COMPLETED", "cached": False,
                        "seconds": round(time.monotonic() - t0, 2), "out_dir": str(out_dir),
                        "predictions": len(d.get("predictions") or []), "error": ""}
            return {"ticker": ticker, "status": "FAILED", "cached": False,
                    "seconds": round(time.monotonic() - t0, 2), "out_dir": str(out_dir),
                    "predictions": 0, "error": (proc.stderr or proc.stdout)[-400:]}
        except subprocess.TimeoutExpired:
            return {"ticker": ticker, "status": "TIMEOUT", "cached": False,
                    "seconds": round(time.monotonic() - t0, 2), "out_dir": str(out_dir),
                    "predictions": 0, "error": f"worker timeout after {process_timeout}s"}
        except Exception as exc:
            return {"ticker": ticker, "status": "FAILED", "cached": False,
                    "seconds": round(time.monotonic() - t0, 2), "out_dir": str(out_dir),
                    "predictions": 0, "error": f"{type(exc).__name__}: {exc}"}

    results: list[dict] = []
    print(f"[daily] as_of={as_of} tickers={len(pool)} workers={args.workers} "
          f"web_search={args.web_search} limit={args.web_search_limit} "
          f"selected={len(web_search_set)} max_searches={args.web_search_max_searches}", flush=True)
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, args.workers)) as ex:
        futs = {ex.submit(run_one, t): t for t in pool}
        for fut in concurrent.futures.as_completed(futs):
            r = fut.result()
            results.append(r)
            print(f"[daily] {r['ticker']} {r['status']} {r['seconds']}s preds={r['predictions']}", flush=True)
    results.sort(key=lambda x: pool.index(x["ticker"]))

    events: list[dict] = []
    suppressed: list[dict] = []
    raw_events = 0
    per_ticker_partial = []
    for r in results:
        p = Path(r["out_dir"]) / "result.json"
        if r["status"] == "COMPLETED" and p.exists():
            d = json.loads(p.read_text(encoding="utf-8"))
            r["web_search_available"] = (d.get("_daily") or {}).get("web_search_available")
            raw = d.get("predictions") or []
            raw_events += len(raw)
            kept = 0
            trusted_sources = _trusted_source_urls(Path(r["out_dir"]), as_of)
            discovery = str(d.get("discovery") or "")
            for pred in raw:
                if not _is_substantive_prediction(pred):
                    suppressed.append({"ticker": r["ticker"], "action_type": pred.get("action_type"),
                                       "case_state": pred.get("case_state"),
                                       "issues": pred.get("issues") or [],
                                       "reason": "no_substantive_action_field"})
                    continue
                if not _has_trusted_daily_source(pred, trusted_sources, as_of, discovery):
                    suppressed.append({"ticker": r["ticker"], "action_type": pred.get("action_type"),
                                       "case_state": pred.get("case_state"),
                                       "issues": pred.get("issues") or [],
                                       "reason": "untrusted_or_generic_source"})
                    continue
                events.append(_event_record(pred, r["ticker"], as_of))
                kept += 1
            per_ticker_partial.append({"ticker": r["ticker"], "status": "COMPLETED",
                                       "web_search_available": r["web_search_available"],
                                       "events": kept, "raw_predictions": len(raw),
                                       "duration_s": r["seconds"], "cached": r.get("cached", False),
                                       "discovery": d.get("discovery"), "error": ""})
        else:
            per_ticker_partial.append({"ticker": r["ticker"], "status": r["status"],
                                       "events": 0, "duration_s": r["seconds"],
                                       "web_search_enabled": r["ticker"] in web_search_set,
                                       "cached": r.get("cached", False), "discovery": None,
                                       "error": r.get("error", "")})
    previous = _previous_snapshot(args.snapshot_dir, as_of)
    model_id = ""
    for r in results:
        p = Path(r["out_dir"]) / "result.json"
        if p.exists():
            try:
                model_id = (json.loads(p.read_text(encoding="utf-8")).get("_daily") or {}).get("model_id") or ""
            except (OSError, ValueError):
                pass
            if model_id:
                break
    model_info = {"model_id": model_id, "web_search": args.web_search, "model_mode": args.model}
    provenance = {
        "schema_version": CA_SCHEMA_VERSION,
        "config_hash": _config_hash(policy, runtime),
        "pipeline_version": "ca-daily-watch-v1",
        "model": model_info,
        "budgets": runtime.get("budgets") or {},
        "web_search": bool(args.web_search),
        "web_search_gate": {
            "enabled": bool(args.web_search),
            "limit": args.web_search_limit,
            "max_tokens_per_run": run_token_budget,
            "per_ticker_token_cap": per_ticker_token_cap,
            "worst_case_tokens": (args.web_search_limit * per_ticker_token_cap
                                  if args.web_search_limit > 0 else None),
            "max_searches_per_ticker": args.web_search_max_searches,
            "rotation": ws_budget.get("rotation", "session_ordinal"),
            "priority_event_tickers": prior_event_tickers,
            "selected_count": len(web_search_set),
            "selected": sorted(web_search_set),
        },
        "required_fields_by_region": {
            region: len(fields) for region, fields in required_fields_by_region().items()
        },
    }
    snapshot = build_snapshot(as_of, pool, per_ticker_partial, events, previous,
                              basket_id=runtime.get("basket_id", "us-daily-watch-v1"),
                              started_at=started_at, selected_count=len(pool),
                              pool_count=len(full_pool),
                              model_info=model_info,
                              suppressed_events=suppressed, raw_events=raw_events,
                              provenance=provenance)
    _summary_counts(snapshot)
    # A backfill must never move the latest pointer backwards. Keep failed
    # and sample runs outside the production snapshot glob.
    if snapshot["status"] != "COMPLETE" and (args.publish or args.snapshot_dir.resolve() == DEFAULT_SNAPSHOT.resolve()):
        _atomic_json(run_dir / "preview.json", snapshot)
        _atomic_json(run_dir / "execution.json", {"as_of": as_of, "results": results})
        print(f"[daily] {snapshot['status']} preview only: {run_dir / 'preview.json'}")
        return 1 if args.publish or snapshot["summary"]["failed"] else 0
    snap_path = args.snapshot_dir / as_of / "summary.json"
    _atomic_json(snap_path, snapshot)
    latest = max(args.snapshot_dir.glob("????-??-??/summary.json"))
    _atomic_json(args.snapshot_dir / "latest.json", json.loads(latest.read_text(encoding="utf-8")))
    _atomic_json(run_dir / "execution.json", {"as_of": as_of, "started_at": started_at,
                                              "finished_at": _now_iso(), "results": results})
    try:
        ledger = write_ledger(args.snapshot_dir)
        print(f"[daily] ledger sessions={ledger['coverage']['session_count']} "
              f"events={ledger['coverage']['event_count']} warnings={len(ledger['warnings'])}", flush=True)
    except Exception as exc:
        print(f"[daily][WARN] ledger build failed: {type(exc).__name__}: {exc}", flush=True)
    print(json.dumps({"as_of": as_of, "status": snapshot["status"], "summary": snapshot["summary"],
                      "snapshot": str(snap_path)}, ensure_ascii=False), flush=True)
    builder_rc = 0
    if not args.no_webapp:
        builder = ROOT / "tools/build_daily_webapp.py"
        if builder.exists():
            builder_rc = subprocess.run([sys.executable, str(builder), "--snapshot-dir", str(args.snapshot_dir)]).returncode
            print(f"[daily] webapp builder exit={builder_rc}", flush=True)
    if builder_rc:
        return builder_rc
    if args.publish:
        pub_env = dict(os.environ, CA_DAILY_PYTHON=sys.executable)
        pub = subprocess.run(["/bin/bash", str(ROOT / "tools/publish_daily_webapp.sh")],
                             cwd=str(ROOT), env=pub_env)
        print(f"[daily] publish exit={pub.returncode}", flush=True)
        if pub.returncode != 0:
            return pub.returncode
    return 0


def main() -> int:
    if len(sys.argv) > 1 and sys.argv[1] == "worker":
        return worker_main(sys.argv[2:])
    return coord_main(sys.argv[1:])


if __name__ == "__main__":
    raise SystemExit(main())
