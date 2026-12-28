"""Base (US) engine required terms for the CA workflow.

This layer maps internal canonical action types to the downstream price-engine
terms.  ``ENGINE_REQUIRED_FIELDS`` is the US base contract (franking is not a
US field).  Region-specific extensions, including AU franking, live in
:mod:`d2d.ca_region_spec`; use ``required_fields(action, region=...)`` for
region-aware resolution.
"""
from __future__ import annotations

ENGINE_ACTION_TYPE = {
    "REGULAR_CASH_DIVIDEND": "REGULAR_DIVIDEND",
    "SPECIAL_CASH_DIVIDEND": "SPECIAL_CASH",
    "RETURN_OF_CAPITAL": "RETURN_OF_CAPITAL",
    "STOCK_SPLIT_REVERSE": "STOCK_SPLIT_STOCK_BONUS",
    "STOCK_OR_BONUS_DIVIDEND": "STOCK_SPLIT_STOCK_BONUS",
    "DEMERGER_OR_SPIN_OFF": "SPIN_OFF",
    "RIGHTS_ISSUE": "RIGHTS_ISSUE",
    "MERGER_AND_ACQUISITION": "MERGER",
    "BUYBACK_OR_TENDER": "BUY_BACK",
    "DELISTING": "DELISTING_STATUS",
    "TRADING_SUSPENSION": "TRADING_STATUS",
}

ENGINE_REQUIRED_FIELDS = {
    "REGULAR_CASH_DIVIDEND": ("amount_per_share", "currency", "ex_date", "issuer_identity"),
    "SPECIAL_CASH_DIVIDEND": ("amount_per_share", "currency", "ex_date", "issuer_identity"),
    "RETURN_OF_CAPITAL": ("amount_per_share", "currency", "ex_date",
                          "official_capital_return_classification", "issuer_identity"),
    "STOCK_SPLIT_REVERSE": ("split_ratio", "split_direction", "ex_date", "issuer_identity"),
    "STOCK_OR_BONUS_DIVIDEND": ("split_ratio", "split_direction", "ex_date", "issuer_identity"),
    "DEMERGER_OR_SPIN_OFF": ("stock_rate", "child_ticker", "child_ccy", "child_issuance",
                             "ex_date", "parent_identity"),
    "RIGHTS_ISSUE": ("subscription_price", "subscription_ratio", "currency",
                     "ex_date", "issuer_identity"),
    "MERGER_AND_ACQUISITION": ("target_identity", "acquirer_identity", "option_election",
                               "cash_term", "cash_ccy", "stock_term", "event_dates",
                               "receiving_security", "receiving_currency"),
    "BUYBACK_OR_TENDER": ("buyback_price", "buyback_ratio", "event_date"),
    "DELISTING": ("delisting_effective_date",),
    "TRADING_SUSPENSION": ("halt_start_at", "trading_resumption_at", "affected_market", "issuer_identity"),
}


def required_fields(action_type: str, region: str = "US") -> tuple[str, ...]:
    """Return required fields for this action and listing region.

    Defaults to US for backward compatibility.  Region-specific rules (e.g.
    AU franking) are resolved in ``d2d.ca_region_spec``.
    """
    from .ca_region_spec import required_fields_for_region
    return required_fields_for_region(action_type, region)


def engine_type(action_type: str) -> str | None:
    return ENGINE_ACTION_TYPE.get(action_type.upper())
