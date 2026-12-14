#!/usr/bin/env python3
"""Derive first-announcement dates for GT events that only carry answer-side dates.

Benchmark construction helper (not used by extraction): for each non-dividend
event whose anchor currently comes from completion/effective dates, scan the
issuer's SEC filings in a wide window and record the earliest filing that
mentions the action. Output: data/gt-announcement-overlay.json with the filing
URL as evidence. Review before adopting as task anchors.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import tools.run_other_ca as base  # noqa: E402

OUT = ROOT / "data" / "gt-announcement-overlay.json"


def hints_for(ev: dict) -> tuple[list[str], str]:
    family = ev["family"]
    terms = ev["terms"]
    if family == "STOCK_SPLIT":
        ratio = terms.get("new_per_old") or {}
        new, old = ratio.get("new"), ratio.get("old")
        pats = ["stock split", "share split"]
        if new and old:
            pats.append(f"{new}-for-{old}")
        return pats, ""
    if family == "SPIN_OFF":
        names = [terms.get("child_ticker", ""), terms.get("parent_ticker", "")]
        pats = ["spin-off", "spinoff", "separation", "exchange offer"]
        return pats, "|".join(n for n in names if n)
    # MERGER / OTHER
    names = [terms.get("target", ""), terms.get("target_ticker", "")]
    # strip parenthetical alias and legal suffixes for robust keyword search
    cleaned = []
    for n in names:
        if not n:
            continue
        n = re.sub(r"\(.*?\)", " ", n)
        n = re.sub(r"\b(Inc|Corp|Corporation|Co|Company|Ltd|Limited|LLC|plc|Oy|Holdings)\b\.?", " ", n)
        n = re.sub(r"\s+", " ", n).strip()
        if n:
            cleaned.append(n)
    pats = ["acqui", "merger", "tender offer", "transaction"]
    return pats, "|".join(cleaned)


def main() -> None:
    events = [e for e in base.load_events(ROOT / "data/ground-truth.sqlite")
              if e["family"] != "CASH_DIVIDEND"]
    cmap = base.cik_map()
    out = json.loads(OUT.read_text()) if OUT.exists() else {}
    for ev in events:
        anchor, key, leaked = base.benchmark_anchor(ev)
        if not leaked:
            continue
        ticker = ev["security_id"].split(":")[1]
        cik = cmap.get(ticker.upper())
        if not cik or not anchor:
            continue
        day = dt.date.fromisoformat(anchor)
        pats, entity = hints_for(ev)
        rx = re.compile("|".join(re.escape(p) for p in pats), re.I)
        entity_rx = re.compile(entity, re.I) if entity else None
        docs = base.documents_for(cik, day - dt.timedelta(days=900), day + dt.timedelta(days=5),
                                  anchor=day, max_filings=16, max_docs=8)
        hits = []
        for doc in docs:
            text = doc["text"]
            if not rx.search(text):
                continue
            if entity_rx is not None and not entity_rx.search(text):
                continue
            hits.append(doc)
        hits.sort(key=lambda d: d["filed"])
        # prefer 8-K / 425 / press-release style filings over periodic reports
        preferred = [d for d in hits if d["form"] in ("8-K", "425", "8-K/A")]
        pick = (preferred or hits or [None])[0]
        if pick:
            out[ev["id"]] = {"announcement_date": pick["filed"], "evidence_url": pick["url"],
                             "form": pick["form"], "candidate_count": len(hits),
                             "old_anchor_key": key, "old_anchor": anchor}
            print(ev["id"], "->", pick["filed"], pick["form"], pick["url"], flush=True)
        else:
            print(ev["id"], "-> NO HIT", flush=True)
        OUT.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n")
    print("wrote", OUT, len(out), "entries")


if __name__ == "__main__":
    main()
