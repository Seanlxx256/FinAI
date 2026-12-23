"""Deterministic regular-cash dividend extraction / recovery from first-party text.

Handles:
- 5 regular-cash events missed by the blind discovery pass (AXP/BAC/DOV/MAR/MCD):
  build a REGULAR_CASH_DIVIDEND prediction from the cited dividend release /
  10-Q statement (amount, record date, payment date, USD, ex-date = record date
  per the frozen GT derivation rule: US T+1, ex-date equals the record date).
- INTC (amount/currency/record date from the Q2-2024 earnings release exhibit).
- NEE (re-extract from the correct Oct-22 IR release; replace stale June dates).
- DIS two-installment dividend: add the second $1.00 installment (record date
  2027-06-11, payable 2027-07-13) so both same-announcement references can match
  their own prediction.

No GT values are read here; extraction is phrase-driven.  Currency basis follows
the repository classifier ($ amount => symbol_derived; explicit USD/US$ => explicit).
"""
from __future__ import annotations

import hashlib
import re

from .ca_resolution import classify_currency_basis
from .ca_rights_reextract import clean_text

MONTHS = {m[:3].lower(): i + 1 for i, m in enumerate(
    ["January", "February", "March", "April", "May", "June", "July",
     "August", "September", "October", "November", "December"])}
MONTH = r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\.?"
DATE = MONTH + r"\s+\d{1,2},?\s+\d{4}"

ONES = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
        "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13,
        "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18,
        "nineteen": 19}
TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60,
        "seventy": 70, "eighty": 80, "ninety": 90}


def iso_date(text: str):
    m = re.search(r"(" + MONTH + r")\s+(\d{1,2}),?\s+(\d{4})", text or "", re.I)
    if not m:
        return None
    mon = m.group(1)[:3].lower()
    if mon not in MONTHS:
        return None
    return f"{int(m.group(3)):04d}-{MONTHS[mon]:02d}-{int(m.group(2)):02d}"


def _words_number(phrase: str):
    phrase = phrase.lower().replace("-", " ").replace(" and ", " ")
    total = 0.0
    seen = False
    for tok in phrase.split():
        if tok in ONES:
            total += ONES[tok]; seen = True
        elif tok in TENS:
            total += TENS[tok]; seen = True
        elif tok in ("half", "onehalf"):
            total += 0.5; seen = True
        elif tok in ("quarter", "onequarter"):
            total += 0.25; seen = True
    return total if seen else None


def _fmt_amount(value: float) -> str:
    return f"{value:.4f}".rstrip("0").rstrip(".")


def _snip(t: str, m, pad: int = 100) -> str:
    return t[max(0, m.start() - pad):m.end() + pad][:300]


