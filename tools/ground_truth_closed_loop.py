"""Run a small cash-dividend closed loop through the ground-truth store.

Demonstrates the full cycle on one dividend: import a candidate, pin field
evidence, sign it, record coverage, freeze a benchmark release, then answer the
three independent questions. Real signoff replaces the synthetic hash/spans here
with captured originals.

Run from the repository root::

    python3 tools/ground_truth_closed_loop.py
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from d2d.ground_truth_db import (add_field_evidence, connect, coverage_state,
                                 create_benchmark_task, expected_verdict,
                                 field_evidence_for, freeze_release, import_event,
                                 sign_coverage, sign_event, signoff_state,
                                 what_happened)

DB = ROOT / "data/ground-truth.sqlite"
SHA = "f" * 64  # synthetic original hash; real signoff uses the captured bytes


def main():
    db = connect(DB)
    ticker = "AAPL"
    # Reuse the migrated candidate so the demo is idempotent against the store.
    event_id = f"{ticker.lower()}-div-2026-11-12"

    # 1. candidate import
    import_event(db, {
        "ticker": ticker, "family": "CASH_DIVIDEND", "event_id": event_id,
        "dates": {"announcement_date": "2026-11-02", "record_date": "2026-11-12",
                  "payment_date": "2026-11-16"},
        "terms": {"amount_per_share": "0.27"},
        "source": {"source_url": "https://example.com/aapl-8k"},
    })

    # 2. pin field evidence (synthetic spans; real spans come from the original)
    add_field_evidence(db, event_id, 1, "amount_per_share", f"doc:{event_id}",
                       [0, 4], "0.27", association="regular")
    add_field_evidence(db, event_id, 1, "record_date", f"doc:{event_id}",
                       [10, 20], "2026-11-12", association="regular")

    # 3. sign the event (bound to version + original hash)
    sign_event(db, event_id, "reviewer-alice", SHA,
               citations=[{"field": "amount_per_share", "quote": "0.27"}])

    # 4. coverage: a full-check-no-event window and a source-gap window
    sign_coverage(db, "US:AAPL:COMMON", "CASH_DIVIDEND", "announcement_date",
                  "2025-12-01", "2026-11-30", "checked_no_event",
                  "reviewer-alice", checked_sources=["data.sec.gov/submissions"])
    sign_coverage(db, "US:MSFT:COMMON", "CASH_DIVIDEND", "announcement_date",
                  "2025-12-01", "2026-11-30", "checked_with_gaps",
                  "reviewer-alice", checked_sources=["data.sec.gov/submissions"],
                  gaps=["www.sec.gov robots 401/403"])

    # 5. freeze a benchmark release
    create_benchmark_task(db, "task-cash-div", "give_text", {"ticker": ticker},
                          {"metrics": ["recall", "field_accuracy"]})
    checksum = freeze_release(db, "task-cash-div", 1,
                              [{"event_id": event_id, "version": 1}],
                              [f"doc:{event_id}"])

    # Answer the three questions.
    print("Q1 what happened:")
    for row in what_happened(db, ticker=ticker):
        print(f"  {row['family']} {row['component']} {row['dates']} {row['terms']} state={row['state']}")
    print("Q2 coverage:")
    print("  AAPL no-event window ->", coverage_state(db, "US:AAPL:COMMON", "CASH_DIVIDEND", "2025-12-01", "2026-11-30"))
    print("  MSFT gap window     ->", coverage_state(db, "US:MSFT:COMMON", "CASH_DIVIDEND", "2025-12-01", "2026-11-30"))
    print("Q3 claim verdict:")
    print("  AAPL stockanalysis  ->", expected_verdict(db, "stockanalysis", "jglo-20261203-AAPL"))
    print("signoff:", signoff_state(db, event_id), "| field evidence:",
          len(field_evidence_for(db, event_id)), "pins | release checksum:", checksum[:12])
    db.close()


if __name__ == "__main__":
    main()
