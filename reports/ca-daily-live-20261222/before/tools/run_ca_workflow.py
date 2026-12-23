#!/usr/bin/env python3
"""GT-free runtime: independent announcement search or persistent daily tracking."""
from __future__ import annotations
import argparse
import hashlib
from datetime import date,timedelta
import json
from pathlib import Path
import sys
import uuid
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from d2d.ca_official_discovery import ReplayDiscovery
from d2d.ca_workflow import connect,run_sweep,latest_events
from d2d.ca_workflow_extract import extract_documents
from d2d.ca_search_core import SharedSearchCore


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode",choices=("announcement","daily"))
    parser.add_argument("--ticker",required=True)
    parser.add_argument("--date")
    parser.add_argument("--start");parser.add_argument("--end")
    parser.add_argument("--policy",type=Path,required=True)
    source=parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--replay",type=Path);source.add_argument("--live",action="store_true")
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--user-agent",default="")
    parser.add_argument("--max-requests",type=int,default=80)
    parser.add_argument("--model",choices=("off","auto","required"),default="off")
    parser.add_argument("--model-env",type=Path)
    parser.add_argument("--max-model-calls",type=int,default=30)
    parser.add_argument("--max-model-tokens",type=int,default=100000)
    parser.add_argument('--experimental-v4',action='store_true',help='Opt in to experimental post-extraction gates; never the default original ABCD path')
    parser.add_argument('--cache-dir',type=Path)
    parser.add_argument('--max-research-actions',type=int,default=12)
    parser.add_argument('--max-research-plans',type=int,default=5)
    parser.add_argument('--max-research-seconds',type=float,default=90)
    args=parser.parse_args(argv)
    if args.live and args.mode=='daily' and not args.experimental_v4:
        parser.error('Daily v4 is isolated pending regression; use --experimental-v4 explicitly. Original announcement search is unaffected.')
    if args.mode=="announcement":
        if not args.date or args.start or args.end:parser.error("announcement requires only --date")
        start=end=date.fromisoformat(args.date)
    else:
        if not args.start or not args.end or args.date:parser.error("daily requires --start and --end")
        start=date.fromisoformat(args.start);end=date.fromisoformat(args.end)
    if end<start:parser.error("end precedes start")
    policy=json.loads(args.policy.read_text(encoding="utf-8"))
    ticker=args.ticker.upper()
    if ticker not in policy.get('issuers',{}):
        if args.replay:parser.error('Replay ticker requires independently registered identity')
        policy.setdefault('issuers',{})[ticker]={} # Full core resolves identity through SEC, never GT.
    fingerprint=hashlib.sha256()
    for path in [Path(__file__), *sorted((ROOT/"d2d").glob("ca_workflow*.py")),
                 ROOT/"d2d/ca_official_policy.py",ROOT/"d2d/ca_official_discovery.py",
                 *[ROOT/'d2d'/n for n in ('ca_search_core.py','ca_blind_router.py','ca_profiles.py','research_agent.py','research_tools.py','ca_resolution.py')],ROOT/'tools/run_ca_blind_agent.py']:
        fingerprint.update(path.read_bytes())
    if args.replay:
        fingerprint.update(args.replay.read_bytes())
    signature=dict(mode=args.mode,ticker=ticker,start=start.isoformat(),end=end.isoformat(),policy=policy,
                   run_mode="official_document_replay" if args.replay else "live_original_full_chain",
                   implementation_sha256=fingerprint.hexdigest(),model_mode=args.model,
                   max_requests=args.max_requests,max_model_calls=args.max_model_calls,max_model_tokens=args.max_model_tokens,
                   max_research_actions=args.max_research_actions,max_research_plans=args.max_research_plans,max_research_seconds=args.max_research_seconds)
    signature['experimental_v4']=args.experimental_v4
    run_file=args.out/"run.json"
    if run_file.exists():
        saved=json.loads(run_file.read_text(encoding="utf-8"))
        if any(saved.get(k)!=v for k,v in signature.items()):
            parser.error("Output directory belongs to a different configuration or implementation; choose a new directory")
    args.out.mkdir(parents=True,exist_ok=True)
    from tools.run_ca_blind_agent import _build_model_client,_load_usage_summary
    model,configuration=_build_model_client(args,args.out)
    if run_file.exists() and json.loads(run_file.read_text(encoding='utf-8')).get('model_id')!=configuration.get('model_id'):
        parser.error('Model identity changed; choose a new output directory')
    adapter=ReplayDiscovery(args.replay) if args.replay else SharedSearchCore(args.cache_dir or args.out/'source-cache',policy,model=model,max_requests=args.max_requests,max_actions=args.max_research_actions,max_plans=args.max_research_plans,max_seconds=args.max_research_seconds,user_agent=args.user_agent or None)
    if run_file.exists():
        run=json.loads(run_file.read_text(encoding="utf-8"))
    else:
        run=dict(run_id=str(uuid.uuid4()),model_id=configuration.get('model_id'),**signature)
        run_file.write_text(json.dumps(run,ensure_ascii=False,indent=2),encoding="utf-8")
    # Announcement runs never inherit event fields from a prior day.
    db=connect(":memory:" if args.mode=="announcement" else args.out/"ledger.sqlite")
    results=[]
    current=start
    while current<=end:
        cutoff=current.isoformat();window_start=start.isoformat()
        if args.mode=="daily":
            marks=[r[0] for r in db.execute("SELECT cutoff FROM source_watermark WHERE ticker=?",(ticker,))]
            required_count=len(policy['required_sources']) if args.replay else 2
            if len(marks)==required_count:
                window_start=max(start,date.fromisoformat(min(marks))-timedelta(days=1)).isoformat()
        core_result=None
        if args.replay:
            documents,checks=adapter.discover(ticker,window_start,cutoff,policy);runtime_policy=policy
            extractor=lambda **kw:extract_documents(**kw,policy=policy,model=model)
        else:
            core_result=adapter.search(ticker,window_start,cutoff,out_dir=args.out/'checks'/cutoff,track_updates=args.mode=='daily')
            trace_path=args.out/'checks'/cutoff/'core-search.json';trace_path.parent.mkdir(parents=True,exist_ok=True)
            trace_path.write_text(json.dumps({k:v for k,v in core_result.items() if k!='documents'},ensure_ascii=False,indent=2),encoding='utf-8')
            documents=core_result['documents'];checks=core_result['source_checks'];runtime_policy=core_result['policy']
            if args.mode=='announcement' and not args.experimental_v4:
                # Preserve the original search/normalization/repair output for
                # ABCD. New evidence gates are diagnostics, not silent deletions.
                predictions=core_result['original_chain'].get('predictions',[])
                result=dict(ticker=ticker,cutoff=cutoff,accepted_predictions=predictions,raw_predictions=predictions,
                    run_mode='live_original_chain',coverage_state='PARTIAL',disclosure_result='ORIGINAL_SEARCH_COMPLETED',
                    new_announcements=len(predictions),event_updates=0,pending_candidates=0,
                    source_checks=checks,original_case_reports=core_result['original_chain'].get('cases',[]),
                    supplemental_validation=dict(stop_reason=core_result['stop_reason'],field_rejections=core_result['field_rejections'],scoring_effect='NONE'),
                    original_abcd_output_preserved=True)
                results.append(result);current+=timedelta(days=1);continue
            def extractor(**kw):
                current_id=kw['documents'][0]['document_id'];output=[]
                for proposal in core_result['proposals']:
                    ids=[r['document_id'] for r in proposal.get('reviewed_absences',{}).values()]+[e['document_id'] for e in proposal['field_evidence'].values()]
                    if (proposal.get('primary_document_id') or (ids[0] if ids else None))==current_id:output.append(proposal)
                return output
        result=run_sweep(db,ticker=ticker,cutoff=cutoff,documents=documents,checks=checks,policy=runtime_policy,
                         extractor=extractor,
                         sweep_id=f"{run['run_id']}:{ticker}:{cutoff}")
        result["run_mode"]=adapter.mode
        if core_result:
            result.update(search_stop_reason=core_result['stop_reason'],search_missing_fields=core_result['missing_fields'],
                requests_used=core_result['requests_used'],request_budget=core_result['request_budget'],
                core_field_rejections=core_result['field_rejections'],core_rejected_documents=core_result['rejected_documents'],
                planning_contract=core_result['model_planning_contract'])
        results.append(result)
        current+=timedelta(days=1)
    output=dict(**run,sweeps=results,events=latest_events(db,ticker),model_enabled=model is not None,
                usage=_load_usage_summary(args.out/"model-usage.sqlite",args.out/"model-budget.sqlite"))
    (args.out/"result.json").write_text(json.dumps(output,ensure_ascii=False,indent=2),encoding="utf-8")
    db.close()
    print(json.dumps(dict(mode=args.mode,run_mode=adapter.mode,sweeps=len(results),events=len(output["events"])),ensure_ascii=False))
    return output


if __name__=="__main__":main()
