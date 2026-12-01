"""US-DIST field contract, reverse-derived from the Ulysses calculation spec.

Source of truth: Ulysses Related Document s5.a (Dividends and Other Distributions)

    AF_{t-1}^i = Price_{t-1}^i / (Price_{t-1}^i - Dist_t^i * (1 - Tax_t^i))

Only a small set of CA fields actually enter the calculation. Everything else
(Price, PriceFX, ActNOSH, Fee, Rate, Spread, DCF) comes from market / reference
data and is out of scope for document verification.

Criticality tiers
-----------------
* AF-critical  : enters the adjustment factor directly. Missing or conflicting
                 evidence here must block verification.
* cash-timing  : affects when cash lands, not the factor. Missing evidence here
                 downgrades to INDICATIVE rather than BLOCKED.

Ex-date note
------------
US issuer press releases normally state the record date and the payable date but
NOT the ex-date, which is set by exchange settlement convention. Ex-date is
therefore allowed to be evidenced by DERIVATION (record date under T+1) rather
than requiring a verbatim quotation. This mirrors workflow step 4 of the project
introduction: "supporting quotation OR explicit derivation".
"""

from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from datetime import date, timedelta

from .model import EvidenceMethod


@dataclass(frozen=True)
class FieldSpec:
    name: str
    kind: str                      # decimal | currency | date | text
    critical: bool                 # True = AF-critical
    allowed_methods: tuple[EvidenceMethod, ...]
    description: str


QUOT = (EvidenceMethod.QUOTATION,)
QUOT_OR_DERIV = (EvidenceMethod.QUOTATION, EvidenceMethod.DERIVATION)

US_DIST_FIELDS: tuple[FieldSpec, ...] = (
    FieldSpec("distribution_amount", "decimal", True, QUOT,
              "Per-share cash distribution. Enters 5.a as Dist_t."),
    FieldSpec("currency", "currency", True, QUOT_OR_DERIV,
              "Currency of the distribution. Must match the currency of Price_{t-1} in 5.a."),
    FieldSpec("ex_date", "date", True, QUOT_OR_DERIV,
              "Effective calculation date t for the adjustment. Usually derived from record date."),
    FieldSpec("record_date", "date", False, QUOT,
              "Shareholders-of-record date. Anchors the ex-date derivation."),
    FieldSpec("pay_date", "date", False, QUOT,
              "Payable date. Cash timing only; does not enter AF."),
)

FIELD_BY_NAME = {f.name: f for f in US_DIST_FIELDS}
CRITICAL_FIELDS = tuple(f.name for f in US_DIST_FIELDS if f.critical)
NON_CRITICAL_FIELDS = tuple(f.name for f in US_DIST_FIELDS if not f.critical)
REQUIRED_FIELDS = tuple(f.name for f in US_DIST_FIELDS)


# --------------------------------------------------------------------------
# Settlement convention used for the explicit ex-date derivation.
# US moved to T+1 on 2024-05-28; before that ex-date was one business day
# before the record date.
# --------------------------------------------------------------------------
T_PLUS_1_START = date(2024, 5, 28)


# --------------------------------------------------------------------------
# US exchange business-day calendar.
#
# The previous derivation only rolled Saturdays and Sundays back. That is wrong
# on roughly ten weekdays a year, and it silently produced an ex-date on a day
# the exchange was shut. Computed here rather than pulled from a dependency so
# the rule stays auditable and the project keeps its zero-dependency core.
#
# Known limit, stated rather than hidden: unscheduled closures (national days of
# mourning, hurricanes) cannot be derived from a rule. Those need a published
# calendar and are out of scope.
# --------------------------------------------------------------------------
def _easter(year: int) -> date:
    """Anonymous Gregorian computus. Good Friday is an exchange holiday."""
    a, b, c = year % 19, year // 100, year % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month = (h + l - 7 * m + 114) // 31
    day = ((h + l - 7 * m + 114) % 31) + 1
    return date(year, month, day)


def _nth_weekday(year: int, month: int, weekday: int, n: int) -> date:
    d = date(year, month, 1)
    return d + timedelta(days=(weekday - d.weekday()) % 7 + 7 * (n - 1))


def _last_weekday(year: int, month: int, weekday: int) -> date:
    d = date(year + (month == 12), (month % 12) + 1, 1) - timedelta(days=1)
    return d - timedelta(days=(d.weekday() - weekday) % 7)


def _observed(d: date) -> date:
    """Saturday holidays move to Friday, Sunday holidays to Monday."""
    if d.weekday() == 5:
        return d - timedelta(days=1)
    if d.weekday() == 6:
        return d + timedelta(days=1)
    return d


def exchange_holidays(year: int) -> set[date]:
    """Full-day NYSE closures. Columbus Day and Veterans Day are NOT included:
    the exchange trades on both."""
    h = {
        _nth_weekday(year, 1, 0, 3),        # Martin Luther King Jr. Day
        _nth_weekday(year, 2, 0, 3),        # Washington's Birthday
        _easter(year) - timedelta(days=2),  # Good Friday
        _last_weekday(year, 5, 0),          # Memorial Day
        _nth_weekday(year, 9, 0, 1),        # Labor Day
        _nth_weekday(year, 11, 3, 4),       # Thanksgiving
        _observed(date(year, 7, 4)),
        _observed(date(year, 12, 25)),
    }
    # When New Year's Day falls on a Saturday the exchange stays open on the
    # preceding Friday, so it is simply not a holiday that year.
    if date(year, 1, 1).weekday() != 5:
        h.add(_observed(date(year, 1, 1)))
    if year >= 2022:
        h.add(_observed(date(year, 6, 19)))  # Juneteenth
    return h


