import unittest
from d2d.ca_regular_cash_reextract import extract_regular_cash_fields
from d2d.ca_source_reextract import extract_special_cash
from d2d.ca_merger_context_reextract import repair_merger_context
from d2d.us_discovery import _ArchiveNavigation
class RemainingBoundaryTests(unittest.TestCase):
 def test_archive_controls_are_not_announcements(self):
  n=_ArchiveNavigation('https://issuer.test/')
  n.feed('<a href="/news-releases?l=100">100</a><a href="/news-releases?o=10">Next</a><a href="/news-releases?item=123">Dividend</a>')
  self.assertIn('https://issuer.test/news-releases?l=100',n.pages);self.assertIn('https://issuer.test/news-releases?o=10',n.pages);self.assertNotIn('https://issuer.test/news-releases?item=123',n.pages);self.assertEqual(n.page_sizes,[(100,'https://issuer.test/news-releases?l=100')])
 def test_external_pagination_not_followed(self):
  n=_ArchiveNavigation('https://issuer.test/');n.feed('<a href="https://unrelated.test/news-releases?l=100">100</a>');self.assertFalse(n.pages);self.assertFalse(n.page_sizes)
 def test_regular_increase_uses_new_amount(self):
  f,q,b,s=extract_regular_cash_fields('Quarterly cash dividend from $1.10 per share to $1.20 per share payable on February 16, 2027 to shareholders of record as of January 15, 2027.');self.assertEqual(f['amount_per_share'],'1.20');self.assertEqual(f['ex_date'],'2027-01-15')
 def test_common_and_preferred_dates_do_not_mix(self):
  f,q,b,s=extract_regular_cash_fields('A quarterly cash dividend of $15.00 per share on our preferred stock and a quarterly cash dividend of $0.20 per share on our Class A common stock. The preferred dividend is payable on November 15, 2026 to stockholders of record on November 1, 2026. The common stock dividend is payable on December 14, 2026 to stockholders of record for each class as of December 7, 2026.');self.assertEqual(f['amount_per_share'],'0.20');self.assertEqual(f['payment_date'],'2026-12-14');self.assertEqual(f['record_date'],'2026-12-07');self.assertIn('December 7',q['record_date'])
 def test_split_record_does_not_supply_cash_exdate(self):
  f,q,b,s=extract_regular_cash_fields('A stock split for holders of record on August 17, 2026. A quarterly cash dividend of $0.20 per share will be payable on October 9, 2026 to shareholders of record on September 22, 2026.');self.assertEqual(f['ex_date'],'2026-09-22')
 def test_eps_not_dividend(self):
  f,q,b,s=extract_regular_cash_fields('Earnings were $4.20 per share. No distribution was declared.');self.assertNotIn('amount_per_share',f)
 def test_reversed_special_amount(self):
  f,q,b,s=extract_special_cash('Update regarding our $2.50 per share special cash dividend.');self.assertEqual(f['amount_per_share'],'2.50');self.assertEqual(f['currency'],'USD')
 def test_regular_not_special(self):
  self.assertNotIn('amount_per_share',extract_special_cash('Our $2.50 per share quarterly dividend.')[0])
 def test_alias_requires_explicit_source(self):
  pred={'action_type':'MERGER_AND_ACQUISITION','fields':{'acquirer_identity':'Harbor'}};doc=dict(url='https://www.sec.gov/Archives/test',sha256='a'*64,publication_date='2026-01-02',text='Example Bancorp, Inc. (“Harbor”) announces a merger.');p,a=repair_merger_context(pred,[doc],'2026-01-02');self.assertEqual(p['fields']['acquirer_identity'],'Example Bancorp, Inc.');self.assertTrue(a)
 def test_signing_date_needs_merger_role(self):
  pred={'action_type':'MERGER_AND_ACQUISITION','fields':{'event_dates':{'announcement_date':'2026-01-01'}}};doc=dict(url='x',sha256='a',publication_date='2026-01-02',text='On January 2, 2026 the Company entered into a purchase agreement.');p,a=repair_merger_context(pred,[doc],'2026-01-02');self.assertEqual(p,pred);self.assertFalse(a)
 def test_receiving_security_and_currency_roles(self):
  pred={'action_type':'MERGER_AND_ACQUISITION','fields':{'acquirer_identity':'Harbor','receiving_security':'Harbor','receiving_currency':'COMPANY COMMON STOCK','stock_term':'0.5'}}
  doc=dict(url='x',sha256='a',publication_date='2026-01-02',text='Example Bancorp, Inc. (“Harbor”) (Nasdaq: EXMP) announces a merger.')
  p,a=repair_merger_context(pred,[doc],'2026-01-02');self.assertEqual(p['fields']['receiving_security'],'Example Bancorp, Inc.');self.assertEqual(p['fields']['receiving_currency'],'USD');self.assertEqual(p['field_status']['receiving_currency'],'DERIVED')
 def test_valid_currency_not_replaced(self):
  pred={'action_type':'MERGER_AND_ACQUISITION','fields':{'receiving_security':'Example Corp.','receiving_currency':'EUR','stock_term':'0.5'}}
  doc=dict(url='x',sha256='a',publication_date='2026-01-02',text='Example Corp. (Nasdaq: EXMP) announces a merger.')
  p,a=repair_merger_context(pred,[doc],'2026-01-02');self.assertEqual(p['fields']['receiving_currency'],'EUR')
 def test_another_issuers_listing_cannot_supply_currency(self):
  pred={'action_type':'MERGER_AND_ACQUISITION','fields':{'receiving_security':'Example Corp.','receiving_currency':'COMMON STOCK','stock_term':'0.5'}}
  doc=dict(url='x',sha256='a',publication_date='2026-01-02',text='Another Corp. (Nasdaq: ANTH) announces a merger.')
  p,a=repair_merger_context(pred,[doc],'2026-01-02');self.assertEqual(p['fields']['receiving_currency'],'COMMON STOCK');self.assertFalse(a)
if __name__=='__main__':unittest.main()
