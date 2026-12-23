import copy,hashlib,json,tempfile,unittest
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from dataclasses import replace
from d2d import snapshots
from d2d.ca_profiles import get_profile,missing_required_fields
from d2d.ca_search_core import SharedSearchCore,IssuerRegistry,RequestBudget,bind_predictions
from d2d.ca_official_discovery import make_document
from d2d.ca_official_policy import available_as_of
from d2d.ca_blind_router import blind_initial_capture
from d2d.net import Recorder
from d2d.research_agent import followup_need
from d2d.ca_workflow import connect,run_sweep

POLICY={'version':'test','required_sources':['sec'],'issuers':{'TEST':{'name':'Test Company','cik':'1','market':'US','currency':'USD'}}}
TEXT='Test Company declares a dividend of $2.00 per share. Holders of record September 23, 2025 will be paid September 30, 2025. '

@unittest.skip("Experimental v4 prompt/source contract reverted; original search baseline restored")
class ContractTests(unittest.TestCase):
    def test_strict_cash_contract_has_no_implicit_ex_date_or_model_absence_stop(self):
        p=replace(get_profile('REGULAR_CASH_DIVIDEND'),strict_required=True)
        missing=missing_required_fields(p,{'amount_per_share':'2','currency':'USD','record_date':'2025-09-23','payment_date':'2025-09-30'},not_disclosed={'ex_date'})
        self.assertIn('ex_date',missing);self.assertIn('CURRENT REQUIRED CONTRACT',p.plan_system('existing planner'))
        need=followup_need([dict(publication_date='2025-09-11',sha256='x',field_suggestions=[dict(field='amount_per_share',value='2'),dict(field='record_date',value='2025-09-23')])],profile=p)
        self.assertIn('ex_date',need['missing'])
    def test_q4_success_does_not_skip_other_official_ir(self):
        sec=SimpleNamespace(resolve=lambda ticker:(None,None))
        with tempfile.TemporaryDirectory() as tmp:
            f=SimpleNamespace(cache_dir=Path(tmp),recorder=Recorder('test'))
            doc=dict(doc_id='q',url='https://ir.example.com/q.htm',sha256='a'*64,filed='2025-09-11',text=TEXT,form='ISSUER_Q4')
            with patch('d2d.ca_blind_router._issuer_q4_capture',return_value=([doc],[])) as q4,patch('d2d.ca_blind_router._issuer_links_capture',return_value=([dict(doc,url='https://ir.example.com/other.htm')],{'status':'examined'})) as ir:
                result=blind_initial_capture(f,'TEST','2025-09-11',entry={'ir_home':'https://ir.example.com'},ir_fetcher=f,sec_adapter=sec,include_12k=False,complete_issuer_sources=True)
                self.assertEqual(q4.call_count,1);self.assertEqual(ir.call_count,1);self.assertEqual(len(result['docs']),2)

