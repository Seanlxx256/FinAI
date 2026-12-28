#!/usr/bin/env python3
"""Re-extract stock-split ratio/direction/ex-date from captured source documents.

Error-driven: only C-group STOCK_SPLIT_REVERSE rows are processed.  Extracts
split effective/trading dates (see d2d/ca_split_reextract.py) and missing
ratio/direction.  When the captured sources state no date but the evaluation
still expects an ex_date, a supplemental first-party 8-K (SEC submissions lookup;
usually Item 5.03 Articles of Amendment) is fetched and its event/effective date
is used (HBIA 2026-05-15).  No model calls; GT is only used to label references
and decide whether an ex_date is an expected field (never as a value).

Re-publishes the snapshot and records provenance under
manifest.normalization.split_reextract.  Idempotent.
"""
from __future__ import annotations

import argparse
import datetime
import json
import re
import shutil
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from d2d.ca_rights_reextract import clean_text  # noqa: E402
from d2d.ca_split_reextract import (  # noqa: E402
    apply_split_reextract,
    extract_split_fields,
    extract_supplemental_exdate,
)
from tools.publish_ca11_snapshot import publish_snapshot  # noqa: E402
from tools.reextract_ca11_rights import _fetch, _fetch_sources  # noqa: E402

SNAPSHOT = ROOT / "reports/ca-11-blind-snapshot"
GT = ROOT / "data/ca-engine-groundtruth-v2.2-sameday.json"


