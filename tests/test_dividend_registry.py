from http.client import HTTPSConnection
from io import BytesIO
from pathlib import Path
import socket
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError
from xml.sax.saxutils import escape
from zipfile import ZipFile

from d2d.dividend_registry import NS, REL_NS, registry_rows
from d2d.net import Fetcher, Recorder
from d2d.research_resolution import attach_dividend_registries, registry_matches
from d2d.research_tools import action, execute, execute_dividend_registry, linked_dividend_registries
from d2d.transport import PublicAddressUnavailable, source_opener


HOME = 'https://www.sample.com/investors/'
PARENT = HOME + 'dividend-history'
FILE = 'https://media.sample.com/files/history'
HTML = f'''<a href="{FILE}" title="Dividend History.xlsx">Download</a>
<a href="https://unrelated.test/history.xlsx">Dividend history</a>'''.encode()


def workbook(*sheets):
    out = BytesIO()
    with ZipFile(out, 'w') as book:
        sheet_xml = []
        relationships = []
        for i, (name, terms) in enumerate(sheets, 1):
            sheet_xml.append(f'<sheet name="{name}" r:id="rId{i}"/>')
            relationships.append(f'<Relationship Id="rId{i}" Type="{REL_NS}/worksheet" Target="worksheets/sheet{i}.xml"/>')
            entries = []
            for index, vals in enumerate((('Amount', 'Declaration Date', 'Ex-Dividend Date', 'Record Date',
                                           'Payment Date', 'Dividend Currency', 'Dividend Type'), *terms), 1):
                cells = ''.join(f'<c r="{col}{index}" t="inlineStr"><is><t>{escape(value)}</t></is></c>'
                                for col, value in zip('ABCDEFG', vals))
                entries.append(f'<row r="{index}">{cells}</row>')
            book.writestr(f'xl/worksheets/sheet{i}.xml',
                          f'<worksheet xmlns="{NS}"><sheetData>{"".join(entries)}</sheetData></worksheet>')
        book.writestr('xl/workbook.xml', f'<workbook xmlns="{NS}" xmlns:r="{REL_NS}">'
                     f'<sheets>{"".join(sheet_xml)}</sheets></workbook>')
        book.writestr('xl/_rels/workbook.xml.rels', f'<Relationships>{"".join(relationships)}</Relationships>')
    return out.getvalue()


