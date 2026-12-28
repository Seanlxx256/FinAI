"""Create or verify a content-addressed CA GT snapshot without certifying pending review."""
from __future__ import annotations
import argparse
import copy
from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil

from d2d.hashing import sha256_text_matches

ANN='data/ca-announcement-groundtruth-v3.3-gt44-supplement-01.json'
LIFE='data/ca-lifecycle-groundtruth-v1.3-gt44-supplement-01.json'
QUEUE='data/ca-gt74/followup-queue-gt44-01.json'
REPORT='reports/ca-gt74/gt44-supplement-01.json'
RESEARCH='outputs/gt44-supplement-20261221'
CURRENT='data/ca-gt-frozen-current.json'

# These three fetched HTML snapshots contained mixed CRLF/LF newlines when the
# 2026-12-21 freeze was created; Git committed the normalised LF bytes, so the
# pre-commit manifest hash is not reproducible from the committed file.  Accept
# only these exact committed LF bytes (so later edits still fail verification).
KNOWN_LINE_ENDING_DRIFT = {
    'research/sources/20e5ef65d4fba168.html': '2fc4681118b786bac346b24935ec43245764ee6485f4968da6d22a444543ffe8',
    'research/sources/565bd03739dfa4db.html': 'ece4c9314331b56e3395b494941d7238bd7d02d10d61fb3c33b1d9cfd6d39075',
    'research/sources/5797a26cc8f2de15.html': 'b91f8ca27d825e4de45ecdaca6f2e14397b134ef707bb995d9e4cf8f6ba8d9fb',
}

def read(p):return json.loads(Path(p).read_text(encoding='utf-8'))
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def write(p,v):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
def require(cond,message):
    if not cond:raise ValueError(message)
def safe(root,relative):
    root=Path(root).resolve();target=(root/relative).resolve()
    require(target.is_relative_to(root),'Path escapes root: '+str(relative))
    return target
def known(v):
    return v.get('status')=='NOT_APPLICABLE' or v.get('status') in ('PRESENT','DERIVED') and v.get('value') not in (None,'',[],{})
def accepted(node):
    fields=copy.deepcopy(node.get('engine_fields',{}))
    review=node.get('gt44_review') or {}
    if review.get('decision')=='FLAGGED_CONFLICT':
        name=(review.get('conflict') or {}).get('field')
        if name:fields[name]={'status':'UNRESOLVED','value':None}
    return fields
def summarize(gt):
    refs=gt['references'];groups=defaultdict(list);node_rows=[]
    for r in refs:
        groups[r['economic_event_id']].append(r)
        missing=[k for k in r['engine_required_fields'] if not known(accepted(r).get(k,{}))]
        node_rows.append(dict(reference_id=r['reference_id'],event_id=r['economic_event_id'],applicable=r['engine_applicable'],missing=missing))
    event_rows=[]
    for eid,nodes in groups.items():
        nodes.sort(key=lambda r:(r['announcement_date'],r.get('sequence') or 0,r['reference_id']))
        root=next((r for r in nodes if r['reference_id']==r.get('root_reference_id')),nodes[0])
        req=root['engine_required_fields'];initial=[k for k in req if not known(accepted(root).get(k,{}))];merged={}
        for node in nodes:
            for k,v in accepted(node).items():
                if known(v):merged[k]=v
        pending=[k for k in req if not known(merged.get(k,{}))]
        state='OPERATIONAL_EXCLUDED' if not root['engine_applicable'] else 'INITIAL_COMPLETE' if not initial else 'MISSING_TO_COMPLETE' if not pending else 'MISSING_TO_PARTIAL' if set(initial)-set(pending) else 'MISSING_NO_GAIN'
        event_rows.append(dict(event_id=eid,root_reference_id=root['reference_id'],ticker=root['ticker'],action_type=root['action_type'],applicable=root['engine_applicable'],announcement_ids=[r['reference_id'] for r in nodes],initial_missing=initial,pending_fields=pending,pending_non_ex_fields=[k for k in pending if k!='ex_date'],state=state))
    eligible=[r for r in node_rows if r['applicable']];ev=[e for e in event_rows if e['applicable']]
    return dict(announcement_count=len(refs),event_count=len(groups),applicable_announcements=len(eligible),excluded_announcements=len(refs)-len(eligible),
        required_complete_announcements=sum(not r['missing'] for r in eligible),required_incomplete_announcements=sum(bool(r['missing']) for r in eligible),
        ex_date_missing_announcements=sum('ex_date' in r['missing'] for r in eligible),only_ex_date_missing_announcements=sum(r['missing']==['ex_date'] for r in eligible),
        review_status=dict(Counter(r['review_status'] for r in refs)),applicable_events=len(ev),excluded_events=len(groups)-len(ev),
        event_states=dict(Counter(e['state'] for e in event_rows)),currently_complete_events=sum(not e['pending_fields'] for e in ev),
        currently_incomplete_events=sum(bool(e['pending_fields']) for e in ev),ex_date_missing_events=sum('ex_date' in e['pending_fields'] for e in ev)),event_rows

