#!/usr/bin/env python3
"""Build the frozen GT-free policy for the 218-ticker US daily watch v1.

Issuer identity/origins come from the security master and the pinned JGLO
watchlist; event fields are never read.  The universe is the frozen
`us-daily-watch-v1` pool.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from d2d.security_master import defaults, historical_identities, merged_ir_origins  # noqa: E402

DEFAULT_UNIVERSE = ROOT / "data/watchlists/us-daily-watch-v1/universe.txt"
DEFAULT_OUT = ROOT / "config/ca-daily-us-218-v1/policy.json"
DEFAULT_RUNTIME = ROOT / "config/ca-daily-us-218-v1/runtime.json"
PREDICTIONS = ROOT / "reports/ca-live-baseline-snapshot-20261225/predictions.jsonl"
ISSUERS = ROOT / "data/issuers.json"


def _host(url: str) -> str:
    try:
        return urlsplit(url).hostname or ""
    except ValueError:
        return ""


def _prediction_names() -> dict[str, str]:
    out: dict[str, str] = {}
    if not PREDICTIONS.exists():
        return out
    for line in PREDICTIONS.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            item = json.loads(line)
        except ValueError:
            continue
        ticker = str((item.get("input") or {}).get("ticker") or "").upper()
        for p in item.get("predictions") or []:
            ident = (p.get("fields") or {}).get("issuer_identity")
            if ticker and isinstance(ident, dict) and ident.get("name"):
                out.setdefault(ticker, str(ident["name"]))
    return out


def build(universe: Path, runtime: bool = True) -> dict:
    tickers = sorted({t.strip().upper() for t in universe.read_text().split() if t.strip()})
    ciks, _ = defaults()
    ciks = {**historical_identities(), **{str(k).upper(): v for k, v in ciks.items()}}
    homes = merged_ir_origins()
    names = _prediction_names()
    try:
        names.update({str(k).upper(): v.get("name", "") for k, v in json.loads(ISSUERS.read_text()).items()
                      if isinstance(v, dict) and v.get("name")})
        for k, v in json.loads(ISSUERS.read_text()).items():
            if isinstance(v, dict) and v.get("ir_home") and str(k).upper() not in homes:
                homes[str(k).upper()] = {"ir_home": v["ir_home"]}
    except (OSError, ValueError):
        pass
    issuers = {}
    missing_cik = []
    for t in tickers:
        hosts = set()
        for key in ("ir_home", "official_archives"):
            v = (homes.get(t) or {}).get(key)
            if isinstance(v, str):
                hosts.add(_host(v))
            elif isinstance(v, list):
                hosts.update(_host(u) for u in v if isinstance(u, str))
        hosts.discard("")
        cik = ciks.get(t)
        if not cik:
            missing_cik.append(t)
        issuers[t] = {
            "name": names.get(t) or t,
            "cik": f"{int(cik):010d}" if cik else "",
            "market": "US",
            "currency": "USD",
            "approved_hosts": sorted(hosts),
            # Keep 12(k) suspension / delisting monitoring on for every name,
            # matching the full 209-baseline runner settings.
            "operational_monitoring": True,
        }
    policy = {
        "version": "us-daily-watch-v1",
        "required_sources": ["sec", "issuer_official"],
        "source_scope": "US daily watch: original SEC and automatically verified issuer discovery/research, plus approved exchange/OCC notices. No GT, answer URLs or future disclosure dates.",
        "daily": {
            "overlap_days": 1,
            "followup_interval_days": 1,
            "exchange_notices": True,
        },
        "allowed_sources": ["exchange_official"],
        "exchange_hosts": ["www.miaxglobal.com"],
        "issuers": issuers,
    }
    if runtime:
        rt = {
            "id": "ca-daily-us-218-v1",
            "basket_id": "us-daily-watch-v1",
            "timezone": "America/New_York",
            "schedule_timezone": "Asia/Shanghai",
            "schedule": "Tue-Sat 09:30 Asia/Shanghai (after US close)",
            "primary_view": "new announcements observed in the US session",
            "secondary_view": "ex/record/payment/effective dates today or upcoming",
            "as_of": "last completed US session at cutoff",
            "initial_lookback_days": 1,
            "workers": 4,
            "model_mode": "required",
            "model_env": ".env.ca-evidence",
            "web_search_default": True,
            "web_search_budget": {
                "max_tickers_per_run": 24,
                "max_tokens_per_run": 1440000,
                "max_searches_per_ticker": 3,
                "rotation": "session_ordinal",
            },
            "budgets": {
                "max_model_calls": 8,
                "max_model_tokens": 60000,
                "max_research_actions": 4,
                "max_research_plans": 2,
                "max_research_seconds": 30,
                "max_requests": 80,
            },
            "notes": [
                "GT-free inputs only: ticker + as_of date; no announcement date, family, answer URL or GT fields.",
                "Daily primary rows require at least one substantive action-specific field; low-evidence predictions are retained in suppressed_events for audit, not shown as primary events.",
                "Exchange-notice recovery is on; web-search fallback is ON by default for empty captures. Web search is budgeted per run: default max 24 tickers (prior-event priority + session-ordinal rotation), max 3 queries/ticker, within the per-ticker 60k-token cap. Use --web-search-limit 0 for unlimited; --no-web-search to disable.",
                "US regular exchange holidays are excluded by the US session calendar.",
            ],
        }
        out_runtime = DEFAULT_RUNTIME
        out_runtime.parent.mkdir(parents=True, exist_ok=True)
        out_runtime.write_text(json.dumps(rt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    meta = {"count": len(tickers), "missing_cik": sorted(missing_cik),
            "with_approved_hosts": sum(1 for x in issuers.values() if x["approved_hosts"])}
    return {"policy": policy, "meta": meta}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--universe", type=Path, default=DEFAULT_UNIVERSE)
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--no-runtime", action="store_true")
    args = ap.parse_args()
    built = build(args.universe, runtime=not args.no_runtime)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(built["policy"], ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(built["meta"], ensure_ascii=False))


if __name__ == "__main__":
    main()
