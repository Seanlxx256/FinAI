"""SEC Section 12(k) trading-suspension orders.

Trading suspensions are not issuer SEC filings, so the normal CIK/submissions
path cannot discover them.  This adapter reads the SEC's official suspension
index and the linked order PDFs.
"""
from __future__ import annotations

import html
import re
import sys
from datetime import date
from io import BytesIO
from pathlib import Path
from urllib.request import Request, urlopen

from ..transport import verified_tls_context

ROOT = Path(__file__).resolve().parents[2]
UA = {"User-Agent": "CA-Evidence-Research/0.1 (research@finai.example)"}
INDEX = "https://www.sec.gov/enforcement-litigation/trading-suspensions"
_CTX, _ = verified_tls_context()

_ENTRY_RX = re.compile(
    r'<time[^>]*datetime="(?P<dt>[^"]+)"[^>]*>(?P<shown>[^<]+)</time>'
    r'.*?<div[^>]*class=["\'][^"\']*release-view__respondents[^"\']*["\'][^>]*>'
    r'\s*<a[^>]*href=["\'](?P<url>[^"\']+\.pdf)["\'][^>]*>(?P<company>.*?)</a>',
    re.I | re.S,
)


_INDEX_CACHE: dict[str, list[dict]] = {}
_PDF_TEXT_CACHE: dict[str, str] = {}

_MONTH_MAP = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12,
}


def fetch(url: str, timeout: int = 60) -> bytes:
    with urlopen(Request(url, headers=UA), timeout=timeout, context=_CTX) as response:
        return response.read(12_000_000)


def parse_entries(page: str) -> list[dict]:
    out = []
    for match in _ENTRY_RX.finditer(page or ""):
        company = html.unescape(re.sub(r"<[^>]+>", " ", match.group("company")))
        company = re.sub(r"\s+", " ", company).strip()
        shown = html.unescape(match.group("shown")).strip()
        # The displayed date is the release date used for the benchmark task;
        # the datetime attribute can be UTC and roll to the next day for late
        # publications. Support both abbreviated ("Jan.", "Sept.") and full
        # month names ("June", "July", "March", "April").
        m = re.search(r"([A-Z][a-z]{2,9}\.?)\s+(\d{1,2}),\s+(20\d\d)", shown)
        published = ""
        if m:
            month = _MONTH_MAP.get(m.group(1).lower()[:3])
            if month:
                try:
                    published = date(int(m.group(3)), month, int(m.group(2))).isoformat()
                except ValueError:
                    published = ""
        if not published:
            dt_iso = str(match.group("dt") or "")[:10]
            try:
                published = date.fromisoformat(dt_iso).isoformat()
            except ValueError:
                published = ""
        out.append({"company": company, "published": published,
                    "datetime": match.group("dt"), "url": match.group("url")})
    return out


def _entries_for_year(year: int, max_pages: int = 4) -> list[dict]:
    """Fetch and cache all SEC 12(k) suspension index entries for a given year."""
    cache_key = f"year:{year}"
    if cache_key in _INDEX_CACHE:
        return _INDEX_CACHE[cache_key]
    entries: list[dict] = []
    seen_urls: set[str] = set()
    for page_idx in range(max_pages):
        url = f"{INDEX}?year={year}" if page_idx == 0 else f"{INDEX}?year={year}&page={page_idx}"
        try:
            page = fetch(url).decode("utf-8", "ignore")
        except Exception:
            break
        parsed = parse_entries(page)
        if not parsed:
            break
        added = 0
        for item in parsed:
            if item["url"] not in seen_urls:
                seen_urls.add(item["url"])
                entries.append(item)
                added += 1
        if added == 0 or f"page={page_idx + 1}" not in page:
            break
    _INDEX_CACHE[cache_key] = entries
    return entries


def _fetch_pdf_text(url: str) -> str:
    if url in _PDF_TEXT_CACHE:
        return _PDF_TEXT_CACHE[url]
    raw = fetch(url)
    text = pdf_text(raw)
    _PDF_TEXT_CACHE[url] = text
    return text


