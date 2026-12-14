#!/usr/bin/env python3
"""Derive first-announcement dates for GT events via SEC EDGAR full-text search.

Benchmark construction helper (not used by extraction). For non-dividend events
whose anchor currently comes from answer-side dates, search the issuer's own
8-K / 425 filings for the action phrase and record the earliest filing date plus
its URL as evidence. Output: data/gt-announcement-overlay.json.
"""
from __future__ import annotations

import datetime as dt
import json
import sys
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import tools.run_other_ca as base  # noqa: E402

OUT = ROOT / "data" / "gt-announcement-overlay.json"

# event -> full-text query (issuer CIK filter applied separately)
QUERIES = {
    "avgo-split-20240715": '"stock split" "Broadcom"',
    "googl-split-20220718": '"stock split" "Alphabet"',
    "amzn-split-20220606": '"stock split" "Amazon.com"',
    "amd-silo-20240809": "Silo AI",
    "ew-autus-20260206": "Autus Valve",
    "amzn-onem-20230222": '"One Medical"',
    "azo-imc-20140927": '"Interamerican"',
    "avgo-merger-vmware-20231122": '"VMware"',
    "msft-merger-activision-20231013": '"Activision Blizzard"',
    "mmm-spinoff-solventum-20240401": '"spin-off" "health care"',
    "jnj-spinoff-kenvue-20230823": '"separation" "consumer health"',
    "wdc-spinoff-sandisk-20250221": "Sandisk",
}


def search(issuer_cik: str, query: str, start: str, end: str) -> list[dict]:
    params = {"q": query, "forms": "8-K,425", "dateRange": "custom", "startdt": start, "enddt": end,
              "from": "0", "size": "100"}
    raw = base.fetch("https://efts.sec.gov/LATEST/search-index?" + urllib.parse.urlencode(params), use_cache=False)
    if not raw:
        return []
    try:
        data = json.loads(raw)
    except ValueError:
        return []
    out = []
    for hit in data.get("hits", {}).get("hits", []):
        src = hit.get("_source", {})
        ciks = [str(c).zfill(10) for c in src.get("ciks", [])]
        _id = hit.get("_id", "")
        adsh, _, filename = _id.partition(":")
        cik = int(ciks[0]) if ciks else int(issuer_cik or 0)
        url = f"https://www.sec.gov/Archives/edgar/data/{cik}/{adsh.replace('-', '')}/{filename}"
        out.append({"date": src.get("file_date"), "form": src.get("form"), "url": url,
                    "ciks": ciks})
    return out


def main() -> None:
    events = [e for e in base.load_events(ROOT / "data/ground-truth.sqlite")
              if e["family"] != "CASH_DIVIDEND"]
    cmap = base.cik_map()
    out = json.loads(OUT.read_text()) if OUT.exists() else {}
    for ev in events:
        eid = ev["id"]
        anchor, key, leaked = base.benchmark_anchor(ev)
        if not leaked or eid not in QUERIES:
            continue
        ticker = ev["security_id"].split(":")[1].upper()
        cik = cmap.get(ticker)
        if not cik or not anchor:
            continue
        day = dt.date.fromisoformat(anchor)
        issuer_cik = f"{cik:010d}"
        if ev["family"] == "STOCK_SPLIT":
            lookback = 500
        elif ev["family"] == "SPIN_OFF":
            lookback = 700
        else:
            lookback = 1100
        start = (day - dt.timedelta(days=lookback)).isoformat()
        end = (day - dt.timedelta(days=1)).isoformat()
        hits = search(issuer_cik, QUERIES[eid], start, end)
        hits.sort(key=lambda h: h["date"] or "9999")
        issuer_hits = [h for h in hits if issuer_cik in h["ciks"]]
        pick = (issuer_hits or hits or [None])[0]
        if pick:
            pick = {"date": pick["date"], "form": pick["form"], "url": pick["url"]}
            pick["issuer_match"] = bool(issuer_hits)
            out[eid] = {"announcement_date": pick["date"], "evidence_url": pick["url"],
                        "form": pick["form"], "query": QUERIES[eid],
                        "issuer_match": pick.get("issuer_match", False),
                        "old_anchor_key": key, "old_anchor": anchor,
                        "candidate_count": len(hits)}
            print(eid, "->", pick["date"], pick["form"], pick["url"], flush=True)
        else:
            print(eid, "-> NO HIT", flush=True)
        OUT.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n")
    print("wrote", OUT, len(out), "entries")


if __name__ == "__main__":
    main()
