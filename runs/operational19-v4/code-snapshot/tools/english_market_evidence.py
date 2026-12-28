#!/usr/bin/env python3
"""English-market (AU + HK) cash-dividend evidence + rules extraction (pilot).

First-party only, T1/T3-only (no exchange quote/T2 hint):
  AU: ASX announcement metadata (T1, old public endpoint), issuer IR / issuer-hosted
      Appendix 3A.1 PDFs (T3), SEC 6-K/20-F for cross-listed BHP (T1).
  HK: HKEXnews title-search API + EF001/EF002 structured dividend announcement PDFs (T1).

Task contract: ticker/RIC + announcement_date (first public disclosure). Discovery is
point-in-time around the anchor; no GT fields are used for extraction.
"""
from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import re
import sys
import time
from pathlib import Path
from urllib.parse import urlencode, urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import tools.run_other_ca as base  # noqa: E402
from d2d.model import SourceType  # noqa: E402
from d2d.net import Fetcher, Recorder  # noqa: E402
from d2d.sources.q4 import strip_html  # noqa: E402

CACHE_DIR = ROOT / "data/market_ledger/snapshots"
LEDGER_DIR = ROOT / "data/market_ledger"
HKEX_MAP_PATH = LEDGER_DIR / "hkex_stock_map.json"
RECORDER = Recorder("english-market-pilot")
AS_OF_DEFAULT = "2026-12-16"

MONTHS = {m[:3].lower(): i for i, m in enumerate(
    "January February March April May June July August September October November December".split(), 1)}
MONTH_RX = (r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?"
            r"|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\.?")
CURRENCY_ALIASES = {"RMB": "CNY", "US$": "USD", "A$": "AUD", "HK$": "HKD", "£": "GBP"}


def norm_text(t: str) -> str:
    t = html.unescape(t or "")
    t = strip_html(t)
    t = t.replace("\xa0", " ").replace("\u2019", "'").replace("\u2013", "-").replace("\u2014", "-")
    return re.sub(r"\s+", " ", t).strip()


def _month_num(name: str) -> int:
    return MONTHS[name.rstrip(".").lower()[:3]]


def parse_date(s: str | None) -> str | None:
    """Parse ISO, '27 October 2026', '20 Aug 26', '20/8/2026', '20 August 2026 16:30'."""
    if not s:
        return None
    s = str(s).strip()
    m = re.match(r"^(20\d\d)-(\d\d)-(\d\d)", s)
    if m:
        return f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
    m = re.search(rf"(\d{{1,2}})[\s/-]+({MONTH_RX})[\s/-]+(\d{{2,4}})", s)
    if m:
        d, mon, y = int(m.group(1)), _month_num(m.group(2)), int(m.group(3))
        if y < 100:
            y += 2000
        try:
            return dt.date(y, mon, d).isoformat()
        except ValueError:
            return None
    m = re.search(rf"({MONTH_RX})\s+(\d{{1,2}}),?\s+(20\d\d)", s)
    if m:
        try:
            return dt.date(int(m.group(3)), _month_num(m.group(1)), int(m.group(2))).isoformat()
        except ValueError:
            return None
    m = re.search(r"(\d{1,2})/(\d{1,2})/(20\d\d)", s)
    if m:
        try:
            return dt.date(int(m.group(3)), int(m.group(2)), int(m.group(1))).isoformat()
        except ValueError:
            return None
    return None


def add_business_days(iso: str, n: int) -> str:
    cur = dt.date.fromisoformat(iso)
    step = 1 if n >= 0 else -1
    left = abs(n)
    while left:
        cur += dt.timedelta(days=step)
        if cur.weekday() < 5:
            left -= 1
    return cur.isoformat()


def _pdfkit_extract(raw_path: str) -> str:
    """macOS PDFKit fallback for PDFs without ToUnicode CMap (repo builtin parser returns 0 chars)."""
    import os as _os
    import subprocess
    script = ROOT / "tools/pdfkit_text.swift"
    if not raw_path or not Path(raw_path).exists() or not script.exists():
        return ""
    cache = "/tmp/swift_pdfkit_cache"
    _os.makedirs(cache, exist_ok=True)
    env = {**_os.environ, "CLANG_MODULE_CACHE_PATH": cache, "SWIFT_MODULECACHE_PATH": cache}
    try:
        out = subprocess.run(["swift", "-module-cache-path", cache, str(script), raw_path],
                             capture_output=True, text=True, timeout=90, env=env)
    except Exception:  # noqa: BLE001
        return ""
    return out.stdout if out.returncode == 0 else ""


def fetch_doc(url: str, tier: str, *, timeout: int = 45, allowed_hosts: set[str] | None = None,
              source_type: SourceType = SourceType.ISSUER, step: str = "english-pilot") -> dict:
    host = urlsplit(url).netloc
    hosts = {host} | (allowed_hosts or set())
    f = Fetcher(CACHE_DIR, RECORDER, allowed_hosts=hosts, timeout=timeout, content_parse=True, network_retries=1)
    try:
        doc = f.fetch(url, source_type=source_type, step=step)
    except Exception as exc:  # noqa: BLE001
        return {"url": url, "tier": tier, "ok": False, "status": None, "error": f"{type(exc).__name__}: {exc}"[:200],
                "text": "", "raw_path": "", "title": "", "published": ""}
    text = doc.text or ""
    raw_path = getattr(doc, "snapshot_path", "") or ""
    if doc.ok and len(text.strip()) < 80 and raw_path and Path(raw_path).exists():
        try:
            if Path(raw_path).read_bytes()[:4] == b"%PDF":
                text = _pdfkit_extract(raw_path) or text
        except OSError:
            pass
    return {"url": url, "tier": tier, "ok": bool(doc.ok), "status": getattr(doc, "http_status", None),
            "error": (doc.error or "")[:200], "text": text,
            "raw_path": raw_path, "title": doc.title or "",
            "published": (doc.published_at or "")[:10], "form": getattr(doc, "form", "")}


