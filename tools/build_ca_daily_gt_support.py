#!/usr/bin/env python3
"""Build a daily-support GT review candidate without touching frozen v3.3.

The candidate promotes six gap_fields_reviewed lifecycle events after their
initial announcement chain has been source-reviewed. The frozen v3.3 files,
the default GT pointer and all main-flow code are left unchanged.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "data/ca-gt-freezes/ca-gt-freeze-20261221-v3.3"
BASE_ANN = BASE / "announcement.json"
BASE_LIFE = BASE / "lifecycle.json"
EVIDENCE = ROOT / "outputs/daily-gt-review-20261223/review-evidence.json"
OUT_ANN = ROOT / "data/ca-announcement-groundtruth-v3.4-daily-support-01.json"
OUT_LIFE = ROOT / "data/ca-lifecycle-groundtruth-v1.4-daily-support-01.json"
KNOWN = {"PRESENT", "DERIVED"}


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def known(item):
    return item.get("status") == "NOT_APPLICABLE" or (
        item.get("status") in KNOWN and item.get("value") not in (None, "", [], {})
    )


def missing(reference):
    return [k for k in reference["engine_required_fields"] if not known(reference["engine_fields"].get(k, {}))]


def initial_field(name, spec, event):
    url = spec.get("source_url") or event["initial_source_url"]
    date = spec.get("source_date") or event["initial_source_date"]
    result = {
        "value": spec.get("value"),
        "status": spec["status"],
        "source_url": url,
        "source_date": date,
        "source_basis": "official_gt_initial_review_01",
    }
    if spec["status"] in KNOWN:
        quote = spec.get("quote")
        if quote:
            result["evidence"] = [{"quote": quote, "source_url": url, "source_date": date}]
        if spec.get("derivation_basis"):
            result["derivation_basis"] = spec["derivation_basis"]
    else:
        result["review_basis"] = spec.get("absence_basis") or spec.get("review_basis")
        result["absence_scope"] = "this_announcement_only"
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", type=Path, default=EVIDENCE)
    parser.add_argument("--out-announcement", type=Path, default=OUT_ANN)
    parser.add_argument("--out-lifecycle", type=Path, default=OUT_LIFE)
    args = parser.parse_args()

    before = {"announcement": sha(BASE_ANN), "lifecycle": sha(BASE_LIFE)}
    evidence = read(args.evidence)
    ann = copy.deepcopy(read(BASE_ANN))
    life = copy.deepcopy(read(BASE_LIFE))
    refs = {r["reference_id"]: r for r in ann["references"]}
    events = {e["event_key"]: e for e in life["events"]}
    promoted = []

    for item in evidence["events"]:
        ref = refs[item["initial_reference_id"]]
        follow = refs[item["followup_reference_id"]]
        event = events[item["event_key"]]
        assert ref["ticker"] == item["ticker"] == event["ticker"] == follow["ticker"]
        assert ref["action_type"] == item["action_type"] == event["action_type"] == follow["action_type"]
        assert event["review_status"] == "gap_fields_reviewed"
        assert follow["review_status"] == "source_reviewed"
        assert ref["review_status"] == "inherited_unreviewed"
        assert event["start"] == item["initial_source_date"]
        assert event["end"] == follow["announcement_date"]

        # Replace only reviewed engine-required fields and preserve any other
        # envelope fields already attached by the parent GT.
        updated = {}
        for name, spec in item["initial_required_fields"].items():
            field = initial_field(name, spec, item)
            updated[name] = field
        for bucket in ("engine_fields", "same_day_fields", "cumulative_fields"):
            target = ref.setdefault(bucket, {})
            for name, field in updated.items():
                target[name] = copy.deepcopy(field)
        ref["missing_required_fields"] = missing(ref)
        ref["review_status"] = "source_reviewed"
        ref["review_reason"] = "Initial official document chain source-reviewed; missing ex_date supplied by a separately source-reviewed follow-up."
        ref["gt_node_role"] = "INITIAL_INCOMPLETE"
        ref["gt_review"] = {
            "revision": evidence["review_id"],
            "scope": "initial engine-required fields and business-key provenance",
            "method": "official full-document comparison",
            "evidence_file": str(args.evidence.relative_to(ROOT)).replace("\\", "/"),
            "business_key_evidence": copy.deepcopy(item["business_key_evidence"]),
        }

        event["review_status"] = "source_reviewed"
        event["business_key"] = copy.deepcopy(item["business_key"])
        event["final_required_fields"] = copy.deepcopy(item["final_required_fields"])
        event["announcement_reference_ids"] = [item["initial_reference_id"], item["followup_reference_id"]]
        event["initial_required_fields"] = {
            name: spec["value"] for name, spec in item["initial_required_fields"].items()
            if spec["status"] in KNOWN and spec.get("value") is not None
        }
        event["followup_disclosures"] = [{
            "published_date": item["followup"]["published_date"],
            "source_url": item["followup"]["source_url"],
            "fields": copy.deepcopy(item["followup"]["fields"]),
            "field_roles": copy.deepcopy(item["followup"].get("field_roles", {})),
        }]
        event["can_complete_within_window"] = True
        event["completion_date_certification"] = "earliest_verified_in_reviewed_sources"
        event["stop_reason"] = "all_required_obtained_in_reviewed_sources"
        event["source_review"] = {
            "review_id": evidence["review_id"],
            "evidence_file": str(args.evidence.relative_to(ROOT)).replace("\\", "/"),
            "initial_reference_id": item["initial_reference_id"],
            "followup_reference_id": item["followup_reference_id"],
            "business_key_evidence": copy.deepcopy(item["business_key_evidence"]),
        }
        event["review_note"] = "Initial chain and ex_date follow-up reviewed for daily-support-01; previous gap-only restriction removed."
        promoted.append(item["event_key"])

    # The parent v3.3 announcement/lifecycle metadata is retained as history;
    # this block identifies the candidate and the effective promotion set.
    effective_ann_source = sum(1 for r in ann["references"] if r.get("review_status") == "source_reviewed")
    effective_ann_pending = sum(1 for r in ann["references"] if r.get("review_status") not in {"source_reviewed", "operational_excluded"})
    effective_life_source = sum(1 for e in life["events"] if e.get("review_status") == "source_reviewed")
    supplement = {
        "version": "daily-support-01",
        "review_id": evidence["review_id"],
        "status": "review_candidate_not_frozen",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "base_freeze_id": evidence["base_freeze_id"],
        "base_announcement_sha256": before["announcement"],
        "base_lifecycle_sha256": before["lifecycle"],
        "evidence_file": str(args.evidence.relative_to(ROOT)).replace("\\", "/"),
        "promoted_event_keys": promoted,
        "source_reviewed_announcement_nodes": effective_ann_source,
        "pending_announcement_nodes": effective_ann_pending,
        "source_reviewed_lifecycle_events": effective_life_source,
    }
    ann["schema_version"] = "ca-announcement-gt-v3.4-daily-support-01-candidate"
    ann["dataset_status"] = "review_candidate_not_frozen"
    ann["source_reviewed_count"] = effective_ann_source
    ann["pending_gt_review"] = effective_ann_pending
    ann["score_note"] = "Review candidate only; v3.3 remains the frozen baseline. Six initial announcement nodes were source-reviewed for daily lifecycle support."
    ann["freeze"] = {
        "freeze_id": None,
        "status": "not_frozen_candidate",
        "based_on_freeze_id": evidence["base_freeze_id"],
        "accepted": False,
    }
    ann["daily_support_supplement"] = supplement
    life["schema_version"] = "ca-lifecycle-gt-v1.4-daily-support-01-candidate"
    life["dataset_status"] = "review_candidate_not_frozen"
    life["freeze"] = {
        "freeze_id": None,
        "status": "not_frozen_candidate",
        "based_on_freeze_id": evidence["base_freeze_id"],
        "accepted": False,
    }
    life["daily_support_supplement"] = supplement

    args.out_announcement.write_text(json.dumps(ann, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    args.out_lifecycle.write_text(json.dumps(life, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    after = {"announcement": sha(BASE_ANN), "lifecycle": sha(BASE_LIFE)}
    if before != after:
        raise SystemExit("Frozen v3.3 files changed unexpectedly")
    print(json.dumps({
        "status": "PASS",
        "promoted_events": promoted,
        "source_reviewed_lifecycle_events": effective_life_source,
        "source_reviewed_announcement_nodes": effective_ann_source,
        "v3_3_unchanged": before == after,
        "out_announcement": str(args.out_announcement),
        "out_lifecycle": str(args.out_lifecycle),
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