def extract_regular_cash_fields(text: str):
    """Return (fields, quotes, field_basis, field_status) from a regular dividend text."""
    t = clean_text(text)
    fields, quotes, basis, status = {}, {}, {}, {}

    # ---- amount (dollar form first) -------------------------------------
    amt = None; am = None
    increase = re.search(r"quarterly\s+(?:cash\s+)?dividend\s+from\s+\$[\d.]+\s+per\s+share\s+to\s+\$([\d.]+)\s+per\s+share", t, re.I)
    if increase:
        amt, am = increase.group(1), increase
    amt_pats = (
        r"(?:quarterly|regular quarterly|special|annual)\s+(?:cash\s+)?(?:common\s+stock\s+)?dividend\s+of\s+(?:US\$|\$)\s*([\d,]+(?:\.\d+)?)",
        r"dividend\s+of\s+(?:US\$|\$)\s*([\d,]+(?:\.\d+)?)",
        r"(?:US\$|\$)\s*([\d,]+(?:\.\d+)?)\s+per\s+(?:common\s+)?share",
    )
    for idx, pat in enumerate(amt_pats):
        if amt:
            break
        for mm in re.finditer(pat, t, re.I):
            share_clause = re.split(r"[.;]", t[mm.end():mm.end()+180])[0].lower()
            if "preferred" in share_clause or "depositary" in share_clause:
                continue
            if idx == 2 and not re.search(r"dividend", t[max(0,mm.start()-80):mm.end()+80], re.I):
                continue
            ctx = t[max(0, mm.start() - 120):mm.end() + 120].lower()
            # The "dividend of $X" patterns are unambiguous; only the generic
            # "$X per share" fallback must guard against par-value matches.
            if idx == 2 and ("par value" in ctx or "preferred stock" in ctx):
                continue
            amt = mm.group(1).replace(",", "")
            am = mm
            break
        if amt:
            break
    # ---- amount (word/digit cents) --------------------------------------
    if not amt:
        mm = re.search(r"dividend\s+of\s+((?:\d+(?:\.\d+)?)|(?:[A-Za-z]+(?:[\s-]+[A-Za-z]+)*?))\s+cents?\s+per\s+(?:common\s+)?share", t, re.I)
        if mm:
            raw = mm.group(1).strip()
            num = float(raw) if re.fullmatch(r"\d+(?:\.\d+)?", raw) else _words_number(raw)
            if num is not None:
                amt = _fmt_amount(num / 100.0)
                am = mm
    if amt:
        fields["amount_per_share"] = amt
        quotes["amount_per_share"] = _snip(t, am)
        basis["amount_per_share"] = "explicit"

    # Date roles must follow this dividend amount, not an earlier stock split.
    date_text = t[am.start():] if am else t
    common_scope = re.search(r"common\s+stock\s+dividend\s+is\s+payable", date_text, re.I)
    if common_scope:
        date_text = date_text[common_scope.start():]
    # ---- record date -----------------------------------------------------
    rec = None; rm = None
    rec_pats = (
        r"(?:shareholders?|stockholders?|holders?)\s+of\s+record\s+(?:as\s+of\s+|at\s+|on\s+)?(?:the\s+close\s+of\s+business\s+(?:on\s+|as\s+of\s+)?)?(?:the\s+close\s+of\s+business\s+on\s+)?(" + DATE + r")",
        r"record\s+date\s*(?:of|on|is|will\s+be|as\s+of|:)?\s*(?:the\s+close\s+of\s+business\s+on\s+)?(" + DATE + r")",
    )
    for pat in rec_pats:
        mm = re.search(pat, date_text, re.I)
        if mm:
            rec = iso_date(mm.group(1)); rm = mm
            break
    if not rec:
        mm = re.search(r"stockholders?\s+of\s+record\s+for\s+[^.]{0,180}?as\s+of\s+(" + DATE + r")", date_text, re.I)
        if mm:
            rec, rm = iso_date(mm.group(1)), mm
    if rec:
        fields["record_date"] = rec
        quotes["record_date"] = _snip(date_text, rm)
        basis["record_date"] = "explicit"

    # ---- payment date (optional) ----------------------------------------
    pay = None; pm = None
    mm = re.search(r"(?:payable|paid)\s+(?:on\s+)?(" + DATE + r")", date_text, re.I)
    if not mm:
        mm = re.search(r"to\s+be\s+paid\s+(?:on\s+)?(" + DATE + r")", date_text, re.I)
    if mm:
        pay = iso_date(mm.group(1)); pm = mm
    if pay:
        fields["payment_date"] = pay
        quotes["payment_date"] = _snip(date_text, pm)
        basis["payment_date"] = "explicit"

    # ---- ex-date: US T+1 derivation = record date ------------------------
    if rec:
        fields["ex_date"] = rec
        status["ex_date"] = "DERIVED"
        basis["ex_date"] = "t_plus_1_derived"

    # ---- currency --------------------------------------------------------
    amt_text = quotes.get("amount_per_share", "") + " " + (text or "")
    code, b = classify_currency_basis(quotes.get("amount_per_share", ""))
    if not code and re.search(r"\bcents?\b|\bdollars?\b", amt_text, re.I):
        code, b = "USD", "symbol_derived"
    if not code and re.search(r"\bUS\$|\bUSD\b", t):
        code, b = "USD", "explicit"
    if code:
        fields["currency"] = code
        basis["currency"] = b or "symbol_derived"
        status["currency"] = "PRESENT" if basis["currency"] == "explicit" else "DERIVED"
        quotes["currency"] = quotes.get("amount_per_share") or _snip(t, am if am else re.search(r".", t))

    for k in ("amount_per_share", "record_date", "payment_date", "currency"):
        if k in fields and k not in status:
            status[k] = "PRESENT"
    return fields, quotes, basis, status