class CoreTests(unittest.TestCase):
    def test_old_semantic_conflict_cannot_be_removed_by_evidence_rebinding(self):
        doc=make_document(ticker='TEST',url='https://www.sec.gov/a.htm',raw=TEXT.encode(),published_at='2025-09-11')
        legacy=dict(action_type='SPECIAL_CASH_DIVIDEND',fields={'amount_per_share':'2.00'},quotes={'amount_per_share':'dividend of $2.00 per share'},case_state='human_review_required',issues=['rule_model_conflict'])
        proposals,_=bind_predictions([legacy],[doc],POLICY,'TEST','2025-09-11')
        self.assertEqual(proposals[0]['semantic_conflicts'],['rule_model_conflict'])
        legacy['issues']=['terms_incomplete'];proposals,_=bind_predictions([legacy],[doc],POLICY,'TEST','2025-09-11')
        self.assertNotIn('semantic_conflicts',proposals[0])
    def test_automatically_verified_entry_is_reused_without_manual_rss(self):
        seen=[]
        with tempfile.TemporaryDirectory() as tmp:
            proof={'home':'https://ir.example.com','identity_sha256':'a'*64,'identity_url':'https://data.sec.gov/submissions/CIK0000000001.json'}
            def backend(task,**kw):
                seen.append(kw['builtin_homes'].get('TEST',{}).get('ir_home'))
                return dict(documents=[],cases=[],predictions=[],core_origin_proofs={'ir.example.com':proof},core_source_row={})
            core=SharedSearchCore(tmp,POLICY,backend=backend)
            core.search('TEST','2025-09-11','2025-09-11',out_dir=tmp)
            core.search('TEST','2025-09-12','2025-09-12',out_dir=tmp)
            self.assertEqual(seen,[None,'https://ir.example.com'])
    def test_reuses_original_backend_and_gates_guessed_values(self):
        calls=[]
        with tempfile.TemporaryDirectory() as tmp:
            url='https://www.sec.gov/Archives/edgar/data/1/test.htm';raw=TEXT.encode();sha=hashlib.sha256(raw).hexdigest();base=snapshots.url_base(tmp,url)
            snapshots.atomic_write(base.with_suffix('.body'),raw);snapshots.atomic_write(base.with_suffix('.json'),json.dumps(dict(url=url,sha256=sha,content_type='text/html',fetched_at='2025-09-11T16:00:00+00:00')).encode())
            def backend(task,**kw):
                calls.append((task.as_input(),kw['args'].shared_core_v4))
                return dict(company_name='Test Company',documents=[dict(url=url,sha256=sha,filed='2025-09-11')],cases=[],core_source_row={'sec':{'status':'examined'},'ir':{'status':'not_examined'}},predictions=[dict(action_type='SPECIAL_CASH_DIVIDEND',fields={'amount_per_share':'2.00','currency':'USD','ex_date':'2025-10-01'},field_status={'amount_per_share':'PRESENT','currency':'DERIVED','ex_date':'PRESENT'},quotes={'amount_per_share':'dividend of $2.00 per share','currency':'$2.00 per share','ex_date':'September 30, 2025'})])
            core=SharedSearchCore(tmp,POLICY,backend=backend)
            result=core.search('TEST','2025-09-11','2025-09-11',out_dir=Path(tmp)/'run')
            self.assertEqual(calls[0][0],{'ticker':'TEST','window_start':'2025-09-11','cutoff':'2025-09-11'})
            self.assertEqual(result['proposals'][0]['fields']['amount_per_share'],'2.00')
            self.assertNotIn('ex_date',result['proposals'][0]['fields'])
            self.assertTrue(result['field_rejections']);self.assertEqual(result['policy']['required_sources'],['sec','issuer_official'])
            self.assertTrue(next(c for c in result['source_checks'] if c['source_id']=='issuer_official')['missing_origin'])
    def test_registry_only_persists_proven_origins_and_rejects_identity_change(self):
        with tempfile.TemporaryDirectory() as tmp:
            r=IssuerRegistry(Path(tmp)/'registry.json')
            r.record('TEST','1',{'evil.example':{'home':'https://evil.example'}});self.assertFalse(r.load())
            proof={'home':'https://ir.example.com','identity_sha256':'a'*64}
            r.record('TEST','1',{'ir.example.com':proof});self.assertIn('ir.example.com',r.load()['TEST']['origins'])
            with self.assertRaises(ValueError):r.record('TEST','2',{'ir.example.com':proof})
    def test_budget_exhaustion_is_an_explicit_stop_not_undisclosed(self):
        with tempfile.TemporaryDirectory() as tmp:
            def backend(task,**kw):kw['sec_fetcher'].budget.reserve()
            result=SharedSearchCore(tmp,POLICY,max_requests=0,backend=backend).search('TEST','2025-09-11','2025-09-11',out_dir=tmp)
            self.assertEqual(result['stop_reason'],'BUDGET_EXHAUSTED');self.assertFalse(result['proposals'])
    def test_mutable_content_observation_cannot_be_backdated(self):
        self.assertFalse(available_as_of(dict(published_at='2025-09-11',content_available_at='2025-09-16T12:00:00+00:00'),'2025-09-11'))

