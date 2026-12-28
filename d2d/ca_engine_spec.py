"""Backward-compatible facade for the canonical CA field registry.

The authoritative action mappings and required-field definitions now live in
:mod:`d2d.ca_field_registry`.  This module keeps the historical import surface
(``ENGINE_REQUIRED_FIELDS`` / ``ENGINE_ACTION_TYPE`` / ``required_fields`` /
``engine_type``) for existing callers.
"""
from __future__ import annotations

from .ca_field_registry import (
    ENGINE_ACTION_TYPE,
    ENGINE_REQUIRED_FIELDS,
    ACTIONS as _REGISTRY_ACTIONS,
    required_fields_for_region,
)


def required_fields(action_type: str, region: str = "US") -> tuple[str, ...]:
    """Return required fields for this action and listing region.

    Defaults to US for backward compatibility.  Region-specific rules (e.g.
    AU franking) live in ``d2d.ca_field_registry``.
    """
    return required_fields_for_region(action_type, region)


def engine_type(action_type: str) -> str | None:
    return ENGINE_ACTION_TYPE.get(action_type.upper())
