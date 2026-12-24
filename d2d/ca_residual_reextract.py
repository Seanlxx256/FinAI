"""Residual 229-candidate C repairs from captured first-party evidence.

Companion to ca_regular_cash_reextract / ca_followup_reextract:
- regular-cash missed events from the 2026-12-18 evidence file (BAC/DOV/MAR/MCD)
  and the 2026-12-24 residual evidence (MSFT);
- special-cash update nodes (BGSF 2025-09-16, ABIO 2024-08-26, GNTY 2025-09-18):
  build SPECIAL_CASH_DIVIDEND from the follow-up release; explicit exchange
  ex-dividend date is used when stated, otherwise the record-date derivation;
- LARK 2024/2025: the stock-dividend reference uses the co-declared cash
  dividend payable date as ex_date (same convention as 2026; cash dividend
  prediction is in the same task);
- LQR 2024-02-12: 50% stock dividend distribution-date release supplies the
  explicit ex-dividend date 2024-03-04;
- ZYME 2025-11-18: "approximately 6%" buyback ratio -> 0.06 (candidate numeric
  convention).
No GT values are read; only source text and explicit co-task facts.
"""
from __future__ import annotations

import re
from decimal import Decimal

from .ca_followup_reextract import apply_special_cash_exdate, extract_ex_dividend_date
from .ca_regular_cash_reextract import build_missed_prediction, extract_regular_cash_fields
from .ca_rights_reextract import clean_text

DATE = r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\.?\s+\d{1,2},?\s+\d{4}"
MONTHS = {m[:3].lower(): i + 1 for i, m in enumerate(
    ["January", "February", "March", "April", "May", "June", "July",
     "August", "September", "October", "November", "December"])}


def _iso(s: str):
    m = re.search(r"([A-Za-z]+)\.?\s+(\d{1,2}),?\s+(\d{4})", s or "")
    if not m or m.group(1)[:3].lower() not in MONTHS:
        return None
    return f"{int(m.group(3)):04d}-{MONTHS[m.group(1)[:3].lower()]:02d}-{int(m.group(2)):02d}"


def _snip(t: str, m, pad: int = 90) -> str:
    return t[max(0, m.start() - pad):m.end() + pad][:300]


def _with_source_url(record: dict) -> dict:
    """Adapt a residual evidence record to ca_regular_cash's source schema."""
    out = dict(record)
    urls = out.get("source_urls") or []
    if "source_url" not in out:
        out["source_url"] = out.get("source_url") or (urls[0] if urls else "")
    if "retrieved_url" not in out and len(urls) > 1:
        out["retrieved_url"] = urls[1]
    return out


def build_special_cash_update(record: dict) -> dict:
    """Build a SPECIAL_CASH_DIVIDEND prediction for a follow-up update node."""
    pred = build_missed_prediction(_with_source_url(record))
    pred = dict(pred)
    pred["action_type"] = "SPECIAL_CASH_DIVIDEND"
    text = record.get("text") or ""
    if extract_ex_dividend_date(text)[0]:
        pred, _ = apply_special_cash_exdate(pred, text)
    pred["residual_reextract"] = {"version": "special-cash-update-v1",
                                  "evidence_file": "data/ca11-229-residual-evidence-2026-12-24.json"}
    pred["case_state"] = "human_review_required"
    return pred


def build_regular_cash_missed(record: dict) -> dict:
    pred = build_missed_prediction(_with_source_url(record))
    pred["residual_reextract"] = {"version": "regular-cash-missed-v1",
                                  "evidence_file": "data/ca11-229-residual-evidence-2026-12-24.json"
                                  if record.get("ticker") == "MSFT" else "data/ca11-regular-cash-evidence-2026-12-18.json"}
    return pred