def is_business_day(d: date) -> bool:
    return d.weekday() < 5 and d not in exchange_holidays(d.year)


def prev_business_day(d: date) -> date:
    """Strictly before d."""
    d -= timedelta(days=1)
    while not is_business_day(d):
        d -= timedelta(days=1)
    return d


# A distribution of 25% or more of the security's value does not follow the
# ordinary convention: its ex-date can fall on the first business day AFTER
# payment. Testing that threshold needs a price, and the claim carries none.
# Rather than guess, derivation is refused for these shapes and an explicitly
# quoted ex-date is required.
_NON_DERIVABLE_FLAGS = frozenset(
    {"SPECIAL_DIVIDEND", "RETURN_OF_CAPITAL", "STOCK_DISTRIBUTION"})


def derive_ex_date(record_date: date,
                   event_flags: tuple[str, ...] | list[str] = ()) -> tuple[date | None, str]:
    """Explicit, auditable derivation of the ex-date from the record date.

    Returns (None, reason) when the convention cannot be applied safely; the
    caller must then treat the ex-date as unevidenced rather than invent one.
    """
    blocked = sorted(_NON_DERIVABLE_FLAGS.intersection(event_flags))
    if blocked:
        return None, (
            "Ex-date not derived: declaration is flagged " + ", ".join(blocked) + ". "
            "A distribution of 25% or more of the security's value can trade ex on "
            "the first business day AFTER payment, and the claim carries no price "
            "to test that threshold. An explicitly quoted ex-date is required."
        )
    if record_date >= T_PLUS_1_START:
        if is_business_day(record_date):
            return record_date, (
                "US T+1 settlement (effective 2024-05-28): ex-date equals the record "
                "date, which is an exchange business day. Derived, not quoted."
            )
        ex = prev_business_day(record_date)
        return ex, (
            "US T+1 settlement: the record date is not an exchange business day, so "
            "the ex-date is the preceding business day. Derived, not quoted."
        )
    return prev_business_day(record_date), (
        "Pre-2024-05-28 US T+2 settlement: ex-date is the exchange business day "
        "preceding the record date. Derived, not quoted."
    )


# --------------------------------------------------------------------------
# Deterministic semantic checks. These are the error classes that survive a
# naive string comparison but still break the calculation.
# --------------------------------------------------------------------------
def check_date_roles(ex_d: date | None, rec_d: date | None,
                     pay_d: date | None) -> list[str]:
    problems: list[str] = []
    if ex_d and rec_d:
        if ex_d > rec_d:
            problems.append("ex_date is after record_date; date roles look swapped")
        elif (rec_d - ex_d).days > 5:
            problems.append("ex_date is more than 5 days before record_date; "
                            "inconsistent with US settlement convention")
    if rec_d and pay_d and pay_d < rec_d:
        problems.append("pay_date precedes record_date")
    if ex_d and pay_d and pay_d < ex_d:
        problems.append("pay_date precedes ex_date")
    return problems


def quantise_like(value: Decimal, reference_raw: str) -> Decimal:
    """Preserve the precision disclosed in the source rather than rounding early."""
    if "." in reference_raw:
        places = len(reference_raw.split(".")[-1])
        return value.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)
    return value


# --------------------------------------------------------------------------
# Downstream impact: turn a field discrepancy into a valuation-error estimate.
# This is what ranks the human review queue, instead of a model confidence score.
# --------------------------------------------------------------------------
def af_dividend(price: Decimal, dist: Decimal, tax: Decimal = Decimal("0")) -> Decimal:
    """Ulysses 5.a adjustment factor."""
    denom = price - dist * (Decimal(1) - tax)
    if denom <= 0:
        raise ValueError("non-positive denominator in 5.a; distribution exceeds price")
    return price / denom


def af_delta(price: Decimal, claimed_dist: Decimal, evidenced_dist: Decimal,
             tax: Decimal = Decimal("0")) -> dict:
    """Relative holdings error caused by using the claimed instead of evidenced amount."""
    try:
        af_claim = af_dividend(price, claimed_dist, tax)
        af_true = af_dividend(price, evidenced_dist, tax)
    except ValueError as exc:
        return {"error": str(exc)}
    rel = (af_claim / af_true) - Decimal(1)
    out = {
        "af_claimed": str(af_claim),
        "af_evidenced": str(af_true),
        "relative_holdings_error": str(rel),
        "relative_holdings_error_pct": str((rel * 100).quantize(Decimal("0.0001"))),
        # The inputs are assumptions, not market data. Say so on every output
        # rather than only in a key name: 5.a's tax term is meant to be the
        # withholding rate of the issuer's country of incorporation (0 for a
        # short position), and no such rate table is implemented here.
        "price_basis": f"assumed {price}",
        "tax_rate": str(tax),
        "tax_basis": "assumed_zero_no_incorporation_rate_table",
        "illustrative": True,
    }
    # Show how much the missing tax term could move the answer, so the reader
    # can see the size of the assumption instead of trusting a single number.
    band = {}
    for t in (Decimal("0"), Decimal("0.15"), Decimal("0.30")):
        try:
            a_c = af_dividend(price, claimed_dist, t)
            a_t = af_dividend(price, evidenced_dist, t)
            band[str(t)] = str(((a_c / a_t - 1) * 100).quantize(Decimal("0.0001")))
        except ValueError:
            band[str(t)] = "undefined"
    out["holdings_error_pct_by_tax"] = band
    return out