#!/usr/bin/env python3
"""Apply source-reviewed temporal corrections and build a bounded GT extension queue.

This is GT maintenance, never a discovery/agent input. Network research decisions
are explicit in the review manifest; missing search results never become absence.
"""
from __future__ import annotations
import argparse
import copy
import csv
import hashlib
import json
from collections import Counter
from pathlib import Path

GT_PATH="data/ca-announcement-groundtruth-v3-review.json"
LIFE_PATH="data/ca-lifecycle-groundtruth-v1.json"
REVIEW_PATH="data/ca-workflow-v3/gt-review-temporal-01.json"
EXCLUDED={"DELISTING","TRADING_SUSPENSION"}
VALUE_STATUSES={"PRESENT","DERIVED"}


def write_json(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(value,ensure_ascii=False,indent=1)+"\n",encoding="utf-8")


def known(item):
    return (item.get("status")=="NOT_APPLICABLE" or
            item.get("status") in VALUE_STATUSES and item.get("value") not in (None,"",[],{}))


def missing(reference,fields=None):
    fields=fields if fields is not None else reference.get("same_day_fields",{})
    return [k for k in reference["engine_required_fields"] if not known(fields.get(k,{}))]


def field(value,status,url,date,*,quote=None,basis="official_document_review",**metadata):
    result=dict(value=value,status=status,source_url=url,source_date=date,source_basis=basis,**metadata)
    if quote: result["evidence"]=[dict(quote=quote,source_url=url,source_date=date)]
    return result


def replace_fields(ref,values):
    ref["same_day_fields"]=copy.deepcopy(values)
    ref["engine_fields"]=copy.deepcopy(values)
    ref["cumulative_fields"]=copy.deepcopy(values)
    ref["missing_required_fields"]=missing(ref)
    ref["payload_semantics"]="independent_document_fields"


def dividend_fields(ref,review,*,later=False):
    url=review["followup_source"] if later else review["first_source"]
    date=review["followup_date"] if later else review["first_date"]
    amount=review["followup_amount"] if later else review["first_amount"]
    qualifier=review.get("followup_amount_qualifier" if later else "first_amount_qualifier","declared")
    return dict(
        amount_per_share=field(amount,"PRESENT",url,date,quote=review["followup_amount_quote"] if later else review["first_amount_quote"],value_qualifier=qualifier),
        currency=field("USD","DERIVED",url,date,basis="us_symbol_currency_v1",derivation_basis="US listed issuer and dollar-denominated common-share dividend; registered currency rule, not an explicit ISO quote."),
        ex_date=field(review["ex_date"],"PRESENT",url,date,quote=review["ex_date_quote"]) if later else field(None,"NOT_DISCLOSED_AT_ANNOUNCEMENT",url,date,review_basis=review["first_absence_basis"],absence_scope="this_announcement_only"),
        issuer_identity=field(dict(ticker=review["ticker"],cik=ref["cik"],name=review["name"]),"PRESENT",url,date,basis="official_issuer_heading"))


