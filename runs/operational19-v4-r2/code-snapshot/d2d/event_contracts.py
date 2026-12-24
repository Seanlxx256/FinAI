"""Multi-family corporate-action field and date-role contracts.

Cash dividends are already served by the formal verification pipeline. The other
families (forward/reverse stock split, spin-off, cash merger) use these contracts
for research, scheduling and human status until per-family discoverers and
acceptance pass. Derived from the teammate standalone project's multi-event
contracts and reconciled with FinAI's cash-distribution evidence contract.
"""

from datetime import date
from fractions import Fraction

FAMILIES = ("CASH_DIVIDEND", "STOCK_SPLIT", "REVERSE_STOCK_SPLIT", "SPIN_OFF", "CASH_MERGER")

DATE_ROLES = (
    "announcement_date", "disclosure_date", "filing_date", "ex_date", "record_date",
    "distribution_date", "pay_date", "effective_date", "legal_effective_date",
    "market_effective_date", "scheduled_trade_date", "scheduled_legal_effective_date",
    "completion_report_date", "completion_date", "cancellation_date",
)

ALIASES = {"payment_date": "pay_date", "amount": "amount_per_share"}

# Business-date roles that drive the scheduled / T-1 report for each family.
BUSINESS_ROLES = {
    "CASH_DIVIDEND": ("ex_date", "pay_date"),
    "STOCK_SPLIT": ("market_effective_date", "scheduled_trade_date"),
    "REVERSE_STOCK_SPLIT": ("market_effective_date", "scheduled_trade_date"),
    "SPIN_OFF": ("market_effective_date", "completion_date", "distribution_date"),
    "CASH_MERGER": ("completion_date",),
}

# Terms that must be evidenced before a formal verdict for each family.
REQUIRED = {
    "CASH_DIVIDEND": ("announcement_date", "ex_date", "record_date", "pay_date",
                      "amount_per_share", "currency"),
    "STOCK_SPLIT": ("market_date", "split_ratio", "share_class"),
    "REVERSE_STOCK_SPLIT": ("market_date", "split_ratio", "share_class"),
    "SPIN_OFF": ("market_date", "parent_ticker", "child_ticker", "child_per_parent", "record_date"),
    "CASH_MERGER": ("completion_date", "target", "cash_per_share"),
}


def normalize(fields):
    """Apply field aliases and drop explicit Nones."""
    return {ALIASES.get(k, k): v for k, v in fields.items() if v is not None}


def _iso(value):
    try:
        return date.fromisoformat(value) if isinstance(value, str) else None
    except ValueError:
        return None


def _ratio(terms):
    ratio = terms.get("split_ratio") or terms.get("new_per_old")
    if not isinstance(ratio, dict) or "new" not in ratio or "old" not in ratio:
        return None
    try:
        return Fraction(int(ratio["new"]), int(ratio["old"]))
    except (TypeError, ValueError, ZeroDivisionError):
        return None


def validate(family, fields):
    """Return missing terms and conflicts for a candidate event's terms.

    A conflict is a present-but-impossible value (wrong split direction, a
    dividend date that cannot precede/follow the anchor), as opposed to a missing
    term. ``verified`` is true only when neither exists.
    """
    if family not in REQUIRED:
        raise ValueError(f"unknown corporate-action family: {family}")
    terms = normalize(fields)
    missing = [name for name in REQUIRED[family] if terms.get(name) in (None, "")]
    conflicts = []
    if family in ("STOCK_SPLIT", "REVERSE_STOCK_SPLIT"):
        fraction = _ratio(terms)
        if fraction is None:
            if "split_ratio" not in missing:
                conflicts.append("split_ratio")
        elif family == "STOCK_SPLIT" and fraction <= 1:
            conflicts.append("split_ratio")
        elif family == "REVERSE_STOCK_SPLIT" and fraction >= 1:
            conflicts.append("split_ratio")
    if family == "CASH_DIVIDEND":
        announced = _iso(terms.get("announcement_date"))
        anchor = [d for d in (_iso(terms.get("record_date")), _iso(terms.get("ex_date"))) if d]
        pay = _iso(terms.get("pay_date"))
        if announced and anchor and announced > min(anchor):
            conflicts.append("announcement_date")
        if pay and anchor and pay < max(anchor):
            conflicts.append("pay_date")
    return {"family": family, "missing": missing, "conflicts": sorted(set(conflicts)),
            "verified": not missing and not conflicts}
