"""Canada pilot v2: path-based IR discovery.

Many Canadian issuers keep investor relations on a path of the corporate site
(www.rbc.com/investor-relations) instead of a dedicated subdomain, so the sub-
domain probe misses them. This walks the corporate site, follows investor/news
links, and tests the Q4 press-release feed on whatever host serves them.
"""
from __future__ import annotations

import csv
import json
import re
import sys
from pathlib import Path
from urllib.parse import urljoin, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from d2d.transport import verified_tls_context
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
CTX, _ = verified_tls_context()
UA = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"}
TICKERS = "RY TD ENB CNR CP BCE T SU CNQ BMO BNS CM MFC TRP CVE PPL FTS EMA WCN ATD".split()
Q4 = ("{base}/feed/PressRelease.svc/GetPressReleaseList?LanguageId=1&bodyType=1"
      "&pressReleaseDateFilter=3&categoryId=00000000-0000-0000-0000-000000000000"
      "&pageSize=5&pageNumber=0&tagList=&includeTags=true&excludeTags=false&year=2026")
IR_HINT = re.compile(r"investor|shareholder|news|press|media|financial", re.I)


def fetch(url, timeout=20, limit=1_500_000):
    try:
        response = urlopen(Request(url, headers=UA), timeout=timeout, context=CTX)
        return response.status, response.read(limit)
    except Exception as exc:
        return type(exc).__name__, b""


def tmx_quote(symbol):
    query = {"operationName": "getQuoteBySymbol",
             "variables": {"symbol": symbol, "locale": "en"},
             "query": "query getQuoteBySymbol($symbol: String, $locale: String) "
                      "{ getQuoteBySymbol(symbol: $symbol, locale: $locale) { symbol website } }"}
    headers = {**UA, "Content-Type": "application/json", "Accept": "application/json",
               "Origin": "https://money.tmx.com", "Referer": "https://money.tmx.com/"}
    try:
        response = urlopen(Request("https://app-money.tmx.com/graphql", data=json.dumps(query).encode(),
                                   headers=headers), timeout=25, context=CTX)
        return ((json.loads(response.read(300_000)).get("data") or {}).get("getQuoteBySymbol") or {})
    except Exception:
        return {}


def q4_on(host):
    status, body = fetch(Q4.format(base=f"https://{host}"))
    if body[:1] != b"{":
        return None
    try:
        return len(json.loads(body).get("GetPressReleaseListResult") or [])
    except ValueError:
        return None


def ir_pages(site: str) -> list[str]:
    status, body = fetch(site)
    if not body:
        return []
    html = body.decode("utf-8", "ignore")
    links = re.findall(r'href="([^"]+)"', html)
    pages = []
    for link in links:
        if not IR_HINT.search(link):
            continue
        absolute = urljoin(site, link)
        if urlsplit(absolute).netloc.endswith(urlsplit(site).netloc):
            pages.append(absolute.split("#")[0])
    seen, ordered = set(), []
    for page in pages:
        if page not in seen:
            seen.add(page)
            ordered.append(page)
    return ordered[:6]


def main():
    rows = []
    for ticker in TICKERS:
        quote = tmx_quote(ticker)
        site = (quote.get("website") or "").rstrip("/")
        host = urlsplit(site).netloc if site else ""
        q4_host = ""
        root = host.replace("www.", "") if host else ""
        # Subdomain candidates cover issuers that run IR on a dedicated host;
        # path-based pages cover those that keep IR under the corporate site.
        candidate_hosts = []
        if root:
            candidate_hosts.append(host)
            for prefix in ("investor", "investors", "ir", "newsroom", "pressroom", "media", "corporate"):
                candidate_hosts.append(f"{prefix}.{root}")
        pages = ir_pages(site) if site else []
        candidate_hosts.extend(urlsplit(page).netloc for page in pages)
        for candidate in dict.fromkeys(candidate_hosts):
            count = q4_on(candidate)
            if count is not None:
                q4_host = candidate
                break
        rows.append({"ticker": ticker, "site": site, "ir_pages": " | ".join(pages[:3]),
                     "q4_host": q4_host})
        print(rows[-1], flush=True)
    path = ROOT / "data/canada-ir-discovery.csv"
    with path.open("w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    hits = sum(bool(r["q4_host"]) for r in rows)
    print(f"\n{hits}/{len(rows)} issuers resolved to a Q4 feed -> {path}")


if __name__ == "__main__":
    main()
