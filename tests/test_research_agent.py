"""Controlled alternatives, permission boundaries, event identity and paid-effect recovery."""
from contextlib import closing
import hashlib
import json
from datetime import date
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from d2d import batch_audit,disclosure_search
from d2d.ai.client import FixtureClient,ModelResponse
from d2d.ai.references import _final_declaration
from d2d.net import Fetcher,Recorder,public_location
from d2d.research_agent import choose,investigate,followup_need
from d2d.research_tools import action,markup_options,xml_options,redirect_option
from d2d.model import SourceType
from d2d.research_resolution import build_cases

class Choice:
    model_id='recorded-selector'
    def __init__(self):self.prompts=[]
    def complete(self,**kwargs):
        data=json.loads(kwargs['user']);self.prompts.append(data)
        picks=[i for i,op,label,path in data['options'] if 'board' in (label+path).lower()]
        return ModelResponse(text=json.dumps({'pick':picks[0] if picks else 1}),finish_reason='stop',simulated=True,usage_known=True,input_tokens=9,output_tokens=2)

class InvestigatorTests(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory();self.addCleanup(tmp.cleanup);self.root=Path(tmp.name)
        self.cache=self.root/'snapshots'
        self.f=Fetcher(self.cache,Recorder('loop'),mode='replay',content_parse=True)
        self.start=date(2032,1,1);self.end=date(2032,1,31)
        self.home='https://ir.issuer.test/home';self.host='ir.issuer.test';self.base='https://'+self.host
        self.case={'mode':'monitor-capture','start':str(self.start),'end':str(self.end),'candidate_count':0,
             'securities':[{'ticker':'STXQ','sec':{'status':'submissions_unavailable'},'ir':{'status':'home_unavailable'},
                            'candidates':[],'review_leads':[],'attempts':[]}]}
    def put(self,url,body,ctype='text/html'):
        return self.f._write_cache(url,body.encode(),200,ctype,official=True)
    def loop(self,mode='agent',model=None,n=5):
        return investigate(self.case,entry={'ir_home':self.home},fetchers={self.host:self.f},mode=mode,model=model,
                           db_path=self.root/'case.sqlite',limits={'max_actions':n})
    def controls(self):
        one='/board-dividend';two='/quarterly-dividend'
        self.put(self.base+'/sitemap.xml',f'<urlset><url><loc>{self.base}{one}</loc></url><url><loc>{self.base}{two}</loc></url></urlset>','application/xml')
        for path,day in [(one,'2031-12-19'),(two,'2032-01-09')]:
            self.put(self.base+path,f'<html><link rel="canonical" href="{path}"><meta property="article:published_time" content="{day}"><h1>Board declares regular dividend</h1><p>The board declared a regular cash dividend of US$1.23 per share of common stock. The dividend is payable on February 12, 2032, to shareholders of record on January 27, 2032.</p></html>')
    def test_zero_candidate_replans_and_preserves_single_research_candidate(self):
        self.controls();model=Choice();res=self.loop(model=model);r=res['securities'][0]
        self.assertEqual(res['candidate_count'],1);self.assertEqual(r['candidates'][0]['publication_date'],'2032-01-09')
        self.assertEqual(r['research_agent']['authority'],'research_only');self.assertFalse(r['research_agent']['coverage_complete'])
        self.assertEqual(model.prompts[0]['gap'],'resolve_discovered_lead')
        with closing(sqlite3.connect(self.root/'case.sqlite')) as db:audit=batch_audit.read(db)
        self.assertEqual([x['observation']['outcome'] for x in audit['entries'] if x['action']=='observed'],
                         ['publisher_sitemap','outside_disclosure_window','official_candidate'])
        used=len(self.f.recorder.attempts);calls=len(model.prompts)
        self.assertEqual(self.loop(model=model),res);self.assertEqual(len(self.f.recorder.attempts),used);self.assertEqual(len(model.prompts),calls)
    def test_empty_or_denied_does_not_become_no_event(self):
        self.case['securities'][0]['attempts']=[{'url':self.home,'step':'official_ir_home','outcome':'ROBOTS_DISALLOWED'}]
        r=self.loop()['securities'][0]
        self.assertEqual(r['research_agent']['actions'],0);self.assertEqual(r['research_agent']['stop'],'no_new_permitted_leads')
        self.assertFalse(r['research_agent']['coverage_complete'])
    def test_interrupted_dispatched_url_is_not_reissued(self):
        self.controls()
        with patch('d2d.research_agent.execute',side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):self.loop(mode='rules')
        r=self.loop(mode='rules')['securities'][0]
        self.assertFalse(self.f.recorder.attempts);self.assertFalse(r['candidates'])
        with closing(sqlite3.connect(self.root/'case.sqlite')) as db:
            self.assertIn('action_uncertain',[e['action'] for e in batch_audit.read(db)['entries']])
    def test_invalid_selection_falls_back_to_permitted_menu(self):
        m=[action('search_sitemap',self.base+'/sitemap.xml','Index','policy',50)]
        for output in ({'pick':True},{'pick':1,'url':'https://other.test'},{'pick':0},{'pick':1,'query':'dividend'}):
            ans,receipt=choose(m,{'case_id':'case','ticker':'STXQ','window':[str(self.start),str(self.end)]},FixtureClient([output]),1)
            self.assertEqual(ans,m[0]);self.assertEqual(receipt['reason'],'invalid_plan')
    def test_caps_stop_without_blessing_a_partial_result(self):
        self.controls();r=self.loop(mode='rules',n=1)['securities'][0]
        self.assertEqual(r['research_agent']['actions'],1);self.assertEqual(r['research_agent']['stop'],'action_budget')
        self.assertFalse(r['candidates'])
    def test_search_api_can_never_supply_evidence_or_a_date(self):
        start,end=self.start,self.end
        spec=disclosure_search.search_options(self.host,start,end)[0]
        bad={'url':'https://unregistered.test/declares-dividend','title':'Dividend declared'}
        good={'url':self.base+'/declares-dividend','title':'Board announces dividend','seendate':'2032-01-17'}
        self.put(spec['url'],json.dumps({'articles':[bad,good]}),'application/json')
        obs=disclosure_search.execute_index(spec,{self.host:self.home},self.f,start,end)
        self.assertIsNone(obs['candidate']);self.assertEqual(len(obs['options']),1);self.assertIsNone(obs['options'][0]['published'])
        with self.assertRaises(ValueError):disclosure_search.refine(spec,'dividend domainis:other.test',start,end)
        with self.assertRaises(ValueError):disclosure_search.execute_index({**spec,'url':'https://other.test/'},{self.host:self.home},self.f,start,end)
    def test_scoped_metadata_and_safe_publisher_search(self):
        markup=b'<form method="get" action="/site-search"><input name="q" type="search"></form><form method="post" action="/search"><input name="q"></form><a href="https://other.test/release">Dividend</a>'
        opts=markup_options(markup,self.home,self.home,self.start,self.end,'hash')
        self.assertEqual(len(opts),2);self.assertTrue(all(o['tool']=='search_site' for o in opts))
        opts,kind=xml_options(f'<urlset><url><loc>{self.base}/board-dividend</loc><lastmod>2032-01-01</lastmod></url></urlset>'.encode(),self.home,self.home,self.start,self.end,'hash')
        self.assertIsNone(opts[0]['published'])
    def test_published_redirect_is_a_separate_permission_checked_step(self):
        url=self.base+'/ir/releases'
        self.assertEqual(public_location(self.home,'/ir/releases'),url)
        lead=redirect_option(self.home,'http 301 same-origin location '+url,self.home,'search_archive','archive moved')
        self.assertEqual((lead['tool'],lead['url']),('search_archive',url))
        for location in ('https://evil.test/news','http://ir.issuer.test/ir','/signin','/go?token=secret',self.home):
            self.assertIsNone(public_location(self.home,location))
    def test_missing_currency_changes_next_research_question(self):
        c=dict(sha256='0'*64,publication_date='2032-01-09',
               field_suggestions=[{'field':k,'quote':'quarterly dividend of $2.00'} for k in ('currency','distribution_amount','record_date','pay_date')])
        self.assertEqual(followup_need([c])['missing'],['currency'])
        self.assertEqual(followup_need([c])['action'],'find_corroborating_official_terms')
        c['field_suggestions'][0]['quote']='quarterly dividend of US$2.00'
        self.assertEqual(followup_need([c])['action'],'check_for_later_disclosure')
    def test_board_authorization_vs_restatement_or_conditional(self):
        self.assertTrue(_final_declaration('The directors have authorised payment of a regular cash dividend of US$1.23 per share.'))
        for template in ('If the board authorized payment of a cash dividend, it would be payable next month.',
                         'The board authorized payment of a previously declared dividend.',
                         'Last quarter the board authorized payment of a dividend.',
                         'The board has not authorized payment of a dividend.'):
            self.assertFalse(_final_declaration(template),template)

    def test_model_can_challenge_rule_exclusion_from_a_pinned_original(self):
        url=self.base+'/release';q='The directors have approved a cash distribution on the common shares.'
        raw='<html><title>Board announcement</title><p>'+q+' Final terms will be communicated separately.</p></html>'
        meta=self.put(url,raw)
        self.case['securities'][0]['ir']['dated_articles']=[dict(url=url,sha256=meta['sha256'],published='2032-01-09',in_window=True)]
        self.case['securities'][0]['attempts']=[{'step':'official_ir_release','url':url,'outcome':'OK'}]
        model=FixtureClient([{'pick':1},{'kind':'current','passage':1,'quote':q}])
        res=self.loop(model=model,n=1);row=res['securities'][0]
        self.assertEqual(len(row['candidates']),1)
        self.assertFalse(self.f.recorder.attempts)
        self.assertEqual(row['candidates'][0]['discovery_context']['quote'],q)
        case=build_cases([row],{'documents':[],'model':[]},self.cache,[str(self.start),str(self.end)])[0]
        self.assertEqual(case['state'],'human_review_required');self.assertIsNone(case['official_verdict'])
        self.assertIn('model_found_event_missing_from_rules',[x['reason'] for x in case['issues']])
