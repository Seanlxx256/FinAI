#!/usr/bin/env python3
"""Publish an explicit GT candidate; never mutate frozen GT or agent predictions."""
from __future__ import annotations

import argparse
import copy
import csv
import hashlib
import json
from collections import Counter
from pathlib import Path
from urllib.parse import urlparse

BASE = "data/ca-announcement-groundtruth-v3-review.json"
VERSION = "ca-announcement-gt-v3.1-followup-02"
OUTPUT = "data/ca-announcement-groundtruth-v3.1-followup-02.json"
OFFICIAL_HOSTS = {"www.sec.gov", "infomemo.theocc.com", "www.miaxglobal.com",
                  "invest.lqrhouse.com", "ir.mtronpti.com", "www.honeywell.com",
                  "investors.fedex.com", "investor.gehealthcare.com"}
RESOLVED = {"RESOLVED_APPLICABILITY_AT_ANCHOR", "COMPLETE_AT_ANCHOR_ADDITIONAL_OFFICIAL_SOURCE",
            "COMPLETE_AT_VERIFIED_FOLLOWUP"}
TERMINAL = {"TERMINATED_OFFICIAL_CANCELLATION", "TERMINATED_OFFICIAL_WITHDRAWAL"}


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def digest(path):
    # Canonical CRLF text hash: the published GT was generated on Windows and
    # downstream manifests record these hashes; keep rebuilds deterministic on
    # LF checkouts too.
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")).hexdigest()


def known(item):
    return item.get("status") == "NOT_APPLICABLE" or (
        item.get("status") in {"PRESENT", "DERIVED"} and item.get("value") not in (None, "", [], {}))


def missing(ref):
    return [k for k in ref["engine_required_fields"] if not known(ref["same_day_fields"].get(k, {}))]


def validate_decision(decision, target):
    if decision["date"] != target["date"]:
        raise ValueError("Original task anchor changed")
    date = decision["source_date"]
    if not target["date"] <= date <= "2026-12-18":
        raise ValueError("Source outside forward-only review window")
    url = urlparse(decision["url"])
    if url.scheme != "https" or url.hostname not in OFFICIAL_HOSTS:
        raise ValueError("Unapproved GT evidence host")
    if decision["result"] == "RESOLVED_APPLICABILITY_AT_ANCHOR" and date != target["date"]:
        raise ValueError("Cannot backfill a later applicability observation")
    if not decision.get("evidence_quote") or not decision.get("basis"):
        raise ValueError("Evidence and decision basis required")


def observation(item, decision, key):
    result = copy.deepcopy(item)
    quote = decision.get("amount_quote") if key == "amount_per_share" else decision.get("ratio_quote") if key == "split_ratio" else None
    quote = decision.get("field_quotes", {}).get(key, quote)
    result.update(source_url=decision["url"], source_date=decision["source_date"],
                  source_basis="official_gt_gap_review_02",
                  evidence=[dict(quote=quote or decision["evidence_quote"], source_url=decision["url"],
                                 source_date=decision["source_date"])],
                  review_basis=decision["basis"])
    if key in {"issuer_identity", "parent_identity"}:
        # A document's ticker is an identifier; do not invent a new CIK proof.
        result["identity_scope"] = "document_ticker_only"
    return result


def replace_fields(ref, fields):
    for name in ("same_day_fields", "engine_fields", "cumulative_fields"):
        ref[name] = copy.deepcopy(fields)
    ref["missing_required_fields"] = missing(ref)
    ref["payload_semantics"] = "independent_document_fields"


