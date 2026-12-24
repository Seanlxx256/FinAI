import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from tools.restore_ca_required_gt import BUYBACK_IDS,OTHER_IDS,PARENT,OUTPUT,build
from d2d.hashing import sha256_text_matches

ROOT=Path(__file__).resolve().parents[1]
def read(p):return json.loads(p.read_text(encoding='utf-8'))


class RequiredRestorationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.parent=read(ROOT/PARENT);cls.gt=read(ROOT/OUTPUT)
        cls.old={r['reference_id']:r for r in cls.parent['references']}
        cls.new={r['reference_id']:r for r in cls.gt['references']}
        cls.report=read(ROOT/'reports/ca-gt74/review-03.json')

    def test_17_records_34_fields_restored_and_required_preserved(self):
        self.assertEqual(len(BUYBACK_IDS),17)
        for rid in BUYBACK_IDS:
            old,new=self.old[rid],self.new[rid]
            self.assertEqual(old['engine_required_fields'],new['engine_required_fields'])
            self.assertEqual(old['same_day_fields']['event_date'],new['same_day_fields']['event_date'])
            self.assertEqual(old['review_status'],new['review_status'])
            for container in ('same_day_fields','engine_fields','cumulative_fields'):
                for name in ('buyback_price','buyback_ratio'):
                    self.assertIsNone(new[container][name]['value'])
                    self.assertEqual(new[container][name]['status'],'NOT_DISCLOSED_AT_ANNOUNCEMENT')

    def test_no_wrong_old_values_restored(self):
        self.assertIsNone(self.new['CA-buyback_or_tender-04']['same_day_fields']['buyback_price']['value'])
        self.assertIsNone(self.new['CA-buyback_or_tender-19']['same_day_fields']['buyback_ratio']['value'])
        self.assertIsNone(self.new['CA-buyback_or_tender-19']['same_day_fields']['buyback_price']['value'])

    def test_11_references_remain_applicable_with_missing_fields_not_disclosed(self):
        rows={r['root_reference_id']:r for r in self.report['rows']}
        for rid in OTHER_IDS:
            ref=self.new[rid]
            self.assertTrue(ref['engine_applicable'])
            self.assertNotEqual(ref.get('price_adjustment_scorable'),False)
            for key in rows[rid]['original_missing']:
                self.assertIn(key,ref['engine_required_fields'])
                self.assertIsNone(ref['same_day_fields'][key]['value'])
                self.assertEqual(ref['same_day_fields'][key]['status'],'NOT_DISCLOSED_AT_ANNOUNCEMENT')

    def test_other_nodes_untouched_and_parent_hash_preserved(self):
        self.assertEqual(len(self.new),221)
        self.assertTrue(sha256_text_matches(ROOT/PARENT, self.gt['parent_gt_sha256']))
        for rid,old in self.old.items():
            if rid not in set(BUYBACK_IDS+OTHER_IDS):self.assertEqual(old,self.new[rid])

    def test_counts_and_reopened_lifecycle_queue(self):
        self.assertEqual(self.report['counts'],{'OPEN_REVIEW':64,'RESOLVED_ORIGINAL_GAPS':8,'TERMINATED_WITHOUT_COMPLETION':2})
        self.assertIsNone(self.report['agent_accuracy'])
        queue=read(ROOT/'data/ca-gt74/followup-queue-03.json')['rows']
        lifecycle=read(ROOT/'data/ca-lifecycle-groundtruth-v1.2-required-restored-03.json')['events']
        for rid in BUYBACK_IDS:
            row=next(r for r in queue if r['root_reference_id']==rid)
            self.assertEqual(row['state'],'OPEN_FOLLOWUP');self.assertIsNone(row['stop_date'])
            self.assertEqual(set(row['pending_fields']),{'buyback_price','buyback_ratio'})
            event=next(e for e in lifecycle if e['event_key']==self.new[rid]['economic_event_id'])
            self.assertFalse(event['required_gap_completion_in_reviewed_sources'])
            self.assertEqual(event['tracking_state'],'WAITING_FOR_OFFICIAL_EXECUTION_DISCLOSURE')
        for rid in OTHER_IDS:
            event=next(e for e in lifecycle if e['event_key']==self.new[rid]['economic_event_id'])
            self.assertEqual(event['tracking_state'],'WAITING_FOR_OFFICIAL_REQUIRED_FIELD_DISCLOSURE')
            self.assertFalse(event['required_gap_completion_in_reviewed_sources'])

    def test_logical_change_audit_is_exact(self):
        audit=read(ROOT/'reports/ca-gt74/required-restoration-03.json')
        self.assertEqual(audit['buyback_logical_field_changes'],34)
        logical=[r for r in audit['logical_field_changes'] if r['reference_id'] in BUYBACK_IDS]
        self.assertEqual(len(logical),34)
        self.assertEqual(len({(r['reference_id'],r['field']) for r in logical}),34)
        self.assertTrue(all(c['old']['status']=='NOT_APPLICABLE' and c['new']['status']=='NOT_DISCLOSED_AT_ANNOUNCEMENT' for c in logical))


if __name__=='__main__':unittest.main()
