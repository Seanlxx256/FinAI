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
    merged, review = {}, []
    for ticker, m in manual.items():
        a = best.get(ticker, {})
        mh, ah = m.get("ir_home", ""), a.get("ir_home", "")
        if a.get("status") == "failed" or not ah:
            merged[ticker] = {"ir_home": mh, "source": "manual_fallback"}
            review.append({"ticker": ticker, "issue": "auto_failed", "auto": ah, "manual": mh,
                           "robots_blocked": len(a.get("robots_blocked") or [])})
        elif root(ah) == root(mh):
            merged[ticker] = {"ir_home": ah, "source": "auto_verified", "platform": a.get("platform", "")}
        elif a.get("status") == "verified":
            merged[ticker] = {"ir_home": ah, "source": "auto_conflict", "platform": a.get("platform", "")}
            review.append({"ticker": ticker, "issue": "root_mismatch", "auto": ah, "manual": mh})
        else:
            merged[ticker] = {"ir_home": mh, "source": "manual_fallback", "platform": a.get("platform", "")}
            review.append({"ticker": ticker, "issue": "auto_partial_mismatch", "auto": ah, "manual": mh})
    return best, merged, review


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--auto", default=str(ROOT / "data/registries/issuer_sources.json"))
    ap.add_argument("--manual", default=str(ROOT / "data/watchlists/jglo-us-46/ir.json"))
    ap.add_argument("--extra", action="append", default=[])
    ap.add_argument("--out-best", default=str(ROOT / "data/registries/ir_auto_best.json"))
    ap.add_argument("--out-merged", default=str(ROOT / "data/watchlists/jglo-us-46/ir_merged.json"))
    ap.add_argument("--out-review", default=str(ROOT / "data/registries/ir_review.json"))
    a = ap.parse_args()
    auto = json.loads(Path(a.auto).read_text())
    manual = json.loads(Path(a.manual).read_text())
    extras = [json.loads(Path(p).read_text()) for p in a.extra if Path(p).exists()]
    best, merged, review = merge(auto, manual, extras)
    Path(a.out_best).write_text(json.dumps(best, indent=2, ensure_ascii=False) + "\n")
    Path(a.out_merged).write_text(json.dumps({t: {"ir_home": v["ir_home"]} for t, v in merged.items()}, indent=2, ensure_ascii=False) + "\n")
    Path(a.out_review).write_text(json.dumps(review, indent=2, ensure_ascii=False) + "\n")
    match = sum(1 for t in manual if root(best.get(t, {}).get("ir_home", "")) == root(manual[t].get("ir_home", "")))
    verified = sum(1 for t in manual if best.get(t, {}).get("status") == "verified")
    print(f"auto verified={verified}/{len(manual)} | root-match manual={match}/{len(manual)} | review={len(review)}")
    print("review:", [(r["ticker"], r["issue"]) for r in review])


if __name__ == "__main__":
    main()
