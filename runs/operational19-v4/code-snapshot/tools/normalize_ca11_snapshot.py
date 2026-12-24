#!/usr/bin/env python3
"""Re-publish the archived 11-CA snapshot after deterministic normalization.

No new model calls are made: existing predictions are passed through
``d2d.ca_prediction_repair.repair_prediction_evidence`` (evidence-backed fills of
empty M&A fields) and the evaluator's equivalence normalizers (ratio text,
explicit approximate percentages).  The script preserves the original
``source_run_dir`` and task metadata, re-evaluates, and updates the snapshot
summary/manifest.  Idempotent.
"""
from __future__ import annotations

import json
import shutil
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from d2d.ca_prediction_repair import repair_prediction_evidence  # noqa: E402
from tools.publish_ca11_snapshot import publish_snapshot  # noqa: E402
SNAPSHOT = ROOT / "reports/ca-11-blind-snapshot"
GT = ROOT / "data/ca-engine-groundtruth-v2.2-sameday.json"


def main() -> None:
    snap = SNAPSHOT
    old_manifest = json.loads((snap / "manifest.json").read_text(encoding="utf-8"))
    old_task_meta = json.loads((snap / "task-meta.json").read_text(encoding="utf-8"))
    old_overall = old_manifest.get("overall") or {}
    repaired_ids: list[str] = []
    rows = []
    for line in (snap / "predictions.jsonl").read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        item = json.loads(line)
        new_preds = []
        for pred in item.get("predictions") or []:
            fixed = repair_prediction_evidence(pred)
            if fixed is not pred:
                repaired_ids.append(str(item.get("task_id")))
            new_preds.append(fixed)
        item["predictions"] = new_preds
        rows.append(item)
    with tempfile.TemporaryDirectory(prefix="ca11-norm-") as temp:
        run_dir = Path(temp) / "run"
        run_dir.mkdir()
        (run_dir / "predictions.jsonl").write_text(
            "\n".join(json.dumps(r, ensure_ascii=False, default=str) for r in rows) + "\n",
            encoding="utf-8",
        )
        # Preserve usage/model_config and existing summary text; task metadata via progress.jsonl.
        shutil.copyfile(snap / "evaluation.json", run_dir / "evaluation.json")
        shutil.copyfile(snap / "summary.md", run_dir / "summary.md")
        with (run_dir / "progress.jsonl").open("w", encoding="utf-8") as fh:
            for tid, meta in old_task_meta.items():
                fh.write(json.dumps({"task_id": tid, **meta}, ensure_ascii=False) + "\n")
        manifest = publish_snapshot(run_dir, snap, GT)
    # Restore the original source run and record the deterministic normalization pass.
    manifest["source_run_dir"] = old_manifest.get("source_run_dir", manifest.get("source_run_dir"))
    manifest["normalization"] = {
        "applied_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "new_model_calls": 0,
        "prediction_repair": {
            "module": "d2d/ca_prediction_repair.py",
            "rule": "evidence-backed fills for empty M&A fields: cash_term from explicit $ quote; option_election from election quote language; cash_ccy from explicit transaction currency when cash/mixed/evidenced election",
            "repaired_tasks": sorted(set(repaired_ids)),
        },
        "evaluator_normalization": [
            "share-ratio text: strip 'of common/preferred/ordinary/capital stock|shares' qualifiers",
            "explicit approximate percentage: GT 'approx. N%' matches predicted 'N%'",
        ],
        "baseline_before": {
            "value_hits": old_overall.get("value_hits"), "value_total": old_overall.get("value_total"),
            "status_hits": old_overall.get("status_hits"), "status_total": old_overall.get("status_total"),
            "fabricated_fields": old_overall.get("fabricated_fields"),
            "completeness": old_overall.get("completeness"),
        },
    }
    (snap / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    ov = manifest["overall"]
    c = ov["completeness"]
    print(f"normalized snapshot: completeness={c['passed']}/{c['evaluated']} ({c['accuracy']*100:.1f}%) A/B/C/D={c['A']}/{c['B']}/{c['C']}/{c['D']} value={ov['value_hits']}/{ov['value_total']} status={ov['status_hits']}/{ov['status_total']} fab={ov['fabricated_fields']} repaired_tasks={sorted(set(repaired_ids))}")


if __name__ == "__main__":
    main()