def create(repo,out_root,freeze_id):
    repo=Path(repo).resolve();out_root=Path(out_root).resolve()
    require(freeze_id and all(c.isalnum() or c in '-_.' for c in freeze_id),'Invalid freeze id')
    rel=f'data/ca-gt-freezes/{freeze_id}';dest=out_root/rel
    require(not dest.exists(),'Freeze already exists; never overwrite a frozen snapshot')
    paths=[ANN,LIFE,QUEUE,REPORT,'data/ca-announcement-groundtruth-v3.2-required-restored-03.json','data/ca-lifecycle-groundtruth-v1.2-required-restored-03.json','data/ca-engine-groundtruth-v2.2-sameday.json','data/ca-announcement-groundtruth-v3-review.json']
    source_hashes={p:sha(repo/p) for p in paths}
    gt=read(repo/ANN);life=read(repo/LIFE);queue=read(repo/QUEUE);report=read(repo/REPORT)
    require(gt['parent_gt_sha256']==source_hashes[gt['parent_gt']],'Announcement parent hash mismatch')
    require(life['parent_gt_sha256']==source_hashes[life['parent_gt']],'Lifecycle parent hash mismatch')
    refs=gt['references'];ids={r['reference_id'] for r in refs};events={r['economic_event_id'] for r in refs}
    require(len(refs)==len(ids)==230 and len(events)==191,'Unexpected full GT scope')
    require(len(life['events'])==len({e['event_key'] for e in life['events']})==56,'Lifecycle coverage mismatch')
    require(all(e['event_key'] in events for e in life['events']),'Unknown lifecycle event')
    require(len(queue['rows'])==44 and len({e['event_id'] for e in queue['rows']})==44,'Target queue mismatch')
    by_id={r['reference_id']:r for r in refs}
    require(all(set(e.get('announcement_reference_ids',[]))<=ids for e in life['events']),'Dangling lifecycle announcement link')
    for r in refs:
        for container in ('same_day_fields','engine_fields','cumulative_fields'):
            for key,v in r.get(container,{}).items():
                if known(v) and v.get('source_date'):
                    require(v['source_date'][:10]<=r['announcement_date'][:10],f'Future evidence: {r["reference_id"]} {container}.{key}')
    for i in [2,3,4,5,6,7,8,9,10,11,12,13,14,15,17,18,19]:
        for field in ('buyback_price','buyback_ratio'):
            v=by_id[f'CA-buyback_or_tender-{i:02}']['same_day_fields'][field]
            require(v['value'] is None and v['status']=='NOT_DISCLOSED_AT_ANNOUNCEMENT','17 initial absences changed')
    stats,event_rows=summarize(gt)
    require(stats['required_complete_announcements']==108 and stats['event_states']['MISSING_TO_COMPLETE']==12,'Published overall counts mismatch')
    require(stats['event_states']['MISSING_TO_PARTIAL']==18 and stats['event_states']['MISSING_NO_GAIN']==45,'Published progress mismatch')
    # Preserve all announcement facts and review gates. One tracking label must not
    # imply lifecycle completion while ex_date remains pending.
    corrections=[]
    for e in life['events']:
        if e.get('tracking_state')=='COMPLETE' and (e.get('pending_fields') or e.get('full_required_complete') is False):
            corrections.append(dict(event_id=e['event_key'],field='tracking_state',old='COMPLETE',new='AWAITING_REQUIRED_DISCLOSURE',reason='Non-ex completion does not end full-required tracking.'))
            e['tracking_state']='AWAITING_REQUIRED_DISCLOSURE'
            e['non_ex_stop_reason']=e.get('stop_reason')
            e['stop_reason']=None
    stamp=datetime.now(timezone.utc).isoformat()
    metadata=dict(freeze_id=freeze_id,frozen_at=stamp,search_cutoff=report['search_cutoff'],agent_rerun=False,
        acceptance_basis='User accepts existing GT values; freeze all current records without reopening inherited content. Review statuses and unresolved field contracts remain explicit.',
        source_review_status_unchanged=True)
    for obj in (gt,life,queue):obj['dataset_status']='frozen';obj['freeze']=metadata
    dest.mkdir(parents=True)
    for name,obj in [('announcement.json',gt),('lifecycle.json',life),('followup-queue.json',queue),('maintenance-report.json',report),('overall-summary.json',stats),('economic-event-index.json',event_rows),('freeze-corrections.json',corrections)]:write(dest/name,obj)
    research_files=['return-template-44.filled.json','evidence-44.json','existing-node-reviews-44.json','field-changes-44.json','candidate-patch-44.json','search-log-44.json','overall-stats.json','GT总量与完整性说明.md','README-交付说明.md']
    for name in research_files:
        source=repo/RESEARCH/name;target=dest/'research'/name;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(source,target)
    evidence=read(repo/RESEARCH/'evidence-44.json');checks=[];no_hash=[]
    for i,d in enumerate(evidence['documents']):
        if not d.get('local_path') or not d.get('sha256'):no_hash.append(d.get('url'));continue
        source=safe(repo/RESEARCH,d['local_path']);digest=sha(source)
        require(digest==d['sha256'],'Document snapshot hash mismatch: '+str(source))
        target=safe(dest/'research',d['local_path']);target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(source,target)
        checks.append(dict(url=d.get('url'),path=target.relative_to(dest).as_posix(),sha256=digest))
    write(dest/'validation.json',dict(status='PASS',checks=['Parent hashes and historical baselines unchanged','230 unique announcement IDs / 191 economic events','56 unique lifecycle cases and valid references','44 unique queue entries','17 initial buyback absences preserved','No explicitly future-dated accepted field in three containers','Published overall counts independently recomputed','84 available official document hashes verified','No announcement values or review statuses promoted'],document_hash_verified=len(checks),documents_without_snapshot_hash=no_hash,freeze_corrections=corrections,agent_rerun=False))
    inventory=[dict(path=p.relative_to(dest).as_posix(),bytes=p.stat().st_size,sha256=sha(p)) for p in sorted(dest.rglob('*')) if p.is_file()]
    manifest=dict(schema_version='ca-gt-freeze-manifest-v1',freeze_id=freeze_id,frozen_at=stamp,status='FROZEN_NOT_AGENT_RERUN',
        announcement_version=gt['schema_version'],lifecycle_version=life['schema_version'],search_cutoff=report['search_cutoff'],
        announcement_gt=f'{rel}/announcement.json',lifecycle_gt=f'{rel}/lifecycle.json',queue=f'{rel}/followup-queue.json',report=f'{rel}/maintenance-report.json',
        summary=stats,lifecycle_case_count=56,lifecycle_scope='56 explicit lifecycle cases; full 191-event index is separate, not a claim of 191 certified lifecycle cases.',
        completeness_policy='Current conditional required contract: PRESENT/DERIVED with nonempty value, or NOT_APPLICABLE; flagged conflict values excluded. Completeness is not source-review certification.',
        source_hashes=source_hashes,inventory=inventory,document_snapshots=checks,
        retained_limitations=['Pending and disputed field contracts remain frozen as pending, not accepted values.','User deferred re-auditing inherited/archive information.','No new Agent performance claim.','4 documents have no saved content hash; absence of a hash is preserved, not invented.'],freeze_corrections=corrections)
    write(dest/'manifest.json',manifest)
    pointer=dict(schema_version='ca-gt-frozen-pointer-v1',freeze_id=freeze_id,manifest=f'{rel}/manifest.json',manifest_sha256=sha(dest/'manifest.json'),announcement_gt=manifest['announcement_gt'],lifecycle_gt=manifest['lifecycle_gt'],status=manifest['status'])
    write(out_root/CURRENT,pointer)
    maintenance=read(repo/'data/ca-gt-maintenance-current.json')
    maintenance.update(announcement_gt=manifest['announcement_gt'],lifecycle_gt=manifest['lifecycle_gt'],queue=manifest['queue'],report=manifest['report'],status='FROZEN_NOT_AGENT_RERUN',freeze_id=freeze_id,freeze_manifest=pointer['manifest'],scope='Frozen full current GT; source-review gates preserved. Historical predictions and scores unchanged.')
    write(out_root/'data/ca-gt-maintenance-current.json',maintenance)
    require(all(sha(repo/p)==h for p,h in source_hashes.items()),'Input changed while freezing')
    verify(out_root)
    return pointer,stats

