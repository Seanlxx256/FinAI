"""Regression tests for the independent P0-P2 review; all model calls are mocked."""
import copy
import gzip
import io
import json
import tempfile
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest.mock import patch, MagicMock

from test_ai_shadow import make_doc, make_claim, good_payload, field
from test_content import make_pdf, DECL_LINES
from d2d.ai.schema import validate
from d2d.ai.shadow import run_shadow, request_model
from d2d.ai.client import (FixtureClient, ModelResponse, EnvHttpClient, NoRedirect,
                           DeadlineSocket, UnavailableClient)
from d2d.ai.budget import Budget, BudgetConfig
from d2d.ai.chunks import select_chunks
from d2d.ai.ledger import Ledger, PriceTable
from d2d.content.parse import parse_document
from d2d.content.decode import inflate
from d2d.net import Fetcher, Recorder
from d2d.model import Security, SourceType
from d2d.hybrid import experiment as ex


class GroundingRegression(unittest.TestCase):
    def setUp(self):
        self.doc = make_doc()
        self.chunks = select_chunks(self.doc.text, self.doc.doc_id)
        self.cmap = {c['chunk_id']: c for c in self.chunks}
        self.payload = good_payload(self.doc, self.chunks)
        self.sec = Security(ticker='AAPL', name='Apple Inc.', resolved=True)

    def shadow(self, payload=None, claim=None, **kwargs):
        return run_shadow(claim or make_claim(), self.sec, [self.doc], [],
                          production_status='BLOCKED', enabled=True,
                          client=FixtureClient([payload or self.payload]), **kwargs)

    def test_unrelated_quote_cannot_prove_currency(self):
        ch = self.chunks[0]
        self.payload['events'][0]['currency_raw'] = field(ch['text'], 'Apple Inc.', 'CAD', ch['chunk_id'])
        claim = make_claim()
        claim.fields['currency'] = 'CAD'
        rec = self.shadow(claim=claim)
        self.assertEqual(rec['shadow_status'], 'BLOCKED')
        self.assertIn('invalid_output', rec['skipped_reasons'])

    def test_payment_quote_cannot_prove_record_date(self):
        ev = self.payload['events'][0]
        ev['date_roles']['record_date'] = copy.deepcopy(ev['date_roles']['pay_date'])
        self.assertFalse(validate(self.payload, self.cmap)['ok'])

    def test_explicit_supported_event_can_still_be_verified(self):
        self.doc.text += ' The dividend is denominated in USD.'
        chunks = select_chunks(self.doc.text, self.doc.doc_id)
        payload = good_payload(self.doc, chunks)
        ch = chunks[0]
        payload['events'][0]['currency_raw'] = field(ch['text'], 'dividend is denominated in USD', 'USD', ch['chunk_id'])
        rec = self.shadow(payload)
        self.assertEqual(rec['shadow_status'], 'VERIFIED')
        self.assertEqual(rec['production_status'], 'BLOCKED')

    def test_unresolved_event_constraints_are_not_discarded(self):
        for key, value in [('event_component', 'special'), ('event_component', 'unknown'),
                           ('gross_or_net', 'net'), ('ambiguities', ['uncertain class']),
                           ('declaration_status', 'unknown'), ('per_share_unit', None)]:
            with self.subTest(key=key, value=value):
                p = copy.deepcopy(self.payload)
                p['events'][0][key] = value
                rec = self.shadow(p)
                self.assertEqual(rec['shadow_status'], 'BLOCKED')
                self.assertTrue(rec['attempts'][0]['events'][0]['grounding_rejections'])
                self.assertIn('constraints', rec['attempts'][0]['events'][0])

    def test_wrong_security_reference_is_not_accepted(self):
        self.sec.name, self.sec.ticker = 'Microsoft Corporation', 'MSFT'
        self.assertEqual(self.shadow()['shadow_status'], 'BLOCKED')

    def test_bad_nested_types_are_rejected_without_throwing(self):
        for key in ('event_component', 'declaration_status', 'gross_or_net'):
            for bad in ({}, [], None, 123):
                with self.subTest(key=key, value=bad):
                    p = copy.deepcopy(self.payload)
                    p['events'][0][key] = bad
                    self.assertFalse(validate(p, self.cmap)['ok'])
        p = copy.deepcopy(self.payload)
        p['events'][0]['amount_raw']['chunk_id'] = []
        self.assertEqual(self.shadow(p)['shadow_status'], 'BLOCKED')

    def test_numbers_need_per_share_semantics(self):
        ch = self.chunks[0]
        self.payload['events'][0]['amount_raw'] = field(ch['text'], 'November 16, 2026', '2026', ch['chunk_id'])
        self.assertFalse(validate(self.payload, self.cmap)['ok'])


