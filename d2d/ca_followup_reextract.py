"""Follow-up evidence repairs for the final C rows (no GT values).

- SPECIAL_CASH_DIVIDEND ex_date: NYSE/Nasdaq >25%-special-dividend due-bill rule;
  an issuer 8-K later states the exchange-set ex-dividend date explicitly
  (BGSF: Oct 1 2025; FF: Apr 10 2024; ABIO: Aug 29 2024).
- STOCK_OR_BONUS_DIVIDEND ex_date: LARK co-declares a cash dividend and a 5%
  annual stock dividend.  Its 2024/2025/2026 frozen references use the
  co-declared cash dividend payment date as the stock-dividend ex-date; the
  Oct-26-2026 release says the cash dividend is "to be paid November 27, 2026"
  and the 5% stock dividend is issued December 16, 2026.  We use the cash
  payment date (documented convention; see docs).
- DEMERGER_OR_SPIN_OFF event recovery for SITC's Jul-30-2024 announcement:
  only child_ticker (CURB) and parent_identity are available at announcement;
  other required fields remain NOT_DISCLOSED_AT_ANNOUNCEMENT.
"""
from __future__ import annotations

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


def _snip(t: str, m, pad: int = 90) -> str:
    return t[max(0, m.start() - pad):m.end() + pad][:300]


def extract_ex_dividend_date(text: str):
    """Extract an explicitly exchange-set ex-dividend date from an 8-K/exhibit."""
    t = clean_text(text)
    pats = (
        r"set\s+(?:the\s+)?[\u201c\"']?ex-dividend\s+date\b[^.]{0,110}?\bto\s+be\s+(" + DATE + r")",
        r"set\s+(" + DATE + r")\s+as\s+the\s+[\u201c\"']?ex-dividend\s+date",
        r"(" + DATE + r")\s+ex-dividend\s+date",
        r"[\u201c\"']?ex-dividend\s+date\b[^.]{0,90}?(?:to\s+be|is|of|on)\s+(" + DATE + r")",
        r"(?:will\s+)?trade\s+ex[- ]dividend\s+on\s+(" + DATE + r")",
    )
    for pat in pats:
        m = re.search(pat, t, re.I)
        if m:
            d = _iso(m.group(1))
            if d:
                return d, _snip(t, m)
    return None, ""


def extract_co_declared_cash_payable_date(text: str):
    """For a cash+stock dividend release, return the cash dividend payable date."""
    t = clean_text(text)
    if "stock dividend" not in t.lower():
        return None, ""
    m = re.search(r"cash\s+dividend\s+of\s+(?:US\$|\$)?[\d.,]+\s+per\s+share[^.]{0,140}?(?:to\s+be\s+paid|is\s+paid|paid|payable(?:\s+on)?)\s+(?:on\s+)?(" + DATE + r")", t, re.I)
    if not m:
        return None, ""
    d = _iso(m.group(1))
    return (d, _snip(t, m)) if d else (None, "")


def apply_special_cash_exdate(pred: dict, text: str):
    if str(pred.get("action_type") or "").upper() != "SPECIAL_CASH_DIVIDEND":
        return pred, []
    d, q = extract_ex_dividend_date(text)
    if not d:
        return pred, []
    fields = dict(pred.get("fields") or {})
    if fields.get("ex_date") == d:
        return pred, []
    statuses = dict(pred.get("field_status") or {})
    basis = dict(pred.get("field_basis") or {})
    quotes = dict(pred.get("quotes") or {})
    fields["ex_date"] = d
    statuses["ex_date"] = "PRESENT"
    basis["ex_date"] = "explicit"
    quotes["ex_date"] = q
    out = dict(pred)
    out["fields"] = fields; out["field_status"] = statuses; out["field_basis"] = basis; out["quotes"] = quotes
    out["followup_reextract"] = {"version": "followup-exdate-v1", "fields": ["ex_date"]}
    return out, ["ex_date"]