class LedgerTests(unittest.TestCase):
    def test_same_url_versions_are_not_overwritten(self):
        from d2d.ca_official_discovery import receipt
        db=connect(':memory:')
        try:
            for day,text in [('2025-09-11',TEXT),('2025-09-12',TEXT+' Supplemental official disclosure.')]:
                doc=make_document(ticker='TEST',url='https://www.sec.gov/same.htm',raw=text.encode(),published_at=day)
                run_sweep(db,ticker='TEST',cutoff=day,documents=[doc],checks=[receipt('sec')],policy=POLICY,extractor=lambda **kw:[])
            self.assertEqual(db.execute('SELECT count(*) FROM document').fetchone()[0],2)
            self.assertEqual(db.execute('SELECT count(*) FROM document_revision').fetchone()[0],1)
        finally:db.close()
    def test_cross_document_fields_use_each_real_document_and_keep_history(self):
        a=make_document(ticker='TEST',url='https://www.sec.gov/a.htm',raw=TEXT.encode(),published_at='2025-09-11')
        b=make_document(ticker='TEST',url='https://www.sec.gov/b.htm',raw=(TEXT+'The ex-dividend date is October 1, 2025.').encode(),published_at='2025-09-16')
        db=connect(':memory:')
        try:
            def extract(**kw):
                primary=b if b in documents else a
                if kw['documents'][0]['document_id']!=primary['document_id']:return []
                fields={'record_date':'2025-09-23','payment_date':'2025-09-30'};evidence={}
                for k in fields:evidence[k]=dict(document_id=a['document_id'],quote=a['text'],span=[0,len(a['text'])])
                if b in documents:
                    fields['ex_date']='2025-10-01';evidence['ex_date']=dict(document_id=b['document_id'],quote=b['text'],span=[0,len(b['text'])])
                return [dict(action_type='SPECIAL_CASH_DIVIDEND',fields=fields,field_evidence=evidence)]
            from d2d.ca_official_discovery import receipt
            documents=[a];one=run_sweep(db,ticker='TEST',cutoff='2025-09-11',documents=documents,checks=[receipt('sec')],policy=POLICY,extractor=extract)
            documents=[a,b];two=run_sweep(db,ticker='TEST',cutoff='2025-09-16',documents=documents,checks=[receipt('sec')],policy=POLICY,extractor=extract)
            from d2d.ca_official_policy import field_issues
            quote=b['text'];binding=dict(document_id=b['document_id'],quote=quote,span=[0,len(quote)])
            self.assertEqual(field_issues('ex_date','2025-10-01',binding,{a['document_id']:a,b['document_id']:b},'TEST','2025-09-16',POLICY),[])
            self.assertNotIn('ex_date',one['events_as_of'][0]['fields'])
            self.assertEqual(two['events_as_of'][0]['fields']['ex_date'],'2025-10-01')
            self.assertEqual(len(two['events_as_of']),1)
        finally:db.close()

class SharedEntrypointTests(unittest.TestCase):
    def test_reference_files_and_other_run_sqlite_are_isolated(self):
        import sqlite3
        from d2d.discovery_isolation import isolated_inputs,EvaluationInputAccess
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);teacher=root/'reports'/'private.json';teacher.parent.mkdir();teacher.write_text('private')
            work=root/'runs'/'new';work.mkdir(parents=True)
            with isolated_inputs(root,work):
                with self.assertRaises(EvaluationInputAccess):teacher.read_bytes()
                with self.assertRaises(EvaluationInputAccess):sqlite3.connect(f'file:{root/"runs"/"previous.sqlite"}?mode=ro',uri=True)
                (work/'receipt').write_text('allowed')
            self.assertEqual(teacher.read_text(),'private')
    def test_live_announcement_and_daily_invoke_the_same_core_with_no_gt_inputs(self):
        from tools.run_ca_workflow import main
        calls=[]
        class Core:
            mode='live_original_full_chain'
            def __init__(self,*args,**kw):pass
            def search(self,ticker,start,cutoff,**kw):
                calls.append((ticker,start,cutoff,kw['track_updates']))
                return dict(original_chain={"predictions":[],"cases":[]},documents=[],proposals=[],policy=POLICY,source_checks=[],stop_reason='SOURCE_BLOCKED',missing_fields=[],requests_used=0,request_budget=1,field_rejections=[],rejected_documents=[],model_planning_contract='strict-required-v1')
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'policy.json';p.write_text(json.dumps(POLICY),encoding='utf-8')
            with patch('tools.run_ca_workflow.SharedSearchCore',Core):
                main(['announcement','--ticker','TEST','--date','2025-09-11','--policy',str(p),'--live','--model','off','--out',str(Path(tmp)/'a')])
                main(['daily','--experimental-v4','--ticker','TEST','--start','2025-09-11','--end','2025-09-12','--policy',str(p),'--live','--model','off','--out',str(Path(tmp)/'d')])
            self.assertEqual(calls,[('TEST','2025-09-11','2025-09-11',False),('TEST','2025-09-11','2025-09-11',True),('TEST','2025-09-11','2025-09-12',True)])
if __name__=='__main__':unittest.main()