class ClientRegression(unittest.TestCase):
    def test_every_redirect_is_rejected_before_following(self):
        req = urllib.request.Request('https://api.openai.com/test', data=b'{}',
                                     headers={'Authorization': 'Bearer DUMMY'})
        for code in (301, 302, 303, 307, 308):
            for target in ('https://outside.invalid/x', 'http://api.openai.com/x', 'https://api.openai.com/x'):
                with self.subTest(code=code, target=target), self.assertRaises(urllib.error.HTTPError) as ctx:
                    NoRedirect().redirect_request(req, None, code, 'redirect', {}, target)
                ctx.exception.close()

    def invoke(self, payload):
        response = MagicMock()
        response.__enter__.return_value.read.return_value = json.dumps(payload).encode()
        opener = MagicMock()
        opener.open.return_value = response
        with tempfile.TemporaryDirectory() as tmp, patch('d2d.ai.client.urllib.request.build_opener', return_value=opener) as build:
            result = EnvHttpClient('https://api.openai.com/test', 'DUMMY', 'test', usage_db=Path(tmp)/'usage.db').complete(
                system='s', user='u', max_output_tokens=10, timeout=1)
        self.assertTrue(any(isinstance(h, NoRedirect) for h in build.call_args.args))
        return result

    def test_invalid_provider_shapes_do_not_throw(self):
        for payload in ([], None, {'choices': []}, {'choices': [{'message': {'content': []}}]},
                        {'choices': [{'message': {'content': '{}'}}], 'usage': {'prompt_tokens': 'bad'}}):
            with self.subTest(payload=payload):
                self.assertFalse(self.invoke(payload).ok)

    def test_zero_provider_usage_is_preserved(self):
        class Zero:
            model_id = 'test'
            def complete(self, **kwargs):
                return ModelResponse(text='{}', usage_known=True, input_tokens=0, output_tokens=0)
        b = Budget()
        request_model(Zero(), 'text', 'text', 10, b, Ledger())
        self.assertEqual((b.input_tokens, b.output_tokens), (0, 0))

    def test_slow_stream_cannot_reset_the_total_read_deadline(self):
        sock = MagicMock()
        wrapped = DeadlineSocket(sock, deadline=1)
        with patch('d2d.ai.client.time.monotonic', side_effect=[0.2, 1.01]):
            wrapped.recv_into(bytearray(1))
            with self.assertRaises(TimeoutError):
                wrapped.recv_into(bytearray(1))
        self.assertEqual(sock.recv_into.call_count, 1)

    def test_deadline_socket_file_reads_use_the_guard(self):
        class Sock:
            _io_refs = 0
            def settimeout(self, value): pass
            def recv_into(self, buf):
                buf[:1] = b'x'
                return 1
            def _decref_socketios(self): self._io_refs -= 1
        sock = Sock()
        with patch('d2d.ai.client.time.monotonic', return_value=0):
            with DeadlineSocket(sock, 1).makefile('rb') as f:
                self.assertEqual(f.read(1), b'x')
        self.assertEqual(sock._io_refs, 0)

    def test_client_exception_isolated_and_reservation_released(self):
        class Broken:
            model_id = 'broken'
            def complete(self, **kwargs): raise RuntimeError('SECRET MUST NOT BE LOGGED')
        doc = make_doc()
        budget = Budget()
        rec = run_shadow(make_claim(), Security(ticker='AAPL', name='Apple Inc.', resolved=True),
                         [doc], [], production_status='BLOCKED', enabled=True,
                         client=Broken(), budget=budget)
        self.assertEqual(rec['shadow_status'], 'BLOCKED')
        self.assertEqual(budget.reserved_input, 0)
        self.assertNotIn('SECRET', json.dumps(rec))

    def test_retry_and_request_caps_apply_to_actual_calls(self):
        class Transient:
            model_id = 'test'
            def complete(self, **kwargs):
                return ModelResponse(error='transient', retryable=True)
        budget = Budget(BudgetConfig(max_ai_calls=5, max_retries=1))
        _, calls = request_model(Transient(), 's', 'u', 10, budget, Ledger())
        self.assertEqual((len(calls), budget.retries, budget.requests), (2, 1, 2))
        budget = Budget(BudgetConfig(max_requests=0))
        response, calls = request_model(Transient(), 's', 'u', 10, budget, Ledger())
        self.assertTrue(response.skipped)
        self.assertEqual(calls, [])
        self.assertEqual(budget.reserved_input, 0)

    def test_timeout_never_exceeds_remaining_budget(self):
        b = Budget(BudgetConfig(max_wall_time_s=0.1))
        with patch.object(b, 'elapsed', return_value=0.09):
            self.assertLess(b.call_timeout(), 0.02)


