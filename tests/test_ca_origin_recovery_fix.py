import unittest
from unittest.mock import patch,Mock
from datetime import date
from d2d.issuer_origin import pinned_origins,_DECLARED_SITE
from d2d.ca_origin_recovery import recover_empty_capture
class OriginRecoveryTests(unittest.TestCase):
 def origins(self,text,size=4_000_000,filing=True):
  url='https://www.sec.gov/Archives/issuer/report.htm';spec={'url':url};ref={'url':'https://data.sec.gov/submissions/CIK1.json','sha256':'identity'}
  with patch('d2d.issuer_origin._identity',return_value=({'name':'Example'},ref)),patch('d2d.issuer_origin.profile_option',return_value=None if filing else spec),patch('d2d.issuer_origin.filing_option',return_value=spec if filing else None),patch('d2d.issuer_origin.pinned_pair',return_value=(b'x'*size,{'http_status':200},None)),patch('d2d.issuer_origin.parse_document',return_value={'format':'html','quality_status':'ok','text':text}):
   return pinned_origins('unused',{'ticker':'TEST'},url,'sha',date(2026,1,1))
 def test_unique_ir_site_outranks_corporate_subsite(self):
  sites=self.origins('We maintain an Investor Relations website at https://ir.example.com. Our website at https://www.example.com/sustainability.');self.assertEqual(list(sites),['ir.example.com']);self.assertIn('We maintain',sites['ir.example.com']['quote'])
 def test_conflicting_ir_domains_stay_unconfirmed(self):
  self.assertFalse(self.origins('Our Investor Relations website at https://ir.one.com. Our Investor Relations website at https://ir.two.com.'))
 def test_oversized_annual_filing_stays_rejected(self):
  self.assertFalse(self.origins('Our website at https://example.com.',size=8_000_001))
 def test_profile_size_limit_not_relaxed(self):
  self.assertFalse(self.origins('Our website at https://example.com.',filing=False))
 def test_third_party_website_is_not_issuer_declaration(self):
  self.assertIsNone(_DECLARED_SITE.search('A partner maintains a website at https://other.example.com.'))
 def test_nonempty_capture_does_not_trigger_recovery(self):
  c={'docs':[{'url':'already-read'}]}
  with patch('d2d.ca_origin_recovery.registered_websites') as registered:
   result,home=recover_empty_capture(c,cache='x',sec_fetcher=Mock(),issuer_factory=Mock(),cutoff='2026-01-01',max_docs=12);self.assertIs(result,c);self.assertIsNone(home);registered.assert_not_called()
 def test_future_article_not_relabelled_as_task_day(self):
  c={'docs':[],'report':{'securities':[{}]}};u='https://ir.example.com/release'
  with patch('d2d.ca_origin_recovery.registered_websites',return_value={'ir.example.com':{'home':'https://ir.example.com','source_label':'investor relations website'}}),patch('d2d.ca_origin_recovery._issuer_links_capture',return_value=([{'url':u,'filed':'2026-01-01'}],{'dated_articles':[{'url':u,'published':'2026-01-02'}]})):
   result,home=recover_empty_capture(c,cache='x',sec_fetcher=Mock(),issuer_factory=Mock(),cutoff='2026-01-01',max_docs=12);self.assertFalse(result['docs']);self.assertIsNone(home)
 def test_confirmed_origin_uses_original_q4_path(self):
  c={'docs':[],'report':{'securities':[{}]}};u='https://ir.example.com/release'
  with patch('d2d.ca_origin_recovery.registered_websites',return_value={'ir.example.com':{'home':'https://ir.example.com','source_label':'investor relations website'}}),patch('d2d.ca_origin_recovery._issuer_q4_capture',return_value=([{'url':u,'filed':'2026-01-01'}],[{'url':u,'published':'2026-01-01'}])) as q4,patch('d2d.ca_origin_recovery._issuer_links_capture') as links:
   result,home=recover_empty_capture(c,cache='x',sec_fetcher=Mock(),issuer_factory=Mock(),cutoff='2026-01-01',max_docs=12);self.assertEqual(home,'https://ir.example.com');self.assertEqual(len(result['docs']),1);links.assert_not_called();self.assertEqual(q4.call_args.kwargs['window_days'],0)
if __name__=='__main__':unittest.main()
