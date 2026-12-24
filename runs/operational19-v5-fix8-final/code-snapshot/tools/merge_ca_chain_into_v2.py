#!/usr/bin/env python3
"""Merge event-chain date nodes into the engine v2 dataset as v2.1.

v1/v2 contain a known duplicate reference-id series for the second ten
STOCK_SPLIT_REVERSE references.  v1 stays frozen; v2.1 repairs that namespace
while preserving event_id, source and field data.
"""
from __future__ import annotations

import copy
import hashlib
import json
import re
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
V2_PATH = ROOT / "data" / "ca-engine-groundtruth-v2.json"
CHAINS_PATH = ROOT / "data" / "ca-engine-groundtruth-v2-chains.json"
OUT_PATH = ROOT / "data" / "ca-engine-groundtruth-v2.1.json"
SHA_PATH = ROOT / "data" / "ca-engine-groundtruth-v2.1.sha256"


def _unique_id(old: str, used: set[str]) -> str:
    if old not in used:
        used.add(old)
        return old
    match = re.match(r"^(.*-)(\d+)$", old)
    if match:
        base, number = match.group(1), int(match.group(2))
        candidate_number = number + 10
        while f"{base}{candidate_number:02d}" in used:
            candidate_number += 1
        candidate = f"{base}{candidate_number:02d}"
    else:
        index = 2
        while f"{old}-{index}" in used:
            index += 1
        candidate = f"{old}-{index}"
    used.add(candidate)
    return candidate


def build():
    v2 = json.loads(V2_PATH.read_text(encoding="utf-8"))
    chains = json.loads(CHAINS_PATH.read_text(encoding="utf-8"))
    root_count = len(v2["references"])
    refs = copy.deepcopy(chains["references"])
    chain_refs = refs[:root_count]
    if len(chain_refs) != root_count:
        raise ValueError("chain dataset root count mismatch")
    if [r.get("event_id") for r in v2["references"]] != [r.get("event_id") for r in chain_refs]:
        raise ValueError("chain roots are not aligned with v2 roots by event_id")

    used: set[str] = set()
    id_by_event: dict[str, str] = {}
    old_to_new: dict[str, list[str]] = {}
    for ref in v2["references"]:
        old = ref["reference_id"]
        new = _unique_id(old, used)
        event_id = ref.get("event_id")
        if event_id:
            id_by_event[event_id] = new
        old_to_new.setdefault(old, []).append(new)
        ref["reference_id"] = new
        if ref.get("source_reference_id") == old:
            ref["source_reference_id"] = new

    # The first root_count chain references are the roots; use their event_id to
    # resolve the duplicate-id cases without relying on identifier equality.
    for ref, new_ref in zip(chain_refs, v2["references"]):
        old_id = ref["reference_id"]
        new_id = new_ref["reference_id"]
        ref["reference_id"] = new_id
        if ref.get("source_reference_id") in (old_id, new_id):
            ref["source_reference_id"] = new_id
        ref["chain_id"] = new_id
        ref["root_reference_id"] = new_id

    # Remap later references' root links if a root id was repaired.
    old_to_new_single = {old: values[0] for old, values in old_to_new.items()
                         if len(values) == 1}
    for ref in refs:
        rid = ref.get("root_reference_id")
        if rid in old_to_new_single:
            ref["root_reference_id"] = old_to_new_single[rid]

    # Repair chain metadata by chain order (the chain list follows root order).
    old_chains = chains["chains"]
    if len(old_chains) != root_count:
        raise ValueError("chain count mismatch")
    for i, chain in enumerate(old_chains):
        root_ref = v2["references"][i]
        new_root_id = root_ref["reference_id"]
        old_root_id = chains["references"][i]["reference_id"]
        old_chain_root = chain.get("root_reference_id")
        chain["chain_id"] = new_root_id
        chain["root_reference_id"] = new_root_id
        chain["reference_ids"] = [
            new_root_id if value == old_chain_root else value
            for value in chain.get("reference_ids", [])
        ]
        if chain.get("latest_reference_id") == old_chain_root:
            chain["latest_reference_id"] = new_root_id

    # Preserve the queue, but repair chain ids using the chain's ticker.
    chains_by_ticker = {}
    for chain in old_chains:
        chains_by_ticker.setdefault(chain["ticker"], []).append(chain)
    for item in chains["queue"].get("open_chains", []):
        candidates = chains_by_ticker.get(item["ticker"], [])
        if len(candidates) == 1:
            item["chain_id"] = candidates[0]["chain_id"]
            item["latest_reference_id"] = candidates[0]["latest_reference_id"]
    chains["references"] = refs
    chains["chains"] = old_chains

    for ref in refs:
        if ref.get("reference_id") in id_by_event.values():
            continue
    content_sha = hashlib.sha256(
        json.dumps(refs, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    out = {
        "schema_version": "ca-engine-groundtruth-2.1",
        "dataset_status": "frozen",
        "scope": "US-only",
        "franking": v2.get("franking"),
        "source_v2": "data/ca-engine-groundtruth-v2.json",
        "source_v2_content_sha256": v2.get("content_sha256"),
        "source_chain": "data/ca-engine-groundtruth-v2-chains.json",
        "source_chain_content_sha256": chains.get("content_sha256"),
        "root_reference_count": root_count,
        "reference_count": len(refs),
        "chain_count": chains["chain_count"],
        "open_chain_count": chains["open_chain_count"],
        "complete_chain_count": chains["complete_chain_count"],
        "not_applicable_chain_count": chains["not_applicable_chain_count"],
        "reference_id_repairs": {
            "STOCK_SPLIT_REVERSE": {
                "old_ids": [old for old, values in old_to_new.items() if len(values) > 1],
                "new_ids": [values[1] for values in old_to_new.values() if len(values) > 1],
            }
        },
        "chains": old_chains,
        "queue": chains["queue"],
        "references": refs,
        "frozen_at": datetime.now(ZoneInfo("Asia/Shanghai")).isoformat(),
        "content_sha256": content_sha,
    }
    OUT_PATH.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    SHA_PATH.write_text(f"{content_sha}  {OUT_PATH.name}\n", encoding="utf-8")
    return out


if __name__ == "__main__":
    d = build()
    print(json.dumps({
        "reference_count": d["reference_count"],
        "root_reference_count": d["root_reference_count"],
        "chain_count": d["chain_count"],
        "open_chain_count": d["open_chain_count"],
        "complete_chain_count": d["complete_chain_count"],
        "content_sha256": d["content_sha256"],
    }, ensure_ascii=False, indent=2))