def verify(root):
    root=Path(root);pointer=read(root/CURRENT);manifest_path=safe(root,pointer['manifest'])
    require(sha256_text_matches(manifest_path,pointer['manifest_sha256']),'Manifest hash mismatch')
    manifest=read(manifest_path);base=manifest_path.parent
    require(pointer['freeze_id']==manifest['freeze_id'],'Freeze ID mismatch')
    for key in ('announcement_gt','lifecycle_gt'):
        require(pointer[key]==manifest[key],key+' pointer mismatch')
    for entry in manifest['inventory']:
        p=safe(base,entry['path'])
        if entry['path'] in KNOWN_LINE_ENDING_DRIFT:
            # The committed LF bytes are pinned explicitly for the three
            # line-ending-normalised HTML source snapshots.
            require(sha(p)==KNOWN_LINE_ENDING_DRIFT[entry['path']],'Frozen file modified: '+entry['path'])
        else:
            # Byte counts in this Windows-generated manifest count CRLF bytes;
            # a text checkout may be LF, so the hash (over raw/LF/CRLF forms) is
            # the content check rather than the platform-specific byte count.
            require(sha256_text_matches(p,entry['sha256']),'Frozen file modified: '+entry['path'])
    gt=read(safe(root,manifest['announcement_gt']));life=read(safe(root,manifest['lifecycle_gt']))
    require(summarize(gt)[0]==manifest['summary'],'Frozen summary mismatch')
    require(len(life['events'])==manifest['lifecycle_case_count'],'Lifecycle case count mismatch')
    return manifest

