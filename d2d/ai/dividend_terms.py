"""Bounded US dividend prose terms used by the shared reference grounder."""

import re
from decimal import Decimal

from ..extract import (AMOUNT_RX, DATE_FRAG, INCREASE_RX, PREPOSED_DIVIDEND_AMOUNT_RX,
                       STOCK_QUALIFIED_RX)


BOARD_AUTHORIZATION = re.compile(
    r"\b(?:the\s+)?(?:board(?:\s+of\s+directors)?|directors)\s+"
    r"(?:(?:has|have)\s+)?authori[sz]ed\s+(?:(?:the\s+)?payment\s+of\s+)?(?:a|the|its)\s+"
    r"(?:(?:regular|ordinary|quarterly|monthly|annual|special|supplemental|cash)\s+){0,4}"
    r"dividend\b", re.I)
AUTHORIZATION = re.compile(r"\bauthori[sz]ed\b", re.I)
INCREASE_DECLARATION = re.compile(
    r"\b(?:declared|declares|approved)\s+an\s+increase\s+in\s+(?:its|the)\s+"
    r"(?:(?:common stock|common share|quarterly|monthly|annual|regular|cash)\s+){0,5}dividend\b", re.I)
TRANSFER_RECORD_DATE = re.compile(
    r"\b(?:holders|shareholders|stockholders)\s+of\s+(?:the\s+)?(?:common (?:stock|shares)|ordinary shares)"
    r"\s+as\s+(?:shown|listed|recorded)\s+on\s+(?:the\s+)?(?:stock\s+)?transfer\s+records"
    r"(?:\s+of\s+(?:the\s+)?(?:company|corporation|issuer))?\s+"
    r"(?:as\s+of\s+|at\s+)?(?:the\s+close\s+of\s+business\s+(?:on\s+|of\s+)?)"
    rf"(?P<d>{DATE_FRAG})(?!\d)", re.I)
CASH_PAYMENT_DATE = re.compile(
    rf"\b(?:payable|will\s+be\s+paid)\s+in\s+cash\s+on\s+(?P<d>{DATE_FRAG})(?!\d)", re.I)

_PER_SHARE = r"per\s+(?:(?:common|ordinary|preferred)\s+)?share\b"
_NUMBER = r"(?:\d*\.\d+|\d+(?:\.\d+)?)"
_CURRENCY = r"US\$|USD|C\$|CAD|EUR|€|\$"
_RATE = re.compile(rf"{_NUMBER}(?:\s*\))?\s*{_PER_SHARE}", re.I)
# "cash dividend for the fourth quarter of 2026 of $1.34 per share"
_PERIOD_RATE = re.compile(
    rf"\bdividends?\s+for\s+the\s+(?:first|second|third|fourth|fiscal|full[- ]year)\s+"
    rf"(?:quarter|year|period)\s+of\s+\d{{4}}\s+of\s+"
    rf"(?P<cur>{_CURRENCY})?\s*(?P<amt>{_NUMBER})\s+{_PER_SHARE}", re.I)
# A percentage is a change in the dividend, not the payable per-share rate.
RAISED_RATE = re.compile(
    r"\b(?:raised|increased)\s+its\s+(?:(?:quarterly|monthly|annual|ordinary|regular|cash)\s+){0,4}"
    rf"dividend\s+by\s+{_NUMBER}\s*%\s+to\s+(?P<cur>{_CURRENCY})\s*(?P<amt>{_NUMBER})\s+{_PER_SHARE}", re.I)
_OLD_RATE = re.compile(rf"\s*from\s+(?:{_CURRENCY})?\s*{_NUMBER}\s*{_PER_SHARE}", re.I)
_PRIOR_DIVIDEND = re.compile(
    r"\ban\s+(?:increase|decrease)\s+from\s+the\s+(?:prior|previous)\s+"
    r"(?:(?:regular|ordinary|quarterly|monthly|annual|cash)\s+){0,4}dividend\s+of\s+"
    rf"(?:{_CURRENCY})?\s*{_NUMBER}\s*{_PER_SHARE}", re.I)

def prior_dividend_comparison(text):
    """Find a comparator after an explicit declaration of a new per-share rate."""
    comparisons=list(_PRIOR_DIVIDEND.finditer(text))
    if len(comparisons)==1 and re.search(r"\b(?:declared|declares)\b",text[:comparisons[0].start()],re.I):
        prior=comparisons[0]
        if len(list(_RATE.finditer(text,0,prior.start())))==1:
            return prior
    return None
_BOARD_INCREASE_ACT = re.compile(
    r"\b(?:board(?:\s+of\s+directors)?|directors)\s+(?:(?:has|have)\s+)?"
    r"approved\s+(?:an?\s+)?(?:\d+(?:\.\d+)?%\s+)?increase\s+in\s+"
    r"(?:[\w’'-]+\s+){0,6}(?:cash\s+)?dividend\s*,?\s+(?=to\b)", re.I)
BOARD_INCREASE_RATE = re.compile(
    rf"\s*to\s+(?P<cur>{_CURRENCY})\s*(?P<amt>{_NUMBER})\s+(?P<per>{_PER_SHARE})", re.I)
