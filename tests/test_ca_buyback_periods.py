import unittest
from d2d.ca_buyback_periods import execution_period_predictions,clear_unbound_aggregate
class PeriodTests(unittest.TestCase):
 def setUp(self):
  self.p={'action_type':'BUYBACK_OR_TENDER','fields':{'event_stage':'execution','buyback_ratio':'0.1','buyback_price':'$4.20 per share'}}
  self.doc={'url':'https://www.sec.gov/Archives/test','sha256':'a'*64,'publication_date':'2026-08-27','text':'Total Number of Shares Purchased (1) Average Price Paid per Share (2) June 1 - 30, 2026 357,254 $ 8.74 357,254 July 1 - 31, 2026 441,858 $ 10.14 441,858 Total 799,112 799,112'}
 def test_prices_keep_their_own_period(self):
  r,a=execution_period_predictions(self.p,[self.doc],'2026-08-27');self.assertEqual(len(r),2);self.assertEqual(r[0]['fields']['execution_period'],{'start':'2026-06-01','end':'2026-06-30'});self.assertEqual(r[0]['fields']['buyback_price'],'$8.74 per share');self.assertEqual(r[1]['fields']['buyback_price'],'$10.14 per share');self.assertIsNone(r[0]['fields']['buyback_ratio'])
 def test_total_must_reconcile(self):
  d={**self.doc,'text':self.doc['text'].replace('Total 799,112','Total 799,111')};self.assertFalse(execution_period_predictions(self.p,[d],'2026-08-27')[0])
 def test_authorization_cannot_borrow_period_prices(self):
  p={**self.p,'fields':{**self.p['fields'],'event_stage':'authorization'}};self.assertFalse(execution_period_predictions(p,[self.doc],'2026-08-27')[0])
 def test_explicit_aggregate_stays_primary(self):
  d={**self.doc,'text':self.doc['text'].replace('Total 799,112 799,112','Total 799,112 $ 9.51 799,112')};self.assertFalse(execution_period_predictions(self.p,[d],'2026-08-27')[0])
 def test_future_document_rejected(self):
  d={**self.doc,'publication_date':'2026-08-28'};self.assertFalse(execution_period_predictions(self.p,[d],'2026-08-27')[0])
 def test_unbound_aggregate_cleared_with_audit(self):
  periods,_=execution_period_predictions(self.p,[self.doc],'2026-08-27');p,a=clear_unbound_aggregate(self.p,[self.doc],periods);self.assertIsNone(p['fields']['buyback_price']);self.assertEqual(p['field_status']['buyback_price'],'UNRESOLVED');self.assertEqual(p['case_state'],'human_review_required');self.assertEqual(a[0]['changes']['buyback_price']['old'],'$4.20 per share')
 def test_conflicting_same_period_prices_not_selected(self):
  d={**self.doc,'text':self.doc['text'].replace('$ 8.74','$ 8.75')};r,a=execution_period_predictions(self.p,[self.doc,d],'2026-08-27');self.assertEqual(len(r),1);self.assertEqual(r[0]['fields']['execution_period']['start'],'2026-07-01');self.assertTrue(any(x['function']=='execution_period_conflict' for x in a))
if __name__=='__main__':unittest.main()
