"""P0 migration mapping between the teammate project and FinAI contracts.

Reconciles event-family routing, statuses and date roles so a teammate record can
be re-keyed into FinAI's stable event store without losing provenance. The
original status is always preserved alongside the mapped one.
"""

from .event_contracts import ALIASES, DATE_ROLES, FAMILIES

# Authoritative FinAI date roles (mirrors d2d.history.ROLES).
FINAI_ROLES = ("record_date", "ex_date", "pay_date", "effective_date", "meeting_date",
               "deadline", "trading_date", "distribution_date", "approval_date")

# The teammate stage3/multi_event routes use a different vocabulary than the
# canonical event families.
ROUTE_TO_FAMILY = {
    "FORWARD_SPLIT": "STOCK_SPLIT",
    "REVERSE_SPLIT": "REVERSE_STOCK_SPLIT",
    "SPIN_OFF": "SPIN_OFF",
    "CASH_MERGER": "CASH_MERGER",
    "REGULAR_AND_SUPPLEMENTAL_DIVIDENDS": "CASH_DIVIDEND",
    "US-DIST": "CASH_DIVIDEND",
    "CASH_DIVIDEND": "CASH_DIVIDEND",
}

# Teammate event status -> FinAI-compatible status.
STATUS_MAP = {
    "LEAD_REVIEW": "PENDING_EVIDENCE",
    "SOURCE_SUPPORTED": "PENDING_EVIDENCE",
    "AWAITING_VERIFICATION": "REVIEW_REQUIRED",
    "VERIFIED": "VERIFIED",
    "BLOCKED": "BLOCKED",
    "INDICATIVE": "INDICATIVE",
}

# Research-side statuses that are not claim verdicts; keep them as provenance.
RESEARCH_STATUSES = {"LEAD_REVIEW", "SOURCE_SUPPORTED", "AWAITING_VERIFICATION"}


def map_status(status):
    if status not in STATUS_MAP:
        raise ValueError(f"unknown teammate status: {status}")
    return STATUS_MAP[status]


def is_research_status(status):
    return status in RESEARCH_STATUSES


def new_date_roles():
    """Date roles the teammate project needs that FinAI's query layer lacks."""
    return tuple(role for role in DATE_ROLES if role not in FINAI_ROLES)


def canonical_role(role):
    """Normalize an aliased teammate date/field role to its canonical name."""
    return ALIASES.get(role, role)


def migrate_event(record):
    """Re-key a loose teammate event record into a FinAI-shaped event.

    Accepts the teammate stage3/ca_overview/multi_event record shape and returns
    a dict with a canonical family, mapped status (original preserved), and
    alias-normalized terms.
    """
    family = record.get("family") or ROUTE_TO_FAMILY.get(record.get("route", ""))
    if family not in FAMILIES:
        raise ValueError(f"cannot map event to a corporate-action family: "
                         f"{record.get('route') or record.get('family')}")
    status = record.get("status")
    terms = {canonical_role(k): v
             for k, v in (record.get("terms") or record.get("fields") or {}).items()}
    return {
        "ticker": record.get("ticker"),
        "family": family,
        "status": map_status(status),
        "original_status": status,
        "research_status": is_research_status(status),
        "terms": terms,
        "source_event_id": record.get("event_id") or record.get("id") or record.get("case_id"),
    }