# "declared an increase in the ... dividend from $X per share to $Y per share"
# puts the prior rate first; the new rate is still the "to" value.
_BOARD_INCREASE_FROM = re.compile(
    r"\b(?:board(?:\s+of\s+directors)?|directors)\s+(?:(?:has|have)\s+)?"
    r"(?:approved|declared)\s+(?:an?\s+)?(?:\d+(?:\.\d+)?%\s+)?increase\s+in\s+"
    r"(?:[\w’'-]+\s+){0,6}(?:cash\s+)?dividend\s*,?\s+(?=from\b)", re.I)


def board_increase_terms(text):
    """Select the new rate only when an approval and immediate to/from pair appear."""
    if approval := _BOARD_INCREASE_ACT.search(text):
        new = BOARD_INCREASE_RATE.match(text, approval.end())
        old = _OLD_RATE.match(text, new.end()) if new else None
        if old:
            return (approval, new, old)
    if approval := _BOARD_INCREASE_FROM.search(text):
        old = _OLD_RATE.match(text, approval.end())
        new = BOARD_INCREASE_RATE.match(text, old.end()) if old else None
        if new:
            return (approval, new, old)
    return None
_DUAL_RATE = re.compile(
    r"\bdividends?\s+(?:of\s+|in\s+the\s+amount\s+of\s+)?"
    r"(?P<words>[a-z0-9]+(?:[ -][a-z0-9]+){0,12})\s*"
    rf"\(\s*(?P<cur>{_CURRENCY})\s*(?P<amt>{_NUMBER})\s*\)\s*{_PER_SHARE}", re.I)
_DENOMINATED_RATE = re.compile(
    rf"\bdividends?\s+(?:of\s+)?\$?\s*(?P<amt>{_NUMBER})\s+"
    rf"(?P<cur>USD|CAD|EUR|GBP|AUD|JPY|CHF|U\.?\s*S\.? dollars?|Canadian dollars?|Australian dollars?)"
    rf"\s+(?P<per>{_PER_SHARE})", re.I)
_WORD_VALUES = {word: number for number, word in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split())}
_TENS = {word: number * 10 for number, word in enumerate(
    "twenty thirty forty fifty sixty seventy eighty ninety".split(), start=2)}


def _small_number(words):
    parts = words.replace("-", " ").split()
    if len(parts) == 1:
        return _WORD_VALUES.get(parts[0], _TENS.get(parts[0]))
    if len(parts) == 2 and parts[0] in _TENS and 1 <= _WORD_VALUES.get(parts[1], 0) <= 9:
        return _TENS[parts[0]] + _WORD_VALUES[parts[1]]
    return None


def _written_dollars(words):
    # Real declarations mix words and digits: "one dollar and 25 cents
    # ($1.25) per share". Accept either representation, but still require the
    # written form and the parenthesised number to agree in scan_rates().
    match = re.fullmatch(
        r"(?:(?P<d>[a-z0-9 -]+?)\s+dollars?(?:\s+and\s+|$))?"
        r"(?:(?P<c>[a-z0-9 -]+?)\s+cents?)?", words)
    if not match or not any(match.groupdict().values()):
        return None
    def number(part):
        if not part:
            return 0
        part = part.strip()
        if part.isdigit():
            return int(part)
        return _small_number(part)
    dollars = number(match["d"])
    cents = number(match["c"])
    if dollars is None or cents is None:
        return None
    return Decimal(dollars) + Decimal(cents) / 100


def scan_rates(text):
    """Identify new and prior rates without removing any original text."""
    rates = {(m.start(), m.end()): m
             for pattern in (AMOUNT_RX, _PERIOD_RATE, INCREASE_RX, STOCK_QUALIFIED_RX, _DUAL_RATE, RAISED_RATE,
                             _DENOMINATED_RATE, PREPOSED_DIVIDEND_AMOUNT_RX)
             for m in pattern.finditer(text)}
    old_spans = []
    if prior:=prior_dividend_comparison(text):
        old_spans.append(prior.span())
        rates={key:match for key,match in rates.items() if not prior.start()<=match.start()<prior.end()}
    errors = []
    if increased := board_increase_terms(text):
        _, new, old = increased
        rates[new.span()] = new
        old_spans.append(old.span())
    for match in rates.values():
        if "words" in match.groupdict():
            written = _written_dollars(match["words"].casefold())
            if written is None:
                errors.append("written_amount_unsupported")
            elif (match["cur"].upper() not in {"$", "US$", "USD", "C$", "CAD"}
                  or written != Decimal(match["amt"])):
                errors.append("written_numeric_amount_conflict")
        if INCREASE_RX.fullmatch(match[0]):
            old = _OLD_RATE.match(text, match.end())
            if old is not None:
                old_spans.append(old.span())
    observed = {hit.start() for hit in _RATE.finditer(text)}
    observed.update(match.start("amt") for match in _DENOMINATED_RATE.finditer(text))
    observed.update(match.start("amt") for match in PREPOSED_DIVIDEND_AMOUNT_RX.finditer(text))
    count = sum(not any(a <= start < b for a, b in old_spans) for start in observed)
    return list(rates.values()), count, errors
