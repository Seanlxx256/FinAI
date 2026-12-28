"""Frozen-baseline evaluation. This module is offline only, never a runtime input."""
from __future__ import annotations
import copy
from collections import Counter,defaultdict
from datetime import date
from .ca_engine_benchmark import evaluate_engine_reference,engine_value_matches
from .ca_completeness import summarize_completeness

EMPTY=(None,'',[],{})
ANCHORS=('record_date','payment_date','transaction_id','election_deadline','child_ticker','receiving_security')
def known(item):return item.get('status') in ('PRESENT','DERIVED') and item.get('value') not in EMPTY
def approved_fields(ref):
    fields=copy.deepcopy(ref.get('same_day_fields',ref.get('engine_fields',{})))
    review=ref.get('gt44_review',{})
    if review.get('decision')=='FLAGGED_CONFLICT':
        key=review.get('conflict',{}).get('field')
        if key:fields[key]={'value':None,'status':'UNRESOLVED'}
    return fields
def event_day_references(references):
    groups=defaultdict(list)
    for ref in references:groups[(ref['economic_event_id'],ref['announcement_date'])].append(ref)
    output=[]
    for group in groups.values():
        merged=copy.deepcopy(group[0]);values={};conflicts=[]
        for ref in group:
            for key,item in approved_fields(ref).items():
                if known(item) and known(values.get(key,{})) and not engine_value_matches(key,values[key]['value'],item['value']):
                    conflicts.append(key)
                elif known(item) or key not in values:values[key]=item
        for key in conflicts:values[key]={'value':None,'status':'UNRESOLVED'}
        merged.update(engine_fields=copy.deepcopy(values),same_day_fields=values,source_reference_ids=[r['reference_id'] for r in group],same_day_gt_conflicts=sorted(set(conflicts)))
        output.append(merged)
    return output

def merge_candidates(candidates):
    """Merge only candidates sharing runtime business anchors, never matching GT values."""
    groups=[]
    for candidate in candidates:
        fields=candidate.get('fields',{});matches=[]
        for group in groups:
            other=group['fields']
            if any(fields.get(k) not in EMPTY and fields.get(k)==other.get(k) for k in ANCHORS) and not any(fields.get(k) not in EMPTY and other.get(k) not in EMPTY and fields[k]!=other[k] for k in ANCHORS):matches.append(group)
        if len(matches)==1:
            group=matches[0]
            for key,value in fields.items():
                if value in EMPTY:continue
                if key in group['fields'] and group['fields'][key] not in EMPTY and not engine_value_matches(key,group['fields'][key],value):group['merge_conflicts'].append(key)
                else:
                    group['fields'][key]=value
                    for attr in ('field_status','field_evidence','field_basis'):
                        if key in candidate.get(attr,{}):group.setdefault(attr,{})[key]=copy.deepcopy(candidate[attr][key])
            group['source_candidate_count']+=1
        else:
            item=copy.deepcopy(candidate);item.setdefault('fields',{});item['merge_conflicts']=[];item['source_candidate_count']=1;groups.append(item)
    return groups

def diagnose(row,result,match):
    if match=='AMBIGUOUS_REQUIRES_REVIEW':return 'EVENT_ASSOCIATION_AMBIGUOUS'
    if match=='CONFLICTING_OBSERVATIONS':return 'OFFICIAL_FIELD_CONFLICT'
    if row['completeness_group']!='C':return None
    if not row['event_found']:
        raw=[p for p in result.get('raw_predictions',[]) if p.get('action_type')==row['action_type']]
        if raw:return 'CANDIDATE_REJECTED_OR_VALIDATION_FAILED'
        return 'EVENT_NOT_FOUND_IN_RUN' # offline GT diagnosis, never a live empty-result label
    if any(v.get('value_ok') is False and v.get('predicted_value') in EMPTY for v in row['fields'].values()):return 'REQUIRED_FIELD_MISSING'
    return 'FIELD_VALUE_OR_NORMALIZATION_WRONG'