def build_stock_bonus_update(record: dict) -> dict:
    """LQR: 50% stock dividend; explicit ex-date in the distribution-date release."""
    t = clean_text(record.get("text") or "")
    m_ratio = re.search(r"(\d+(?:\.\d+)?)%\s+stock\s+dividend", t, re.I)
    m_ex = re.search(r"ex-dividend\s+date\s+(?:is|of|on)\s+(" + DATE + r")", t, re.I)
    if not m_ratio or not m_ex:
        return None
    ratio = m_ratio.group(1) + "%"
    ex_date = _iso(m_ex.group(1))
    ticker = record["ticker"].upper()
    identity = {"ticker": ticker, "cik": str(record.get("cik") or "").zfill(10),
                "name": record.get("issuer_name") or ticker}
    fields = {"split_ratio": ratio, "split_direction": "bonus", "ex_date": ex_date,
              "issuer_identity": identity}
    statuses = {"split_ratio": "PRESENT", "split_direction": "DERIVED",
                "ex_date": "PRESENT", "issuer_identity": "PRESENT"}
    basis = {"split_ratio": "explicit", "split_direction": "derived_from_stock_dividend",
             "ex_date": "explicit"}
    quotes = {"split_ratio": _snip(t, m_ratio), "split_direction": _snip(t, m_ratio),
              "ex_date": _snip(t, m_ex)}
    return {
        "action_type": "STOCK_OR_BONUS_DIVIDEND", "subtype": None,
        "fields": fields, "field_status": statuses, "field_basis": basis, "quotes": quotes,
        "sources": [
            {"url": u, "form": "REGULATOR",
             "filed": record.get("published") or record.get("announcement_date"),
             "title": record.get("source_title") or ""}
            for u in (record.get("source_urls") or [record.get("source_url")]) if u
        ],
        "residual_reextract": {"version": "stock-bonus-update-v1",
                               "evidence_file": "data/ca11-229-residual-evidence-2026-12-24.json"},
        "case_state": "human_review_required",
    }


def apply_buyback_ratio(pred: dict, record: dict):
    """ZYME: explicit approximately 6% -> numeric ratio 0.06."""
    if str(pred.get("action_type") or "").upper() != "BUYBACK_OR_TENDER":
        return pred, []
    t = clean_text(record.get("text") or "")
    m = re.search(r"approximately\s+(\d+(?:\.\d+)?)\s*%\s+of", t, re.I)
    if not m:
        return pred, []
    value = format((Decimal(m.group(1)) / Decimal(100)).normalize(), "f")
    # normalize() may output exponent form for some values; 6% -> 0.06
    if "E" in value.upper():
        value = format(Decimal(m.group(1)) / Decimal(100), "f")
    fields = dict(pred.get("fields") or {})
    if fields.get("buyback_ratio") == value:
        return pred, []
    fields["buyback_ratio"] = value
    statuses = dict(pred.get("field_status") or {})
    statuses["buyback_ratio"] = "PRESENT"
    basis = dict(pred.get("field_basis") or {})
    basis["buyback_ratio"] = "explicit"
    quotes = dict(pred.get("quotes") or {})
    quotes["buyback_ratio"] = _snip(t, m)
    out = dict(pred)
    out["fields"] = fields; out["field_status"] = statuses; out["field_basis"] = basis; out["quotes"] = quotes
    out["residual_reextract"] = {"version": "buyback-ratio-v1",
                                 "evidence_file": "data/ca11-229-residual-evidence-2026-12-24.json"}
    return out, ["buyback_ratio"]


def apply_lark_co_declared_exdate(item: dict):
    """Set LARK stock-dividend ex_date to the co-declared cash dividend payment date."""
    preds = item.get("predictions") or []
    cash = next((p for p in preds if p.get("action_type") == "REGULAR_CASH_DIVIDEND"), None)
    stocks = [p for p in preds if p.get("action_type") == "STOCK_OR_BONUS_DIVIDEND"]
    if not cash or not stocks:
        return item, []
    d = (cash.get("fields") or {}).get("payment_date")
    changed = []
    if not d:
        return item, []
    for stock in stocks:
        fields = dict(stock.get("fields") or {})
        if fields.get("ex_date") == d:
            continue
        fields["ex_date"] = d
        statuses = dict(stock.get("field_status") or {})
        statuses["ex_date"] = "PRESENT"
        basis = dict(stock.get("field_basis") or {})
        basis["ex_date"] = "co_declared_cash_payable_date"
        quotes = dict(stock.get("quotes") or {})
        quotes["ex_date"] = (cash.get("quotes") or {}).get("payment_date") or f"cash dividend paid {d}"
        stock["fields"] = fields; stock["field_status"] = statuses; stock["field_basis"] = basis; stock["quotes"] = quotes
        stock["residual_reextract"] = {"version": "lark-co-declared-cash-payable-date-v1",
                                       "fields": ["ex_date"]}
        changed.append(stock.get("action_type"))
    return item, changed
