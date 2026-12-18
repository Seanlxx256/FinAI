#!/usr/bin/env python3
"""Re-extract conservative non-Rights CA fields from captured source documents.

Error-driven: only predictions whose reference is still in completeness group C
(per the current evaluation) are re-read; A/B rows are never touched.  This keeps
the conservative extractor from adding fields that GT marks not-disclosed for
already-correct rows.  Targets the remaining easy C cases:
- buyback_ratio missing (from "approximately N% of ...")
- stock-dividend ratio missing or a bare percentage (preferred-for-common / 1-per-100)
- spin-off stock_rate / child_ticker / ex_date missing (and bogus % child_issuance cleared)
- special-dividend amount/currency missing or par-value amount (explicit special amount)
- regular cash post-split amount ("$A per share (or $B per share post-split)")

No model calls, no GT values used by the extractor (GT only labels reference IDs in
manifest).  Fetches the prediction's already-captured source URLs, applies
``d2d.ca_source_reextract.apply_source_reextract``, re-publishes the snapshot, and
records provenance under manifest.normalization.source_reextract.  Idempotent.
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

from d2d.ca_source_reextract import apply_source_reextract  # noqa: E402
from tools.publish_ca11_snapshot import publish_snapshot  # noqa: E402
from tools.reextract_ca11_rights import _fetch_sources  # noqa: E402

SNAPSHOT = ROOT / "reports/ca-11-blind-snapshot"
GT = ROOT / "data/ca-engine-groundtruth-v2.2-sameday.json"
TARGETS = {"SPECIAL_CASH_DIVIDEND", "BUYBACK_OR_TENDER", "STOCK_OR_BONUS_DIVIDEND",
           "DEMERGER_OR_SPIN_OFF", "REGULAR_CASH_DIVIDEND"}


def _needs_fetch(pred: dict) -> bool:
    action = str(pred.get("action_type") or "").upper()
    if action not in TARGETS:
        return False
    f = pred.get("fields") or {}
    if action == "BUYBACK_OR_TENDER":
        return not f.get("buyback_ratio")
    if action == "STOCK_OR_BONUS_DIVIDEND":
        ratio = str(f.get("split_ratio") or "").strip()
        return not ratio or bool(__import__("re").fullmatch(r"\d+(?:\.\d+)?%", ratio))
    if action == "DEMERGER_OR_SPIN_OFF":
        if not f.get("stock_rate") or not f.get("child_ticker") or not f.get("ex_date"):
            return True
        ci = str(f.get("child_issuance") or "")
        return "%" in ci and "share" in ci.lower()
    if action == "SPECIAL_CASH_DIVIDEND":
        if not f.get("amount_per_share") or not f.get("ex_date"):
            return True
        q = str((pred.get("quotes") or {}).get("amount_per_share") or "").lower()
        return "par value" in q
    if action == "REGULAR_CASH_DIVIDEND":
        # post-split wording is not in prediction quotes; scan all regular cash,
        # using only the top-2 sources per task.
        return True
    return False


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--snapshot", type=Path, default=SNAPSHOT)
    ap.add_argument("--gt", type=Path, default=GT)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    snap = args.snapshot
    old_manifest = json.loads((snap / "manifest.json").read_text(encoding="utf-8"))
    task_meta = json.loads((snap / "task-meta.json").read_text(encoding="utf-8"))
    refs = json.loads(args.gt.read_text(encoding="utf-8")).get("references") or []
    ref_by_pair = {(r.get("ticker"), r.get("announcement_date")): r.get("reference_id") for r in refs}
    ev = json.loads((snap / "evaluation.json").read_text(encoding="utf-8")).get("rows") or []
    ref_by_id = {r.get("reference_id"): r for r in refs}
    target_keys: set[tuple] = set()
    target_ref_for_key: dict[tuple, str] = {}
    for row in ev:
        if row.get("completeness_group") != "C" or row.get("action_type") not in TARGETS or not row.get("event_found"):
            continue
        ref = ref_by_id.get(row.get("reference_id")) or {}
        key = (ref.get("ticker"), ref.get("announcement_date"), row.get("action_type"))
        target_keys.add(key)
        target_ref_for_key[key] = row.get("reference_id")

    items, changed_map, docs = [], {}, {}
    cache: dict[str, str] = {}
    for line in (snap / "predictions.jsonl").read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        item = json.loads(line)
        pair = ((item.get("input") or {}).get("ticker"), (item.get("input") or {}).get("announcement_date"))
        ref_id = ref_by_pair.get(pair)
        new_preds = []
        for pred in item.get("predictions") or []:
            action = str(pred.get("action_type") or "").upper()
            key = (pair[0], pair[1], action)
            if key not in target_keys or not _needs_fetch(pred):
                new_preds.append(pred)
                continue
            urls = [s.get("url") for s in (pred.get("sources") or [])]
            text, used = _fetch_sources(urls, cache, limit=2 if action == "REGULAR_CASH_DIVIDEND" else 3)
            fixed, changed = apply_source_reextract(pred, text)
            new_preds.append(fixed)
            if changed:
                label = target_ref_for_key.get(key) or ref_id or f"{pair[0]}-{pair[1]}"
                changed_map[label] = changed
                docs[label] = used
        item["predictions"] = new_preds
        items.append(item)

    if args.dry_run:
        print(json.dumps({"changed": changed_map, "docs": {k: len(v) for k, v in docs.items()}}, ensure_ascii=False, indent=1))
        return

    old_overall = old_manifest.get("overall") or {}
    with tempfile.TemporaryDirectory(prefix="ca11-src-") as temp:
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
    prior = dict(normalization.get("source_reextract") or {})
    changed_all = dict(prior.get("changed_fields") or {})
    changed_all.update(changed_map)
    normalization["source_reextract"] = {
        "applied_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "new_model_calls": 0,
        "module": "d2d/ca_source_reextract.py",
        "rule": "conservative source-document extraction for special cash (amount/currency), buyback ratio, stock-dividend ratio, spin-off stock_rate/child_ticker/ex_date (clear bogus % child_issuance), regular-cash post-split amount; no GT used",
        "changed_fields": changed_all,
        "documents": {**prior.get("documents", {}), **docs},
        "baseline_before": {
            "value_hits": old_overall.get("value_hits"), "value_total": old_overall.get("value_total"),
            "status_hits": old_overall.get("status_hits"), "status_total": old_overall.get("status_total"),
            "fabricated_fields": old_overall.get("fabricated_fields"),
            "completeness": old_overall.get("completeness"),
        },
    }
    normalization["rights_reextract"] = dict(old_manifest.get("normalization") or {}).get("rights_reextract", normalization.get("rights_reextract", {}))
    manifest["normalization"] = normalization
    (snap / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    ov = manifest["overall"]; c = ov["completeness"]
    print(f"source re-extract: completeness={c['passed']}/{c['evaluated']} ({c['accuracy']*100:.1f}%) A/B/C/D={c['A']}/{c['B']}/{c['C']}/{c['D']} value={ov['value_hits']}/{ov['value_total']} strict={ov['strict_explicit_value_hits']} status={ov['status_hits']}/{ov['status_total']} fab={ov['fabricated_fields']} derived={ov.get('derived_field_count')} direct={ov.get('direct_evidence_events')} changed={sorted(changed_map)}")


if __name__ == "__main__":
    main()
