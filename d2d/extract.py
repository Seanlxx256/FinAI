"""Deterministic field extraction with verbatim evidence spans.

Every extractor returns the value AND the exact slice of document text that
supports it. Nothing here calls a model, so the same bytes always produce the
same fields -- a prerequisite for a reproducible routing experiment.
"""

import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from datetime import date, timedelta
from pathlib import Path

from .textutil import parse_date

DATE_FRAG = (r"(?:[A-Za-z]{3,9}\.?\s+\d{1,2}(?:st|nd|rd|th)?,?\s+\d{4}"
             r"|\d{4}-\d{2}-\d{2}"
             r"|\d{1,2}(?:st|nd|rd|th)?\s+[A-Za-z]{3,9}\.?,?\s+\d{4})")

AMOUNT_RX = re.compile(
    r"dividend(?:s)?\s+(?:of\s+|in\s+the\s+amount\s+of\s+)?"
    r"(?P<cur>US\$|USD\s?|C\$|CAD\s?|EUR\s?|\u20ac|\$)?\s*"
    r"(?P<amt>\d*\.\d+|\d+(?:\.\d+)?)"
    r"\s*(?P<per>per\s+(?:common\s+|ordinary\s+)?share)", re.I)

# Table cell rows put the security class between the words and the rate:
# BKR "Cash dividend per Class A common stock $ 0.23 a share". The rate still
# follows a dividend phrase and is followed by "a/per share", so this stays
# anchored even though the class name sits in between.
DIVIDEND_SHARE_AMOUNT_RX = re.compile(
    r"dividend[^.\n]{0,90}?(?P<cur>US\$|C\$|\$)\s?(?P<amt>\d+\.\d{2,4})"
    r"\s+(?:a|per)\s+(?:common\s+|ordinary\s+)?share", re.I)

# Financial statements write the rate after the label:
# SCHW "Dividends declared per common share 19 % — $ 0.32".
DECLARED_PER_SHARE_AMOUNT_RX = re.compile(
    r"dividends?\s+declared\s+per\s+(?:common\s+)?share[^.\n]{0,60}?"
    r"(?P<cur>US\$|C\$|\$)\s?(?P<amt>\d+\.\d{2,4})", re.I)

# A raise states the target rate after "to": ABBV "73 per share to $1.82 per
# share beginning with the dividend payable on February 16, 2027".
INCREASE_TO_AMOUNT_RX = re.compile(
    r"\bto\s+(?P<cur>US\$|C\$|\$)\s?(?P<amt>\d+\.\d{2,4})\s+per\s+share", re.I)

# The rate may follow the security class: BKR "Cash dividend per Class A
# common stock $ 0.23 $ 0.23".
DIVIDEND_AFTER_CLASS_AMOUNT_RX = re.compile(
    r"dividend\s+per\s+(?:Class\s+[A-Z]\s+)?(?:common|ordinary|capital)\s+stock\s*"
    r"(?P<cur>US\$|C\$|\$)\s?(?P<amt>\d*\.\d{2,4})", re.I)

# An explicit per-share rate can precede the dividend noun.
PREPOSED_DIVIDEND_AMOUNT_RX = re.compile(
    r"(?<![\w.])(?P<cur>US\$|USD|C\$|CAD|EUR|€|\$)\s*"
    r"(?P<amt>\d*\.\d+|\d+)\s+"
    r"(?:(?:quarterly|monthly|semi[- ]?annual|regular|special|supplemental|cash)\s+){0,4}"
    r"dividend\s+(?P<per>per\s+(?:common\s+|ordinary\s+)?share)\b", re.I)

# Some declarations write the amount in words and repeat it in parentheses.
# Require the two representations to agree before exposing an amount candidate.
_WORD_AMOUNT_RX = re.compile(
    r"\bdividend of (?:(?P<dollars>[a-z]+(?:[- ][a-z]+)?) dollars?(?: and )?)?"
    r"(?:(?P<cents>[a-z]+(?:[- ][a-z]+)?) cents?)?\s*\("
    r"(?P<cur>US\$|USD\s*|\$)\s*(?P<amt>\d+(?:\.\d+)?)\)\s*"
    r"(?P<per>per\s+(?:common\s+|ordinary\s+)?share)\b",re.I)
_SMALL_NUMBERS = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
_TENS = dict(zip("twenty thirty forty fifty sixty seventy eighty ninety".split(),range(20,100,10)))


def _two_digit_number(value):
    if not value:
        return 0
    words = value.lower().replace("-"," ").split()
    if len(words)==1:
        return _SMALL_NUMBERS.index(words[0]) if words[0] in _SMALL_NUMBERS else _TENS.get(words[0])
    if len(words)==2 and words[0] in _TENS and words[1] in _SMALL_NUMBERS[1:10]:
        return _TENS[words[0]]+_SMALL_NUMBERS.index(words[1])
    return None


def _written_value(match):
    dollars, cents = (_two_digit_number(match.group(k)) for k in ("dollars","cents"))
    if (match.group("dollars") or match.group("cents")) and dollars is not None and cents is not None:
        return Decimal(dollars)+Decimal(cents)/100
    return None


def written_amount_conflicts(text):
    conflicts = []
    for match in _WORD_AMOUNT_RX.finditer(text):
        written = _written_value(match)
        if written is not None and written != Decimal(match.group("amt")):
            conflicts.append({"written":str(written),"numeric":match.group("amt"),
                              "quote":match.group(),"span":list(match.span())})
    return conflicts


_LEARNED = None


def _learned_patterns():
    """Active patterns mined from prior model-only field reads (see experience)."""
    global _LEARNED
    if _LEARNED is None:
        from .experience import load_activated
        _LEARNED = load_activated(Path(__file__).resolve().parent.parent / "data" / "learned_field_patterns.json")
    return _LEARNED


def _strict_amounts(text):
    yield from AMOUNT_RX.finditer(text)
    yield from DIVIDEND_SHARE_AMOUNT_RX.finditer(text)
    yield from DECLARED_PER_SHARE_AMOUNT_RX.finditer(text)
    yield from INCREASE_TO_AMOUNT_RX.finditer(text)
    yield from DIVIDEND_AFTER_CLASS_AMOUNT_RX.finditer(text)
    yield from PREPOSED_DIVIDEND_AMOUNT_RX.finditer(text)
    for match in _WORD_AMOUNT_RX.finditer(text):
        if _written_value(match) == Decimal(match.group("amt")):
            yield match
    yield from FROM_TO_INCREASE_RX.finditer(text)
    for rx in _learned_patterns().get("amount", []):
        yield from rx.finditer(text)


