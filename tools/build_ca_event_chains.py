#!/usr/bin/env python3
"""Build date-chain ground truth for CA engine fields from v2 + explicit updates.

Each root reference remains the original announcement.  A later official filing
that discloses new required fields becomes a separate reference with the same
ticker and a later announcement_date.  Chain metadata makes each date node
independently testable and leaves unresolved chains in a search queue.
"""
from __future__ import annotations

import copy
import hashlib
import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
V2_PATH = ROOT / "data" / "ca-engine-groundtruth-v2.json"
UPDATES_PATH = ROOT / "data" / "ca-engine-groundtruth-v2-chain-updates.json"
CHAINS_PATH = ROOT / "data" / "ca-engine-groundtruth-v2-chains.json"
QUEUE_PATH = ROOT / "data" / "ca-engine-groundtruth-v2-chain-queue.json"
SHA_PATH = ROOT / "data" / "ca-engine-groundtruth-v2-chains.sha256"

ALLOWED_STATUSES = {"PRESENT", "NOT_DISCLOSED_AT_ANNOUNCEMENT", "DERIVED", "NOT_APPLICABLE"}


def missing_required(required, fields):
    return [
        name for name in required
        if fields[name]["status"] == "NOT_DISCLOSED_AT_ANNOUNCEMENT"
    ]


