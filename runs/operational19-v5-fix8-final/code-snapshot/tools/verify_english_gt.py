#!/usr/bin/env python3
"""Verify every English-pilot GT quote is an exact substring of its first-party source document."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.english_market_evidence import fetch_doc, norm_text  # noqa: E402

GT = ROOT / "data/markets/english-pilot-gt.json"
OUT_JSON = ROOT / "data/markets/english-pilot-quote-check.json"
OUT_MD = ROOT / "reports/english-pilot-gt-verification-2026-12-16.md"


def main() -> None:
    events = json.loads(GT.read_text())["events"]
    rows, failures = [], 0
    for ev in events:
        refs = [(ev["evidence_url"], "primary", ev["evidence_quote"])]
        for se in ev.get("supporting_evidence", []):
            refs.append((se["url"], se.get("label", "supporting"), se["quote"]))
        for url, label, quote in refs:
            doc = fetch_doc(url, "check", timeout=60)
            text = norm_text(doc.get("text", ""))
            # normalize curly quotes/dashes/whitespace in both
            nq = norm_text(quote)
            ok = bool(nq) and nq in text
            # tolerate en/em hyphens or double spaces in a few table rows
            if not ok:
                alt = re.sub(r"\s+", " ", nq.replace("–", "-").replace("—", "-"))
                ok = alt in re.sub(r"\s+", " ", text.replace("–", "-").replace("—", "-"))
            rows.append({"event_id": ev["event_id"], "url": url, "label": label, "ok": ok,
                         "fetch_ok": doc.get("ok"), "http_status": doc.get("status"),
                         "quote_len": len(quote), "text_len": len(text),
                         "quote_head": quote[:120]})
            if not ok:
                failures += 1
                print(f"MISS {ev['event_id']} | {label} | {url}\n  quote: {quote[:200]}\n  text: {text[:260]}")
    OUT_JSON.write_text(json.dumps({"events": len(events), "refs": len(rows), "failures": failures, "checks": rows}, ensure_ascii=False, indent=1) + "\n")
    L = ["# English pilot GT quote verification — 2026-12-16", "",
         f"- events: {len(events)} · evidence refs checked: {len(rows)} · exact-substring failures: **{failures}**",
         "- method: fetch each URL with robots-respecting Fetcher (PDFKit fallback), normalize text, check quote as exact substring.", "",
         "| Event | Label | Fetch | Quote match | URL |", "|---|---|---|---|---|"]
    for r in rows:
        L.append(f"| {r['event_id']} | {r['label']} | {r['fetch_ok']} | {'PASS' if r['ok'] else 'FAIL'} | {r['url'][:110]} |")
    OUT_MD.write_text("\n".join(L) + "\n")
    print(f"checked {len(rows)} refs, failures={failures} -> {OUT_MD}")


if __name__ == "__main__":
    main()
