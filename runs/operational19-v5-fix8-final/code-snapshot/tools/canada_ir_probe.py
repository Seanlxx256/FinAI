"""Canada pilot: locate each issuer's IR platform and test the Q4 feed.

Chain: TMX GraphQL (exchange) -> issuer website -> IR subdomain -> Q4 feed.
Only T2 (TMX) and T3 (issuer IR) are used; no aggregator or archive.
"""
from __future__ import annotations

import csv
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from d2d.transport import verified_tls_context
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
CTX, _ = verified_tls_context()
UA = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"}
TICKERS = "RY TD ENB CNR CP BCE T SU CNQ BMO BNS CM MFC TRP CVE PPL FTS EMA WCN ATD".split()
PREFIXES = ("investor", "investors", "ir", "newsroom", "pressroom", "media", "corporate")
Q4 = ("{base}/feed/PressRelease.svc/GetPressReleaseList?LanguageId=1&bodyType=1"
      "&pressReleaseDateFilter=3&categoryId=00000000-0000-0000-0000-000000000000"
      "&pageSize=5&pageNumber=0&tagList=&includeTags=true&excludeTags=false&year={year}")


def get(url, timeout=20, limit=1_000_000):
    try:
        r = urlopen(Request(url, headers=UA), timeout=timeout, context=CTX)
        return r.status, r.read(limit)
    except Exception as exc:
        return type(exc).__name__, b""


def tmx_quote(symbol):
    query = {"operationName": "getQuoteBySymbol",
             "variables": {"symbol": symbol, "locale": "en"},
             "query": "query getQuoteBySymbol($symbol: String, $locale: String) "
                      "{ getQuoteBySymbol(symbol: $symbol, locale: $locale) "
                      "{ symbol name dividendAmount exDividendDate dividendPayDate website } }"}
    body = json.dumps(query).encode()
    headers = {**UA, "Content-Type": "application/json", "Accept": "application/json",
               "Origin": "https://money.tmx.com", "Referer": "https://money.tmx.com/"}
    try:
        r = urlopen(Request("https://app-money.tmx.com/graphql", data=body, headers=headers),
                    timeout=25, context=CTX)
        return (json.loads(r.read(500_000)).get("data") or {}).get("getQuoteBySymbol") or {}
    except Exception:
        return {}


def q4_rows(host, year=2026):
    status, body = get(Q4.format(base=f"https://{host}", year=year))
    if body[:1] != b"{":
        return None
    try:
        return len(json.loads(body).get("GetPressReleaseListResult") or [])
    except ValueError:
        return None


def main():
    rows = []
    for ticker in TICKERS:
        quote = tmx_quote(ticker)
        website = (quote.get("website") or "").strip()
        host = urlsplit(website).netloc if website.startswith("http") else website
        host = host.replace("www.", "")
        found = ""
        press_rows = None
        if host:
            for prefix in PREFIXES:
                candidate = f"{prefix}.{host}"
                count = q4_rows(candidate)
                if count is not None:
                    found, press_rows = candidate, count
                    break
        rows.append({"ticker": ticker, "website": website, "q4_host": found,
                     "q4_releases_2026": press_rows if press_rows is not None else "",
                     "tmx_dividend": quote.get("dividendAmount", ""),
                     "tmx_pay_date": quote.get("dividendPayDate", "")})
        print(rows[-1], flush=True)
    path = ROOT / "data/canada-ir-sites.csv"
    with path.open("w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    hits = sum(bool(r["q4_host"]) for r in rows)
    print(f"\n{hits}/{len(rows)} issuers have a reachable Q4 feed -> {path}")


if __name__ == "__main__":
    main()