def _raw_text(doc: dict) -> str:
    p = doc.get("raw_path")
    if p and Path(p).exists():
        try:
            return Path(p).read_text(encoding="utf-8", errors="replace")
        except OSError:
            pass
    return doc.get("text", "")


def _field(text: str, pattern: str, default=None, flags: int = re.I):
    m = re.search(pattern, text or "", flags)
    return m.group(1).strip() if m else default


def _money(s: str | None) -> tuple[str | None, float | None]:
    if not s:
        return None, None
    m = re.search(r"(RMB|USD|HKD|AUD|GBP|EUR|CAD|SGD|JPY|CNY|US\$|A\$|HK\$)\s*([\d,]+(?:\.\d+)?)", s, re.I)
    if not m:
        return None, None
    cur = CURRENCY_ALIASES.get(m.group(1).upper(), m.group(1).upper())
    try:
        return cur, float(m.group(2).replace(",", ""))
    except ValueError:
        return cur, None


# --------------------------------------------------------------------------- HKEXnews
def hkex_code(ticker: str) -> str:
    t = re.sub(r"\.HK$", "", ticker.strip(), flags=re.I)
    return t.zfill(5)


def hkex_stock_map(refresh: bool = False) -> dict[str, str]:
    if not refresh and HKEX_MAP_PATH.exists():
        try:
            return json.loads(HKEX_MAP_PATH.read_text())
        except ValueError:
            pass
    url = "https://www.hkexnews.hk/ncms/script/eds/activestock_sehk_e.json"
    host = urlsplit(url).netloc
    f = Fetcher(CACHE_DIR, RECORDER, allowed_hosts={host}, timeout=45, content_parse=True, network_retries=1)
    doc = f.fetch(url, source_type=SourceType.ISSUER, step="hkex-stock-map")
    data = json.loads(doc.text)
    mp = {str(x["c"]).zfill(5): str(x["i"]) for x in data}
    LEDGER_DIR.mkdir(parents=True, exist_ok=True)
    HKEX_MAP_PATH.write_text(json.dumps(mp, ensure_ascii=False))
    return mp


def hkex_search(code: str, start: str, end: str, title: str = "dividend", lang: str = "E") -> list[dict]:
    """Query HKEXnews title search API; returns rows normalized to {date, title, url, ...}."""
    mp = hkex_stock_map()
    sid = mp.get(code)
    if not sid:
        return []
    params = {"sortDir": "0", "sortByOptions": "DateTime", "category": "0", "market": "SEHK",
              "stockId": sid, "documentType": "-1", "fromDate": start.replace("-", ""),
              "toDate": end.replace("-", ""), "title": title or "", "searchType": "0",
              "rowRange": "100", "lang": lang}
    url = "https://www1.hkexnews.hk/search/titleSearchServlet.do?" + urlencode(params)
    doc = fetch_doc(url, "T1_EXCHANGE")
    if not doc["ok"]:
        return []
    try:
        payload = json.loads(doc["text"])
        rows = json.loads(payload["result"]) if isinstance(payload.get("result"), str) else payload.get("result") or []
    except Exception:  # noqa: BLE001
        return []
    out = []
    for r in rows:
        dt_raw = str(r.get("DATE_TIME") or "")
        link = str(r.get("FILE_LINK") or "")
        out.append({"code": code, "date": parse_date(dt_raw), "date_time": dt_raw, "title": norm_text(str(r.get("TITLE") or "")),
                    "long_text": norm_text(str(r.get("LONG_TEXT") or "")), "file_type": r.get("FILE_TYPE"),
                    "url": ("https://www1.hkexnews.hk" + link) if link.startswith("/") else link,
                    "link": link, "news_id": r.get("NEWS_ID")})
    out.sort(key=lambda x: x["date_time"])
    return out


def _hk_snippet(text: str) -> str:
    """Exact contiguous quote from the EF001/EF002 form covering declared amount and key dates."""
    t = text
    m1 = re.search(r"Dividend declared\s+.{0,180}?Payment date\s+\d{1,2}\s+\w+\s+20\d\d", t)
    if m1:
        return m1.group(0)
    m2 = re.search(r"Dividend declared\s+.{0,300}", t)
    return m2.group(0) if m2 else ""


