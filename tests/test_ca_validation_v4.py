import copy,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from d2d.ca_validation_v4 import evaluate_search,evaluate_tracking,event_day_references
from d2d.ca_search_completion import combine_receipts
from d2d.ca_official_discovery import OfficialDiscovery,make_document,receipt
from d2d.ca_official_policy import available_as_of
from d2d.ca_workflow import connect,run_sweep
from tools.build_ca_test_splits import build

ROOT=Path(__file__).resolve().parents[1]
def reference():
    p=json.loads((ROOT/'data/ca-gt-frozen-current.json').read_text(encoding='utf-8'))
    g=json.loads((ROOT/p['announcement_gt']).read_text(encoding='utf-8'))
    return copy.deepcopy(next(r for r in g['references'] if r['reference_id']=='CA-special-cash-01-update-20250916'))
def prediction(ref,**extra):
    return dict(action_type=ref['action_type'],fields={**{k:v['value'] for k,v in ref['engine_fields'].items() if v.get('value') is not None},**extra})
def result(ref,predictions):return dict(ticker=ref['ticker'],cutoff=ref['announcement_date'],accepted_predictions=predictions,coverage_state='COMPLETE')

class SearchTests(unittest.TestCase):
    def test_frozen_acceptance_does_not_promote_source_review(self):
        r=reference();r['review_status']='inherited_unreviewed'
        self.assertEqual(evaluate_search([r],[result(r,[prediction(r)])])['score']['evaluated'],0)
        scored=evaluate_search([r],[result(r,[prediction(r)])],frozen_accepted=True)
        self.assertEqual(scored['score']['A'],1);self.assertEqual(r['review_status'],'inherited_unreviewed')
    def test_same_day_official_announcements_merge_expected_and_predictions(self):
        full=reference();a=copy.deepcopy(full);b=copy.deepcopy(full);b['reference_id']+='-supplement'
        a['engine_fields']['ex_date']={'value':None,'status':'NOT_DISCLOSED_AT_ANNOUNCEMENT'};a['same_day_fields']=copy.deepcopy(a['engine_fields'])
        p=prediction(full,record_date='2025-09-23');q=copy.deepcopy(p);q['fields']={'record_date':'2025-09-23','ex_date':p['fields'].pop('ex_date')}
        score=evaluate_search([a,b],[result(a,[p,q])],frozen_accepted=True)
        self.assertEqual(score['raw_reference_count'],2);self.assertEqual(score['score']['A'],1)
    def test_no_gt_hit_based_candidate_selection(self):
        r=reference();score=evaluate_search([r],[result(r,[prediction(r),{'action_type':r['action_type'],'fields':{}}])],frozen_accepted=True)
        self.assertEqual(score['score']['C'],1);self.assertEqual(score['failure_reasons'],{'EVENT_ASSOCIATION_AMBIGUOUS':1})
    def test_unresolved_gt_is_not_vacuously_a_pass(self):
        r=reference();r['same_day_fields']['ex_date']={'value':None,'status':'UNRESOLVED'}
        score=evaluate_search([r],[result(r,[prediction(r)])],frozen_accepted=True)
        self.assertEqual(score['score']['evaluated'],0);self.assertEqual(score['pending_gt_review'],1)
    def test_missing_runs_and_duplicate_attempts_are_explicit(self):
        r=reference();run=result(r,[prediction(r)])
        self.assertEqual(evaluate_search([r],[],frozen_accepted=True)['not_run_count'],1)
        with self.assertRaisesRegex(ValueError,'Duplicate search run'):evaluate_search([r],[run,run],frozen_accepted=True)

class SplitTests(unittest.TestCase):
    def test_event_disjoint_splits_and_gt_free_runtime_jobs(self):
        with tempfile.TemporaryDirectory() as tmp:
            m=build(ROOT,tmp);s=m['splits'];self.assertEqual(s['full']['reference_count'],210)
            self.assertFalse(set(s['development']['event_ids'])&set(s['holdout']['event_ids']))
            self.assertTrue(set(m['daily_small_event_ids'])<=set(s['development']['event_ids']))
            self.assertEqual(len(m['daily_small_event_ids']),12)
            jobs=json.loads((Path(tmp)/'regression-runtime-jobs.json').read_text(encoding='utf-8'))
            self.assertTrue(all(set(j)=={'ticker','date'} for j in jobs['jobs']))
if __name__=='__main__':unittest.main()
