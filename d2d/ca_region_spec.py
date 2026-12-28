"""Region-aware corporate-action field applicability.

The US engine schema in :mod:`d2d.ca_engine_spec` remains the base contract.
Some fields are market-specific: most importantly **franking** is an AU-listed
dividend/return-of-capital attribute, not a US attribute.  Required fields must
therefore be resolved by ``(action_type, region)`` and must not be treated as a
single global list.

Region means the listing/trading venue (not the issuer's country of
incorporation).  US-listed ADRs therefore don't inherit AU franking rules.
"""
from __future__ import annotations

from .ca_engine_spec import ENGINE_REQUIRED_FIELDS

DEFAULT_REGION = "US"
SUPPORTED_REGIONS = ("US", "AU", "CA", "HK")

FRANKING_FIELD = "franking"
# Franking attaches to cash distributions, not to split/spin-off/rights/M&A/
# buyback/delisting/suspension actions.
FRANKING_ACTIONS = frozenset({
    "REGULAR_CASH_DIVIDEND",
    "SPECIAL_CASH_DIVIDEND",
    "RETURN_OF_CAPITAL",
})

# The schema definition for the market-specific field.  The canonical required
# field name is ``franking``; the structured payload follows the prior CA
# design decision (franking_status / percent / credit per share / currency).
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

# Allowed/schema fields that are not global US required fields.
FIELD_SCHEMA = {
    FRANKING_FIELD: FRANKING_SCHEMA,
}


def _au_required() -> dict[str, tuple[str, ...]]:
    out: dict[str, tuple[str, ...]] = {}
    for action, fields in ENGINE_REQUIRED_FIELDS.items():
        extra = (FRANKING_FIELD,) if action in FRANKING_ACTIONS else ()
        out[action] = tuple(fields) + extra
    return out


# US/CA/HK currently share the base US contract.  Only AU adds franking for
# dividend-like actions.  Adding another market-specific field should be done
# here rather than mutating ENGINE_REQUIRED_FIELDS.
REGION_REQUIRED_FIELDS = {
    "US": ENGINE_REQUIRED_FIELDS,
    "AU": _au_required(),
    "CA": ENGINE_REQUIRED_FIELDS,
    "HK": ENGINE_REQUIRED_FIELDS,
}


def _norm_region(region: str | None) -> str:
    key = str(region or DEFAULT_REGION).strip().upper()
    if key not in REGION_REQUIRED_FIELDS:
        raise ValueError(
            f"unknown CA region {region!r}; supported: {', '.join(SUPPORTED_REGIONS)}"
        )
    return key


def region_for_reference(ref: dict) -> str:
    """Resolve a reference's listing region without silently assuming US.

    Existing US references have no explicit region and default to US.  AU
    references may set ``region`` or ``market`` to ``"AU"``.
    """
    return str(ref.get("region") or ref.get("market") or DEFAULT_REGION).strip().upper()


def required_fields_for_region(
    action_type: str, region: str | None = DEFAULT_REGION
) -> tuple[str, ...]:
    """Return the required primary fields for this action and listing region.

    ``ENGINE_REQUIRED_FIELDS`` remains the US contract.  For AU, franking is
    appended for REGULAR_CASH_DIVIDEND / SPECIAL_CASH_DIVIDEND /
    RETURN_OF_CAPITAL, and only for those actions.
    """
    key = _norm_region(region)
    action = str(action_type or "").strip().upper()
    fields = REGION_REQUIRED_FIELDS[key].get(action)
    if fields is None:
        raise ValueError(f"unknown CA action type: {action_type!r}")
    return tuple(fields)


def is_field_required(action_type: str, field: str, region: str | None = DEFAULT_REGION) -> bool:
    return str(field).strip() in required_fields_for_region(action_type, region)


def field_schema_for_region(region: str | None = DEFAULT_REGION) -> dict:
    """Return optional/region-specific field definitions for a region.

    US returns no franking schema because franking is NOT_APPLICABLE there.
    """
    key = _norm_region(region)
    if key == "AU":
        return {FRANKING_FIELD: dict(FRANKING_SCHEMA)}
    return {}


def required_fields_by_region() -> dict[str, dict[str, tuple[str, ...]]]:
    """Full serialisable view for documentation/webapp configuration."""
    return {region: dict(fields) for region, fields in REGION_REQUIRED_FIELDS.items()}