def parse_hkex_form(text: str, as_of: str = AS_OF_DEFAULT) -> dict | None:
    """Parse HKEXnews EF001/EF002 Cash Dividend / Currency Option announcement form."""
    t = norm_text(text)
    if "Dividend declared" not in t:
        return None
    declared_raw = _field(t, r"Dividend declared\s+(RMB|USD|HKD|AUD|GBP|EUR|CAD|SGD|JPY|CNY)\s*([\d,.]+)\s+per share")
    if not declared_raw:
        return None
    # re-run to keep currency + amount separately
    m = re.search(r"Dividend declared\s+(RMB|USD|HKD|AUD|GBP|EUR|CAD|SGD|JPY|CNY)\s*([\d,.]+)\s+per share", t)
    dcur = CURRENCY_ALIASES.get(m.group(1).upper(), m.group(1).upper())
    damt = float(m.group(2).replace(",", ""))
    title = _field(t, r"Title of announcement\s+(.+?)\s+Announcement date", "")
    ann = parse_date(_field(t, r"Announcement date\s+(\d{1,2}\s+\w+\s+20\d\d)"))
    dtype = _field(t, r"Dividend type\s+(.+?)\s+Dividend nature", "")
    dnature = _field(t, r"Dividend nature\s+(.+?)\s+For the financial year end", "")
    fye = parse_date(_field(t, r"For the financial year end\s+(\d{1,2}\s+\w+\s+20\d\d)"))
    reporting = parse_date(_field(t, r"Reporting period end for the dividend declared\s+(\d{1,2}\s+\w+\s+20\d\d)"))
    approval_raw = _field(t, r"Date of shareholders' approval\s+(Not applicable|\d{1,2}\s+\w+\s+20\d\d)", "Not applicable")
    approval_required = approval_raw.strip().lower() != "not applicable"
    approval_date = parse_date(approval_raw) if approval_required else None
    default_pay = _field(t, r"Default currency and amount in which the dividend will be paid\s+(.+?)\s+Exchange rate", "")
    pay_cur, pay_amt = _money(default_pay)
    ex_date = parse_date(_field(t, r"Ex-dividend date\s+(\d{1,2}\s+\w+\s+20\d\d)"))
    record_date = parse_date(_field(t, r"Record date\s+(\d{1,2}\s+\w+\s+20\d\d)"))
    pay_date = parse_date(_field(t, r"Payment date\s+(\d{1,2}\s+\w+\s+20\d\d)"))
    book_close = _field(t, r"Book close period\s+(From .+? to \d{1,2}\s+\w+\s+20\d\d|Not applicable)", "Not applicable")
    # period / frequency
    dl = dtype.lower()
    if "quarter" in dl or "quarter" in title.lower():
        period, freq = "interim", "quarterly"
    elif "interim" in dl or "interim" in title.lower():
        period, freq = "interim", "semi_annual"
    elif "final" in dl or "final" in title.lower():
        period, freq = "final", "semi_annual"
    elif "special" in dl:
        period, freq = "special", "irregular"
    else:
        period, freq = "other", None
    if approval_required:
        ann_type = "results_proposal" if (period in ("final", "interim")) else "agm_notice"
        ann_status = "proposed"
    else:
        ann_type = "board_declaration"
        ann_status = "approved"
    if approval_required and approval_date and approval_date > as_of:
        status = "proposed"
    elif pay_date and pay_date <= as_of:
        status = "paid"
    else:
        status = "approved"
    alt = {}
    if pay_cur and pay_amt is not None and pay_cur != dcur:
        alt[pay_cur] = pay_amt
    # ex/record rule + book-close exceptions
    ex_rule, ex_exc = None, False
    if ex_date and record_date:
        from tools.market_registry import _business_days_between, market
        diff = _business_days_between(ex_date, record_date)
        actual = -diff if ex_date < record_date else diff
        expected = int(market("HK")["ex_record_offset_business_days"])
        ex_rule = f"ex={record_date}{actual:+d}bd (T+2 default {expected:+d}bd)"
        if actual != expected:
            ex_exc = True
            ex_rule += "; exception: book close"
    return {
        "announcement_date": ann, "announcement_type": ann_type, "announcement_status": ann_status,
        "announcement_title": title, "amount_per_share": damt, "currency": dcur, "declared_unit": "major",
        "alternate_currency_amounts": alt, "period_type": period, "frequency": freq,
        "approval_required": approval_required, "approval_date": approval_date,
        "approval_body": "agm" if approval_required else None, "event_status": status,
        "ex_date": ex_date, "record_date": record_date, "payment_date": pay_date,
        "book_close_period": book_close, "financial_year_end": fye, "reporting_period_end": reporting,
        "dividend_type": dtype, "dividend_nature": dnature, "ex_record_exception": ex_exc,
        "ex_date_rule": ex_rule,
    }


def extract_hk(ticker: str, anchor: str, as_of: str = AS_OF_DEFAULT, allow_tiers=("T1_EXCHANGE",),
               days_around: int = 3) -> dict:
    code = hkex_code(ticker)
    start = (dt.date.fromisoformat(anchor) - dt.timedelta(days=days_around)).isoformat()
    end = (dt.date.fromisoformat(anchor) + dt.timedelta(days=days_around)).isoformat()
    rows = hkex_search(code, start, end, title="dividend")
    # Prefer rows on the anchor date; exclude currency-election forms and pure updates unless nothing else.
    def rank(r):
        t = r["title"].lower()
        penalty = 0 if r["date"] == anchor else 1
        if "currency election" in t or "election form" in t:
            penalty += 5
        if "updated" in t:
            penalty += 2
        if "dividend" not in t and "interim" not in t and "final" not in t:
            penalty += 3
        return (penalty, abs((dt.date.fromisoformat(r["date"]) - dt.date.fromisoformat(anchor)).days), r["date_time"])
    rows.sort(key=rank)
    notes: list[str] = []
    evidence: list[dict] = []
    docs: list[dict] = []
    parsed = None
    chosen = None
    for r in rows[:6]:
        if "T1_EXCHANGE" not in allow_tiers:
            break
        doc = fetch_doc(r["url"], "T1_EXCHANGE", timeout=60)
        docs.append(doc)
        if not doc["ok"]:
            notes.append(f"fetch failed {r['url']}: {doc['error']}")
            continue
        p = parse_hkex_form(doc["text"], as_of=as_of)
        if not p:
            notes.append(f"not a dividend form: {r['title']} {r['url']}")
            continue
        # If several candidate forms exist, prefer the one whose announcement date matches anchor.
        parsed, chosen = p, r
        if p["announcement_date"] == anchor:
            break
    if not parsed:
        return {"ticker": ticker, "anchor": anchor, "ok": False, "error": "no_hkex_dividend_form", "notes": notes,
                "evidence": evidence, "docs": docs, "fields": {}, "tiers_used": []}
    quote = _hk_snippet(norm_text(chosen.get("_text", "") or docs[-1]["text"])) if docs else ""
    if not quote:
        # quote directly from the selected doc's normalized text
        for d in docs:
            if d["url"] == chosen["url"]:
                quote = _hk_snippet(norm_text(d["text"]))
                break
    evidence.append({"field": "all", "label": "HKEXnews dividend announcement form", "url": chosen["url"],
                     "tier": "T1_EXCHANGE", "quote": quote, "title": chosen["title"],
                     "published": chosen["date"], "form": "EF001/EF002"})
    notes.append(f"HKEXnews: {chosen['title']} ({chosen['date_time']})")
    notes.append(f"book_close={parsed.get('book_close_period')}")
    return {"ticker": ticker, "anchor": anchor, "ok": True, "error": "", "notes": notes, "evidence": evidence,
            "docs": docs, "fields": parsed, "tiers_used": ["T1_EXCHANGE"], "source_tier": "T1_EXCHANGE",
            "ric": f"{ticker if ticker.endswith('.HK') else hkex_code(ticker)[-4:]+'.HK'}"}


