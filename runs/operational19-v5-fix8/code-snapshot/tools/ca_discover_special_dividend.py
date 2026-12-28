#!/usr/bin/env python3
"""Independent SEC discovery + ground-truth v0 for SPECIAL_CASH_DIVIDEND."""
from __future__ import annotations

import hashlib
import html
import json
import re
import time
import urllib.parse
import urllib.request
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT_C = ROOT / "data/ca-special-dividend-candidates-20261215.json"
OUT_G = ROOT / "data/ca-special-dividend-groundtruth-20261215.json"
UA = "CA-Evidence-Research/0.1 (research@finai.example)"
BASE = "https://efts.sec.gov/LATEST/search-index"
MONTHS = ("January|February|March|April|May|June|July|August|September|October|November|December")
DATE_RX = re.compile(rf"\b({MONTHS})\s+(\d{{1,2}}),\s+(\d{{4}})", re.I)


class TextParser(HTMLParser):
    def __init__(self):
        super().__init__(); self.parts=[]; self.skip=0
    def handle_starttag(self, tag, attrs):
        if tag.lower() in ("script", "style"): self.skip += 1
    def handle_endtag(self, tag):
        if tag.lower() in ("script", "style") and self.skip: self.skip -= 1
    def handle_data(self, data):
        if not self.skip: self.parts.append(data)


def fetch(url: str, timeout=45) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Encoding": "identity"})
    last = None
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read(10_000_000)
        except Exception as e:
            last = e; time.sleep(1 + attempt)
    raise last


def text_of(raw: bytes) -> str:
    p = TextParser(); p.feed(raw.decode("utf-8", "replace"))
    return re.sub(r"\s+", " ", html.unescape(" ".join(p.parts))).strip()


def search(query: str, size=100, offset=0):
    params = urllib.parse.urlencode({"q": query, "forms": "8-K",
        "dateRange": "custom", "startdt": "2024-01-01", "enddt": "2026-12-15",
        "size": size, "from": offset})
    return json.loads(fetch(f"{BASE}?{params}")).get("hits", {}).get("hits", [])


def url_of(hit):
    src = hit.get("_source", {})
    cik = str((src.get("ciks") or [""])[0]).lstrip("0") or "0"
    adsh = src.get("adsh") or ""
    fn = (hit.get("_id") or "").split(":", 1)[-1]
    return f"https://www.sec.gov/Archives/edgar/data/{cik}/{adsh.replace('-', '')}/{fn}", src


def ticker_of(src):
    names = src.get("display_names") or []
    if not names: return ""
    m = re.search(r"\(([A-Z][A-Z0-9.-]{0,11})(?:,|\s*\))", names[0])
    return m.group(1) if m else ""


def dp(value):
    try: return datetime.strptime(value, "%B %d, %Y").date().isoformat()
    except ValueError: return None


def nearby(text, pattern, limit=260):
    m = re.search(pattern, text, re.I)
    if not m: return None, None
    seg = text[max(0, m.start() - 80):m.end() + limit]
    d = DATE_RX.search(seg)
    return (dp(f"{d.group(1)} {d.group(2)}, {d.group(3)}"), d.group(0)) if d else (None, None)


