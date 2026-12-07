"""Ground-truth database scope: event taxonomy and observation windows.

The ground truth is split into two layers so that recurring corporate actions
(dividends, return of capital, buybacks) are covered by a bounded 12-month window
while rare events (splits, bonus, rights, spin-offs, mergers) live in a multi-year
registry keyed by occurrence rather than a per-window scan.
"""

# The evaluation target taxonomy. "stock split or bonus" is split into forward
# split, reverse split and bonus issue so each record has one unambiguous type.
GROUND_TRUTH_FAMILIES = (
    "REGULAR_DIVIDEND", "SPECIAL_DIVIDEND", "RETURN_OF_CAPITAL",
    "STOCK_SPLIT", "REVERSE_STOCK_SPLIT", "BONUS_ISSUE", "RIGHTS_ISSUE",
    "PARTIAL_BUYBACK", "SPIN_OFF", "MERGER", "OTHER_CORPORATE_ACTION",
)

# Recurring events: a closed 12-month window (four quarterly cycles plus
# annual-ish special/return-of-capital/buyback events).
REGULAR_WINDOW = ("2025-12-01", "2026-11-30")
REGULAR_FAMILIES = ("REGULAR_DIVIDEND", "SPECIAL_DIVIDEND", "RETURN_OF_CAPITAL",
                    "PARTIAL_BUYBACK")

# Rare events: a 5-year registry. These do not occur every year for a fixed
# 46-stock universe, so the truth is keyed by occurrence, not by window.
RARE_WINDOW = ("2021-01-01", "2026-12-07")
RARE_FAMILIES = ("STOCK_SPLIT", "REVERSE_STOCK_SPLIT", "BONUS_ISSUE", "RIGHTS_ISSUE",
                 "SPIN_OFF", "MERGER")


def classify(family, component=None, terms=None):
    """Map a canonical event family (+component) to a ground-truth family."""
    terms = terms or {}
    if family == "CASH_DIVIDEND":
        comp = str(component or "").lower()
        if comp in ("special", "supplemental"):
            return "SPECIAL_DIVIDEND"
        if comp in ("return_of_capital", "return-of-capital") or terms.get("amount_basis") == "return_of_capital":
            return "RETURN_OF_CAPITAL"
        return "REGULAR_DIVIDEND"
    if family == "CASH_MERGER":
        return "MERGER"
    if family in GROUND_TRUTH_FAMILIES:
        return family
    return "OTHER_CORPORATE_ACTION"


def window_for(family):
    return "regular" if family in REGULAR_FAMILIES else "rare"
