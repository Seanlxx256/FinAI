"""Detect competing US cash dividend components in announcement prose."""

import re
from decimal import Decimal


_RATE = re.compile(
    r"\b(?P<label>(?:(?:regular|ordinary|quarterly|monthly|special|supplemental|extra|"
    r"additional|cash)\s+){0,4})dividends?\s+"
    r"(?:on\s+(?:the\s+)?(?P<before>class\s+[A-Z0-9]+(?:\s+common)?\s+(?:stock|shares)|"
    r"(?:common|preferred)\s+(?:stock|shares))\s+)?(?:of\s+)?"
    r"(?P<currency>US\$|USD|C\$|CAD|\$)\s*(?P<amount>\d+(?:\.\d+)?|\.\d+)"
    r"\s+per\s+(?P<unit>common\s+|preferred\s+)?share\b"
    r"(?:\s+of\s+(?:the\s+)?(?P<after>class\s+[A-Z0-9]+(?:\s+common)?\s+(?:stock|shares)|"
    r"(?:common|preferred)\s+(?:stock|shares)))?", re.I)
_DECLARATION = re.compile(r"\b(?:declared|declares|approved|announced|announces)\b", re.I)
_HISTORICAL = re.compile(r"\b(?:previously|last quarter|prior quarter|prior year|a year ago)\b", re.I)
_COMPARISON_PREFIX = re.compile(
    r"\b(?:an\s+)?(?:increase|decrease)\s+(?:over|from)\s+(?:the\s+)?"
    r"(?:fiscal\s+\d{4}\s+)?(?:annual\s+|quarterly\s+)?$", re.I)
_COMPONENT = re.compile(r"\b(?:special|supplemental|extra|additional)\b", re.I)


def competing_dividends(text):
    """Return distinct nearby rates supported by an announcement clause.

    This identifies ambiguity and preserves its source spans. Dates and the
    claimed amount cannot resolve ambiguity between components in this contract.
    """
    rates = []
    for match in _RATE.finditer(text):
        left = max(0, match.start() - 220)
        prefix = re.split(r"(?<=[.;])\s+", text[left:match.start()])[-1]
        if _HISTORICAL.search(prefix) or _COMPARISON_PREFIX.search(prefix):
            continue
        component_match = _COMPONENT.search(match["label"])
        component = component_match[0].lower() if component_match else "ordinary"
        share_class = match["before"] or match["after"] or match["unit"] or ""
        share_class = re.sub(r"\s+(?:stock|shares)$", "", share_class.lower().strip())
        currency = {"US$": "USD", "C$": "CAD", "$": "USD-symbol"}.get(match["currency"].upper(), match["currency"].upper())
        rates.append((match, (_DECLARATION.search(prefix) is not None),
                      (component, share_class, currency, Decimal(match["amount"]))))

    for index, (first, declared, identity) in enumerate(rates):
        if not declared:
            continue
        candidates = [(first, identity)]
        for other, other_declared, other_identity in rates[index + 1:]:
            between = text[first.end():other.start()]
            if len(between) > 400:
                break
            explicit_component = other_identity[0] != "ordinary" or bool(other_identity[1])
            if not (other_declared or explicit_component or not re.search(r"[.;]\s", between)):
                continue
            if any(other_identity == prior for _, prior in candidates):
                continue
            candidates.append((other, other_identity))
        if len(candidates) > 1:
            return [{"quote": match[0], "span": [match.start(), match.end()],
                     "component": key[0], "share_class": key[1],
                     "currency_token": match["currency"], "amount": str(key[3])}
                    for match, key in candidates]
    return []
