"""Per-security x per-corporate-action-family coverage matrix.

Distills the teammate daily matrix into a reusable view: for each (security,
family) cell report whether the source was examined, whether an event was found
and the resulting coverage state. Only CASH_DIVIDEND has a live discoverer today;
the other families stay NOT_RUN until their discoverers land, instead of
reporting a false negative.
"""

from collections import Counter

from .event_contracts import FAMILIES

# A cell that needs no further automated work (either verified or searched clean).
VERIFIED = {"PYTHON_VERIFIED", "AI_VERIFIED", "SEARCHED_UNDETECTED"}


def cell_state(examined, found, verified, ai_executed, coverage_complete):
    if not examined:
        return "NOT_RUN"
    if not coverage_complete:
        return "COVERAGE_INSUFFICIENT"
    if not found:
        return "SEARCHED_UNDETECTED" if ai_executed else "NOT_COMPLETED"
    if verified:
        return "AI_VERIFIED" if ai_executed else "PYTHON_VERIFIED"
    return "PENDING_VERIFICATION"


def build(tickers, results):
    """Return one row per (ticker, family).

    ``results`` maps ``(ticker, family)`` to a tuple
    ``(examined, found, verified, ai_executed, coverage_complete)``. A family with
    no entry defaults to examined=False, i.e. NOT_RUN.
    """
    rows = []
    for ticker in tickers:
        for family in FAMILIES:
            examined, found, verified, ai_executed, complete = results.get(
                (ticker, family), (False, False, False, False, True))
            rows.append({"ticker": ticker, "family": family,
                         "state": cell_state(examined, found, verified, ai_executed, complete)})
    return rows


def summarize(rows):
    counts = Counter(row["state"] for row in rows)
    return {"cells": len(rows), "states": dict(counts),
            "verified_or_clear": sum(1 for r in rows if r["state"] in VERIFIED),
            "awaiting_review": sum(1 for r in rows if r["state"] == "PENDING_VERIFICATION")}
