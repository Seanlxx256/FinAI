#!/usr/bin/env python3
"""Autonomous issuer IR registry builder (auditable).

Discovers each issuer's official website / IR entry without manual ir.json:

  1. ticker -> CIK (SEC company_tickers.json; watchlist identity map if given)
  2. SEC annual filing (10-K/20-F/40-F) -> declared "investor relations website" /
     "company website" / "website" URL (quote + filing URL recorded)
  3. exchange profile fallback (Nasdaq/NYSE) when the filing declares no site
  4. probe candidate hosts derived from the declared domain (root/www/ir/investor/
     news/newsroom/...), respecting robots/rate limits; collect IR/newsroom links
  5. detect platform: Q4 feed (GetPressReleaseList) / gcs-web / mediaroom / wire / other
  6. write registry with full provenance + snapshots (auditable, rerunnable)

Output: --out (default data/registries/issuer_sources.json) and optional
--emit-ir-json (ir.json-compatible {ticker:{ir_home}}).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from d2d.model import SourceType  # noqa: E402
from d2d.net import Fetcher, Recorder  # noqa: E402
from d2d.sources.sec import ARCHIVE, SUBMISSIONS_URL, TICKER_MAP_URL, SecAdapter  # noqa: E402

EXCLUDE_HOSTS = {
    "www.sec.gov", "data.sec.gov", "sec.gov", "www.sec.gov", "www.nasdaq.com", "www.nyse.com", "facebook.com",
    "twitter.com", "x.com", "linkedin.com", "youtube.com", "instagram.com",
    "www.businesswire.com", "www.prnewswire.com", "www.globenewswire.com", "q4inc.com",
    "www.q4inc.com", "investor.q4inc.com", "www.google.com", "google.com",
    "www.bloomberg.com", "www.reuters.com", "apple.com.news", "play.google.com",
}
SITE_LABEL_RX = re.compile(
    r"(?:investor\s+relations\s+(?:website|web\s+site|site)|corporate\s+website|company(?:'s)?\s+website|"
    r"our\s+(?:corporate\s+)?website|internet\s+website|website)\s*(?:is\s+(?:located\s+)?at|at|:)?\s*"
    r"(https?://[A-Za-z0-9./_\-]+|(?:www\.)?[A-Za-z0-9\-]+(?:\.[A-Za-z0-9\-]+)+)", re.I)
VARIANT_SUBS = ["", "www", "ir", "investor", "investors", "news", "newsroom", "pressroom", "press", "about", "corporate", "media"]
# Corporate subdomains that are not the IR/newsroom: ESG, employee/customer
# portals and asset hosts. They are reachable and link-rich, so without an
# explicit denylist they outrank the actual newsroom (LMT sustainability.*,
# MDT americas.connect.*).
BAD_IR_HOST_RX = re.compile(
    r"^(?:sustainability|esg|csr|foundation|connect|careers|jobs|academy|manuals?|dam|assets?|img|cdn|shop|store)\.",
    re.I)
IR_LINK_RX = re.compile(r"investor|financial|news|press|media|release|newsroom|ir\b", re.I)
PLATFORM_MARKERS = [
    ("Q4", re.compile(r"q4cdn|GetPressReleaseList|q4inc|PressRelease\.svc", re.I)),
    ("gcs-web", re.compile(r"gcs-web|computershare", re.I)),
    ("mediaroom", re.compile(r"mediaroom\.com", re.I)),
    ("wire", re.compile(r"businesswire\.com|prnewswire\.com|globenewswire\.com", re.I)),
]


def _root_domain(host: str) -> str:
    parts = host.lower().split(".")
    if len(parts) >= 3 and ".".join(parts[-2:]) in ("co.uk", "com.au", "co.jp", "com.cn"):
        return ".".join(parts[-3:])
    return ".".join(parts[-2:]) if len(parts) >= 2 else host.lower()


def declared_sites(text: str) -> list[dict]:
    out, seen = [], set()
    for m in SITE_LABEL_RX.finditer(text or ""):
        raw = m.group(1).rstrip(".,;:)'\"")
        url = raw if raw.startswith("http") else "https://" + raw
        try:
            host = urlsplit(url).netloc.lower().replace("www.", "")
        except ValueError:
            continue
        if not host or host in EXCLUDE_HOSTS or host.endswith(".gov") or any(host.endswith("." + x) for x in EXCLUDE_HOSTS):
            continue
        if host in seen:
            continue
        seen.add(host)
        start = max(0, m.start() - 80)
        out.append({"url": url, "host": host, "label": m.group(0)[:200],
                    "quote": re.sub(r"\s+", " ", (text or "")[start:m.end() + 40]).strip()[:260]})
    return out


def host_candidates(domains: list[str], ticker: str = "") -> list[str]:
    """Ordered probe list: declared hosts, then IR-ish subdomains, then root/www.

    Includes the ticker's own domain family (e.g. wdc.com for WDC) because some
    issuers host IR on the ticker domain while the 10-K declares a brand domain.
    """
    ordered, seen = [], set()

    def add(h: str):
        h = h.lower()
        if h and h not in seen:
            seen.add(h); ordered.append(h)

    roots = []
    for d in domains:
        d = d.lower().replace("www.", "")
        add(d)
    for d in domains:
        root = _root_domain(d.lower())
        if root not in roots:
            roots.append(root)
    ticker_root = f"{ticker.lower()}.com" if ticker and ticker.isalpha() else ""
    extra_root = ticker_root if ticker_root and ticker_root not in roots else ""
    ir_subs = ["investor", "investors", "ir", "news", "newsroom", "pressroom", "press", "media"]
    for root in roots:
        add("www." + root); add(root)
        add("investor." + root); add("investors." + root); add("ir." + root)
        add("news." + root); add("newsroom." + root); add("corporate." + root)
        add("about." + root); add("pressroom." + root); add("press." + root); add("media." + root)
    if extra_root:
        add("www." + extra_root); add(extra_root)
        add("investor." + extra_root); add("investors." + extra_root); add("ir." + extra_root)
        add("news." + extra_root); add("newsroom." + extra_root); add("corporate." + extra_root)
    return ordered


DOMAIN_RX = re.compile(r"(?:https?://|www\.)[A-Za-z0-9][A-Za-z0-9./_\-]{3,}|(?<![@.\w])[a-z0-9][a-z0-9\-]*(?:\.[a-z0-9\-]+)+\.(?:com|net|org|xyz|io|co)\b", re.I)
NAME_STOP = {"inc", "corp", "corporation", "company", "holdings", "holding", "group", "the", "plc", "ltd", "limited", "co", "com", "international", "technologies", "technology", "systems", "brands", "financial", "services", "trust", "class", "common", "stock"}


def company_tokens(name: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9]+", (name or "").lower()) if len(t) > 2 and t not in NAME_STOP]


def discover_domains(text: str, name: str) -> list[dict]:
    """Broad first-party domain candidates from a filing, scored by company-name match."""
    tokens = company_tokens(name)
    counts: dict[str, int] = {}
    for m in DOMAIN_RX.finditer(text or ""):
        raw = m.group(0).rstrip(".,;:)'\"")
        url = raw if raw.startswith("http") else "https://" + raw
        try:
            host = urlsplit(url).netloc.lower().replace("www.", "")
        except ValueError:
            continue
        if not host or "." not in host or host in EXCLUDE_HOSTS or any(host.endswith("." + x) for x in EXCLUDE_HOSTS):
            continue
        if any(host.endswith(x) for x in (".gov", ".edu", ".pdf", ".jpg", ".png")):
            continue
        counts[host] = counts.get(host, 0) + 1
    scored = []
    for host, count in counts.items():
        root = _root_domain(host)
        match = any(tok in host for tok in tokens)
        if tokens and not match and not any(w in host for w in ("investor", "news", "press", "ir.")):
            continue
        score = (6 if match else 0) + (2 if any(host.startswith(p) for p in ("investor", "investors", "ir.", "news", "newsroom", "press")) else 0) + min(count, 3)
        scored.append({"url": ("https://" + host + "/"), "host": host, "label": f"filing_domain({count})",
                       "quote": f"domain mentioned {count}x in annual filing", "score": score, "root": root})
    scored.sort(key=lambda x: (-x["score"], x["host"]))
    return scored[:6]


def name_domain_candidates(name: str, ticker: str) -> list[str]:
    """Fallback domains guessed from company-name tokens and ticker (must be
    content-verified before use)."""
    toks = company_tokens(name)
    words = [w for w in re.findall(r"[a-z0-9]+", (name or "").lower())
             if w not in NAME_STOP and len(w) >= 1]
    out = []
    for n in (2, 1):
        if len(toks) >= n:
            out.append("".join(toks[:n]) + ".com")
    if toks:
        out.append(toks[0] + ".com")
    # Initials: Bristol-Myers Squibb -> bms.com, Advanced Micro Devices -> amd.com.
    for seq in (words, toks):
        if 2 <= len(seq) <= 4:
            init = "".join(w[0] for w in seq)
            if len(init) >= 2:
                out.append(init + ".com")
    if toks:
        out.append(f"about{toks[0]}.com")
    # Full name without corporate suffixes: The Walt Disney Company -> thewaltdisneycompany.com
    all_words = [w for w in re.findall(r"[a-z0-9]+", (name or "").lower())
                 if w not in ("inc", "corp", "corporation", "co", "ltd", "plc", "limited", "holdings", "holding", "group")]
    if len(all_words) >= 2:
        joined = "".join(all_words)
        out.append(joined + ".com")
        # Legal-name forms: "Walt Disney Co" -> thewaltdisneycompany.com / waltdisneycompany.com.
        out.append("the" + joined + "company.com")
        out.append(joined + "company.com")
        out.append("the" + joined + ".com")
    if ticker and ticker.isalpha():
        out.append(ticker.lower() + ".com")
    seen, res = set(), []
    for d in out:
        if d not in seen:
            seen.add(d); res.append(d)
    return res


def extract_ir_links(html: str, base_host: str, limit: int = 12) -> list[dict]:
    links = []
    for m in re.finditer(r'<a\b[^>]*href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', html or "", re.I | re.S):
        href = m.group(1).strip()
        text = re.sub(r"<[^>]+>", " ", m.group(2))
        text = re.sub(r"\s+", " ", text).strip()
        if not href or href.startswith(("#", "mailto:", "javascript:")):
            continue
        if not href.startswith("http"):
            href = "https://" + base_host + ("/" + href.lstrip("/") if not href.startswith("/") else href)
        label = f"{text} {href}"
        if not IR_LINK_RX.search(label):
            continue
        try:
            host = urlsplit(href).netloc.lower()
        except ValueError:
            continue
        if host in EXCLUDE_HOSTS:
            continue
        score = 0
        low = label.lower()
        for kw, pts in (("press release", 5), ("news release", 5), ("investor", 4), ("financial", 3),
                        ("newsroom", 4), ("press room", 4), ("news", 2), ("press", 2), ("media", 2)):
            if kw in low:
                score += pts
        links.append({"url": href[:300], "text": text[:120], "score": score, "host": host})
    links.sort(key=lambda x: (-x["score"], len(x["url"])))
    seen, out = set(), []
    for item in links:
        if item["url"] in seen:
            continue
        seen.add(item["url"]); out.append(item)
        if len(out) >= limit:
            break
    return out


def detect_platform(html: str, url: str = "") -> str:
    text = (html or "") + " " + (url or "")
    for name, rx in PLATFORM_MARKERS:
        if rx.search(text):
            return name
    if "nasdaq.com" in (url or "") or "nyse.com" in (url or ""):
        return "exchange"
    return "other"


def q4_probe(fetcher: Fetcher, host: str, year: int) -> dict | None:
    url = (f"https://{host}/feed/PressRelease.svc/GetPressReleaseList?LanguageId=1&bodyType=1"
           f"&pressReleaseDateFilter=3&categoryId=00000000-0000-0000-0000-000000000000"
           f"&pageSize=-1&pageNumber=0&tagList=&includeTags=true&excludeTags=false&year={year}")
    try:
        doc = fetcher.fetch(url, source_type=SourceType.ISSUER, step="q4_feed_probe")
    except Exception:
        return None
    if not getattr(doc, "ok", False):
        return None
    try:
        payload = json.loads(doc.text)
    except (ValueError, TypeError):
        return None
    rows = payload.get("GetPressReleaseListResult")
    if not isinstance(rows, list):
        return None
    sample = rows[0] if rows else {}
    return {"url": url, "count": len(rows),
            "sample_headline": (sample.get("Headline") or "")[:120] if isinstance(sample, dict) else "",
            "sample_date": (sample.get("PressReleaseDate") or "")[:20] if isinstance(sample, dict) else ""}


def q4_probe_best(fetcher: Fetcher, host: str, year: int) -> dict | None:
    first = q4_probe(fetcher, host, year)
    if first and first.get("count", 0) > 0:
        return first
    prev = q4_probe(fetcher, host, year - 1)
    if prev and prev.get("count", 0) > 0:
        return prev
    return first or prev


def discover_ticker(ticker: str, cik: int, name: str, cache: Path, end_year: int, q4_year: int) -> dict:
    rec = Recorder(f"ir-registry-{ticker}")
    sec = Fetcher(cache, rec, allowed_hosts={"www.sec.gov", "data.sec.gov"}, timeout=10, content_parse=True)
    result = {"ticker": ticker, "cik": cik, "company_name": name, "homepage": "", "ir_home": "",
              "platform": "unknown", "q4_feed": None, "sources": [], "attempts": [], "errors": [],
              "robots_blocked": [], "status": "failed", "derived_from": [],
              "schema_version": "ir-registry-v2", "builder": "tools/build_issuer_registry.py"}

    def note(step, url, ok, detail=""):
        result["sources"].append({"step": step, "url": url, "ok": bool(ok), "detail": str(detail)[:240],
                                  "fetched_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())})

    sub, sub_doc = sec.fetch_json(SUBMISSIONS_URL.format(cik=cik), source_type=SourceType.REGULATOR, step="sec_submissions")
    if not sub:
        result["errors"].append("submissions_unavailable")
        return result
    note("sec_submissions", SUBMISSIONS_URL.format(cik=cik), True, "ok")
    filings = SecAdapter._recent(sub)
    annual = next((f for f in sorted(filings, key=lambda f: f.get("filingDate") or "", reverse=True)
                   if f.get("form") in ("10-K", "10-K/A", "20-F", "40-F")), None)
    declared = []
    if annual and annual.get("accessionNumber") and annual.get("primaryDocument"):
        url = ARCHIVE.format(cik=cik, acc=annual["accessionNumber"].replace("-", "")) + annual["primaryDocument"]
        doc = sec.fetch(url, source_type=SourceType.REGULATOR, step="sec_annual_filing",
                        published_at=annual.get("filingDate", ""), title=f"{annual.get('form')} annual")
        if getattr(doc, "ok", False):
            declared = declared_sites(doc.text)
            broad = discover_domains(doc.text, name)
            known = {d["host"] for d in declared}
            for item in broad:
                if item["host"] not in known:
                    declared.append(item); known.add(item["host"])
            note("sec_annual_filing", url, True, f"declared sites: {[d['host'] for d in declared]}")
            if declared:
                result["derived_from"].append("sec_annual_filing_website")
                result["declared_quotes"] = [{k: d[k] for k in ("host", "label", "quote")} for d in declared]
        else:
            note("sec_annual_filing", url, False, getattr(doc, "error", "fetch_failed"))
    else:
        result["errors"].append("no_annual_filing")

    if not declared:
        # Exchange profile fallback (Nasdaq/NYSE profile page -> company website).
        exchanges = sub.get("exchanges") or []
        tickers = sub.get("tickers") or []
        try:
            venue = exchanges[tickers.index(ticker)] if ticker in tickers else ""
        except (ValueError, IndexError):
            venue = ""
        profile_url = (f"https://www.nasdaq.com/market-activity/stocks/{ticker.lower()}" if venue == "Nasdaq"
                       else f"https://www.nyse.com/quote/XNYS:{ticker}" if venue == "NYSE" else "")
        if profile_url:
            host = urlsplit(profile_url).netloc
            pf = Fetcher(cache, rec, allowed_hosts={host}, timeout=10, content_parse=True)
            pdoc = pf.fetch(profile_url, source_type=SourceType.EXCHANGE, step="exchange_profile")
            if getattr(pdoc, "ok", False):
                links = [m.group(1) for m in re.finditer(r'href=["\'](https?://[^"\']+)["\']', pdoc.text, re.I)]
                sites = [u for u in links if urlsplit(u).netloc and urlsplit(u).netloc.replace("www.", "") not in EXCLUDE_HOSTS
                         and not any(x in urlsplit(u).netloc for x in ("nasdaq.com", "nyse.com", "sec.gov"))]
                ntoks = company_tokens(name)
                sites.sort(key=lambda u: (0 if any(t in u.lower() for t in ntoks) else 1, len(u)))
                if sites:
                    u = sites[0]
                    declared = [{"url": u, "host": urlsplit(u).netloc.lower().replace("www.", ""),
                                 "label": "exchange_profile_link", "quote": u}]
                    note("exchange_profile", profile_url, True, f"candidate website {u}")
                    result["derived_from"].append("exchange_profile")
            else:
                note("exchange_profile", profile_url, False, getattr(pdoc, "error", "fetch_failed"))

    name_guesses = name_domain_candidates(name, ticker)
    if not declared:
        if not name_guesses:
            result["errors"].append("no_official_website_found")
            return result
        # Filing declared no website and exchange profile unavailable: use
        # name/ticker/initials guesses as content-verified candidates.
        result["derived_from"].append("name_guess_fallback")
        declared = [{"url": f"https://{g}/", "host": g, "label": "name_guess",
                     "quote": "generated from company name / ticker"} for g in name_guesses]

    domains = [d["host"] for d in declared]
    declared_roots = {_root_domain(d) for d in domains}
    guess_roots = {_root_domain(g) for g in name_guesses}
    root_domains = list(dict.fromkeys(_root_domain(d) for d in domains))
    candidates = host_candidates(domains, ticker)
    # Name-guess hosts go right after the declared hosts (content-verified below).
    declared_hosts = [d["host"] for d in declared]
    guess_hosts = []
    # Strong guesses first; only www + bare host per guess so legal-name domains
    # (thewaltdisneycompany.com) are reached within the probe budget.
    ordered_guesses = sorted(name_guesses, key=lambda g: (
        0 if g.startswith(("the", "about")) or g in (f"{ticker.lower()}.com",) else 1, len(g)))
    for g in ordered_guesses:
        for h in (g, f"www.{g}"):
            if h not in declared_hosts and h not in guess_hosts:
                guess_hosts.append(h)
    candidates = declared_hosts + guess_hosts + [h for h in candidates if h not in declared_hosts and h not in guess_hosts]
    best_ir, best_score, best_host = "", -1, ""
    home_candidates, platform, q4_info = [], "other", None
    probed, q4_probes = [], 0
    reachable_html, external_hosts = {}, []
    probed_hosts = set()
    ir_host_rx = re.compile(r"^(?:investor|investors|ir|news|newsroom|pressroom|press|media)\.", re.I)
    name_tokens = company_tokens(name)
    official_root = re.compile(r"(?:investor|investors|ir|news|newsroom|pressroom|press|media|corporate|about)", re.I)

    def probe(host: str, allow_external: bool = False):
        nonlocal best_ir, best_score, best_host, platform, q4_info, q4_probes
        probed_hosts.add(host)
        fetcher = Fetcher(cache, rec, allowed_hosts={host}, timeout=6, content_parse=True, network_retries=1)
        try:
            doc = fetcher.fetch(f"https://{host}/", source_type=SourceType.ISSUER, step="ir_host_probe")
        except Exception as exc:
            probed.append({"host": host, "ok": False, "note": str(exc)[:120]}); return
        ok = bool(getattr(doc, "ok", False))
        err_note = (getattr(doc, "error", "") or "")
        if "robots" in err_note.lower():
            result["robots_blocked"].append({"host": host, "note": err_note[:160]})
        probed.append({"host": host, "ok": ok, "status": getattr(doc, "http_status", None),
                       "note": err_note[:120]})
        if not ok:
            return
        html = doc.text or ""
        # Fetcher.text is normalized plain text; link extraction needs the raw
        # snapshot HTML (doc.snapshot_path) or every <a href> is lost.
        raw_html = ""
        snap = getattr(doc, "snapshot_path", "")
        if snap:
            try:
                raw_html = Path(snap).read_text(errors="ignore")
            except OSError:
                raw_html = ""
        link_html = raw_html if len(raw_html) > len(html) else html
        low_html = (link_html or html).lower()
        # Guess-derived hosts must prove issuer identity on the page:
        # ticker token, normalized company name, or >=2 distinctive name tokens.
        is_guess = _root_domain(host) in guess_roots
        if is_guess:
            page_norm = re.sub(r"[^a-z0-9]", "", low_html[:400000])
            norm_name = "".join(name_tokens)
            ticker_hit = bool(re.search(rf"(?<![a-z0-9]){re.escape(ticker.lower())}(?![a-z0-9])", low_html))
            name_hit = bool(norm_name and norm_name[:14] in page_norm)
            long_tokens = [t for t in name_tokens if len(t) >= 4]
            multi_hit = sum(1 for t in long_tokens if t in low_html) >= 2
            if not (ticker_hit or name_hit or multi_hit):
                probed[-1]["note"] = (probed[-1].get("note", "") + "; name_guess_content_mismatch")[:160]
                return
        base = f"https://{host}/"
        home_candidates.append(host)
        reachable_html[host] = html
        bad_host = bool(BAD_IR_HOST_RX.match(host))
        if ir_host_rx.match(host) and not bad_host and best_score < 5:
            best_ir, best_score, best_host = base, 5, host
        plat = detect_platform(link_html, getattr(doc, "url", ""))
        if plat != "other" and platform == "other":
            platform = plat
        if q4_probes < 4 and (plat == "Q4" or not q4_info):
            q4_probes += 1
            found = q4_probe_best(fetcher, host, q4_year)
            if found:
                q4_info, platform = found, "Q4"
                if best_score < 7 and not bad_host:
                    best_ir, best_score, best_host = base, 7, host
        links = extract_ir_links(link_html, host)
        # Deeper press-release/archive page on the same host has priority.
        same_host = [x for x in links if x["host"] == host]
        if same_host and not bad_host and same_host[0]["score"] > best_score:
            best_ir, best_score = same_host[0]["url"], same_host[0]["score"]
        # Queue official-looking external domains linked from the page (aboutamazon.com, newsroom.wf.com, ...) for a second pass.
        for m in re.finditer(r'href=["\'](https?://[^"\']+)["\']', link_html or "", re.I):
            try:
                h = urlsplit(m.group(1)).netloc.lower().replace("www.", "")
            except ValueError:
                continue
            if not h or h in probed_hosts or h in EXCLUDE_HOSTS or any(h.endswith("." + x) for x in EXCLUDE_HOSTS):
                continue
            if BAD_IR_HOST_RX.match(h):
                continue
            root = _root_domain(h)
            official = (any(tok in h for tok in name_tokens) or ticker.lower() in h
                        or root in declared_roots or root in guess_roots or bool(official_root.match(h)))
            if official and h not in external_hosts:
                external_hosts.append(h)

    for host in candidates[:N_VARIANTS + 6]:
        probe(host)
    # Second pass: external official IR/newsroom domains discovered from reachable homepages.
    for host in external_hosts[:8]:
        if host not in probed_hosts:
            probe(host, allow_external=True)
            if best_score < 5 and host in reachable_html and not BAD_IR_HOST_RX.match(host) and (ir_host_rx.match(host) or any(t in host for t in name_tokens) or ticker.lower() in host):
                best_ir, best_score, best_host = f"https://{host}/", 5, host
    result["attempts"] = probed
    result["external_hosts"] = external_hosts[:8]
    if not home_candidates:
        result["errors"].append("no_candidate_host_reachable")
        result["platform"] = platform
        return result
    # Corporate homepage: prefer www/root host; ir_home: Q4/IR subdomain/link first.
    corp = next((h for h in home_candidates if not ir_host_rx.match(h)), home_candidates[0])
    homepage = f"https://{corp}/"
    if not best_ir:
        best_ir = homepage
    result["homepage"] = homepage
    result["ir_home"] = best_ir
    result["platform"] = platform
    result["q4_feed"] = q4_info
    result["host_attempts"] = probed
    result["checked_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    if q4_info:
        result["derived_from"].append("q4_feed_probe")
    if "name_guess" not in result["derived_from"] and any(_root_domain(h) in guess_roots for h in home_candidates):
        result["derived_from"].append("name_guess")
    result["status"] = "verified" if (q4_info or best_ir != homepage) else "partial"
    if result["robots_blocked"]:
        result["errors"].append(f"robots_blocked_hosts={len(result['robots_blocked'])}")
    return result


N_VARIANTS = 16


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tickers", default="", help="comma separated; default = watchlist")
    ap.add_argument("--watchlist", default=str(ROOT / "data/watchlists/jglo-us-46/watchlist.json"))
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--out", default=str(ROOT / "data/registries/issuer_sources.json"))
    ap.add_argument("--cache", default=str(ROOT / "data/registries/snapshots"))
    ap.add_argument("--emit-ir-json", default="", help="write ir.json-compatible file")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--q4-year", type=int, default=2026)
    ap.add_argument("--refresh-robots", action="store_true", help="clear cached robots states (incl. stale unreachable/TLS failures) before probing")
    args = ap.parse_args()
    watch = json.loads(Path(args.watchlist).read_text())
    issuers = watch.get("issuers") or {}
    names = {s.get("ticker"): s.get("issuer", "") for s in (watch.get("securities") or []) if isinstance(s, dict)}
    tickers = [t.strip().upper() for t in args.tickers.split(",") if t.strip()] if args.tickers else list(issuers)
    if args.limit:
        tickers = tickers[:args.limit]
    cache = Path(args.cache)
    if args.refresh_robots:
        import shutil
        robots_dir = cache.parent / "robots"
        if robots_dir.exists():
            shutil.rmtree(robots_dir, ignore_errors=True)
        print(f"cleared robots cache: {robots_dir}", flush=True)
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    existing = json.loads(out_path.read_text()) if out_path.exists() else {}

    def work(ticker: str) -> dict:
        cik = issuers.get(ticker)
        name = names.get(ticker) or ticker
        if not cik:
            # resolve via SEC ticker map
            rec = Recorder(f"ir-registry-map-{ticker}")
            sec = Fetcher(cache, rec, allowed_hosts={"www.sec.gov"}, timeout=10, content_parse=True)
            data, _ = sec.fetch_json(TICKER_MAP_URL, source_type=SourceType.REGULATOR, step="sec_ticker_map")
            if data:
                row = next((r for r in data.values() if str(r.get("ticker", "")).upper() == ticker), None)
                if row:
                    cik, name = int(row["cik_str"]), row.get("title", ticker)
        if not cik:
            return {"ticker": ticker, "status": "failed", "errors": ["cik_unresolved"]}
        return discover_ticker(ticker, int(cik), name, cache, 2026, args.q4_year)

    started = time.time()
    results = {}
    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        for entry in pool.map(work, tickers):
            results[entry["ticker"]] = entry
            print(f"{entry['ticker']:6} status={entry.get('status'):8} platform={entry.get('platform',''):10} "
                  f"ir_home={str(entry.get('ir_home',''))[:70]}", flush=True)
    existing.update(results)
    out_path.write_text(json.dumps(existing, indent=2, ensure_ascii=False) + "\n")
    if args.emit_ir_json:
        compat = {t: {"ir_home": e.get("ir_home") or e.get("homepage") or ""} for t, e in existing.items() if e.get("ir_home") or e.get("homepage")}
        Path(args.emit_ir_json).write_text(json.dumps(compat, indent=2, ensure_ascii=False) + "\n")
    verified = sum(1 for e in results.values() if e.get("status") == "verified")
    partial = sum(1 for e in results.values() if e.get("status") == "partial")
    failed = sum(1 for e in results.values() if e.get("status") in ("failed", None))
    q4 = sum(1 for e in results.values() if e.get("platform") == "Q4")
    print(f"\ndone: {len(results)} tickers in {time.time()-started:.0f}s | verified={verified} partial={partial} failed={failed} | Q4={q4}")
    print("wrote", out_path)


if __name__ == "__main__":
    main()
