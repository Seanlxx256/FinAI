"""Controlled alternatives, permission boundaries, event identity and paid-effect recovery."""
from contextlib import closing
import hashlib
import json
from datetime import date
from pathlib import Path
import socket
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from d2d import batch_audit,disclosure_search
from d2d.ai.client import EnvHttpClient,FixtureClient,ModelResponse
from d2d.ai.references import _final_declaration
from d2d.net import Fetcher,Recorder,public_location
from d2d.research_agent import choose,investigate,followup_need,_visit_key
from d2d.research_tools import action,execute,markup_options,xml_options,redirect_option,ranked
from d2d.model import SourceType
from d2d.research_resolution import build_cases
from d2d.transport import _connect_public
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_content import make_pdf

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
    def loop(self,mode='agent',model=None,n=5,continue_search=False):
        return investigate(self.case,entry={'ir_home':self.home},fetchers={self.host:self.f},mode=mode,model=model,
                           db_path=self.root/'case.sqlite',limits={'max_actions':n},continue_search=continue_search)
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

    def test_web_search_replaces_repeated_sitemaps_and_keeps_unknown_origins_as_leads(self):
        sitemaps = [self.base+'/sections-a.xml', self.base+'/sections-b.xml']
        for url in sitemaps:
            self.put(url, '<urlset/>', 'application/xml')
        initial = [action('search_sitemap', url, 'Section sitemap', 'test', 65) for url in sitemaps]
        self.controls()
        query = disclosure_search.web_option(
            'STXQ', self.start, self.end, 'investor relations dividend history press release')
        self.put(query['url'], json.dumps({'web': {'results': [
            {'url': 'https://unknown.test/dividend', 'title': 'Issuer board declares cash dividend'},
            {'url': self.base+'/quarterly-dividend', 'title': 'Issuer board declares cash dividend',
             'description': 'An untrusted search snippet'},
        ]}}), 'application/json')
        with patch('d2d.research_agent.initial_options', return_value=initial):
            result = investigate(self.case, entry={'ir_home': self.home}, fetchers={self.host: self.f},
                                 web_fetcher=self.f, mode='rules', db_path=self.root/'case.sqlite',
                                 limits={'max_actions': 5})
        self.assertEqual(result['candidate_count'], 1)
        self.assertEqual(result['securities'][0]['candidates'][0]['url'], self.base+'/quarterly-dividend')
        with closing(sqlite3.connect(self.root/'case.sqlite')) as db:
            entries = batch_audit.read(db)['entries']
        [offer] = [e for e in entries if e['action']=='web_search_offered']
        self.assertEqual(offer['reason'], 'repeated_sitemap_navigation')
        [obs] = [e['observation'] for e in entries
                 if e['action']=='observed' and e['observation'].get('provider')=='brave']
        self.assertEqual(obs['unregistered_leads'][0]['search_rank'], 1)
        self.assertEqual(obs['options'][0]['search_rank'], 2)
        self.assertIsNone(obs['candidate'])
        self.assertFalse(any('unknown.test' in attempt.url for attempt in self.f.recorder.attempts))

    def test_openai_search_uses_existing_key_and_accounts_for_cited_leads(self):
        client = EnvHttpClient('https://api.openai.com/v1/chat/completions','test-secret','gpt-6.1-sol',
                               usage_db=self.root/'usage.sqlite')
        web = client.web_search_client()
        url = self.base+'/board-announces-cash-dividend'
        payload = dict(status='completed',model='gpt-6.1-sol',usage={'input_tokens':100,'output_tokens':20},
                       output=[{'type':'web_search_call','status':'completed','action':{'sources':[]}},
                               {'type':'message','content':[{'type':'output_text','text':'https://unbound.test/',
                                  'annotations':[{'type':'url_citation','url':url,'title':'Board announces cash dividend'}]}]}])
        with patch('d2d.ai.client.urllib.request.build_opener') as opener:
            send = opener.return_value.open
            send.return_value.__enter__.return_value.read.return_value = json.dumps(payload).encode()
            spec = disclosure_search.web_option('STXQ',self.start,self.end,openai=True)
            obs = disclosure_search.execute_openai_web(spec,{self.host:self.home},web,'STXQ','case',
                                                       self.start,self.end,5)
        request = send.call_args.args[0]
        self.assertEqual(request.full_url,'https://api.openai.com/v1/responses')
        self.assertEqual(request.headers['Authorization'],'Bearer test-secret')
        self.assertEqual(json.loads(request.data)['max_tool_calls'],1)
        self.assertEqual([candidate['url'] for candidate in obs['options'] if 'search_rank' in candidate],[url])
        self.assertEqual(obs['provider_source_count'],1)
        self.assertTrue(obs['latest_source_check_needed'])
        self.assertIsNone(obs['candidate'])
        with closing(sqlite3.connect(client.usage_store.path)) as db:
            receipt = db.execute('SELECT task,input_tokens,output_tokens,web_search_calls,cost_nusd FROM llm_event').fetchone()
        self.assertEqual(receipt,('research-web-search',100,20,1,10_400_000))

    def test_paying_agent_search_uses_exact_event_and_keeps_unapproved_origins_as_leads(self):
        url = 'https://paying-agent.test/2032/01/09/cash-dividend-notice'
        web = FixtureClient([dict(results=[{'url':url,'title':'Cash dividend notice'}],
                                  source_count=1,retained_count=1)])
        spec = disclosure_search.web_option('STXQ',self.start,self.end,
                                           'original exchange depository dividend notice',openai=True)
        spec.update(search_recovery='same_event_official_notice',
                    event_to_corroborate={'announcement':'2032-01-09','amount':'1.23','ex_date':'2032-01-27',
                                          'record_date':'2032-01-27','pay_date':'2032-02-12'})
        with patch.object(web,'complete',wraps=web.complete) as complete:
            obs = disclosure_search.execute_openai_web(spec,{self.host:self.home},web,'STXQ','case',
                                                       self.start,self.end,5)
        self.assertIn('issuer-appointed paying agent',complete.call_args.kwargs['user'])
        self.assertIn('Ex-dividend 2032-01-27',complete.call_args.kwargs['user'])
        self.assertEqual(obs['unregistered_leads'][0]['url'],url)
        self.assertNotIn(url,[o['url'] for o in obs['options']])
        self.assertIsNone(obs['candidate'])

    def test_stale_search_follows_official_catalog_to_newer_release(self):
        old = self.base+'/2032/01/09/board-announces-cash-dividend'
        out = self.base+'/2031/12/30/board-announces-cash-dividend'
        new = self.base+'/2032/01/31/board-announces-cash-dividend'
        catalog = self.base+'/all-news'
        # The search provider never returns the latest declaration.
        hits = [{'url':url,'title':'Board announces cash dividend'}
                for url in (out,old,old+'?utm_source=search')]
        web = FixtureClient([dict(results=hits,source_count=3,retained_count=3)])
        self.put(self.home, f'<html><body><a href="{catalog}">Latest news</a></body></html>')
        self.put(catalog, f'<html><body><a href="{new}">Board announces cash dividend</a></body></html>')
        self.put(new, f'<html><head><link rel="canonical" href="{new}">'
                 '<meta property="article:published_time" content="2032-01-31"></head>'
                 '<body><h1>Board declares regular dividend</h1><p>The board declared a regular cash dividend '
                 'of US$1.23 per share of common stock, payable on February 12, 2032, to shareholders '
                 'of record on February 3, 2032.</p></body></html>')
        with patch('d2d.research_agent.initial_options',return_value=[]):
            result = investigate(self.case,entry={'ir_home':self.home},fetchers={self.host:self.f},
                                 web_model=web,mode='rules',db_path=self.root/'case.sqlite',
                                 limits={'max_actions':5})
        candidates = result['securities'][0]['candidates']
        self.assertEqual([(c['url'],c['publication_date']) for c in candidates],[(new,'2032-01-31')])
        accessed = [attempt.url for attempt in self.f.recorder.attempts]
        self.assertEqual(accessed[:3],[self.home,catalog,new])
        self.assertNotIn(out,accessed)
        with closing(sqlite3.connect(self.root/'case.sqlite')) as db:
            entries = batch_audit.read(db)['entries']
        [search] = [e['observation'] for e in entries
                    if e['action']=='observed' and e['observation'].get('provider')=='openai']
        self.assertEqual([hit['decision'] for hit in search['search_hits']],
                         ['outside_window_hint','queued','duplicate'])

    def test_openai_preserves_later_provider_sources_and_completed_tool_items(self):
        client = EnvHttpClient('https://api.openai.com/v1/responses','test-secret','gpt-6.1-sol',
                               profile='responses_web',usage_db=self.root/'usage.sqlite')
        earlier = [{'url': f'{self.base}/stories/{i}'} for i in range(15)]
        latest = self.base+'/2032/01/31/board-announces-cash-dividend'
        payload = {'status':'incomplete','output':[
            {'type':'web_search_call','status':'completed','action':{'sources':earlier}},
            {'type':'web_search_call','status':'completed','action':{'sources':[{'url':latest}]}},
        ]}
        response = client._web_sources(payload,ModelResponse())
        self.assertTrue(response.ok)
        self.assertEqual(response.web_search_calls,2)
        data = json.loads(response.text)
        self.assertEqual((data['source_count'],data['retained_count'],data['response_status']),(16,16,'incomplete'))
        self.assertEqual(data['results'][-1]['url'],latest)

    def test_blocked_official_origin_replans_and_reads_a_ticker_bound_sec_release(self):
        official = 'https://www.sec.gov/Archives/edgar/data/1234/000000123432000001/ex99.htm'
        other = official.replace('/1234/','/5678/')
        identity = 'https://data.sec.gov/submissions/CIK0000001234.json'
        summary = {'cik':'1234','tickers':['STXQ'],'filings':{'recent':{
            'filingDate':['2032-01-09'],'form':['8-K'],'accessionNumber':['0000001234-32-000001']}}}
        meta = self.put(identity,json.dumps(summary),'application/json')
        self.case['securities'][0]['sec'] = dict(status='examined',cik='1234',identity_sha256=meta['sha256'])
        self.put(official,'<html><body><h1>Board declares regular cash dividend</h1><p>The board declared a regular '
                 'cash dividend of US$1.23 per share of common stock, payable on February 12, 2032 to '
                 'shareholders of record on January 27, 2032.</p></body></html>')
        search = FixtureClient([[{'url':other,'title':''},{'url':official,'title':''}]])
        home = action('search_archive',self.home,'Investor news','test',110)
        denied = dict(url=self.home,sha256=None,options=[],candidate=None,lead=None,
                      outcome='robots: unavailable',suspend_host=self.host)
        def reply(spec,*args):
            return denied if spec['url']==self.home else execute(spec,*args)
        with patch('d2d.research_agent.initial_options',return_value=[home]), \
             patch('d2d.research_agent.execute',side_effect=reply):
            result = investigate(self.case,entry={'ir_home':self.home},fetchers={self.host:self.f},
                                 web_model=search,sec_fetcher=self.f,mode='rules',db_path=self.root/'case.sqlite')
        [candidate] = result['securities'][0]['candidates']
        self.assertEqual((candidate['url'],candidate['source_type']),(official,SourceType.REGULATOR.value))
        self.assertEqual([a.url for a in self.f.recorder.attempts],[official])
        with closing(sqlite3.connect(self.root/'case.sqlite')) as db:
            offers = [e['reason'] for e in batch_audit.read(db)['entries'] if e['action']=='web_search_offered']
        self.assertEqual(offers[0],'official_origin_unavailable')

    def test_discovery_search_cannot_narrow_the_window_to_an_old_month(self):
        spec = disclosure_search.web_option('STXQ',self.start,self.end,openai=True)
        task = {'case_id':'case','ticker':'STXQ','window':[str(self.start),str(self.end)]}
        for query in ('September 2031 dividend announced','Q4 2031 dividend','latest dividend 20310930'):
            selected,receipt = choose([spec],task,FixtureClient([{'pick':1,'query':query}]),1)
            self.assertEqual(selected,spec)
            self.assertEqual(receipt['reason'],'web_query_refinement_rejected')
        selected,receipt = choose([spec],task,FixtureClient([{'pick':1,'query':'official common stock dividend'}]),1)
        self.assertNotEqual(selected['url'],spec['url'])

    def test_xml_index_excludes_non_disclosure_sitemap_branches(self):
        paths = ['/sitemaps/store/catalog.xml','/products/devices/sitemap.xml',
                 '/press-releases/sitemap.xml','/sitemap.xml']
        xml = '<sitemapindex>'+''.join(f'<sitemap><loc>{self.base}{p}</loc></sitemap>' for p in paths)+'</sitemapindex>'
        options,_ = xml_options(xml.encode(),self.home,self.home,self.start,self.end,'fixture')
        self.assertEqual([o['url'] for o in options],[self.base+p for p in paths[2:]])

    def test_sec_pinned_website_adds_exact_origin_for_matching_ticker_and_cik(self):
        home = 'https://news.issuer.test/investors'
        body = '<a href="/board-declares-dividend">Board declares dividend</a>'
        self.put(home, '<html><body>'+body+'</body></html>')
        release = 'https://news.issuer.test/board-declares-dividend'
        self.put(release, '<html><head><link rel="canonical" href="'+release+'">'
                 '<meta property="article:published_time" content="2032-01-09"></head>'
                 '<body><h1>Board declares regular dividend</h1><p>The board declared a regular cash dividend '
                 'of US$1.23 per share of common stock, payable on February 12, 2032, to '
                 'shareholders of record on January 27, 2032.</p></body></html>')
        url = 'https://data.sec.gov/submissions/CIK0000001234.json'
        meta = self.put(url, json.dumps({'cik': '1234', 'tickers': ['STXQ'], 'investorWebsite': home,
                                        'website': 'http://untrusted.test/'}), 'application/json')
        row = self.case['securities'][0]
        row['sec'] = dict(status='examined', cik='1234', identity_sha256=meta['sha256'])
        opened = []
        def create(host):
            opened.append(host)
            return self.f
        result = investigate(self.case, entry={}, fetchers={}, mode='rules', db_path=self.root/'case.sqlite',
                             issuer_fetcher_factory=create, evidence_cache=self.cache)
        self.assertEqual(opened, ['news.issuer.test'])
        self.assertEqual([c['url'] for c in result['securities'][0]['candidates']], [release])
        row['ticker'] = 'OTHER'
        investigate(self.case, entry={}, fetchers={}, mode='rules', db_path=self.root/'wrong.sqlite',
                    issuer_fetcher_factory=create, evidence_cache=self.cache)
        self.assertEqual(opened, ['news.issuer.test'])

    def test_exchange_profile_confirms_a_search_lead_without_trusting_other_links(self):
        self.controls()
        release = self.base+'/quarterly-dividend'
        unrelated = 'https://outside.test/board-declares-dividend'
        identity_url = 'https://data.sec.gov/submissions/CIK0000001234.json'
        meta = self.put(identity_url,json.dumps({'cik':1234,'tickers':['STXQ'],'exchanges':['Nasdaq'],
                                                'name':'Fixture Issuer Inc.'}),'application/json')
        self.case['securities'][0]['sec'] = dict(status='examined',cik='1234',identity_sha256=meta['sha256'])
        profile = 'https://www.nasdaq.com/market-activity/stocks/stxq'
        self.put(profile,f'<html><body><main><h1>Fixture Issuer Inc. Common Stock (STXQ)</h1>'
                 f'<nav><a href="{unrelated}">Company Website</a></nav>'
                 f'<p>Listed company profile and investor information.</p>'
                 f'<a href="{self.home}">Company Website</a></main></body></html>')
        hits=[{'url':u,'title':'Board announces quarterly cash dividend'} for u in (release,unrelated)]
        web=FixtureClient([dict(results=hits,source_count=2,retained_count=2)])
        opened=[]
        def bind(host):
            opened.append(host)
            return self.f
        result=investigate(self.case,entry={},fetchers={},mode='rules',web_model=web,
                           db_path=self.root/'exchange.sqlite',limits={'max_actions':5},
                           identity_fetcher=self.f,issuer_fetcher_factory=bind,evidence_cache=self.cache)
        self.assertEqual(opened,[self.host])
        self.assertEqual([c['url'] for c in result['securities'][0]['candidates']],[release])
        self.assertNotIn(unrelated,[a.url for a in self.f.recorder.attempts])
        with closing(sqlite3.connect(self.root/'exchange.sqlite')) as db:
            proof,=[e['observation'] for e in batch_audit.read(db)['entries']
                    if e.get('observation',{}).get('confirmed_origins')]
        self.assertEqual(proof['confirmed_origins'][self.host]['security_identity']['sha256'],meta['sha256'])
        self.assertEqual(proof['url'],profile)
        for wrong in ('Other Inc. Common Stock (STXQ)','Fixture Issuer Inc. Common Stock (OTHER)'):
            with self.subTest(heading=wrong):
                meta = self.put(profile,f'<html><body><main><h1>{wrong}</h1><p>Investor and company profile.</p>'
                               f'<a href="{self.home}">Company Website</a></main></body></html>')
                from d2d.issuer_origin import pinned_origins
                self.assertEqual(pinned_origins(self.cache,self.case['securities'][0],profile,meta['sha256']),{})

    def test_rules_switch_to_exchange_bound_issuer_after_sec_robots_denial(self):
        identity = 'https://data.sec.gov/submissions/CIK0000001234.json'
        meta = self.put(identity, json.dumps({'cik': 1234, 'tickers': ['STXQ'], 'exchanges': ['Nasdaq'],
                                             'name': 'Fixture Issuer Inc.'}), 'application/json')
        row = self.case['securities'][0]
        row['sec'] = dict(status='examined', cik='1234', identity_sha256=meta['sha256'])
        row['attempts'] = [dict(url='https://www.sec.gov/Archives/edgar/data/1234/filing',
                                step='sec_filing_index', outcome='ROBOTS_DISALLOWED',
                                detail='robots.txt returned 401/403; whole host off limits')]
        profile = 'https://www.nasdaq.com/market-activity/stocks/stxq'
        self.put(profile, f'<main><h1>Fixture Issuer Inc. Common Stock (STXQ)</h1>'
                          f'<p>An official listed company profile for investors.</p>'
                          f'<a href="{self.home}">Company Website</a></main>')
        self.controls()
        self.put(self.home, '<html><body><h1>Investors</h1><p>Official releases</p>'
                            '<a href="/quarterly-dividend">Board declares regular cash dividend</a></body></html>')
        result = investigate(self.case, entry={}, fetchers={}, mode='rules',
                             db_path=self.root/'fallback.sqlite', identity_fetcher=self.f,
                             issuer_fetcher_factory=lambda host: self.f, evidence_cache=self.cache)
        self.assertEqual([c['url'] for c in result['securities'][0]['candidates']],
                         [self.base+'/quarterly-dividend'])
        self.assertEqual([a.url for a in self.f.recorder.attempts[:3]],
                         [profile, self.home, self.base+'/quarterly-dividend'])

    def test_sec_website_confirmation_is_bound_to_the_primary_annual_filing_and_date(self):
        from d2d.issuer_origin import execute_profile, filing_option, pinned_origins
        identity='https://data.sec.gov/submissions/CIK0000001234.json'
        record={'form':['10-K','10-K'],'filingDate':['2032-02-01','2031-02-01'],
                'accessionNumber':['0000001234-32-000001','0000001234-31-000001'],
                'primaryDocument':['annual-new.htm','annual.htm']}
        meta=self.put(identity,json.dumps({'cik':1234,'name':'Fixture Issuer Inc.','tickers':['STXQ'],
                                          'filings':{'recent':record}}),'application/json')
        row=self.case['securities'][0]
        row['sec']=dict(status='examined',cik='1234',identity_sha256=meta['sha256'])
        opt=filing_option(row,self.cache,self.end)
        self.assertTrue(opt['url'].endswith('/000000123431000001/annual.htm'))
        html='<html><body><h1>Annual report</h1><p>Our investor relations website is at https://ir.issuer.test/home.</p>'
        self.put(opt['url'],html+'</body></html>')
        result=execute_profile(opt,row,self.f,self.end)
        self.assertEqual(result['outcome'],'issuer_origin_confirmed')
        self.assertEqual(result['confirmed_origins'][self.host]['home'],self.home)
        self.assertIsNone(result['candidate'])
        # A unique explicitly designated IR site outranks a corporate subsite.
        clash=self.put(opt['url'],html+'<p>Our corporate website is at https://second.test/.</p></body></html>')
        self.assertEqual(pinned_origins(self.cache,row,opt['url'],clash['sha256'],self.end)[self.host]['home'],self.home)
        # Two conflicting explicitly designated IR sites still require review.
        clash2=self.put(opt['url'],html+'<p>Our investor relations website is at https://ir2.issuer.test/.</p></body></html>')
        self.assertEqual(pinned_origins(self.cache,row,opt['url'],clash2['sha256'],self.end),{})

    def test_release_shell_recovers_only_a_linked_same_origin_article(self):
        shell = self.base+'/board-dividend-shell'
        release = self.base+'/quarterly-dividend'
        self.controls()
        self.put(shell, '<html><head><link rel="canonical" href="'+release+'">'
                 '<link rel="alternate" type="text/html" href="https://unknown.test/board-dividend">'
                 '<link rel="alternate" type="text/html" href="/investors">'
                 '</head><body><table><tr><td>{{ExDate}}</td><td>{{RecordDate}}</td>'
                 '<td>${{DividendAmount}}</td><td>{{PayDate}}</td></tr></table></body></html>')
        initial = [action('read_release', shell, 'Board declares dividend', 'test', 90)]
        with patch('d2d.research_agent.initial_options', return_value=initial):
            result = self.loop(mode='rules')
        self.assertEqual([c['url'] for c in result['securities'][0]['candidates']], [release])
        with closing(sqlite3.connect(self.root/'case.sqlite')) as db:
            steps = [e['observation'] for e in batch_audit.read(db)['entries'] if e['action']=='observed']
        self.assertEqual([s['outcome'] for s in steps], ['template_shell','official_candidate'])
        self.assertEqual([(x['url'], x['copy_relation']) for x in steps[0]['options']], [(release,'canonical')])
        self.assertEqual(steps[0]['options'][0]['origin'], steps[0]['sha256'])

    def test_dated_shell_can_supply_exact_pdf_without_authorizing_its_host(self):
        shell = self.base+'/quarterly-cash-dividend-announcement/default.aspx'
        pdf_url = 'https://files.cdn.test/releases/quarterly-cash-dividend-announcement-2032.pdf'
        self.put(shell, '<html><head><link rel="canonical" href="'+shell+'">'
                 '<meta property="article:published_time" content="2032-01-09"></head><body>'
                 '<a href="'+pdf_url+'">Download this release PDF</a>'
                 '<a href="https://files.cdn.test/other.pdf">Download other PDF</a>'
                 '<table><tr><td>{{ExDate}}</td><td>{{RecordDate}}</td><td>{{Amount}}</td>'
                 '<td>{{PayDate}}</td></tr></table></body></html>')
        pdf = make_pdf(['Board declares regular dividend.',
                        'The board declared a regular cash dividend of US$1.23 per share of common stock.',
                        'The dividend is payable on February 12, 2032, to shareholders of record on January 27, 2032.'])
        self.f._write_cache(pdf_url,pdf,200,'application/pdf',official=True)
        spec = action('read_release',shell,'Cash dividend announcement','test',90)
        with patch('d2d.research_agent.initial_options', return_value=[spec]):
            result = investigate(self.case, entry={'ir_home':self.home}, fetchers={self.host:self.f},
                                 mode='rules', db_path=self.root/'case.sqlite',
                                 issuer_fetcher_factory=lambda host:self.f, evidence_cache=self.cache)
        [candidate] = result['securities'][0]['candidates']
        self.assertEqual(candidate['url'],pdf_url)
        self.assertEqual(candidate['publication_date'],'2032-01-09')
        self.assertEqual(candidate['issuer_publication_reference']['url'],shell)
        self.assertEqual([a.url for a in self.f.recorder.attempts],[shell,pdf_url])

    def test_registered_corporate_navigation_can_bind_sibling_newsroom(self):
        home = 'https://www.issuer.com/investors'
        sibling = 'https://news.issuer.com/releases'
        self.put(home, '<html><body><a href="'+sibling+'">Company news</a>'
                 '<a href="https://outside.com/news">Company news</a></body></html>')
        self.put(sibling,'<html><body><h1>Official press releases</h1></body></html>')
        with patch('d2d.research_agent.initial_options',
                   return_value=[action('search_archive',home,'Investor home','test',90)]):
            investigate(self.case,entry={'ir_home':home},fetchers={'www.issuer.com':self.f},
                        mode='rules',db_path=self.root/'case.sqlite',
                        issuer_fetcher_factory=lambda host:self.f,evidence_cache=self.cache)
        with closing(sqlite3.connect(self.root/'case.sqlite')) as db:
            [bound] = [e for e in batch_audit.read(db)['entries'] if e['action']=='official_origin_linked']
        self.assertEqual((bound['home'],bound['from_url']),(sibling,home))
        self.assertEqual([a.url for a in self.f.recorder.attempts],[home,sibling])

    def test_dynamic_origin_cannot_connect_to_a_private_resolution(self):
        answers = [(socket.AF_INET,socket.SOCK_STREAM,6,'',('127.0.0.1',443)),
                   (socket.AF_INET6,socket.SOCK_STREAM,6,'',('fc00::1',443,0,0))]
        with patch('d2d.transport.socket.getaddrinfo',return_value=answers), \
             patch('d2d.transport.socket.create_connection') as connect:
            with self.assertRaisesRegex(OSError,'no public address'):
                _connect_public(('news.example.com',443),timeout=1)
        connect.assert_not_called()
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
        m=[action('search_site',self.base+'/search?q=dividend','Observed form','policy',80)]
        for query in ('https://outside.test','dividend&redirect=outside','dividend domainis:outside.test'):
            ans,receipt=choose(m,{'case_id':'case','ticker':'STXQ','window':[str(self.start),str(self.end)]},
                               FixtureClient([{'pick':1,'query':query}]),1)
            self.assertEqual(ans,m[0]);self.assertEqual(receipt['reason'],'invalid_plan')
    def test_caps_stop_without_blessing_a_partial_result(self):
        self.controls();r=self.loop(mode='rules',n=1)['securities'][0]
        self.assertEqual(r['research_agent']['actions'],1);self.assertEqual(r['research_agent']['stop'],'action_budget')
        self.assertFalse(r['candidates'])

    def test_budget_checkpoint_continues_unattempted_actions_in_the_same_case(self):
        self.controls()
        first=self.loop(mode='rules',n=1)['securities'][0]
        self.assertEqual(first['research_agent']['continuation']['state'],'ready')
        self.assertTrue(first['research_agent']['continuation']['frontier'])
        second=self.loop(mode='rules',n=1,continue_search=True)['securities'][0]
        final=self.loop(mode='rules',n=1,continue_search=True)['securities'][0]
        self.assertEqual(final['candidates'][0]['publication_date'],'2032-01-09')
        self.assertEqual(first['research_agent']['case_id'],final['research_agent']['case_id'])
        self.assertEqual(final['research_agent']['rounds'],3)
        self.assertFalse(final['research_agent']['coverage_complete'])
        self.assertEqual(len({a.url for a in self.f.recorder.attempts}),3)
        self.assertEqual(len(self.f.recorder.attempts),3)
        self.assertEqual(second['research_agent']['continuation']['state'],'ready')
        self.assertEqual(self.loop(mode='rules',n=1,continue_search=True)['securities'][0],final)

    def test_navigation_tracking_does_not_hide_distinct_pages(self):
        url=self.base+'/archive?page=2'
        self.assertEqual(_visit_key(url+'&utm_source=mailer#news'),_visit_key(url))
        self.assertNotEqual(_visit_key(url),_visit_key(self.base+'/archive?page=3'))

    def test_date_in_publisher_list_prioritizes_the_current_repeated_headline(self):
        markup=b"""<article><a href="/dividend-declared-a9">Board declares cash dividend</a>
        <span>Published on November 4, 2031 | Press release</span></article>
        <article><a href="/dividend-declared-b8">Board declares cash dividend</a>
        <span>Published on January 20, 2032 | Press release</span></article>
        <article><a href="/dividend-declared-c7">Board declares cash dividend</a>
        <span>Published on January 9, 2032 | Press release</span></article>"""
        menu=ranked(markup_options(markup,self.home,self.home,self.start,self.end,'list-snapshot'))
        self.assertEqual([x['url'].rsplit('-',1)[1] for x in menu],['b8','c7'])
        self.assertEqual(menu[0]['listing_date'],'2032-01-20')
        self.assertIsNone(menu[0]['published'])

    def test_outage_still_visits_registered_archive_and_vendor_catalog(self):
        from d2d.release_recovery import publisher_index
        row=self.case['securities'][0]
        row['sec']={'status':'submissions_unavailable','cik':'1234'}
        row['attempts']=[dict(url=self.home,step='official_ir_home',outcome='ROBOTS_DISALLOWED')]
        alternate='https://media.issuer.test/news'
        self.put(alternate,'<html><h1>Issuer news</h1></html>')
        directory=publisher_index(row['ticker'])
        release='https://www.nasdaq.com/press-release/board-declares-dividend'
        self.put(directory,f'<html><a href="{release}">Board declares dividend</a></html>')
        self.put(release,'<html><article>Issuer release</article></html>')
        result=investigate(self.case,entry={'ir_home':self.home,'official_archives':[alternate]},
            fetchers={self.host:self.f,'media.issuer.test':self.f},mode='rules',
            publisher_fetcher=self.f,db_path=self.root/'case.sqlite')
        row=result['securities'][0]
        self.assertFalse(row['candidates'])
        self.assertNotIn('attributed_release_leads',row)
        self.assertEqual([a['url'] for a in row['attempts'][1:]],[alternate,directory,release])
        with closing(sqlite3.connect(self.root/'case.sqlite')) as db:
            observations=[e['observation'] for e in batch_audit.read(db)['entries'] if e['action']=='observed']
        self.assertEqual(observations[-1]['outcome'],'attribution_or_scope_unresolved')

    def test_currency_followup_uses_the_issuer_search_form_without_an_index_service(self):
        row=self.case['securities'][0]
        row['candidates']=[dict(url=self.base+'/original',sha256='original',publication_date='2032-01-09',
                                field_suggestions=[{'field':name} for name in ('distribution_amount','pay_date','record_date')])]
        captured=self.put(self.home,'<form action="/search"><input type="search" name="q"></form>')
        row['ir']['archive_pages']=[dict(url=self.home,sha256=captured['sha256'])]
        url=self.base+'/search?q=dividend+currency+2032'
        self.put(url,'<html><h1>Official search results</h1></html>')
        self.loop(mode='rules',n=5)
        with closing(sqlite3.connect(self.root/'case.sqlite')) as db:
            planned=[e['selected'] for e in batch_audit.read(db)['entries'] if e['action']=='planned']
        self.assertEqual(planned[0]['url'],url)
        self.assertEqual(planned[0]['evidence_need'],'original')

    def test_planner_receives_grounded_gap_after_read_and_refines_official_search(self):
        page=self.put(self.home,'<form action="/search"><input type="search" name="q"></form>')
        self.case['securities'][0]['ir']['archive_pages']=[dict(url=self.home,sha256=page['sha256'])]
        original=self.base+'/board-declares-dividend'
        corroboration=self.base+'/issuer-confirms-dividend'
        self.put(self.base+'/search?q=dividend',f'<a href="{original}">Board declares dividend</a>')
        self.put(self.base+'/search?q=dividend+US+dollars+2032',
                 f'<a href="{corroboration}">Issuer declares dividend in U.S. dollars</a>')
        template=('<link rel="canonical" href="{url}"><meta property="article:published_time" content="2032-01-09">'
                  '<p>The board declared a regular cash dividend of {currency}1.23 per share of common stock, '
                  'payable on February 12, 2032 to holders of record on January 27, 2032.</p>')
        self.put(original,template.format(url=original,currency='$'))
        self.put(corroboration,template.format(url=corroboration,currency='US$'))
        calls=[]
        class Planner:
            model_id='test-controlled-planner'
            def complete(self,**kwargs):
                task=json.loads(kwargs['user'])
                calls.append(task)
                return ModelResponse(text='{"pick":1,"query":"dividend US dollars 2032"}',finish_reason='stop',simulated=True)
        result=self.loop(model=Planner(),n=6)
        self.assertEqual(result['candidate_count'],2)
        self.assertEqual(len(calls),1)
        self.assertEqual(calls[0]['replan_trigger'],'targeted_evidence_gap')
        self.assertEqual(calls[0]['terms_to_investigate']['fields']['amount'],'1.23')
        self.assertEqual(calls[0]['terms_to_investigate']['missing'],['currency'])
        self.assertEqual(result['securities'][0]['research_agent']['remaining_evidence_need']['missing'],[])
        with closing(sqlite3.connect(self.root/'case.sqlite')) as db:
            entries=batch_audit.read(db)['entries']
        planning=next(x for x in entries if x['action']=='planning_reserved')
        self.assertEqual(planning['step'],3)
        self.assertTrue(any(x['action']=='evidence_assessed' and x['seq']<planning['seq'] for x in entries))
        from d2d import us_batch
        batch=self.root/'research.sqlite'
        window=[str(self.start),str(self.end)]
        us_batch.initialize(batch,['STXQ'],*window,[self.cache],manifests=[result])
        us_batch.run(batch,max_jobs=8,total_model_calls=0,total_model_tokens=0)
        case=build_cases(result['securities'],us_batch.report(batch),self.cache,window)[0]
        doc=next(d for d in case['documents'] if d['url']==original)
        self.assertEqual(doc['rule_events'][0]['currency_corroboration']['sources'][0]['url'],corroboration)
        self.assertIsNone(case['official_verdict'])

    def test_denied_issuer_automatically_reaches_attributed_release_index(self):
        from d2d.release_recovery import publisher_index
        ticker='STXQ'
        row=self.case['securities'][0]
        row['sec']={'status':'examined','cik':'1234'}
        row['attempts']=[dict(url=self.home,step='official_ir_home',outcome='ROBOTS_DISALLOWED')]
        self.put('https://data.sec.gov/submissions/CIK0000001234.json',
                 json.dumps({'cik':'1234','name':'Example Tools Corp','tickers':[ticker]}),'application/json')
        directory=publisher_index(ticker)
        url='https://www.nasdaq.com/press-release/example-tools-quarterly-dividend'
        self.put(directory,f'<html><a href="{url}">Example Tools declares quarterly dividend</a></html>')
        self.put(url,'''<html><article><p>Published</p><p>Jan 9, 2032 6:15am EDT</p>
                  <p>Example Tools Corporation (NYSE: STXQ) published its results.</p><p>
                  The board declared a regular quarterly dividend of $1.00 per share, payable February 12, 2032
                  to shareholders of record on January 27, 2032.</p><p>
                  https://www.businesswire.com/news/home/20320109123456/en/</p>
                  <p>Source: Example Tools Corporation</p><p>The views and opinions expressed herein</p></article></html>''')
        output=investigate(self.case,entry={'ir_home':self.home},fetchers={self.host:self.f},mode='rules',
                           publisher_fetcher=self.f,db_path=self.root/'case.sqlite')
        r=output['securities'][0]
        self.assertEqual(r['research_agent']['actions_by_type'],{'navigate':1,'read':1})
        self.assertFalse(r['candidates'])
        self.assertEqual(r['attributed_release_leads'][0]['source_role'],'VENDOR')
        self.assertEqual(r['attributed_release_leads'][0]['events'][0]['field_evidence']['amount']['value'],'1.00')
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
        c['field_suggestions'][0]['value']='CAD'
        self.assertEqual(followup_need([c])['missing'],['currency'])
        c['field_suggestions'][0]['value']='USD'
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
        model=FixtureClient([{'kind':'current','passage':1,'quote':q}])
        res=self.loop(model=model,n=1);row=res['securities'][0]
        self.assertEqual(len(row['candidates']),1)
        self.assertFalse(self.f.recorder.attempts)
        self.assertEqual(row['candidates'][0]['discovery_context']['quote'],q)
        case=build_cases([row],{'documents':[],'model':[]},self.cache,[str(self.start),str(self.end)])[0]
        self.assertEqual(case['state'],'human_review_required');self.assertIsNone(case['official_verdict'])
        self.assertIn('model_found_event_missing_from_rules',[x['reason'] for x in case['issues']])