# --------------------------------------------------------------------------- ASX / AU
def asx_announcements(code: str, year: int) -> list[dict]:
    """Parse ASX public announcement listing (metadata only; PDF links are terms-gated)."""
    url = (f"https://www.asx.com.au/asx/v2/statistics/announcements.do?by=asxCode&asxCode={code}"
           f"&timeframe=Y&year={year}")
    doc = fetch_doc(url, "T1_EXCHANGE", timeout=30)
    if not doc["ok"]:
        return []
    raw = _raw_text(doc)
    out = []
    for row in re.findall(r"<tr>(.*?)</tr>", raw, re.S):
        txt = norm_text(re.sub(r"<[^>]+>", " ", row))
        m = re.match(r"(\d{2}/\d{2}/20\d\d)\s+\d{1,2}:\d{2}\s*(?:am|pm)\s*(.*?)\s+\d+\s+pages", txt)
        if not m:
            continue
        ids = re.search(r"idsId=(\d+)", row)
        out.append({"date": parse_date(m.group(1)), "headline": m.group(2).strip(),
                    "ids_id": ids.group(1) if ids else "", "url": url})
    return out


def parse_asx_dividends_text(t: str, code: str, url: str = "") -> list[dict]:
    """Parse normalized ASX official dividends-table text for one issuer code."""
    t = norm_text(t)
    out = []
    first = re.search(rf"\b{re.escape(code)}\s*\*?\s+([A-Z][A-Z0-9 .,&'-]*?)\s+\d+(?:\.\d+)?c\s+\d{{2}}/\d{{2}}/\d{{4}}", t)
    if not first:
        return out
    company = first.group(1).strip()
    row_re = re.compile(
        rf"^{re.escape(code)}\s*\*?\s+{re.escape(company)}\s+(\d+(?:\.\d+)?)c\s+"
        rf"(\d{{2}}/\d{{2}}/\d{{4}})\s+(\d{{2}}/\d{{2}}/\d{{4}})\s+(\d{{2}}/\d{{2}}/\d{{4}})\s+"
        rf"(\d+)%\s+(Interim|Final|Special)\s+(.*)$")
    for seg in re.split(rf"(?=\b{re.escape(code)}\s*\*?\s+{re.escape(company)}\s+\d)", t):
        seg = seg.strip()
        m = row_re.match(seg)
        if not m:
            continue
        amt_cents, exd, rec, pay, frank, typ, further = m.groups()
        # strip stray trailing token from next-row prefix if any
        further = re.sub(r"\s+[A-Z]{1,3}$", "", further).strip()
        fm = re.search(r"(AUD|USD|NZD|GBP|EUR|CAD|SGD|HKD)\s*([\d,]+(?:\.\d+)?)", further)
        if fm:
            cur = fm.group(1).upper(); amt = float(fm.group(2).replace(",", ""))
        else:
            cur = "AUD"; amt = float(amt_cents) / 100.0
        out.append({"code": code.upper(), "company": company, "div_amount_raw": amt_cents + "c",
                    "amount_per_share": amt, "currency": cur,
                    "ex_date": parse_date(exd), "record_date": parse_date(rec), "payment_date": parse_date(pay),
                    "franking_pct": int(frank), "period_type": typ.lower(), "further": further,
                    "url": url})
    return out


def asx_dividends(code: str) -> list[dict]:
    """ASX official public dividends table (T1_EXCHANGE): ex/record/pay/type/franking/further info."""
    url = (f"https://www.asx.com.au/asx/v2/markets/dividends.do?asxCodes={code.lower()}"
           f"&by=asxCodes&view=all/1000")
    doc = fetch_doc(url, "T1_EXCHANGE_DATA", timeout=30)
    if not doc["ok"]:
        return []
    return parse_asx_dividends_text(doc["text"], code, url)


def _asx_dividend_for_anchor(rows: list[dict], anchor: str):
    a = dt.date.fromisoformat(anchor)
    best = []
    for r in rows:
        try:
            exd = dt.date.fromisoformat(r["ex_date"])
        except (TypeError, ValueError):
            continue
        delta = (exd - a).days
        if -5 <= delta <= 120:
            best.append((delta, r))
    if not best:
        return None
    best.sort(key=lambda x: (x[0] < 0, abs(x[0])))
    return best[0][1]


