"""Offline grader. Never imported by the discovery runtime."""
import argparse
from collections import Counter
from datetime import date
import hashlib
import json
from pathlib import Path
import re
import shutil
import sqlite3
import sys
from decimal import Decimal, InvalidOperation

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from tools.freeze_ca_gt import verify
from d2d.ca_engine_benchmark import engine_value_matches
from d2d.sources.sec import SecAdapter
from d2d import snapshots

def read(p):return json.loads(p.read_text(encoding='utf-8'))

def _occ_memo_number(follow_url):
    m=re.search(r'[?&]number=(\d+)',str(follow_url or ''))
    return m.group(1) if m and 'infomemo.theocc.com' in str(follow_url).lower() else None

def _sec_document_basename(url):
    from urllib.parse import urlsplit
    parsed=urlsplit(str(url or ''))
    if parsed.scheme!='https' or (parsed.hostname or '').lower() not in {'www.sec.gov','sec.gov'}:
        return None
    return (parsed.path.rsplit('/',1)[-1] or '').lower() or None

def followup_document_matches(doc,follow):
    """Match an official exchange/OCC mirror to the lifecycle GT source.

    The lifecycle GT cites the OCC information-memo URL.  The mainflow uses the
    official MIAX-hosted OCC PDF for the same numbered memo.  This is source
    equivalence in the offline evaluator only; the runtime receives no GT URL.
    """
    if str(doc.get('url') or '')==str(follow.get('source_url') or ''):
        return True
    # The same SEC exhibit can be filed under a later accession/form (for
    # example a Rule 425 communication carrying the same press release
    # exhibit). Match by exact SEC document basename, never by a generic host.
    if _sec_document_basename(doc.get('url')) and _sec_document_basename(doc.get('url')) == _sec_document_basename(follow.get('source_url')):
        return True
    number=_occ_memo_number(follow.get('source_url'))
    if not number:
        return False
    url=str(doc.get('url') or '')
    text=str(doc.get('text') or '')
    return (bool(re.search(r'(?<!\d)'+re.escape(number)+r'(?!\d)',url))
            or bool(re.search(r'#\s*'+re.escape(number)+r'\b',text[:600])))

def lifecycle_value_matches(field,expected,actual):
    # A loose historical search tolerance must not count an unchanged estimate
    # as a successful update to a different finalized amount.
    if field=='amount_per_share':
        try:
            return Decimal(str(expected).replace('$','').replace(',',''))==Decimal(str(actual).replace('$','').replace(',',''))
        except InvalidOperation:
            return False
    return engine_value_matches(field,expected,actual)

