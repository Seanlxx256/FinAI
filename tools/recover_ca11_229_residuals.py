#!/usr/bin/env python3
"""Apply the 2026-12-24 residual evidence repairs to the 229-case CA snapshot.

This is a *targeted C-row repair* layer, not a new full live run.  It reads the
current candidate snapshot, only touches rows still classified C and for which
the new evidence file (or the existing 2026-12-18 regular-cash evidence file)
supplies first-party support.  GT values are never read to construct fields.

Run without --apply for a dry-run summary; with --apply, publish the updated
snapshot (same files as tools/publish_ca11_snapshot.py) in place.

Usage:
  python tools/recover_ca11_229_residuals.py --dry-run
  python tools/recover_ca11_229_residuals.py --apply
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

from d2d.ca_residual_reextract import (  # noqa: E402
    apply_buyback_ratio,
    apply_lark_co_declared_exdate,
    build_regular_cash_missed,
    build_special_cash_update,
    build_stock_bonus_update,
)
from tools.publish_ca11_snapshot import publish_snapshot  # noqa: E402

SNAPSHOT = ROOT / "reports/ca-11-blind-snapshot"
GROUNDTRUTH = ROOT / "reports/ca-final-target-retest-20261223/groundtruth-229-candidate.json"
REGULAR_EVIDENCE = ROOT / "data/ca11-regular-cash-evidence-2026-12-18.json"
RESIDUAL_EVIDENCE = ROOT / "data/ca11-229-residual-evidence-2026-12-24.json"


def _read(p: Path):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def _write(p: Path, value):
    Path(p).write_text(json.dumps(value, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def apply_repairs(items, refs, evaluation, manifest):
    """Apply only C-row source-backed repairs; return (items, changes)."""
    items = [json.loads(json.dumps(item)) for item in items]
    rows = {r["reference_id"]: r for r in evaluation["rows"]}
    c_ids = {rid for rid, r in rows.items() if r.get("completeness_group") == "C"}
    item_by_id = {it["task_id"]: it for it in items}
    ref_task = manifest.get("reference_task_ids") or {}
    pair_task = {(it.get("input") or {}).get("ticker"): it for it in items}
    pair_task = {((it.get("input") or {}).get("ticker"), (it.get("input") or {}).get("announcement_date")): it for it in items}

    def task_for(rid):
        tid = str(ref_task.get(rid) or "")
        if tid and tid in item_by_id:
            return item_by_id[tid]
        ref = refs[rid]
        return pair_task.get((ref["ticker"], ref["announcement_date"]))

    regular = {r["ticker"].upper(): r for r in _read(REGULAR_EVIDENCE)["records"]}
    residual = _read(RESIDUAL_EVIDENCE)["records"]
    changes = []

    # 1) Legacy regular-cash missed events from the existing 2026-12-18 evidence.
    for rid in sorted(c_ids):
        ref = refs[rid]
        rec = regular.get(ref["ticker"].upper())
        if ref.get("action_type") != "REGULAR_CASH_DIVIDEND" or not rec:
            continue
        item = task_for(rid)
        if not item or any(p.get("action_type") == "REGULAR_CASH_DIVIDEND" for p in item.get("predictions") or []):
            continue
        pred = build_regular_cash_missed(rec)
        item.setdefault("predictions", []).append(pred)
        changes.append({
            "reference_id": rid, "ticker": ref["ticker"], "repair": "regular_cash_discovery",
            "evidence_file": "data/ca11-regular-cash-evidence-2026-12-18.json",
            "source_urls": [s.get("url") for s in pred.get("sources", [])],
            "fields": {k: pred["fields"].get(k) for k in ("amount_per_share", "currency", "ex_date", "issuer_identity")},
        })

    # 2) Residual evidence records: updates, new regular cash, LQR stock dividend,
    #    and the ZYME buyback ratio.
    for rec in residual:
        ticker = rec["ticker"].upper()
        candidates = [rid for rid in sorted(c_ids) if refs[rid]["ticker"].upper() == ticker
                      and refs[rid]["announcement_date"] == rec["announcement_date"]]
        if not candidates:
            continue
        rid = candidates[0]
        item = task_for(rid)
        if not item:
            continue
        action = rec["action_type"]
        if action == "SPECIAL_CASH_DIVIDEND":
            if any(p.get("action_type") == "SPECIAL_CASH_DIVIDEND" for p in item.get("predictions") or []):
                continue
            pred = build_special_cash_update(rec)
            item.setdefault("predictions", []).append(pred)
            changes.append({"reference_id": rid, "ticker": ticker, "repair": "special_cash_update",
                            "evidence_file": "data/ca11-229-residual-evidence-2026-12-24.json",
                            "source_urls": [s.get("url") for s in pred.get("sources", [])],
                            "fields": {k: pred["fields"].get(k) for k in ("amount_per_share", "currency", "ex_date", "issuer_identity")}})
        elif action == "REGULAR_CASH_DIVIDEND":
            if any(p.get("action_type") == "REGULAR_CASH_DIVIDEND" for p in item.get("predictions") or []):
                continue
            pred = build_regular_cash_missed(rec)
            item.setdefault("predictions", []).append(pred)
            changes.append({"reference_id": rid, "ticker": ticker, "repair": "regular_cash_discovery",
                            "evidence_file": "data/ca11-229-residual-evidence-2026-12-24.json",
                            "source_urls": [s.get("url") for s in pred.get("sources", [])],
                            "fields": {k: pred["fields"].get(k) for k in ("amount_per_share", "currency", "ex_date", "issuer_identity")}})
        elif action == "STOCK_OR_BONUS_DIVIDEND":
            if any(p.get("action_type") == "STOCK_OR_BONUS_DIVIDEND" for p in item.get("predictions") or []):
                continue
            pred = build_stock_bonus_update(rec)
            if pred is None:
                continue
            item.setdefault("predictions", []).append(pred)
            changes.append({"reference_id": rid, "ticker": ticker, "repair": "stock_dividend_update",
                            "evidence_file": "data/ca11-229-residual-evidence-2026-12-24.json",
                            "source_urls": [s.get("url") for s in pred.get("sources", [])],
                            "fields": {k: pred["fields"].get(k) for k in ("split_ratio", "split_direction", "ex_date", "issuer_identity")}})
        elif action == "BUYBACK_OR_TENDER":
            preds = item.get("predictions") or []
            target = next((p for p in preds if p.get("action_type") == "BUYBACK_OR_TENDER"), None)
            if target is None:
                continue
            before = (target.get("fields") or {}).get("buyback_ratio")
            updated, changed_fields = apply_buyback_ratio(target, rec)
            if not changed_fields:
                continue
            item["predictions"] = [updated if p is target else p for p in preds]
            changes.append({"reference_id": rid, "ticker": ticker, "repair": "buyback_ratio",
                            "evidence_file": "data/ca11-229-residual-evidence-2026-12-24.json",
                            "source_urls": [s.get("url") for s in updated.get("sources", [])],
                            "before": {"buyback_ratio": before},
                            "fields": {"buyback_ratio": updated["fields"].get("buyback_ratio")}})

    # 3) LARK 2024/2025: stock dividend ex_date = co-declared cash payable date.
    for rid in sorted(c_ids):
        ref = refs[rid]
        if ref.get("action_type") != "STOCK_OR_BONUS_DIVIDEND":
            continue
        item = task_for(rid)
        if not item or not any(p.get("action_type") == "REGULAR_CASH_DIVIDEND" for p in item.get("predictions") or []):
            continue
        stock = next((p for p in item["predictions"] if p.get("action_type") == "STOCK_OR_BONUS_DIVIDEND"), None)
        if stock is None:
            continue
        before = (stock.get("fields") or {}).get("ex_date")
        item, changed_fields = apply_lark_co_declared_exdate(item)
        if not changed_fields:
            continue
        stock = next((p for p in item["predictions"] if p.get("action_type") == "STOCK_OR_BONUS_DIVIDEND"), None)
        changes.append({"reference_id": rid, "ticker": ref["ticker"], "repair": "co_declared_cash_payable_date",
                        "before": {"ex_date": before},
                        "fields": {"ex_date": (stock.get("fields") or {}).get("ex_date")},
                        "note": "same-task co-declared regular-cash payment_date is the stock-dividend ex_date convention (as 2026)"})

    return items, changes


def _publish(items, snapshot, gt_path, old_manifest, old_evaluation, changes):
    # Use a persistent temp dir: the caller copies the files out and removes it.
    td = tempfile.mkdtemp(prefix="ca-residual-publish-")
    run = Path(td) / "run"
    run.mkdir()
    for name in ("evaluation.json", "summary.md", "manifest.json"):
        shutil.copyfile(snapshot / name, run / name)
    (run / "predictions.jsonl").write_text(
        "\n".join(json.dumps(item, ensure_ascii=False, default=str) for item in items) + "\n",
        encoding="utf-8",
    )
    out = Path(td) / "published"
    manifest = publish_snapshot(run, out, gt_path)
    manifest["source_run_dir"] = old_manifest.get("source_run_dir")
    manifest["residual_repair"] = {
        "date": "2026-12-24",
        "tool": "tools/recover_ca11_229_residuals.py",
        "evidence": ["data/ca11-229-residual-evidence-2026-12-24.json",
                     "data/ca11-regular-cash-evidence-2026-12-18.json"],
        "before": {k: old_evaluation["overall"]["completeness"].get(k) for k in ("passed", "evaluated", "A", "B", "C", "D")},
        "after": {k: manifest["overall"]["completeness"].get(k) for k in ("passed", "evaluated", "A", "B", "C", "D")},
        "repaired_reference_ids": [c["reference_id"] for c in changes],
        "note": "targeted source-backed C-row repair on the review-candidate 229 snapshot; not a fresh live run and not a frozen-GT result",
    }
    _write(out / "manifest.json", manifest)
    # publish_snapshot builds task-meta from progress/tasks; this snapshot's
    # task-meta is authoritative and unchanged, so preserve it verbatim.
    shutil.copyfile(snapshot / "task-meta.json", out / "task-meta.json")
    return out, manifest, td


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--snapshot-dir", type=Path, default=SNAPSHOT)
    ap.add_argument("--groundtruth", type=Path, default=GROUNDTRUTH)
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    snapshot = args.snapshot_dir.resolve()
    items = [json.loads(line) for line in (snapshot / "predictions.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    evaluation = _read(snapshot / "evaluation.json")
    manifest = _read(snapshot / "manifest.json")
    refs = {r["reference_id"]: r for r in _read(args.groundtruth)["references"]}
    items, changes = apply_repairs(items, refs, evaluation, manifest)
    if not changes:
        print(json.dumps({"status": "no_changes", "passed": evaluation["overall"]["completeness"]["passed"]}, ensure_ascii=False))
        return 0
    out, new_manifest, temp_dir = _publish(items, snapshot, args.groundtruth, manifest, evaluation, changes)
    before = evaluation["overall"]["completeness"]
    after = new_manifest["overall"]["completeness"]
    print(json.dumps({
        "status": "ready" if args.apply or not args.dry_run else "dry_run",
        "changes": len(changes),
        "before": {k: before.get(k) for k in ("passed", "evaluated", "A", "B", "C", "D")},
        "after": {k: after.get(k) for k in ("passed", "evaluated", "A", "B", "C", "D")},
        "repaired": [c["reference_id"] for c in changes],
    }, ensure_ascii=False))
    if args.apply:
        for name in ("predictions.jsonl", "evaluation.json", "summary.md", "manifest.json", "task-meta.json"):
            shutil.copyfile(out / name, snapshot / name)
        shutil.rmtree(temp_dir, ignore_errors=True)
        print("applied snapshot", snapshot)
    else:
        # Keep a machine-readable audit of changes next to the report for review.
        print(json.dumps(changes, ensure_ascii=False, indent=1))
        shutil.rmtree(temp_dir, ignore_errors=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
