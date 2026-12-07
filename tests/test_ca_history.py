from contextlib import closing,redirect_stdout
from io import StringIO
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from types import SimpleNamespace
from d2d.history import connect,put,query,run_query,signed_view
from d2d.us_store import connect as official_store
from d2d.us_review import setup
T1='2026-12-04T01:00:00Z';T2='2026-12-04T02:00:00Z'
def row(key='d',**values):
    return dict(dict(market='US',security_id='X:123:A',ticker='XYZ',event_id=key,event_type='cash_dividend',
        disclosed_on='2026-12-03',dates={'pay_date':['2027-01-01','2027-02-01']},terms={'amount':'1'},
        scope='ca',source_kind='issuer_research',url='https://ir.example.org/a'),**values)
class HistoryTest(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.path=Path(tmp.name)/'h.db'
        self.db=connect(self.path);self.addCleanup(self.db.close)
    def test_immutable_replay_and_withdrawal(self):
        self.assertEqual(put(self.db,[row()],T1),1);self.assertEqual(put(self.db,[row()],T2),0)
        put(self.db,[row(state='withdrawn')],T2)
        self.assertFalse(query(self.db,on='pay_date'))
        self.assertFalse(query(self.db,on="pay_date",include_withdrawn=True))
        self.assertEqual(query(self.db,include_withdrawn=True)[0]["state"],"withdrawn")
        self.assertEqual(len(query(self.db,known_at=T1)),1)
        self.assertFalse(query(self.db,known_at='2026-12-03T00:00:00Z'))
        self.assertEqual(put(self.db,[row()],T1),0)
        with self.assertRaises(ValueError):put(self.db,[row(terms={"amount":"9"})],T1)
    def test_only_current_terms_meet_role(self):
        put(self.db,[row()],T1);put(self.db,[row(dates={'pay_date':['2027-03-01']})],T2)
        self.assertEqual(query(self.db,on='occurs',end='2027-02-10'),[])
        self.assertEqual(query(self.db,on='occurs',end='2027-02-10',known_at=T1)[0]['matched_dates'],
                         {'pay_date':['2027-01-01','2027-02-01']})
    def test_ties_regions_and_role(self):
        put(self.db,[row(),row('old',disclosed_on='2026-12-01'),row('repurchase',event_type='buyback'),
                     row(market='CA',security_id='another'),row('vote',scope='governance')],T1)
        self.assertEqual(len(query(self.db,latest=True)),2);self.assertEqual(len(query(self.db,market='CA')),1)
        self.assertEqual(len(query(self.db,on='pay_date',start='2027-02-01',end='2027-02-01')),3)
        self.assertEqual(len(query(self.db,scope='governance')),1)
        self.assertEqual(len(query(self.db,published_through='2026-12-01')),1)

    def test_role_latest_uses_matched_date_and_published_through_selects_eligible_version(self):
        put(self.db,[row('A',disclosed_on='2026-06-01',dates={'pay_date':['2026-06-25']})],'2026-06-01T14:00:00Z')
        put(self.db,[row('B',disclosed_on='2026-06-05',dates={'pay_date':['2026-06-20']})],'2026-06-05T14:00:00Z')
        latest=query(self.db,on='pay_date',latest=True)
        self.assertEqual([r['event_id'] for r in latest],['A'])
        self.assertEqual(latest[0]['matched_dates'],{'pay_date':['2026-06-25']})
        put(self.db,[row('A',disclosed_on='2026-06-08',dates={'pay_date':['2026-06-26']})],'2026-06-08T14:00:00Z')
        self.assertEqual([r['event_id'] for r in query(self.db,published_through='2026-06-03')],['A'])
        self.assertEqual([r['event_id'] for r in query(self.db,known_at='2026-06-03T23:59:59Z')],['A'])
    def test_invalid_import_atomic(self):
        for patch in [{'url':'https://stockanalysis.com/claim'},{'source_kind':'vendor'},
                      {'dates':{'effective_date':['2026-02-30']}},{'status':'VERIFIED'}]:
            with self.assertRaises(ValueError):put(self.db,[row('a'),row('b',**patch)],T1)
            self.assertFalse(query(self.db))
    def test_us_midnight_and_rolling_week(self):
        put(self.db,[row(),row('boundary',disclosed_on='2026-11-27'),row('outside',disclosed_on='2026-11-26')],T1)
        a=SimpleNamespace(db=self.path,signed_store=None,market='US',ticker=None,event_type=None,scope='ca',on='disclosed',
                          start=None,end=None,latest=False,known_at=T1,published_through=None,timezone=None,today=False,last_days=7)
        with redirect_stdout(StringIO()) as f:run_query(a)
        x=json.loads(f.getvalue());self.assertEqual((x['count'],x['start'],x['end']),(2,'2026-11-27','2026-12-03'))
    def test_signed_selector_never_trusts_import_or_superseded_version(self):
        dbfile=self.path.parent/'signed.db'
        with official_store(dbfile) as s:
            setup(s);s.execute("INSERT INTO source VALUES('official','official','enrolled',NULL)")
            s.execute("INSERT INTO security VALUES('stable','XNAS','common')");s.execute("INSERT INTO event VALUES(1,'official','decl-1','stable')")
            s.execute("INSERT INTO event_version VALUES(1,1,?,?,?,NULL)",(T1,T1,json.dumps({'state':'announced','amount':'1'})))
            s.commit()
            with closing(signed_view(dbfile)) as m:self.assertFalse(query(m))
            s.execute("INSERT INTO discovery_candidate VALUES('c','XYZ','https://ir.example.org/a','digest','{}',?)",(T1,))
            s.execute("INSERT INTO discovery_signoff VALUES('s','hash','tester',?,'{}')",(T1,))
            s.execute("INSERT INTO discovery_decision VALUES('c','s','approve','c','scope')")
            s.execute("INSERT INTO discovery_review_evidence VALUES('c',1,1,'amount',0,1,'q','p')")
            s.commit()
            # An orphaned signature and quote cannot stand in for an authenticated original.
            with closing(signed_view(dbfile)) as m:self.assertFalse(query(m))
            s.execute("INSERT INTO event_version VALUES(1,2,?,?,?,NULL)",(T2,T2,json.dumps({'state':'cancelled'})));s.commit()
            with closing(signed_view(dbfile)) as m:self.assertFalse(query(m))
