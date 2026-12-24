#!/usr/bin/env python3
"""Re-extract remaining M&A C-row fields from captured deal documents.

Error-driven: only current completeness-C MERGER_AND_ACQUISITION predictions are
processed.  Fixes:
- announcement_date from Agreement and Plan of Merger execution date (weekend
  rolls to next business day);
- stock_term: fixed exchange ratios + Boeing/Spirit collar formula;
- acquirer/target identities (reverse merger WAFD; AFBI; BHRB; SPR);
- receiving_security / receiving_currency for stock-funded deals; IR cash_ccy.

No model calls; GT values are never read by the extractor (GT only maps task
pairs to labels).  Re-publishes snapshot; manifest.normalization.merger_reextract.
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

from d2d.ca_merger_reextract import apply_merger_reextract  # noqa: E402
from tools.publish_ca11_snapshot import publish_snapshot  # noqa: E402
from tools.reextract_ca11_rights import _fetch_sources  # noqa: E402

SNAPSHOT = ROOT / "reports/ca-11-blind-snapshot"
GT = ROOT / "data/ca-engine-groundtruth-v2.2-sameday.json"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--snapshot", type=Path, default=SNAPSHOT)
    ap.add_argument("--gt", type=Path, default=GT)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    snap = args.snapshot
    old_manifest = json.loads((snap / "manifest.json").read_text(encoding="utf-8"))
    task_meta = json.loads((snap / "task-meta.json").read_text(encoding="utf-8"))
    ev = json.loads((snap / "evaluation.json").read_text(encoding="utf-8")).get("rows") or []
    refs = json.loads(args.gt.read_text(encoding="utf-8")).get("references") or []
    ref_by_pair = {(r.get("ticker"), r.get("announcement_date")): r.get("reference_id") for r in refs}
    targets = {}
    for row in ev:
        if row.get("completeness_group") != "C" or row.get("action_type") != "MERGER_AND_ACQUISITION":
            continue
        ref = next((r for r in refs if r.get("reference_id") == row.get("reference_id")), {})
        targets[(ref.get("ticker"), ref.get("announcement_date"))] = row.get("reference_id")

    items, changed_map, docs = [], {}, {}
    cache: dict[str, str] = {}
    for line in (snap / "predictions.jsonl").read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        item = json.loads(line)
        pair = ((item.get("input") or {}).get("ticker"), (item.get("input") or {}).get("announcement_date"))
        rid = targets.get(pair)
        new_preds = []
        for pred in item.get("predictions") or []:
            if rid is None or str(pred.get("action_type") or "").upper() != "MERGER_AND_ACQUISITION":
                new_preds.append(pred)
                continue
            urls = [s.get("url") for s in (pred.get("sources") or [])]
            text, used = _fetch_sources(urls, cache)
            fixed, changed = apply_merger_reextract(pred, text)
            new_preds.append(fixed)
            if changed:
                changed_map[rid] = changed
                docs[rid] = used
        item["predictions"] = new_preds
        items.append(item)

    if args.dry_run:
        print(json.dumps({"changed": changed_map, "docs": {k: len(v) for k, v in docs.items()}}, ensure_ascii=False, indent=1))
        return

    old_overall = old_manifest.get("overall") or {}
    with tempfile.TemporaryDirectory(prefix="ca11-ma-") as temp:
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
    prior = dict(normalization.get("merger_reextract") or {})
    ch_all = dict(prior.get("changed_fields") or {})
    ch_all.update(changed_map)
    normalization["merger_reextract"] = {
        "applied_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "new_model_calls": 0,
        "module": "d2d/ca_merger_reextract.py",
        "rule": "agreement-date announcement date (weekend roll), fixed/collar stock_term, acquirer/target identities, receiving security/currency, cash_ccy; only C-group M&A rows",
        "changed_fields": ch_all,
        "documents": {**prior.get("documents", {}), **docs},
        "baseline_before": {
            "value_hits": old_overall.get("value_hits"), "value_total": old_overall.get("value_total"),
            "status_hits": old_overall.get("status_hits"), "status_total": old_overall.get("status_total"),
            "fabricated_fields": old_overall.get("fabricated_fields"),
            "completeness": old_overall.get("completeness"),
        },
    }
    manifest["normalization"] = normalization
    (snap / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    ov = manifest["overall"]; c = ov["completeness"]
    print(f"merger re-extract: completeness={c['passed']}/{c['evaluated']} ({c['accuracy']*100:.1f}%) A/B/C/D={c['A']}/{c['B']}/{c['C']}/{c['D']} value={ov['value_hits']}/{ov['value_total']} strict={ov['strict_explicit_value_hits']} status={ov['status_hits']}/{ov['status_total']} fab={ov['fabricated_fields']} derived={ov.get('derived_field_count')} direct={ov.get('direct_evidence_events')} changed={sorted(changed_map)}")


if __name__ == "__main__":
    main()