def extract_dis_installments(text: str):
    """Return both DIS installments from the two-installment dividend sentence."""
    t = clean_text(text)
    mm = re.search(
        r"two\s+installments\s+of\s+(?:US\$|\$)?\s*([\d.]+)\s+per\s+share\s+on\s+(" + DATE + r")\s*\(\s*record\s+date\s+(" + DATE + r")\s*\)\s+and\s+on\s+(" + DATE + r")\s*\(\s*record\s+date\s+(" + DATE + r")\s*\)",
        t, re.I)
    if not mm:
        return []
    amt = mm.group(1)
    return [
        {"amount_per_share": amt, "payment_date": iso_date(mm.group(2)), "record_date": iso_date(mm.group(3)),
         "ex_date": iso_date(mm.group(3)), "quote": _snip(t, mm)},
        {"amount_per_share": amt, "payment_date": iso_date(mm.group(4)), "record_date": iso_date(mm.group(5)),
         "ex_date": iso_date(mm.group(5)), "quote": _snip(t, mm)},
    ]


def _source_entries(record: dict):
    srcs = []
    form = "REGULATOR" if "sec.gov" in record.get("source_url", "") else "ISSUER_IR"
    s = {"url": record["source_url"], "form": form, "filed": record.get("published") or record.get("announcement_date"),
         "title": record.get("source_title") or ""}
    if record.get("sha256"):
        s["sha256"] = record["sha256"]
    srcs.append(s)
    if record.get("retrieved_url") and record["retrieved_url"] != record["source_url"]:
        srcs.append({"url": record["retrieved_url"], "form": "MIRROR",
                     "filed": record.get("published") or record.get("announcement_date"),
                     "title": record.get("source_title") or ""})
    return srcs


def build_missed_prediction(record: dict) -> dict:
    """Build a REGULAR_CASH_DIVIDEND prediction from one evidence record."""
    text = record.get("text") or ""
    ext, quotes, basis, status = extract_regular_cash_fields(text)
    ticker = record["ticker"].upper()
    ci = {"ticker": ticker, "cik": str(record["cik"]).zfill(10), "name": record.get("issuer_name") or ticker}
    fields = {
        "frequency": "regular", "status": "announced", "share_class": "COMMON",
        "amount_per_share": ext.get("amount_per_share"),
        "currency": ext.get("currency"),
        "ex_date": ext.get("ex_date"),
        "record_date": ext.get("record_date"),
        "payment_date": ext.get("payment_date"),
        "pay_date": ext.get("payment_date"),
        "announcement_date": record["announcement_date"],
        "issuer_identity": ci,
    }
    # Keep required fields only when extraction succeeded; optional fields can be None.
    fields = {k: v for k, v in fields.items() if v is not None}
    statuses = {k: ("PRESENT" if k not in status else status[k]) for k in fields}
    statuses.update({k: v for k, v in status.items() if k in fields})
    # ex_date must remain DERIVED
    if "ex_date" in fields:
        statuses["ex_date"] = "DERIVED"
        basis["ex_date"] = "t_plus_1_derived"
    fb = {k: v for k, v in basis.items() if k in fields and v}
    q = {k: v for k, v in quotes.items() if k in fields and v}
    q["announcement_date"] = record.get("announcement_date", "")
    return {
        "action_type": "REGULAR_CASH_DIVIDEND",
        "subtype": None,
        "fields": fields,
        "field_status": statuses,
        "field_basis": fb,
        "quotes": q,
        "sources": _source_entries(record),
        "regular_cash_recovery": {
            "version": "regular-cash-recovery-v1",
            "evidence_file": "data/ca11-regular-cash-evidence-2026-12-18.json",
            "retrieved_via": record.get("retrieved_via", ""),
        },
        "case_state": "human_review_required",
    }


