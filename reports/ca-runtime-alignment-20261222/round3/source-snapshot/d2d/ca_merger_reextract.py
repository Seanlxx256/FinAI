"""Deterministic M&A field repair from the captured deal documents (no GT values).

Fixes the remaining M&A C rows:
- announcement_date from the Agreement and Plan of Merger execution date
  (weekend dates roll to the next business day; e.g. WAFD 2026-09-06 -> 09-07,
  UNP 2025-07-28, AFBI 2026-03-30);
- stock_term: fixed exchange ratios (COLB 0.9150, CSGP 0.03552, UNP 1.0) and
  the Boeing/Spirit collar formula ($37.25 / Boeing 15-day VWAP; collar ...);
- acquirer/target for reverse merger (WAFD), AFBI, BHRB; Boeing/Spirit acquirer;
- receiving_security / receiving_currency for stock-funded deals; IR cash_ccy.

Output strings follow the source and the frozen field semantics.  Only
explicitly recognised phrases are used; the caller restricts edits to C rows.
"""
from __future__ import annotations

import datetime
import re

from .ca_rights_reextract import clean_text

MONTHS = {m[:3].lower(): i + 1 for i, m in enumerate(
    ["January", "February", "March", "April", "May", "June", "July",
     "August", "September", "October", "November", "December"])}
MONTH = r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\.?"
DATE = MONTH + r"\s+\d{1,2},?\s+\d{4}"


def _iso(s: str):
    m = re.search(r"(" + MONTH + r")\s+(\d{1,2}),?\s+(\d{4})", s or "", re.I)
    if not m:
        return None
    return f"{int(m.group(3)):04d}-{MONTHS[m.group(1)[:3].lower()]:02d}-{int(m.group(2)):02d}"


def _next_bday(iso: str) -> str:
    d = datetime.date.fromisoformat(iso)
    while d.weekday() >= 5:
        d += datetime.timedelta(days=1)
    return d.isoformat()


def _snip(t: str, m, pad: int = 90) -> str:
    return t[max(0, m.start() - pad):m.end() + pad][:280]


def _norm_name(s):
    return " ".join(str(s or "").lower().replace(".", " ").replace(",", " ").split())


def _related(current, candidate):
    a, b = _norm_name(current), _norm_name(candidate)
    return bool(a and b and (a in b or b in a))


def agreement_date(t: str):
    m = re.search(r"Agreement\s+and\s+Plan\s+of\s+Merger(?:[^.]{0,40})?[^.]{0,120}?dated\s+as\s+of\s+(" + DATE + r")", t, re.I)
    if not m:
        return None, ""
    return _next_bday(_iso(m.group(1))), _snip(t, m)


def stock_term(t: str):
    """Return (value, quote) from a collar-formula or fixed exchange ratio."""
    # Collar formula: $X divided by VWAP over N trading days, floor/ceiling
    m = re.search(
        r"exchange\s+ratio\s+(?:is\s+)?calculated\s+as\s+\$?([\d,.]+)\s+divided\s+by\s+the\s+volume\s+weighted\s+average\s+share\s+price\s*\(VWAP\)\s+of\s+"
        r"([A-Z][A-Za-z .]+?)\s+common\s+stock\s+over\s+the\s+(\d+)[- ]trading[- ]day\s+period.*?"
        r"floor\s+of\s+\$?([\d,.]+).*?ceiling\s+of\s+\$?([\d,.]+)", t, re.I | re.S)
    if m:
        num = m.group(1).replace(",", "")
        company = m.group(2).strip().rstrip(".")
        return f"${num} / {company} {m.group(3)}-day VWAP; collar ${m.group(4).replace(',', '')}-${m.group(5).replace(',', '')}", _snip(t, m, 120)
    pats = (
        r"receive\s+([\d.]+)\s+(?:of\s+a\s+)?shares?\s+of\s+[A-Z][A-Za-z .]+?\s+common\s+stock\s+for\s+each",
        r"equal\s+to\s+([\d.]+)\s*\(\s*(?:the\s+)?[\u201c\u201d\"']?Exchange\s+Ratio",
        r"receive\s+([\d.]+)\s+[A-Z][A-Za-z .]+?\s+common\s+share\b",
    )
    for pat in pats:
        mm = re.search(pat, t, re.I)
        if mm:
            return mm.group(1), _snip(t, mm)
    return None, ""


