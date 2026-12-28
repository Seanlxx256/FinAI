#!/usr/bin/env python3
"""Sync dynamic columns of reports/ca-11-blind-snapshot/records-200.csv.

Static audit columns (reference_id, task_id, dates, discovery, evidence URL, ...)
are preserved. Dynamic columns are rebuilt from the published evaluation and the
webapp rows so the CSV always matches the webapp / evaluation after a
deterministic normalization pass.
"""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def field_check(row: dict) -> str:
    parts = []
    for f in row.get("field_comparison") or []:
        label = f["field"] + (f"[{f['basis']}]" if f.get("basis") else "")
        parts.append(f"{label}={'OK' if f.get('ok') else 'MISS'}(gt={f.get('gt')}|pred={f.get('agent')})")
    return " ; ".join(parts)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--records", type=Path, default=ROOT / "reports/ca-11-blind-snapshot/records-200.csv")
    ap.add_argument("--evaluation", type=Path, default=ROOT / "reports/ca-11-blind-snapshot/evaluation.json")
    ap.add_argument("--data", type=Path, default=ROOT / "webapp/data.json")
    args = ap.parse_args()
    with args.records.open(encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))
        fieldnames = list(rows[0].keys())
    ev = {r["reference_id"]: r for r in json.loads(args.evaluation.read_text(encoding="utf-8"))["rows"]}
    web = {r["reference_id"]: r for r in json.loads(args.data.read_text(encoding="utf-8"))["rows"] if r.get("suite") == "ca11_blind"}
    changed = 0
    for row in rows:
        rid = row["reference_id"]
        e, w = ev.get(rid), web.get(rid)
        if not e or not w:
            raise SystemExit(f"missing evaluation/webapp row for {rid}")
        dynamic = {
            "status": w["status"],
            "event_found": str(bool(e["event_found"])),
            "value_hits": str(e["value_hits"]),
            "value_total": str(e["value_total"]),
            "strict_explicit_hits": str(e["strict_explicit_value_hits"]),
            "status_hits": str(e["status_hits"]),
            "status_total": str(e["status_total"]),
            "fabricated_fields": str(e["fabricated_fields"]),
            "confidence_5pt": str(w["confidence"]),
            "business_confidence": str(w.get("confidence_level", "")),
            "direct_evidence": str(bool(w.get("direct_evidence", False))),
            "ex_date": str(w.get("ex_date", "") or ""),
            "event_date": str(w.get("event_date", "") or ""),
            "record_date": str(w.get("record_date", "") or ""),
            "payment_date": str(w.get("payment_date", "") or ""),
            "amount_or_term": str(w.get("amount", "") or ""),
            "currency": str(w.get("currency", "") or ""),
            "ex_date_basis": str(w.get("ex_date_basis", "missing") or "missing"),
            "currency_basis": str(w.get("currency_basis", "missing") or "missing"),
            "field_check": field_check(w),
            "notes": str(w.get("note_default", "") or ""),
        }
        if any(str(row.get(k, "")) != v for k, v in dynamic.items()):
            changed += 1
            row.update(dynamic)
    tmp = args.records.with_suffix(".csv.tmp")
    with tmp.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames, lineterminator="\r\n")
        writer.writeheader()
        writer.writerows(rows)
    tmp.replace(args.records)
    print(f"synced {len(rows)} records; {changed} rows changed")


if __name__ == "__main__":
    main()
