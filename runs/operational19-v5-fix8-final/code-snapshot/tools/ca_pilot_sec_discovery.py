#!/usr/bin/env python3
"""Independent SEC-only candidate collection for the three CA pilots.

This script does not import the local research agent or its extractors. It
queries SEC EDGAR full-text search, downloads the official filing/exhibit
text, applies simple structural checks, and writes a candidate manifest for
later human/machine ground-truth verification.
"""
from __future__ import annotations

import html
import json
import re
import time
import urllib.parse
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "ca-pilot-candidates-20261215.json"
UA = "CA-Evidence-Research/0.1 (research@finai.example)"
BASE = "https://efts.sec.gov/LATEST/search-index"


class TextParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        if tag.lower() in ("script", "style"):
            self.skip += 1

    def handle_endtag(self, tag):
        if tag.lower() in ("script", "style") and self.skip:
            self.skip -= 1

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)

    def text(self):
        return re.sub(r"\s+", " ", html.unescape(" ".join(self.parts))).strip()


def fetch(url: str, timeout: int = 40) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Encoding": "identity"})
    last = None
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as response:
                return response.read(8_000_000)
        except Exception as exc:  # SEC/TLS occasionally drops a connection
            last = exc
            time.sleep(1.0 + attempt)
    raise last


def text_from_bytes(raw: bytes) -> str:
    parser = TextParser()
    parser.feed(raw.decode("utf-8", "replace"))
    return parser.text()


def search(query: str, size: int = 100) -> list[dict]:
    params = urllib.parse.urlencode({
        "q": query, "forms": "8-K",
        "dateRange": "custom", "startdt": "2024-01-01", "enddt": "2026-12-15",
        "size": size,
    })
    payload = json.loads(fetch(f"{BASE}?{params}"))
    return payload.get("hits", {}).get("hits", [])


def cik_of(hit: dict) -> str:
    return str((hit.get("_source", {}).get("ciks") or [""])[0]).lstrip("0") or "0"


def filing_url(hit: dict) -> tuple[str, str]:
    source = hit.get("_source", {})
    cik = cik_of(hit)
    accession = source.get("adsh") or ""
    filename = (hit.get("_id") or "").split(":", 1)[-1]
    return (f"https://www.sec.gov/Archives/edgar/data/{cik}/"
            f"{accession.replace('-', '')}/{filename}", source)


def ticker_of(source: dict) -> str:
    names = source.get("display_names") or []
    if not names:
        return ""
    m = re.search(r"\(([A-Z][A-Z0-9.-]{0,11})(?:,|\s*\))", names[0])
    return m.group(1) if m else ""


def ratio(text: str) -> tuple[int, int] | None:
    m = re.search(r"\b(\d+)\s*(?:-|–|:)?\s*(?:for|to)\s*(?:-|–|:)?\s*(\d+)\b", text, re.I)
    return (int(m.group(1)), int(m.group(2))) if m else None


def split_kind(text: str, want: str) -> tuple[str, str] | None:
    low = text.lower()
    if "stock split" not in low and "share split" not in low:
        return None
    if "reverse" in low and want == "forward":
        return None
    if "reverse" not in low and want == "reverse":
        return None
    r = ratio(text)
    if not r:
        return None
    a, b = r
    if want == "forward" and a <= b:
        return None
    if want == "reverse" and a >= b:
        return None
    if not re.search(r"effective|record date|begin trading|split-adjusted|approved|declared", low):
        return None
    return f"{a}-for-{b}", "reverse" if want == "reverse" else "forward"


def buyback_kind(text: str) -> str | None:
    low = text.lower()
    if "tender offer" in low and re.search(r"common stock|common shares|shares of common", low):
        if re.search(r"debt|notes|debentures", low) and not re.search(r"common stock", low):
            return None
        return "tender"
    if re.search(r"repurchase program|buyback program", low) and re.search(
            r"authorized|authorised|board of directors|up to", low):
        return "authorization_or_program"
    if re.search(r"repurchased|repurchase of", low) and re.search(r"shares|common stock", low):
        return "execution"
    return None


def spinoff_kind(text: str) -> str | None:
    low = text.lower()
    if not re.search(r"spin[- ]?off|separation|demerger", low):
        return None
    if not re.search(r"distribution|record date|shareholders of record|stockholders of record", low):
        return None
    if re.search(r"pro forma|pro-forma|adjusted earnings", low) and not re.search(
            r"distribution of|record date|spin-off", low):
        return None
    return "spin_off"


def collect(label: str, query: str, target: int, predicate, want: str | None = None,
            unique_tickers: bool = True):
    hits = search(query, 100)
    found = []
    seen_adsh = set()
    seen_tickers = set()
    for hit in hits:
        source = hit.get("_source", {})
        adsh = source.get("adsh") or ""
        if not adsh or adsh in seen_adsh:
            continue
        seen_adsh.add(adsh)
        ticker = ticker_of(source)
        if not ticker or (unique_tickers and ticker in seen_tickers):
            continue
        url, meta = filing_url(hit)
        try:
            text = text_from_bytes(fetch(url))
        except Exception:
            continue
        kind = predicate(text, want) if want else predicate(text)
        if not kind:
            continue
        seen_tickers.add(ticker)
        found.append({
            "candidate_id": f"{label.lower()}-{len(found) + 1:02d}",
            "action_type": label,
            "subtype": (kind[1] if isinstance(kind, tuple) else kind),
            "ticker": ticker,
            "company": (meta.get("display_names") or [""])[0],
            "cik": meta.get("ciks", [""])[0],
            "sec_filing_date": meta.get("file_date"),
            "announcement_date": meta.get("file_date"),
            "announcement_date_basis": "SEC filing date; verify issuer release before freezing",
            "form": meta.get("form"),
            "accession": adsh,
            "filing_url": url,
            "source_type": "SEC",
            "source_tier": 1,
            "discovery_method": "SEC EDGAR full-text search",
            "discovery_query": query,
        })
        if len(found) >= target:
            break
        time.sleep(0.15)
    return found


def main():
    specs = [
        ("STOCK_SPLIT_REVERSE", '"stock split" -"reverse"', 10, split_kind, "forward"),
        ("STOCK_SPLIT_REVERSE", '"reverse stock split"', 10, split_kind, "reverse"),
        ("BUYBACK_OR_TENDER", '"share repurchase program"', 20, buyback_kind, None),
        ("DEMERGER_OR_SPIN_OFF", '"spin-off"', 10, spinoff_kind, None),
    ]
    all_rows = []
    for label, query, target, predicate, want in specs:
        try:
            rows = collect(label, query, target, predicate, want)
        except Exception as exc:
            print("QUERY_FAILED", label, query, type(exc).__name__, str(exc)[:300], flush=True)
            rows = []
        print(label, query, len(rows), flush=True)
        all_rows.extend(rows)
        OUT.write_text(json.dumps({
            "schema_version": "ca-pilot-candidates-1",
            "collected_at": "2026-12-15",
            "source_policy": "SEC official filings only; no agent outputs",
            "notes": "announcement_date uses SEC filing date provisionally; verify issuer release before freezing",
            "candidates": all_rows,
        }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    OUT.write_text(json.dumps({
        "schema_version": "ca-pilot-candidates-1",
        "collected_at": "2026-12-15",
        "source_policy": "SEC official filings only; no agent outputs",
        "notes": "announcement_date uses SEC filing date provisionally; verify issuer release before freezing",
        "candidates": all_rows,
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("WROTE", OUT, "ROWS", len(all_rows))


if __name__ == "__main__":
    main()
