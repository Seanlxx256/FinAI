from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
from score_research_outcomes import matches

class ResearchScoreTests(unittest.TestCase):
    def test_amount_and_dates_must_belong_to_each_original_event(self):
        ref=dict(ticker='XYZ',event_id='a',event_type='cash_dividend',disclosed_on='2031-01-05',url='u',
                 terms=dict(amount_per_installment=['1','2'],currency='USD'),
                 dates=dict(record_date=['2031-01-08','2031-02-08'],pay_date=['2031-01-15','2031-02-15']))
        def event(amount,month):
            return {'component':'regular','issues':[],'fields':{k:{'value':v} for k,v in
                    dict(amount=amount,currency='USD',record_date='2031-'+month+'-08',pay_date='2031-'+month+'-15').items()}}
        a,b=event('1','01'),event('2','02')
        doc=dict(url='u',sha256='h',publication_date=ref['disclosed_on'],rule_events=[a,b],model_events=[])
        def get():return matches([ref],[dict(ticker='XYZ',documents=[doc])],['2031-01-01','2031-01-31'])
        self.assertEqual(get()['same_publication_four_terms'],1)
        b['fields'].pop('currency')
        self.assertEqual((get()['same_publication_three_terms'],get()['same_publication_four_terms']),(1,0))
        b['fields']['pay_date']=a['fields']['pay_date']
        self.assertEqual(get()['same_publication_three_terms'],0)
        self.assertIsNone(get()['accuracy'])
