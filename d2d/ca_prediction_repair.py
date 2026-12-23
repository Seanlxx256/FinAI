"""Evidence-backed normalization/repair for CA engine predictions.

The LLM sometimes returns an explicit quote for a field while leaving the field
empty (or copies an explicit transaction currency without mapping it to the
required cash currency).  This pass fills *only* empty fields using text already
extracted and quoted by the engine; it never overrides a non-empty field and
never invents a value without quote/context evidence.  It is idempotent and is
applied both when normalising a new prediction and when re-publishing a
snapshot (no new model calls).
"""
from __future__ import annotations

import re


def _non_empty(value) -> bool:
    return value not in (None, "", [], {})


def _election_language(quotes: dict) -> bool:
    text = " ".join(
        str(quotes.get(k) or "")
        for k in ("cash_term", "stock_term", "option_election", "consideration_type", "cash_ccy")
    )
    if not text.strip():
        return False
    patterns = (
        r"\beither\b.{0,240}\b(?:shares?|stock)\b.{0,240}\bor\b",   # "either (i) 0.4 shares ... or (ii) cash"
        r"\belect(?:ion|ed)?\b.{0,120}\b(?:cash|stock)\b",
        r"\b(?:cash|stock)\s+or\s+(?:cash|stock)\b",
        r"\boption\s+to\s+(?:receive|elect)\b",
    )
    return any(re.search(rx, text, re.I | re.S) for rx in patterns)


def repair_prediction_evidence(pred: dict) -> dict:
    """Return a repaired copy of one engine prediction (idempotent).

    Currently handles MERGER_AND_ACQUISITION evidence gaps:
    - cash_term: empty field but quotes.cash_term has an explicit $/USD amount
    - option_election: empty field but quote text describes an election
      ("either shares or cash", "elect", "cash or stock", "option to elect")
    - cash_ccy: empty field, explicit transaction currency present, and the deal
      has evidenced cash consideration / mixed consideration / an election
    """
    action = str(pred.get("action_type") or "").upper()
    if action != "MERGER_AND_ACQUISITION":
        return pred
    fields = dict(pred.get("fields") or {})
    statuses = dict(pred.get("field_status") or {})
    basis = dict(pred.get("field_basis") or {})
    quotes = pred.get("quotes") or {}
    changed = False

    ctype = str(fields.get("consideration_type") or "").strip().lower()
    quote_cash = str(quotes.get("cash_term") or "")

    if not _non_empty(fields.get("cash_term")) and quote_cash:
        match = re.search(r"(?:US\$|USD\s?|\$)\s*(\d+(?:\.\d+)?)", quote_cash)
        if match:
            fields["cash_term"] = match.group(1)
            statuses["cash_term"] = "PRESENT"
            basis["cash_term"] = "explicit"
            changed = True

    if not _non_empty(fields.get("option_election")) and _election_language(quotes):
        fields["option_election"] = {"election_type": "stock_or_cash"}
        statuses["option_election"] = "PRESENT"
        basis["option_election"] = "explicit"
        changed = True

    has_cash = _non_empty(fields.get("cash_term"))
    has_election = _non_empty(fields.get("option_election"))
    currency = fields.get("currency")
    if (
        not _non_empty(fields.get("cash_ccy"))
        and _non_empty(currency)
        and (ctype in ("cash", "mixed") or has_cash or has_election)
    ):
        fields["cash_ccy"] = currency
        statuses["cash_ccy"] = "PRESENT"
        basis["cash_ccy"] = basis.get("currency") or (
            "explicit" if str(currency).strip().upper() == "USD" else "context_derived"
        )
        changed = True

    # Cash-election deals can leave cash_term unresolved (the amount is a
    # conditional branch) while the transaction currency is still explicit in
    # the quoted cash branch, e.g. "(i) approximately $12.60 in cash".  Do not
    # infer USD blindly: require a cash-specific currency quote.
    if not _non_empty(fields.get("cash_ccy")) and (ctype in ("cash", "mixed") or has_cash or has_election):
        cash_quote = ""
        for key, value in quotes.items():
            text = str(value or "")
            m = re.search(
                r"(?:US\$|USD\s?|C\$|CAD\s?|EUR\s?|€|£|\$)\s*"
                r"[\d,]+(?:\.\d+)?\s+in\s+cash",
                text, re.I,
            )
            if not m:
                m = re.search(
                    r"cash\s+(?:consideration|payment)\s+of\s+"
                    r"(?:US\$|USD\s?|C\$|CAD\s?|EUR\s?|€|£|\$)\s*[\d,]+(?:\.\d+)?",
                    text, re.I,
                )
            if m:
                cash_quote = m.group(0)
                break
        if cash_quote:
            from .ca_pilot import _currency_with_basis
            code, ccy_basis = _currency_with_basis(cash_quote)
            if code:
                fields["cash_ccy"] = code
                statuses["cash_ccy"] = "PRESENT"
                basis["cash_ccy"] = ccy_basis or "symbol_derived"
                changed = True

    if not changed:
        return pred
    out = dict(pred)
    out["fields"] = fields
    out["field_status"] = statuses
    out["field_basis"] = basis
    return out