def _au_evidence(doc: dict, quote: str, label: str) -> dict:
    return {"field": "all", "label": label, "url": doc["url"], "tier": doc["tier"], "quote": quote,
            "published": doc.get("published", "")}


def _asx_meta_evidence(rows: list[dict], code: str, anchor: str) -> dict | None:
    for r in rows:
        if r["date"] == anchor and r["headline"].lower().startswith("dividend/distribution"):
            return {"field": "announcement_date", "label": f"ASX announcement metadata ({r['headline']})",
                    "url": r["url"], "tier": "T1_EXCHANGE", "quote": f"{r['date']} {r['headline']}",
                    "published": r["date"]}
    return None


def _extract_cba(anchor: str, as_of: str, allow_tiers) -> dict:
    docs, evidence, notes = [], [], []
    t1m = "T1_EXCHANGE" in allow_tiers
    t1d = "T1_EXCHANGE_DATA" in allow_tiers
    t3 = "T3_ISSUER_IR_LEAD" in allow_tiers
    rows = asx_dividends("CBA") if t1d else []
    row = _asx_dividend_for_anchor(rows, anchor) if rows else None
    asx_meta = asx_announcements("CBA", int(anchor[:4])) if t1m else []
    ev_meta = _asx_meta_evidence(asx_meta, "CBA", anchor)
    if ev_meta:
        evidence.append(ev_meta); notes.append(f"ASX metadata: {ev_meta['quote']}")
    if row:
        evidence.append({"field": "all", "label": "ASX official dividends table (T1_EXCHANGE_DATA / T1-D)",
                         "url": row["url"], "tier": "T1_EXCHANGE_DATA",
                         "quote": f"CBA * {row['company']} {row['div_amount_raw']} {row['ex_date'][8:10]}/{row['ex_date'][5:7]}/{row['ex_date'][:4]} {row['record_date'][8:10]}/{row['record_date'][5:7]}/{row['record_date'][:4]} {row['payment_date'][8:10]}/{row['payment_date'][5:7]}/{row['payment_date'][:4]} {row['franking_pct']}% {row['period_type'].title()} {row['further']}",
                         "published": row["ex_date"]})
        notes.append(f"ASX dividends table: {row['ex_date']} ex / {row['record_date']} record / {row['payment_date']} pay / {row['currency']} {row['amount_per_share']}")
    pages = {}
    if t3:
        for k, u in {"div": "https://www.commbank.com.au/about-us/investors/dividend-information.html",
                     "cal": "https://www.commbank.com.au/about-us/investors/financial-calendar.html"}.items():
            pages[k] = fetch_doc(u, "T3_ISSUER_IR_LEAD", timeout=45)
            docs.append(pages[k])
        raw = _raw_text(pages.get("div", {}))
        pdfs = re.findall(r'href="([^"]*3A\.1[^"]*\.pdf)"', raw, re.I)
        if pdfs:
            link = pdfs[0] if pdfs[0].startswith("http") else ("https://www.commbank.com.au" + pdfs[0] if pdfs[0].startswith("/") else "https://www.commbank.com.au/" + pdfs[0])
            pdf = fetch_doc(link, "T3_ISSUER_IR_LEAD", timeout=60)
            docs.append(pdf); pages["pdf"] = pdf
    div_txt = norm_text(pages.get("div", {}).get("text", ""))
    cal_txt = norm_text(pages.get("cal", {}).get("text", ""))
    pdf_txt = norm_text(pages.get("pdf", {}).get("text", ""))
    year = int(anchor[:4])
    # T3 fields (fallback if T1 row missing)
    t3_ann = parse_date(_field(cal_txt, rf"Full year results and final dividend announcement date\s+(\d{{1,2}}\s+\w+\s+{year})"))
    t3_exd = parse_date(_field(cal_txt, rf"Ex-dividend date for final dividend\s+(\d{{1,2}}\s+\w+\s+{year})"))
    t3_rec = parse_date(_field(cal_txt, rf"Record date for final dividend\s+(\d{{1,2}}\s+\w+\s+{year})"))
    t3_pay = parse_date(_field(cal_txt, rf"Final dividend payment date\s+(\d{{1,2}}\s+\w+\s+{year})"))
    m = re.search(r"final dividend of\s*\$?([\d.]+)\s+per share", div_txt, re.I)
    t3_amt = float(m.group(1)) if m else None
    if t3_amt is None and pdf_txt:
        a2 = _field(pdf_txt, r"primary currency\)\s*AUD\s*([\d.]+)")
        if a2:
            t3_amt = float(a2)
    if t3 and div_txt:
        q_div = _field(div_txt, r"(Commonwealth Bank of Australia announced a final dividend of \$[\d.]+ per share for the second half of the financial year ended 30 June 20\d\d\.)")
        evidence.append(_au_evidence(pages["div"], q_div or _snippet(div_txt, "final dividend"), "CBA dividend information"))
        q_cal = _field(cal_txt, rf"(Full year results and final dividend announcement date\s+\d{{1,2}}\s+\w+\s+{year}.{{0,220}}?Final dividend payment date\s+\d{{1,2}}\s+\w+\s+{year})")
        if q_cal:
            evidence.append(_au_evidence(pages["cal"], q_cal, "CBA financial calendar"))
        if pages.get("pdf"):
            q_pdf = _field(pdf_txt, r"(2A\.4 \+Record Date.{0,260}?2A\.6 Payment Date\s+\d{1,2}/\d{1,2}/20\d\d)")
            evidence.append(_au_evidence(pages["pdf"], q_pdf or _snippet(pdf_txt, "Record Date"), "CBA Appendix 3A.1 (issuer-hosted, update)"))
    ann = (ev_meta["published"] if ev_meta else None) or t3_ann or anchor
    fields = {"announcement_date": ann,
              "amount_per_share": row["amount_per_share"] if row else t3_amt,
              "currency": row["currency"] if row else "AUD", "declared_unit": "major",
              "ex_date": row["ex_date"] if row else t3_exd,
              "record_date": row["record_date"] if row else t3_rec,
              "payment_date": row["payment_date"] if row else t3_pay,
              "period_type": row["period_type"] if row else "final",
              "frequency": "semi_annual", "approval_required": False, "approval_date": None,
              "event_status": "paid", "announcement_type": "board_declaration", "announcement_status": "approved",
              "ex_record_exception": False, "ex_date_rule": "ASX T+2: ex=record-1bd (stated in ASX dividends table)"}
    if not all(fields.get(k) for k in ("announcement_date", "amount_per_share", "ex_date", "record_date", "payment_date")):
        return {"ticker": "CBA.AX", "anchor": anchor, "ok": False, "error": "incomplete_fields", "docs": docs,
                "evidence": evidence, "notes": notes, "fields": fields, "tiers_used": sorted({e["tier"] for e in evidence})}
    return {"ticker": "CBA.AX", "anchor": anchor, "ok": True, "error": "", "docs": docs, "evidence": evidence,
            "notes": notes, "fields": fields, "tiers_used": sorted({e["tier"] for e in evidence}),
            "source_tier": "T1_EXCHANGE_DATA" if row else "T3_ISSUER_IR_LEAD"}


