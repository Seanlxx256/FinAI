import copy
import unittest
from unittest.mock import patch
from d2d.ca_runtime_reextract import (
    merged_case_documents,
    repair_from_case,
    repair_predictions_from_case,
)

class RuntimeRecoveryTests(unittest.TestCase):
    def pred(self):return dict(action_type='STOCK_OR_BONUS_DIVIDEND',fields={'split_ratio':'25%'},field_status={},field_basis={},quotes={})
    def case(self,day):return {'documents':[dict(url='https://www.sec.gov/a.htm',sha256='a'*64,publication_date=day)]}
    def test_existing_source_rule_is_reused_without_gt(self):
        text='one share of Preferred Stock for each issued and outstanding share of Common Stock'
        with patch('d2d.ca_runtime_reextract.pinned_text',return_value=text):
            out,audit=repair_from_case(self.pred(),self.case('2025-06-30'),'cache',start='2025-06-30',cutoff='2025-06-30')
        self.assertEqual(out['fields']['split_ratio'],'1 preferred share per 1 common share')
        self.assertEqual(audit[0]['function'],'apply_source_reextract')
    def test_future_and_undated_sources_never_read(self):
        for day in ('2025-07-01',None):
            with patch('d2d.ca_runtime_reextract.pinned_text') as reader:
                out,audit=repair_from_case(self.pred(),self.case(day),'cache',start='2025-06-30',cutoff='2025-06-30')
                reader.assert_not_called();self.assertEqual(out,self.pred());self.assertFalse(audit)
    def test_authorization_ratio_and_late_followup_repairs_are_not_imported(self):
        p=dict(action_type='BUYBACK_OR_TENDER',fields={'buyback_ratio':None})
        with patch('d2d.ca_runtime_reextract.pinned_text',return_value='authorized repurchase up to 5%'):
            out,audit=repair_from_case(p,self.case('2025-06-30'),'cache',start='2025-06-30',cutoff='2025-06-30')
        self.assertEqual(out,p);self.assertFalse(audit)
    def test_existing_prediction_is_not_mutated(self):
        p=self.pred()
        with patch('d2d.ca_runtime_reextract.pinned_text',return_value='one share of Preferred Stock for each issued and outstanding share of Common Stock'):
            repair_from_case(p,self.case('2025-06-30'),'cache',start='2025-06-30',cutoff='2025-06-30')
        self.assertEqual(p,self.pred())
    def test_ranked_documents_are_applied_once_not_last_document_wins(self):
        p=dict(action_type='RIGHTS_ISSUE',fields={'subscription_ratio':'1 right per 1 common share','subscription_price':None},field_status={},field_basis={},quotes={})
        docs=[dict(url='https://www.sec.gov/Archives/a/exhibit991pressrelease.htm',sha256='a'*64,publication_date='2025-11-10'),
              dict(url='https://www.sec.gov/Archives/a/exhibit991agreement.htm',sha256='b'*64,publication_date='2025-11-10')]
        texts={
            docs[0]['url']:'Holders will receive one basic subscription right and an over-subscription privilege. The subscription price is to be determined.',
            docs[1]['url']:'Each holder will receive one right per 1 common share at a price of $2.00.'}
        with patch('d2d.ca_runtime_reextract.pinned_text',side_effect=lambda cache,url,sha:texts[url]):
            out,audit=repair_from_case(p,{'documents':docs},'cache',start='2025-11-10',cutoff='2025-11-10')
        self.assertEqual(out['fields']['subscription_ratio'],'one basic right plus over-subscription')
        self.assertEqual(audit[0]['function'],'apply_rights_reextract')
        self.assertIn('pressrelease',audit[0]['source_url'])
    def test_split_repair_rejects_date_before_announcement(self):
        p=dict(action_type='STOCK_SPLIT_REVERSE',fields={'ex_date':'2026-02-02'},field_status={'ex_date':'PRESENT'},field_basis={},quotes={})
        def bad(pred,text):
            out=copy.deepcopy(pred); out['fields']['ex_date']='2025-01-05'
            out['split_reextract']={'fields':['ex_date']}; return out,['ex_date']
        with patch('d2d.ca_runtime_reextract.pinned_text',return_value='reverse stock split'),\
             patch('d2d.ca_runtime_reextract.apply_split_reextract',side_effect=bad):
            out,audit=repair_from_case(p,self.case('2026-01-22'),'cache',start='2026-01-22',cutoff='2026-01-22')
        self.assertEqual(out['fields']['ex_date'],'2026-02-02')
        self.assertNotIn('split_reextract',out)
        self.assertFalse(audit)
    def test_captured_exhibit_omitted_from_family_row_is_available_to_repair(self):
        release=dict(url='https://www.sec.gov/Archives/edgar/earnings.htm',
                     sha256='d'*64,filed='2024-08-01')
        case={'ticker':'INTC','action_type':'REGULAR_CASH_DIVIDEND',
              'documents':[dict(url='https://issuer.example/news',sha256='e'*64,
                                publication_date='2024-08-01')]}
        merged=merged_case_documents(case,[release])
        self.assertEqual({d['url'] for d in merged},{release['url'],case['documents'][0]['url']})
        self.assertEqual(next(d for d in merged if d['url']==release['url'])['publication_date'],'2024-08-01')
        p=dict(action_type='REGULAR_CASH_DIVIDEND',fields={'amount_per_share':None,'currency':None,'ex_date':None},
               field_status={},field_basis={},quotes={})
        text=('The board declared a quarterly dividend of $0.125 per share, payable September 1, 2024, '
              'to shareholders of record as of August 7, 2024.')
        with patch('d2d.ca_runtime_reextract.pinned_text',return_value=text):
            repaired,audit=repair_predictions_from_case(
                p,{**case,'documents':merged},'cache',start='2024-08-01',cutoff='2024-08-01')
        self.assertEqual(repaired[0]['fields']['amount_per_share'],'0.125')
        self.assertEqual(repaired[0]['fields']['ex_date'],'2024-08-07')
        self.assertTrue(any(a['function']=='apply_regular_cash_update' for a in audit))
    def test_regular_cash_two_installments_adds_second_prediction(self):
        text=('We are pleased to announce that our Board of Directors has declared a dividend of $2.00 per share, '
              'payable in two installments of $1.00 per share on January 22, 2027 (record date December 16, 2026) '
              'and on July 13, 2027 (record date June 11, 2027).')
        p=dict(action_type='REGULAR_CASH_DIVIDEND',fields={'amount_per_share':'2.00','currency':'USD','ex_date':'2026-12-16',
               'record_date':'2026-12-16','payment_date':'2027-01-22','issuer_identity':{'ticker':'DIS'}},
               field_status={},field_basis={},quotes={})
        case={'ticker':'DIS','documents':[dict(url='https://www.sec.gov/Archives/dis/exhibit991earnings.htm',
              sha256='c'*64,publication_date='2026-11-17')]}
        with patch('d2d.ca_runtime_reextract.pinned_text',return_value=text):
            repaired,audit=repair_predictions_from_case(p,case,'cache',start='2026-11-17',cutoff='2026-11-17')
        self.assertEqual(len(repaired),2)
        self.assertEqual(repaired[0]['fields']['amount_per_share'],'1.00')
        self.assertEqual(repaired[0]['fields']['ex_date'],'2026-12-16')
        self.assertEqual(repaired[1]['installment'],2)
        self.assertEqual(repaired[1]['fields']['amount_per_share'],'1.00')
        self.assertEqual(repaired[1]['fields']['ex_date'],'2027-06-11')
        self.assertEqual(repaired[1]['fields']['payment_date'],'2027-07-13')
if __name__=='__main__':unittest.main()