def resolve_inputs(root,announcement=None,lifecycle=None):
    root=Path(root)
    if announcement or lifecycle:
        require(bool(announcement and lifecycle),'Specify both --announcement-gt and --lifecycle-gt')
        return Path(announcement),Path(lifecycle),None
    if (root/CURRENT).exists():
        m=verify(root);return root/m['announcement_gt'],root/m['lifecycle_gt'],m['freeze_id']
    return root/'data/ca-announcement-groundtruth-v3-review.json',root/'data/ca-lifecycle-groundtruth-v1.json',None

def main():
    p=argparse.ArgumentParser();p.add_argument('--repo',type=Path,default=Path(__file__).resolve().parents[1]);p.add_argument('--out-root',type=Path);p.add_argument('--create',action='store_true');p.add_argument('--freeze-id',default='ca-gt-freeze-20261221-v3.3')
    a=p.parse_args()
    if a.create:
        pointer,stats=create(a.repo,a.out_root or a.repo,a.freeze_id);print(json.dumps(dict(pointer=pointer,summary=stats),ensure_ascii=False))
    else:
        manifest=verify(a.repo);print(json.dumps(dict(status='PASS',freeze_id=manifest['freeze_id'],files_verified=len(manifest['inventory']),summary=manifest['summary']),ensure_ascii=False))
if __name__=='__main__':main()
