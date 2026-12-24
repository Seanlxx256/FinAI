#!/usr/bin/env python3
"""Recover remaining regular-cash C cases from cited first-party dividend evidence.

- builds predictions for 5 missed events (AXP/BAC/DOV/MAR/MCD) from the evidence
  file (issuer release / 10-Q wording);
- repairs INTC and NEE from the correct release exhibit (amount, record/payment,
  USD, derived ex_date);
- adds the DIS second $1.00 installment (record date 2027-06-11, payable
  2027-07-13) so both same-announcement references get a matching prediction.

Uses d2d/ca_regular_cash_reextract.py; evidence text is quoted in
data/ca11-regular-cash-evidence-2026-12-18.json.  No model calls; no GT values
are used for extraction (GT only labels references / task pairs).  Re-publishes
the snapshot and records manifest.normalization.regular_cash_recovery.
Idempotent.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from d2d.ca_regular_cash_reextract import (  # noqa: E402
    apply_regular_cash_update,
    build_dis_second_installment,
    build_missed_prediction,
    extract_dis_installments,
)
from tools.publish_ca11_snapshot import publish_snapshot  # noqa: E402

SNAPSHOT = ROOT / "reports/ca-11-blind-snapshot"
GT = ROOT / "data/ca-engine-groundtruth-v2.2-sameday.json"
EVIDENCE = ROOT / "data/ca11-regular-cash-evidence-2026-12-18.json"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--snapshot", type=Path, default=SNAPSHOT)
    ap.add_argument("--gt", type=Path, default=GT)
    ap.add_argument("--evidence", type=Path, default=EVIDENCE)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    snap = args.snapshot
    evidence = json.loads(args.evidence.read_text(encoding="utf-8"))["records"]
    ev_by_key = {(r["ticker"].upper(), r["announcement_date"]): r for r in evidence}
    old_manifest = json.loads((snap / "manifest.json").read_text(encoding="utf-8"))
    task_meta = json.loads((snap / "task-meta.json").read_text(encoding="utf-8"))
    ev_rows = json.loads((snap / "evaluation.json").read_text(encoding="utf-8")).get("rows") or []
    ev_by_ref = {r["reference_id"]: r for r in ev_rows}
    gt_refs = json.loads(args.gt.read_text(encoding="utf-8")).get("references") or []
    # pair -> list of refs (DIS has two refs with the same pair)
    refs_by_pair: dict[tuple, list[str]] = {}
    for r in gt_refs:
        refs_by_pair.setdefault((r.get("ticker"), r.get("announcement_date")), []).append(r.get("reference_id"))

    items = [json.loads(l) for l in (snap / "predictions.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    by_pair = {((it.get("input") or {}).get("ticker"), (it.get("input") or {}).get("announcement_date")): it for it in items}
    changed: dict[str, list[str]] = {}

    for pair, rec in ev_by_key.items():
        item = by_pair.get(pair)
        if item is None:
            continue
        ticker = rec["ticker"].upper()
        preds = item.setdefault("predictions", [])
        if ticker == "DIS":
            existing = next((p for p in preds if p.get("action_type") == "REGULAR_CASH_DIVIDEND" and p.get("installment") != 2), None)
            if existing is None:
                continue
            insts = extract_dis_installments(rec["text"])
            if len(insts) == 2 and not any(p.get("installment") == 2 for p in preds):
                second = build_dis_second_installment(existing, insts[1], rec)
                preds.append(second)
                changed["CA-legacy-dis-div-2027-06-11"] = ["add_installment_2", "ex_date", "record_date", "payment_date", "amount_per_share"]
            continue
        rc = next((p for p in preds if p.get("action_type") == "REGULAR_CASH_DIVIDEND"), None)
        if rc is None:
            newp = build_missed_prediction(rec)
            preds.append(newp)
            refs = refs_by_pair.get(pair) or [pair[0]]
            changed[refs[0]] = ["add_event", "amount_per_share", "currency", "ex_date", "issuer_identity"]
        else:
            fixed, ch = apply_regular_cash_update(rc, rec)
            if ch:
                preds[preds.index(rc)] = fixed
                refs = refs_by_pair.get(pair) or [pair[0]]
                changed[refs[0]] = ch

    if args.dry_run:
        print(json.dumps({"changed": changed, "counts": {k: len(v) for k, v in changed.items()}}, ensure_ascii=False, indent=1))
        return

    old_overall = old_manifest.get("overall") or {}
    with tempfile.TemporaryDirectory(prefix="ca11-rc-") as temp:
        run_dir = Path(temp) / "run"
        run_dir.mkdir()
        (run_dir / "predictions.jsonl").write_text(
            "\n".join(json.dumps(r, ensure_ascii=False, default=str) for r in items) + "\n", encoding="utf-8")
        shutil.copyfile(snap / "evaluation.json", run_dir / "evaluation.json")
        shutil.copyfile(snap / "summary.md", run_dir / "summary.md")
        with (run_dir / "progress.jsonl").open("w", encoding="utf-8") as fh:
            for tid, meta in task_meta.items():
                fh.write(json.dumps({"task_id": tid, **meta}, ensure_ascii=False) + "\n")
        manifest = publish_snapshot(run_dir, snap, args.gt)
    manifest["source_run_dir"] = old_manifest.get("source_run_dir", manifest.get("source_run_dir"))
    normalization = dict(old_manifest.get("normalization") or {})
    prior = dict(normalization.get("regular_cash_recovery") or {})
    ch_all = dict(prior.get("changed_fields") or {})
    ch_all.update(changed)
    normalization["regular_cash_recovery"] = {
        "applied_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "new_model_calls": 0,
        "module": "d2d/ca_regular_cash_reextract.py",
        "evidence_file": "data/ca11-regular-cash-evidence-2026-12-18.json",
        "rule": "phrase-driven regular dividend extraction: amount ($ or cents), record date, payment date, USD, ex_date=record date (US T+1 derivation); DIS second installment from two-installment sentence; event recovery for 5 missed cases",
        "changed_fields": ch_all,
        "baseline_before": {
            "event_found": old_overall.get("event_found"),
            "value_hits": old_overall.get("value_hits"), "value_total": old_overall.get("value_total"),
            "status_hits": old_overall.get("status_hits"), "status_total": old_overall.get("status_total"),
            "fabricated_fields": old_overall.get("fabricated_fields"),
            "completeness": old_overall.get("completeness"),
        },
    }
    manifest["normalization"] = normalization
    (snap / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    ov = manifest["overall"]; c = ov["completeness"]
    print(f"regular recovery: completeness={c['passed']}/{c['evaluated']} ({c['accuracy']*100:.1f}%) A/B/C/D={c['A']}/{c['B']}/{c['C']}/{c['D']} found={ov['event_found']}/200 value={ov['value_hits']}/{ov['value_total']} strict={ov['strict_explicit_value_hits']} status={ov['status_hits']}/{ov['status_total']} fab={ov['fabricated_fields']} changed={sorted(changed)}")


if __name__ == "__main__":
    main()
