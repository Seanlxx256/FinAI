import copy
from datetime import date
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import patch

from d2d.ca_daily_runtime import certify_sec_capture
from d2d.ca_blind_router import blind_initial_capture
from d2d.ca_official_discovery import make_document, receipt
from d2d.ca_search_core import bind_predictions
from d2d.ca_workflow import connect, run_sweep, assess_sweep
from d2d.net import Recorder
from tools.run_ca_blind_agent import _run_one_task

POLICY={'version':'test','workflow_mode':'daily','required_sources':['sec'],
        'issuers':{'TEST':{'name':'Test','cik':'1','market':'US','currency':'USD'}}}

class DailyRuntimeTests(unittest.TestCase):
    def test_original_default_and_daily_window_are_separate(self):
        task=SimpleNamespace(ticker='TEST',announcement_date='2025-09-16',window_start='2025-09-11',
                             task_id='test',cohort='test',as_input=lambda:{'ticker':'TEST'})
        args=SimpleNamespace(lookback_days=0,lookahead_days=0,max_filings=8,max_docs=12,no_12k=True,
                             no_issuer_q4=False,max_families=11,max_research_actions=4,
                             max_research_plans=2,max_research_seconds=30,review_candidates=True,step_critic=False)
        capture={'start':'2025-09-11','end':'2025-09-16','docs':[], 'discovery':'NONE','company_name':'Test',
                 'report':{'securities':[{'ticker':'TEST','sec':{},'ir':{}}]}}
        routing={'families':[],'scores':{},'router_mode':'none','router_receipt':{},'reasons':[], 'candidates_by_family':{}}
        with tempfile.TemporaryDirectory() as tmp:
            for enabled in (False,True):
                args.daily_runtime=enabled
                update={'url':'https://ir.example.com/release','sha256':'x','filed':'2025-09-16','text':'updated original body'}
                args.observed_url_updates=[update]
                with patch('tools.run_ca_blind_agent.blind_initial_capture',return_value=copy.deepcopy(capture)) as cap, \
                     patch('tools.run_ca_blind_agent.route_ca_families',return_value=routing) as route:
                    result=_run_one_task(task,sec_fetcher=SimpleNamespace(),sec_adapter=SimpleNamespace(),titles={},
                                         builtin_ciks={},builtin_homes={},shared_model=None,cache_dir=Path(tmp),
                                         out_dir=Path(tmp),access_batch=SimpleNamespace(),args=args)
                if enabled:
                    self.assertEqual(cap.call_args.kwargs['start'],date(2025,9,11))
                    self.assertEqual(cap.call_args.kwargs['end'],date(2025,9,16))
                    self.assertEqual(route.call_args.args[2],[update])
                    self.assertIn('core_source_row',result)
                else:
                    self.assertNotIn('daily_runtime',cap.call_args.kwargs)
                    self.assertNotIn('start',cap.call_args.kwargs)
                    self.assertEqual(route.call_args.args[2],[])
                    self.assertNotIn('core_source_row',result)

    def test_q4_success_daily_still_checks_official_ir(self):
        with tempfile.TemporaryDirectory() as tmp:
            fetcher=SimpleNamespace(cache_dir=Path(tmp),recorder=Recorder('test'))
            sec=SimpleNamespace(resolve=lambda ticker:(None,None))
            doc={'doc_id':'q','url':'https://ir.example.com/q','sha256':'a'*64,'filed':'2025-09-11',
                 'text':'official disclosure body','form':'ISSUER_Q4'}
            with patch('d2d.ca_blind_router._issuer_q4_capture',return_value=([doc],[])), \
                 patch('d2d.ca_blind_router._issuer_links_capture',return_value=([],{'status':'examined'})) as links:
                result=blind_initial_capture(fetcher,'TEST','2025-09-16',entry={'ir_home':'https://ir.example.com'},
                    ir_fetcher=fetcher,sec_adapter=sec,include_12k=False,start=date(2025,9,11),end=date(2025,9,16),daily_runtime=True)
            self.assertEqual(links.call_count,1)
            self.assertEqual(links.call_args.args[2:4],(date(2025,9,11),date(2025,9,16)))
            self.assertEqual(len(result['docs']),1)

    def test_sec_receipt_does_not_invent_complete_on_cap_or_unread_index(self):
        capture={'start':'2025-09-11','end':'2025-09-16','docs':[], 'report':{'securities':[{'sec':{
            'status':'examined','cik':'1','budget_limited':False,'filings':[]}}]}}
        reads={'https://data.sec.gov/submissions/CIK0000000001.json':{'cik':1,'filings':{'files':[]}}}
        self.assertTrue(certify_sec_capture(copy.deepcopy(capture),reads)['window_complete'])
        c=copy.deepcopy(capture);c['report']['securities'][0]['sec']['budget_limited']=True
        self.assertFalse(certify_sec_capture(c,reads)['window_complete'])
        self.assertFalse(certify_sec_capture(copy.deepcopy(capture),{})['window_complete'])

    def test_failure_empty_result_remains_partial(self):
        result=assess_sweep(['sec'],[receipt('sec',success=False)],pending=0,announcements=0,updates=0)
        self.assertNotEqual(result['disclosure_result'],'NO_NEW_DISCLOSURE_IN_SCOPE')
        self.assertNotEqual(result['coverage_state'],'COMPLETE')

    def test_same_event_gap_is_filled_without_rewriting_first_day(self):
        texts=['Test declares special dividend of $2.00 per share. Record date September 23, 2025. Payable September 30, 2025.',
               'Test declares special dividend of $2.00 per share. Record date September 23, 2025. Payable September 30, 2025. The ex-dividend date is October 1, 2025.']
        docs=[make_document(ticker='TEST',url=f'https://www.sec.gov/{i}.htm',raw=t.encode(),published_at=d)
              for i,(t,d) in enumerate(zip(texts,['2025-09-11','2025-09-16']))]
        db=connect(':memory:')
        try:
            history=[]
            for i,doc in enumerate(docs):
                fields={'amount_per_share':'2.00','record_date':'2025-09-23','payment_date':'2025-09-30'}
                if i:fields['ex_date']='2025-10-01'
                legacy={'action_type':'SPECIAL_CASH_DIVIDEND','fields':fields,
                        'quotes':{k:doc['text'] for k in fields},'sources':[{'url':doc['url']}]}
                proposals,_=bind_predictions([legacy],[doc],POLICY,'TEST',doc['published_at'])
                result=run_sweep(db,ticker='TEST',cutoff=doc['published_at'],documents=[doc],checks=[receipt('sec')],
                    policy=POLICY,extractor=lambda **kw:proposals)
                history.append(result)
            self.assertEqual(len(history[1]['events_as_of']),1)
            self.assertNotIn('ex_date',history[0]['events_as_of'][0]['fields'])
            self.assertEqual(history[1]['events_as_of'][0]['fields']['ex_date'],'2025-10-01')
            self.assertEqual(history[1]['events_as_of'][0]['version'],2)
        finally:db.close()


    def test_semantic_hold_preserves_observations_but_blocks_downstream(self):
        text='Test declares special dividend of $2.00 per share. Record date September 23, 2025. Payable September 30, 2025.'
        doc=make_document(ticker='TEST',url='https://www.sec.gov/current.htm',raw=text.encode(),published_at='2025-09-11')
        legacy={'action_type':'SPECIAL_CASH_DIVIDEND','fields':{'amount_per_share':'2.00','record_date':'2025-09-23','payment_date':'2025-09-30'},
                'quotes':{k:text for k in ('amount_per_share','record_date','payment_date')},
                'case_state':'human_review_required','issues':['rule_model_conflict']}
        proposals,_=bind_predictions([legacy],[doc],POLICY,'TEST','2025-09-11')
        db=connect(':memory:')
        try:
            result=run_sweep(db,ticker='TEST',cutoff='2025-09-11',documents=[doc],checks=[receipt('sec')],policy=POLICY,extractor=lambda **kw:proposals)
            event=result['events_as_of'][0]
            self.assertEqual(event['fields']['amount_per_share'],'2.00')
            self.assertEqual(event['followup_status'],'OPEN_REVIEW')
            self.assertFalse(event['downstream_ready'])
        finally:db.close()

    def test_known_versions_skip_extraction_without_hiding_coverage_checks(self):
        import hashlib
        task=SimpleNamespace(ticker='TEST',announcement_date='2025-09-16',window_start='2025-09-11',
                             task_id='test',cohort='test',as_input=lambda:{'ticker':'TEST'})
        doc={'url':'https://www.sec.gov/a.htm','sha256':'a'*64,'filed':'2025-09-11','text':'known body'}
        capture={'start':'2025-09-11','end':'2025-09-16','docs':[doc],'discovery':'SEC','company_name':'Test',
                 'report':{'securities':[{'ticker':'TEST','sec':{},'ir':{}}]}}
        args=SimpleNamespace(daily_runtime=True,daily_known_versions={hashlib.sha256((doc['url']+doc['sha256']).encode()).hexdigest()},
            lookback_days=0,lookahead_days=0,max_filings=8,max_docs=12,no_12k=True,no_issuer_q4=False,max_families=11,
            max_research_actions=4,max_research_plans=2,max_research_seconds=30,review_candidates=True,step_critic=False)
        routing={'families':[],'scores':{},'router_mode':'none','router_receipt':{},'reasons':[],'candidates_by_family':{}}
        with tempfile.TemporaryDirectory() as tmp,patch('tools.run_ca_blind_agent.blind_initial_capture',return_value=capture) as cap,patch('tools.run_ca_blind_agent.route_ca_families',return_value=routing) as route:
            result=_run_one_task(task,sec_fetcher=SimpleNamespace(),sec_adapter=SimpleNamespace(),titles={},builtin_ciks={},builtin_homes={},
                shared_model=None,cache_dir=Path(tmp),out_dir=Path(tmp),access_batch=SimpleNamespace(),args=args)
        cap.assert_called_once()
        self.assertEqual(route.call_args.args[2],[])
        self.assertEqual(result['documents'],[])


    def test_later_official_revision_is_auto_accepted_with_audit(self):
        db=connect(':memory:')
        try:
            histories=[]
            for day,amount,extra in [('2025-09-11','2.00',''),('2025-09-16','2.10',' The ex-dividend date is October 1, 2025.')]:
                text=f'Test declares special dividend of ${amount} per share. Record date September 23, 2025. Payable September 30, 2025.'+extra
                doc=make_document(ticker='TEST',url='https://www.sec.gov/'+day,raw=text.encode(),published_at=day)
                fields={'amount_per_share':amount,'record_date':'2025-09-23','payment_date':'2025-09-30'}
                if extra:fields['ex_date']='2025-10-01'
                proposals,_=bind_predictions([{'action_type':'SPECIAL_CASH_DIVIDEND','fields':fields,'quotes':{k:text for k in fields}}],[doc],POLICY,'TEST',day)
                histories.append(run_sweep(db,ticker='TEST',cutoff=day,documents=[doc],checks=[receipt('sec')],policy=POLICY,extractor=lambda **kw:proposals))
            event=histories[-1]['events_as_of'][0]
            self.assertEqual(event['fields']['amount_per_share'],'2.10')
            self.assertEqual(event['fields']['ex_date'],'2025-10-01')
            self.assertFalse(event.get('pending_revisions'))
            revision=event['field_revisions']['amount_per_share']
            self.assertEqual(revision['previous'],'2.00')
            self.assertEqual(revision['new'],'2.10')
            self.assertEqual(revision['reason'],'later_official_evidence')
            self.assertNotIn('ex_date',histories[0]['events_as_of'][0]['fields'])
        finally:db.close()

    def test_same_day_conflicting_revision_remains_pending(self):
        db=connect(':memory:')
        try:
            event=None
            for amount in ('2.00','2.10'):
                text=f'Test declares special dividend of ${amount} per share. Record date September 23, 2025. Payable September 30, 2025.'
                doc=make_document(ticker='TEST',url='https://www.sec.gov/same-'+amount,raw=text.encode(),published_at='2025-09-11')
                fields={'amount_per_share':amount,'record_date':'2025-09-23','payment_date':'2025-09-30'}
                proposals,_=bind_predictions([{'action_type':'SPECIAL_CASH_DIVIDEND','fields':fields,'quotes':{k:text for k in fields}}],[doc],POLICY,'TEST','2025-09-11')
                event=run_sweep(db,ticker='TEST',cutoff='2025-09-11',documents=[doc],checks=[receipt('sec')],policy=POLICY,extractor=lambda **kw:proposals)['events_as_of'][0]
            self.assertEqual(event['fields']['amount_per_share'],'2.00')
            self.assertEqual(event['pending_revisions']['amount_per_share']['candidate'],'2.10')
            self.assertFalse(event['downstream_ready'])
        finally:db.close()

    def test_daily_can_extend_end_without_repeating_completed_days(self):
        import json
        from tools.run_ca_workflow import main
        calls=[]
        class Core:
            mode='live_original_full_chain'
            def __init__(self,*a,**k):pass
            def search(self,ticker,start,cutoff,**kw):
                calls.append(cutoff)
                return dict(documents=[],proposals=[],policy=POLICY,source_checks=[receipt('sec')],stop_reason='PENDING_REVIEW',
                    missing_fields=[],requests_used=0,request_budget=80,field_rejections=[],rejected_documents=[],model_planning_contract='original-profile-contract')
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);p=root/'policy.json';p.write_text(json.dumps(POLICY))
            args=['daily','--ticker','TEST','--start','2025-09-11','--policy',str(p),'--live','--model','off','--out',str(root/'out')]
            with patch('tools.run_ca_workflow.SharedSearchCore',Core):
                main(args+['--end','2025-09-12'])
                result=main(args+['--end','2025-09-13'])
            self.assertEqual(calls,['2025-09-11','2025-09-12','2025-09-13'])
            self.assertEqual(len(result['sweeps']),3)
            self.assertEqual(result['end'],'2025-09-13')
            self.assertEqual(result['sweeps'][0]['search_stop_reason'],'PENDING_REVIEW')
            self.assertEqual(result['sweeps'][0]['window_start'],'2025-09-11')


    def test_daily_retains_explicit_anchors_without_special_exdate_derivation(self):
        from d2d.ca_daily_runtime import enrich_business_anchors
        text='The Company declares a special cash dividend of $2.00 per share, payable September 30, 2025 to shareholders of record on September 23, 2025.'
        doc=make_document(ticker='TEST',url='https://www.sec.gov/announcement.htm',raw=text.encode(),published_at='2025-09-11')
        prediction={'action_type':'SPECIAL_CASH_DIVIDEND','fields':{'amount_per_share':'2'},'sources':[{'url':doc['url']}]}
        enriched=enrich_business_anchors([prediction],[doc])[0]
        self.assertEqual(enriched['fields']['record_date'],'2025-09-23')
        self.assertEqual(enriched['fields']['payment_date'],'2025-09-30')
        self.assertNotIn('ex_date',enriched['fields'])
        self.assertNotIn('record_date',prediction['fields'])
        self.assertEqual(enrich_business_anchors([prediction],[dict(doc,url='https://www.sec.gov/unrelated.htm')])[0],prediction)

    def test_open_review_without_anchors_is_ambiguous_not_a_new_event(self):
        from d2d.ca_workflow import link_event
        prior={'event_id':'old','action_type':'SPECIAL_CASH_DIVIDEND','fields':{'amount_per_share':'2'},'followup_status':'OPEN_REVIEW'}
        new={'action_type':'SPECIAL_CASH_DIVIDEND','fields':{'amount_per_share':'2','ex_date':'2025-10-01'}}
        event,ambiguous=link_event([prior],new)
        self.assertIsNone(event)
        self.assertTrue(ambiguous)


    def test_currency_uses_evidenced_amount_quote_when_separate_quote_is_missing(self):
        text='Test declares a special cash dividend of $2.50 per share, payable September 30, 2025 to shareholders of record September 23, 2025.'
        doc=make_document(ticker='TEST',url='https://www.sec.gov/current.htm',raw=text.encode(),published_at='2025-09-11')
        legacy={'action_type':'SPECIAL_CASH_DIVIDEND','fields':{'amount_per_share':'2.50','currency':'USD'},
                'quotes':{'amount_per_share':'$2.50 per share'},'field_status':{'currency':'DERIVED'}}
        proposals,rejected=bind_predictions([legacy],[doc],POLICY,'TEST','2025-09-11')
        self.assertEqual(proposals[0]['fields']['currency'],'USD')
        self.assertEqual(proposals[0]['field_evidence']['currency']['derivation']['rule_id'],'us_symbol_currency_v1')
        self.assertFalse(rejected)


    def test_existing_correct_date_gets_role_context_without_changing_its_value(self):
        from d2d.ca_daily_runtime import enrich_business_anchors
        text='The Company declares a special cash dividend of $2.00 per share, payable September 30, 2025 to shareholders of record on September 23, 2025.'
        doc=make_document(ticker='TEST',url='https://www.sec.gov/current.htm',raw=text.encode(),published_at='2025-09-11')
        legacy={'action_type':'SPECIAL_CASH_DIVIDEND','fields':{'amount_per_share':'2','record_date':'2025-09-23','payment_date':'2025-09-30'},
                'quotes':{'amount_per_share':'$2.00 per share','record_date':'September 23, 2025','payment_date':'September 30, 2025'},'sources':[{'url':doc['url']}]}
        enriched=enrich_business_anchors([legacy],[doc])
        proposals,rejected=bind_predictions(enriched,[doc],POLICY,'TEST','2025-09-11')
        self.assertEqual(proposals[0]['fields']['record_date'],'2025-09-23')
        self.assertEqual(proposals[0]['fields']['payment_date'],'2025-09-30')
        self.assertFalse(rejected)


    def test_due_bill_start_before_record_date_cannot_replace_record_date(self):
        from d2d.ca_official_policy import field_issues
        text='The due bill period begins March 25, 2024 (the business day before the record date for the Special Dividend).'
        doc=make_document(ticker='TEST',url='https://www.sec.gov/a.htm',raw=text.encode(),published_at='2024-03-15')
        evidence={'document_id':doc['document_id'],'quote':doc['text'],'span':[0,len(doc['text'])]}
        errors=field_issues('record_date','2024-03-25',evidence,{doc['document_id']:doc},'TEST','2024-03-15',POLICY)
        self.assertIn('pre_record_trading_date_not_record_date',errors)
        text='The record date is March 26, 2024. '+text
        doc=make_document(ticker='TEST',url='https://www.sec.gov/a.htm',raw=text.encode(),published_at='2024-03-15')
        evidence={'document_id':doc['document_id'],'quote':doc['text'],'span':[0,len(doc['text'])]}
        self.assertNotIn('pre_record_trading_date_not_record_date',field_issues('record_date','2024-03-26',evidence,{doc['document_id']:doc},'TEST','2024-03-15',POLICY))


    def test_native_source_preserves_tls_host_and_redirect_rules(self):
        from d2d.ca_daily_runtime import NativeHTTPSReader
        import urllib.request,urllib.error
        def fake(cmd,**kw):
            Path(cmd[cmd.index('--dump-header')+1]).write_bytes(b'HTTP/1.1 200 Connection established\r\n\r\nHTTP/2 200\r\nContent-Type: text/plain\r\n\r\n')
            Path(cmd[cmd.index('--output')+1]).write_bytes(b'User-agent: *\nAllow: /\n')
            self.assertNotIn('--insecure',cmd)
            self.assertNotIn('--location',cmd)
            return SimpleNamespace(returncode=0,stdout=b'200',stderr=b'')
        with tempfile.TemporaryDirectory() as tmp:
            reader=NativeHTTPSReader(tmp,{'www.sec.gov'})
            with patch('subprocess.run',side_effect=fake):
                with reader(urllib.request.Request('https://www.sec.gov/robots.txt')) as response:
                    self.assertEqual(response.status,200)
                    self.assertEqual(response.read(),b'User-agent: *\nAllow: /\n')
            with self.assertRaises(ValueError):reader(urllib.request.Request('https://www.sec.gov.evil.example/robots.txt'))

    def test_native_source_does_not_follow_redirect_before_policy_checks(self):
        from d2d.ca_daily_runtime import NativeHTTPSReader
        import urllib.request,urllib.error
        def fake(cmd,**kw):
            Path(cmd[cmd.index('--dump-header')+1]).write_bytes(b'HTTP/2 302\r\nLocation: https://other.example/file\r\n\r\n')
            Path(cmd[cmd.index('--output')+1]).write_bytes(b'')
            return SimpleNamespace(returncode=0,stdout=b'302',stderr=b'')
        with tempfile.TemporaryDirectory() as tmp,patch('subprocess.run',side_effect=fake):
            reader=NativeHTTPSReader(tmp,{'www.sec.gov'})
            with self.assertRaises(urllib.error.HTTPError) as error:reader(urllib.request.Request('https://www.sec.gov/a'))
            self.assertEqual(error.exception.code,302)

if __name__=='__main__':unittest.main()