class DividendRegistryTest(unittest.TestCase):
    def setUp(self):
        self.values = ('$0.25', '2026-01-02', '2026-02-03', '2026-02-03', '2026-03-04')
        self.event = {'component': 'unknown', 'issues': ['component_needs_review'],
                      'fields': dict(amount={'value':'0.25'}, ex_date={'value':self.values[2]},
                                     record_date={'value':self.values[3]}, pay_date={'value':self.values[4]})}
        self.doc = {'publication_date': self.values[1], 'rule_events': [self.event], 'issues': []}

    def test_pinned_issuer_attachment_is_support_only(self):
        raw = workbook(('Quarterly Dividend', [self.values]), ('Special Dividend', []))
        with tempfile.TemporaryDirectory() as directory:
            cache = Path(directory)/'snapshots'
            fetcher = Fetcher(cache, Recorder('test'), mode='replay', allowed_hosts={'media.sample.com'})
            parent = fetcher._write_cache(PARENT, HTML, 200, 'text/html', official=True)
            fetcher._write_cache(FILE, raw, 200, 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                                 official=True)
            option, = linked_dividend_registries(HTML,PARENT,parent['sha256'])
            obs = execute_dividend_registry(option,HOME,fetcher)
            self.assertEqual(obs['outcome'],'issuer_dividend_registry')
            self.assertIsNone(obs['candidate'])
            attach_dividend_registries([self.doc],[obs['dividend_registry']],cache)
        proof, = self.event['official_registry_matches']
        self.assertEqual((proof['cadence'],proof['row'],proof['cells']['ex_date']['cell']),('quarterly',2,'C2'))
        self.assertEqual(proof['components'],[])
        self.assertEqual(proof['currencies'],[])
        self.assertEqual(self.event['component'],'unknown')
        self.assertNotIn('currency',self.event['fields'])

    def test_explicit_claims_stay_bound_to_a_unique_matching_row(self):
        term = (*self.values,'USD','Regular Cash Dividend')
        rows = registry_rows(workbook(('Quarterly Dividend',[term])))
        match, = registry_matches(self.doc,self.event,[({},rows)])
        self.assertEqual((match['components'],match['currencies']),(['regular'],['USD']))
        self.assertFalse(registry_matches(self.doc,self.event,[({},rows*2)]))
        wrong = {**self.doc,'publication_date':'2026-01-03'}
        self.assertFalse(registry_matches(wrong,self.event,[({},rows)]))
        self.assertFalse(registry_matches(self.doc,{**self.event,'class_scope':{'quote':'Class A'}},[({},rows)]))

    def test_issuer_history_html_binds_explicit_currency_and_category_to_the_same_row(self):
        from datetime import date
        header = ['Amount Per Share','Declaration Date','Ex-Dividend Date','Record Date','Payment Date',
                  'Payment Currency','Dividend Type']
        terms = [(*self.values,'USD','Regular Cash Dividend'),
                 (*self.values[:1],'2025-01-02',*self.values[2:],'CAD','Special')]
        head = ''.join(f'<th>{col}</th>' for col in header)
        body = ''.join('<tr>'+''.join(f'<td>{col}</td>' for col in row)+'</tr>' for row in terms)
        html = f'<html><body><h1>Investor relations</h1><table><caption>Cash Dividend History</caption>' \
               f'<thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></body></html>'
        with tempfile.TemporaryDirectory() as directory:
            cache = Path(directory)/'snapshots'
            fetcher = Fetcher(cache,Recorder('test'),mode='replay',allowed_hosts={'www.sample.com'},content_parse=True)
            fetcher._write_cache(PARENT,html.encode(),200,'text/html',official=True)
            obs = execute(action('search_archive',PARENT,'Dividend History','test',90),HOME,fetcher,
                          date(2026,1,1),date(2026,1,31))
            self.assertEqual(obs['registry_rows'],2)
            # The dividend-history table now also promotes the window row to a
            # candidate, independent of the registry binding below.
            self.assertIsNotNone(obs['candidate'])
            self.assertEqual(obs['candidate']['event_type_hint'],'CASH_DISTRIBUTION')
            amount=next(s for s in obs['candidate']['field_suggestions'] if s['field']=='distribution_amount')
            currency=next(s for s in obs['candidate']['field_suggestions'] if s['field']=='currency')
            self.assertEqual((amount['value'],currency['value']),('0.25','USD'))
            attach_dividend_registries([self.doc],[obs['dividend_registry']],cache)
        proof, = self.event['official_registry_matches']
        self.assertEqual(proof['cells']['currency']['value'],'USD')
        self.assertIsNotNone(proof['cells']['currency']['span'])
        self.assertEqual(self.event['official_registry_terms']['currency'],{'status':'supported','values':['USD']})
        self.assertEqual(self.event['official_registry_terms']['component'],{'status':'supported','values':['regular']})
        self.assertEqual(self.event['component'],'unknown')

    def test_contradictory_currency_prose_is_not_a_currency_cell(self):
        row, = registry_rows(workbook(('Quarterly Dividend',[(*self.values,'Not USD','Quarterly')])))
        self.assertEqual(row['currencies'],[])
        self.assertEqual(row['components'],[])
        self.assertEqual(row['cadence'],'quarterly')

    def test_invalid_packages_and_wrong_landing_pages(self):
        with self.assertRaises(ValueError):
            registry_rows(b'<html>Denied</html>')
        self.assertEqual(linked_dividend_registries(HTML,HOME,'known'),[])
        self.assertFalse(linked_dividend_registries(b'<a href="https://unrelated.test/dividend-history.xlsx">Dividend History</a>',
                                                   PARENT,'known'))

    def test_corporate_proxy_checks_cdn_robots_before_document(self):
        for robots_status in (403, 404):
            with self.subTest(status=robots_status), tempfile.TemporaryDirectory() as directory:
                cache = Path(directory)/'snapshots'
                requests = []

                def respond(handler, connection, request, **kwargs):
                    self.assertIs(connection, HTTPSConnection)
                    self.assertEqual(request.host,'proxy.test:8080')
                    self.assertEqual(request._tunnel_host,'media.sample.com')
                    url = request.full_url
                    requests.append(url)
                    raise HTTPError(url,robots_status if url.endswith('/robots.txt') else 404,'fixture',{},None)

                with patch('d2d.transport.getproxies',return_value={'https':'http://proxy.test:8080'}), \
                     patch('urllib.request.proxy_bypass',return_value=False), \
                     patch('urllib.request.HTTPSHandler.do_open',autospec=True,side_effect=respond):
                    opener=source_opener(restrict_redirects=True,public_only=True,allow_configured_proxy=True)
                    fetcher=Fetcher(cache,Recorder('test'),opener=opener,allowed_hosts={'media.sample.com'})
                    parent=fetcher._write_cache(PARENT,HTML,200,'text/html',official=True)
                    option,=linked_dividend_registries(HTML,PARENT,parent['sha256'])
                    obs=execute_dividend_registry(option,HOME,fetcher)
                self.assertIsNone(obs['sha256'])
                self.assertEqual(requests,['https://media.sample.com/robots.txt'] + ([FILE] if robots_status==404 else []))

    def test_corporate_direct_and_unscoped_connections_still_require_public_dns(self):
        fake = [(socket.AF_INET,socket.SOCK_STREAM,6,'',('198.18.1.20',443))]
        for proxy_allowed,bypass in ((True,True),(False,False)):
            with self.subTest(proxy_allowed=proxy_allowed), \
                 patch('d2d.transport.getproxies',return_value={'https':'http://proxy.test:8080'}), \
                 patch('urllib.request.proxy_bypass',return_value=bypass), \
                 patch('d2d.transport.socket.getaddrinfo',return_value=fake), \
                 patch('d2d.transport.socket.create_connection') as connect:
                opener=source_opener(restrict_redirects=True,public_only=True,allow_configured_proxy=proxy_allowed)
                with self.assertRaises(URLError) as caught:
                    opener(FILE,timeout=1)
                self.assertIsInstance(caught.exception.reason,PublicAddressUnavailable)
                connect.assert_not_called()
