"""Canonical corporate-action types and their bridge to legacy families.

The Type Card benchmark uses the 11 canonical action types in
``data/ca-type-cards-20261215.json``. Existing code still exposes five legacy
families. This module is an additive mapping layer: it does not change
FAMILIES, REQUIRED, task profiles, or extractor behaviour.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import FrozenSet


CANONICAL_ACTION_TYPES = (
    "REGULAR_CASH_DIVIDEND",
    "SPECIAL_CASH_DIVIDEND",
    "RETURN_OF_CAPITAL",
    "STOCK_OR_BONUS_DIVIDEND",
    "STOCK_SPLIT_REVERSE",
    "MERGER_AND_ACQUISITION",
    "DEMERGER_OR_SPIN_OFF",
    "DELISTING",
    "TRADING_SUSPENSION",
    "BUYBACK_OR_TENDER",
    "RIGHTS_ISSUE",
)

LEGACY_FAMILIES = (
    "CASH_DIVIDEND",
    "STOCK_SPLIT",
    "REVERSE_STOCK_SPLIT",
    "SPIN_OFF",
    "CASH_MERGER",
)

PROPOSED_FAMILIES = (
    "STOCK_DIVIDEND",
    "DELISTING",
    "TRADING_SUSPENSION",
    "BUYBACK",
    "RIGHTS_ISSUE",
)

PILOT_ACTION_TYPES = (
    "STOCK_SPLIT_REVERSE",
    "BUYBACK_OR_TENDER",
    "DEMERGER_OR_SPIN_OFF",
)


@dataclass(frozen=True)
class FamilyBinding:
    action_type: str
    families: FrozenSet[str]
    profile: str | None
    coverage: str          # full / partial / missing
    missing: FrozenSet[str]


_BINDINGS = {
    "REGULAR_CASH_DIVIDEND": FamilyBinding(
        "REGULAR_CASH_DIVIDEND", frozenset({"CASH_DIVIDEND"}), "dividend",
        "partial", frozenset({"share_class", "frequency", "status", "currency"})),
    "SPECIAL_CASH_DIVIDEND": FamilyBinding(
        "SPECIAL_CASH_DIVIDEND", frozenset({"CASH_DIVIDEND"}), "special_dividend",
        "partial", frozenset({"is_special", "share_class", "status", "currency"})),
    "RETURN_OF_CAPITAL": FamilyBinding(
        "RETURN_OF_CAPITAL", frozenset({"CASH_DIVIDEND"}), "return_of_capital",
        "partial", frozenset({"distribution_nature", "components", "tax_character"})),
    "STOCK_OR_BONUS_DIVIDEND": FamilyBinding(
        "STOCK_OR_BONUS_DIVIDEND", frozenset(), "stock_dividend",
        "missing", frozenset({"family", "profile", "extractor"})),
    "STOCK_SPLIT_REVERSE": FamilyBinding(
        "STOCK_SPLIT_REVERSE", frozenset({"STOCK_SPLIT", "REVERSE_STOCK_SPLIT"}), "split",
        "partial", frozenset({"direction", "split_ratio_direction", "date_roles"})),
    "MERGER_AND_ACQUISITION": FamilyBinding(
        "MERGER_AND_ACQUISITION", frozenset({"CASH_MERGER"}), "merger",
        "partial", frozenset({"acquirer", "consideration_type", "exchange_ratio", "structure"})),
    "DEMERGER_OR_SPIN_OFF": FamilyBinding(
        "DEMERGER_OR_SPIN_OFF", frozenset({"SPIN_OFF"}), "spin_off",
        "partial", frozenset({"parent_identity", "subsidiary_identity",
                              "distribution_ratio_basis", "distribution_date"})),
    "DELISTING": FamilyBinding(
        "DELISTING", frozenset(), "delisting",
        "partial", frozenset({"family", "extractor", "exchange_notice"})),
    "TRADING_SUSPENSION": FamilyBinding(
        "TRADING_SUSPENSION", frozenset(), "trading_suspension",
        "partial", frozenset({"family", "extractor", "halt_timestamp"})),
    "BUYBACK_OR_TENDER": FamilyBinding(
        "BUYBACK_OR_TENDER", frozenset(), "buyback",
        "partial", frozenset({"family", "extractor", "event_stage", "tender_forms"})),
    "RIGHTS_ISSUE": FamilyBinding(
        "RIGHTS_ISSUE", frozenset(), "rights_issue",
        "partial", frozenset({"family", "extractor", "subscription_terms"})),
}


def binding(action_type: str) -> FamilyBinding:
    """Return the legacy bridge for a canonical Type Card action type."""
    try:
        return _BINDINGS[action_type.upper()]
    except KeyError as exc:
        raise ValueError(f"unknown canonical CA action type: {action_type!r}") from exc


def families_for(action_type: str) -> FrozenSet[str]:
    """Legacy families that can currently represent the action type."""
    return binding(action_type).families


def profile_for(action_type: str) -> str | None:
    """Existing task profile, or None when no profile exists yet."""
    return binding(action_type).profile


def is_known(action_type: str) -> bool:
    return action_type.upper() in _BINDINGS


def missing_for(action_type: str) -> FrozenSet[str]:
    return binding(action_type).missing