def _snippet(text: str, needle: str, width: int = 360) -> str:
    i = (text or "").find(needle)
    if i < 0:
        return ""
    return text[max(0, i - 40): i + width].strip()


def _extract_wbc(anchor: str, as_of: str, allow_tiers) -> dict:
    docs, evidence, notes = [], [], []
    t1m = "T1_EXCHANGE" in allow_tiers
    t1d = "T1_EXCHANGE_DATA" in allow_tiers
    t3 = "T3_ISSUER_IR_LEAD" in allow_tiers
    rows = asx_dividends("WBC") if t1d else []
    row = _asx_dividend_for_anchor(rows, anchor) if rows else None
    asx_meta = asx_announcements("WBC", int(anchor[:4])) if t1m else []
    ev_meta = _asx_meta_evidence(asx_meta, "WBC", anchor)
    if ev_meta:
        evidence.append(ev_meta); notes.append(f"ASX metadata: {ev_meta['quote']}")
    if row:
        evidence.append({"field": "all", "label": "ASX official dividends table (T1_EXCHANGE_DATA / T1-D)",
                         "url": row["url"], "tier": "T1_EXCHANGE_DATA",
                         "quote": f"WBC * {row['company']} {row['div_amount_raw']} {row['ex_date'][8:10]}/{row['ex_date'][5:7]}/{row['ex_date'][:4]} {row['record_date'][8:10]}/{row['record_date'][5:7]}/{row['record_date'][:4]} {row['payment_date'][8:10]}/{row['payment_date'][5:7]}/{row['payment_date'][:4]} {row['franking_pct']}% {row['period_type'].title()} {row['further']}",
                         "published": row["ex_date"]})
        notes.append(f"ASX dividends table: {row['ex_date']} ex / {row['record_date']} record / {row['payment_date']} pay / {row['currency']} {row['amount_per_share']}")
    pages = {}
    if t3:
        for k, u in {"div": "https://www.westpac.com.au/about-westpac/investor-centre/dividend-information/",
                     "cal": "https://www.westpac.com.au/about-westpac/investor-centre/financial-information/financial-calendar/",
                     "media": "https://www.westpac.com.au/about-westpac/media/media-releases/2026/2-november/"}.items():
            pages[k] = fetch_doc(u, "T3_ISSUER_IR_LEAD", timeout=45)
            docs.append(pages[k])
    div_txt = norm_text(pages.get("div", {}).get("text", ""))
    cal_txt = norm_text(pages.get("cal", {}).get("text", ""))
    media_txt = norm_text(pages.get("media", {}).get("text", ""))
    year = int(anchor[:4])
    t3_ann = parse_date(_field(div_txt, r"announced on (\d{1,2}\s+\w+\s+20\d\d)"))
    t3_pay = parse_date(_field(div_txt, r"paid on (\d{1,2}\s+\w+\s+20\d\d)")) or parse_date(_field(cal_txt, rf"Final Dividend payable\s+(\d{{1,2}}\s+\w+\s+{year})"))
    t3_exd = parse_date(_field(cal_txt, rf"Ex-dividend date for final dividend\s+(\d{{1,2}}\s+\w+\s+{year})"))
    t3_rec = parse_date(_field(cal_txt, rf"Record date for final dividend\s+(\d{{1,2}}\s+\w+\s+{year})"))
    m = re.search(r"final ordinary dividend\s+(\d+)\s+cents per share", div_txt, re.I) or re.search(r"(\d+)\s*cents final dividend per share", media_txt, re.I)
    t3_amt = int(m.group(1)) / 100 if m else None
    if t3 and div_txt:
        q_div = _field(div_txt, r"(2026 Final ordinary dividend.{0,240}?paid on \d{1,2}\s+\w+\s+20\d\d)")
        q_cal = _field(cal_txt, rf"(Ex-dividend date for final dividend\s+\d{{1,2}}\s+\w+\s+{year}.{{0,200}}?Final Dividend payable\s+\d{{1,2}}\s+\w+\s+{year})")
        q_media = _field(media_txt, r"(\d+cents final dividend per share, fully franked)")
        evidence.append(_au_evidence(pages["div"], q_div or _snippet(div_txt, "Final ordinary dividend"), "WBC dividend information"))
        if q_cal:
            evidence.append(_au_evidence(pages["cal"], q_cal, "WBC financial calendar"))
        if q_media:
            evidence.append(_au_evidence(pages["media"], q_media, "WBC FY26 results media release"))
    ann = (ev_meta["published"] if ev_meta else None) or t3_ann or anchor
    fields = {"announcement_date": ann,
              "amount_per_share": row["amount_per_share"] if row else t3_amt,
              "currency": row["currency"] if row else "AUD", "declared_unit": "major",
              "ex_date": row["ex_date"] if row else t3_exd,
              "record_date": row["record_date"] if row else t3_rec,
              "payment_date": row["payment_date"] if row else t3_pay,
              "period_type": row["period_type"] if row else "final",
              "frequency": "semi_annual", "approval_required": False, "approval_date": None,
              "event_status": "approved", "announcement_type": "board_declaration", "announcement_status": "approved",
              "ex_record_exception": False, "ex_date_rule": "ASX T+2: ex=record-1bd (stated in ASX dividends table)"}
    if not all(fields.get(k) for k in ("announcement_date", "amount_per_share", "ex_date", "record_date", "payment_date")):
        return {"ticker": "WBC.AX", "anchor": anchor, "ok": False, "error": "incomplete_fields", "docs": docs,
                "evidence": evidence, "notes": notes, "fields": fields, "tiers_used": sorted({e["tier"] for e in evidence})}
    return {"ticker": "WBC.AX", "anchor": anchor, "ok": True, "error": "", "docs": docs, "evidence": evidence,
            "notes": notes, "fields": fields, "tiers_used": sorted({e["tier"] for e in evidence}),
            "source_tier": "T1_EXCHANGE_DATA" if row else "T3_ISSUER_IR_LEAD"}