# Dividend-increase releases say "to X from Y", never "dividend of X".
# Realty Income's 137th increase was missed entirely for this reason.
#
# The trailing "from Y" was later dropped: Emerson writes "declared a 7%
# quarterly cash dividend increase to $0.595 per share ... payable December 10"
# with no prior rate quoted at all. Requiring "from" lost the amount while the
# independent date regexes still fired, producing the tell-tale signature of
# SUPPORTED dates next to a MISSING amount.
INCREASE_RX = re.compile(
    r"dividend\s+(?:increase\s+)?to\s+(?P<cur>US\$|USD\s?|C\$|CAD\s?|\$)?\s*"
    r"(?P<amt>\d*\.\d+|\d+(?:\.\d+)?)\s*"
    r"(?P<per>per\s+(?:common\s+|ordinary\s+)?share)", re.I)

# "a 20% increase in its quarterly dividend, to $0.15 per share from $0.125 per
# share": here the NEW rate comes first (the "to" value) and the prior rate
# follows. Kept separate from INCREASE_RX so the plain "dividend to $X" phrasing
# is unchanged.
TO_FROM_INCREASE_RX = re.compile(
    r"(?:dividend\s*,?\s*)?to\s+(?P<cur>US\$|USD\s?|C\$|CAD\s?|\$)?\s*"
    r"(?P<amt>\d*\.\d+|\d+(?:\.\d+)?)\s*"
    r"(?P<per>per\s+(?:common\s+|ordinary\s+)?share)\s+from\s+"
    r"(?:US\$|USD\s?|C\$|CAD\s?|\$)?\s*\d+(?:\.\d+)?\s*"
    r"per\s+(?:common\s+|ordinary\s+)?share", re.I)

# "declared an increase ... from $1.73 per share to $1.82 per share": the prior
# rate comes first, the new rate is still the "to" value.
FROM_TO_INCREASE_RX = re.compile(
    r"from\s+(?:US\$|USD\s?|C\$|CAD\s?|\$)?\s*\d+(?:\.\d+)?\s*per\s+(?:common\s+|ordinary\s+)?share"
    r"\s+to\s+(?P<cur>US\$|USD\s?|C\$|CAD\s?|\$)?\s*"
    r"(?P<amt>\d*\.\d+|\d+(?:\.\d+)?)\s*"
    r"(?P<per>per\s+(?:common\s+|ordinary\s+)?share)", re.I)

# Issuers insert the security between "dividend" and the amount:
#   Paychex: "a regular quarterly cash dividend on Paychex common stock of
#             $1.19 per share, payable on November 25, 2026"
# The gap is bounded and must end in a stock/share noun, so this cannot reach
# across into an unrelated figure. The value itself stays strict: digits
# followed immediately by "per share".
STOCK_QUALIFIED_RX = re.compile(
    r"dividend(?:s)?\s+(?:on|for)\s+(?:[\w.&'\u2019\-]+\s+){0,5}?"
    r"(?:common\s+stock|common\s+shares|ordinary\s+shares|capital\s+stock)\s+of\s+"
    r"(?P<cur>US\$|USD\s?|C\$|CAD\s?|EUR\s?|\u20ac|\$)?\s*"
    r"(?P<amt>\d*\.\d+|\d+(?:\.\d+)?)\s*"
    r"(?P<per>per\s+(?:common\s+|ordinary\s+)?share)", re.I)

# "a quarterly cash dividend of $0.27" without an immediate "per share"
AMOUNT_RX_LOOSE = re.compile(
    r"(?:cash\s+)?dividend\s+of\s+(?P<cur>US\$|USD\s?|C\$|CAD\s?|\$)?\s*"
    r"(?P<amt>\d*\.\d+|\d+(?:\.\d+)?)", re.I)

PAY_RX = re.compile(r"(?:payable|paid)\s+"
                     # "payable on or about January 8, 2027" is common (HPE).
                     r"(?:in\s+(?:cash|U\.?S\.?\s+dollars?|dollars?|USD)\s+)?"
                     r"(?:(?:on|before)(?:\s+or\s+(?:about|before|approximately|thereabouts?))?\s+"
                     r"|to\s+shareholders\s+on\s+)?(?P<d>" + DATE_FRAG + r")", re.I)
PAY_RX2 = re.compile(r"payment\s+date\s*[:：]?\s*(?:of\s+|is\s+|will\s+be\s+)?(?P<d>"
                       + DATE_FRAG + r")", re.I)
# "will pay its quarterly dividend of $X per share on DATE" (NVDA).
PAY_RX3 = re.compile(r"\bpay\b.{0,120}?\bon\s+(?P<d>" + DATE_FRAG + r")", re.I)

RECORD_RX = re.compile(
    r"(?:share\s?holders|stock\s?holders|share\s?owners|holders|owners)\s+of\s+record\s+"
    # filers insert a security qualifier here, e.g. XOM: "of record of common
    # stock at the close of business on November 16, 2026"
    r"(?:of\s+(?:the\s+)?(?:(?:(?-i:[A-Z][A-Z0-9]{0,8}(?:[.-][A-Z0-9]{1,3})?)|our)\s+)?(?:common\s+stock|capital\s+stock)\s+)?"
    # GOOGL: "of record for each of the company's Series A and B shares as of …"
    r"(?:for\s+each\s+of\s+[^.;]{0,90}?\s+)?"
    r"(?:as\s+of\s+|at\s+|on\s+)?(?:the\s+close\s+of\s+business\s*(?:\([^)]{0,80}\))?\s*(?:on\s+|of\s+)?)?"
    r"(?P<d>" + DATE_FRAG + r")", re.I)
RECORD_RX2 = re.compile(r"record\s+date\s*[:：]?\s*(?:of\s+|is\s+|will\s+be\s+)?(?P<d>"
                          + DATE_FRAG + r")", re.I)

TRANSFER_RECORD_RX = re.compile(
    r"holders of (?:common (?:stock|shares)|ordinary shares) as shown on the transfer records "
    r"of the (?:company|corporation) (?:at the close of business )?on (?P<d>"+DATE_FRAG+r")",re.I)

EX_RX = re.compile(
    r"ex[-\s]?(?:dividend\s+)?date\s+(?:of\s+|is\s+|will\s+be\s+)?(?P<d>" + DATE_FRAG + r")", re.I)

DECLARED_RX = re.compile(r"\b(declared|declares|announced|announces|approved)\b", re.I)
SPECIAL_RX = re.compile(r"\bspecial\s+(?:cash\s+)?dividend\b", re.I)
STOCK_DIV_RX = re.compile(r"\b(stock\s+dividend|share\s+dividend|stock\s+split|share\s+split)\b", re.I)
_SHARE_CLASS_DIV_PREFIX_RX = re.compile(
    r"(?:\b(?:common|preferred|capital|ordinary|voting|treasury|per)|"
    r"\bclass\s+[a-z0-9]+(?:\s+common)?)\s+$",
    re.I,
)
_STOCK_SPLIT_ONLY_RX = re.compile(r"\b(stock\s+split|share\s+split)\b", re.I)
_STOCK_DIV_ONLY_RX = re.compile(r"\b(?:stock|share)\s+dividends?\b", re.I)


