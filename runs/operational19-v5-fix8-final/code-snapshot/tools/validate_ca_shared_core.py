"""No-network regression plus independent-day and chronological BGSF document replay."""
import argparse,contextlib,hashlib,io,json,time,unittest,tempfile
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from d2d.ca_official_discovery import ReplayDiscovery
from d2d.ca_workflow import connect,run_sweep,latest_events
from d2d.ca_workflow_extract import extract_documents
from d2d.ca_validation_v4 import evaluate_search,evaluate_tracking
from tools.freeze_ca_gt import verify

PATTERNS=('test_ca_shared_search_core.py','test_ca_workflow_v3.py','test_ca_blind_workflow.py','test_research_agent.py','test_research_resolution.py','test_issuer_registry.py','test_issuer_publication_date.py','test_ca_gt_freeze.py','test_ca_validation_v4.py','test_holdout_discovery_fixes.py','test_discovery_repair.py','test_q4.py')
def main():
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True);a=p.parse_args();started=time.monotonic()
    m=verify(ROOT);suite=unittest.TestSuite()
    for pattern in PATTERNS:suite.addTests(unittest.defaultTestLoader.discover(str(ROOT/'tests'),pattern=pattern))
    # Only the symbolic-link-specific test needs Windows developer/admin rights.
    # Keep reference-file and SQLite isolation covered by shared-core tests.
    symlink_unavailable=False
    with tempfile.TemporaryDirectory() as directory:
        target=Path(directory)/'target';target.write_text('probe')
        try:(Path(directory)/'alias').symlink_to(target)
        except OSError as exc:
            if getattr(exc,'winerror',None)==1314:symlink_unavailable=True
            else:raise
    def cases(items):
        for item in items:
            if isinstance(item,unittest.TestSuite):yield from cases(item)
            else:yield item
    if symlink_unavailable:
        for case in cases(suite):
            if case.id().endswith('test_live_reader_blocks_reference_files_other_runs_and_sqlite_aliases'):
                name=case._testMethodName
                setattr(case,name,unittest.skip('WinError 1314: symbolic-link privilege unavailable')(getattr(case,name)))
    log=io.StringIO()
    with contextlib.redirect_stdout(log),contextlib.redirect_stderr(log):result=unittest.TextTestRunner(stream=log,verbosity=1).run(suite)
    policy=json.loads((ROOT/'data/ca-workflow-v3/official-policy.example.json').read_text(encoding='utf-8'))
    adapter=ReplayDiscovery(ROOT/'data/ca-workflow-v3/fixtures/manifest.json');extract=lambda **kw:extract_documents(**kw,policy=policy)
    independent=[]
    for day in ('2025-09-11','2025-09-16'):
        db=connect(':memory:');docs,checks=adapter.discover('BGSF',day,day,policy)
        sweep=run_sweep(db,ticker='BGSF',cutoff=day,documents=docs,checks=checks,policy=policy,extractor=extract)
        sweep['run_mode']='official_document_replay';independent.append(sweep);db.close()
    db=connect(':memory:');sweeps=[]
    for number in range(11,17):
        day=f'2025-09-{number:02d}';docs,checks=adapter.discover('BGSF','2025-09-11',day,policy)
        sweep=run_sweep(db,ticker='BGSF',cutoff=day,documents=docs,checks=checks,policy=policy,extractor=extract)
        sweep['run_mode']='official_document_replay';sweeps.append(sweep)
    gt=json.loads((ROOT/m['announcement_gt']).read_text(encoding='utf-8'))
    life=json.loads((ROOT/m['lifecycle_gt']).read_text(encoding='utf-8'))
    refs=[r for r in gt['references'] if r['ticker']=='BGSF'];cases=[c for c in life['events'] if c['ticker']=='BGSF']
    search=evaluate_search(refs,independent,frozen_accepted=True);tracking=evaluate_tracking(cases,sweeps,frozen_accepted=True)
    snapshots_ok=all('ex_date' not in s['events_as_of'][0]['fields'] for s in sweeps[:-1]) and sweeps[-1]['events_as_of'][0]['fields'].get('ex_date')=='2025-10-01'
    groups=[r['completeness_group'] for r in search['rows']]
    passed=result.wasSuccessful() and groups==['B','A'] and snapshots_ok and tracking['followup_detected']==1
    output=dict(status='PASS' if passed else 'FAIL',freeze_id=m['freeze_id'],tests=result.testsRun,skipped=len(result.skipped),failures=len(result.failures),errors=len(result.errors),
        elapsed_seconds=round(time.monotonic()-started,3),platform_skips=[(str(test),reason) for test,reason in result.skipped],announcement_groups=groups,announcement=search,followup=tracking,historical_snapshot_isolation=snapshots_ok,
        runtime_sweeps=sweeps,independent_sweeps=independent,model_calls=0,model_tokens=0,
        scope='No-network tests plus pinned BGSF document replay, not full-suite or live end-to-end discovery performance.')
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(output,ensure_ascii=False,indent=2),encoding='utf-8');a.out.with_suffix('.log').write_text(log.getvalue(),encoding='utf-8')
    db.close();print(json.dumps({k:output[k] for k in ('status','tests','skipped','failures','errors','elapsed_seconds','announcement_groups','historical_snapshot_isolation','model_calls')},ensure_ascii=False))
    if not passed:print(log.getvalue());raise SystemExit(1)
if __name__=='__main__':main()
