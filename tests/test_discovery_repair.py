import json
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from d2d.disclosure_inputs import feed_entries, preferred_headline, dateline_days
from d2d.extract import RECORD_RX
from d2d.net import Fetcher,Recorder
from d2d.sources.sec import SUBMISSIONS_URL
from d2d.us_discovery import _links, discover
from d2d import us_batch
from tools.grade_independent_discovery import expected_terms,terms_by_document,read_sealed
from tools.run_independent_discovery import reference_data, run as run_capture

class IsolatedDiscoveryTests(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.f=Fetcher(self.root/'snaps',Recorder('test'),mode='replay')
        self.home='https://press.example.test/ir'
        self.origin='https://press.example.test'
        self.start=date(2031,3,1);self.end=date(2031,3,31)
    def put(self,url,text,ctype='text/html'):
        self.f._write_cache(url,text.encode(),200,ctype,official=True)
    def links(self,pages=2,limit=2):
        return _links(self.f,dict(ir_home=self.home),self.start,self.end,limit,max_pages=pages)
    def feed(self,rows):
        self.put(self.home,'<link rel="alternate" type="application/rss+xml" href="/feed">News')
        self.put(self.origin+'/feed','<rss><channel>'+''.join(
          f'<item><link>{url}</link><title>Dividend declared</title><pubDate>{d}</pubDate></item>' for url,d in rows)+'</channel></rss>','application/rss+xml')
    def test_publisher_feed_is_navigation_only_newest_wins_under_budget(self):
        old,new=self.origin+'/release/one',self.origin+'/release/two'
        for seq in [[(old,'2031-03-01'),(new,'2031-03-25')],[(new,'2031-03-25'),(old,'2031-03-01')]]:
            self.feed(seq+[('https://other.test/foreign','2031-03-30')])
            self.put(new,'<h1>Quarterly dividend approved</h1>')
            docs,ir=self.links(limit=1)
            self.assertEqual([(d.url,d.published_at) for d in docs],[(new,'2031-03-25')])
            self.assertTrue(ir['budget_limited'])
        self.assertFalse(feed_entries(b'<!DOCTYPE x><rss/>',self.home))
    def test_do_not_replace_conflicts_with_feed_date(self):
        url=self.origin+'/r'
        for markup,rows,reason in [
            ('<link rel="canonical" href="/other">',[(url,'2031-03-05')],'publisher_identity_mismatch'),
            ('<link rel="canonical" href="/r"><meta name="articleDate" content="2031-03-12">',[(url,'2031-03-05')],'publisher_dates_disagree'),
            ('<link rel="canonical" href="/r"><meta name="articleDate" content="bad">',[(url,'2031-03-05')],'publication_metadata_invalid'),
            ('',[(url,'2031-03-05'),(url,'2030-05-05')],'publisher_dates_disagree')]:
            self.feed(rows); self.put(url,markup+'<p>Approval of quarterly dividend.</p>')
            docs,ir=self.links()
            self.assertFalse(docs)
            self.assertEqual(ir['unresolved_articles'][0]['reason'],reason)
    def test_official_news_hub_has_separate_page_budget(self):
        self.put(self.home,'<a href="/press-room">Press releases</a>')
        self.put(self.origin+'/press-room','<a href="/x3">Quarterly dividend</a>')
        self.put(self.origin+'/x3','<link rel="canonical" href="/x3"><meta name="DC.Date.Issued" content="March 5, 2031">Board release.')
        docs,ir=self.links(limit=1)
        self.assertEqual([(d.url,d.published_at) for d in docs],[(self.origin+'/x3','2031-03-05')])
        self.assertEqual(len(ir['archive_pages']),2)
        self.assertEqual(ir['links_attempted'],1)
    def test_undated_declaration_remains_auditable_gap(self):
        self.put(self.home,'<a href="/announce-dividend">Cash dividend</a>')
        self.put(self.origin+'/announce-dividend','The board declared a quarterly cash dividend of $0.78 per share of common stock. It is payable on March 22, 2031.')
        self.put(SUBMISSIONS_URL.format(cik=91),json.dumps({'cik':91,'filings':{'recent':{},'files':[]}}),'application/json')
        rep=discover(self.f,['ZXT'],self.start,self.end,issuer_registry={'ZXT':{'ir_home':self.home}},registered_ciks={'ZXT':91})
        row=rep['securities'][0];self.assertFalse(row['candidates'])
        self.assertEqual(row['review_leads'][0]['reason'],'publication_date_unresolved')
        db=self.root/'audit.sqlite'
        us_batch.initialize(db,['ZXT'],str(self.start),str(self.end),[self.f.cache_dir],manifests=[rep])
        us_batch.run(db)
        status=us_batch.report(db)['coverage'][0]
        self.assertIn('unresolved_discovery_leads',status['coverage_gaps'])
        self.assertEqual(status['discovery_outcome'],'source_gap')
    def test_scope_and_record_date_do_not_cross_security_or_sentence(self):
        for sym in ('QT','ZXV','AB.C'):
            text=f'shareholders of record of {sym} common stock as of the close of business March 17, 2031'
            self.assertIn('March 17',RECORD_RX.search(text).group('d'))
        self.assertIsNone(RECORD_RX.search('holders of record of ZXT. Common stock on March 7, 2031'))
        self.assertIsNone(RECORD_RX.search('holders of record of preferred shares. Common stock paid on March 7, 2031'))
        self.assertTrue(preferred_headline(SimpleNamespace(text='Preferred stock terms.',title='Dividends on preferred stock',snapshot_path=None)))
        self.assertFalse(preferred_headline(SimpleNamespace(text='Dividend on common stock also announced.',title='Dividends on preferred stock',snapshot_path=None)))
        self.assertFalse(dateline_days('<p>It will be payable on March 10, 2031 /PRNewswire/ -- to holders</p>'))
    def test_reference_columns_are_scoped_to_identity_and_home(self):
        (self.root/'universe').write_text('ZXT')
        (self.root/'watchlist.json').write_text(json.dumps({'issuers':{'ZXT':91},'answer':'poison'}))
        (self.root/'ir.json').write_text(json.dumps({'ZXT':{'ir_home':self.home,'release':'poison'}}))
        self.assertEqual(reference_data(self.root/'universe',self.root),({'ZXT':91},{'ZXT':{'ir_home':self.home}}))
    def test_cold_run_uses_only_new_cache_and_seals_all_tickers(self):
        from tools.grade_independent_discovery import grade
        from contextlib import redirect_stdout
        from io import StringIO
        tickers=('ZXT','YXQ')
        (self.root/'symbols').write_text(' '.join(tickers))
        (self.root/'watchlist.json').write_text(json.dumps({'issuers':dict(zip(tickers,(91,92)))}))
        homes={t:{'ir_home':f'https://{t.lower()}.example.test/ir'} for t in tickers}
        (self.root/'ir.json').write_text(json.dumps(homes))
        outside=self.root/'teacher-answer.json'
        outside.write_text('[]')
        a=SimpleNamespace(symbols=self.root/'symbols',registry=self.root,start=self.start,end=self.end,
                          model='off',model_env=None,out=self.root/'sealed-run')
        def official(url,**kwargs):
            if 'submissions/' in url:
                cik=int(url.split('CIK')[1].split('.')[0])
                return json.dumps({'cik':cik,'filings':{'recent':{'form':['10-Q'],'filingDate':['2031-02-01'],
                        'primaryDocument':['p.htm'],'accessionNumber':['0000000091-31-000001']},'files':[]}}).encode(),200,'application/json',''
            return b'<html><p>News is temporarily unavailable</p></html>',200,'text/html',''
        read_bytes=Path.read_bytes
        def prohibit(path):
            if path==outside or path.name=='predictions.json':raise AssertionError('read of labels or predictions while capturing')
            return read_bytes(path)
        with patch('d2d.robots.RobotsPolicy.check',return_value=(True,'unit fixture')),patch.object(Fetcher,'_network',side_effect=official),patch.object(Path,'read_bytes',prohibit),redirect_stdout(StringIO()):
            run_capture(a)
        digest=(a.out/'predictions.sha256').read_text().strip()
        pred=read_sealed(a.out/'predictions.json',digest)
        self.assertEqual({r['ticker'] for r in pred['rows']},set(tickers))
        self.assertEqual(pred['summary']['batch_outcomes'],{'source_gap':2})
        self.assertEqual(grade(a.out,outside)['positive_reference_records'],0)
        with self.assertRaises(FileExistsError):run_capture(a)
        (a.out/'research.json').write_text('{"forged":true}')
        with self.assertRaises(ValueError):grade(a.out,outside)

    def test_new_ticker_can_attempt_identity_resolution_without_curated_registration(self):
        symbols=self.root/'symbols';symbols.write_text('YXZ')
        ids,entries=reference_data(symbols,None)
        self.assertEqual(ids,{'YXZ':None})
        self.assertEqual(entries,{'YXZ':{}})

    def test_live_reader_blocks_reference_files_other_runs_and_sqlite_aliases(self):
        import sqlite3
        from d2d.discovery_isolation import isolated_inputs,EvaluationInputAccess
        teacher=self.root/'reports'/'private.json';teacher.parent.mkdir();teacher.write_text('private')
        link=self.root/'alias';link.symlink_to(teacher)
        work=self.root/'runs'/'new-run';work.mkdir(parents=True)
        other=self.root/'runs'/'previous.sqlite'
        with isolated_inputs(self.root,work):
            for source in (teacher,link):
                with self.assertRaises(EvaluationInputAccess):source.read_bytes()
            with self.assertRaises(EvaluationInputAccess):sqlite3.connect(f'file:{other}?mode=ro',uri=True)
            (work/'receipt').write_text('allowed')
        self.assertEqual(teacher.read_text(),'private')

    def test_grader_fails_on_changed_bytes_and_does_not_join_terms_across_events(self):
        p=self.root/'sealed';p.write_bytes(b'{}')
        with self.assertRaises(ValueError):read_sealed(p,'0'*64)
        review=lambda fields:dict(field_errors={},grounding_rejections=[],field_evidence={k:{'value':v} for k,v in fields.items()})
        doc={'digest':'d','links':[dict(published='2031-03-01',ticker='ZXT')],
             'result':{'rules_by_publication_date':{'2031-03-01':[review(dict(amount='1',currency='USD')),review(dict(record_date='2031-03-08',pay_date='2031-03-09'))]}}}
        self.assertFalse(terms_by_document({'documents':[doc]}))
        self.assertIsNone(expected_terms({'terms':{'amount_per_share':'2','currency':'USD'},'dates':{'record_date':['2031-03-02','2031-06-02'],'pay_date':['2031-03-05','2031-06-05']}}))
