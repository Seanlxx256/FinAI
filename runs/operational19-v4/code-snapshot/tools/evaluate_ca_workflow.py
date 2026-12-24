#!/usr/bin/env python3
"""Evaluator reads GT separately; it never passes GT terms or URLs to runtime."""
from pathlib import Path
import argparse
import hashlib
import json
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from d2d.ca_workflow_evaluation import evaluate_announcements,evaluate_followup
from tools.freeze_ca_gt import resolve_inputs
from d2d.ca_validation_v4 import evaluate_search,evaluate_tracking


def main():
    p=argparse.ArgumentParser();p.add_argument("--announcement-results",type=Path,nargs="+",required=True)
    p.add_argument("--daily-result",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    p.add_argument("--announcement-gt",type=Path);p.add_argument("--lifecycle-gt",type=Path)
    p.add_argument("--evaluation-unit",choices=("announcement","event_day"),default="announcement")
    p.add_argument("--split-manifest",type=Path);p.add_argument("--split",choices=("full","development","regression","holdout"),default="full")
    args=p.parse_args()
    announcement_path,lifecycle_path,freeze_id=resolve_inputs(ROOT,args.announcement_gt,args.lifecycle_gt)
    gt=json.loads(announcement_path.read_text(encoding="utf-8"))
    lifecycle=json.loads(lifecycle_path.read_text(encoding="utf-8"))
    references=gt["references"];cases=lifecycle["events"]
    if args.split_manifest:
        split=json.loads(args.split_manifest.read_text(encoding="utf-8"))
        if split["freeze_id"]!=freeze_id:raise ValueError("Split belongs to another frozen GT")
        ids=set(split["splits"][args.split]["event_ids"])
        references=[r for r in references if r["economic_event_id"] in ids]
        cases=[c for c in cases if c["event_key"] in ids]
    nodes=[];model_enabled=False
    for file in args.announcement_results:
        run=json.loads(file.read_text(encoding="utf-8"));nodes.extend(run["sweeps"])
        model_enabled=model_enabled or run.get("model_enabled",False)
    daily=json.loads(args.daily_result.read_text(encoding="utf-8"))
    result=dict(schema_version="ca-two-part-validation-v1",gt_version=gt["schema_version"],
                run_mode=daily["run_mode"],model_enabled=model_enabled or daily.get("model_enabled",False),announcement=evaluate_search(references,nodes,frozen_accepted=bool(freeze_id),unit=args.evaluation_unit),
                followup=evaluate_tracking(cases,daily['sweeps'],frozen_accepted=bool(freeze_id)),
                daily_checks=[{k:s[k] for k in ("cutoff","coverage_state","disclosure_result","new_announcements","event_updates","pending_candidates")} for s in daily["sweeps"]],
                scope_note="Frozen-baseline validation; unresolved GT, unexecuted tasks and missing historical snapshots remain explicit. Document replay is not live discovery.")
    result["input_sha256"]={str(path.relative_to(ROOT) if path.is_relative_to(ROOT) else path).replace("\\","/"):hashlib.sha256(path.read_bytes()).hexdigest()
                            for path in [*args.announcement_results,args.daily_result,announcement_path,lifecycle_path]}
    result["gt_freeze_id"]=freeze_id
    result["split"]=args.split
    if args.split_manifest:result["input_sha256"][str(args.split_manifest)]=hashlib.sha256(args.split_manifest.read_bytes()).hexdigest()
    args.out.parent.mkdir(parents=True,exist_ok=True);args.out.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(dict(announcement=result["announcement"]["score"],followup=result["followup"]["followup_detection_rate"])))


if __name__=="__main__":main()