def has_stock_distribution_phrase(text: str, *, include_splits: bool = True) -> bool:
    """Return True for actual stock/share dividends (and optionally splits),
    ignoring cash dividends phrased as 'common stock dividend' or 'preferred stock dividend'."""
    if not text:
        return False
    if include_splits and _STOCK_SPLIT_ONLY_RX.search(text):
        return True
    for match in _STOCK_DIV_ONLY_RX.finditer(text):
        prefix = text[max(0, match.start() - 32):match.start()]
        if _SHARE_CLASS_DIV_PREFIX_RX.search(prefix):
            continue
        return True
    return False
ROC_RX = re.compile(r"\breturn\s+of\s+capital\b", re.I)

_SENT_BREAK = re.compile(r"(?<=[.;])\s+")


@dataclass
class RawExtraction:
    field_name: str
    value: object
    raw_value: str
    quote: str
    span: tuple[int, int]
    extractor: str
    # EXACT = about this event; RATE_ONLY = a standing rate for another period.
    period_scope: str = "EXACT"


_BOUNDARY_RX = re.compile(r"(?:\.\s)|(?:[\u2022\u25cf\u00b7\|\n\r\t])")


def _sentence_around(text: str, start: int, end: int, pad: int = 320) -> str:
    """The declaration sentence only.

    Press releases list declarations as bullets with no terminal period, so
    splitting on ". " alone ran the quote into neighbouring marketing text. That
    made the same release look different on sec.gov and on the issuer site, and
    defeated same-declaration detection. Bullets, pipes and newlines are
    boundaries too.
    """
    lo = max(0, start - pad)
    hi = min(len(text), end + pad)
    left = None
    for m in _BOUNDARY_RX.finditer(text, lo, start):
        left = m
    right = _BOUNDARY_RX.search(text, end, hi)
    lo = left.end() if left else lo
    hi = right.start() if right else hi
    return text[lo:hi].strip()


# An annualised rate is not a per-payment distribution. PepsiCo's 10-Q says
# "a 4% increase in our annualized dividend to $5.92 per share from $5.69";
# the increase pattern happily read 5.92 as the dividend. Reject on wording.
_ANNUALISED_RX = re.compile(
    r"\bannual(?:ized|ised|ized)?\b|\bper\s+annum\b|\bfull[\s-]year\b", re.I)


def _first_usable_amount(text: str):
    """First amount match whose own sentence is not an annual/aggregate figure."""
    for find in (_strict_amounts, INCREASE_RX.finditer, TO_FROM_INCREASE_RX.finditer, STOCK_QUALIFIED_RX.finditer, AMOUNT_RX_LOOSE.finditer):
        for mm in find(text):
            q = _sentence_around(text, mm.start(), mm.end())
            if _ANNUALISED_RX.search(q) or _ANNUAL_TOTAL_RX.search(q):
                continue
            return mm
    return None


def _values_eq_str(a: str, b) -> bool:
    try:
        return Decimal(a) == Decimal(str(b))
    except Exception:
        return False


def _amount(cur: str | None, amt: str) -> tuple[Decimal, str, bool]:
    """Returns (value, currency, currency_is_explicit)."""
    try:
        val = Decimal(amt)
    except InvalidOperation:
        raise ValueError(f"unparseable amount {amt!r}")
    c = (cur or "").strip().upper().replace(" ", "")
    if c in ("US$", "USD"):
        return val, "USD", True
    if c in ("C$", "CAD"):
        return val, "CAD", True
    if c in ("EUR", "\u20ac"):
        return val, "EUR", True
    if c == "$":
        # Bare '$' is ambiguous in isolation; treated as a derivation, not a quote.
        return val, "USD", False
    return val, "", False


def extract_dividend_fields(text: str) -> list[RawExtraction]:
    out: list[RawExtraction] = []
    if not text:
        return out
    # A table cell boundary can split a decimal ("$ 0." | "23" -> "$ 0. 23").
    # Joining it is a textual repair, not a guess: the digits are adjacent in
    # the source row (BKR "Cash dividend per Class A common stock $ 0.23").
    text = re.sub(r"(?<=\d)\.\s+(?=\d{2,4}(?!\d))", ".", text)
    # Some tables drop the leading zero: SCHW "to $.32 per share".
    text = re.sub(r"\$\s*\.(\d{2})(?!\d)", r"$0.\1", text)

    # Guard against silently picking one of several distributions in the same
    # document (e.g. a regular monthly plus a supplemental dividend). When the
    # per-share amount is ambiguous we emit no amount evidence at all, which
    # forces an explicit unresolved state rather than a guess.
    amounts = []
    for mm in _strict_amounts(text):
        try:
            v, _, _ = _amount(mm.groupdict().get("cur"), mm.group("amt"))
        except ValueError:
            continue
        if v not in amounts:
            amounts.append(v)
    ambiguous = len(amounts) > 1

    # An ambiguity caused by a named supplemental/special component is not the
    # same as an unexplained ambiguity. Emit every distinct per-share amount with
    # its own quote so the adjudicator can recognise SCOPE_DIFFERENCE and refuse,
    # instead of the extractor silently dropping the field and hiding the issue.
    # Scoped: a stray "additional" 80 pages away must not turn a plain
    # declaration into a multi-component one and emit every number in the file.
    # A raise names the OLD rate and the NEW one ("from $1.73 to $1.82 per
    # share"). The target rate is the declared amount, so it wins the ambiguity.
    if ambiguous:
        _targets = list(INCREASE_TO_AMOUNT_RX.finditer(text))
        if len(_targets) == 1:
            _m = _targets[0]
            try:
                _val, _ccy, _explicit = _amount(_m.group("cur"), _m.group("amt"))
            except ValueError:
                _val = None
            if _val is not None:
                _span = (_m.start(), _m.end())
                _quote = _sentence_around(text, *_span)
                out.append(RawExtraction("distribution_amount", _val, _m.group("amt"),
                                         _quote, _span, "amount_increase_target_v1"))
                if _ccy:
                    out.append(RawExtraction("currency", _ccy, (_m.group("cur") or "").strip(),
                                             _quote, _span, "currency_explicit_v1"))
                out.extend(_dates_and_currency(text))
                out.extend(_explicit_currency(text))
                return out
    _scope_named = any(_SCOPE_NAMED_RX.search(text[lo:hi])
                       for lo, hi in declaration_windows(text))
    if ambiguous and _scope_named:
        seen = set()
        for mm in _strict_amounts(text):
            try:
                val, ccy, explicit = _amount(mm.groupdict().get("cur"), mm.group("amt"))
            except ValueError:
                continue
            if val in seen:
                continue
            seen.add(val)
            span = (mm.start(), mm.end())
            quote = _sentence_around(text, *span)
            out.append(RawExtraction("distribution_amount", val, mm.group("amt"),
                                     quote, span, "amount_per_share_multi_component_v1"))
        return out + _dates_and_currency(text)

    # When several per-share numbers appear, a declaration verb identifies which
    # one is THE declaration. Realty Income's 10-Q lists every monthly increase
    # in a table plus one "we declared a dividend of $0.2715" subsequent event;
    # without this the ambiguity guard discarded the whole document.
    if ambiguous and not _scope_named:
        declared = []
        for mm in _strict_amounts(text):
            q = _sentence_around(text, mm.start(), mm.end())
            if _ANNUALISED_RX.search(q) or _ANNUAL_TOTAL_RX.search(q):
                continue
            if DECLARED_RX.search(q):
                try:
                    v, _, _ = _amount(mm.groupdict().get("cur"), mm.group("amt"))
                except ValueError:
                    continue
                if v not in declared:
                    declared.append(v)
        if len(declared) == 1:
            ambiguous = False
            m = next(mm for mm in _strict_amounts(text)
                     if _values_eq_str(mm.group("amt"), declared[0]))
            val, ccy, explicit = _amount(m.groupdict().get("cur"), m.group("amt"))
            span = (m.start(), m.end())
            quote = _sentence_around(text, *span)
            out.append(RawExtraction("distribution_amount", val, m.group("amt"),
                                     quote, span, "amount_declared_disambiguated_v1"))
            out.extend(_dates_and_currency(text))
            out.extend(_explicit_currency(text))
            return out

    if ambiguous:
        clause_amount, clause_currency = _common_clause_amount(text)
        if clause_amount is not None:
            out.append(clause_amount)
            if clause_currency:
                out.append(RawExtraction("currency", clause_currency,
                                         clause_amount.quote, "", (0, 0),
                                         "currency_clause_v1"))
            out.extend(_dates_and_currency(text))
            out.extend(_explicit_currency(text))
            out.extend(_split_adjusted_amount(text))
            out.extend(_board_approval_date(text))
            return out

    m = _first_usable_amount(text)
    if m and not ambiguous:
        val, ccy, explicit = _amount(m.groupdict().get("cur"), m.group("amt"))
        span = (m.start(), m.end())
        quote = _sentence_around(text, *span)
        out.append(RawExtraction("distribution_amount", val, m.group("amt"),
                                 quote, span, "amount_per_share_v1"))
        if ccy:
            out.append(RawExtraction("currency", ccy,
                                     (m.groupdict().get("cur") or "").strip(),
                                     quote, span,
                                     "currency_explicit_v1" if explicit
                                     else "currency_symbol_derived_v1"))

    out.extend(_dates_and_currency(text))
    out.extend(_explicit_currency(text))
    out.extend(_split_adjusted_amount(text))
    out.extend(_board_approval_date(text))
    return out