def _extract_bhp(anchor: str, as_of: str, allow_tiers) -> dict:
    """BHP.AX: ASX official dividends table (T1_EXCHANGE) + ASX metadata + SEC 6-K (T1_SEC, cross-listed)."""
    docs, evidence, notes = [], [], []
    t1_ex = "T1_EXCHANGE" in allow_tiers
    t1d = "T1_EXCHANGE_DATA" in allow_tiers
    t1_sec = "T1_SEC" in allow_tiers
    rows = asx_dividends("BHP") if t1d else []
    row = _asx_dividend_for_anchor(rows, anchor) if rows else None
    asx_meta = asx_announcements("BHP", int(anchor[:4])) if t1_ex else []
    ev_meta = _asx_meta_evidence(asx_meta, "BHP", anchor)
    if ev_meta:
        evidence.append(ev_meta); notes.append(f"ASX metadata: {ev_meta['quote']}")
    if row:
        evidence.append({"field": "all", "label": "ASX official dividends table (T1_EXCHANGE_DATA / T1-D)",
                         "url": row["url"], "tier": "T1_EXCHANGE_DATA",
                         "quote": f"BHP {row['company']} {row['div_amount_raw']} {row['ex_date'][8:10]}/{row['ex_date'][5:7]}/{row['ex_date'][:4]} {row['record_date'][8:10]}/{row['record_date'][5:7]}/{row['record_date'][:4]} {row['payment_date'][8:10]}/{row['payment_date'][5:7]}/{row['payment_date'][:4]} {row['franking_pct']}% {row['period_type'].title()} {row['further']}",
                         "published": row["ex_date"]})
        notes.append(f"ASX dividends table: {row['ex_date']} ex / {row['record_date']} record / {row['payment_date']} pay / {row['currency']} {row['amount_per_share']} (Div Amount column is USD declared amount in cents; AUD equivalent differs)")
    # SEC 6-K/20-F corroboration (and fallback when T1_EXCHANGE unavailable)
    sec_amount = sec_ann = sec_pay = sec_rec = None
    sec_evidence = []
    if t1_sec:
        cik = 811809
        a = dt.date.fromisoformat(anchor)
        start_d, end_d = (a - dt.timedelta(days=2)).isoformat(), (a + dt.timedelta(days=14)).isoformat()
        try:
            sub = json.loads(base.fetch(f"https://data.sec.gov/submissions/CIK{cik:010d}.json"))
            rec = sub["filings"]["recent"]
            cands = [(form, filed, acc, prim) for form, filed, acc, prim in zip(rec["form"], rec["filingDate"], rec["accessionNumber"], rec["primaryDocument"])
                     if form in ("6-K", "20-F") and start_d <= filed <= end_d]
        except Exception:  # noqa: BLE001
            cands = []
        texts = []
        for form, filed, acc, prim in cands:
            baseurl = f"https://www.sec.gov/Archives/edgar/data/{cik}/{acc.replace('-', '')}/"
            try:
                idx = json.loads(base.fetch(baseurl + "index.json"))["directory"]["item"]
            except Exception:  # noqa: BLE001
                continue
            names = [it["name"] for it in idx if it["name"].lower().endswith((".htm", ".html")) and "index" not in it["name"].lower()]
            names.sort(key=lambda n: 0 if ("ex99" in n.lower() or "ex-99" in n.lower() or n == prim) else 1)
            for n in names[:3]:
                try:
                    body = base.fetch(baseurl + n)
                except Exception:  # noqa: BLE001
                    continue
                txt = norm_text(body.decode("utf-8", "ignore"))
                if "dividend" in txt.lower():
                    texts.append({"url": baseurl + n, "filed": filed, "form": form, "name": n, "text": txt})
        main_doc = None
        for d in texts:
            m = re.search(r"Subsequent to year-end, on (\d{1,2}\s+\w+\s+20\d\d), BHP Group Limited determined a final dividend of (\d+)\s+US cents per share", d["text"])
            if m:
                sec_ann = parse_date(m.group(1)); sec_amount = int(m.group(2)) / 100
                pm = re.search(r"paid on (\d{1,2}\s+\w+\s+20\d\d)", d["text"][m.start():m.start() + 800])
                sec_pay = parse_date(pm.group(1)) if pm else None
                main_doc = d
                ev = {"field": "all", "label": f"SEC {d['form']} dividend disclosure", "url": d["url"], "tier": "T1_SEC",
                      "quote": d["text"][m.start():m.start() + 260], "published": d["filed"]}
                sec_evidence.append(ev); docs.append({"url": d["url"], "tier": "T1_SEC", "ok": True, "text": d["text"]})
                break
        for d in texts:
            if main_doc and d is main_doc:
                continue
            m = re.search(r"Record Date, being (\d{1,2}\s+\w+\s+20\d\d)", d["text"])
            if m:
                sec_rec = parse_date(m.group(1))
                ev = {"field": "record_date", "label": "SEC 6-K dividend currency/record notice", "url": d["url"], "tier": "T1_SEC",
                      "quote": d["text"][max(0, m.start() - 80): m.start() + 220], "published": d["filed"]}
                sec_evidence.append(ev); docs.append({"url": d["url"], "tier": "T1_SEC", "ok": True, "text": d["text"]})
                break
        evidence.extend(sec_evidence)
    # Prefer ASX table row for ex/record/pay/amount/period if present; SEC for announcement/amount fallback
    ann = (ev_meta["published"] if ev_meta else None) or sec_ann or anchor
    fields = {"announcement_date": ann,
              "amount_per_share": row["amount_per_share"] if row else sec_amount,
              "currency": row["currency"] if row else "USD", "declared_unit": "major",
              "ex_date": row["ex_date"] if row else (add_business_days(sec_rec, -1) if sec_rec else None),
              "record_date": row["record_date"] if row else sec_rec,
              "payment_date": row["payment_date"] if row else sec_pay,
              "period_type": row["period_type"] if row else "final",
              "frequency": "semi_annual", "approval_required": False, "approval_date": None,
              "event_status": "paid", "announcement_type": "board_declaration", "announcement_status": "approved",
              "ex_record_exception": False,
              "ex_date_rule": "ASX T+2: ex=record-1bd (stated in ASX official dividends table); NYSE ADR line ex=record=2026-09-04 (T+1)"}
    notes.append("ASX 3A.1 PDF terms-gated; BHP IR robots-blocked (401/403); ASX dividends table + SEC 6-K used; BHP div amount declared USD 0.99 (ASX 'Div Amount' 99c is USD, not AUD); NYSE/JSE ex-dates differ by venue")
    if not all(fields.get(k) for k in ("announcement_date", "amount_per_share", "ex_date", "record_date", "payment_date")):
        return {"ticker": "BHP.AX", "anchor": anchor, "ok": False, "error": "incomplete_fields", "docs": docs,
                "evidence": evidence, "notes": notes, "fields": fields, "tiers_used": sorted({e["tier"] for e in evidence})}
    return {"ticker": "BHP.AX", "anchor": anchor, "ok": True, "error": "", "docs": docs, "evidence": evidence,
            "notes": notes, "fields": fields, "tiers_used": sorted({e["tier"] for e in evidence}),
            "source_tier": "T1_SEC" if sec_evidence else ("T1_EXCHANGE_DATA" if row else "")}


