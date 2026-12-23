#!/usr/bin/env python3
"""Probe official market/regulator sources listed in data/markets/markets.json.

Robots-respecting (d2d.net.Fetcher) GET probe only; no bypass, no JS rendering.
Writes data/markets/source-health.json and a markdown table report.
This is a foundation feasibility inventory, not a GT extraction run.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from d2d.net import Fetcher, Recorder  # noqa: E402
from d2d.model import SourceType  # noqa: E402

REGISTRY = ROOT / "data/markets/markets.json"
OUT_JSON = ROOT / "data/markets/source-health.json"
OUT_MD = ROOT / "reports/market-source-health-2026-12-16.md"
CACHE = Path("/tmp/market_probe_cache")


def probe(url: str, timeout: int = 10) -> dict:
    host = urlsplit(url).netloc
    if not host:
        return {"status": "skipped", "error": "no host"}
    rec = Recorder("market-probe")
    f = Fetcher(CACHE / "snapshots", rec, allowed_hosts={host}, timeout=timeout, content_parse=True, network_retries=1)
    t0 = time.monotonic()
    try:
        doc = f.fetch(url, source_type=SourceType.ISSUER, step="market_source_probe")
    except Exception as exc:
        return {"status": "error", "error": f"{type(exc).__name__}: {exc}"[:160],
                "checked_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    out = {"status": "ok" if doc.ok else "failed", "http_status": getattr(doc, "http_status", None),
           "error": (getattr(doc, "error", "") or "")[:160],
           "bytes": len(doc.text or ""),
           "latency_s": round(time.monotonic() - t0, 2),
           "checked_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    if not doc.ok:
        err = (out["error"] or "").lower()
        if "robots" in err:
            out["status"] = "robots_blocked"
        elif out["http_status"]:
            out["status"] = "http_error"
        else:
            out["status"] = "unreachable"
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="", help="comma-separated market ids")
    ap.add_argument("--timeout", type=int, default=10)
    args = ap.parse_args()
    reg = json.loads(REGISTRY.read_text())
    only = {x.strip().upper() for x in args.only.split(",") if x.strip()}
    results = []
    for m in reg["markets"]:
        if only and m["market_id"] not in only:
            continue
        for s in m["sources"]:
            base = {"market_id": m["market_id"], "country": m["country"], "source": s["name"], "url": s["url"],
                    "tier": s["tier"], "role": s["role"]}
            if s.get("probe") == "pilot_verified":
                base.update({"status": "pilot_verified", "error": "", "checked_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                             "note": s.get("probe_note", "")})
            else:
                base.update(probe(s["url"], timeout=args.timeout))
            results.append(base)
            print(f"{m['market_id']:2} {s['tier']:18} {base['status']:14} {s['name'][:38]:38} {s['url'][:60]}", flush=True)
    by_market = {}
    for r in results:
        slot = by_market.setdefault(r["market_id"], {"market_id": r["market_id"], "country": r["country"], "sources": []})
        slot["sources"].append(r)
    for v in by_market.values():
        sts = [x["status"] for x in v["sources"] if x["tier"].startswith("T1")]
        v["t1_status_counts"] = dict(Counter(sts))
        v["t1_reachable"] = any(s == "ok" for s in sts)
    payload = {"generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
               "probe_policy": "robots-respecting GET via d2d.net.Fetcher; no WAF/JS bypass; status ok/http_error/robots_blocked/unreachable; pilot sources marked pilot_verified",
               "total": len(results), "status_counts": dict(Counter(r["status"] for r in results)),
               "t1_status_counts": dict(Counter(r["status"] for r in results if r["tier"].startswith("T1"))),
               "markets_t1_reachable": sorted(k for k, v in by_market.items() if v["t1_reachable"]),
               "markets_no_t1_reachable": sorted(k for k, v in by_market.items() if not v["t1_reachable"]),
               "results": results, "by_market": by_market}
    OUT_JSON.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n")
    # markdown
    L = ["# Market source probe (foundation) — 2026-12-16", "",
         f"- probes: {payload['total']} · status: {payload['status_counts']}",
         f"- T1 status: {payload['t1_status_counts']}",
         f"- markets with ≥1 reachable T1: {len(payload['markets_t1_reachable'])}/25; without: {payload['markets_no_t1_reachable']}",
         "- policy: robots-respecting GET only; no bypass/JS rendering; `pilot_verified` = existing Canada/US pilot artifacts or T2 GraphQL POST validated earlier.", "",
         "| Market | Country | Wave | T1 reachable | T1 sources | All sources |", "|---|---|---|---|---|---|"]
    for m in reg["markets"]:
        v = by_market.get(m["market_id"])
        if not v:
            continue
        t1 = [s for s in v["sources"] if s["tier"].startswith("T1")]
        t1s = "; ".join(f"{s['source']}: {s['status']}" + (f" ({s['http_status']})" if s.get("http_status") else "") for s in t1)
        alls = "; ".join(f"{s['source']}: {s['status']}" for s in v["sources"] if not s["tier"].startswith("T1"))
        L.append(f"| {m['market_id']} | {m['country']} | {m['wave']} | {'✅' if v['t1_reachable'] else '❌'} | {t1s[:220]} | {alls[:160]} |")
    L += ["", "## Next actions", "- For markets with reachable T1 portals: build per-market filing-list adapter (HTML/JSON/PDF) and test 3 seed issuers.",
          "- For robots_blocked/unreachable portals: look for official alternative (issuer IR/Q4, regulator alternative host, exchange API) within robots policy; otherwise mark blocked in market plan.",
          "- T2 exchange quote/amount cross-check: only TMX (Canada) validated; other markets need exchange/licensed data or T1/T3-only extraction."]
    OUT_MD.write_text("\n".join(L) + "\n")
    print(f"\nprobes={len(results)} status={payload['status_counts']} T1={payload['t1_status_counts']} reachable={len(payload['markets_t1_reachable'])}/25")


if __name__ == "__main__":
    main()