# "a dividend ... in the amount of $0.25 per share (or $0.125 per share
# post-split)": the post-split rate is the event amount, and the basis/pre-split
# rate are fields of their own.
_SPLIT_ADJUSTED_RX = re.compile(
    r"amount\s+of\s+(?:US\$|USD\s?|\$)?(?P<pre>\d+(?:\.\d+)?)\s+per\s+share\s*"
    r"\(\s*or\s+(?:US\$|USD\s?|\$)?(?P<post>\d+(?:\.\d+)?)\s+per\s+share\s+"
    r"post[-\s]?split\s*\)", re.I)
_BOARD_APPROVED_RX = re.compile(
    r"meeting\s+held\s+on\s+(?P<d>" + DATE_FRAG + r")[^.]{0,120}?board\s+of\s+directors\s+"
    r"(?:approved|declared|authorized)", re.I)


def _split_adjusted_amount(text: str) -> list[RawExtraction]:
    match = _SPLIT_ADJUSTED_RX.search(text or "")
    if not match:
        return []
    pre, post = match.group("pre"), match.group("post")
    span = (match.start(), match.end())
    quote = _sentence_around(text, *span)
    return [
        RawExtraction("distribution_amount", post, post, quote, span, "split_adjusted_amount_v1"),
        RawExtraction("amount_basis", "post_split", "post-split", quote, span, "post_split_basis_v1"),
        RawExtraction("pre_split_amount", pre, pre, quote, span, "pre_split_amount_v1"),
    ]


def _board_approval_date(text: str) -> list[RawExtraction]:
    match = _BOARD_APPROVED_RX.search(text or "")
    if not match:
        return []
    value = parse_date(match.group("d"))
    if value is None:
        return []
    span = (match.start("d"), match.end("d"))
    return [RawExtraction("board_approval_date", value.isoformat(), match.group("d"),
                          _sentence_around(text, *span), span, "board_approval_date_v1")]


_SCOPE_NAMED_RX = re.compile(r"\b(?:supplemental|special|additional|extra)\b", re.I)

# Explicit currency statements. Without these, `currency` could only ever be a
# DERIVATION from a bare "$", so a source saying CAD in words went unnoticed.
_CCY_WORDS = (
    (re.compile(r"\b(?:in|paid\s+in|payable\s+in)\s+Canadian\s+dollars\b", re.I), "CAD"),
    (re.compile(r"\b(?:in|paid\s+in|payable\s+in)\s+(?:U\.?S\.?|United\s+States)\s+dollars\b", re.I), "USD"),
    (re.compile(r"\b(?:in|paid\s+in|payable\s+in)\s+euros?\b", re.I), "EUR"),
    (re.compile(r"\(\s*(CAD|USD|EUR|GBP|CHF|JPY|HKD|AUD)\s*\)"), None),
    (re.compile(r"\b(?:C\$|US\$|CA\$)"), None),
)


def _explicit_currency(text: str) -> list[RawExtraction]:
    """Currency stated for THIS distribution, not anywhere in the filing.

    Scanning the whole document read PepsiCo's euro-denominated bond notes
    ("these notes, issued in euros") and returned EUR for a USD dividend.
    Same failure class as the whole-document shape sentinel: a 10-K mentions
    many currencies, most of them nothing to do with the distribution.
    """
    out = []
    wins = declaration_windows(text)
    if not wins:
        return out
    for lo, hi in wins:
        region = text[lo:hi]
        for rx, fixed in _CCY_WORDS:
            m = rx.search(region)
            if not m:
                continue
            tok = m.group(0)
            if fixed:
                code = fixed
            else:
                g = (m.group(1) if m.groups() else tok).upper().replace(" ", "")
                code = {"C$": "CAD", "CA$": "CAD", "US$": "USD"}.get(g, g)
            span = (lo + m.start(), lo + m.end())
            quote = _sentence_around(region, m.start(), m.end())
            if not _DIV_WORD_RX.search(quote):
                continue
            if any(o.value == code for o in out):
                continue
            out.append(RawExtraction("currency", code, tok, quote, span,
                                     "currency_explicit_statement_v1"))
    return out


