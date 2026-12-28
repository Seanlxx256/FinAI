#!/usr/bin/env python3
"""Canada pilot: collect first-party dividend evidence + draft GT for the 20-name list.

Sources: T2 TMX GraphQL (quote: current amount / ex / pay / website),
T3 issuer Q4 feeds (when detected), T1 SEC filings for cross-listed issuers
(6-K/8-K/40-F press releases). No aggregators/archives. Emits JSONL + report.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import html
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import tools.run_other_ca as base  # noqa: E402
from tools.canada_ir_probe import tmx_quote  # noqa: E402
from d2d.sources.q4 import dividend_fields, strip_html  # noqa: E402

TICKERS = "RY TD ENB CNR CP BCE T SU CNQ BMO BNS CM MFC TRP CVE PPL FTS EMA WCN ATD".split()
# TSX tickers whose US SEC ticker differs: CNR (TSX) = CNI (US); T (Telus) = TU (US, not AT&T T).
SEC_TICKER_OVERRIDE = {"CNR": "CNI", "T": "TU", "PPL": "PBA", "ABX": "B", "CCO": "CCJ", "RCI.B": "RCI", "GIB.A": "GIB"}
MONTHS = {m[:3].lower(): i for i, m in enumerate(
    "January February March April May June July August September October November December".split(), 1)}
MONTH_RX = (r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?"
            r"|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\.?")
DATE_RX = re.compile(rf"({MONTH_RX})\s+(\d{{1,2}}),?\s+(20\d\d)", re.I)
PAY_RX = re.compile(
    r"(?:payable(?:\s+on)?|"
    r"paid\s+(?:on|or\s+about|on\s+or\s+about|on\s+or\s+after|by)|"
    r"will\s+be\s+paid\s+(?:on|or\s+about|on\s+or\s+about|on\s+or\s+after|by)|"
    r"to\s+be\s+paid\s+(?:on|or\s+about|on\s+or\s+about|on\s+or\s+after|by)|"
    r"payment\s+date|pay\s+date|"
    r"distributed\s+(?:on|or\s+about|on\s+or\s+about)|distribution\s+date)"
    r"\b[^.;]{0,90}?(" + MONTH_RX + r"\s+\d{1,2},?\s+20\d\d)", re.I)
CENTS_RX = re.compile(r"(\d+(?:\.\d+)?)\s*(?:cents?|¢)\s+per\s+(?:common\s+|ordinary\s+)?share", re.I)
REC_RX = re.compile(r"(?:shareholders|holders)\s+of\s+record\b[^.;]{0,80}?(" + MONTH_RX + r"\s+\d{1,2},?\s+20\d\d)|\brecord\s+date\b[^.;]{0,80}?(" + MONTH_RX + r"\s+\d{1,2},?\s+20\d\d)", re.I)
AMT_RX = re.compile(
    r"\$\s?(\d+(?:\.\d+)?)\s*\)?\s*(?:per\s+(?:(?:fully\s+paid|paid-up|common|ordinary|class\s+[a-z])\s+)*share|"
    r"per\s+(?:common\s+|ordinary\s+)?share|a\s+share)", re.I)
DOLLAR_RX = re.compile(r"(?:C\$|\$)\s?(\d+(?:\.\d+)?)")
EX_RX = re.compile(r"(?:ex[- ]dividend\s+date|ex[- ]date)(?:\s+is|\s+of|:)?\s*(" + MONTH_RX + r"\s+\d{1,2},?\s+20\d\d)", re.I)


def norm_text(t: str) -> str:
    t = html.unescape(t or "")
    t = strip_html(t)
    t = t.replace("\xa0", " ").replace("&#149;", " * ")
    return re.sub(r"\s+", " ", t)


def d(s: str) -> dt.date | None:
    m = DATE_RX.search(s or "")
    if not m:
        return None
    try:
        return dt.date(int(m.group(3)), MONTHS[m.group(1).rstrip(".").lower()[:3]], int(m.group(2)))
    except (KeyError, ValueError):
        return None


def dates_iso(s: str) -> str | None:
    v = d(s)
    return v.isoformat() if v else None


def iso_date(s: str | None) -> dt.date | None:
    try:
        return dt.date.fromisoformat(str(s)[:10])
    except (TypeError, ValueError):
        return None


def infer_currency(text: str, sentence: str = "") -> str | None:
    """Infer declared dividend currency from explicit markers near the amount/sentence.

    Returns "USD"/"CAD", or None when the document does not state it (caller may default to CAD).
    """
    sent = sentence or ""
    head = (text or "")[:12000]
    if re.search(r"US\$|USD|U\.S\.\s*dollars?|U\.S\.\s*per\b|United States dollars", sent, re.I):
        return "USD"
    if re.search(r"C\$|CAD|Canadian\s+dollars?", sent, re.I):
        return "CAD"
    # Press releases often state the convention once (e.g. "All amounts expressed in U.S. dollars")
    if re.search(r"U\.?S\.?\s*dollars|United States dollars|US\$|USD", head, re.I) and not re.search(r"Canadian\s+dollars|C\$|CAD", head, re.I):
        return "USD"
    if re.search(r"Canadian\s+dollars|C\$|CAD", head, re.I) and not re.search(r"U\.?S\.?\s*dollars|United States dollars|US\$|USD", head, re.I):
        return "CAD"
    # Full-document fallback for financial statements ("In thousands of U.S. dollars", "millions of Canadian dollars")
    if re.search(r"(?:in|amounts in)[^.]{0,40}U\.?S\.?\s*dollars|United States dollars", text or "", re.I) and not re.search(r"Canadian\s+dollars", text or "", re.I):
        return "USD"
    if re.search(r"Canadian\s+dollars", text or "", re.I) and not re.search(r"U\.?S\.?\s*dollars|United States dollars", text or "", re.I):
        return "CAD"
    return None


def declared_date_in_sentence(sentence: str) -> str | None:
    """Explicit declaration date inside a dividend sentence ('declared ... on October 22, 2026')."""
    # Only an explicit "declared ... on <date>" (or "as of"), and never the payable/record
    # date later in the same sentence (BCE/CVE: "declared ... payable on January 15, 2027").
    m = re.search(
        r"(?:declared?|declaration|announced)\b"
        r"(?:(?!payable|paid|record|to\s+shareholders|to\s+holders|distributed).){0,120}?"
        r"\b(?:on|as\s+of)\s+(" + MONTH_RX + r"\s+\d{1,2},?\s+20\d\d)",
        sentence or "", re.I)
    return dates_iso(m.group(1)) if m else None


def parse_dividend(text: str, tmx: dict) -> dict | None:
    """Find the common-share dividend sentence matching the TMX current amount."""
    txt = norm_text(text)
    tmx_amt = None
    try:
        tmx_amt = float(tmx.get("dividendAmount")) if tmx.get("dividendAmount") not in (None, "") else None
    except (TypeError, ValueError):
        pass
    tmx_pay = (tmx.get("dividendPayDate") or "")[:10]
    amount_hits = [(m.group(1), m.start(), m.end()) for m in AMT_RX.finditer(txt)]
    # Fallback: "cash dividend on its common shares of C$0.625 (sixty-two ...)" has no
    # 'per share' adjacent to the amount; accept a dollar amount near the word dividend.
    seen_amt = {h[1] for h in amount_hits}
    for m in DOLLAR_RX.finditer(txt):
        if any(abs(m.start() - p) < 4 for p in seen_amt):
            continue
        ctx = txt[max(0, m.start() - 140):m.end() + 140].lower()
        if "dividend" in ctx:
            amount_hits.append((m.group(1), m.start(), m.end()))
            seen_amt.add(m.start())
    candidates = []
    # "87 cents per share" wording (Imperial Oil etc.) -> $0.87
    for m in CENTS_RX.finditer(txt):
        try:
            cents_amt = float(m.group(1)) / 100.0
        except ValueError:
            continue
        amount_hits.append((f"{cents_amt:.4f}", m.start(), m.end()))
    for raw_amt, m_start, m_end in amount_hits:
        try:
            amt = float(raw_amt)
        except ValueError:
            continue
        if tmx_amt is not None:
            ok = abs(amt - tmx_amt) < 0.01 or abs(amt / 4 - tmx_amt) < 0.01
        else:
            ok = True
        if not ok:
            continue
        start = max(0, m_start - 800)
        win = txt[start:m_end + 2200]
        low_win = win.lower()
        if any(w in low_win for w in ("preferred share", "preference share", "series a", "series b", "series c", "series d", "series e", "series f", "series g", "series h", "series i", "series j", "series k", "series l", "series m", "series n", "series o", "series p", "series q", "series r", "series s", "series t", "series u", "series v", "series w", "series x", "series y", "series z")) and "common share" not in low_win and "common dividend" not in low_win and "common share dividend" not in low_win:
            continue
        if "preferred" in low_win and "common" not in low_win:
            continue
        # Prefer dates stated right after the amount (e.g. "payable on or after Feb 24, 2027,
        # to common shareholders of record ... Jan 26, 2027"); a page may contain older
        # dividends within the broad fallback window (RBC share-information page).
        fwd = txt[m_start:m_end + 700]
        pay = PAY_RX.search(fwd) or PAY_RX.search(win)
        rec = REC_RX.search(fwd) or REC_RX.search(win)
        pay_i = dates_iso(pay.group(1)) if pay else None
        rec_i = dates_iso(rec.group(1) or rec.group(2)) if rec else None
        # Fallback: some releases separate the declaration from the payable/record sentence.
        # Bind document-wide payable/record dates, preferring a payable date matching TMX.
        if not (pay_i and rec_i):
            pays = [dates_iso(x.group(1)) for x in PAY_RX.finditer(txt)]
            pays = [x for x in pays if x]
            recs = [dates_iso(x.group(1) or x.group(2)) for x in REC_RX.finditer(txt)]
            recs = [x for x in recs if x]
            chosen_pay = None
            if tmx_pay:
                for x in pays:
                    try:
                        if abs((dt.date.fromisoformat(x) - dt.date.fromisoformat(tmx_pay)).days) <= 5:
                            chosen_pay = x
                            break
                    except ValueError:
                        pass
            chosen_pay = chosen_pay or (pays[0] if pays else pay_i)
            if chosen_pay:
                cp = dt.date.fromisoformat(chosen_pay)
                before = []
                for x in recs:
                    try:
                        xd = dt.date.fromisoformat(x)
                        if xd < cp:
                            before.append(xd)
                    except ValueError:
                        pass
                chosen_rec = max(before).isoformat() if before else rec_i
            else:
                chosen_rec = rec_i
            pay_i, rec_i = chosen_pay, chosen_rec
        if not (pay_i or rec_i):
            continue
        ex_i = dates_iso(EX_RX.search(win).group(1)) if EX_RX.search(win) else None
        candidates.append({"amount": amt, "annualized": bool(tmx_amt is not None and abs(amt / 4 - tmx_amt) < 0.01),
                           "pay": pay_i, "record": rec_i, "ex": ex_i,
                           "sentence": re.sub(r"\s+", " ", txt[max(0, m_start - 180):m_end + 380])[:520]})
    if not candidates:
        return None
    if tmx_pay:
        matching = [c for c in candidates if c.get("pay") and abs((dt.date.fromisoformat(c["pay"]) - dt.date.fromisoformat(tmx_pay)).days) <= 5]
        if matching:
            candidates = matching
    def score(c):
        return (0 if (tmx_pay and c["pay"] == tmx_pay) else 1,
                0 if not c["annualized"] else 1,
                0 if c["record"] and c["pay"] else 1)
    candidates.sort(key=score)
    best = candidates[0]
    if best["annualized"]:
        best["amount"] = round(best["amount"] / 4, 6)
        best["annualized"] = True
    return best


def dateline(text: str, filed: str = "") -> str | None:
    """Release dateline date; ignore future reference dates in headlines (e.g. quarter end)."""
    head = norm_text(text)[:900]
    cands = [dates_iso(m.group(0)) for m in DATE_RX.finditer(head)]
    cands = [c for c in cands if c]
    ref = iso_date(filed)
    if ref:
        near = [c for c in cands if iso_date(c) <= ref + dt.timedelta(days=1) and (ref - iso_date(c)).days <= 45]
        if near:
            return max(near)
    return min(cands) if cands else None


def sec_candidates(cik: int, start: str) -> list[dict]:
    raw = base.fetch(f"https://data.sec.gov/submissions/CIK{cik:010d}.json")
    try:
        sub = json.loads(raw)
    except ValueError:
        return []
    rec = sub["filings"]["recent"]
    out = []
    for form, filed, acc, primary in zip(rec["form"], rec["filingDate"], rec["accessionNumber"], rec["primaryDocument"]):
        if filed >= start and form in ("6-K", "6-K/A", "8-K", "8-K/A", "40-F", "40-F/A"):
            out.append({"form": form, "filed": filed, "acc": acc, "primary": primary})
    out.sort(key=lambda x: x["filed"], reverse=True)
    return out[:12]


def sec_docs(cand: dict, cik: int, max_docs: int = 7) -> list[dict]:
    baseurl = f"https://www.sec.gov/Archives/edgar/data/{cik}/{cand['acc'].replace('-', '')}/"
    try:
        idx = json.loads(base.fetch(baseurl + "index.json"))["directory"]["item"]
    except Exception:
        return []
    names = [it["name"] for it in idx if it["name"].lower().endswith((".htm", ".html"))
             and "index" not in it["name"].lower()]
    names.sort(key=lambda n: 0 if ("ex99" in n.lower() or "ex-99" in n.lower()) else (1 if n == cand["primary"] else 2))
    docs = []
    for n in names[:max_docs]:
        try:
            body = base.fetch(baseurl + n, timeout=25)
        except Exception:
            continue
        docs.append({"name": n, "url": baseurl + n, "text": body.decode("utf-8", "ignore")})
    return docs


def q4_hits(host: str, year: int, tmx: dict) -> list[dict]:
    from d2d.net import Fetcher, Recorder
    from d2d.model import SourceType
    from d2d.sources.q4 import Q4Adapter
    cache = ROOT / "data/canada_cache/snapshots"
    rec = Recorder("canada-q4")
    f = Fetcher(cache, rec, allowed_hosts={host}, timeout=12, content_parse=True)
    try:
        rels = Q4Adapter(f).releases(f"https://{host}", year)
    except Exception:
        return []
    hits = []
    tmx_pay = (tmx.get("dividendPayDate") or "")[:10]
    for rel in rels:
        text = rel.body or ""
        got = parse_dividend(text, tmx)
        if got and got.get("pay") and (not tmx_pay or got["pay"] == tmx_pay):
            hits.append({"source": "issuer_q4", "url": rel.url, "published": rel.published,
                         "headline": rel.headline, "parsed": got})
    return hits




IR_LEADS = ROOT / "data/canada-ir-leads.json"
CURRENCY_NOTES_PATH = ROOT / "data/canada-currency-evidence.json"


def _currency_notes() -> dict:
    try:
        return json.loads(CURRENCY_NOTES_PATH.read_text())
    except (OSError, ValueError):
        return {}


def _lead_announcement(txt: str, p: dict, pay: str | None, record: str | None) -> str | None:
    """Announcement date for an official IR page: declaration date nearest before the amount."""
    amt = p.get("amount")
    pos = -1
    if amt is not None:
        for m in re.finditer(r"\$\s?" + re.escape(str(amt)), txt):
            tail = txt[m.start(): m.start() + 700]
            if (p.get("pay") and p["pay"][:7] in tail) or (p.get("record") and p["record"][:7] in tail) or pos < 0:
                pos = m.start()
                if (p.get("pay") and p["pay"][:7] in tail) or (p.get("record") and p["record"][:7] in tail):
                    break
    pre = txt[max(0, pos - 800): pos + 150] if pos >= 0 else txt[:1500]
    lim = record or pay
    cands = []
    for m in DATE_RX.finditer(pre):
        iso = dates_iso(m.group(0))
        if not iso:
            continue
        if lim:
            try:
                if iso > lim:
                    continue
                # declaration is normally within ~6 months before the record date
                if (dt.date.fromisoformat(lim) - dt.date.fromisoformat(iso)).days > 190:
                    continue
            except ValueError:
                continue
        cands.append(iso)
    # Exclude the record/pay dates themselves (a page may mention them before the amount)
    filtered = [c for c in cands if c not in {record, pay}]
    if filtered:
        return max(filtered)
    return max(cands) if cands else None


def _lead_regex_extract(txt: str, lead: dict) -> dict | None:
    """Structured official IR pages (tables / label blocks) via a lead-scoped regex.

    The regex only extracts values from the fetched official page; it does not invent values.
    Named groups: declaration, record, payment, amount (dates may omit year -> spec['year']).
    """
    spec = lead.get("extract") or {}
    if spec.get("kind") != "regex":
        return None
    m = re.search(spec.get("pattern", ""), txt, re.I | re.S)
    if not m:
        return None
    g = {k: (v or "").strip() for k, v in m.groupdict().items()}
    year = str(spec.get("year") or "")

    def full_date(v: str) -> str | None:
        if not v:
            return None
        val = v if re.search(r"20\d\d", v) else f"{v}, {year}" if year else v
        return dates_iso(val)

    try:
        amt = float(g.get("amount", "").replace(",", ""))
    except ValueError:
        return None
    if spec.get("amount_in_cents"):
        amt = round(amt / 100.0, 4)
    ann, rec, pay = full_date(g.get("declaration", "")), full_date(g.get("record", "")), full_date(g.get("payment", ""))
    if not (ann and rec and pay):
        return None
    return {"amount": amt, "record": rec, "pay": pay, "announcement": ann,
            "sentence": re.sub(r"\s+", " ", m.group(0))[:500],
            "currency": spec.get("currency")}


def ir_lead_evidence(ticker: str, tmx: dict) -> dict | None:
    """Fetch an official issuer IR page from data/canada-ir-leads.json (robots-respecting).

    Search results are only navigation leads; this function verifies the official page
    content and extracts the dividend declaration (sentence parser or lead-scoped regex).
    """
    if not IR_LEADS.exists():
        return None
    leads = json.loads(IR_LEADS.read_text())
    lead = leads.get(ticker)
    if not lead:
        return None
    from d2d.model import SourceType
    from d2d.net import Fetcher, Recorder
    url = lead["url"]
    host = urlsplit(url).netloc
    try:
        fetcher = Fetcher(ROOT / "data/ca_ledger/snapshots", Recorder("canada-ir-lead"),
                          allowed_hosts={host}, timeout=15, content_parse=True, network_retries=1)
        doc = fetcher.fetch(url, source_type=SourceType.ISSUER, step="canada_ir_lead")
    except Exception:
        return None
    if not doc.ok or not (doc.text or "").strip():
        return None
    txt = norm_text(doc.text)
    structured = _lead_regex_extract(txt, lead)
    if structured:
        return {"source": "T3_issuer_lead", "url": url, "filed": structured["announcement"], "form": "IR-PAGE",
                "headline": lead.get("note", "official issuer IR page"),
                "amount": structured["amount"], "record": structured["record"], "pay": structured["pay"],
                "announcement": structured["announcement"], "sentence": structured["sentence"],
                "currency": structured.get("currency") or lead.get("currency"),
                "doc_text": txt[:200000], "lead_source": lead.get("source", ""),
                "fields": {"amount_per_share": structured["amount"], "record_date": structured["record"],
                           "payment_date": structured["pay"], "announcement_date": structured["announcement"]}}
    p = parse_dividend(txt, tmx)
    if not p or not (p.get("pay") and p.get("record")):
        return None
    ann = _lead_announcement(txt, p, p.get("pay"), p.get("record"))
    if not ann:
        return None
    return {"source": "T3_issuer_lead", "url": url, "filed": ann, "form": "IR-PAGE",
            "headline": lead.get("note", "official issuer IR page"),
            "amount": p["amount"], "record": p["record"], "pay": p["pay"],
            "announcement": ann, "sentence": p["sentence"],
            "currency": infer_currency(txt, p.get("sentence", "")) or lead.get("currency"),
            "doc_text": txt[:200000], "lead_source": lead.get("source", ""),
            "fields": {"amount_per_share": p["amount"], "record_date": p["record"],
                       "payment_date": p["pay"], "announcement_date": ann}}

def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "data/canada-dividend-evidence.jsonl"))
    ap.add_argument("--report", default=str(ROOT / "reports/canada-dividends-2026-12-16.md"))
    ap.add_argument("--only", default="")
    ap.add_argument("--gt-out", default=str(ROOT / "data/canada-gt-draft.json"))
    args = ap.parse_args()
    sites = {r["ticker"]: r for r in csv.DictReader((ROOT / "data/canada-ir-sites.csv").open())}
    cmap = base.cik_map()
    today = dt.date(2026, 12, 16)
    start = (today - dt.timedelta(days=450)).isoformat()
    tickers = [t.strip().upper() for t in args.only.split(",")] if args.only else TICKERS
    out_rows = []
    for t in tickers:
        tmx = tmx_quote(t) or {}
        cik = cmap.get(SEC_TICKER_OVERRIDE.get(t, t))
        row = {"ticker": t, "as_of": today.isoformat(), "cik": cik,
               "tmx": {"amount": tmx.get("dividendAmount"), "ex_date": (tmx.get("exDividendDate") or "")[:10],
                       "pay_date": (tmx.get("dividendPayDate") or "")[:10], "website": tmx.get("website")},
               "evidence": [], "notes": [], "status": "blocked"}
        # T3 Q4 feed
        q4host = (sites.get(t, {}).get("q4_host") or "").strip()
        if q4host:
            for h in q4_hits(q4host, 2026, tmx) + q4_hits(q4host, 2025, tmx):
                p = h["parsed"]
                row["evidence"].append({"source": "T3_issuer_q4", "url": h["url"], "filed": h["published"],
                                        "headline": h["headline"], "amount": p["amount"], "record": p["record"],
                                        "pay": p["pay"], "announcement": h["published"],
                                        "currency": infer_currency(p.get("sentence", ""), p.get("sentence", "")),
                                        "sentence": p["sentence"]})
        # T1 SEC filings
        if cik:
            complete = False
            for cand in sec_candidates(int(cik), start)[:10]:
                for doc in sec_docs(cand, int(cik)):
                    if "dividend" not in doc["text"].lower():
                        continue
                    p = parse_dividend(doc["text"], tmx)
                    if not p:
                        continue
                    ann = dateline(doc["text"], cand["filed"])
                    _filed = iso_date(cand["filed"])
                    _decl = declared_date_in_sentence(p.get("sentence", ""))
                    # A periodic report's dateline may be the quarter-end (Rogers: 2026-09-30) while the
                    # dividend sentence states the actual declaration date (October 22, 2026); prefer it
                    # when the dateline is far from the filing date.
                    if _decl and _filed and (not ann or abs((iso_date(ann) - _filed).days) > 7):
                        ann = _decl
                    ann = ann or cand["filed"]
                    row["evidence"].append({"source": "T1_sec", "url": doc["url"], "filed": cand["filed"],
                                            "form": cand["form"], "amount": p["amount"], "record": p["record"],
                                            "pay": p["pay"], "announcement": ann,
                                            "currency": infer_currency(doc["text"], p.get("sentence", "")),
                                            "sentence": p["sentence"]})
                    if p.get("record") and p.get("pay"):
                        complete = True
                        break
                if complete:
                    break
        # T3 official issuer IR page lead (search/lead verified by robots+content)
        lead_ev = ir_lead_evidence(t, tmx)
        if lead_ev:
            row["evidence"].append({k: lead_ev[k] for k in ("source", "url", "filed", "headline", "amount", "record", "pay", "announcement", "sentence", "currency") if lead_ev.get(k) is not None})
        # choose best evidence: prefer an entry with amount+record+pay matching TMX
        tmx_amt = row["tmx"]["amount"]
        tmx_pay = row["tmx"]["pay_date"]
        def ok(e):
            try: amt_ok = tmx_amt in (None, "") or abs(float(e.get("amount") or -1) - float(tmx_amt)) < 0.01
            except (TypeError, ValueError): amt_ok = False
            return amt_ok and (not tmx_pay or e.get("pay") == tmx_pay)
        good = [e for e in row["evidence"] if ok(e) and e.get("record") and e.get("pay") and e.get("announcement")]
        if good:
            good.sort(key=lambda e: 0 if e["source"] == "T1_sec" else 1)
            e = good[0]
            a, r, p = e["announcement"], e["record"], e["pay"]
            da, dr, dp = iso_date(a), iso_date(r), iso_date(p)
            sanity = bool(da and dr and dp and da <= dr < dp)
            cur = e.get("currency") or infer_currency(e.get("sentence", ""), e.get("sentence", ""))
            cur_note = None
            if not cur:
                note = _currency_notes().get(t) or {}
                cur = note.get("currency")
                cur_note = note or None
            if not cur:
                cur = "CAD"
            row["gt_draft"] = {"ticker": t, "currency": cur, "amount_per_share": e["amount"],
                               "announcement_date": a, "record_date": r, "payment_date": p,
                               "ex_date": row["tmx"]["ex_date"] or e.get("ex") or ""}
            row["status"] = "verified" if sanity else "needs_review"
            row["primary"] = {"source": e["source"], "url": e["url"], "sentence": e["sentence"]}
            if cur_note:
                row["gt_draft"]["currency_evidence_url"] = cur_note.get("evidence_url", "")
                row["gt_draft"]["currency_quote"] = cur_note.get("quote", "")
            if not sanity:
                row["notes"].append("date order failed")
        elif row["evidence"]:
            row["status"] = "partial"
            row["notes"].append("evidence found but missing/conflicting core field vs TMX")
        else:
            row["status"] = "blocked"
            row["notes"].append("no first-party dividend evidence found in window")
        out_rows.append(row)
        print(f"{t:4} {row['status']:12} tmx_amt={tmx_amt} ev={len(row['evidence'])} gt={row.get('gt_draft', {})}", flush=True)
    Path(args.out).write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in out_rows) + "\n")
    gt = {r["ticker"]: {**r["gt_draft"], "evidence_url": r["primary"]["url"],
                        "source": r["primary"]["source"], "as_of": r["as_of"],
                        "sentence": r["primary"]["sentence"]}
          for r in out_rows if r["status"] == "verified" and r.get("gt_draft")}
    Path(args.gt_out).write_text(json.dumps(gt, ensure_ascii=False, indent=1) + "\n")
    # report
    lines = ["# 加拿大 20 家当前期现金股息：首方证据 & GT 草案（2026-12-16 00:xx）\n",
             "> 来源：T2 TMX GraphQL（当前期金额/ex/pay）、T3 发行人 Q4 feed、T1 SEC（cross-listed 6-K/8-K/40-F）。",
             "> 注意：TMX 的 `exDividendDate` 在本批数据中与发行人 record date 一致（如 BMO 2027-01-27、CP 2026-12-31、ENB 2027-02-16），不是交易所 ex-date；ex-date 需另行确认。\n",
             "| Ticker | 状态 | AMT | Announce | Record | Pay | 主证据 | 备注 |", "|---|---|---|---|---|---|---|---|"]
    for r in out_rows:
        g = r.get("gt_draft") or {}
        pr = r.get("primary") or {}
        lines.append(f"| {r['ticker']} | {r['status']} | {g.get('amount_per_share', r['tmx']['amount'])} | {g.get('announcement_date','—')} | {g.get('record_date','—')} | {g.get('payment_date', r['tmx']['pay_date'])} | {pr.get('source','—')} | {'; '.join(r['notes'])} |")
    lines.append("\n## 证据明细\n")
    for r in out_rows:
        if r.get("primary"):
            lines.append(f"- **{r['ticker']}** {r['primary']['source']} {r['primary']['url']} — “{r['primary']['sentence'][:220]}”")
    Path(args.report).write_text("\n".join(lines) + "\n")
    counts = {}
    for r in out_rows:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    print("summary:", counts, "| verified GT:", len(gt), "| wrote", args.out, args.gt_out, args.report)


if __name__ == "__main__":
    main()