def evaluate_search(references,results,*,frozen_accepted=False,unit='event_day'):
    if unit not in ('announcement','event_day'):raise ValueError('Unknown evaluation unit')
    refs=event_day_references(references) if unit=='event_day' else [copy.deepcopy(r) for r in references]
    by_pair=defaultdict(list)
    for run in results:by_pair[(run['ticker'],run['cutoff'][:10])].append(run)
    rows=[];pending=[];not_run=[];excluded=[];eligible=0
    for ref in refs:
        if ref['action_type'] in ('DELISTING','TRADING_SUSPENSION') and not ref.get('engine_applicable'):excluded.append(ref['reference_id']);continue
        if not frozen_accepted and ref.get('review_status')!='source_reviewed':pending.append({'reference_id':ref['reference_id'],'reason':'SOURCE_REVIEW_PENDING'});continue
        vals=approved_fields(ref);unresolved=[k for k in ref['engine_required_fields'] if vals.get(k,{}).get('status') in ('UNRESOLVED','BLOCKED') or k not in vals]
        if unresolved:
            pending.append({'reference_id':ref['reference_id'],'reason':'GT_FIELD_CONTRACT_OR_EVIDENCE_UNRESOLVED','fields':unresolved});continue
        eligible+=1;runs=by_pair[(ref['ticker'],ref['announcement_date'])]
        if not runs:not_run.append(ref['reference_id']);continue
        # Multiple runs for a pair must not silently overwrite or cherry-pick one.
        if len(runs)!=1:raise ValueError('Duplicate search run for ticker/date; evaluate each attempt separately')
        run=runs[0];candidates=merge_candidates([p for p in run.get('accepted_predictions',[]) if p.get('action_type')==ref['action_type']])
        context=[r for r in refs if (r['ticker'],r['announcement_date'],r['action_type'])==(ref['ticker'],ref['announcement_date'],ref['action_type'])]
        distinct_events=len({r.get('economic_event_id') or r['reference_id'] for r in context})
        if distinct_events>1:
            anchors={k:v['value'] for k,v in vals.items() if k in ANCHORS and known(v)}
            candidates=[p for p in candidates if any(p['fields'].get(k)==v for k,v in anchors.items()) and not any(p['fields'].get(k) not in EMPTY and p['fields'][k]!=v for k,v in anchors.items())]
        match='AMBIGUOUS_REQUIRES_REVIEW' if len(candidates)>1 or distinct_events>1 and not candidates else 'CONFLICTING_OBSERVATIONS' if candidates and candidates[0]['merge_conflicts'] else 'UNIQUE_EVENT_MATCH' if candidates else 'NO_MATCH'
        target=copy.deepcopy(ref);target['engine_fields']=vals;target['same_day_fields']=vals
        chosen=candidates if match=='UNIQUE_EVENT_MATCH' else []
        row=evaluate_engine_reference(target,chosen,strict_schema=True)
        row.update(ticker=ref['ticker'],announcement_date=ref['announcement_date'],economic_event_id=ref.get('economic_event_id'),matching_status=match,source_reference_ids=ref.get('source_reference_ids',[ref['reference_id']]),coverage_state=run.get('coverage_state','NOT_REPORTED'),run_mode=run.get('run_mode','unknown'))
        row['failure_reason']=diagnose(row,run,match);rows.append(row)
    return dict(part='announcement_date',metric_version='frozen-search-v4',evaluation_unit=unit,raw_reference_count=len(references),total_reference_count=len(refs),eligible_reference_count=eligible,
        frozen_baseline_accepted=frozen_accepted,original_source_review_status_preserved=True,pending_gt_review=len(pending),pending_gt_details=pending,
        operational_excluded=len(excluded),not_run_reference_ids=not_run,not_run_count=len(not_run),evaluated_count=len(rows),score=summarize_completeness(rows),
        failure_reasons=dict(Counter(r['failure_reason'] for r in rows if r['failure_reason'])),rows=rows,
        statement='Accuracy=(A+B)/(A+B+C); unresolved GT and unexecuted cases are shown separately. Frozen acceptance is not source-review certification.')

def evaluate_tracking(cases,sweeps,*,frozen_accepted=False):
    rows=[];not_run=[];unsupported=[]
    for case in cases:
        if not frozen_accepted and case.get('review_status')!='source_reviewed':continue
        relevant=sorted([s for s in sweeps if s['ticker']==case['ticker'] and case['start']<=s['cutoff'][:10]<=case['end']],key=lambda s:s['cutoff'])
        if not relevant:not_run.append(case['event_key']);continue
        if any('events_as_of' not in s for s in relevant):unsupported.append(case['event_key']);continue
        final_expected=case.get('final_required_fields',{});anchors=case.get('business_key',{})
        if not anchors:
            initial=case.get('initial_required_fields',{})
            anchors={k:(v.get('value') if isinstance(v,dict) and 'value' in v else v) for k,v in initial.items() if k in ANCHORS}
        def linked(s):
            items=[e for e in s['events_as_of'] if e['action_type']==case['action_type'] and all(e['fields'].get(k)==v for k,v in anchors.items())]
            return items[0] if len(items)==1 else None
        detections=0;expected_count=0;latencies=[];recovered=0;expected_fields=0;unlinked=0
        for disclosure in case.get('followup_disclosures',[]):
            fields={k:(v['value'] if isinstance(v,dict) and 'value' in v else v) for k,v in disclosure.get('fields',{}).items()}
            if not fields:continue
            expected_count+=1;expected_fields+=len(fields)
            recovered_keys=set()
            for sweep in relevant:
                if sweep['cutoff'][:10]<disclosure['published_date']:continue
                event=linked(sweep)
                if event is None:continue
                recovered_keys.update(k for k,v in fields.items() if engine_value_matches(k,v,event['fields'].get(k)))
                hits=sum(engine_value_matches(k,v,event['fields'].get(k)) for k,v in fields.items())
                if hits==len(fields):
                    detections+=1;latencies.append((date.fromisoformat(sweep['cutoff'][:10])-date.fromisoformat(disclosure['published_date'])).days);break
            recovered+=len(recovered_keys)
        last=linked(relevant[-1]);unlinked=int(last is None)
        if final_expected and last is not None:complete=all(engine_value_matches(k,v,last['fields'].get(k)) for k,v in final_expected.items())
        else:complete=bool(last is not None and not last.get('missing_required'))
        rows.append(dict(event_key=case['event_key'],full_required_complete=complete,expected_followups=expected_count,detected_followups=detections,expected_fields=expected_fields,recovered_fields=recovered,update_delay_days=latencies,ambiguous_or_unlinked=unlinked,coverage_incomplete_rounds=sum(s.get('coverage_state')!='COMPLETE' for s in relevant),pending_fields=(last or {}).get('missing_required'),known_gt_pending_fields=case.get('pending_fields',[])))
    expected=sum(r['expected_followups'] for r in rows);detected=sum(r['detected_followups'] for r in rows)
    return dict(part='daily_followup',metric_version='tracking-v4-asof-snapshots',events=len(rows),not_run_event_keys=not_run,missing_historical_snapshots=unsupported,
        followup_expected=expected,followup_detected=detected,followup_detection_rate=detected/expected if expected else None,
        fields_expected=sum(r['expected_fields'] for r in rows),fields_recovered=sum(r['recovered_fields'] for r in rows),rows=rows,
        statement='Uses event state at each cutoff, not final state projected backward. This is lifecycle field recovery, not independent search recall unless run_mode is live.')