def add_node(root, decision, references):
    node = {k: copy.deepcopy(root[k]) for k in ("ticker", "company", "cik", "action_type",
            "engine_action_type", "subtype", "market", "engine_applicable", "engine_required_fields",
            "economic_event_id") if k in root}
    key = root["reference_id"]
    node.update(reference_id=key + "-review02-" + decision["source_date"].replace("-", ""),
                source_reference_id=key, root_reference_id=key, chain_id=key,
                announcement_date=decision["source_date"],
                announcement_date_basis="SEC filing index" if decision.get("filing_index") else "dated official publication",
                date_role="subsequent_official_disclosure", source=dict(url=decision["url"],
                source_type=decision.get("source_type", "SEC"), filing_index=decision.get("filing_index")),
                archive_fields={}, field_updates={},
                review_status="gap_fields_reviewed", gt_node_role="FOLLOWUP_REQUIRED_PARTIAL",
                extension_selection="forward_official_gap_review_02", revision_id="gt74-followup-02")
    fields = {k: dict(value=None, status="UNRESOLVED", review_basis="Not adjudicated in this document; not an absence claim")
              for k in root["engine_required_fields"]}
    patch = decision.get("document_fields", decision.get("patch_fields", {}))
    for name, item in patch.items():
        fields[name] = observation(item, decision, name)
    replace_fields(node, fields)
    node["field_updates"] = {k: copy.deepcopy(fields[k]) for k in patch}
    node["auxiliary_observations"] = copy.deepcopy(decision.get("observations", {}))
    if not missing(node):
        node["review_status"] = "source_reviewed"
        node["gt_node_role"] = "FOLLOWUP_REQUIRED_COMPLETE"
    if decision["result"] in TERMINAL:
        node["gt_node_role"] = "FOLLOWUP_TERMINATED_NOT_COMPLETE"
        node["terminal_outcome"] = decision["result"]
    references.append(node)
    return node


NOTES = {
    "HBIA": "An undated OTC ex-date lead cannot establish the first available disclosure date; charter amendment date is not trading ex-date.",
    "MFON": "Initial filing proposes a going-private reverse split; no verified dated official trading ex-date admitted.",
    "SITC": "Existing follow-up ratio is a lead; child_issuance and currency definitions require adjudication. Reuse existing nodes rather than duplicate them.",
    "ILMN": "Distribution quantity and child currency require class-specific proof; par value currency alone does not prove trading currency.",
    "LBTYA": "Sunrise US ADS and SIX ordinary shares have different tickers and markets. Do not mix SNRE/SUNN, share classes or their dates.",
    "DD": "Original three-way separation plan changed; link the actual Qnity event before filling a generic child record.",
    "SSY": "A later due-bill end date is not an explicit ex-date. Do not convert using an unapproved rule.",
    "INDV": "Conditional proposed dividend requires same-transaction identity and a dated subsequent ex-date disclosure.",
    "TCPC": "Current issuer dividend history is a lead; historical publication timing has not been established.",
    "IR": "Initial terms disclose aggregate acquisition consideration, not a per-target-share cash term. Field contract needs adjudication.",
    "WAFD": "Legal survivor and accounting acquirer roles differ in this reverse merger; ownership percentages are not exchange ratios.",
    "VATE": "Existing March 6, 2024 launch node contains subscription price; underlying ex-rights date remains unverified.",
    "SEG": "Rights trading start date is not the parent common-share ex-rights date.",
    "EOSE": "Subscription unit includes a common share and warrant fraction. Rights listing commencement is not underlying ex-rights date.",
    "BAC": "Dated issuer release shell and undated dividend history do not prove historical ex-date availability.",
    "WDC": "Dated initial earnings release omits an explicit ex-date; current history cannot prove first publication date.",
    "YUMC": "US common shares and Hong Kong register have different ex-dates; do not substitute the Hong Kong notice date/value.",
}