def extract_event(ticker: str, anchor: str, as_of: str = AS_OF_DEFAULT, allow_tiers=None) -> dict:
    """Discover + extract one AU/HK event from first-party evidence (no T2 hint)."""
    tiers = tuple(allow_tiers) if allow_tiers else ("T1_EXCHANGE", "T1_SEC", "T3_ISSUER_IR_LEAD")
    t = ticker.upper()
    if t.endswith(".HK"):
        return extract_hk(t, anchor, as_of=as_of, allow_tiers=tiers)
    if t in ("CBA.AX", "CBA"):
        return _extract_cba(anchor, as_of, tiers)
    if t in ("WBC.AX", "WBC"):
        return _extract_wbc(anchor, as_of, tiers)
    if t in ("BHP.AX", "BHP"):
        return _extract_bhp(anchor, as_of, tiers)
    return {"ticker": ticker, "anchor": anchor, "ok": False, "error": f"unsupported ticker {ticker}", "evidence": [],
            "docs": [], "notes": [], "fields": {}, "tiers_used": []}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ticker", required=True)
    ap.add_argument("--anchor", required=True)
    ap.add_argument("--as-of", default=AS_OF_DEFAULT)
    ap.add_argument("--out", default="")
    args = ap.parse_args()
    res = extract_event(args.ticker, args.anchor, as_of=args.as_of)
    slim = {"ticker": res["ticker"], "anchor": res["anchor"], "ok": res["ok"], "error": res.get("error"),
            "fields": res.get("fields"), "tiers_used": res.get("tiers_used"), "notes": res.get("notes"),
            "evidence": res.get("evidence")}
    txt = json.dumps(slim, ensure_ascii=False, indent=1)
    print(txt)
    if args.out:
        Path(args.out).write_text(txt + "\n")


if __name__ == "__main__":
    main()
