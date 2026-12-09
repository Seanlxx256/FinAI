from contextlib import closing
import json,sqlite3
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from d2d.ai.client import FixtureClient,ModelResponse
from d2d.ai.local_client import LocalResearchClient
from d2d.ai.shared_client import SharedClient,cumulative_allowance
from d2d.ai.usage import scope,report as usage_report
from d2d.net import Fetcher,Recorder
from d2d.research_resolution import (semantic_check,passage_terms,build_cases,grounded_rows,compare,valid_span,
                                      publish_research_states,current_cases,acknowledge_signed_hold,
                                      review_work,claim_review_work)
from d2d.us_review import setup
from d2d.model import Claim
from d2d.publication import publish
from d2d.decision_ops import sync_research_holds,overview

class SourceReply:
    def __init__(self,payload,status=200):
        self.data=json.dumps(payload).encode();self.status=status
    def read(self,n):return self.data[:n]
class Transport:
    def __init__(self,payload,status=200):self.payload=payload;self.status=status;self.requests=[]
    def request(self,*args,**kwargs):self.requests.append((args,kwargs))
    def getresponse(self):return SourceReply(self.payload,self.status)
    def close(self):pass

class ResolutionTests(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory();self.addCleanup(tmp.cleanup);self.d=Path(tmp.name)
    def test_early_issuers_cannot_exhaust_the_whole_basket(self):
        allowed=[cumulative_allowance(24,k,46) for k in range(1,47)]
        self.assertEqual((allowed[0],allowed[22],allowed[-1]),(1,12,24))
        self.assertEqual(allowed,sorted(allowed))

    def test_document_review_work_is_claimable_and_closes_independently(self):
        document=dict(sha256='doc',url='https://issuer.test/news',publication_date='2032-01-05',
                      document_review={'status':'pending_budget_or_execution'},
                      issues=['required_document_review_incomplete','terms_incomplete'])
        issues=[dict(reason=reason,sha256='doc',url=document['url']) for reason in document['issues']]
        case=dict(case_id='test',ticker='ZX',window=['2032-01-01','2032-01-31'],
                  state='human_review_required',documents=[document],issues=issues)
        with closing(sqlite3.connect(':memory:')) as db:
            publish_research_states(db,[case])
            pending=next(w for w in review_work(db) if w['reason']=='required_document_review_incomplete')
            self.assertEqual(pending['sources'][0]['document_review']['status'],'pending_budget_or_execution')
            wid=pending['work_id']
            self.assertEqual(claim_review_work(db,wid,'operator')['assignment']['owner'],'operator')
            with self.assertRaisesRegex(ValueError,'another operator'):
                claim_review_work(db,wid,'other')
            claim_review_work(db,wid,'operator',release=True)
            self.assertIsNone(next(w for w in review_work(db) if w['work_id']==wid)['assignment'])
            reviewed=dict(document,document_review={'status':'completed'},issues=['terms_incomplete'])
            publish_research_states(db,[dict(case,documents=[reviewed],issues=issues[1:])])
            self.assertEqual([w['reason'] for w in review_work(db)],['terms_incomplete'])

    def test_grounded_historical_review_closes_only_the_document(self):
        url='https://issuer.test/past-results'
        sha='a'*64
        body='During the prior quarter the company increased its dividend. It announced the earlier dividend in August.'
        row=dict(ticker='ZX',candidates=[dict(url=url,sha256=sha,publication_date='2032-01-05')])
        research=dict(documents=[dict(digest=sha,result=dict(evidence_url=url,model_route='no_rule_event'))],
                      model=[dict(digest=sha,status='done',result=dict(schema_ok=True,errors=[],events=[]))])
        with patch('d2d.research_resolution.pinned_text',return_value=body):
            model=FixtureClient([dict(kind='historical',passage=1,quote=body)])
            result=build_cases([row],research,self.d,['2032-01-01','2032-01-31'],model=model)[0]
        self.assertEqual(result['state'],'needs_evidence')
        self.assertEqual(result['documents'][0]['document_review']['status'],'completed_historical')
        self.assertFalse(result['issues'])
        self.assertIsNone(result['official_verdict'])

    def test_duplicate_official_documents_share_review_work_and_keep_both_holds(self):
        values={'amount':'1.25','record_date':'2032-01-12','pay_date':'2032-01-26'}
        event=dict(component='regular',fields={k:{'value':v} for k,v in values.items()},issues=[])
        docs=[dict(sha256=d,url=f'https://issuer.test/{d}',publication_date='2032-01-05',
                   missing_terms=['currency'],rule_events=[event],issues=['terms_incomplete']) for d in ('one','two')]
        issues=[dict(reason='terms_incomplete',sha256=d['sha256'],url=d['url']) for d in docs]
        case=dict(case_id='grouped-review',ticker='ZX',window=['2032-01-01','2032-01-31'],
                  state='human_review_required',documents=docs,issues=issues)
        with closing(sqlite3.connect(':memory:')) as db:
            rows=publish_research_states(db,[case])
            self.assertEqual(len(rows[0]['open_review_ids']),2)
            job,=review_work(db)
            self.assertEqual(set(job['issue_ids']),set(rows[0]['open_review_ids']))
            self.assertEqual({d['sha256'] for d in job['sources']},{'one','two'})
            claim_review_work(db,job['work_id'],'operator')
            self.assertEqual(review_work(db)[0]['assignment']['owner'],'operator')
    def test_local_receipts_budgets_cache_and_error_are_attributed(self):
        ledger=self.d/'ledger.sqlite';client=LocalResearchClient('example:small',usage_db=ledger)
        paid=SharedClient(self.d/'limits.sqlite',client,2,5000)
        tx=Transport(dict(model='example:small',done=True,done_reason='stop',message={'content':'{"pick":1}'},
                          prompt_eval_count=27,eval_count=5))
        with scope(task='research-planning',task_id='case',tickers=['SYN']),patch('d2d.ai.local_client.http.client.HTTPConnection',return_value=tx):
            r=paid.complete(system='select',user='A',max_output_tokens=20,timeout=1)
            hit=paid.complete(system='select',user='A',max_output_tokens=20,timeout=1)
            self.assertTrue(r.ok and r.usage_known and hit.cached);self.assertEqual(len(tx.requests),1)
            tx.status=503
            failed=paid.complete(system='select',user='B',max_output_tokens=20,timeout=1)
            skipped=paid.complete(system='select',user='C',max_output_tokens=20,timeout=1)
            self.assertFalse(failed.ok);self.assertTrue(skipped.skipped)
        with closing(sqlite3.connect(ledger)) as db:
            self.assertEqual(db.execute("select input_tokens,output_tokens,cost_nusd,tickers from llm_event where state='succeeded'").fetchone(),
                             (27,5,0,'["SYN"]'))
            self.assertEqual(dict(db.execute('select state,count(*) from llm_event group by state')),
                             {'succeeded':1,'failed':1,'cache_hit':1,'suppressed':1})
    def test_model_context_must_quote_exact_span(self):
        text='The directors declared a dividend of US$2.30 per share on common stock.'
        q='declared a dividend of US$2.30 per share';c={'publication_date':'2031-03-05','sha256':'a'*64,
            'field_suggestions':[{'field':'distribution_amount','quote':'US$2.30','span':[text.index('US$'),text.index('US$')+7]}]}
        model=FixtureClient([dict(kind='current',passage=1,quote=q),dict(kind='current',passage=1,quote=q+' on Friday')])
        ok=semantic_check(model,'ZX','case',c,text);bad=semantic_check(model,'ZX','case',c,text)
        self.assertEqual(ok['status'],'grounded_proposal');self.assertTrue(valid_span(text,q,ok['span']))
        self.assertEqual(bad['status'],'unusable')
    def test_independent_model_read_keeps_only_grounded_per_share_and_date_roles(self):
        q='A dividend of US$1.25 per share is payable on May 2, 2031 to shareholders of record on April 26, 2031.'
        proposals={'amount':['1.25','US$1.25 per share'],'pay_date':['2031-05-02','payable on May 2, 2031'],
                   'record_date':['2031-04-26','shareholders of record on April 26, 2031']}
        terms,errors=passage_terms(q,11,proposals)
        self.assertEqual(errors,[]);self.assertEqual(set(terms),set(proposals))
        self.assertTrue(all(valid_span(' '*11+q,f['quote'],f['span']) for f in terms.values()))
        bad=proposals|{'pay_date':['2031-04-26','shareholders of record on April 26, 2031'],'amount':['12.50','US$1.25 per share']}
        self.assertEqual(passage_terms(q,0,bad)[1],['amount','pay_date'])
        scores,rejected=passage_terms(q,0,{'amount':['$1.25'],'pay_date':'2031-05-02','record_date':['2031-04-26']})
        self.assertEqual(rejected,[]);self.assertEqual(set(scores),set(proposals))
        self.assertTrue(all(v['alignment']=='unique_role_in_selected_quote' for v in scores.values()))
        self.assertEqual(passage_terms(q,0,{'pay_date':['2031-04-26']})[1],['pay_date'])
    def test_context_rejects_detected_amount_without_supported_rate(self):
        quote = "A dividend of $1.25 per share."
        with patch("d2d.ai.dividend_terms.scan_rates", return_value=([], 1, [])):
            terms, rejected = passage_terms(quote, 0, {"amount": ["1.25", "$1.25 per share"]})
        self.assertEqual(terms, {})
        self.assertEqual(rejected, ["amount"])


    def test_model_value_disambiguates_multiple_rates(self):
        # Two rates ("from $X to $Y") are a semantic judgement, not a grounding
        # failure: the model's specific value must win when it is verbatim.
        q = "declared an increase in the dividend from $1.73 per share to $1.82 per share"
        terms, errors = passage_terms(q, 0, {'amount': ['1.82', 'from $1.73 per share to $1.82 per share']})
        self.assertEqual(errors, [])
        self.assertIn('amount', terms)
        self.assertEqual(terms['amount']['value'], '1.82')
        old, rejected = passage_terms(q, 0, {'amount': ['1.73', 'from $1.73 per share to $1.82 per share']})
        self.assertEqual((old, rejected), ({}, ['amount']))
    def test_same_event_disagreement_requires_human(self):
        fields=lambda a:{'amount':{'value':a,'span':[0,1],'quote':a}}
        one=dict(source={'paragraph_id':'p1'},component='regular',fields=fields('1'))
        other={**one,'fields':fields('2')}
        self.assertIn('rule_model_conflict',compare([one],[other]))
        self.assertEqual(compare([one],[one]),set())
        self.assertIn('model_found_event_missing_from_rules',compare([],[one]))
        second={**one,'source':{'paragraph_id':'p2'},'component':'special'}
        self.assertIn('model_omitted_rule_event',compare([one,second],[one],review_completed=True))
        self.assertNotIn('model_omitted_rule_event',compare([one,second],[one,second],review_completed=True))
        self.assertNotIn('model_omitted_rule_event',compare([one,second],[]))
    def test_changed_snapshot_never_produces_a_verdict(self):
        row={'ticker':'ZX','candidates':[dict(url='https://issuer.test/a',publication_date='2032-01-09',sha256='b'*64)]}
        c=build_cases([row],{'documents':[],'model':[]},self.d,['2032-01-01','2032-01-31'])[0]
        self.assertEqual(c['state'],'human_review_required');self.assertIsNone(c['official_verdict'])
        self.assertIn('missing_or_changed_evidence',[v['reason'] for v in c['issues']])
    def test_state_history_and_signed_hold_are_case_and_evidence_specific(self):
        c={'ticker':'ZX','case_id':'c','window':['2032-01-01','2032-01-31'],
           'issues':[{'reason':'rule_model_conflict','sha256':'d1','url':'https://issuer.test/a'}],
           'state':'human_review_required','documents':[{'sha256':'d1','issues':[]}],'official_verdict':None}
        with closing(sqlite3.connect(self.d/'queue.sqlite')) as db:
            setup(db)
            out=publish_research_states(db,[c]);issue=out[0]['open_review_ids'][0]
            cleared={**c,'issues':[],'state':'awaiting_event_signoff'}
            self.assertEqual(publish_research_states(db,[cleared])[0]['state'],'human_review_required')
            with self.assertRaises(ValueError):acknowledge_signed_hold(db,'c',issue,['unsigned'])
            # Simulate the existing independently authorized signoff store.
            db.execute("insert into discovery_candidate values (?,?,?,?,?,?)",('id','ZX','https://issuer.test/a','d1','{}','at'))
            db.execute("insert into discovery_signoff values (?,?,?,?,?)",('signed','digest','reviewer','at','{}'))
            db.execute("insert into discovery_decision values (?,?,?,?,?)",('id','signed','approve','id','ok'));db.commit()
            self.assertEqual(acknowledge_signed_hold(db,'c',issue,['signed'])['state'],'independent_review_recorded')
            self.assertEqual(publish_research_states(db,[cleared])[0]['state'],'independent_review_recorded')
            self.assertEqual(len(current_cases(db,'ZX')),1)
            self.assertIsNone(current_cases(db,'ZX')[0]['official_verdict'])
    def test_ordinary_missing_fields_can_recover_automatically_on_rechecked_bytes(self):
        c={'ticker':'ZX','case_id':'c','window':['2032-01-01','2032-01-31'],'state':'human_review_required',
           'issues':[{'reason':'terms_incomplete','sha256':'d1'}],'documents':[{'sha256':'d1','issues':['terms_incomplete']}]}
        with closing(sqlite3.connect(':memory:')) as db:
            publish_research_states(db,[c])
            c.update(state='awaiting_event_signoff',issues=[],documents=[{'sha256':'d1','issues':[]}])
            self.assertEqual(publish_research_states(db,[c])[0]['open_review_ids'],[])
            publish_research_states(db,[c])
            self.assertEqual(db.execute('SELECT count(*) FROM research_transition').fetchone()[0],2)
            with self.assertRaises(sqlite3.IntegrityError):db.execute('DELETE FROM research_case_version')
            db.execute("UPDATE research_case_current SET revision='tampered'")
            with self.assertRaises(ValueError):current_cases(db)

    def test_disputed_official_document_freezes_existing_and_future_matching_claims(self):
        doc='d'*64;events=self.d/'events.sqlite';journal=self.d/'decisions.sqlite'
        rule={'status':'VERIFIED','route_version':'fixture','fields':[],'reason_codes':[],
              'evidence':[],'documents':[{'doc_id':'doc','sha256':doc}]}
        one=Claim('a','XYZ','2032-01-11',fields={'amount':'1.10'})
        publish(journal,one,rule,None,0)
        other_stock=Claim('b','UVZ','2032-01-11',fields={'amount':'1.10'})
        publish(journal,other_stock,rule,None,0)
        c=dict(ticker='XYZ',case_id='investigation',window=['2032-01-01','2032-01-31'],state='human_review_required',
               issues=[{'reason':'model_omitted_rule_event','sha256':doc}],
               documents=[{'sha256':doc,'issues':['model_omitted_rule_event']}])
        with closing(sqlite3.connect(events)) as db:publish_research_states(db,[c])
        for _ in range(2):self.assertEqual(len(sync_research_holds(journal,events)['affected_claims']),1)
        by={x['ticker']:x for x in overview(journal)}
        self.assertEqual((by['XYZ']['status'],by['XYZ']['revision']),('REVIEW_REQUIRED',2))
        self.assertEqual(by['UVZ']['status'],'VERIFIED')
        future=Claim('c','XYZ','2032-01-14',fields={'amount':'1.20'})
        self.assertEqual(publish(journal,future,rule,None,0)['status'],'REVIEW_REQUIRED')
