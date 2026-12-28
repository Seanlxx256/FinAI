"""Separate announcement-node and lifecycle evaluation (GT only in this module)."""
from __future__ import annotations
from .ca_engine_benchmark import evaluate_engine_reference, engine_value_matches
from .ca_completeness import summarize_completeness


def evaluate_announcements(references, results):
    by_pair={(r["ticker"],r["cutoff"][:10]):r for r in results}
    rows=[];pending=[];excluded=[];not_run=[];reviewed=0
    for ref in references:
        if ref.get("action_type") in {"DELISTING","TRADING_SUSPENSION"}:
            excluded.append(ref["reference_id"]);continue
        if ref.get("review_status") != "source_reviewed":
            pending.append(ref["reference_id"]);continue
        reviewed+=1
        if (ref["ticker"],ref["announcement_date"]) not in by_pair:
            not_run.append(ref["reference_id"]);continue
        result=by_pair.get((ref["ticker"],ref["announcement_date"]),{})
        # Never select the candidate with the most GT value hits. Until the
        # multi-event identity matcher is adjudicated, ambiguous candidates fail
        # closed instead of producing an optimistic score.
        candidates=[p for p in result.get("accepted_predictions",[]) if p.get("action_type")==ref.get("action_type")]
        same_action=[r for r in references if r.get("review_status")=="source_reviewed" and
                     (r.get("ticker"),r.get("announcement_date"),r.get("action_type"))==
                     (ref.get("ticker"),ref.get("announcement_date"),ref.get("action_type"))]
        ambiguous=len(candidates)>1 or len(same_action)>1
        row=evaluate_engine_reference(ref,[] if ambiguous else candidates,strict_schema=True)
        row["matching_status"]="AMBIGUOUS_REQUIRES_REVIEW" if ambiguous else "UNIQUE_ACTION_MATCH" if candidates else "NO_MATCH"
        row.update(ticker=ref["ticker"],announcement_date=ref["announcement_date"],
                   run_mode=result.get("run_mode","not_run"),coverage_state=result.get("coverage_state","NOT_RUN"))
        rows.append(row)
    score=summarize_completeness(rows)
    return dict(part="announcement_date",metric_version="announcement-v3-review-aware",
                total_reference_count=len(references),source_reviewed_count=reviewed,reviewed_evaluable=len(rows),pending_gt_review=len(pending),
                source_reviewed_not_run=len(not_run),not_run_reference_ids=not_run,
                operational_excluded=len(excluded),pending_reference_ids=pending,score=score,rows=rows,
                statement="Reviewed subset only; not a full-suite accuracy or live-search claim.")


def evaluate_followup(lifecycle_gt, sweeps, events):
    rows=[];not_run=[]
    for expected in lifecycle_gt:
        if expected.get("review_status")!="source_reviewed":continue
        ticker=expected["ticker"];start=expected["start"];end=expected["end"]
        task_sweeps=[s for s in sweeps if s["ticker"]==ticker and start<=s["cutoff"][:10]<=end]
        if not task_sweeps:
            not_run.append(expected["event_key"]);continue
        matching=[e for e in events if e["ticker"]==ticker and e["action_type"]==expected["action_type"]
                  and all(e["fields"].get(k)==v for k,v in expected["business_key"].items())]
        correct=bool(len(matching)==1 and all(engine_value_matches(k,v,matching[0]["fields"].get(k)) for k,v in expected["final_required_fields"].items()))
        initial=next((s for s in task_sweeps if s["cutoff"][:10]==start),{})
        initially_complete=any(all(engine_value_matches(k,v,p.get("fields",{}).get(k)) for k,v in expected["final_required_fields"].items()) for p in initial.get("accepted_predictions",[]) if p["action_type"]==expected["action_type"])
        disclosures=expected.get("followup_disclosures",[])
        detected=0;recoveries=0;delays=[]
        from datetime import date
        for disclosure in disclosures:
            relevant=[s for s in task_sweeps if s["cutoff"][:10]>=disclosure["published_date"]]
            hits=[s for s in relevant if any(p["action_type"]==expected["action_type"] and all(engine_value_matches(k,v,p.get("fields",{}).get(k)) for k,v in disclosure["fields"].items()) for p in s.get("accepted_predictions",[]))]
            if hits:
                detected+=1;recoveries+=len(disclosure["fields"])
                delays.append((date.fromisoformat(hits[0]["cutoff"][:10])-date.fromisoformat(disclosure["published_date"])).days)
        rows.append(dict(event_key=expected["event_key"],ticker=ticker,initial_complete=initially_complete,
                         final_complete=correct,can_complete_within_window=expected["can_complete_within_window"],
                         duplicate_or_ambiguous_events=max(0,len(matching)-1),followup_expected=len(disclosures),
                         followup_detected=detected,fields_expected=sum(len(x["fields"]) for x in disclosures),
                         fields_recovered=recoveries,detection_delay_days=delays))
    eligible=[r for r in rows if r["can_complete_within_window"] and not r["initial_complete"]]
    return dict(part="daily_followup",metric_version="lifecycle-v1",events=len(rows),
                initial_complete=sum(r["initial_complete"] for r in rows),final_complete=sum(r["final_complete"] for r in rows),
                completion_rate=sum(r["final_complete"] for r in rows)/len(rows) if rows else None,
                eligible_for_completion=len(eligible),eligible_completed=sum(r["final_complete"] for r in eligible),
                eligible_completion_rate=sum(r["final_complete"] for r in eligible)/len(eligible) if eligible else None,
                followup_expected=sum(r["followup_expected"] for r in rows),followup_detected=sum(r["followup_detected"] for r in rows),
                fields_expected=sum(r["fields_expected"] for r in rows),fields_recovered=sum(r["fields_recovered"] for r in rows),
                rows=rows,source_reviewed_not_run=len(not_run),not_run_event_keys=not_run,
                statement="Fixed official-document replay is not independent live discovery validation. Unexecuted reviewed GT is listed separately, never silently scored as passed.")
