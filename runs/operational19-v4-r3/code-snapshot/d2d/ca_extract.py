"""Generalized extraction for non-dividend corporate actions.

Cash dividends already have a full discoverer (``us_discovery`` + ``extract``).
The other families get pattern extractors here that produce the fields named by
``event_contracts.REQUIRED``, so the same validation applies. Patterns are
structural (ratio/cash/ticker phrasing), not hardcoded to specific companies.
"""

import re
from datetime import datetime
from decimal import Decimal, InvalidOperation

_MONTHS = ("January|February|March|April|May|June|July|August|September|October|November|December")
_US_DATE = rf"(?:{_MONTHS})\s+\d{{1,2}},\s+\d{{4}}"
_ISO_DATE = r"\d{4}-\d{2}-\d{2}"
_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
          "ten": 10, "twenty": 20}


def _parse_date(text):
    for pattern, fmt in ((_US_DATE, "%B %d, %Y"), (_ISO_DATE, "%Y-%m-%d")):
        m = re.search(pattern, text)
        if m:
            try:
                return datetime.strptime(m.group(0), fmt).date().isoformat()
            except ValueError:
                continue
    return None


def _ratio_new_old(text):
    """A split/ratio as {new, old} from N-for-M, N:M or word phrasing."""
    m = re.search(r"\b(\d+)\s*[-]?for[-]\s*(\d+)\b", text, re.I)
    if m:
        return {"new": int(m.group(1)), "old": int(m.group(2))}
    m = re.search(r"\b(\d+)\s*[:to]\s*(\d+)\b", text)
    if m:
        return {"new": int(m.group(1)), "old": int(m.group(2))}
    m = re.search(rf"\b({'|'.join(_WORDS)})\s*[- ]for[- ]\s*({'|'.join(_WORDS)})\b", text, re.I)
    if m:
        return {"new": _WORDS[m.group(1).lower()], "old": _WORDS[m.group(2).lower()]}
    return None


def _cash_per_share(text):
    m = re.search(r"\$?\s*(\d+(?:\.\d+)?)\s*(?:per share in cash|in cash per share)", text, re.I)
    if m:
        return {"amount": str(Decimal(m.group(1))), "currency_symbol": "$"}
    return None


def _ticker(text):
    m = re.search(r"\((?:NYSE|NASDAQ):\s*([A-Z]{1,5})\)", text)
    return m.group(1) if m else None


def extract_split(text):
    """Forward/reverse split: ratio, share class and dates."""
    fields = {}
    ratio = _ratio_new_old(text)
    if ratio:
        fields["new_per_old"] = ratio
        lowered = text.lower()
        if "reverse" in lowered:
            fields["component"] = "reverse"
        elif "forward" in lowered:
            fields["component"] = "forward"
        else:
            fields["component"] = "forward" if ratio["new"] > ratio["old"] else "reverse"
    if re.search(r"\bcommon stock\b", text, re.I):
        fields["share_class"] = "COMMON"
    m = re.search(r"(?:record date|of record).{0,40}?(" + _US_DATE + r")", text, re.I)
    if m:
        fields["record_date"] = _parse_date(m.group(1))
    m = re.search(r"(?:effective|split-adjusted basis|begin trading).{0,40}?(" + _US_DATE + r")", text, re.I)
    if m:
        fields["effective_date"] = _parse_date(m.group(1))
    return fields


def _to_int(token):
    token = token.lower()
    return _WORDS[token] if token in _WORDS else int(token)


def extract_spinoff(text):
    """Spin-off: parent/child, distribution ratio and completion."""
    fields = {}
    num = rf"(?:\d+|\b(?:{'|'.join(_WORDS)})\b)"
    m = re.search(rf"one share of ([A-Z][A-Za-z .&]+) for every ({num}) shares", text, re.I)
    if m:
        fields["child_name"] = m.group(1).strip()
        fields["child_per_parent"] = {"child": 1, "parent": _to_int(m.group(2))}
    m = re.search(rf"\b({num})\s*for[- ]every\s*({num})\b", text, re.I)
    if m and "child_per_parent" not in fields:
        fields["child_per_parent"] = {"child": _to_int(m.group(1)), "parent": _to_int(m.group(2))}
    m = re.search(r"(?:completed|spin-off).{0,60}?(" + _US_DATE + r")", text, re.I)
    if m:
        fields["completion_date"] = _parse_date(m.group(1))
    return fields


def extract_merger(text):
    """Merger: acquirer/target ticker, cash consideration and completion."""
    fields = {}
    tickers = re.findall(r"\((?:NYSE|NASDAQ):\s*([A-Z]{1,5})\)", text)
    if len(tickers) >= 2:
        fields["acquirer_ticker"] = tickers[0]
        fields["target_ticker"] = tickers[1]
    cash = _cash_per_share(text)
    if cash:
        fields["cash_per_share"] = cash
    m = re.search(r"(?:completed|completion of).{0,60}?(" + _US_DATE + r")", text, re.I)
    if m:
        fields["completion_date"] = _parse_date(m.group(1))
    return fields


def extract_ca(family, text):
    """Dispatch to the family extractor and return its fields."""
    if family in ("STOCK_SPLIT", "REVERSE_STOCK_SPLIT"):
        fields = extract_split(text)
        if family == "REVERSE_STOCK_SPLIT":
            fields["component"] = "reverse"
        return fields
    if family == "SPIN_OFF":
        return extract_spinoff(text)
    if family == "MERGER":
        return extract_merger(text)
    raise ValueError(f"no extractor for family: {family}")
