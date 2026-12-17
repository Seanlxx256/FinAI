#!/usr/bin/env python3
"""Fast concurrent SEC discovery for SPECIAL_CASH_DIVIDEND (20 targets)."""
from __future__ import annotations

import hashlib
import html
import json
import re
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT_C = ROOT / "data/ca-special-dividend-candidates-20261215.json"
OUT_G = ROOT / "data/ca-special-dividend-groundtruth-20261215.json"
UA = "CA-Evidence-Research/0.1 (research@finai.example)"
BASE = "https://efts.sec.gov/LATEST/search-index"
DATE_RX = re.compile(
    r"\b(January|February|March|April|May|June|July|August|September|October|November|December)"
    r"\s+(\d{1,2}),\s+(\d{4})", re.I)


class P(HTMLParser):
    def __init__(self):
        super().__init__(); self.parts=[]; self.skip=0
    def handle_starttag(self, tag, attrs):
        if tag.lower() in ("script", "style"): self.skip += 1
    def handle_endtag(self, tag):
        if tag.lower() in ("script", "style") and self.skip: self.skip -= 1
    def handle_data(self, data):
        if not self.skip: self.parts.append(data)


def fetch(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Encoding": "identity"})
    last = None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=40) as r:
                return r.read(10_000_000)
        except Exception as e:
            last = e; time.sleep(0.8 + attempt)
    raise last


def text_of(raw: bytes) -> str:
    p = P(); p.feed(raw.decode("utf-8", "replace"))
    return re.sub(r"\s+", " ", html.unescape(" ".join(p.parts))).strip()


def search(query: str, size=100):
    params = urllib.parse.urlencode({"q": query, "forms": "8-K",
        "dateRange": "custom", "startdt": "2024-01-01", "enddt": "2026-12-15", "size": size})
    return json.loads(fetch(f"{BASE}?{params}")).get("hits", {}).get("hits", [])


def ticker_of(src):
    names = src.get("display_names") or []
    if not names: return ""
    m = re.search(r"\(([A-Z][A-Z0-9.-]{0,11})(?:,|\s*\))", names[0])
    return m.group(1) if m else ""


def url_of(hit):
    src = hit.get("_source", {})
    cik = str((src.get("ciks") or [""])[0]).lstrip("0") or "0"
    adsh = src.get("adsh") or ""
    fn = (hit.get("_id") or "").split(":", 1)[-1]
    return f"https://www.sec.gov/Archives/edgar/data/{cik}/{adsh.replace('-', '')}/{fn}", src


def dp(s):
    try: return datetime.strptime(s, "%B %d, %Y").date().isoformat()
    except ValueError: return None


def near(text, pattern):
    m = re.search(pattern, text, re.I)
    if not m: return None, None
    d = DATE_RX.search(text, m.end())
    if not d: return None, None
    return dp(f"{d.group(1)} {d.group(2)}, {d.group(3)}"), d.group(0)