_CLASS_CLAUSE_RX = re.compile(
    r"dividend\s+of\s+\$?([\d][\d,]*(?:\.\d+)?)\s+per\s+share\s+on\s+"
    r"([^.;]{0,150}?)(?=\s+and\s+a\s+quarterly|\s+and\s+the\s+|$|[.;])", re.I)


def _common_clause_amount(text: str):
    """One paragraph, two securities: return the amount whose class phrase is
    the common one (GOOGL declares preferred and Class A/B/C together)."""
    found = []
    for match in _CLASS_CLAUSE_RX.finditer(text):
        if NON_COMMON_RX.search(match.group(2)):
            continue
        try:
            value, currency, _ = _amount(match.group(1), match.group(1))
        except ValueError:
            continue
        found.append((match, value, currency))
    if len(found) != 1:
        return None, None
    match, value, currency = found[0]
    span = (match.start(), match.end())
    return (RawExtraction("distribution_amount", value, match.group(1),
                          _sentence_around(text, *span), span, "amount_common_clause_v1"),
            currency)


def _dates_and_currency(text: str) -> list[RawExtraction]:
    out: list[RawExtraction] = []
    for rx, name, tag in ((PAY_RX, "pay_date", "pay_payable_v1"),
                          (PAY_RX2, "pay_date", "pay_paymentdate_v1"),
                          (PAY_RX3, "pay_date", "pay_on_v1"),
                          (RECORD_RX, "record_date", "record_holders_v1"),
                          (RECORD_RX2, "record_date", "record_recorddate_v1"),
                          (TRANSFER_RECORD_RX, "record_date", "transfer_record_date_v1"),
                          (EX_RX, "ex_date", "ex_explicit_v1")):
        if any(o.field_name == name for o in out):
            continue
        mm = rx.search(text)
        # A declaration that pays a preferred series first would otherwise win
        # every date role. Prefer a match whose own sentence is not about a
        # non-common security (GOOGL: preferred 11-15 vs common 12-14).
        if mm is not None:
            def _local_window(match):
                return text[max(0, match.start() - 90):match.end() + 40]
            if NON_COMMON_RX.search(_local_window(mm)):
                for _candidate in rx.finditer(text):
                    if not NON_COMMON_RX.search(_local_window(_candidate)):
                        mm = _candidate
                        break
        if not mm:
            continue
        d = parse_date(mm.group("d"))
        if d is None:
            continue
        span = (mm.start(), mm.end())
        out.append(RawExtraction(name, d, mm.group("d"),
                                 _sentence_around(text, *span), span, tag))
    for name, tag in (("pay_date", "learned_pay_v1"), ("record_date", "learned_record_v1"),
                      ("ex_date", "learned_ex_v1")):
        if any(o.field_name == name for o in out):
            continue
        for rx in _learned_patterns().get(name, []):
            mm = rx.search(text)
            if not mm:
                continue
            d = parse_date(mm.group("d"))
            if d is None:
                continue
            span = (mm.start(), mm.end())
            out.append(RawExtraction(name, d, mm.group("d"),
                                     _sentence_around(text, *span), span, tag))
            break
    out.extend(_explicit_currency(text))
    return out


_INSTALLMENT_RX = re.compile(
    r"dividend\s+(?:of\s+|in\s+the\s+amount\s+of\s+)?(?:US\$|USD\s?|\$)?\s*(?P<total>\d+(?:\.\d+)?)\s+per\s+share"
    r"[^.]{0,140}?payable\s+in\s+(?P<count>\d+|two|three|four|five)\s+installments?\s+of\s+"
    r"(?:US\$|USD\s?|\$)?\s*(?P<per>\d+(?:\.\d+)?)\s+per\s+share", re.I)
_INSTALLMENT_DATES_RX = re.compile(
    rf"on\s+({DATE_FRAG})\s*\(\s*record\s+date\s+({DATE_FRAG})\s*\)", re.I)


def extract_installments(text: str) -> list[dict]:
    """One declaration paid in several installments -> one term set per installment.

    Example: "declared a dividend of $2.00 per share, payable in two installments
    of $1.00 per share on January 22, 2027 (record date December 16, 2026) and on
    July 13, 2027 (record date June 11, 2027)". The total is not the event amount;
    each installment is its own event. Returns [] when the text is not this shape.
    """
    match = _INSTALLMENT_RX.search(text or "")
    if not match:
        return []
    per = Decimal(match.group("per"))
    total = Decimal(match.group("total"))
    if per <= 0:
        return []
    tail = text[match.end():match.end() + 700]
    out = []
    for dates in _INSTALLMENT_DATES_RX.finditer(tail):
        pay = parse_date(dates.group(1))
        record = parse_date(dates.group(2))
        if pay and record:
            out.append({"amount": format(per.normalize(), "f"),
                        "record_date": record.isoformat(), "pay_date": pay.isoformat()})
    if len(out) < 2:
        return []
    # The declaration total and the installment position are fields in their own
    # right: "a dividend of $2.00 payable in two installments of $1.00".
    for index, installment in enumerate(out, 1):
        installment["declaration_total"] = format(total.normalize(), "f")
        installment["installment_count"] = len(out)
        installment["installment_number"] = index
    return out


def classify_event(text: str) -> tuple[str, list[str]]:
    """Return an event-type suggestion plus flags, without overwriting the claim.

    Flags are read from the declaration neighbourhood, not the whole page.
    Paychex's press release was classified STOCK_DISTRIBUTION because the IR
    navigation menu contains a link titled "Stock Split History". That refused
    ex-date derivation and blocked a case whose four other fields were all
    supported. Whole-document scanning was already measured and rejected for
    the shape sentinel; this function had not been converted.

    When no declaration window exists there is no amount to anchor on, so the
    whole text is still scanned. That is the conservative direction: a document
    describing only a stock distribution must not lose its flag just because it
    quotes no cash figure.
    """
    wins = declaration_windows(text)
    region = " ".join(text[lo:hi] for lo, hi in wins) if wins else text
    flags: list[str] = []
    if SPECIAL_RX.search(region):
        flags.append("SPECIAL_DIVIDEND")
    if ROC_RX.search(region):
        flags.append("RETURN_OF_CAPITAL")
    if has_stock_distribution_phrase(region, include_splits=True):
        flags.append("STOCK_DISTRIBUTION")
    has_cash_amount = _first_usable_amount(text) is not None
    if has_cash_amount and DECLARED_RX.search(text):
        return "CASH_DISTRIBUTION", flags
    if has_cash_amount:
        return "CASH_DISTRIBUTION_UNDECLARED", flags
    return "UNKNOWN", flags