class ParseRegression(unittest.TestCase):
    def test_gzip_pdf_matches_plain_pdf_text_and_pages(self):
        raw = make_pdf(DECL_LINES)
        a = parse_document(raw, content_type='application/pdf', http_status=200)
        b = parse_document(gzip.compress(raw), content_type='application/pdf', content_encoding='gzip', http_status=200)
        self.assertEqual(a['text'], b['text'])
        self.assertEqual(a['pages'], b['pages'])
        self.assertEqual(b['content_encoding_applied'], 'gzip')

    def test_broken_and_oversize_compression_are_rejected(self):
        r = parse_document(b'\x1f\x8bbroken', content_type='application/pdf', http_status=200)
        self.assertEqual(r['quality_status'], 'parse_failed')
        with self.assertRaises(ValueError):
            inflate(gzip.compress(b'a' * 1000), max_bytes=100)

    def test_parse_cache_reuses_content_and_manifest_stays_small(self):
        with tempfile.TemporaryDirectory() as td:
            url = 'https://fixture.invalid/a'
            f = Fetcher(Path(td) / 'snapshots', Recorder('test'), mode='replay', content_parse=True)
            f.parsed_cache_dir = Path(td) / 'parsed'
            f._write_cache(url, b'<html><body>dividend of USD 0.27 per share</body></html>', 200, 'text/html')
            a = f.fetch(url, source_type=SourceType.ISSUER, step='test')
            with patch('d2d.content.parse.parse_document', side_effect=AssertionError('must reuse cache')):
                b = f.fetch(url, source_type=SourceType.ISSUER, step='test')
            self.assertEqual(a.text, b.text)
            self.assertEqual(f.parse_cache_hits, 1)
            self.assertLess(len(json.dumps(f.parse_records)), 2000)
            self.assertTrue(Path(f.parse_records[0]['artifact_path']).exists())


class ExperimentRegression(unittest.TestCase):
    def test_default_replay_does_not_read_model_environment(self):
        with tempfile.TemporaryDirectory() as td, patch.object(ex.EnvHttpClient, 'from_env', side_effect=AssertionError('network forbidden')):
            # A replay fixture only needs one real case; all documents stay local.
            root = Path(__file__).resolve().parents[1]
            cases = json.loads((root/'data/cases/cases.json').read_text())['cases'][:1]
            result = ex.run_variant(root, cases, 'H1', Path(td), ai_enabled=True)
            self.assertEqual(result['summary']['ai']['real_model_calls'], 0)

    def test_end_to_end_measure_includes_shadow_work(self):
        root = Path(__file__).resolve().parents[1]
        cases = json.loads((root/'data/cases/cases.json').read_text())['cases'][:1]
        clock = [100.0]
        real = ex.run_shadow
        def timed(*args, **kwargs):
            clock[0] += 2
            return real(*args, **kwargs)
        with tempfile.TemporaryDirectory() as td, patch.object(ex, 'run_shadow', side_effect=timed), patch.object(ex.time, 'monotonic', side_effect=lambda: clock[0]):
            result = ex.run_variant(root, cases, 'H1', Path(td), ai_enabled=True)
        self.assertGreaterEqual(result['rows'][0]['end_to_end_ms'], 2000)
        self.assertGreaterEqual(result['rows'][0]['ai_elapsed_ms'], 2000)

    def test_partial_pricing_is_not_reported_as_total_cost(self):
        ledger = Ledger(PriceTable(version='test', input_per_1k=1, output_per_1k=1, currency='USD'))
        ledger.model(input_tokens=1000, output_tokens=0, usage_known=True, model_id='test', simulated=False)
        ledger.network(1, 0)
        self.assertEqual(ledger.totals()['priced_subtotal'], 1)
        self.assertFalse(ledger.totals()['amount_computable'])


if __name__ == '__main__':
    unittest.main()