def build():
    v2 = json.loads(V2_PATH.read_text(encoding="utf-8"))
    updates = json.loads(UPDATES_PATH.read_text(encoding="utf-8"))
    updates_by_root = {}
    for update in updates:
        updates_by_root.setdefault(update["root_reference_id"], []).append(update)

    roots = []
    for ref in v2["references"]:
        item = copy.deepcopy(ref)
        item["chain_id"] = ref["reference_id"]
        item["root_reference_id"] = ref["reference_id"]
        item["sequence"] = 1
        item["date_role"] = "initial_announcement"
        item["field_updates"] = {}
        item["same_day_fields"] = copy.deepcopy(item["engine_fields"])
        item["cumulative_fields"] = copy.deepcopy(item["engine_fields"])
        roots.append(item)

    refs_by_id = {ref["reference_id"]: ref for ref in roots}
    chains = []
    updates_out = []
    for root in roots:
        required = list(root.get("engine_required_fields") or ())
        if required:
            initial_missing = missing_required(required, root["engine_fields"])
            if not initial_missing:
                status = "complete"
            else:
                status = "open"
        else:
            initial_missing = []
            status = "not_applicable"
        chain = {
            "chain_id": root["reference_id"],
            "root_reference_id": root["reference_id"],
            "ticker": root["ticker"],
            "action_type": root["action_type"],
            "engine_action_type": root.get("engine_action_type"),
            "initial_announcement_date": root["announcement_date"],
            "engine_required_fields": required,
            "initial_missing_required_fields": initial_missing,
            "reference_ids": [root["reference_id"]],
            "latest_reference_id": root["reference_id"],
            "latest_announcement_date": root["announcement_date"],
            "latest_missing_required_fields": initial_missing,
            "status": status,
            "updates": [],
        }
        previous = root
        for update in sorted(updates_by_root.get(root["reference_id"], []),
                             key=lambda row: row["announcement_date"]):
            update_fields = update.get("fields") or {}
            if not update_fields:
                continue
            fields = copy.deepcopy(previous["engine_fields"])
            field_updates = {}
            for name, finding in update_fields.items():
                if name not in required:
                    raise ValueError(f"update field not required: {root['reference_id']} {name}")
                status_value = str(finding.get("status") or "").upper()
                if status_value not in ALLOWED_STATUSES:
                    raise ValueError(f"bad update status: {name} {status_value}")
                item = copy.deepcopy(fields[name])
                item.update({
                    "value": finding.get("value"),
                    "status": status_value,
                    "source_url": (update.get("source") or {}).get("url"),
                    "source_date": update["announcement_date"],
                    "source_basis": "subsequent_official_filing",
                })
                if finding.get("quote"):
                    item["quote"] = finding["quote"]
                fields[name] = item
                field_updates[name] = copy.deepcopy(item)
            missing = missing_required(required, fields)
            update_ref = {
                "reference_id": update["reference_id"],
                "source_reference_id": previous["reference_id"],
                "root_reference_id": root["reference_id"],
                "chain_id": root["reference_id"],
                "sequence": previous["sequence"] + 1,
                "date_role": update.get("date_role", "subsequent_filing"),
                "ticker": root["ticker"],
                "company": root.get("company"),
                "cik": root.get("cik"),
                "announcement_date": update["announcement_date"],
                "announcement_date_basis": "subsequent SEC filing date",
                "action_type": root["action_type"],
                "engine_action_type": root.get("engine_action_type"),
                "subtype": root.get("subtype"),
                "market": "US",
                "engine_applicable": root.get("engine_applicable"),
                "engine_required_fields": required,
                "engine_fields": fields,
                "same_day_fields": field_updates,
                "cumulative_fields": fields,
                "field_updates": field_updates,
                "archive_fields": {},
                "missing_required_fields": missing,
                "evidence": [
                    {"field": name, **{k: v for k, v in finding.items() if k in ("value", "quote")},
                     "source_url": (update.get("source") or {}).get("url")}
                    for name, finding in update_fields.items()
                ],
                "source": update.get("source"),
                "source_policy": "SEC official filing only; incremental chain update",
                "v1_groundtruth_status": None,
            }
            refs_by_id[update_ref["reference_id"]] = update_ref
            updates_out.append(update_ref)
            chain["reference_ids"].append(update_ref["reference_id"])
            chain["updates"].append({
                "reference_id": update_ref["reference_id"],
                "announcement_date": update_ref["announcement_date"],
                "field_updates": list(field_updates),
                "source_url": (update.get("source") or {}).get("url"),
            })
            chain["latest_reference_id"] = update_ref["reference_id"]
            chain["latest_announcement_date"] = update_ref["announcement_date"]
            chain["latest_missing_required_fields"] = missing
            chain["status"] = "complete" if not missing else "open"
            previous = update_ref
        chains.append(chain)

    queue = {
        "schema_version": "ca-engine-chain-queue-1",
        "generated_at": datetime.now(ZoneInfo("Asia/Shanghai")).isoformat(),
        "update_policy": "Add a new independent reference for each later official filing "
                         "that supplies new required fields; retain the root reference unchanged.",
        "open_chains": [
            {
                "chain_id": chain["chain_id"],
                "ticker": chain["ticker"],
                "action_type": chain["action_type"],
                "latest_announcement_date": chain["latest_announcement_date"],
                "missing_required_fields": chain["latest_missing_required_fields"],
                "latest_reference_id": chain["latest_reference_id"],
                "search_status": "needs_later_official_document_search",
                "next_check_after": chain["latest_announcement_date"],
            }
            for chain in chains if chain["status"] == "open"
        ],
        "not_applicable_chains": [
            chain["chain_id"] for chain in chains if chain["status"] == "not_applicable"
        ],
    }
    references = list(roots) + updates_out
    dataset = {
        "schema_version": "ca-engine-groundtruth-2-chains",
        "dataset_status": "frozen_snapshot",
        "scope": "US-only",
        "source_v2": "data/ca-engine-groundtruth-v2.json",
        "source_v2_content_sha256": v2.get("content_sha256"),
        "updates_source": "data/ca-engine-groundtruth-v2-chain-updates.json",
        "updates_source_sha256": hashlib.sha256(UPDATES_PATH.read_bytes()).hexdigest(),
        "chain_count": len(chains),
        "reference_count": len(references),
        "open_chain_count": len(queue["open_chains"]),
        "complete_chain_count": sum(1 for chain in chains if chain["status"] == "complete"),
        "not_applicable_chain_count": sum(1 for chain in chains if chain["status"] == "not_applicable"),
        "chains": chains,
        "queue": queue,
        "references": references,
        "frozen_at": datetime.now(ZoneInfo("Asia/Shanghai")).isoformat(),
    }
    content_sha = hashlib.sha256(
        json.dumps(references, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    dataset["content_sha256"] = content_sha
    CHAINS_PATH.write_text(json.dumps(dataset, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    QUEUE_PATH.write_text(json.dumps(queue, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    SHA_PATH.write_text(f"{content_sha}  {CHAINS_PATH.name}\n", encoding="utf-8")
    return dataset


if __name__ == "__main__":
    d = build()
    print(json.dumps({
        "chain_count": d["chain_count"],
        "reference_count": d["reference_count"],
        "open_chain_count": d["open_chain_count"],
        "complete_chain_count": d["complete_chain_count"],
        "not_applicable_chain_count": d["not_applicable_chain_count"],
        "content_sha256": d["content_sha256"],
    }, ensure_ascii=False, indent=2))