def extract_dividend_table(raw_html: str, normalized: str,
                           anchor: dict | None = None, *,
                           competing_rows: list | None = None) -> list[RawExtraction]:
    """Select a row on date agreement. The grid and field bindings are shared with shadow."""
    from .content.tables import extract_tables
    from .dividend_tables import dividend_table_rows

    best_score = -1
    best_rows = {}
    for row in dividend_table_rows(normalized, extract_tables(raw_html, normalized)):
        fields = row["fields"]
        if (not row["span"] or "distribution_amount" not in fields or "record_date" not in fields
                or not {"pay_date", "ex_date"}.intersection(fields)
                or row["errors"].get("currency") == "conflicting_currency_tokens"):
            continue
        score = 0
        if anchor:
            for key in ("record_date", "pay_date"):
                if anchor.get(key) and key in fields:
                    difference = abs((anchor[key] - fields[key]["value"]).days)
                    score += 3 if difference == 0 else 1 if difference <= 3 else -4
        if score > best_score:
            best_score = score
            best_rows.clear()
        if score == best_score:
            signature = tuple(cell["text"].casefold() for cell in row["cells"])
            # Distinct announced components can share all their numerical values.
            components = tuple(re.findall(r"\b(?:regular|special|supplemental)\b", row["context"].casefold()))
            best_rows.setdefault((signature, components), row)
    if not best_rows or (anchor and best_score <= 0):
        return []
    if len(best_rows) > 1:
        if competing_rows is not None:
            competing_rows.extend({
                "quote": row["quote"], "span": row["span"], "amount": str(row["fields"]["distribution_amount"]["value"]),
                "dates": {key: field["value"].isoformat() for key, field in row["fields"].items()
                          if key in ("record_date", "pay_date", "ex_date")},
            } for row in best_rows.values())
        return []
    row = next(iter(best_rows.values()))
    extractions = []
    for key, field in row["fields"].items():
        if key == "declaration_date":
            continue
        if key == "currency":
            extractor = "currency_symbol_derived_v1" if field.get("derived") else "currency_explicit_v2"
        else:
            extractor = "table_amount_v2" if key == "distribution_amount" else "table_date_v2"
        extractions.append(RawExtraction(key, field["value"], field["raw"],
                                         row["quote"], tuple(row["span"]), extractor))
    return extractions


def extract_from_document(doc, anchor: dict | None = None,
                          embedded: bool = True) -> list[RawExtraction]:
    """Sentence extraction first; fall back to table extraction for fields the
    sentences did not supply. `anchor` carries the claim's DATES only, used to
    pick the right row when a document lists several quarters."""
    out = extract_dividend_fields(doc.text)
    have = {e.field_name for e in out}
    if {"distribution_amount", "record_date", "pay_date"}.issubset(have):
        return out
    from .content.decode import snapshot_markup
    # A synthetic document (e.g. one rebuilt from the archive) has no snapshot
    # on disk; the sentence extraction above is all it can offer.
    try:
        raw = snapshot_markup(doc)
    except OSError:
        return out
    if not raw:
        return out
    for e in extract_dividend_table(raw, doc.text, anchor):
        if e.field_name not in have:
            out.append(e)
            have.add(e.field_name)

    # ---- Fallback: the page renders client-side -----------------------------
    # HTTP 200 with a large body and no readable dividend text usually means the
    # table is built by JS. The rows are still in the bytes, inside a JSON
    # payload. Recover the markup and run the SAME extractors and rules on it.
    if embedded and not {"distribution_amount", "record_date", "pay_date"}.issubset(have):
        from .embedded import recover_html
        from .textutil import html_to_text
        rec_html = recover_html(raw)
        if rec_html:
            rec_text = html_to_text(rec_html)
            for e in extract_dividend_fields(rec_text):
                if e.field_name not in have:
                    e.extractor += "+embedded"
                    out.append(e)
                    have.add(e.field_name)
            for e in extract_dividend_table(rec_html, rec_text, anchor):
                if e.field_name not in have:
                    e.extractor += "+embedded"
                    out.append(e)
                    have.add(e.field_name)
    return out


def mentions_security(text: str, name: str | None, ticker: str) -> bool:
    """Loose identity check for non-SEC sources. SEC identity is structural (CIK)."""
    hay = text.lower()
    if ticker and re.search(r"\b" + re.escape(ticker.lower()) + r"\b", hay):
        return True
    if name:
        core = re.sub(r"\b(inc|corp|corporation|company|co|ltd|plc|holdings|group)\b\.?",
                      "", name.lower()).strip(" ,.")
        core = re.sub(r"\s+", " ", core)
        if len(core) >= 4 and core in hay:
            return True
    return False

# --------------------------------------------------------------------------
# Content presence vs extraction success.
#
# MAIN's IR page carries "$0.27 Per Share" regular monthly plus "$0.30 Per
# Share" supplemental, but the multi-amount ambiguity guard (correctly) refuses
# to guess a single value. Returning "no evidence" there must NOT be recorded
# as "this page has nothing" -- that permanently skips a productive page.
# --------------------------------------------------------------------------
_MONEY_PER_SHARE_RX = re.compile(
    r"(?:US\$|C\$|\$)\s?\d+\.\d{2,4}\)?\s*(?:per\s+(?:common\s+|ordinary\s+)?share|a\s+share|/\s*share)", re.I)
_DIVIDEND_WORD_RX = re.compile(r"\bdividend|\bdistribution\b", re.I)


def has_distribution_content(text: str) -> bool:
    """True when the document plausibly carries a distribution declaration.

    Deliberately looser than the extractors: it only decides whether a retrieval
    target is worth revisiting, never what the field values are.
    """
    if not _DIVIDEND_WORD_RX.search(text):
        return False
    return bool(_MONEY_PER_SHARE_RX.search(text)
                or AMOUNT_RX.search(text)
                or PREPOSED_DIVIDEND_AMOUNT_RX.search(text)
                or AMOUNT_RX_LOOSE.search(text))


