#!/usr/bin/env python3
"""Revalidate the auto-merged IR registry and apply content-verified official leads.

- For every merged registry entry: robots-respecting Fetcher fetch of ir_home -> ok / blocked / unreachable.
- For review/blocked tickers: verify official leads from data/registries/ir_leads.json
  (robots + page identity + Q4 feed probe); accept only content-verified official leads.
- Writes ir_merged.json, ir_review.json, ir_merge_manifest.json (last_verified_at/health),
  ir_health.json and a markdown report.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from d2d.net import Fetcher, Recorder  # noqa: E402
from d2d.model import SourceType  # noqa: E402
from d2d.sources.q4 import Q4Adapter  # noqa: E402

MERGED = ROOT / "data/watchlists/jglo-us-46/ir_merged.json"
MANIFEST = ROOT / "data/registries/ir_merge_manifest.json"
REVIEW = ROOT / "data/registries/ir_review.json"
LEADS = ROOT / "data/registries/ir_leads.json"
HEALTH = ROOT / "data/registries/ir_health.json"
REPORT = ROOT / "reports/ir-revalidation-2026-12-16.md"
WATCHLIST = ROOT / "data/watchlists/jglo-us-46/watchlist.json"
CACHE = ROOT / "data/registries/revalidate_cache/snapshots"


def issuer_names() -> dict:
    w = json.loads(WATCHLIST.read_text())
    return {s["ticker"]: s.get("issuer", "") for s in w.get("securities", [])}


def official_content(text: str, ticker: str, name: str) -> bool:
    low = (text or "").lower()
    compact = re.sub(r"[^a-z0-9]", "", low)
    if ticker.lower() in low or ticker.lower() in compact:
        return True
    tokens = [t for t in re.findall(r"[a-z0-9]+", (name or "").lower()) if len(t) >= 3
              and t not in ("inc", "corp", "corporation", "company", "holdings", "group", "the", "limited", "plc")]
    return any(t in low or t in compact for t in tokens)


def check_url(url: str, ticker: str, name: str, fetcher: Fetcher) -> dict:
    """Fetch an official entry: return status + platform/q4 feed info + identity match."""
    try:
        doc = fetcher.fetch(url, source_type=SourceType.ISSUER, step="ir_revalidation")
    except Exception as exc:
        return {"status": "error", "error": f"{type(exc).__name__}: {exc}"[:160], "checked_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    out = {"status": "ok" if doc.ok else "failed", "http_status": getattr(doc, "http_status", None),
           "error": (getattr(doc, "error", "") or "")[:160],
           "checked_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "bytes": len(doc.text or "")}
    if not doc.ok:
        if "robots" in (out["error"] or "").lower():
            out["status"] = "robots_blocked"
        elif out["http_status"]:
            out["status"] = "http_error"
        else:
            out["status"] = "unreachable"
        return out
    out["identity_match"] = official_content(doc.text, ticker, name)
    # probe Q4 feed on the entry host
    host = urlsplit(url).netloc
    try:
        fetcher_allowed = fetcher
        rels = Q4Adapter(fetcher_allowed).releases(f"https://{host}", 2026)
        if rels:
            out["platform"] = "Q4"
            out["q4_releases_2026"] = len(rels)
            out["q4_sample"] = rels[0].headline[:90]
    except Exception:
        pass
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--refresh", action="store_true", help="ignore cached fetches (fresh robots/cache)")
    ap.add_argument("--only", default="")
    args = ap.parse_args()
    merged = json.loads(MERGED.read_text())
    manifest = json.loads(MANIFEST.read_text())
    review = json.loads(REVIEW.read_text())
    leads = json.loads(LEADS.read_text()) if LEADS.exists() else {}
    names = issuer_names()
    tickers = [t.strip() for t in args.only.split(",")] if args.only else list(merged)
    cache_dir = CACHE
    if args.refresh:
        import shutil
        shutil.rmtree(cache_dir.parent, ignore_errors=True)
    health = json.loads(HEALTH.read_text()) if HEALTH.exists() else {}
    resolved, still_review, lead_results = [], [], {}
    rec = Recorder("ir-revalidate")

    def fetcher_for(url: str) -> Fetcher:
        host = urlsplit(url).netloc
        return Fetcher(cache_dir, rec, allowed_hosts={host}, timeout=10, content_parse=True, network_retries=1)

    for t in tickers:
        entry = merged.get(t) or {}
        home = entry.get("ir_home") or ""
        name = names.get(t, t)
        if not home:
            continue
        h = check_url(home, t, name, fetcher_for(home))
        h["ir_home"] = home
        h["source"] = "registry"
        # Try official lead if the current entry failed or this ticker is under review.
        lead = leads.get(t)
        lead_info = None
        if lead:
            lurl = lead["url"]
            lh = check_url(lurl, t, name, fetcher_for(lurl))
            lh["lead_source"] = lead.get("source", "")
            lead_info = lh
            if lh.get("status") == "ok" and lh.get("identity_match"):
                # Accept official lead when current home failed OR lead is a working Q4 IR/newsroom entry.
                current_platform = (manifest.get(t) or {}).get("auto_platform") or ""
                current_ok = h.get("status") == "ok" and h.get("identity_match")
                better_q4 = lh.get("platform") == "Q4" and (not current_ok or lh.get("q4_releases_2026", 0) > 0)
                if not current_ok or better_q4:
                    merged[t] = {**entry, "ir_home": lurl}
                    m = manifest.setdefault(t, {})
                    m.update({"source": "lead_verified", "ir_home": lurl, "auto_ir_home": lurl,
                              "auto_status": "lead_verified", "auto_platform": lh.get("platform", m.get("auto_platform", "")),
                              "lead_source": lead.get("source", ""), "lead_url": lurl,
                              "lead_checked_at": lh["checked_at"], "lead_identity_match": lh["identity_match"],
                              "lead_q4_releases_2026": lh.get("q4_releases_2026", 0)})
                    h.update({"ir_home": lurl, "source": "lead_verified", "lead": lead.get("source", "")})
                    resolved.append(t)
            lead_results[t] = lh
        h["lead"] = lead_info
        health[t] = h
        m = manifest.setdefault(t, {})
        m["last_verified_at"] = h["checked_at"]
        m["last_health"] = h["status"] + (":lead_verified" if t in resolved else "")
        m["last_health_target"] = h["ir_home"]
        if t not in resolved and any(r["ticker"] == t for r in review):
            still_review.append(next(r for r in review if r["ticker"] == t))
        # A lead-verified Q4 entry no longer needs review.
        if t in resolved:
            still_review = [r for r in still_review if r["ticker"] != t]
        print(f"{t:5} current={h['status']:14} home={home[:52]:52} lead={lead_info['status'] if lead_info else '-':14} resolved={t in resolved}", flush=True)
    # review list: keep only not-resolved review items
    new_review = [r for r in review if r["ticker"] not in resolved]
    MERGED.write_text(json.dumps(merged, ensure_ascii=False, indent=2) + "\n")
    MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=1) + "\n")
    REVIEW.write_text(json.dumps(new_review, ensure_ascii=False, indent=1) + "\n")
    HEALTH.write_text(json.dumps(health, ensure_ascii=False, indent=1) + "\n")
    counts = {}
    for t, h in health.items():
        counts[h["status"]] = counts.get(h["status"], 0) + 1
    # report
    lines = ["# IR registry revalidation & lead verification — 2026-12-16", "",
             f"- entries checked: {len(health)} · status: {counts}",
             f"- leads verified & resolved: {', '.join(resolved) or '—'}",
             f"- remaining review items: {', '.join(r['ticker'] for r in new_review) or '—'}", "",
             "## Lead verification", "", "| Ticker | Lead URL | Result | Identity | Q4 releases |", "|---|---|---|---|---|"]
    for t, lh in lead_results.items():
        lines.append(f"| {t} | {leads[t]['url']} | {lh.get('status')}{('/' + str(lh.get('http_status')) if lh.get('http_status') else '')} | {lh.get('identity_match', '—')} | {lh.get('q4_releases_2026', '—')} |")
    lines += ["", "## Health by ticker", "", "| Ticker | ir_home | status | http | platform | checked_at |", "|---|---|---|---|---|---|"]
    for t in sorted(health):
        h = health[t]
        lines.append(f"| {t} | {h.get('ir_home','')[:64]} | {h['status']}{(' (resolved via lead)' if t in resolved else '')} | {h.get('http_status','—')} | {h.get('platform', (manifest.get(t) or {}).get('auto_platform','')) or '—'} | {h['checked_at']} |")
    lines += ["", "## Remaining review", ""]
    for r in new_review:
        t = r["ticker"]; h = health.get(t, {}); lh = lead_results.get(t, {})
        lines.append(f"- **{t}** ({r.get('issue')}): current={h.get('status')} `{h.get('ir_home','')}`; lead={lh.get('status')} `{leads.get(t,{}).get('url','')}` — {h.get('error') or lh.get('error') or ''}")
    lines += ["", "## Cadence", "Run weekly (or before a daily-watch batch): `python3 tools/revalidate_ir_registry.py --refresh`; update leads in `data/registries/ir_leads.json` only from official issuer pages (search results are navigation leads, verified by robots+content+Q4 feed)."]
    REPORT.write_text("\n".join(lines) + "\n")
    print(f"checked={len(health)} status={counts} resolved={resolved} review_remaining={[r['ticker'] for r in new_review]}")


if __name__ == "__main__":
    main()
