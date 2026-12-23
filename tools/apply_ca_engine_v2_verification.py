#!/usr/bin/env python3
"""Apply manually reviewed incremental verification findings to engine GT v2.

The automated verification required an exact quote, but field semantics still
need review: a total purchase price is not cash_per_share, and a narrative is
not a stock exchange ratio.  Only reviewed findings are applied.
"""
from __future__ import annotations

import hashlib
import json
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
V2_PATH = ROOT / "data" / "ca-engine-groundtruth-v2.json"
REPORT_PATH = ROOT / "runs" / "ca-engine-v2-verify-20261216" / "verification.json"


def main() -> None:
    v2 = json.loads(V2_PATH.read_text(encoding="utf-8"))
    report = json.loads(REPORT_PATH.read_text(encoding="utf-8"))
    rows = {row["reference_id"]: row for row in report["rows"]}

    accepted = {
        ("CA-buyback_or_tender-04", "buyback_price"),  # TTMI: average price per share
        ("CA-buyback_or_tender-19", "buyback_ratio"),  # OPY: 5% of shares outstanding
        ("CA-demerger_or_spin_off-05", "child_ticker"),  # SITC: CURB
        ("CA-demerger_or_spin_off-08", "child_ticker"),  # ILMN: GRAL
        ("CA-roc-06", "amount_per_share"),  # BHR: 2023 tax table amount
    }
    rejected = {
        ("CA-merger-02", "cash_term"): "total upfront purchase price, not cash per share",
        ("CA-merger-06", "cash_term"): "cash election formula, not a fixed per-share amount",
        ("CA-merger-14", "stock_term"): "narrative consideration, not an exchange ratio",
    }

    applied = []
    for ref in v2["references"]:
        rid = ref.get("reference_id")
        row = rows.get(rid)
        if not row:
            continue
        for field, finding in row.get("accepted", {}).items():
            if (rid, field) not in accepted:
                continue
            item = ref["engine_fields"].get(field)
            if item is None:
                continue
            item.update({
                "value": finding["value"],
                "status": "PRESENT",
                "source_url": finding["source_url"],
                "source_date": finding["source_date"],
                "source_basis": "incremental_source_quote_match",
                "quote": finding["quote"],
            })
            applied.append({"reference_id": rid, "ticker": ref["ticker"], "field": field,
                            "value": finding["value"], "quote": finding["quote"]})

    # Recompute aggregate status counts.
    counts = {}
    for ref in v2["references"]:
        for item in ref["engine_fields"].values():
            counts[item["status"]] = counts.get(item["status"], 0) + 1
    v2["field_status_counts"] = dict(sorted(counts.items()))
    v2["incremental_verification"] = {
        "report": str(REPORT_PATH.relative_to(ROOT)).replace("\\", "/"),
        "report_sha256": hashlib.sha256(REPORT_PATH.read_bytes()).hexdigest(),
        "events_checked": report["events_checked"],
        "accepted_after_review": applied,
        "rejected_after_review": [
            {"reference_id": rid, "field": field, "reason": reason}
            for (rid, field), reason in rejected.items()
        ],
    }
    v2["content_sha256"] = hashlib.sha256(
        json.dumps(v2["references"], ensure_ascii=False, sort_keys=True,
                   separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    v2["frozen_at"] = datetime.now(ZoneInfo("Asia/Shanghai")).isoformat()
    V2_PATH.write_text(json.dumps(v2, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (ROOT / "data" / "ca-engine-groundtruth-v2.sha256").write_text(
        f"{v2['content_sha256']}  {V2_PATH.name}\n", encoding="utf-8")
    (REPORT_PATH.parent / "manual_review.json").write_text(
        json.dumps({"accepted": applied, "rejected": [
            {"reference_id": rid, "field": field, "reason": reason}
            for (rid, field), reason in rejected.items()
        ]}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "applied": applied,
        "field_status_counts": v2["field_status_counts"],
        "content_sha256": v2["content_sha256"],
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