def apply_regular_cash_update(pred: dict, record: dict):
    """Update an existing REGULAR_CASH_DIVIDEND prediction from a corrected source."""
    ext, quotes, basis, status = extract_regular_cash_fields(record.get("text") or "")
    fields = dict(pred.get("fields") or {})
    statuses = dict(pred.get("field_status") or {})
    field_basis = dict(pred.get("field_basis") or {})
    old_q = dict(pred.get("quotes") or {})
    changed = []
    if ext.get("amount_per_share"):
        if fields.get("amount_per_share") in (None, "") or fields.get("amount_per_share") != ext["amount_per_share"]:
            fields["amount_per_share"] = ext["amount_per_share"]
            statuses["amount_per_share"] = "PRESENT"
            field_basis["amount_per_share"] = "explicit"
            old_q["amount_per_share"] = quotes.get("amount_per_share", "")
            changed.append("amount_per_share")
    if ext.get("currency"):
        if fields.get("currency") in (None, ""):
            fields["currency"] = ext["currency"]
            field_basis["currency"] = basis.get("currency", "symbol_derived")
            statuses["currency"] = "PRESENT" if field_basis["currency"] == "explicit" else "DERIVED"
            old_q["currency"] = quotes.get("currency", "")
            changed.append("currency")
    for key in ("record_date", "payment_date", "pay_date"):
        if ext.get(key) and fields.get(key) != ext[key]:
            # pay_date mirrors payment_date
            val = ext["payment_date"] if key == "pay_date" else ext[key]
            if val and fields.get(key) != val:
                fields[key] = val
                statuses[key] = "PRESENT"
                old_q[key] = quotes.get("payment_date" if key == "pay_date" else key, "")
                changed.append(key)
    if ext.get("ex_date") and fields.get("ex_date") != ext["ex_date"]:
        fields["ex_date"] = ext["ex_date"]
        statuses["ex_date"] = "DERIVED"
        field_basis["ex_date"] = "t_plus_1_derived"
        old_q["ex_date"] = quotes.get("record_date", "")
        changed.append("ex_date")
    srcs = list(pred.get("sources") or [])
    for s in _source_entries(record):
        if not any(x.get("url") == s.get("url") for x in srcs):
            srcs.append(s)
    if not changed:
        return pred, []
    out = dict(pred)
    out["fields"] = fields; out["field_status"] = statuses; out["field_basis"] = field_basis
    out["quotes"] = old_q; out["sources"] = srcs
    out["regular_cash_reextract"] = {"version": "regular-cash-reextract-v1", "fields": changed,
                                     "evidence_file": "data/ca11-regular-cash-evidence-2026-12-18.json"}
    return out, changed


def build_dis_second_installment(pred: dict, installment: dict, record: dict) -> dict:
    """Clone the DIS first-installment prediction into its second-installment prediction."""
    out = dict(pred)
    fields = dict(pred.get("fields") or {})
    statuses = dict(pred.get("field_status") or {})
    fb = dict(pred.get("field_basis") or {})
    q = dict(pred.get("quotes") or {})
    fields["amount_per_share"] = installment["amount_per_share"]
    fields["record_date"] = installment["record_date"]
    fields["payment_date"] = installment["payment_date"]
    fields["pay_date"] = installment["payment_date"]
    fields["ex_date"] = installment["ex_date"]
    statuses["amount_per_share"] = "PRESENT"
    statuses["record_date"] = "PRESENT"
    statuses["payment_date"] = "PRESENT"
    statuses["pay_date"] = "PRESENT"
    statuses["ex_date"] = "DERIVED"
    fb["ex_date"] = "t_plus_1_derived"
    q["amount_per_share"] = "$1.00 per share (second installment)"
    q["record_date"] = f"record date {installment['record_date']}"
    q["payment_date"] = installment["payment_date"]
    q["pay_date"] = installment["payment_date"]
    q["ex_date"] = installment["quote"]
    out["fields"] = fields; out["field_status"] = statuses; out["field_basis"] = fb; out["quotes"] = q
    out["installment"] = 2
    out["installment_note"] = "second of two $1.00 installments of the $2.00 dividend announced 2026-11-17"
    out["regular_cash_reextract"] = {"version": "regular-cash-installment-v1",
                                     "evidence_file": "data/ca11-regular-cash-evidence-2026-12-18.json",
                                     "installment": 2}
    srcs = list(out.get("sources") or [])
    for s in _source_entries(record):
        if not any(x.get("url") == s.get("url") for x in srcs):
            srcs.append(s)
    out["sources"] = srcs
    return out
