"""Single source of truth for CA action-family field schemas.
The registry centralises canonical action types, engine mappings, US/base
required fields, region-specific required field additions, field aliases,
extraction field kinds and daily substantive-field gates.  Runtime,
evaluator, profile and webapp code should read these definitions from here
rather than maintaining separate field lists.

US remains the base contract. AU adds `franking` for regular cash,
special cash and return-of-capital actions; CA/HK use the base contract.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field

SCHEMA_VERSION = "ca-field-registry-v1"
DEFAULT_REGION = "US"
SUPPORTED_REGIONS = ("US", "AU", "CA", "HK")

FRANKING_FIELD = "franking"
FRANKING_ACTIONS = frozenset({
    "REGULAR_CASH_DIVIDEND",
    "SPECIAL_CASH_DIVIDEND",
    "RETURN_OF_CAPITAL",
})

FRANKING_SCHEMA = {
    "field": FRANKING_FIELD,
    "kind": "franking",
    "applicable_regions": ("AU",),
    "required_actions": tuple(sorted(FRANKING_ACTIONS)),
    "us_status": "NOT_APPLICABLE",
    "components": {
        "franking_status": {
            "type": "enum",
            "values": ("APPLICABLE", "NOT_APPLICABLE"),
            "required": True,
        },
        "franking_percent": {
            "type": "number",
            "min": 0,
            "max": 100,
            "required": False,
        },
        "franking_credit_per_share": {
            "type": "number",
            "required": False,
        },
        "franking_currency": {
            "type": "iso4217",
            "required": False,
            "typical": "AUD",
        },
    },
    "notes": (
        "AU-listed dividends/ROC only. Prefer an explicit franking percentage "
        "or credit per share; do not infer full franking from a bare 'dividend'. "
        "US and other non-AU listings mark the field NOT_APPLICABLE and do not "
        "include it in the required-field denominator."
    ),
}

FIELD_SCHEMA = {FRANKING_FIELD: FRANKING_SCHEMA}


@dataclass(frozen=True)
class CAFieldSchema:
    action_type: str
    engine_action_type: str | None
    label: str
    required_fields: tuple[str, ...]
    field_kinds: dict[str, str]
    aliases: dict[str, tuple[str, ...]]
    substantive_fields: tuple[str, ...]


ACTIONS: dict[str, CAFieldSchema] = {
    'REGULAR_CASH_DIVIDEND': CAFieldSchema(
        action_type='REGULAR_CASH_DIVIDEND',
        engine_action_type='REGULAR_DIVIDEND',
        label='regular cash dividend',
        required_fields=('amount_per_share', 'currency', 'ex_date', 'issuer_identity'),
        field_kinds={'distribution_amount': 'decimal', 'amount_per_share': 'decimal', 'currency': 'currency', 'record_date': 'date', 'pay_date': 'date', 'payment_date': 'date', 'ex_date': 'date'},
        aliases={'amount_per_share': ('amount_per_share', 'distribution_amount'), 'currency': ('currency',), 'ex_date': ('ex_date',)},
        substantive_fields=('amount_per_share', 'distribution_amount', 'record_date', 'payment_date', 'ex_date'),
    ),
    'SPECIAL_CASH_DIVIDEND': CAFieldSchema(
        action_type='SPECIAL_CASH_DIVIDEND',
        engine_action_type='SPECIAL_CASH',
        label='special cash dividend',
        required_fields=('amount_per_share', 'currency', 'ex_date', 'issuer_identity'),
        field_kinds={'amount_per_share': 'decimal', 'currency': 'currency', 'record_date': 'date', 'payment_date': 'date', 'ex_date': 'date', 'is_special': 'bool'},
        aliases={'amount_per_share': ('amount_per_share', 'distribution_amount'), 'currency': ('currency',), 'ex_date': ('ex_date',)},
        substantive_fields=('amount_per_share', 'distribution_amount', 'record_date', 'payment_date', 'ex_date'),
    ),
    'RETURN_OF_CAPITAL': CAFieldSchema(
        action_type='RETURN_OF_CAPITAL',
        engine_action_type='RETURN_OF_CAPITAL',
        label='return of capital distribution',
        required_fields=('amount_per_share', 'currency', 'ex_date', 'official_capital_return_classification', 'issuer_identity'),
        field_kinds={'distribution_nature': 'text', 'official_capital_return_classification': 'text', 'amount_per_share': 'decimal', 'currency': 'currency', 'record_date': 'date', 'ex_date': 'date', 'distribution_date': 'date', 'tax_year': 'text'},
        aliases={'amount_per_share': ('amount_per_share', 'distribution_amount'), 'currency': ('currency',), 'ex_date': ('ex_date',), 'official_capital_return_classification': ('official_capital_return_classification', 'distribution_nature')},
        substantive_fields=('amount_per_share', 'distribution_amount', 'ex_date'),
    ),
    'STOCK_OR_BONUS_DIVIDEND': CAFieldSchema(
        action_type='STOCK_OR_BONUS_DIVIDEND',
        engine_action_type='STOCK_SPLIT_STOCK_BONUS',
        label='stock or bonus dividend',
        required_fields=('split_ratio', 'split_direction', 'ex_date', 'issuer_identity'),
        field_kinds={'split_ratio': 'ratio', 'ratio': 'ratio', 'split_direction': 'enum', 'record_date': 'date', 'distribution_date': 'date', 'ex_date': 'date', 'security_issued': 'text'},
        aliases={'split_ratio': ('split_ratio', 'ratio'), 'split_direction': ('split_direction', 'direction'), 'ex_date': ('ex_date', 'distribution_date')},
        substantive_fields=('split_ratio', 'ratio', 'ex_date', 'distribution_date'),
    ),
    'STOCK_SPLIT_REVERSE': CAFieldSchema(
        action_type='STOCK_SPLIT_REVERSE',
        engine_action_type='STOCK_SPLIT_STOCK_BONUS',
        label='stock split or reverse stock split',
        required_fields=('split_ratio', 'split_direction', 'ex_date', 'issuer_identity'),
        field_kinds={'split_ratio': 'ratio', 'split_direction': 'enum', 'direction': 'enum', 'effective_date': 'date', 'market_effective_date': 'date', 'ex_date': 'date', 'record_date': 'date'},
        aliases={'split_ratio': ('split_ratio',), 'split_direction': ('split_direction', 'direction'), 'ex_date': ('ex_date', 'market_effective_date', 'effective_date')},
        substantive_fields=('split_ratio', 'ex_date', 'effective_date', 'market_effective_date'),
    ),
    'MERGER_AND_ACQUISITION': CAFieldSchema(
        action_type='MERGER_AND_ACQUISITION',
        engine_action_type='MERGER',
        label='merger or acquisition',
        required_fields=('target_identity', 'acquirer_identity', 'option_election', 'cash_term', 'cash_ccy', 'stock_term', 'event_dates', 'receiving_security', 'receiving_currency'),
        field_kinds={'target_identity': 'text', 'acquirer_identity': 'text', 'option_election': 'text', 'cash_term': 'decimal', 'cash_ccy': 'currency', 'stock_term': 'ratio', 'receiving_security': 'text', 'receiving_currency': 'currency', 'completion_date': 'date', 'event_dates': 'date'},
        aliases={'target_identity': ('target_identity', 'target'), 'acquirer_identity': ('acquirer_identity', 'acquirer'), 'option_election': ('option_election',), 'cash_term': ('cash_term', 'cash_per_share'), 'cash_ccy': ('cash_ccy',), 'stock_term': ('stock_term', 'exchange_ratio'), 'event_dates': ('event_dates', 'completion_date', 'effective_date', 'announcement_date'), 'receiving_security': ('receiving_security',), 'receiving_currency': ('receiving_currency',)},
        substantive_fields=('target_identity', 'cash_term', 'stock_term', 'cash_ccy', 'receiving_security', 'receiving_currency'),
    ),
    'DEMERGER_OR_SPIN_OFF': CAFieldSchema(
        action_type='DEMERGER_OR_SPIN_OFF',
        engine_action_type='SPIN_OFF',
        label='spin-off or demerger',
        required_fields=('stock_rate', 'child_ticker', 'child_ccy', 'child_issuance', 'ex_date', 'parent_identity'),
        field_kinds={'stock_rate': 'ratio', 'child_ticker': 'ticker', 'child_ccy': 'currency', 'child_issuance': 'text', 'record_date': 'date', 'distribution_date': 'date', 'ex_date': 'date', 'completion_date': 'date'},
        aliases={'stock_rate': ('stock_rate', 'distribution_ratio'), 'child_ticker': ('child_ticker',), 'child_ccy': ('child_ccy',), 'child_issuance': ('child_issuance',), 'ex_date': ('ex_date',)},
        substantive_fields=('child_ticker', 'child_name', 'stock_rate', 'child_issuance', 'child_ccy'),
    ),
    'DELISTING': CAFieldSchema(
        action_type='DELISTING',
        engine_action_type='DELISTING_STATUS',
        label='exchange delisting',
        required_fields=('delisting_effective_date',),
        field_kinds={'exchange': 'text', 'security': 'text', 'reason': 'text', 'voluntary': 'bool', 'last_trading_date': 'date', 'effective_date': 'date', 'delisting_effective_date': 'date', 'affected_exchange': 'text'},
        aliases={},
        substantive_fields=('exchange', 'voluntary', 'effective_date'),
    ),
    'TRADING_SUSPENSION': CAFieldSchema(
        action_type='TRADING_SUSPENSION',
        engine_action_type='TRADING_STATUS',
        label='trading suspension',
        required_fields=('halt_start_at', 'trading_resumption_at', 'affected_market', 'issuer_identity'),
        field_kinds={'security': 'text', 'market': 'text', 'reason': 'text', 'suspension_start': 'date', 'suspension_end': 'date', 'halt_start_at': 'date', 'trading_resumption_at': 'date', 'regulatory_suspension_end_at': 'date', 'affected_market': 'text'},
        aliases={},
        substantive_fields=('status', 'event_date'),
    ),
    'BUYBACK_OR_TENDER': CAFieldSchema(
        action_type='BUYBACK_OR_TENDER',
        engine_action_type='BUY_BACK',
        label='share buyback or tender offer',
        required_fields=('buyback_price', 'buyback_ratio', 'event_date'),
        field_kinds={'event_stage': 'enum', 'authorization_amount': 'decimal', 'buyback_price': 'decimal', 'buyback_ratio': 'ratio', 'currency': 'currency', 'event_date': 'date', 'expiration_date': 'date', 'price_range': 'price_range'},
        aliases={'buyback_price': ('buyback_price',), 'buyback_ratio': ('buyback_ratio',), 'event_date': ('event_date',)},
        substantive_fields=('authorization_amount', 'buyback_price', 'buyback_ratio', 'buyback_method'),
    ),
    'RIGHTS_ISSUE': CAFieldSchema(
        action_type='RIGHTS_ISSUE',
        engine_action_type='RIGHTS_ISSUE',
        label='rights offering or rights issue',
        required_fields=('subscription_price', 'subscription_ratio', 'currency', 'ex_date', 'issuer_identity'),
        field_kinds={'subscription_ratio': 'ratio', 'subscription_price': 'decimal', 'currency': 'currency', 'record_date': 'date', 'ex_date': 'date', 'subscription_period': 'period', 'transferable': 'bool'},
        aliases={'subscription_price': ('subscription_price',), 'subscription_ratio': ('subscription_ratio',), 'currency': ('currency',), 'ex_date': ('ex_date',)},
        substantive_fields=('subscription_price', 'subscription_ratio', 'ex_date', 'expiration_date'),
    ),
}

ACTION_TYPES = tuple(ACTIONS)
ENGINE_REQUIRED_FIELDS = {a: s.required_fields for a, s in ACTIONS.items()}
ENGINE_ACTION_TYPE = {a: s.engine_action_type for a, s in ACTIONS.items() if s.engine_action_type is not None}



def _norm_region(region: str | None) -> str:
    key = str(region or DEFAULT_REGION).strip().upper()
    if key not in SUPPORTED_REGIONS:
        raise ValueError(
            f"unknown CA region {region!r}; supported: {', '.join(SUPPORTED_REGIONS)}"
        )
    return key


def region_for_reference(ref: dict) -> str:
    """Resolve a reference's listing region without silently assuming US."""
    return str(ref.get("region") or ref.get("market") or DEFAULT_REGION).strip().upper()


