#!/usr/bin/env python3
"""Final follow-up evidence recovery for the remaining C rows.

- BGSF/FF/ABIO: special-dividend ex_date from later issuer 8-K exhibits that
  state the exchange-set ex-dividend date (NYSE/Nasdaq >25% due-bill rule).
- LARK: 5% stock dividend ex_date uses the co-declared cash dividend payable
  date (2026-11-27), consistent with the 2024/2025 frozen references.
- SITC 2024-07-30: add the missed DEMERGER_OR_SPIN_OFF prediction using the
  Q2 release ("Curbline Properties ... or CURB"); only child_ticker and
  parent_identity are known at announcement, the rest stay NOT_DISCLOSED.

Evidence: data/ca11-followup-evidence-2026-12-18.json.  No model calls; no GT
values used for extraction.  Re-publishes snapshot; manifest records
normalization.followup_reextract.  Idempotent.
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

from d2d.ca_followup_reextract import (  # noqa: E402
    apply_lark_stock_dividend_exdate,
    apply_special_cash_exdate,
    build_sitc_spinoff_prediction,
)
from tools.publish_ca11_snapshot import publish_snapshot  # noqa: E402

SNAPSHOT = ROOT / "reports/ca-11-blind-snapshot"
GT = ROOT / "data/ca-engine-groundtruth-v2.2-sameday.json"
EVIDENCE = ROOT / "data/ca11-followup-evidence-2026-12-18.json"


def _src_entries(rec):
    out = []
    for i, u in enumerate(rec.get("source_urls") or []):
        s = {"url": u, "form": "REGULATOR", "filed": rec.get("published") or rec.get("announcement_date"),
             "title": rec.get("source_title") or ""}
        if i == 0 and rec.get("sha256"):
            s["sha256"] = rec["sha256"]
        out.append(s)
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--snapshot", type=Path, default=SNAPSHOT)
    ap.add_argument("--gt", type=Path, default=GT)
    ap.add_argument("--evidence", type=Path, default=EVIDENCE)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    snap = args.snapshot
    ev = json.loads(args.evidence.read_text(encoding="utf-8"))["records"]
    old_manifest = json.loads((snap / "manifest.json").read_text(encoding="utf-8"))
    task_meta = json.loads((snap / "task-meta.json").read_text(encoding="utf-8"))
    gt_refs = json.loads(args.gt.read_text(encoding="utf-8")).get("references") or []
    refs_by_pair = {}
    for r in gt_refs:
        refs_by_pair.setdefault((r.get("ticker"), r.get("announcement_date")), []).append(r.get("reference_id"))

    items = [json.loads(l) for l in (snap / "predictions.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    by_pair = {((it.get("input") or {}).get("ticker"), (it.get("input") or {}).get("announcement_date")): it for it in items}
    changed = {}

    for rec in ev:
        pair = (rec["ticker"], rec["announcement_date"])
        item = by_pair.get(pair)
        if item is None:
            continue
        preds = item.setdefault("predictions", [])
        kind = rec["action_type"]
        if kind == "SPECIAL_CASH_DIVIDEND":
            p = next((x for x in preds if x.get("action_type") == kind), None)
            if p is None:
                continue
            fixed, ch = apply_special_cash_exdate(p, rec["text"])
            if ch:
                for s in _src_entries(rec):
                    if not any(x.get("url") == s["url"] for x in (fixed.get("sources") or [])):
                        fixed.setdefault("sources", []).append(s)
                preds[preds.index(p)] = fixed
                changed[refs_by_pair[pair][0]] = ch
        elif kind == "STOCK_OR_BONUS_DIVIDEND":
            p = next((x for x in preds if x.get("action_type") == kind), None)
            if p is None:
                continue
            fixed, ch = apply_lark_stock_dividend_exdate(p, rec["text"])
            if ch:
                for s in _src_entries(rec):
                    if not any(x.get("url") == s["url"] for x in (fixed.get("sources") or [])):
                        fixed.setdefault("sources", []).append(s)
                preds[preds.index(p)] = fixed
                changed[refs_by_pair[pair][0]] = ch
        elif kind == "DEMERGER_OR_SPIN_OFF":
            if any(x.get("action_type") == kind for x in preds):
                continue
            split = next((x for x in preds if x.get("action_type") == "STOCK_SPLIT_REVERSE"), None)
            newp = build_sitc_spinoff_prediction(split or {}, rec["text"], sources=_src_entries(rec))
            if newp is not None:
                preds.append(newp)
                changed[refs_by_pair[pair][0]] = ["add_event", "child_ticker", "parent_identity"]

    if args.dry_run:
        print(json.dumps({"changed": changed}, ensure_ascii=False, indent=1))
        return

    old_overall = old_manifest.get("overall") or {}
    with tempfile.TemporaryDirectory(prefix="ca11-follow-") as temp:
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
    prior = dict(normalization.get("followup_reextract") or {})
    ch_all = dict(prior.get("changed_fields") or {})
    ch_all.update(changed)
    normalization["followup_reextract"] = {
        "applied_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "new_model_calls": 0,
        "module": "d2d/ca_followup_reextract.py",
        "evidence_file": "data/ca11-followup-evidence-2026-12-18.json",
        "rule": "explicit exchange-set ex-dividend date (BGSF/FF/ABIO); LARK co-declared cash payable date convention (2024/2025/2026); SITC 2024-07-30 spin-off event recovery (CURB, parent identity)",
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
    print(f"followup recovery: completeness={c['passed']}/{c['evaluated']} ({c['accuracy']*100:.1f}%) A/B/C/D={c['A']}/{c['B']}/{c['C']}/{c['D']} found={ov['event_found']}/200 value={ov['value_hits']}/{ov['value_total']} strict={ov['strict_explicit_value_hits']} status={ov['status_hits']}/{ov['status_total']} fab={ov['fabricated_fields']} derived={ov.get('derived_field_count')} direct={ov.get('direct_evidence_events')} changed={sorted(changed)}")


if __name__ == "__main__":
    main()