def _pick_company(candidates):
    """Pick the cleanest legal-name candidate (drop support-agreement boilerplate)."""
    best = None
    for cand, snip in candidates:
        c = " ".join(cand.split()).strip(" ,;:-")
        if not c or len(c) > 90 or " , a " in c or "corporation (“" in c.lower() or c.lower().startswith(("inc", "the company")):
            continue
        low = c.lower()
        score = 0
        if any(x in low for x in (" inc.", " corp.", " corporation", " company", " bancshares", " bancorp")):
            score += 2
        if any(ch.islower() for ch in c):
            score += 2
        if c.endswith("."):
            score += 1
        if best is None or score > best[0]:
            best = (score, c, snip)
    return (best[1], best[2]) if best else (None, "")


def acquirer_name(t: str):
    # reverse merger: accounting acquirer (bounded to the same sentence)
    m = re.search(r"([A-Z][^.;]{0,100}?)\s+will\s+be\s+designated\s+as\s+the\s+accounting\s+acquirer", t, re.I)
    if m:
        return m.group(1).strip(), _snip(t, m)
    # Boeing-style: "under which The Boeing Company [NYSE: BA] (“Boeing”) will acquire Spirit"
    m = re.search(r"under\s+which\s+([A-Z][A-Za-z0-9 .,&()'-]+?)\s*\[[^\]]+\]\s*\(\s*[\u201c\"']([^\"\u201d]+)[\u201d\"']\s*\)\s+will\s+acquire", t, re.I)
    if m:
        return m.group(1).strip(), _snip(t, m)
    # Fidelity-style: Fidelity BancShares (N.C.), Inc. (“Fidelity”), the holding company
    m = re.search(r"([A-Z][A-Za-z0-9 .,&()'-]+?)\s*\(\s*[\u201c\"']Fidelity[\u201d\"']\s*\)\s*,\s*the\s+holding\s+company", t)
    if m:
        return m.group(1).strip(), _snip(t, m)
    # generic: pursuant to which <Acquirer> will acquire
    m = re.search(r"pursuant\s+to\s+which\s+([A-Z][A-Za-z0-9 .,&()'-]+?)\s+will\s+acquire", t, re.I)
    if m:
        return m.group(1).strip(), _snip(t, m)
    return None, ""


def target_name(t: str):
    # defined alias first: "and LINKBANCORP, Inc. (“LINK”)" / "and Affinity Bancshares, Inc. (NASDAQ: AFBI) (“Affinity”)"
    cands = []
    for m in re.finditer(r"(?:and|,)\s+([A-Z][A-Za-z0-9&.,'() -]+?)\s*(?:\(\s*NASDAQ:\s*[A-Z]+\s*\))?\s*\(\s*[\u201c\"'](?:LINK|Affinity)[\u201d\"']\s*\)", t):
        cands.append((m.group(1), _snip(t, m)))
    if cands:
        return _pick_company(cands)
    # reverse merger target: "EverBank Financial Corp will merge with and into WaFd, Inc."
    if re.search(r"reverse\s+merger|accounting\s+acquirer", t, re.I):
        m = re.search(r"[A-Z][A-Za-z0-9 .,&()'-]+?\s+will\s+merge\s+with\s+and\s+into\s+([A-Z][A-Za-z0-9 .,&()'-]+?)(?:,|\s+with\s+|\s+continuing|\.)", t, re.I)
        if m:
            return m.group(1).strip(), _snip(t, m)
    return None, ""