def extension_plan(references,reviews,as_of):
    groups={}
    for ref in references:
        root=ref.get("root_reference_id") or ref["reference_id"]
        groups.setdefault(root,[]).append(ref)
    searched={r["reference_id"]:r for r in reviews}
    rows=[]
    for root,nodes in groups.items():
        nodes.sort(key=lambda r:(r["announcement_date"],r["reference_id"]))
        initial=next((r for r in nodes if r["reference_id"]==root),nodes[0])
        if initial["action_type"] in EXCLUDED:
            state="OPERATIONAL_EXCLUDED";gap=[];stop=None;additions=[]
        else:
            gap=missing(initial);stop=None;additions=[]
            if not gap:
                state="NO_EXTENSION_REQUIRED";stop=initial["announcement_date"]
            else:
                aggregate=copy.deepcopy(initial["same_day_fields"])
                all_reviewed=initial.get("review_status")=="source_reviewed"
                for node in nodes:
                    if node is initial:continue
                    if node["announcement_date"]>as_of:continue
                    # Unreviewed inherited update nodes are leads, not certified
                    # lifecycle facts; never close a chain using them.
                    all_reviewed=all_reviewed and node.get("review_status")=="source_reviewed"
                    if not all_reviewed:continue
                    for key,item in node.get("same_day_fields",{}).items():
                        if known(item):aggregate[key]=copy.deepcopy(item)
                    additions.append(node["reference_id"])
                    if not missing(initial,aggregate):
                        stop=node["announcement_date"];break
                state="STOP_COMPLETE_REVIEWED_SOURCES" if stop else "OPEN_FOLLOWUP"
        review=searched.get(root)
        rows.append(dict(root_reference_id=root,economic_event_id=initial["economic_event_id"],ticker=initial["ticker"],
                         action_type=initial["action_type"],start=initial["announcement_date"],search_as_of=as_of,
                         initial_missing_required=gap,state=state,stop_date=stop,
                         initial_gt_review_status=initial.get("review_status"),
                         completion_certification="reviewed_source_set_only" if state=="STOP_COMPLETE_REVIEWED_SOURCES" else
                         "inherited_field_presence_not_full_review" if state=="NO_EXTENSION_REQUIRED" and initial.get("review_status")!="source_reviewed" else None,
                         retained_followup_reference_ids=additions,
                         preexisting_followup_reference_ids=[r["reference_id"] for r in nodes if r is not initial],
                         next_action="none" if state in {"NO_EXTENSION_REQUIRED","STOP_COMPLETE_REVIEWED_SOURCES","OPERATIONAL_EXCLUDED"} else
                         "review_field_applicability_before_more_search" if initial["action_type"]=="BUYBACK_OR_TENDER" else "find_next_official_required_field_disclosure",
                         search_status="targeted_search_no_dated_completion_verified" if review else
                         "completed_reviewed_source_chain" if state=="STOP_COMPLETE_REVIEWED_SOURCES" else
                         "not_required" if state!="OPEN_FOLLOWUP" else "not_yet_searched_this_revision",
                         search_review=review))
    return dict(schema_version="ca-gt-extension-plan-v1",policy=dict(only_incomplete_initial_nodes=True,never_add_earlier_nodes=True,
                stop_at_first_complete_reviewed_node=True,completion_not_claimed_exhaustive=True,official_only=True),
                counts=dict(Counter(r["state"] for r in rows)),root_events=len(rows),rows=rows)