def evaluate(run_dir, *, lifecycle_gt=None, all_source_reviewed=False):
    if lifecycle_gt:
        life_doc=read(Path(lifecycle_gt))
        life=life_doc.get('events',[])
        expected=[e for e in life if e.get('review_status')=='source_reviewed']
        if not all_source_reviewed:
            expected=[e for e in expected if (run_dir/e['ticker']/'result.json').exists()]
        gt_status=life_doc.get('dataset_status') or 'review_candidate'
        gt_path=str(Path(lifecycle_gt))
    else:
        pointer=read(ROOT/'data/ca-gt-frozen-current.json')
        life=read(ROOT/pointer['lifecycle_gt'])['events']
        expected=[e for e in life if e.get('review_status')=='source_reviewed' and e['ticker'] in ('BGSF','FF','ABIO')]
        gt_status='frozen'
        gt_path=str(pointer['lifecycle_gt'])
    if not expected: raise ValueError('no expected source-reviewed lifecycle events')
    missing_runs=[e['ticker'] for e in expected if not (run_dir/e['ticker']/'result.json').exists()]
    rows=[];all_violations=[];coverage=Counter();health=Counter();usage=Counter();wrong_overwrites=[]
    for gt in expected:
        folder=Path(run_dir)/gt['ticker']
        if not (folder/'result.json').exists():
            rows.append({'ticker':gt['ticker'],'start':gt['start'],'end':gt['end'],'checks':0,
                         'final_required_complete':False,'association_confirmed':False,
                         'initial_complete':False,'event_success':False,'run_missing':True,
                         'eligible_for_completion':False,'eligible_completed':False,
                         'followup_detected':0,
                         'target_event_count':0,'target_event_ids_seen':0,
                         'initial_snapshot_preserved':False,'initial_fields':None,'final_fields':None,
                         'downstream_ready':False,'review_status':None,'coverage':{},
                         'disclosures':[],'updates':[],'source_date_audit':[]})
            coverage.update(['UNRUN'])
            continue
        data=read(folder/'result.json')
        sweeps=[s for s in data['sweeps'] if gt['start']<=s['cutoff'][:10]<=gt['end']]
        assert len(sweeps)==(date.fromisoformat(gt['end'])-date.fromisoformat(gt['start'])).days+1
        coverage.update(s['coverage_state'] for s in sweeps)
        health.update(s.get('model_health',{}).get('status','UNKNOWN') for s in sweeps)
        def targets(s):
            # Do not hide missing anchors: a unique action is only a candidate,
            # and its association status is reported separately below.
            candidates=[e for e in s['events_as_of'] if e['action_type']==gt['action_type']]
            return [e for e in candidates if not any(e['fields'].get(k) is not None and e['fields'][k]!=v for k,v in gt['business_key'].items())]
        initial=targets(sweeps[0]);final=targets(sweeps[-1])
        final_ok=len(final)==1 and all(lifecycle_value_matches(k,v,final[0]['fields'].get(k)) for k,v in gt['final_required_fields'].items())
        association_ok=len(final)==1 and all(final[0]['fields'].get(k)==v for k,v in gt['business_key'].items())
        initial_required=gt.get('initial_required_fields')
        if initial_required is None:
            later={k for f in (gt.get('followup_disclosures') or []) for k in (f.get('fields') or {})}
            initial_required={k:v for k,v in (gt.get('final_required_fields') or {}).items() if k not in later}
        initial_ok=len(initial)==1 and all(lifecycle_value_matches(k,v,initial[0]['fields'].get(k)) for k,v in initial_required.items())
        event_success=bool(final_ok and association_ok)
        chain_ids={e['event_id'] for s in sweeps for e in targets(s)}
        updates=[];disclosures=[]
        with sqlite3.connect(folder/'ledger.sqlite') as db:
            documents=[read_json[0] for read_json in db.execute('SELECT payload FROM document')]
            documents=[json.loads(d) for d in documents]
            for follow in gt['followup_disclosures']:
                hits=[];exact_found=False
                for s in sweeps:
                    trace=folder/'checks'/s['cutoff'][:10]/'core-search.json'
                    if not trace.exists():continue
                    original=read(trace)['original_chain']
                    candidates=list(original.get('documents',[]))
                    candidates += [d for c in original.get('cases',[]) for d in c.get('documents',[])]
                    matched=[d for d in candidates
                             if followup_document_matches(d,follow)
                             and str(d.get('filed') or d.get('publication_date') or '9999')[:10]<=s['cutoff'][:10]]
                    if matched:
                        hits.append({'first_seen_at':s['cutoff']})
                        if any(str(d.get('url') or '')==str(follow.get('source_url') or '') for d in matched):
                            exact_found=True
                found=bool(hits)
                disclosures.append({'published_date':follow['published_date'],'source_url':follow['source_url'],
                    'document_found_within_window':found,'source_equivalence':bool(found and not exact_found),
                    'first_discovered':min((h['first_seen_at'][:10] for h in hits),default=None)})
                for field,value in follow['fields'].items():
                    first_observed=None;first_applied=None
                    for s in sweeps:
                        if s['cutoff'][:10]<follow['published_date']:continue
                        if first_observed is None and any(p['action_type']==gt['action_type'] and lifecycle_value_matches(field,value,p.get('fields',{}).get(field)) and str(p.get('field_evidence',{}).get(field,{}).get('source_published_at',''))[:10]>=follow['published_date'] for p in s.get('accepted_predictions',[])):
                            first_observed=s['cutoff'][:10]
                        if first_applied is None and any(lifecycle_value_matches(field,value,e['fields'].get(field)) and str(e.get('field_evidence',{}).get(field,{}).get('source_published_at',''))[:10]>=follow['published_date'] for e in targets(s)):
                            first_applied=s['cutoff'][:10]
                    updates.append({'field':field,'expected':value,'observed_at':first_observed,'applied_at':first_applied,
                        'delay_days':(date.fromisoformat(first_applied)-date.fromisoformat(follow['published_date'])).days if first_applied else None})
            versions={}
            for event_id,version,cutoff,payload in db.execute('SELECT event_id,version,cutoff,payload FROM event_version ORDER BY event_id,version'):
                if cutoff[:10]>gt['end']:continue
                current=json.loads(payload);previous=versions.get(event_id)
                if previous:
                    for field,old in previous['fields'].items():
                        new=current['fields'].get(field)
                        if new is not None and old is not None and new!=old and field!='status' and not engine_value_matches(field,old,new):
                            wrong_overwrites.append({'ticker':gt['ticker'],'event_id':event_id,'field':field,'old':old,'new':new})
                versions[event_id]=current
            snapshot_preserved=True
            for e in initial:
                old=db.execute('SELECT payload FROM event_version WHERE event_id=? AND version=?',(e['event_id'],e['version'])).fetchone()
                snapshot_preserved &= bool(old and json.loads(old[0])['fields']==e['fields'])
        for s in sweeps:
            for p in s.get('accepted_predictions',[]):
                for field,binding in p.get('field_evidence',{}).items():
                    published=binding.get('source_published_at')
                    if not published or published[:10]>s['cutoff'][:10]:all_violations.append({'ticker':gt['ticker'],'cutoff':s['cutoff'],'field':field,'published':published})
        # Runtime source snapshots reveal filing dates; they never get fed back
        # as answer URLs or ground-truth dates to the live search.
        date_audit=[]
        cik=(data['policy'].get('issuers',{}).get(gt['ticker'],{}).get('cik') if 'policy' in data else None)
        if not cik:
            config=read(ROOT/'config/ca-daily-small-v1/policy.json');cik=config['issuers'][gt['ticker']]['cik']
        profile=snapshots.url_base(folder/'source-cache',f'https://data.sec.gov/submissions/CIK{int(cik):010d}.json').with_suffix('.body')
        if profile.exists():
            filings=SecAdapter._recent(json.loads(profile.read_bytes()))
            for follow in gt['followup_disclosures']:
                acc=re.search(r'/data/\d+/(\d{18})/',follow['source_url'])
                matched=[f for f in filings if acc and f['accessionNumber'].replace('-','')==acc[1]]
                date_audit.append({'gt_announcement_date':follow['published_date'],'sec_filing_date':matched[0]['filingDate'] if matched else None})
        for key,value in data.get('usage',{}).items():
            if isinstance(value,(int,float)):usage[key]+=value
        rows.append({'ticker':gt['ticker'],'start':gt['start'],'end':gt['end'],'checks':len(sweeps),
                     'final_required_complete':final_ok,'association_confirmed':association_ok,
                     'initial_complete':initial_ok,'event_success':event_success,
                     'eligible_for_completion':bool(gt.get('can_complete_within_window')),
                     'eligible_completed':bool(gt.get('can_complete_within_window') and final_ok),
                     'followup_detected':sum(d['document_found_within_window'] for d in disclosures),
                     'coverage':dict(Counter(s['coverage_state'] for s in sweeps)),
                     'target_event_count':len(final),
                     'target_event_ids_seen':len(chain_ids),'initial_snapshot_preserved':snapshot_preserved,
                     'initial_fields':initial[0]['fields'] if len(initial)==1 else None,
                     'final_fields':final[0]['fields'] if len(final)==1 else None,
                     'downstream_ready':final[0].get('downstream_ready') if len(final)==1 else False,
                     'review_status':final[0].get('review_status') if len(final)==1 else None,
                     'disclosures':disclosures,'updates':updates,'source_date_audit':date_audit})
    disclosures=[d for r in rows for d in r['disclosures']];updates=[u for r in rows for u in r['updates']]
    events=len(rows)
    completed=sum(r['final_required_complete'] for r in rows)
    event_success=sum(r['event_success'] for r in rows)
    eligible=sum(bool(r.get('eligible_for_completion')) for r in rows)
    eligible_completed=sum(bool(r.get('eligible_completed')) for r in rows)
    return {'kind':'LIVE_DAILY_GT_WINDOW_SCORE',
        'score_window':'Lifecycle event start/end windows; candidate GT is used for shadow validation' if lifecycle_gt else 'Original frozen lifecycle start/end, even if later diagnostic checks exist',
        'gt_status':gt_status,'gt_path':gt_path,'source_reviewed_events':len(expected),
        'source_reviewed_not_run':missing_runs,
        'events':events,'daily_checks':sum(r['checks'] for r in rows),
        'initial_complete':sum(bool(r.get('initial_complete')) for r in rows),
        'completed':completed,'completion_rate':completed/events if events else None,
        'event_success':event_success,'event_success_rate':event_success/events if events else None,
        'eligible_for_completion':eligible,'eligible_completed':eligible_completed,
        'eligible_completion_rate':eligible_completed/eligible if eligible else None,
        'followup_documents_found':sum(d['document_found_within_window'] for d in disclosures),'followup_documents_expected':len(disclosures),
        'followup_detected':sum(r['followup_detected'] for r in rows),
        'fields_observed':sum(u['observed_at'] is not None for u in updates),'fields_applied':sum(u['applied_at'] is not None for u in updates),'fields_expected':len(updates),
        'update_delay_days':[u['delay_days'] for u in updates if u['delay_days'] is not None],
        'wrong_overwrites':wrong_overwrites,'future_evidence_violations':all_violations,
        'historical_snapshots_preserved':all(r['initial_snapshot_preserved'] for r in rows),
        'association_confirmed':sum(r['association_confirmed'] for r in rows),
        'duplicate_target_events':sum(max(0,r['target_event_ids_seen']-1) for r in rows),
        'downstream_ready':sum(bool(r['downstream_ready']) for r in rows),
        'source_coverage':dict(coverage),'model_health':dict(health),'usage':dict(usage),'rows':rows}

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--run-name',default='daily-small-v10');parser.add_argument('--out',default='reports/ca-daily-live-20261222/final')
    parser.add_argument('--lifecycle-gt',type=Path,default=None)
    parser.add_argument('--all-source-reviewed',action='store_true')
    parser.add_argument('--allow-review-candidate',action='store_true')
    args=parser.parse_args()
    run=ROOT/'runs'/args.run_name;out=ROOT/args.out;out.mkdir(parents=True,exist_ok=True)
    if args.lifecycle_gt:
        life_doc=read(args.lifecycle_gt)
        if 'candidate' in str(life_doc.get('dataset_status') or '').lower() and not args.allow_review_candidate:
            parser.error('candidate GT requires --allow-review-candidate for shadow evaluation')
        freeze={'freeze_id':'review_candidate_not_frozen' if 'candidate' in str(life_doc.get('dataset_status') or '').lower() else str(life_doc.get('dataset_status') or ''),
                'inventory':[]}
    else:
        freeze=verify(ROOT)
    manifest=read(run/'manifest.json')
    for rel,expected in manifest['code_sha256'].items():assert hashlib.sha256((ROOT/rel).read_bytes()).hexdigest()==expected,rel
    result=evaluate(run,lifecycle_gt=args.lifecycle_gt,all_source_reviewed=args.all_source_reviewed)
    result['freeze_id']=freeze['freeze_id'];result['frozen_files_verified']=len(freeze['inventory'])
    (out/'result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result,ensure_ascii=False,indent=2))
