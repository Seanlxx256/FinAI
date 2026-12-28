"""Backward-compatible region-aware CA field API.

Canonical action/field definitions now live in :mod:`d2d.ca_field_registry`.
This module preserves the region-specific import surface introduced on
2026-12-28 (US base contract; AU adds ``franking`` for dividend-like actions).
"""
from __future__ import annotations

from .ca_field_registry import (
    DEFAULT_REGION,
    FIELD_SCHEMA,
    FRANKING_ACTIONS,
    FRANKING_FIELD,
    FRANKING_SCHEMA,
    ENGINE_REQUIRED_FIELDS,
    SUPPORTED_REGIONS,
    field_schema_for_region,
    is_field_required,
    region_for_reference,
    required_fields_by_region,
    required_fields_for_region,
)

# Kept for callers/tests that imported the old mapping directly.
REGION_REQUIRED_FIELDS = {
    region: {a: required_fields_for_region(a, region) for a in ENGINE_REQUIRED_FIELDS}
    for region in SUPPORTED_REGIONS
}