def get_schema(action_type: str) -> CAFieldSchema:
    action = str(action_type or "").strip().upper()
    schema = ACTIONS.get(action)
    if schema is None:
        raise ValueError(f"unknown CA action type: {action_type!r}")
    return schema


def required_fields_for_region(action_type: str, region: str | None = DEFAULT_REGION) -> tuple[str, ...]:
    """Return required primary fields for this action and listing region."""
    key = _norm_region(region)
    schema = get_schema(action_type)
    fields = tuple(schema.required_fields)
    if key == "AU" and schema.action_type in FRANKING_ACTIONS:
        fields += (FRANKING_FIELD,)
    return fields


def is_field_required(action_type: str, field: str, region: str | None = DEFAULT_REGION) -> bool:
    return str(field).strip() in required_fields_for_region(action_type, region)


def field_schema_for_region(region: str | None = DEFAULT_REGION) -> dict:
    """Return optional/region-specific field definitions for a region."""
    key = _norm_region(region)
    if key == "AU":
        return {FRANKING_FIELD: deepcopy(FRANKING_SCHEMA)}
    return {}


def required_fields_by_region() -> dict[str, dict[str, tuple[str, ...]]]:
    return {region: {a: required_fields_for_region(a, region) for a in ACTION_TYPES}
            for region in SUPPORTED_REGIONS}


def required_field_aliases(action_type: str, required_field: str) -> tuple[str, ...]:
    schema = get_schema(action_type)
    return tuple(schema.aliases.get(required_field, (required_field,)))


def field_kinds_for(action_type: str) -> dict[str, str]:
    return dict(get_schema(action_type).field_kinds)


def substantive_fields_for(action_type: str) -> tuple[str, ...]:
    return tuple(get_schema(action_type).substantive_fields)


# Backward-compatible shape with the old ca_profiles constant.
REQUIRED_FIELD_ALIASES = {a: dict(s.aliases) for a, s in ACTIONS.items()}
SUBSTANTIVE_FIELDS = {a: tuple(s.substantive_fields) for a, s in ACTIONS.items()}