def _pdf_mentions_ticker(text: str, ticker: str) -> bool:
    """Match an explicit ticker mention inside an SEC 12(k) suspension order PDF."""
    tkr = (ticker or "").strip().upper()
    if not tkr or not text:
        return False
    # SEC 12(k) orders routinely identify the issuer as e.g. 'Company Ltd. (“TCGL”) (CIK No. ...)'
    # or 'the securities of TCGL'.
    esc = re.escape(tkr)
    if re.search(rf'(?:["“”(\[]\s*{esc}\s*["“”)\]])', text):
        return True
    if re.search(rf'\bsecurities\s+of\s+{esc}\b|\bticker\s+symbol\s+["“]?{esc}["”]?', text, re.I):
        return True
    return False


def _title_key(value: str) -> str:
    text = re.sub(r"[^a-z0-9 ]", " ", (value or "").lower())
    return re.sub(r"\s+", " ", text).strip()


def _matches(company: str, title: str, ticker: str) -> bool:
    a, b = _title_key(company), _title_key(title)
    if not a or not b:
        return False
    if a == b or a in b or b in a:
        return True
    # Ignore the usual legal suffix and compare significant tokens.
    suffixes = {"inc", "incorporated", "corp", "corporation", "ltd", "limited",
                "llc", "plc", "company", "co", "group", "holdings", "the"}
    at = {w for w in a.split() if w not in suffixes}
    bt = {w for w in b.split() if w not in suffixes}
    return bool(at & bt) and (len(at & bt) >= min(2, len(at), len(bt)))


def pdf_text(raw: bytes) -> str:
    sys.path.insert(0, str(ROOT / "docs" / "_pypdf"))
    try:
        from pypdf import PdfReader  # type: ignore
        reader = PdfReader(BytesIO(raw))
        pages = []
        for page in reader.pages:
            try:
                pages.append(page.extract_text() or "")
            except Exception:
                pages.append("")
        return "\n".join(pages)
    except Exception:
        return ""


def find_order(ticker: str, announcement: str, titles: dict[str, str] | None = None,
               years: tuple[int, ...] | None = None,
               *, company_name: str = "", max_day_diff: int = 1) -> dict | None:
    """Find an official 12(k) order by ticker and announcement date.

    ``titles`` is the SEC company-title -> ticker map already used by the
    legacy runner.  When a suspended/delisted issuer is absent from the live
    ``company_tickers.json`` map, falls back to inspecting the 1-2 candidate
    order PDFs published on ``announcement`` for an explicit ticker mention
    (e.g. ``(“TCGL”)``).
    """
    title = ""
    if titles:
        for name, mapped in titles.items():
            if str(mapped).upper() == ticker.upper():
                title = name
                break
    candidate_names = [n for n in (company_name, title, ticker) if n]

    try:
        target_day = date.fromisoformat(announcement)
    except (TypeError, ValueError):
        target_day = None
    page_years = (target_day.year,) if target_day else (date.today().year,)
    if target_day and target_day.month == 1 and target_day.day <= max(1, max_day_diff):
        page_years = (target_day.year, target_day.year - 1)

    date_matched_entries: list[dict] = []
    for year in (years or page_years):
        for entry in _entries_for_year(year):
            if target_day and entry["published"]:
                try:
                    if abs((date.fromisoformat(entry["published"]) - target_day).days) > max_day_diff:
                        continue
                except ValueError:
                    continue
            date_matched_entries.append(entry)

    # Pass 1: Fast company-name match without fetching unrelated PDFs.
    for entry in date_matched_entries:
        if any(_matches(entry["company"], cname, ticker) for cname in candidate_names):
            try:
                text = _fetch_pdf_text(entry["url"])
            except Exception:
                continue
            return {
                "form": "SEC 12(k) order",
                "filed": entry["published"] or announcement,
                "url": entry["url"],
                "text": text,
                "company": entry["company"],
                "page_datetime": entry["datetime"],
            }

    # Pass 2: Issuer absent from live company_tickers.json (common for suspended foreign/OTC
    # issuers) — inspect the tiny set of same-window 12(k) PDFs for explicit ticker citation.
    for entry in date_matched_entries[:4]:
        try:
            text = _fetch_pdf_text(entry["url"])
        except Exception:
            continue
        if _pdf_mentions_ticker(text, ticker):
            return {
                "form": "SEC 12(k) order",
                "filed": entry["published"] or announcement,
                "url": entry["url"],
                "text": text,
                "company": entry["company"],
                "page_datetime": entry["datetime"],
            }
    return None
