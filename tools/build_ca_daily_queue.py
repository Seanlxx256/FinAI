#!/usr/bin/env python3
"""Build a pre-registered daily shadow queue from source-reviewed lifecycle GT.

Only a ticker, date window, official identity and source policy are copied into
the runtime config.  GT fields, answer URLs and follow-up dates remain in the
queue audit file and are read only by the offline evaluator.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_LIFECYCLE = ROOT / "data/ca-lifecycle-groundtruth-v1.4-daily-support-01.json"
DEFAULT_CONFIG = ROOT / "config/ca-daily-shadow-v2"
BASE_POLICY = ROOT / "config/ca-daily-small-v1/policy.json"
BASE_SETTINGS = ROOT / "config/ca-daily-small-v1/runtime-settings.json"


def build(lifecycle: Path, config_dir: Path) -> dict:
    doc = json.loads(Path(lifecycle).read_text(encoding="utf-8"))
    events = [e for e in doc.get("events", []) if e.get("review_status") == "source_reviewed"]
    if not events:
        raise ValueError("no source_reviewed lifecycle events")
    events.sort(key=lambda e: (str(e.get("start") or ""), str(e.get("ticker") or ""), str(e.get("event_key") or "")))
    tickers = [str(e["ticker"]).upper() for e in events]
    if len(tickers) != len(set(tickers)):
        raise ValueError("the daily runner requires one window per ticker; duplicate source_reviewed ticker")
    base = json.loads(BASE_POLICY.read_text(encoding="utf-8"))
    policy = {k: v for k, v in base.items() if k != "issuers"}
    policy["version"] = "daily-shadow-v2"
    policy["required_sources"] = ["sec", "issuer_official"]
    policy["allowed_sources"] = ["exchange_official"]
    policy["exchange_hosts"] = ["www.miaxglobal.com"]
    policy["source_scope"] = (
        "Shadow daily validation from official SEC, verified issuer and approved "
        "exchange/OCC sources. No answer URLs or future disclosure schedule."
    )
    policy.setdefault("daily", {})
    policy["daily"].update(exchange_notices=True)
    policy["issuers"] = {}
    jobs = []
    queue = []
    for event in events:
        ticker = str(event["ticker"]).upper()
        final = event.get("final_required_fields") or {}
        identity = final.get("issuer_identity") or {}
        if not isinstance(identity, dict):
            identity = {}
        cik = identity.get("cik")
        name = identity.get("name") or ticker
        if not cik:
            raise ValueError(f"{ticker} missing issuer CIK in final_required_fields")
        policy["issuers"][ticker] = {
            "name": name,
            "cik": str(cik),
            "market": "US",
            "currency": "USD",
            "approved_hosts": [],
        }
        jobs.append({"ticker": ticker, "start": event["start"], "end": event["end"]})
        queue.append({
            "event_key": event.get("event_key"),
            "ticker": ticker,
            "start": event["start"],
            "end": event["end"],
            "action_type": event.get("action_type"),
            "review_status": event.get("review_status"),
            "initial_missing_required": event.get("initial_missing_required") or [],
            "followup_disclosures": len(event.get("followup_disclosures") or []),
            "fields_expected": sum(len(f.get("fields") or {}) for f in (event.get("followup_disclosures") or [])),
            "can_complete_within_window": event.get("can_complete_within_window"),
        })
    config_dir = Path(config_dir)
    config_dir.mkdir(parents=True, exist_ok=True)
    (config_dir / "policy.json").write_text(json.dumps(policy, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (config_dir / "runtime-jobs.json").write_text(json.dumps(jobs, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (config_dir / "runtime-settings.json").write_text(BASE_SETTINGS.read_text(encoding="utf-8"), encoding="utf-8")
    sha = hashlib.sha256(Path(lifecycle).read_bytes()).hexdigest()
    queue_doc = {
        "schema_version": "ca-daily-shadow-queue-v1",
        "lifecycle_gt": str(Path(lifecycle).resolve().relative_to(ROOT.resolve())) if Path(lifecycle).resolve().is_relative_to(ROOT.resolve()) else str(lifecycle),
        "lifecycle_gt_sha256": sha,
        "dataset_status": doc.get("dataset_status"),
        "selection": "review_status == source_reviewed",
        "runtime_inputs_contain_gt": False,
        "events": queue,
    }
    (config_dir / "queue.json").write_text(json.dumps(queue_doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    manifest = {
        "schema_version": "ca-daily-shadow-config-v1",
        "built_from": queue_doc["lifecycle_gt"],
        "built_from_sha256": sha,
        "event_count": len(events),
        "runtime_jobs": jobs,
        "runtime_inputs": ["ticker", "start", "end", "official issuer CIK/name"],
        "runtime_inputs_contain_gt_fields_or_answer_urls": False,
        "candidate_gt_not_frozen": True,
    }
    (config_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lifecycle-gt", type=Path, default=DEFAULT_LIFECYCLE)
    parser.add_argument("--config-dir", type=Path, default=DEFAULT_CONFIG)
    args = parser.parse_args()
    manifest = build(args.lifecycle_gt, args.config_dir)
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
