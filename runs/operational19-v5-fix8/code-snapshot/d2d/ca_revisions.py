"""Dated AMEND/CANCEL/CONFIRM revisions for corporate-action events.

FinAI's event store tracks announced/cancelled states and revision conflicts.
This module adds the "business date actually elapsed" dimension (CONFIRM) and
explicit amendment provenance (before/after) that the scheduled T-1 report needs.
Ported from the teammate standalone project's revision state machine.
"""

from datetime import date

from .event_contracts import BUSINESS_ROLES, DATE_ROLES

ACTIONS = ("AMEND", "CANCEL", "CONFIRM")


def _iso(value):
    try:
        return date.fromisoformat(value) if isinstance(value, str) else None
    except ValueError:
        return None


def validate_record(record):
    """A revision must be dated, actionable, identified and carry a source locator."""
    if _iso(record.get("public_date")) is None:
        raise ValueError("revision needs a dated public_date")
    if record.get("action") not in ACTIONS:
        raise ValueError(f"unknown revision action: {record.get('action')}")
    if not isinstance(record.get("event_id"), str) or not record["event_id"].strip():
        raise ValueError("revision needs an event_id")
    if record.get("action") != "CANCEL" and record.get("sequence") is None:
        raise ValueError("amendment and confirmation need a sequence")
    return record


def sort_records(records, cutoff):
    """Validate and order revisions up to an as-of date; reject conflicting duplicates."""
    cutoff = _iso(cutoff)
    if cutoff is None:
        raise ValueError("cutoff must be a date")
    keyed = {}
    for record in records:
        validate_record(record)
        public = _iso(record["public_date"])
        if public > cutoff:
            continue
        key = (record["event_id"], public, record.get("sequence"))
        if key in keyed and keyed[key] != record:
            raise ValueError(f"conflicting revision sequence: {key}")
        keyed[key] = record
    return [keyed[key] for key in sorted(keyed)]


def apply(event, records, *, family=None):
    """Fold dated revisions into the event's dates/terms, preserving before/after.

    Returns the current dates/terms plus the ordered ``versions`` (each AMEND
    carries its ``before``), the ``confirmed`` business-date roles and whether the
    event is ``cancelled``.
    """
    family = family or event.get("family")
    if family not in BUSINESS_ROLES:
        raise ValueError(f"unknown corporate-action family: {family}")
    dates = {k: v for k, v in event.get("dates", {}).items() if v is not None}
    terms = dict(event.get("terms", {}))
    versions = []
    confirmed = {}
    cancelled = False
    for record in records:
        action = record["action"]
        if action == "AMEND":
            changes = record.get("dates", {})
            for role, new in changes.items():
                if role not in DATE_ROLES or (new is not None and _iso(new) is None):
                    raise ValueError(f"invalid amended date role: {role}")
            term_changes = record.get("terms", {})
            before = {"dates": {r: dates.get(r) for r in changes},
                      "terms": {k: terms.get(k) for k in term_changes}}
            versions.append({**record, "before": before})
            for role, new in changes.items():
                if dates.get(role) != new:
                    confirmed.pop(role, None)
                if new is None:
                    dates.pop(role, None)
                else:
                    dates[role] = new
            terms.update(term_changes)
        elif action == "CANCEL":
            cancelled = True
            versions.append(record)
        else:  # CONFIRM
            role = record.get("role")
            confirmed_date = _iso(record.get("date"))
            public = _iso(record.get("public_date"))
            if (role not in BUSINESS_ROLES[family] or confirmed_date is None or public is None
                    or dates.get(role) != record["date"] or confirmed_date > public):
                raise ValueError("confirmation must match an elapsed scheduled date")
            confirmed[role] = record["date"]
            versions.append(record)
    return {"dates": dates, "terms": terms, "versions": versions,
            "confirmed": confirmed, "cancelled": cancelled}