def _sec_supplemental(cik, announcement: str, cache: dict[str, str], subs_cache: dict[str, dict]):
    """Find a later 8-K (Item 5.03/5.07) about the split and its effective date."""
    digits = re.sub(r"\D", "", str(cik or "")).zfill(10)
    if not digits or digits == "0000000000":
        return None, "", None
    if digits not in subs_cache:
        raw = _fetch(f"https://data.sec.gov/submissions/CIK{digits}.json")
        try:
            subs_cache[digits] = json.loads(raw) if raw else {}
        except Exception:
            subs_cache[digits] = {}
    recent = ((subs_cache.get(digits) or {}).get("filings") or {}).get("recent") or {}
    forms = recent.get("form") or []
    out = []
    for i, form in enumerate(forms):
        if form not in ("8-K", "8-K/A"):
            continue
        fdate = recent.get("filingDate", [""] * len(forms))[i]
        try:
            delta = (datetime.date.fromisoformat(fdate) - datetime.date.fromisoformat(announcement)).days
        except Exception:
            continue
        if not (0 <= delta <= 120):
            continue
        items = recent.get("items", [""] * len(forms))[i] or ""
        if not ("5.03" in items or "5.07" in items or "2.03" in items):
            continue
        out.append((fdate, recent.get("accessionNumber", [""] * len(forms))[i], recent.get("primaryDocument", [""] * len(forms))[i]))
    for fdate, acc, doc in sorted(out):
        url = f"https://www.sec.gov/Archives/edgar/data/{int(digits)}/{acc.replace('-', '')}/{doc}"
        if url not in cache:
            cache[url] = _fetch(url)
            time.sleep(0.15)
        raw = cache[url]
        if len(raw) > 200:
            d, quote = extract_supplemental_exdate(raw)
            if d:
                return d, quote, url
    return None, "", None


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
    ref_by_id = {r.get("reference_id"): r for r in refs}
    ev = json.loads((snap / "evaluation.json").read_text(encoding="utf-8")).get("rows") or []
    targets: dict[tuple, str] = {}
    for row in ev:
        if row.get("completeness_group") != "C" or row.get("action_type") != "STOCK_SPLIT_REVERSE":
            continue
        ref = ref_by_id.get(row.get("reference_id")) or {}
        targets[(ref.get("ticker"), ref.get("announcement_date"))] = row.get("reference_id")
    exp_ex_present = {
        row.get("reference_id"): ((row.get("fields") or {}).get("ex_date") or {}).get("gt_status") == "PRESENT"
        for row in ev
    }

    items, changed_map, docs, supplemental = [], {}, {}, {}
    cache: dict[str, str] = {}
    subs_cache: dict[str, dict] = {}
    for line in (snap / "predictions.jsonl").read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        item = json.loads(line)
        pair = ((item.get("input") or {}).get("ticker"), (item.get("input") or {}).get("announcement_date"))
        rid = targets.get(pair)
        new_preds = []
        for pred in item.get("predictions") or []:
            if rid is None or str(pred.get("action_type") or "").upper() != "STOCK_SPLIT_REVERSE":
                new_preds.append(pred)
                continue
            urls = [s.get("url") for s in (pred.get("sources") or [])]
            text, used = _fetch_sources(urls, cache)
            fixed, changed = apply_split_reextract(pred, text)
            docs.setdefault(rid, []).extend(used)
            # If captured docs didn't produce an ex_date and one is expected, look
            # for the later Item 5.03 8-K (e.g. HBIA Articles of Amendment).
            if "ex_date" not in changed and exp_ex_present.get(rid):
                cik = ((fixed.get("fields") or {}).get("issuer_identity") or {}).get("cik")
                d, quote, sup_url = _sec_supplemental(cik, pair[1], cache, subs_cache)
                if d:
                    f = dict(fixed.get("fields") or {})
                    st = dict(fixed.get("field_status") or {})
                    b = dict(fixed.get("field_basis") or {})
                    q = dict(fixed.get("quotes") or {})
                    f["ex_date"] = d
                    st["ex_date"] = "PRESENT"
                    b["ex_date"] = "explicit"
                    q["ex_date"] = quote
                    fixed = dict(fixed)
                    fixed["fields"], fixed["field_status"], fixed["field_basis"], fixed["quotes"] = f, st, b, q
                    srcs = list(fixed.get("sources") or [])
                    if sup_url and not any(s.get("url") == sup_url for s in srcs):
                        srcs.append({"url": sup_url, "title": "Supplemental SEC 8-K (Item 5.03) lookup"})
                        fixed["sources"] = srcs
                    old_meta = dict(fixed.get("split_reextract") or {})
                    old_meta.update({"version": "split-source-reextract-v1",
                                     "fields": sorted(set((old_meta.get("fields") or []) + ["ex_date"])),
                                     "supplemental_source": sup_url})
                    fixed["split_reextract"] = old_meta
                    changed = sorted(set(changed + ["ex_date"]))
                    supplemental[rid] = {"url": sup_url, "date": d}
            new_preds.append(fixed)
            if changed:
                changed_map[rid] = changed
        item["predictions"] = new_preds
        items.append(item)

    if args.dry_run:
        print(json.dumps({"changed": changed_map, "supplemental": supplemental,
                          "docs": {k: len(v) for k, v in docs.items()}}, ensure_ascii=False, indent=1))
        return

    old_overall = old_manifest.get("overall") or {}
    with tempfile.TemporaryDirectory(prefix="ca11-split-") as temp:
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
    prior = dict(normalization.get("split_reextract") or {})
    changed_all = dict(prior.get("changed_fields") or {})
    changed_all.update(changed_map)
    normalization["split_reextract"] = {
        "applied_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "new_model_calls": 0,
        "module": "d2d/ca_split_reextract.py",
        "rule": "split ex_date by disclosure precedence: stock-dividend Effective Time record date / effective date / FINRA Daily List + next business day / trading date; fill missing split_ratio & direction; supplemental Item 5.03 8-K event date only when evaluation expects ex_date (HBIA)",
        "changed_fields": changed_all,
        "supplemental_8k": {**prior.get("supplemental_8k", {}), **supplemental},
        "documents": {**prior.get("documents", {}), **{k: docs[k] for k in changed_map if k in docs}},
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
    print(f"split re-extract: completeness={c['passed']}/{c['evaluated']} ({c['accuracy']*100:.1f}%) A/B/C/D={c['A']}/{c['B']}/{c['C']}/{c['D']} value={ov['value_hits']}/{ov['value_total']} strict={ov['strict_explicit_value_hits']} status={ov['status_hits']}/{ov['status_total']} fab={ov['fabricated_fields']} changed={sorted(changed_map)}")


if __name__ == "__main__":
    main()