def main():
    raw_hits = []
    for q in ('"special cash dividend"', '"special dividend"'):
        got = search(q)
        print("QUERY", q, len(got), flush=True)
        raw_hits.extend(got)
    # Fetch every hit concurrently; cache URLs and keep text by accession.
    by_url = {}
    for hit in raw_hits:
        url, _ = url_of(hit)
        by_url.setdefault(url, hit)
    print("unique urls", len(by_url), flush=True)
    texts, shas, errors = {}, {}, 0
    with ThreadPoolExecutor(max_workers=8) as ex:
        futs = {ex.submit(fetch, u): u for u in by_url}
        for fut in as_completed(futs):
            u = futs[fut]
            try:
                raw = fut.result()
                texts[u] = text_of(raw)
                shas[u] = hashlib.sha256(raw).hexdigest()
            except Exception:
                errors += 1
    print("fetched", len(texts), "errors", errors, flush=True)

    # Collapse to the best text per accession, preferring a document that has
    # the special-dividend terms and a record/payment date.
    by_accession = {}
    for hit in raw_hits:
        url, src = url_of(hit)
        text = texts.get(url)
        if not text:
            continue
        low = text.lower()
        if "special cash dividend" not in low and "special dividend" not in low:
            continue
        score = 0
        if re.search(r"record\s+date", low): score += 2
        if re.search(r"payable|payment\s+date", low): score += 2
        if re.search(r"per\s+share", low): score += 1
        adsh = src.get("adsh") or url
        if adsh not in by_accession or score > by_accession[adsh][0]:
            by_accession[adsh] = (score, hit, url, text)
    print("accessions with candidate text", len(by_accession), flush=True)

    rows, refs, seen = [], [], set()
    for adsh, (score, hit, url, text) in by_accession.items():
        src = hit.get("_source", {})
        ticker = ticker_of(src)
        if not ticker or ticker in seen:
            continue
        if (src.get("form") or "") != "8-K":
            continue
        low = text.lower()
        if "special cash dividend" not in low and "special dividend" not in low:
            continue
        if not re.search(r"(?:declar|approv|announc|today\s+announced)", low):
            continue
        amount_m = re.search(
            r"special\s+(?:cash\s+)?dividend[^.]{0,180}?"
            r"\$\s*([0-9][0-9,]*(?:\.[0-9]+)?)\s*per\s+share", text, re.I)
        if not amount_m:
            amount_m = re.search(
                r"\$\s*([0-9][0-9,]*(?:\.[0-9]+)?)\s*per\s+share[^.]{0,120}?"
                r"special\s+(?:cash\s+)?dividend", text, re.I)
        if not amount_m:
            continue
        record, record_q = near(text, r"record\s+date")
        if not record:
            continue
        payment, pay_q = near(text, r"payable|payment\s+date")
        ex, ex_q = near(text, r"ex-dividend|ex-dividend\s+date|ex\s+date")
        amount = amount_m.group(1).replace(",", "")
        seen.add(ticker)
        cid = f"special-cash-{len(rows)+1:02d}"
        candidate = {
            "candidate_id": cid, "action_type": "SPECIAL_CASH_DIVIDEND",
            "subtype": "special", "ticker": ticker,
            "company": (src.get("display_names") or [""])[0],
            "cik": src.get("ciks", [""])[0],
            "announcement_date": src.get("file_date"),
            "sec_filing_date": src.get("file_date"),
            "issuer_release_date": None, "date_relation": "UNKNOWN",
            "form": "8-K", "accession": adsh, "filing_url": url,
            "source_type": "SEC", "source_tier": 1,
            "discovery_method": "SEC EDGAR full-text search", "discovery_query": '"special cash dividend"',
        }
        rows.append(candidate)
        fields = {
            "amount_per_share": amount, "currency": "USD" if "$" in text else None,
            "is_special": True, "share_class": "COMMON" if "common stock" in low else None,
            "record_date": record, "payment_date": payment, "status": "announced",
        }
        if ex: fields["ex_date"] = ex
        ev = [{"field": "amount_per_share", "value": amount, "quote": amount_m.group(0),
               "source_url": url, "sha256": shas[url]},
              {"field": "record_date", "value": record, "quote": record_q,
               "source_url": url, "sha256": shas[url]}]
        if payment:
            ev.append({"field": "payment_date", "value": payment, "quote": pay_q,
                       "source_url": url, "sha256": shas[url]})
        if ex:
            ev.append({"field": "ex_date", "value": ex, "quote": ex_q,
                       "source_url": url, "sha256": shas[url]})
        missing = [f for f in ("payment_date", "ex_date") if not fields.get(f)]
        refs.append({
            "reference_id": f"CA-{cid}", "action_type": "SPECIAL_CASH_DIVIDEND",
            "ticker": ticker, "company": candidate["company"], "cik": candidate["cik"],
            "announcement_date": candidate["announcement_date"],
            "announcement_date_basis": "SEC filing date; issuer release to verify",
            "date_relation": "UNKNOWN", "required_fields": fields,
            "missing_required_fields": missing,
            "field_status": {f: ("present" if fields.get(f) else "not_disclosed_at_announcement")
                             for f in ("payment_date", "ex_date")},
            "evidence": ev,
            "source": {"url": url, "sha256": shas[url], "form": "8-K",
                       "accession": adsh, "source_type": "SEC", "source_tier": 1},
            "source_policy": "SEC official filing only; no agent outputs",
        })
        print("ADD", len(rows), ticker, amount, record, payment, "ex", ex, flush=True)
        if len(rows) >= 20:
            break
    OUT_C.write_text(json.dumps({"schema_version": "ca-special-cash-candidates-v0",
        "candidates": rows}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    OUT_G.write_text(json.dumps({"schema_version": "ca-special-cash-groundtruth-v0",
        "reference_count": len(refs), "references": refs}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("WROTE", len(rows), "refs", flush=True)


if __name__ == "__main__":
    main()
