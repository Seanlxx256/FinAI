import copy
import hashlib
import json
from pathlib import Path
import unittest

from tools.revise_ca_temporal_gt import extension_plan, missing
from d2d.ca_workflow_evaluation import evaluate_announcements

ROOT=Path(__file__).resolve().parents[1]


class TemporalGTRevisionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.gt=json.loads((ROOT/'data/ca-announcement-groundtruth-v3-review.json').read_text(encoding='utf-8'))
        cls.refs={r['reference_id']:r for r in cls.gt['references']}
        cls.plan=json.loads((ROOT/'data/ca-gt-followup-extension-plan.json').read_text(encoding='utf-8'))

    def test_original_and_excluded_field_answers_are_preserved(self):
        self.assertEqual(hashlib.sha256((ROOT/self.gt['source_gt']).read_bytes()).hexdigest(),self.gt['source_gt_sha256'])
        original=json.loads((ROOT/'data/ca-workflow-v3/gt-revisions/before-temporal-followup-01.json').read_text(encoding='utf-8'))
        for old in original['references']:
            if old['action_type'] in {'DELISTING','TRADING_SUSPENSION'}:
                self.assertEqual(self.refs[old['reference_id']]['same_day_fields'],old['same_day_fields'])

    def test_unique_nodes_and_consistent_counts(self):
        self.assertEqual(len(self.refs),203)
        self.assertEqual(sum(r['review_status']=='source_reviewed' for r in self.refs.values()),8)
        self.assertEqual(self.gt['pending_gt_review'],175)
        self.assertEqual(sum(self.plan['counts'].values()),self.plan['root_events'])

    def test_no_explicit_future_evidence_in_dated_payloads(self):
        for ref in self.refs.values():
            for container in ('same_day_fields','engine_fields','cumulative_fields'):
                for key,item in ref.get(container,{}).items():
                    if item.get('source_date'):
                        self.assertLessEqual(item['source_date'],ref['announcement_date'],(ref['reference_id'],key,container))

    def test_split_nodes_have_b_a_expected_labels_without_backfilling(self):
        for root,date in [('CA-special-cash-10','2024-03-15'),('CA-special-cash-11','2024-08-26')]:
            first=self.refs[root];second=self.refs[root+'-update-'+date.replace('-','')]
            self.assertIsNone(first['same_day_fields']['ex_date']['value'])
            self.assertEqual(first['economic_event_id'],second['economic_event_id'])
            runs=[]
            for ref in (first,second):
                runs.append(dict(ticker=ref['ticker'],cutoff=ref['announcement_date'],accepted_predictions=[dict(action_type=ref['action_type'],fields={k:v['value'] for k,v in ref['same_day_fields'].items() if v['value'] is not None},field_status={k:v['status'] for k,v in ref['same_day_fields'].items()})]))
            scored=evaluate_announcements([first,second],runs)
            self.assertEqual([r['completeness_group'] for r in scored['rows']],['B','A'])

    def test_abio_estimate_final_and_acceptance_filing_dates_differ(self):
        first=self.refs['CA-special-cash-11'];second=self.refs['CA-special-cash-11-update-20240826']
        self.assertEqual(first['same_day_fields']['amount_per_share']['value'],'1.59')
        self.assertEqual(first['same_day_fields']['amount_per_share']['value_qualifier'],'estimated')
        self.assertEqual(second['same_day_fields']['amount_per_share']['value'],'1.613')
        self.assertEqual(second['sec_filing_date'],'2024-08-27')
        self.assertTrue(second['sec_accepted_at'].startswith('2024-08-26'))

    def test_undated_history_leads_do_not_close_chains(self):
        hbia=self.refs['CA-stock_split_reverse-05']
        self.assertIsNone(hbia['same_day_fields']['ex_date']['value'])
        self.assertIsNone(hbia['undated_followup_leads'][0]['publication_date'])
        for ticker in ('HBIA','TCPC','BAC','WDC','YUMC'):
            row=next(r for r in self.plan['rows'] if r['ticker']==ticker)
            self.assertEqual(row['state'],'OPEN_FOLLOWUP')

    def test_disclosed_formula_is_not_marked_not_disclosed(self):
        for key,term in [('CA-merger-02','cash_term'),('CA-merger-06','cash_term'),('CA-merger-14','stock_term')]:
            item=self.refs[key]['same_day_fields'][term]
            self.assertEqual(item['status'],'UNRESOLVED')
            self.assertTrue(item['disclosed_terms'])
        self.assertEqual(self.refs['CA-merger-03']['same_day_fields']['cash_term']['status'],'NOT_APPLICABLE')

    def test_stop_after_first_complete_node_and_skip_complete_initial(self):
        first=copy.deepcopy(self.refs['CA-special-cash-10'])
        complete=copy.deepcopy(self.refs['CA-special-cash-10-update-20240315'])
        later=copy.deepcopy(complete);later.update(reference_id='unnecessary-later',announcement_date='2024-04-01')
        plan=extension_plan([first,complete,later],[],'2024-12-31')['rows'][0]
        self.assertEqual(plan['stop_date'],'2024-03-15')
        self.assertEqual(plan['retained_followup_reference_ids'],[complete['reference_id']])
        first['same_day_fields']=copy.deepcopy(complete['same_day_fields'])
        self.assertEqual(missing(first),[])
        plan=extension_plan([first,complete,later],[],'2024-12-31')['rows'][0]
        self.assertEqual(plan['state'],'NO_EXTENSION_REQUIRED')
        self.assertEqual(plan['retained_followup_reference_ids'],[])

    def test_not_run_is_separate_from_failure_or_pass(self):
        ref=self.refs['CA-special-cash-10']
        score=evaluate_announcements([ref],[])
        self.assertEqual(score['source_reviewed_not_run'],1)
        self.assertEqual(score['score']['evaluated'],0)
        self.assertIsNone(score['score']['accuracy'])


if __name__=='__main__':unittest.main()