def revise(root:Path,out:Path):
    raw=(root/GT_PATH).read_bytes();gt=json.loads(raw)
    review=json.loads((root/REVIEW_PATH).read_text(encoding="utf-8"))
    revision=review["revision_id"]
    if revision in gt.get("applied_revisions",[]):raise ValueError("Revision already applied; do not overwrite subsequent manual review")
    original=copy.deepcopy(gt);refs=gt["references"];by_id={r["reference_id"]:r for r in refs}
    life=json.loads((root/LIFE_PATH).read_text(encoding="utf-8"))
    for decision in review["split_reviews"]:
        base=by_id[decision["reference_id"]];replace_fields(base,dividend_fields(base,decision))
        base.update(review_status="source_reviewed",review_reason="Initial official document and later supplement separately reviewed",gt_node_role="INITIAL_INCOMPLETE")
        base["gt_review"]=dict(revision=revision,scope="all engine-required fields",method="official_full_document_comparison")
        event_key=base["economic_event_id"]
        update_id=base["reference_id"]+"-update-"+decision["followup_date"].replace("-","")
        later=copy.deepcopy(base)
        later.update(reference_id=update_id,source_reference_id=base["reference_id"],root_reference_id=base["reference_id"],
                     chain_id=base["reference_id"],announcement_date=decision["followup_date"],date_role="subsequent_announcement",
                     announcement_date_basis="Official release date and SEC acceptance date; filing date stored separately",
                     sequence=2,gt_node_role="REQUIRED_COMPLETION",sec_filing_date=decision["sec_filing_date"],
                     sec_accepted_at=decision["sec_accepted_at"],source=dict(url=decision["followup_source"],source_type="SEC",source_tier=1,form="8-K",filing_index=decision["filing_index"]))
        replace_fields(later,dividend_fields(base,decision,later=True))
        # Archive values are explicitly historical and are never a same-day answer.
        later["historical_archive_fields"]=later.pop("archive_fields",{})
        later["archive_fields"]={"record_date":decision["record_date"],"payment_date":decision["payment_date"],"amount_per_share":decision["followup_amount"],"ex_date":decision["ex_date"]}
        later["field_changes_from_previous"]={k:dict(old=base["same_day_fields"][k],new=v) for k,v in later["same_day_fields"].items() if base["same_day_fields"][k]["value"]!=v["value"]}
        refs.append(later);by_id[update_id]=later
        final={k:v["value"] for k,v in later["same_day_fields"].items() if v["status"] in VALUE_STATUSES}
        delta={k:v["value"] for k,v in later["same_day_fields"].items() if base["same_day_fields"][k]["value"]!=v["value"]}
        life["events"].append(dict(event_key=event_key,ticker=base["ticker"],action_type=base["action_type"],review_status="source_reviewed",
            start=base["announcement_date"],end=later["announcement_date"],stop_reason="all_required_obtained_in_reviewed_sources",
            completion_date_certification="earliest_verified_in_reviewed_sources",interval_review=decision["interval_review"],
            business_key=dict(record_date=decision["record_date"],payment_date=decision["payment_date"]),initial_missing_required=missing(base),
            initial_required_fields={k:v["value"] for k,v in base["same_day_fields"].items() if v["status"] in VALUE_STATUSES},
            can_complete_within_window=True,final_required_fields=final,
            followup_disclosures=[dict(published_date=later["announcement_date"],source_url=decision["followup_source"],fields=delta,
                                      field_roles={k:"newly_disclosed" if base["same_day_fields"][k]["value"] is None else "revised_value" for k in delta})],
            announcement_reference_ids=[base["reference_id"],update_id]))
    for decision in review["same_day_source_repairs"]:
        ref=by_id[decision["reference_id"]];url=decision["source_url"];date=decision["date"]
        values=dict(amount_per_share=field(decision["amount"],"PRESENT",url,date,quote=decision["amount_quote"]),
                    currency=field("USD","DERIVED",url,date,basis="us_symbol_currency_v1"),
                    ex_date=field(None,decision["ex_status"],url,date,review_basis=decision["basis"],absence_scope="this_announcement_only"),
                    issuer_identity=field(dict(ticker=ref["ticker"],cik=ref["cik"],name=decision["name"]),"PRESENT",url,date,basis="official_issuer_heading"))
        replace_fields(ref,values)
        ref.update(source=dict(url=url,source_type="SEC" if "sec.gov" in url else "ISSUER_OFFICIAL",source_tier=1 if "sec.gov" in url else 3),
                   review_status=decision["review_status"],review_reason=decision["basis"],gt_node_role="INITIAL_INCOMPLETE",
                   temporal_correction="replace_late_support_with_same_day_official_source")
        if decision.get("sec_accepted_at"):ref["sec_accepted_at"]=decision["sec_accepted_at"]
    for decision in review["role_corrections"]:
        ref=by_id[decision["reference_id"]];values=copy.deepcopy(ref["same_day_fields"])
        values[decision["field"]]=field(decision["new_value"],decision["new_status"],decision["source_url"],decision["source_date"],review_basis=decision["basis"],absence_scope="this_announcement_only")
        replace_fields(ref,values);ref.update(review_status=decision["review_status"],review_reason=decision["basis"],gt_node_role="INITIAL_INCOMPLETE")
        ref["undated_followup_leads"]=[dict(source_url=decision["candidate_url"],field=decision["field"],value=decision["candidate_value"],publication_date=None,status="DATE_REQUIRES_REVIEW_NOT_SCORABLE")]
    # Distinguish unprovided values from terms already disclosed in another
    # form. These are field-level reviews, not approval of the entire record.
    byline=by_id["CA-merger-03"];url=byline["source"]["url"]
    values=copy.deepcopy(byline["same_day_fields"])
    for key in ("cash_term","cash_ccy"):
        values[key]=field(None,"NOT_APPLICABLE",url,byline["announcement_date"],
                         quote="2.1794 shares of its common stock for each outstanding share",
                         review_basis="Common-stock consideration is stock-only. The separate cash redemption is for preferred shares, not cash consideration for these common shares.",
                         reviewed_document_date="2024-09-30",security_scope="target_common_stock")
    replace_fields(byline,values);byline.update(review_status="requires_adjudication",review_reason="Common-share cash applicability corrected; remaining fields/date anchor not fully reviewed")
    terms={
        "CA-merger-02":("cash_term",dict(kind="aggregate_upfront_plus_contingent_earnout",upfront_usd="2325000000",unit="transaction_total_not_per_share"),"upfront cash purchase price of approximately $2.325 billion","2024-03-25"),
        "CA-merger-06":("cash_term",dict(kind="formula",multiplier="0.45925",input="TCBX_20_trading_day_VWAP",unit="cash_per_target_common_share"),"an amount of cash equal to 0.45925 multiplied by the volume-weighted average price","2025-10-22"),
        "CA-merger-14":("stock_term",dict(kind="dollar_value_of_stock",usd_per_target_share="2.75",receiving_security="CoStar common stock"),"$2.75 in cash and $2.75 in shares of CoStar Group common stock","2024-04-22")}
    for reference_id,(key,terms_value,quote,document_date) in terms.items():
        ref=by_id[reference_id];values=copy.deepcopy(ref["same_day_fields"])
        values[key]=field(None,"UNRESOLVED",ref["source"]["url"],ref["announcement_date"],quote=quote,
                          disclosed_terms=terms_value,reviewed_document_date=document_date,
                          review_basis="Terms are disclosed; normalize the field contract/unit or resolve formula inputs before scalar scoring. Do not label as announcement not-disclosed.")
        replace_fields(ref,values);ref.update(review_status="requires_adjudication",review_reason="Disclosed formula or transaction-level consideration requires field-contract adjudication")
    by_id["CA-merger-08"].update(review_status="requires_adjudication",review_reason="Reverse merger: legal survivor, accounting acquirer and receiving security require separate role review before adding later nodes")
    # Clear stale evidence references inherited into the already reviewed BGSF
    # supplement. Proof must refer to the document being scored.
    for ref in refs:
        ref.setdefault("payload_semantics","independent_document_fields" if ref.get("date_role")!="subsequent_filing" else "inherited_incremental_subset_requires_review")
        if ref["ticker"]=="BGSF":
            ref["gt_node_role"]="INITIAL_INCOMPLETE" if ref["announcement_date"]=="2025-09-11" else "REQUIRED_COMPLETION"
            if ref["announcement_date"]=="2025-09-16":
                for container in ("engine_fields","same_day_fields","cumulative_fields"):
                    for item in ref[container].values():
                        for evidence in item.get("evidence",[]):evidence["source_url"]=item["source_url"];evidence["source_date"]=item["source_date"]
        ref["missing_required_fields"]=missing(ref) if ref["action_type"] not in EXCLUDED else []
        ref.setdefault("gt_node_role","FOLLOWUP_REQUIRED_PARTIAL" if ref.get("root_reference_id",ref["reference_id"])!=ref["reference_id"] else
                       "OPERATIONAL_EXCLUDED" if ref["action_type"] in EXCLUDED else "INITIAL_INCOMPLETE" if missing(ref) else "INITIAL_COMPLETE")
    # Reject any remaining explicitly future-bound same-day field, rather than
    # silently treating a known later value as an announcement-date answer.
    for ref in refs:
        for container in ("same_day_fields","engine_fields","cumulative_fields"):
            for key,item in list(ref.get(container,{}).items()):
                if item.get("source_date") and item["source_date"]>ref["announcement_date"]:
                    ref.setdefault("deferred_field_candidates",{})[key]=copy.deepcopy(item)
                    ref[container][key]=field(None,"UNRESOLVED",None,ref["announcement_date"],review_basis="Future-dated inherited evidence quarantined; original document absence not established")
                    ref["review_status"]="requires_adjudication"
        ref["missing_required_fields"]=missing(ref) if ref["action_type"] not in EXCLUDED else []
    counts=Counter(r["review_status"] for r in refs)
    gt.update(reference_count=len(refs),source_reviewed_count=counts["source_reviewed"],operational_excluded=counts["operational_excluded"],
              pending_gt_review=len(refs)-counts["source_reviewed"]-counts["operational_excluded"],revision=revision,
              applied_revisions=[*gt.get("applied_revisions",[]),revision],extension_policy=review["policy"])
    plan=extension_plan(refs,review["followup_search_reviews"],review["search_as_of"])
    leads_path=root/"data/ca-workflow-v3/gt-followup-search-leads-01.json"
    leads=json.loads(leads_path.read_text(encoding="utf-8")) if leads_path.exists() else {"batches":[]}
    for row in plan["rows"]:
        batches=[batch for batch in leads["batches"] if any(q["reference_id"]==row["root_reference_id"] for q in batch["queries"])]
        if batches:
            row["search_lead_batches"]=[dict(queries=[q["q"] for q in batch["queries"] if q["reference_id"]==row["root_reference_id"]],candidate_sources=batch["candidate_sources"],review_state=batch["review_state"]) for batch in batches]
            if row["state"]=="OPEN_FOLLOWUP":row["search_status"]="targeted_index_search_completed_candidates_require_review"
        if row["action_type"]=="DEMERGER_OR_SPIN_OFF" and row["state"]=="OPEN_FOLLOWUP":row["next_action"]="review_child_issuance_definition_and_dated_field_sources"
        if row["action_type"]=="RETURN_OF_CAPITAL" and row["state"]=="OPEN_FOLLOWUP":row["next_action"]="link_tax_classification_to_original_distribution_and_share_class"
    for ref in refs:
        root_id=ref.get("root_reference_id") or ref["reference_id"]
        selection=next(row for row in plan["rows"] if row["root_reference_id"]==root_id)
        ref["extension_selection"]="original_task_anchor" if ref["reference_id"]==root_id else "selected_required_completion" if ref["reference_id"] in selection["retained_followup_reference_ids"] else "preexisting_node_not_selected_for_new_extension"
    before={r["reference_id"]:r for r in original["references"]};changes=[]
    for ref in refs:
        prior=before.get(ref["reference_id"])
        if prior is None:changes.append(dict(reference_id=ref["reference_id"],change="add_completion_announcement",date=ref["announcement_date"],economic_event_id=ref["economic_event_id"]))
        else:
            for key,item in ref["same_day_fields"].items():
                old=prior.get("same_day_fields",{}).get(key)
                if old!=item:changes.append(dict(reference_id=ref["reference_id"],change="field_correction",field=key,old=old,new=item))
    report=dict(revision_id=revision,input_sha256=hashlib.sha256(raw).hexdigest(),review_manifest=REVIEW_PATH,
                original_gt_sha256=gt["source_gt_sha256"],reference_count=len(refs),source_reviewed=gt["source_reviewed_count"],
                pending_review=gt["pending_gt_review"],excluded=gt["operational_excluded"],extension_counts=plan["counts"],
                lifecycle_events=len(life["events"]),changes=changes,
                statement="GT corrections only. No agent accuracy improvement claimed; targeted search does not prove no later disclosure exists.")
    assert hashlib.sha256((root/gt["source_gt"]).read_bytes()).hexdigest()==gt["source_gt_sha256"]
    write_json(out/"data/ca-workflow-v3/gt-revisions/before-temporal-followup-01.json",original)
    write_json(out/GT_PATH,gt);write_json(out/LIFE_PATH,life)
    write_json(out/"data/ca-gt-followup-extension-plan.json",plan)
    write_json(out/"data/ca-announcement-gt-v3-review-queue.json",[dict(reference_id=r["reference_id"],ticker=r["ticker"],announcement_date=r["announcement_date"],review_status=r["review_status"],reason=r.get("review_reason","Inherited GT requires field-level official-source/as-of review")) for r in refs if r["review_status"] not in {"source_reviewed","operational_excluded"}])
    write_json(out/"reports/ca-gt-temporal-review/revision-01.json",report)
    csv_path=out/"reports/ca-gt-temporal-review/followup-queue.csv"
    with csv_path.open("w",encoding="utf-8-sig",newline="") as stream:
        writer=csv.writer(stream);writer.writerow(["root_reference_id","ticker","start","state","missing_required","stop_date","search_status","next_action"])
        for row in plan["rows"]:writer.writerow([row["root_reference_id"],row["ticker"],row["start"],row["state"],";".join(row["initial_missing_required"]),row["stop_date"],row["search_status"],row["next_action"]])
    return {k:report[k] for k in ("reference_count","source_reviewed","pending_review","excluded","extension_counts","lifecycle_events")}


if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,default=Path(__file__).resolve().parents[1]);p.add_argument("--out",type=Path)
    args=p.parse_args();print(json.dumps(revise(args.root,args.out or args.root)))
