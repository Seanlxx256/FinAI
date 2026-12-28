"""Canonical descriptions for the eleven corporate-action types.

``required_fields`` is the minimal price-impact set: the values that change the
price/share count plus the dates on which that change is applied.  The original
larger field set is kept as ``verification_fields`` for data-quality and
evidence checks, but is not the primary benchmark score.

This module is additive to ``event_contracts``; the five legacy family
contracts are unchanged.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import FrozenSet, Iterable, Mapping


@dataclass(frozen=True)
class ActionSpec:
    action_type: str
    profile: str
    legacy_families: FrozenSet[str]
    required_fields: tuple[str, ...]
    date_roles: tuple[str, ...]
    primary_forms: tuple[str, ...]
    stage_values: tuple[str, ...] = ()
    source_kinds: tuple[str, ...] = ("SEC", "ISSUER", "EXCHANGE", "REGULATOR")
    conditional_required_fields: tuple[tuple[str, tuple[str, ...], tuple[str, ...]], ...] = ()
    verification_fields: tuple[str, ...] = ()


_BASE_FORMS = ("8-K", "8-K/A", "10-Q", "10-Q/A", "10-K", "10-K/A")

_SPECS: dict[str, ActionSpec] = {
    "REGULAR_CASH_DIVIDEND": ActionSpec(
        action_type="REGULAR_CASH_DIVIDEND", profile="dividend",
        legacy_families=frozenset({"CASH_DIVIDEND"}),
        required_fields=("amount_per_share", "record_date", "payment_date"),
        verification_fields=("amount_per_share", "currency", "share_class", "record_date",
                             "ex_date", "payment_date", "frequency", "status"),
        date_roles=("announcement_date", "ex_date", "record_date", "payment_date"),
        primary_forms=_BASE_FORMS + ("DEF 14A", "DEFA14A"),
        stage_values=("announced", "declared", "paid", "cancelled"),
    ),
    "SPECIAL_CASH_DIVIDEND": ActionSpec(
        action_type="SPECIAL_CASH_DIVIDEND", profile="special_dividend",
        legacy_families=frozenset({"CASH_DIVIDEND"}),
        required_fields=("amount_per_share", "record_date", "payment_date"),
        verification_fields=("amount_per_share", "amount_status", "currency", "ex_date",
                             "final_amount_per_share", "is_special", "payment_date",
                             "payment_date_status", "record_date", "share_class", "status"),
        date_roles=("announcement_date", "ex_date", "record_date", "payment_date"),
        primary_forms=_BASE_FORMS + ("DEF 14A", "DEFA14A"),
        stage_values=("announced", "declared", "paid", "cancelled"),
    ),
    "RETURN_OF_CAPITAL": ActionSpec(
        action_type="RETURN_OF_CAPITAL", profile="return_of_capital",
        legacy_families=frozenset({"CASH_DIVIDEND"}),
        required_fields=(),
        verification_fields=("distribution_nature", "amount_per_share", "currency",
                             "share_class", "record_date", "distribution_date",
                             "status", "tax_year"),
        date_roles=("announcement_date", "record_date", "distribution_date"),
        primary_forms=_BASE_FORMS + ("DEF 14A", "DEFA14A"),
        stage_values=("announced", "reported", "final"),
    ),
    "STOCK_OR_BONUS_DIVIDEND": ActionSpec(
        action_type="STOCK_OR_BONUS_DIVIDEND", profile="stock_dividend",
        legacy_families=frozenset(),
        required_fields=("ratio", "record_date", "distribution_date"),
        verification_fields=("ratio", "ratio_basis", "security_issued", "record_date",
                             "distribution_date", "status"),
        date_roles=("announcement_date", "record_date", "distribution_date"),
        primary_forms=_BASE_FORMS + ("DEF 14A", "DEFA14A"),
        stage_values=("announced", "declared", "distributed", "cancelled"),
    ),
    "STOCK_SPLIT_REVERSE": ActionSpec(
        action_type="STOCK_SPLIT_REVERSE", profile="split",
        legacy_families=frozenset({"STOCK_SPLIT", "REVERSE_STOCK_SPLIT"}),
        required_fields=("split_ratio", "effective_date"),
        verification_fields=("direction", "split_ratio", "split_ratio_direction",
                             "share_class", "effective_date", "market_effective_date",
                             "record_date", "status"),
        date_roles=("announcement_date", "record_date", "effective_date",
                    "legal_effective_date", "market_effective_date"),
        primary_forms=_BASE_FORMS + ("DEF 14A", "DEFA14A"),
        stage_values=("announced", "approved", "effective", "completed", "cancelled"),
    ),
    "MERGER_AND_ACQUISITION": ActionSpec(
        action_type="MERGER_AND_ACQUISITION", profile="merger",
        legacy_families=frozenset({"CASH_MERGER"}),
        required_fields=("cash_per_share", "exchange_ratio"),
        verification_fields=("acquirer", "target", "transaction_structure",
                             "consideration_type", "cash_per_share", "exchange_ratio",
                             "completion_date", "currency", "status"),
        date_roles=("announcement_date", "completion_date", "effective_date"),
        primary_forms=_BASE_FORMS + ("S-4", "S-4/A", "425", "DEFM14A", "SC TO-T", "SC 14D9"),
        stage_values=("announced", "pending", "completed", "terminated", "cancelled"),
    ),
    "DEMERGER_OR_SPIN_OFF": ActionSpec(
        action_type="DEMERGER_OR_SPIN_OFF", profile="spin_off",
        legacy_families=frozenset({"SPIN_OFF"}),
        required_fields=("distribution_ratio", "distribution_date"),
        verification_fields=("parent", "subsidiary", "distribution_ratio",
                             "distribution_ratio_basis", "record_date",
                             "distribution_date", "status"),
        date_roles=("announcement_date", "record_date", "distribution_date",
                    "effective_date", "completion_date"),
        primary_forms=_BASE_FORMS + ("10-12B", "10-12B/A", "10", "10/A", "S-4", "S-4/A"),
        stage_values=("announced", "approved", "effective", "completed", "cancelled"),
    ),
    "DELISTING": ActionSpec(
        action_type="DELISTING", profile="delisting",
        legacy_families=frozenset(),
        required_fields=("last_trading_date", "effective_date"),
        verification_fields=("exchange", "security", "reason", "voluntary",
                             "last_trading_date", "effective_date", "status"),
        date_roles=("announcement_date", "last_trading_date", "effective_date"),
        primary_forms=_BASE_FORMS + ("Form 25", "25-NSE"),
        stage_values=("announced", "effective", "completed"),
    ),
    "TRADING_SUSPENSION": ActionSpec(
        action_type="TRADING_SUSPENSION", profile="trading_suspension",
        legacy_families=frozenset(),
        required_fields=("suspension_start", "suspension_end"),
        verification_fields=("security", "market", "reason", "suspension_start",
                             "suspension_end", "status"),
        date_roles=("announcement_date", "suspension_start", "suspension_end"),
        primary_forms=("SEC 12(k) order",),
        stage_values=("suspended", "resumed", "terminated"),
        source_kinds=("REGULATOR",),
    ),
    "BUYBACK_OR_TENDER": ActionSpec(
        action_type="BUYBACK_OR_TENDER", profile="buyback",
        legacy_families=frozenset(),
        required_fields=("event_stage", "authorization_amount"),
        verification_fields=("event_stage", "buyback_method", "authorization_amount",
                             "currency", "status", "price_range", "expiration_date",
                             "program_term"),
        date_roles=("announcement_date", "expiration_date"),
        primary_forms=("8-K", "8-K/A", "10-Q", "10-Q/A", "10-K", "10-K/A",
                       "SC TO-I", "SC TO-I/A", "SC TO-T", "SC TO-T/A",
                       "SC 14D9", "SC 14D9/A", "DEF 14A"),
        stage_values=("authorization", "program", "tender", "execution", "completion"),
    ),
    "RIGHTS_ISSUE": ActionSpec(
        action_type="RIGHTS_ISSUE", profile="rights_issue",
        legacy_families=frozenset(),
        required_fields=("subscription_ratio", "subscription_price", "record_date"),
        verification_fields=("subscription_ratio", "subscription_price", "currency",
                             "record_date", "subscription_period", "transferable", "status"),
        date_roles=("announcement_date", "record_date", "subscription_period_start",
                    "subscription_period_end", "expiration_date"),
        primary_forms=("8-K", "8-K/A", "S-3", "S-3/A", "424B", "424B3", "424B4", "424B5",
                       "DEF 14A"),
        stage_values=("announced", "commenced", "expired", "completed", "cancelled"),
    ),
}

ACTION_TYPES = tuple(_SPECS)
_BY_PROFILE = {spec.profile: spec for spec in _SPECS.values()}


def spec(action_type: str) -> ActionSpec:
    try:
        return _SPECS[action_type.upper()]
    except KeyError as exc:
        raise ValueError(f"unknown canonical CA action type: {action_type!r}") from exc


def all_specs() -> Iterable[ActionSpec]:
    return tuple(_SPECS.values())


def action_types() -> tuple[str, ...]:
    return ACTION_TYPES


def profile_for(action_type: str) -> str:
    return spec(action_type).profile


def required_fields_for(action_type: str) -> tuple[str, ...]:
    """Minimal price-impact fields, excluding conditional fields."""
    return spec(action_type).required_fields


def required_fields_for_reference(action_type: str,
                                  fields: Mapping | None = None) -> tuple[str, ...]:
    """Minimal required fields after applying stage/consideration conditions."""
    item = spec(action_type)
    names = list(item.required_fields)
    for gate, values, extra in item.conditional_required_fields:
        if fields is not None and str((fields or {}).get(gate) or "").lower() in values:
            names.extend(extra)
    return tuple(dict.fromkeys(names))


def verification_fields_for(action_type: str) -> tuple[str, ...]:
    item = spec(action_type)
    return item.verification_fields or item.required_fields


def date_roles_for(action_type: str) -> tuple[str, ...]:
    return spec(action_type).date_roles


def forms_for(action_type: str) -> tuple[str, ...]:
    return spec(action_type).primary_forms


def action_type_for_profile(profile: str) -> str:
    key = (profile or "").strip().lower()
    if key in _BY_PROFILE:
        return _BY_PROFILE[key].action_type
    if key == "special_dividend":
        return "SPECIAL_CASH_DIVIDEND"
    if key in ("dividend", "cash_dividend"):
        return "REGULAR_CASH_DIVIDEND"
    raise ValueError(f"unknown CA task profile: {profile!r}")
