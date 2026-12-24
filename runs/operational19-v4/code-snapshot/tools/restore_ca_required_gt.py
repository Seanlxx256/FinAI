#!/usr/bin/env python3
"""Withdraw applicability waivers in a new GT version; retain required fields."""
from __future__ import annotations
import copy
import csv
import hashlib
import json
from pathlib import Path
from collections import Counter

PARENT='data/ca-announcement-groundtruth-v3.1-followup-02.json'
OUTPUT='data/ca-announcement-groundtruth-v3.2-required-restored-03.json'
BUYBACK_IDS=[f'CA-buyback_or_tender-{n:02d}' for n in [2,3,4,5,6,7,8,9,10,11,12,13,14,15,17,18,19]]
OTHER_IDS=[f'CA-roc-{n:02d}' for n in range(1,11)]+['CA-merger-02']
REQUIRED=['buyback_price','buyback_ratio']


def read(p):return json.loads(p.read_text(encoding='utf-8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def write(p,obj):
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(obj,ensure_ascii=False,indent=1)+'\n',encoding='utf-8')
def known(item):
    return item.get('status')=='NOT_APPLICABLE' or item.get('status') in {'PRESENT','DERIVED'} and item.get('value') not in (None,'',[],{})
def missing(ref):return [k for k in ref['engine_required_fields'] if not known(ref['same_day_fields'].get(k,{}))]


def build(root):
    parent=root/PARENT;digest=sha(parent);gt=copy.deepcopy(read(parent));by_id={r['reference_id']:r for r in gt['references']}
    previous=read(root/'data/ca-gt74/parent-review-02.json');report=copy.deepcopy(previous)
    rows={r['root_reference_id']:r for r in report['rows']};changes=[];affirmed=[]
    for rid in BUYBACK_IDS:
        ref=by_id[rid]
        if not set(REQUIRED)<=set(ref['engine_required_fields']):raise ValueError('Required fields removed')
        for name in REQUIRED:
            old=copy.deepcopy(ref['same_day_fields'][name])
            if old['status']!='NOT_APPLICABLE' or old['value'] is not None:raise ValueError('Unexpected rollback input')
            for container in ('same_day_fields','engine_fields','cumulative_fields'):
                item=ref[container][name]
                item.update(value=None,status='NOT_DISCLOSED_AT_ANNOUNCEMENT',source_basis='required_contract_restoration_03',
                    review_basis='User-confirmed required field remains applicable. No execution price / actual repurchase ratio admitted in this initial announcement; the applicability waiver is withdrawn.')
            changes.append(dict(reference_id=rid,field=name,old=old,new=copy.deepcopy(ref['same_day_fields'][name])))
        ref['missing_required_fields']=missing(ref)
        ref['gt_required_restoration']=dict(revision='required-restoration-03',reason='Fixed required contract; authorization is not a permanent exemption.',
            tracking_state='WAITING_FOR_OFFICIAL_EXECUTION_DISCLOSURE')
        row=rows[rid]
        row.update(result='REQUIRED_RESTORED_AWAITING_DISCLOSURE',gap_outcome='OPEN_REVIEW',stop_date=None,
            original_missing=REQUIRED.copy(),remaining_required=REQUIRED.copy(),reviewed_fields=REQUIRED.copy(),
            basis='Both fields remain required. Initial notice has no admitted execution price / actual repurchase ratio. Prior NOT_APPLICABLE waiver withdrawn.',
            next_action='Track later official execution disclosures; evidenced cancellation, expiry or non-execution is a terminal outcome, not required-field completion.')
    # These references were never excluded in the published parent. Keep their required contract,
    # confirm missing fields as NOT_DISCLOSED, and withdraw the staged exclusion interpretation.
    for rid in OTHER_IDS:
        ref=by_id[rid];keys=rows[rid]['original_missing']
        for name in keys:
            if name not in ref['engine_required_fields']:raise ValueError('Unexpected required field')
            old=copy.deepcopy(ref['same_day_fields'][name])
            if old['value'] is not None:raise ValueError('Cannot overwrite a populated field')
            if old['status']!='NOT_DISCLOSED_AT_ANNOUNCEMENT':
                for container in ('same_day_fields','engine_fields','cumulative_fields'):
                    ref[container][name].update(value=None,status='NOT_DISCLOSED_AT_ANNOUNCEMENT',
                        source_basis='required_contract_restoration_03',
                        review_basis='User-confirmed applicable required field; no admitted target-field value in this initial announcement. Preserve disclosed aggregate terms as contextual evidence, not a pricing exclusion.')
                changes.append(dict(reference_id=rid,field=name,old=old,new=copy.deepcopy(ref['same_day_fields'][name])))
            affirmed.append(dict(reference_id=rid,field=name,status='NOT_DISCLOSED_AT_ANNOUNCEMENT'))
        ref['missing_required_fields']=missing(ref)
        ref['gt_required_restoration']=dict(revision='required-restoration-03',reason='Required remains applicable; no scope-based exclusion.',
            tracking_state='WAITING_FOR_OFFICIAL_REQUIRED_FIELD_DISCLOSURE')
        if ref.get('review_status')=='requires_adjudication':
            ref['review_status']='gap_fields_reviewed'
            ref['review_reason']='Required applicability confirmed by user. Missing required fields remain NOT_DISCLOSED_AT_ANNOUNCEMENT and pending supplementation; no applicability decision is outstanding.'
        row=rows[rid]
        row.update(result='APPLICABLE_REQUIRED_NOT_DISCLOSED',gap_outcome='OPEN_REVIEW',stop_date=None,
            remaining_required=keys.copy(),basis='Required contract confirmed applicable. Keep missing fields as NOT_DISCLOSED_AT_ANNOUNCEMENT; do not exclude annual tax notices or private acquisitions from this cohort.',
            next_action='Continue official-source supplementation; bind each candidate value to the correct security, event, period and unit.')
    gt.update(schema_version='ca-announcement-gt-v3.2-required-restored-03',dataset_status='versioned_review_candidate',
        parent_gt=PARENT,parent_gt_sha256=digest,revision_manifest='reports/ca-gt74/required-restoration-03.json')
    report.update(gt_version=gt['schema_version'],previous_report='reports/ca-gt74/review-02.json',
        parent_sha256=digest,parent_gt_sha256=digest,
        counts=dict(Counter(r['gap_outcome'] for r in report['rows'])),
        decision_counts=dict(Counter(r['result'] for r in report['rows'])),agent_accuracy=None,
        agent_rerun_status='NOT_RUN_ON_THIS_GT_VERSION',reference_count=len(gt['references']))
    if report['counts']!={'OPEN_REVIEW':64,'RESOLVED_ORIGINAL_GAPS':8,'TERMINATED_WITHOUT_COMPLETION':2}:raise ValueError('Expected 8 + 2 + 64')
    if len(changes[:34])!=34 or len(BUYBACK_IDS)!=17:raise ValueError('Rollback count mismatch')
    life_parent=root/'data/ca-lifecycle-groundtruth-v1.1-followup-02.json';life=copy.deepcopy(read(life_parent))
    life.update(schema_version='ca-lifecycle-gt-v1.2-required-restored-03',parent_gt='data/ca-lifecycle-groundtruth-v1.1-followup-02.json',parent_gt_sha256=sha(life_parent))
    for rid in BUYBACK_IDS+OTHER_IDS:
        ref=by_id[rid]
        pending=REQUIRED.copy() if rid in BUYBACK_IDS else rows[rid]['original_missing'].copy()
        life['events'].append(dict(event_key=ref['economic_event_id'],ticker=ref['ticker'],action_type=ref['action_type'],
            start=ref['announcement_date'],end='2026-12-18',review_status='gap_fields_reviewed',
            initial_missing_required=pending,pending_fields=pending,tracking_state='WAITING_FOR_OFFICIAL_EXECUTION_DISCLOSURE' if rid in BUYBACK_IDS else 'WAITING_FOR_OFFICIAL_REQUIRED_FIELD_DISCLOSURE',
            stop_reason=None,required_gap_completion_in_reviewed_sources=False,can_complete_within_window=None,
            followup_disclosures=[],review_note='Required remains applicable; not an agent failure or pass.'))
    # A versioned 74-root tracking queue. Existing unrelated 191-root plan is left frozen.
    tracking=[dict(root_reference_id=r['root_reference_id'],ticker=r['ticker'],start=r['start'],
        state='REQUIRED_GAP_COMPLETE_IN_REVIEWED_SOURCES' if r['gap_outcome']=='RESOLVED_ORIGINAL_GAPS' else
              'TERMINATED_WITHOUT_COMPLETION' if r['gap_outcome']=='TERMINATED_WITHOUT_COMPLETION' else 'OPEN_FOLLOWUP',
        pending_fields=r.get('remaining_required',r['original_missing']) if r['gap_outcome']=='OPEN_REVIEW' else [],
        stop_date=r.get('stop_date'),source_policy='SEC_OR_OFFICIAL_ONLY',next_action=r['next_action']) for r in report['rows']]
    audit=dict(schema_version='ca-required-restoration-audit-v1',parent_gt=PARENT,parent_sha256=digest,
        authorization='User fixed-required instruction: restore 17 buybacks and retain 11 applicable references.',
        buyback_records=17,buyback_logical_field_changes=34,other_required_field_confirmations=affirmed,
        logical_field_changes=changes,announcement_nodes_before=221,announcement_nodes_after=len(gt['references']),
        agent_accuracy=None,counts=report['counts'])
    if sha(parent)!=digest:raise ValueError('Frozen parent modified')
    write(root/OUTPUT,gt);write(root/'reports/ca-gt74/review-03.json',report)
    write(root/'reports/ca-gt74/required-restoration-03.json',audit)
    write(root/'data/ca-gt74/followup-queue-03.json',dict(schema_version='ca-followup-queue-v2',gt_version=gt['schema_version'],rows=tracking))
    write(root/'data/ca-lifecycle-groundtruth-v1.2-required-restored-03.json',life)
    write(root/'data/ca-gt-maintenance-current.json',dict(
        schema_version='ca-gt-maintenance-pointer-v1',version=gt['schema_version'],
        announcement_gt=OUTPUT,lifecycle_gt='data/ca-lifecycle-groundtruth-v1.2-required-restored-03.json',
        report='reports/ca-gt74/review-03.json',queue='data/ca-gt74/followup-queue-03.json',
        revision_audit='reports/ca-gt74/required-restoration-03.json',
        status='REVIEW_CANDIDATE_NOT_AGENT_RERUN',scope='Maintenance pointer only; does not switch scoring GT.'))
    with (root/'reports/ca-gt74/review-03.csv').open('w',encoding='utf-8-sig',newline='') as fh:
        columns=['root_reference_id','ticker','gap_outcome','result','stop_date','basis','next_action']
        w=csv.DictWriter(fh,fieldnames=columns,extrasaction='ignore');w.writeheader();w.writerows(report['rows'])
    return report


if __name__=='__main__':
    report=build(Path(__file__).resolve().parents[1]);print(json.dumps(report['counts']))