# --------------------------------------------------------------------------
# Unrecognised event-shape sentinel
#
# The field contract can only catch "the values disagree". It cannot catch
# "this is not the kind of event the AF formula assumes". An optional/scrip
# dividend has a perfectly clean amount, currency and two dates -- every field
# check passes even though the cash dividend adjustment model is inapplicable.
#
# This sentinel is a VETO, not an extractor: it never produces a field value and
# never resolves anything. It only decides whether to abstain. Same design rule
# as has_distribution_content(): recognition may be loose, valuation may not.
#
# Patterns are deliberately multi-word. Bare "elect" would fire on "election of
# directors" in almost every 8-K; bare "optional" on boilerplate. Every pattern
# below was checked against the real snapshot corpus for false positives.
# --------------------------------------------------------------------------
SHAPE_PATTERNS: tuple[tuple[str, re.Pattern], ...] = (
    ("CASH_OR_STOCK_ELECTION",
     re.compile(r"\belect(?:ion)?\s+(?:to\s+)?(?:receive|take)\b"
                r"|\bin\s+cash\s+or\s+in\s+(?:newly\s+issued\s+)?shares\b"
                r"|\b(?:cash|shares)\s+or\s+(?:in\s+)?(?:newly\s+issued\s+)?(?:shares|stock)\b",
                re.I)),
    # A plain DRIP is deliberately NOT a veto: most plans buy shares on the open
    # market and leave the cash dividend untouched. Mentioning one is not an
    # anomaly. Only an election to take NEWLY ISSUED shares instead of cash is,
    # which CASH_OR_STOCK_ELECTION and SCRIP_ALTERNATIVE already cover.
    ("SCRIP_ALTERNATIVE",
     re.compile(r"\bscrip\s+(?:dividend|alternative|option)\b"
                r"|\bin\s+lieu\s+of\s+(?:a\s+)?cash\s+dividend\b", re.I)),
    ("STOCK_SETTLED_DIVIDEND",
     re.compile(r"\b(?:satisfied|settled|paid)\s+by\s+(?:the\s+)?issue\s+of\s+"
                r"(?:new\s+|additional\s+)?shares\b", re.I)),
    # "the annual dividend will be paid in four quarterly installments" is
    # ordinary practice, not an anomaly -- excluded via _ANNUAL_TOTAL_RX below.
    ("INSTALMENT_PAYMENT",
     re.compile(r"\b(?:two|three|four|equal)\s+(?:equal\s+)?inst(?:al|all)ments?\b"
                r"|\bpaid\s+in\s+inst(?:al|all)ments?\b", re.I)),
    ("CONDITIONAL_DECLARATION",
     re.compile(r"\bsubject\s+to\s+(?:the\s+)?"
                r"(?:shareholder|stockholder|board|regulatory|approval)"
                r"\w*\s+approval\b"
                r"|\bremains?\s+subject\s+to\s+approval\b"
                r"|\bconditional\s+upon\s+(?:shareholder|approval)\b", re.I)),
    # A quote can be reproduced perfectly and still not entail the claim.
    # "expects to declare $0.27" contains the same amount, currency and pay date
    # as "has declared $0.27", so field comparison passes and the case used to
    # reach VERIFIED. Measured before this existed: expects / proposed /
    # recommends all returned VERIFIED on an otherwise-identical declaration.
    # Only "subject to shareholder approval" was caught, which is the one
    # phrasing an issuer rarely uses in a press release.
    #
    # Every alternative below was scanned against all 704 real snapshots inside
    # the declaration window before being added: zero hits. That is the same
    # measurement that killed whole-document scanning twice already.
    ("NON_FINAL_DECLARATION",
     re.compile(r"\b(?:expects?|expected|intends?|anticipated?|anticipates?|plans?)"
                r"\s+to\s+declare\b"
                r"|\b(?:board|directors)\s+(?:has\s+|have\s+)?proposed\b"
                r"|\bproposed\s+(?:cash\s+|quarterly\s+|regular\s+|special\s+|annual\s+)?dividend\b"
                r"|\brecommend(?:s|ed|ing)?\s+(?:a\s+|the\s+|that\s+the\s+board\s+approve\s+a\s+)?"
                r"(?:cash\s+|quarterly\s+|regular\s+|special\s+)?dividend\b"
                r"|\bfor\s+(?:shareholder|stockholder)\s+approval\b"
                r"|\bpending\s+(?:shareholder|stockholder|board|regulatory)\s+approval\b"
                r"|\bwould\s+be\s+payable\b"
                r"|\bif\s+approved\b", re.I)),
)


_ANNUAL_TOTAL_RX = re.compile(r"\bannual\s+(?:dividend|distribution)\b", re.I)
_DIV_WORD_RX = re.compile(r"\b(?:dividend|distribution)\b", re.I)

# A pending-declaration phrase can appear in a sentence that is NOT about the
# event being verified: a withdrawal, a shareholder vote that failed, or a
# closed prior year. Two real constructions were measured being blocked by such
# an aside sitting next to a genuine declaration:
#   "... has declared $0.27 ... Shareholders last year rejected a proposed
#    dividend of $0.50."
#   "... has declared $0.27 ... The Company no longer expects to declare a
#    special dividend."
# Both should verify; the aside is not the declaration.
#
# The suppression is deliberately double-gated. A qualified sentence is ignored
# ONLY when the same region also carries an unnegated final declaration. So a
# document whose sole content is "no longer expects to declare" stays BLOCKED --
# there the phrase really is the whole story. Bare "previously" is NOT a
# qualifier: "previously proposed, shareholders vote next month" is still pending.
_NEGATED_OR_CLOSED_RX = re.compile(
    r"\bno\s+longer\b"
    r"|\b(?:does|do|did|will|shall|has|have|had)\s+not\b"
    r"|\b(?:doesn't|don't|didn't|won't|hasn't|haven't)\b"
    r"|\bnever\b"
    r"|\b(?:reject(?:s|ed|ing)?|withdrew|withdrawn|withdraws?|abandoned|"
    r"rescinded|cancelled|canceled|voted\s+down|declined\s+to)\b"
    r"|\blast\s+(?:year|quarter)\b|\bprior\s+year\b|\bin\s+(?:19|20)\d{2}\b",
    re.I)

# A final declaration is a completed act, stated without negation. Present or
# perfect tense only; "will be approved" and "if approved" are not final.
_FINAL_DECL_RX = re.compile(
    r"\b(?:has|have)\s+(?:declared|approved|authorized|authorised)\b"
    r"|\bdeclared\s+a\b|\bdeclares\s+a\b"
    r"|\b(?:board|directors)\b[^|]{0,80}?\b(?:declared|declares|approved)\b"
    r"|\btoday\s+(?:announced|declared)\b", re.I)


def _has_final_declaration(region: str) -> bool:
    for m in _DIV_WORD_RX.finditer(region):
        sent = _sentence_around(region, m.start(), m.end())
        if _FINAL_DECL_RX.search(sent) and not _NEGATED_OR_CLOSED_RX.search(sent):
            return True
    return False


def declaration_windows(text: str, pad: int = 420) -> list[tuple[int, int]]:
    """Text regions that actually state a per-share distribution.

    Scanning the whole document was measured and rejected: 35 of 474 real
    snapshots matched, and almost all were director-compensation elections,
    Form 4 insider purchases, severance instalments or IR navigation links.
    A 7.4% false-positive rate would block healthy cases.

    So the sentinel only reads the neighbourhood of an actual per-share amount.
    No amount, no scan.
    """
    wins = []
    for find in (_strict_amounts, INCREASE_RX.finditer, TO_FROM_INCREASE_RX.finditer, STOCK_QUALIFIED_RX.finditer, AMOUNT_RX_LOOSE.finditer):
        for m in find(text):
            lo = max(0, m.start() - pad)
            hi = min(len(text), m.end() + pad)
            if wins and any(lo < b and hi > a for a, b in wins):
                continue
            wins.append((lo, hi))
        if wins:
            break
    return wins