def main():
    queries = ['"special cash dividend"', '"special dividend"', '"special dividend per share"']
    hits = []
    for q in queries:
        for offset in (0, 100):
            got = search(q, 100, offset)
            print("QUERY", q, offset, len(got), flush=True)
            hits.extend(got)
            time.sleep(0.2)
    print("hits", len(hits), flush=True)
    rows, refs, seen = [], [], set()
    for hit in hits:
        src = hit.get("_source", {})
        ticker = ticker_of(src)
        if not ticker or ticker in seen:
            continue
        if (src.get("form") or "") != "8-K":
            continue
        url, meta = url_of(hit)
        try:
            raw = fetch(url)
            sha = hashlib.sha256(raw).hexdigest()
            text = text_of(raw)
        except Exception:
            continue
        low = text.lower()
        if "special cash dividend" not in low and "special dividend" not in low:
            continue
        if not re.search(r"(?:declar|approv|announc|today\s+announced)", low):
            continue
        amount_m = re.search(
            r"(?:special\s+(?:cash\s+)?dividend)[^.]{0,180}?"
            r"\$\s*([0-9][0-9,]*(?:\.[0-9]+)?)\s*per\s+share", text, re.I)
        if not amount_m:
            amount_m = re.search(
                r"\$\s*([0-9][0-9,]*(?:\.[0-9]+)?)\s*per\s+share[^.]{0,120}?"
                r"special\s+(?:cash\s+)?dividend", text, re.I)
        if not amount_m:
            continue
        record, record_quote = nearby(text, r"record date")
        payment, pay_quote = nearby(text, r"payable|payment date")
        ex, ex_quote = nearby(text, r"ex-dividend|ex-dividend date|ex date")
        if not record or not payment:
            continue
        amount = amount_m.group(1).replace(",", "")
        seen.add(ticker)
        cid = f"special-cash-{len(rows)+1:02d}"
        candidate = {
            "candidate_id": cid, "action_type": "SPECIAL_CASH_DIVIDEND",
            "subtype": "special", "ticker": ticker,
            "company": (meta.get("display_names") or [""])[0],
            "cik": meta.get("ciks", [""])[0],
            "announcement_date": meta.get("file_date"),
            "sec_filing_date": meta.get("file_date"),
            "issuer_release_date": None,
            "date_relation": "UNKNOWN",
            "form": "8-K", "accession": meta.get("adsh"),
            "filing_url": url, "source_type": "SEC", "source_tier": 1,
            "discovery_method": "SEC EDGAR full-text search",
            "discovery_query": '"special cash dividend"',
        }
        rows.append(candidate)
        fields = {
            "amount_per_share": amount, "currency": "USD" if "$" in text else None,
            "is_special": True, "share_class": "COMMON" if "common stock" in low else None,
            "record_date": record, "payment_date": payment,
            "status": "announced",
        }
        if ex:
            fields["ex_date"] = ex
        ev = [{"field": "amount_per_share", "value": amount,
               "quote": amount_m.group(0), "source_url": url, "sha256": sha},
              {"field": "record_date", "value": record, "quote": record_quote,
               "source_url": url, "sha256": sha},
              {"field": "payment_date", "value": payment, "quote": pay_quote,
               "source_url": url, "sha256": sha}]
        if ex:
            ev.append({"field": "ex_date", "value": ex, "quote": ex_quote,
                       "source_url": url, "sha256": sha})
        refs.append({
            "reference_id": f"CA-{cid}", "action_type": "SPECIAL_CASH_DIVIDEND",
            "ticker": ticker, "company": candidate["company"], "cik": candidate["cik"],
            "announcement_date": candidate["announcement_date"],
            "announcement_date_basis": "SEC filing date; issuer release date to verify",
            "date_relation": "UNKNOWN", "required_fields": fields,
            "missing_required_fields": [f for f in ("ex_date",) if not fields.get(f)],
            "field_status": {"ex_date": "present" if ex else "not_disclosed_at_announcement"},
            "evidence": ev, "source": {"url": url, "sha256": sha, "form": "8-K",
                "accession": meta.get("adsh"), "source_type": "SEC", "source_tier": 1},
            "source_policy": "SEC official filing only; no agent outputs",
        })
        print("ADD", len(rows), ticker, amount, record, payment, "ex", ex, flush=True)
        if len(rows) >= 20:
            break
        time.sleep(0.15)
    OUT_C.write_text(json.dumps({"schema_version": "ca-special-cash-candidates-v0",
        "candidates": rows}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    OUT_G.write_text(json.dumps({"schema_version": "ca-special-cash-groundtruth-v0",
        "reference_count": len(refs), "references": refs}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("WROTE", len(rows), "refs", flush=True)


if __name__ == "__main__":
    main()
