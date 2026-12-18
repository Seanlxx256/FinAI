#!/usr/bin/env python3
"""Merge audited auto-discovered IR entries with the manual registry.

Priority: verified auto entry > auto entry matching manual root > manual fallback.
Every mismatch/failure lands in the review queue; nothing is silently replaced.
"""
from __future__ import annotations
import argparse, json
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]


def root(url: str) -> str:
    try:
        return ".".join(urlsplit(url).netloc.lower().split(".")[-2:])
    except Exception:
        return ""


def rank(entry: dict, manual_home: str) -> tuple:
    st = {"verified": 3, "partial": 2, "failed": 1}.get(entry.get("status"), 0)
    return (st, 1 if entry.get("ir_home") else 0, 1 if entry.get("platform") == "Q4" else 0,
            1 if root(entry.get("ir_home", "")) == root(manual_home) else 0)


def merge(auto: dict, manual: dict, extras: list[dict] | None = None):
    best = dict(auto)
    for group in extras or []:
        for ticker, entry in group.items():
            if ticker in manual and rank(entry, manual[ticker].get("ir_home", "")) > rank(best.get(ticker, {}), manual[ticker].get("ir_home", "")):
                best[ticker] = entry
    merged, review, manifest = {}, [], {}
    for ticker, m in manual.items():
        a = best.get(ticker, {})
        mh, ah = m.get("ir_home", ""), a.get("ir_home", "")
        entry = {k: v for k, v in m.items() if k != "ir_home"}
        if a.get("status") == "failed" or not ah:
            entry = {"ir_home": mh, **entry}
            source = "manual_fallback"
            reason = "robots_or_network_blocked" if (a.get("robots_blocked") or a.get("errors")) else "auto_failed"
            review.append({"ticker": ticker, "issue": "auto_failed", "reason": reason, "auto": ah, "manual": mh,
                           "robots_blocked": len(a.get("robots_blocked") or [])})
        elif root(ah) == root(mh):
            apath = urlsplit(ah).path.strip("/")
            mpath = urlsplit(mh).path.strip("/")
            q4_ok = a.get("platform") == "Q4" and bool((a.get("q4_feed") or {}).get("count"))
            strong_path = bool(apath) or q4_ok or ah.rstrip("/") == mh.rstrip("/")
            if strong_path:
                entry = {"ir_home": ah, **entry}
                source = "auto_verified"
            else:
                # Same registered domain but auto only found the corporate root
                # (e.g. www.abbvie.com) while manual carries the actual IR path
                # (news.abbvie.com/index.php). Keep the deeper IR entry.
                entry = {"ir_home": mh, **entry}
                source = "auto_root_match_manual_path"
        elif a.get("status") == "verified":
            # A verified auto guess may still be a non-IR site (e.g. a locations
            # subdomain). Keep the manual IR entry and flag it for review until
            # the auto entry is confirmed to be the issuer's IR/newsroom home.
            entry = {"ir_home": mh, **entry}
            source = "auto_conflict_manual_kept"
            review.append({"ticker": ticker, "issue": "root_mismatch", "reason": "independent_ir_domain",
                           "auto": ah, "manual": mh})
        else:
            entry = {"ir_home": mh, **entry}
            source = "manual_fallback"
            review.append({"ticker": ticker, "issue": "auto_partial_mismatch", "reason": "host_only_or_ir_subpath", "auto": ah, "manual": mh})
        merged[ticker] = entry
        manifest[ticker] = {"source": source, "ir_home": entry["ir_home"], "auto_ir_home": ah,
                            "auto_status": a.get("status", ""), "auto_platform": a.get("platform", ""),
                            "auto_derived_from": a.get("derived_from", []),
                            "checked_at": a.get("checked_at", "")}
    return best, merged, review, manifest


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--auto", default=str(ROOT / "data/registries/issuer_sources.json"))
    ap.add_argument("--manual", default=str(ROOT / "data/watchlists/jglo-us-46/ir.json"))
    ap.add_argument("--extra", action="append", default=[])
    ap.add_argument("--out-best", default=str(ROOT / "data/registries/ir_auto_best.json"))
    ap.add_argument("--out-merged", default=str(ROOT / "data/watchlists/jglo-us-46/ir_merged.json"))
    ap.add_argument("--out-review", default=str(ROOT / "data/registries/ir_review.json"))
    ap.add_argument("--out-manifest", default=str(ROOT / "data/registries/ir_merge_manifest.json"))
    a = ap.parse_args()
    auto = json.loads(Path(a.auto).read_text())
    manual = json.loads(Path(a.manual).read_text())
    extras = [json.loads(Path(p).read_text()) for p in a.extra if Path(p).exists()]
    best, merged, review, manifest = merge(auto, manual, extras)
    Path(a.out_best).write_text(json.dumps(best, indent=2, ensure_ascii=False) + "\n")
    Path(a.out_merged).write_text(json.dumps(merged, indent=2, ensure_ascii=False) + "\n")
    Path(a.out_review).write_text(json.dumps(review, indent=2, ensure_ascii=False) + "\n")
    Path(a.out_manifest).write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n")
    match = sum(1 for t in manual if root(best.get(t, {}).get("ir_home", "")) == root(manual[t].get("ir_home", "")))
    verified = sum(1 for t in manual if best.get(t, {}).get("status") == "verified")
    print(f"auto verified={verified}/{len(manual)} | root-match manual={match}/{len(manual)} | review={len(review)}")
    print("review:", [(r["ticker"], r["issue"]) for r in review])


if __name__ == "__main__":
    main()
