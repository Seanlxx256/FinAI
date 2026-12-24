#!/usr/bin/env python3
"""Versioned GT migration; known source-reviewed nodes, explicit inherited review queue."""
from __future__ import annotations
import argparse
import copy
import hashlib
import json
from pathlib import Path


def build(root: Path, *, replace_existing=False):
    if not replace_existing and any((root/name).exists() for name in (
            "data/ca-announcement-groundtruth-v3-review.json", "data/ca-lifecycle-groundtruth-v1.json")):
        raise FileExistsError("Versioned GT already exists; review it in place. Explicit --replace-existing is required to regenerate.")
    source=root/"data/ca-engine-groundtruth-v2.2-sameday.json"
    raw=source.read_bytes();old=json.loads(raw)
    references=copy.deepcopy(old["references"])
    base=next(r for r in references if r["reference_id"]=="CA-special-cash-01")
    first_url="https://www.sec.gov/Archives/edgar/data/1474903/000147490325000122/ex991pressreleasespecialdi.htm"
    later_url="https://www.sec.gov/Archives/edgar/data/1474903/000147490325000134/ex991pressreleasedividendu.htm"
    for reference in references:
        reference["review_status"]="operational_excluded" if reference["action_type"] in {"DELISTING","TRADING_SUSPENSION"} else "inherited_unreviewed"
        reference["economic_event_id"]=reference.get("chain_id") or reference.get("root_reference_id") or reference["reference_id"]
    for key in ("engine_fields","same_day_fields"):
        base[key]["ex_date"]=dict(value=None,status="NOT_DISCLOSED_AT_ANNOUNCEMENT",source_url=first_url,source_date="2025-09-11",
                                review_basis="Full 2025-09-11 release and 8-K do not state an ex-dividend date; original value came from later knowledge.")
        base[key]["currency"].update(status="DERIVED",source_basis="us_symbol_currency_v1")
    base.update(review_status="source_reviewed",economic_event_id="bgsf-special-20250911",
                gt_review=dict(scope="four engine fields in two checked official announcements",review_method="source_comparison",version="announcement-gt-v3"))
    # A second announcement reference, not a duplicate economic dividend.
    later=copy.deepcopy(base)
    later.update(reference_id="CA-special-cash-01-update-20250916",announcement_date="2025-09-16",date_role="subsequent_announcement",
                 root_reference_id=base["reference_id"],sequence=2,source=dict(url=later_url,source_type="SEC",source_tier=1,form="8-K"))
    for key in ("engine_fields","same_day_fields"):
        later[key]["ex_date"]=dict(value="2025-10-01",status="PRESENT",source_url=later_url,source_date="2025-09-16",
                                 evidence=[dict(quote="October 1, 2025 ex-dividend date",source_url=later_url)])
        for field,item in later[key].items():
            item["source_url"]=later_url;item["source_date"]="2025-09-16"
    # Do not carry stale cumulative values or archive dates as same-day answers.
    for reference in (base,later):
        reference["cumulative_fields"]=copy.deepcopy(reference["same_day_fields"])
        reference["missing_required_fields"]=[k for k,v in reference["same_day_fields"].items() if v["status"]=="NOT_DISCLOSED_AT_ANNOUNCEMENT"]
    references.append(later)
    reviewed={"BGSF":"source-reviewed split"}
    risks={"HBIA":"Later 8-K and legal/trading date ambiguity", "BAC":"Recovery uses a later 10-Q; review earlier official disclosure",
           "FF":"Later ex-date evidence; first-date GT requires review", "ABIO":"Later ex-date evidence; first-date GT requires review",
           "LARK":"Cash payable date used as stock-dividend ex-date", "MFON":"Source/GT split ratio disagreement",
           "AROW":"Cash in lieu of stock dividend event semantics", "KLXE":"Rights distribution and exercise ratio semantics"}
    for ref in references:
        if ref.get("ticker") in risks:
            ref["review_status"]="requires_adjudication";ref["review_reason"]=risks[ref["ticker"]]
    result=dict(schema_version="ca-announcement-gt-v3",dataset_status="review_candidate",
                source_gt=str(source.relative_to(root)).replace("\\","/"),source_gt_sha256=hashlib.sha256(raw).hexdigest(),
                reference_count=len(references),source_reviewed_count=2,pending_gt_review=sum(r["review_status"] not in {"source_reviewed","operational_excluded"} for r in references),
                operational_excluded=20,scope="US; independent announcement nodes; review status prevents unverified aggregate claims",references=references,
                changes=[dict(reference_id=base["reference_id"],field="ex_date",old_status="PRESENT",old_value="2025-10-01",new_status="NOT_DISCLOSED_AT_ANNOUNCEMENT",new_value=None,reason="Original cited Sep-11 sources do not state it"),
                         dict(reference_id=later["reference_id"],change="add_later_announcement_node",date="2025-09-16",economic_event_id=base["economic_event_id"])])
    destination=root/"data/ca-announcement-groundtruth-v3-review.json"
    destination.write_text(json.dumps(result,ensure_ascii=False,indent=1)+"\n",encoding="utf-8")
    lifecycle=dict(schema_version="ca-lifecycle-gt-v1",dataset_status="reviewed_example_with_expansion_pending",events=[dict(
        event_key="bgsf-special-20250911",ticker="BGSF",action_type="SPECIAL_CASH_DIVIDEND",review_status="source_reviewed",
        start="2025-09-11",end="2025-09-16",business_key=dict(record_date="2025-09-23",payment_date="2025-09-30"),
        initial_missing_required=["ex_date"],can_complete_within_window=True,
        final_required_fields=dict(amount_per_share="2.00",currency="USD",ex_date="2025-10-01",issuer_identity=dict(ticker="BGSF",cik="0001474903",name="BGSF, Inc.")),
        followup_disclosures=[dict(published_date="2025-09-16",source_url=later_url,fields=dict(ex_date="2025-10-01"))],
        announcement_reference_ids=[base["reference_id"],later["reference_id"]])])
    (root/"data/ca-lifecycle-groundtruth-v1.json").write_text(json.dumps(lifecycle,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    queue=[dict(reference_id=r["reference_id"],ticker=r["ticker"],announcement_date=r["announcement_date"],review_status=r["review_status"],reason=r.get("review_reason","Inherited GT requires field-level official-source/as-of review")) for r in references if r["review_status"] not in {"source_reviewed","operational_excluded"}]
    (root/"data/ca-announcement-gt-v3-review-queue.json").write_text(json.dumps(queue,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    assert hashlib.sha256(source.read_bytes()).hexdigest()==result["source_gt_sha256"]
    return dict(references=len(references),reviewed=2,pending=len(queue),excluded=20)


if __name__=="__main__":
    parser=argparse.ArgumentParser();parser.add_argument("--root",type=Path,default=Path(__file__).resolve().parents[1])
    parser.add_argument("--replace-existing",action="store_true")
    args=parser.parse_args();print(json.dumps(build(args.root,replace_existing=args.replace_existing)))