def event_shape_flags(text: str) -> list[dict]:
    """Recognised-but-unsupported event shapes, scoped to the declaration.

    A hit means the declaration describes something the five-field cash contract
    does not model. It does NOT mean the extracted values are wrong, and this
    function never produces a value.
    """
    out = []
    if not text:
        return out
    seen = set()
    for lo, hi in declaration_windows(text):
        region = text[lo:hi]
        for name, rx in SHAPE_PATTERNS:
            m = rx.search(region)
            if not m:
                continue
            quote = _sentence_around(region, m.start(), m.end())
            # The shape must be about the distribution itself, not about some
            # other election or payment schedule that happens to sit nearby.
            if not _DIV_WORD_RX.search(quote):
                continue
            if name == "INSTALMENT_PAYMENT" and _ANNUAL_TOTAL_RX.search(quote):
                continue
            if (name == "NON_FINAL_DECLARATION"
                    and _NEGATED_OR_CLOSED_RX.search(quote)
                    and _has_final_declaration(region)):
                continue
            if name in seen:
                continue
            seen.add(name)
            out.append({"shape": name, "token": m.group(0), "quote": quote})
    return out


# --------------------------------------------------------------------------
# Security class, scoped to the declaration.
#
# Resolving ticker -> CIK proves the ISSUER, not the security. A preferred or
# Class B distribution carries a different per-share amount and a different AF
# input, so matching it against a common-stock claim is a wrong-security
# verification even when every field agrees.
#
# Deliberately narrow: "Class A common stock" is still common and must not fire.
# Scanned against all 704 real snapshots before being added: zero hits.
# --------------------------------------------------------------------------
NON_COMMON_RX = re.compile(
    r"\bpreferred\s+(?:stock|shares|securities)\b"
    r"|\bpreference\s+shares\b"
    r"|\bdepositary\s+(?:shares|receipts)\b"
    # A bare "Class B common stock" is still a common security (GOOGL's
    # Class A/B/C are all common). Only an explicitly preferred class counts.
    r"|\bclass\s+[A-Z]\s+(?:[a-z]+\s+){0,2}preferred\s+(?:stock|shares|securities)\b", re.I)


def security_class_flags(text: str) -> list[dict]:
    """Declarations that are explicitly about a non-common security."""
    out = []
    if not text:
        return out
    seen = set()
    for lo, hi in declaration_windows(text):
        region = text[lo:hi]
        m = NON_COMMON_RX.search(region)
        if not m:
            continue
        quote = _sentence_around(region, m.start(), m.end())
        if not _DIV_WORD_RX.search(quote):
            continue
        tok = m.group(0).lower()
        if tok in seen:
            continue
        seen.add(tok)
        out.append({"token": m.group(0), "quote": quote})
    return out


# --------------------------------------------------------------------------
# Periodic-report footnote channel (amount only)
#
# A 10-Q/10-K is filed and SOX-certified, and it is a DIFFERENT document from
# the 8-K release -- not another copy of it. That makes it the only realistic
# route to genuinely independent corroboration in this corpus.
#
# But a footnote states an amount for a PERIOD, not a declaration with dates.
# So this channel emits the amount and nothing else. It can never anchor event
# identity, and it can never supply record/pay/ex dates.
# --------------------------------------------------------------------------
PERIODIC_AMOUNT_RX = (
    # "Cash dividends declared per common share were $1.4800 and $1.4225 for
    #  the 12 weeks ended ... respectively"  -> first value is the current period
    re.compile(r"cash\s+dividends?\s+declared\s+per\s+(?:common\s+)?share\s+"
               r"(?:were|was)\s+(?P<cur>\$|US\$)?\s*(?P<amt>\d*\.\d+|\d+)", re.I),
    # "the Company's quarterly cash dividend was $0.27 per share"
    re.compile(r"(?:quarterly|monthly|regular)\s+cash\s+dividend\s+was\s+"
               r"(?P<cur>\$|US\$)?\s*(?P<amt>\d*\.\d+|\d+)\s+per\s+(?:common\s+)?share",
               re.I),
    # "Dividends declared per common share $1.06"
    re.compile(r"dividends?\s+declared\s+per\s+(?:common\s+)?share\s+"
               r"(?P<cur>\$|US\$)?\s*(?P<amt>\d*\.\d+|\d+)", re.I),
)


_PERIOD_END_RX = re.compile(
    r"(?:\d+\s+weeks?\s+ended|quarter\s+ended|month\s+ended|as\s+of)\s+"
    r"(?P<d>[A-Z][a-z]+\.?\s+\d{1,2},?\s+\d{4})", re.I)
_PERIOD_LEN_RX = re.compile(r"(\d+)\s+weeks?\s+ended|(month)\s+ended", re.I)


def extract_periodic_amount(text: str, anchor=None) -> list[RawExtraction]:
    """Amount-only evidence from a periodic report. Never dates.

    Annualised rates and multi-period aggregates are rejected: a footnote often
    lists current and prior year side by side, and only the first is the current
    period. Anything ambiguous is dropped rather than guessed.

    `anchor` is the event's record/pay date. A footnote is EXACT-scope only when
    its own stated period contains that date; otherwise it merely establishes
    the standing rate (RATE_ONLY) and must not be counted as confirming this
    declaration. PepsiCo's footnote covers the 12 weeks ended 13 Jun 2026 while
    the event under test is the September payment -- same rate, other period.
    """
    out: list[RawExtraction] = []
    if not text:
        return out
    for rx in PERIODIC_AMOUNT_RX:
        m = rx.search(text)
        if not m:
            continue
        quote = _sentence_around(text, m.start(), m.end())
        if _ANNUALISED_RX.search(quote):
            continue
        try:
            val, ccy, _explicit = _amount(m.groupdict().get("cur"), m.group("amt"))
        except ValueError:
            continue
        if val <= 0:
            continue
        scope = "RATE_ONLY"
        pm = _PERIOD_END_RX.search(quote)
        if pm and anchor is not None:
            pend = parse_date(pm.group("d"))
            if pend:
                lm = _PERIOD_LEN_RX.search(quote)
                days = 31 if (lm and lm.group(2)) else (
                    int(lm.group(1)) * 7 if lm else 100)
                if pend - timedelta(days=days) <= anchor <= pend:
                    scope = "EXACT"
        out.append(RawExtraction("distribution_amount", val, m.group("amt"),
                                 quote, (m.start(), m.end()),
                                 "amount_periodic_footnote_v1", scope))
        break
    return out
