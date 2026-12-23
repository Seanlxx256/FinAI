#!/usr/bin/env python3
"""Re-extract RIGHTS_ISSUE terms from first-party offering documents and republish.

Context: the archived LLM predictions often copied a preferred-stock preference
price or a listing-compliance price into subscription_price, and compressed
subscription_ratio to "pro rata" or "1 right per 1 common share".  This tool
re-reads the already-captured source URLs (SEC/issuer), applies the deterministic
rules in ``d2d.ca_rights_reextract`` and republishes the snapshot.  No model calls
and no GT values are used by the extractor; GT is only read to label reference IDs
in the manifest.

Idempotent; safe to re-run.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from d2d.ca_rights_reextract import apply_rights_reextract, clean_text  # noqa: E402
from tools.publish_ca11_snapshot import publish_snapshot  # noqa: E402

SNAPSHOT = ROOT / "reports/ca-11-blind-snapshot"
GT = ROOT / "data/ca-engine-groundtruth-v2.2-sameday.json"
UA = "FinAI CA research contact: research@example.com"


def _fetch(url: str, timeout: int = 25) -> str:
    try:
        out = subprocess.run(
            ["curl", "-sSL", "-m", str(timeout), "-A", UA, url],
            check=False, capture_output=True,
        )
        if out.stdout:
            return out.stdout.decode("utf-8", "replace")
    except FileNotFoundError:
        pass
    try:  # fallback without local CA bundle (SEC is public)
        import ssl
        import urllib.request
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        return urllib.request.urlopen(req, context=ssl._create_unverified_context(), timeout=timeout).read().decode("utf-8", "replace")
    except Exception:
        return ""


def _source_score(url: str) -> int:
    lo = url.lower()
    score = 0
    if "ex" in lo.split("/")[-1].lower() or "exhibit" in lo:
        score += 3
    if "8k" in lo or "8-k" in lo:
        score += 2
    if any(x in lo for x in ("10-k", "10k", "s-1", "sx1", "s-3", "s3", "earnings", "q4", "q3", "earn")):
        score -= 2
    return score


def _fetch_sources(urls: list[str], cache: dict[str, str], limit: int = 3) -> tuple[str, list[str]]:
    ranked = sorted(dict.fromkeys(u for u in urls if str(u).startswith("http")), key=_source_score, reverse=True)[:limit]
    texts, used = [], []
    for url in ranked:
        if url not in cache:
            cache[url] = _fetch(url)
            time.sleep(0.15)
        raw = cache[url]
        if len(raw) > 200:
            texts.append(clean_text(raw))
            used.append(url)
    return "\n".join(texts), used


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

    items, changed_map, fetched_info = [], {}, {}
    cache: dict[str, str] = {}
    for line in (snap / "predictions.jsonl").read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        item = json.loads(line)
        pair = ((item.get("input") or {}).get("ticker"), (item.get("input") or {}).get("announcement_date"))
        ref_id = ref_by_pair.get(pair)
        new_preds = []
        for pred in item.get("predictions") or []:
            if str(pred.get("action_type") or "").upper() != "RIGHTS_ISSUE":
                new_preds.append(pred)
                continue
            urls = [s.get("url") for s in (pred.get("sources") or [])]
            text, used = _fetch_sources(urls, cache)
            fixed, changed = apply_rights_reextract(pred, text)
            new_preds.append(fixed)
            if changed:
                changed_map[ref_id or f"{pair[0]}-{pair[1]}"] = changed
                fetched_info[ref_id or f"{pair[0]}-{pair[1]}"] = used
        item["predictions"] = new_preds
        items.append(item)

    if args.dry_run:
        print(json.dumps({"changed": changed_map, "docs": {k: len(v) for k, v in fetched_info.items()}}, ensure_ascii=False, indent=1))
        return

    old_overall = old_manifest.get("overall") or {}
    with tempfile.TemporaryDirectory(prefix="ca11-rights-") as temp:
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
    prior = dict(normalization.get("rights_reextract") or {})
    prior_changed = dict(prior.get("changed_fields") or {})
    prior_changed.update(changed_map)
    normalization["rights_reextract"] = {
        "applied_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "new_model_calls": 0,
        "module": "d2d/ca_rights_reextract.py",
        "rule": "deterministic Rights Issue extraction from first-party offering documents (subscription price/ratio/currency; preferred-stock/par/listing-price contexts rejected; TBD price cleared; currency filled only when missing)",
        "changed_fields": prior_changed,
        "documents": {**prior.get("documents", {}), **fetched_info},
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
    print(f"rights re-extract: completeness={c['passed']}/{c['evaluated']} ({c['accuracy']*100:.1f}%) A/B/C/D={c['A']}/{c['B']}/{c['C']}/{c['D']} value={ov['value_hits']}/{ov['value_total']} status={ov['status_hits']}/{ov['status_total']} fab={ov['fabricated_fields']} changed={sorted(changed_map)}")


if __name__ == "__main__":
    main()