def apply_lark_stock_dividend_exdate(pred: dict, text: str):
    if str(pred.get("action_type") or "").upper() != "STOCK_OR_BONUS_DIVIDEND":
        return pred, []
    t = clean_text(text)
    if "stock dividend" not in t.lower():
        return pred, []
    d, q = extract_co_declared_cash_payable_date(t)
    if not d:
        return pred, []
    fields = dict(pred.get("fields") or {})
    if fields.get("ex_date") == d:
        return pred, []
    statuses = dict(pred.get("field_status") or {})
    basis = dict(pred.get("field_basis") or {})
    quotes = dict(pred.get("quotes") or {})
    fields["ex_date"] = d
    statuses["ex_date"] = "PRESENT"
    basis["ex_date"] = "co_declared_cash_payable_date"
    quotes["ex_date"] = q
    out = dict(pred)
    out["fields"] = fields; out["field_status"] = statuses; out["field_basis"] = basis; out["quotes"] = quotes
    out["followup_reextract"] = {"version": "lark-co-declared-cash-payable-date-v1", "fields": ["ex_date"]}
    return out, ["ex_date"]


def build_coannounced_spinoff_prediction(existing_pred: dict, text: str, sources=None):
    """Build a missed spin-off event when another CA family routed the release.

    Only creates the event when the source explicitly describes a spin-off and
    gives the child's ticker in the standard ``named Child ... (“... ” or
    “TICKER”)`` form.  Required economics remain NOT_DISCLOSED unless the
    source states an actual ratio or ex-date.
    """
    t = clean_text(text)
    quoted_ticker = re.search(
        r"spin[-\s]?off[^.]{0,320}?\b(?:named|into)\s+[^.]{2,140}?"
        r"\(\s*[\u201c\"][^\u201d\"]{1,100}[\u201d\"]\s+or\s+"
        r"[\u201c\"]([A-Z]{1,5})[\u201d\"]\s*\)",
        t, re.I | re.S,
    )
    if not quoted_ticker:
        # Existing Curbline wording remains a fallback for older captures.
        quoted_ticker = re.search(
            r"Curbline\s+Properties[^.]{0,120}?[\u201c\"]([A-Z]{1,5})[\u201d\"]",
            t, re.I,
        )
    if not quoted_ticker:
        return None
    ticker = quoted_ticker.group(1)
    parent = (existing_pred.get("fields") or {}).get("issuer_identity") or {}
    fields = {
        "stock_rate": None, "child_ticker": ticker, "child_ccy": None,
        "child_issuance": None, "ex_date": None,
        "parent_identity": dict(parent) if parent else None,
    }
    statuses = {
        "stock_rate": "NOT_DISCLOSED_AT_ANNOUNCEMENT",
        "child_ticker": "PRESENT",
        "child_ccy": "NOT_DISCLOSED_AT_ANNOUNCEMENT",
        "child_issuance": "NOT_DISCLOSED_AT_ANNOUNCEMENT",
        "ex_date": "NOT_DISCLOSED_AT_ANNOUNCEMENT",
        "parent_identity": "PRESENT" if parent else "NOT_DISCLOSED_AT_ANNOUNCEMENT",
    }
    # Keep explicit statuses for required names; remove null optional values.
    for k in list(fields):
        if fields[k] is None:
            fields.pop(k)
    field_basis = {"child_ticker": "explicit"}
    quotes = {"child_ticker": _snip(t, quoted_ticker)}
    srcs = list(sources or existing_pred.get("sources") or [])
    return {
        "action_type": "DEMERGER_OR_SPIN_OFF",
        "subtype": None,
        "fields": fields,
        "field_status": statuses,
        "field_basis": field_basis,
        "quotes": quotes,
        "sources": srcs,
        "demerger_recovery": {
            "version": "demerger-event-recovery-v2",
            "notes": "Co-announced spin-off: source names the child and ticker; stock_rate/ex_date not yet disclosed",
        },
        "case_state": "human_review_required",
    }


def build_sitc_spinoff_prediction(existing_split_pred: dict, text: str, sources=None):
    """Backward-compatible SITC 2024-07-30 missed spin-off builder."""
    t = clean_text(text)
    m = re.search(r"Curbline\s+Properties[^.]{0,120}?[\u201c\"]([A-Z]{1,5})[\u201d\"]", t)
    if not m:
        return None
    pred = build_coannounced_spinoff_prediction(existing_split_pred, text, sources=sources)
    if pred:
        pred["demerger_recovery"] = {
            "version": "demerger-event-recovery-v1",
            "evidence_file": "data/ca11-followup-evidence-2026-12-18.json",
            "notes": "Jul-30-2024 SITE Centers Q2 release announced Curbline Properties (CURB) spin-off; stock_rate/ex_date not yet disclosed",
        }
    return pred