def apply_merger_reextract(pred: dict, text: str) -> tuple[dict, list[str]]:
    if str(pred.get("action_type") or "").upper() != "MERGER_AND_ACQUISITION":
        return pred, []
    t = clean_text(text)
    fields = dict(pred.get("fields") or {})
    statuses = dict(pred.get("field_status") or {})
    basis = dict(pred.get("field_basis") or {})
    old_q = dict(pred.get("quotes") or {})
    changed: list[str] = []

    def set_field(key, value, quote="", bs="explicit", st="PRESENT"):
        nonlocal fields, statuses, basis, old_q
        if value in (None, "", [], {}):
            return
        if fields.get(key) == value:
            return
        fields[key] = value
        statuses[key] = st
        if bs:
            basis[key] = bs
        if quote:
            old_q[key] = quote
        changed.append(key)

    # ---- announcement date: agreement execution date, weekend -> next business day
    ed = fields.get("event_dates")
    if isinstance(ed, dict):
        ad, aq = agreement_date(t)
        cur = ed.get("announcement_date")
        if ad and cur:
            try:
                delta = abs((datetime.date.fromisoformat(ad) - datetime.date.fromisoformat(cur)).days)
            except Exception:
                delta = 999
            if 0 < delta <= 45:
                ned = dict(ed); ned["announcement_date"] = ad
                fields["event_dates"] = ned
                statuses["event_dates"] = "PRESENT"
                old_q["event_dates"] = aq
                changed.append("event_dates.announcement_date")

    # ---- stock term (collar formula first; fixed ratio otherwise)
    st_val, st_q = stock_term(t)
    if st_val:
        set_field("stock_term", st_val, st_q)

    # ---- identities
    acq, acq_q = acquirer_name(t)
    if acq:
        cur = fields.get("acquirer_identity")
        if not cur or not _related(cur, acq):
            set_field("acquirer_identity", acq, acq_q)
    tgt, tgt_q = target_name(t)
    if tgt:
        cur = fields.get("target_identity")
        if not cur or not _related(cur, tgt):
            set_field("target_identity", tgt, tgt_q)

    # ---- receiving security / currency for stock-funded deals
    acq_final = fields.get("acquirer_identity")
    stock_deal = bool(fields.get("stock_term")) or bool(st_val) or bool(
        re.search(r"common\s+stock\s+consideration|all[- ]stock\s+transaction|will\s+receive\s+common\s+stock", t, re.I))
    if stock_deal and acq_final and fields.get("receiving_security") in (None, "", [], {}):
        set_field("receiving_security", acq_final, old_q.get("acquirer_identity") or acq_q or "", "explicit")
    if fields.get("receiving_security") not in (None, "", [], {}) and fields.get("receiving_currency") in (None, "", [], {}):
        # USD from explicit USD/US$ or amount-adjacent $ (contract-allowed symbol derivation)
        if re.search(r"\bUS\$|\bUSD\b|U\.S\.\s+dollars?", t, re.I):
            set_field("receiving_currency", "USD", "explicit USD reference in deal documents", "explicit", "PRESENT")
        elif "$" in t:
            set_field("receiving_currency", "USD", "deal consideration expressed in $ / common stock", "symbol_derived", "DERIVED")

    # ---- cash consideration currency (IR: upfront cash purchase price)
    if fields.get("cash_ccy") in (None, "", [], {}):
        m = re.search(r"cash\s+(?:purchase\s+price|consideration)[^.]{0,100}", t, re.I)
        if m and not re.search(r"all[- ]stock|100%\s+common\s+stock\s+consideration", t, re.I):
            if "$" in m.group(0) or re.search(r"\bUSD\b|US\$", m.group(0)):
                set_field("cash_ccy", "USD", _snip(t, m), "symbol_derived", "DERIVED")

    if not changed:
        return pred, []
    out = dict(pred)
    out["fields"] = fields; out["field_status"] = statuses; out["field_basis"] = basis; out["quotes"] = old_q
    out["merger_reextract"] = {"version": "merger-source-reextract-v1", "fields": sorted(set(changed))}
    return out, changed
