import unittest
from unittest.mock import patch
from d2d.ca_runtime_reextract import repair_predictions_from_case
class BuybackBoundaryTests(unittest.TestCase):
 def repair(self,text,stage='execution',day='2026-10-30'):
  pred={'action_type':'BUYBACK_OR_TENDER','fields':{'event_stage':stage}}
  case={'action_type':'BUYBACK_OR_TENDER','documents':[{'url':'https://www.sec.gov/Archives/test','sha256':'a'*64,'publication_date':day}]}
  with patch('d2d.ca_runtime_reextract.pinned_text',return_value=text):
   result,audit=repair_predictions_from_case(pred,case,'unused',start='2026-10-30',cutoff='2026-10-30')
  return result[0],audit
 def test_total_row_not_monthly_average(self):
  text='Total Number of Shares Purchased Average Price Paid per Share Total Number of Shares Purchased as Part of Publicly Announced Plans August 10 $ 8.00 10 Total 20 $ 9.00 20'
  p,a=self.repair(text);self.assertEqual(p['fields']['buyback_price'],'$9.00 per share');self.assertIn('Total 20 $ 9.00 20',p['quotes']['buyback_price']);self.assertTrue(a)
 def test_no_invented_total_when_only_monthly_values(self):
  p,_=self.repair('Total Number of Shares Purchased Average Price Paid per Share January 10 $ 8.00 10 Total 20 20');self.assertNotIn('buyback_price',p['fields'])
 def test_authorization_cannot_borrow_execution_table(self):
  p,_=self.repair('Total Number of Shares Purchased Average Price Paid per Share Total 20 $ 9.00 20','authorization');self.assertNotIn('buyback_price',p['fields'])
 def test_future_document_rejected(self):
  p,a=self.repair('Stock Purchase Agreement. The Company desires to repurchase from the Selling Stockholder 20 shares of Common Stock at a price of $9.00 per Share.',day='2026-10-31');self.assertNotIn('buyback_price',p['fields']);self.assertFalse(a)
if __name__=='__main__':unittest.main()