def build(repo, manifest_path, output_root):
    baseline_path = repo / BASE
    frozen_hash = digest(baseline_path)
    baseline = read(baseline_path)
    gt = copy.deepcopy(baseline)
    targets = read(repo / "data/ca-gt74/targets.json")["targets"]
    if len(targets) != 74 or len({t["reference_id"] for t in targets}) != 74:
        raise ValueError("Exactly the original 74 roots must be reviewed")
    target_by_id = {t["reference_id"]: t for t in targets}
    manifest = read(manifest_path)
    decisions = manifest["decisions"]
    evidence_notes = read(repo / "data/ca-gt74/evidence-notes.json")
    for d in decisions:
        d.update(evidence_notes.get(d["reference_id"], {}))
    if len({d["reference_id"] for d in decisions}) != len(decisions):
        raise ValueError("Duplicate root decision")
    refs = gt["references"]
    by_id = {r["reference_id"]: r for r in refs}
    rows = []
    done = set()
    for d in decisions:
        rid = d["reference_id"]
        validate_decision(d, target_by_id[rid])
        root = by_id[rid]
        row = dict(root_reference_id=rid, ticker=root["ticker"], start=root["announcement_date"],
                   result=d["result"], evidence_url=d["url"], evidence_published_date=d["source_date"],
                   original_missing=target_by_id[rid]["missing"], reviewed_fields=list(d.get("patch_fields", {})),
                   basis=d["basis"], next_action=d.get("next_action", "none for the reviewed original gap"),
                   stop_date=d.get("followup_stop"), agent_rerun_status="NOT_RUN_ON_THIS_GT_VERSION")
        # Changes are restricted to explicit field observations. Partial review never upgrades inherited fields.
        fields = d.get("patch_fields", {})
        if fields and d["source_date"] == root["announcement_date"]:
            patched = copy.deepcopy(root["same_day_fields"])
            for key, item in fields.items():
                patched[key] = observation(item, d, key)
            replace_fields(root, patched)
            root["gap_review"] = dict(revision_id="gt74-followup-02", fields=list(fields), source_url=d["url"])
            row["updated_reference_id"] = rid
        elif fields or d.get("observations") or d["result"] in TERMINAL:
            if d.get("update_reference_id"):
                node = by_id[d["update_reference_id"]]
                patched = copy.deepcopy(node["same_day_fields"])
                for key, item in fields.items():
                    patched[key] = observation(item, d, key)
                replace_fields(node, patched)
                node["gap_review"] = dict(revision_id="gt74-followup-02", fields=list(fields))
            else:
                node = add_node(root, d, refs)
            row["updated_reference_id"] = node["reference_id"]
        row["gap_outcome"] = "RESOLVED_ORIGINAL_GAPS" if d["result"] in RESOLVED else "TERMINATED_WITHOUT_COMPLETION" if d["result"] in TERMINAL else "OPEN_REVIEW"
        row["certification"] = "Reviewed original gaps only; inherited fields retain their original review status. Not an agent score."
        rows.append(row)
        done.add(rid)
    for t in targets:
        if t["reference_id"] in done:
            continue
        rows.append(dict(root_reference_id=t["reference_id"], ticker=t["ticker"], start=t["date"],
                         result="NO_ADMISSIBLE_COMPLETION_YET", gap_outcome="OPEN_REVIEW",
                         original_missing=t["missing"], reviewed_fields=[], evidence_url=None,
                         anchor_source_url=t["url"], evidence_published_date=None, stop_date=None,
                         basis=NOTES.get(t["ticker"], "Official-only searches have not yielded an admitted, dated, same-event completion. Search results do not prove non-disclosure."),
                         next_action="Continue dated official-source / same-event review; preserve original field state.",
                         research_log="data/ca-workflow-v3/gt-followup-search-leads-01.json",
                         agent_rerun_status="NOT_RUN_ON_THIS_GT_VERSION"))
    rows.sort(key=lambda r: (r["root_reference_id"]))
    # Assert no future observation was copied into an initial node or another root.
    for r in refs:
        if r.get("revision_id") != "gt74-followup-02" and not r.get("gap_review"):
            continue
        for item in r["same_day_fields"].values():
            if item.get("source_basis") == "official_gt_gap_review_02" and item["source_date"] > r["announcement_date"]:
                raise ValueError("Temporal leakage")
    for root in {r.get("root_reference_id", r["reference_id"]) for r in refs}:
        chain = sorted([r for r in refs if r.get("root_reference_id", r["reference_id"]) == root],
                       key=lambda r: (r["announcement_date"], r["reference_id"]))
        for i, node in enumerate(chain, 1):
            # Preserve unrelated baseline bytes at the object level.
            if node.get("revision_id") == "gt74-followup-02":
                node["sequence"] = i
    gt.update(schema_version=VERSION, dataset_status="versioned_review_candidate",
              parent_gt=BASE, parent_gt_sha256=frozen_hash, reference_count=len(refs),
              source_reviewed_count=sum(r.get("review_status") == "source_reviewed" for r in refs),
              revision_manifest="data/ca-gt74/decisions-followup-02.json",
              score_note="GT maintenance only; no new agent accuracy claim; unresolved inherited fields are not certified.")
    gt["pending_gt_review"] = sum(r.get("review_status") != "source_reviewed" and
                                  r["action_type"] not in {"TRADING_SUSPENSION", "DELISTING"} for r in refs)
    counts = dict(Counter(r["gap_outcome"] for r in rows))
    report = dict(schema_version="ca-gt74-review-report-v1", gt_version=VERSION, search_as_of=manifest["search_as_of"],
                  target_roots=74, counts=counts, decision_counts=dict(Counter(r["result"] for r in rows)),
                  parent_sha256=frozen_hash, reference_count=len(refs),
                  added_announcement_nodes=len(refs)-len(baseline["references"]),
                  agent_accuracy=None, agent_rerun_status="NOT_RUN_ON_THIS_GT_VERSION",
                  estimated_value_framework="DEFERRED", rows=rows)
    if digest(baseline_path) != frozen_hash:
        raise ValueError("Frozen baseline changed")
    write(output_root / OUTPUT, gt)
    write(output_root / "reports/ca-gt74/review-02.json", report)
    # This lifecycle candidate describes expected deltas, not replay results or a fully certified initial chain.
    lifecycle_parent = repo / "data/ca-lifecycle-groundtruth-v1.json"
    lifecycle = dict(schema_version="ca-lifecycle-gt-v1.1-followup-02", dataset_status="gap_review_candidate",
                     parent_gt="data/ca-lifecycle-groundtruth-v1.json", parent_gt_sha256=digest(lifecycle_parent),
                     events=copy.deepcopy(read(lifecycle_parent)["events"]))
    for d in decisions:
        if d["source_date"] <= d["date"]:
            continue
        root = by_id[d["reference_id"]]
        lifecycle["events"].append(dict(event_key=root["economic_event_id"], ticker=root["ticker"],
            action_type=root["action_type"], start=d["date"], end=d.get("followup_stop") or "2026-12-18",
            review_status="gap_fields_reviewed", initial_missing_required=target_by_id[d["reference_id"]]["missing"],
            required_gap_completion_in_reviewed_sources=d["result"] == "COMPLETE_AT_VERIFIED_FOLLOWUP",
            can_complete_within_window=True if d["result"] == "COMPLETE_AT_VERIFIED_FOLLOWUP" else None,
            terminal_outcome=d["result"] if d["result"] in TERMINAL else None,
            followup_disclosures=[dict(published_date=d["source_date"], source_url=d["url"],
                                       fields=d.get("patch_fields", {}), observations=d.get("observations", {}))],
            completion_date_certification="earliest_verified_in_reviewed_sources_only",
            review_note="Original gap reviewed; other initial fields retain inherited review status. Not eligible for full lifecycle scoring until initial chain reviewed."))
    write(output_root / "data/ca-lifecycle-groundtruth-v1.1-followup-02.json", lifecycle)
    csv_path = output_root / "reports/ca-gt74/review-02.csv"
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    with csv_path.open("w", encoding="utf-8-sig", newline="") as fh:
        columns = ["root_reference_id", "ticker", "start", "result", "gap_outcome", "original_missing",
                   "reviewed_fields", "evidence_published_date", "evidence_url", "stop_date", "basis", "next_action"]
        writer = csv.DictWriter(fh, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({k: "; ".join(row[k]) if isinstance(row.get(k), list) else row.get(k) for k in columns})
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--out-root", type=Path)
    args = parser.parse_args()
    out = args.out_root or args.repo
    report = build(args.repo, args.repo / "data/ca-gt74/decisions-followup-02.json", out)
    print(json.dumps({k: report[k] for k in ("counts", "reference_count", "added_announcement_nodes")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
