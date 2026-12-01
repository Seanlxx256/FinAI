import copy
import tempfile
import unittest
from pathlib import Path

from d2d import us_review, us_store
from d2d.ai import SCHEMA_VERSION
from d2d.ai.client import FixtureClient
from d2d.us_pilot_eval import _scores, evaluate_pilot
from d2d.net import Fetcher, Recorder
from test_us_store import batch, event


_TEXT = ("Example common stock cash dividend declaration published 2026-11-01. "
         "Regular gross per share USD 0.27 and special gross per share USD 0.30. "
         "Ex-dividend 2026-11-12, record 2026-11-12 and payment 2026-11-16.")


class OfficialReviewTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.cache = Path(tmp.name) / 'snapshots'
        self.fetcher = Fetcher(self.cache, Recorder('test'), mode='replay')
        ctx = us_store.connect(':memory:')
        self.db = ctx.__enter__()
        self.addCleanup(ctx.__exit__, None, None, None)
        us_review.setup(self.db)
        self.primary = self.candidate('https://www.sec.gov/fixture', 'REGULATOR')
        self.mirror = self.candidate('https://issuer.test/fixture', 'ISSUER')
        self.report = {'securities': [{'ticker': 'EXM', 'candidates': [self.primary, self.mirror]}]}
        queued = us_review.enqueue_discovery(self.db, self.report)
        self.assertEqual(queued['queued'], 2)
        self.run_id = queued['run_id']
        rows = us_review.list_candidates(self.db)['candidates']
        self.primary_id = next(row['id'] for row in rows if row['url'] == self.primary['url'])
        self.mirror_id = next(row['id'] for row in rows if row['url'] == self.mirror['url'])
        self.document = us_review.read_document(self.db, self.primary_id, self.cache)

    def candidate(self, url, role):
        content = f'<html><body><p>{_TEXT}</p></body></html>'.encode()
        meta = self.fetcher._write_cache(url, content, 200, 'text/html')
        return {'url': url, 'source_type': role, 'sha256': meta['sha256'],
                'field_suggestions': [{'field': 'amount', 'quote': 'untrusted excerpt', 'span': [0, 1]}]}

    def reviewed(self, item, amount):
        document = self.document['text']
        phrases = {'state': 'cash dividend declaration', 'security_id': 'Example common stock',
                   'component': 'Regular' if amount == '0.27' else 'special',
                   'published_at': '2026-11-01', 'amount': amount, 'currency': 'USD',
                   'amount_basis': 'gross per share', 'ex_date': 'Ex-dividend 2026-11-12',
                   'record_date': 'record 2026-11-12', 'pay_date': 'payment 2026-11-16'}
        return {'event': item, 'evidence': {
            key: {'quote': value, 'span': [document.index(value), document.index(value) + len(value)]}
            for key, value in phrases.items()
        }}

    def signoff(self):
        return {'submission_id': 'fixture-approval', 'reviewer': 'test fixture reviewer',
                'source_id': 'official', 'authorization_ref': 'fixture',
                'decisions': [{'candidate_id': self.primary_id, 'mirror_ids': [self.mirror_id],
                               'action': 'approve', 'note': 'fixture contains both components',
                               'parser_version': self.document['parser_version'],
                               'retain_until': '2099-01-01T00:00:00Z',
                               'events': [self.reviewed(event('reg'), '0.27'),
                                          self.reviewed(event('special', amount='0.30', component='special'), '0.30')]}]}

    def test_split_mirror_and_replay_reconcile_with_vendor(self):
        before = us_review.pilot_report(self.db, self.run_id)
        self.assertEqual(before['pending_candidates'], 2)
        self.assertEqual(before['evaluation_status'], 'awaiting_signed_events')
        self.assertEqual(us_review.enqueue_discovery(self.db, self.report)['queued'], 0)
        self.assertNotIn('quote', us_review.list_candidates(self.db)['candidates'][0]['metadata']['field_suggestions'][0])
        us_store.import_batch(self.db, batch('vendor', [event('vendor-regular')]))
        signoff = self.signoff()
        result = us_review.sign_discovery(self.db, signoff, self.cache)
        self.assertEqual(result['official_import']['versions_added'], 2)
        self.assertTrue(us_review.sign_discovery(self.db, signoff, self.cache)['already_signed'])
        self.assertEqual(us_review.list_candidates(self.db)['candidates'], [])
        statuses = {item['status'] for item in us_review.list_candidates(self.db, pending_only=False)['candidates']}
        self.assertEqual(statuses, {'approve', 'mirror'})
        report = us_store.reconcile(self.db, 'vendor', 'official', as_of='2098-01-01T00:00:00Z')
        self.assertEqual(report['counts'], {'agreement': 1, 'official_only': 1})
        self.assertEqual(len(us_review.read_document(self.db, self.primary_id, self.cache)['signed_evidence']), 20)
        pilot = us_review.pilot_report(self.db, self.run_id)
        self.assertEqual(pilot['pending_candidates'], 0)
        self.assertEqual(pilot['signed_event_versions'], 2)
        self.assertEqual({e['label']['component'] for e in pilot['signed_evaluation_manifest']}, {'regular', 'special'})
        self.assertTrue(all(e['candidate_id'] == self.primary_id for e in pilot['signed_evaluation_manifest']))

    def test_mutated_document_and_bad_pin_cannot_sign(self):
        signoff = self.signoff()
        corrupted = copy.deepcopy(signoff)
        corrupted['decisions'][0]['events'][0]['evidence']['amount']['quote'] = '0.99'
        with self.assertRaisesRegex(ValueError, 'quote does not match'):
            us_review.sign_discovery(self.db, corrupted, self.cache)
        body, _ = self.fetcher._paths(self.primary['url'])
        body.write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError, 'snapshot bytes differ'):
            us_review.sign_discovery(self.db, signoff, self.cache)
        self.assertEqual(self.db.execute('SELECT count(*) FROM source').fetchone()[0], 0)
        self.assertEqual(len(us_review.list_candidates(self.db)['candidates']), 2)

    def test_ingest_conflict_leaves_review_pending(self):
        us_store.import_batch(self.db, batch('official', [event('reg', amount='0.99')]))
        with self.assertRaisesRegex(ValueError, 'signoff conflicts'):
            us_review.sign_discovery(self.db, self.signoff(), self.cache)
        self.assertEqual([row['cursor'] for row in us_store.sync_status(self.db)['sources']], ['1'])
        self.assertEqual(len(us_review.list_candidates(self.db)['candidates']), 2)
        self.assertEqual(self.db.execute('SELECT count(*) FROM event').fetchone()[0], 1)

    def test_insufficient_decision_records_no_official_event(self):
        signoff = self.signoff()
        signoff['decisions'] = [{'candidate_id': self.primary_id, 'action': 'insufficient',
                                 'note': 'fixture missing the necessary security mapping'}]
        result = us_review.sign_discovery(self.db, signoff, self.cache)
        self.assertIsNone(result['official_import'])
        self.assertEqual(len(us_review.list_candidates(self.db)['candidates']), 1)

    def test_pilot_replay_scores_signed_versions_and_calls_once_per_document(self):
        waiting = evaluate_pilot(self.db, self.run_id, self.cache)
        self.assertEqual(waiting['documents_evaluated'], 0)
        self.assertIsNone(waiting['ai_fields'])
        us_review.sign_discovery(self.db, self.signoff(), self.cache)
        result = evaluate_pilot(self.db, self.run_id, self.cache)
        self.assertEqual((result['signed_event_versions'], result['documents_evaluated']), (2, 1))
        self.assertIsNone(result['ai_fields'])
        client = FixtureClient([{'schema_version': SCHEMA_VERSION, 'events': []}])
        scored = evaluate_pilot(self.db, self.run_id, self.cache, client=client)
        self.assertEqual(len(client.calls), 1)
        self.assertEqual(scored['ai_fields'], {'missing': 10})
        self.assertEqual(scored['model_usage']['simulated']['calls'], 1)
        self.assertEqual(scored['model_usage']['reported'], {})
        self.assertIsNone(scored['documents'][0]['shadow']['shadow_status'])

    def test_pilot_replay_rejects_a_replaced_snapshot(self):
        us_review.sign_discovery(self.db, self.signoff(), self.cache)
        body, _ = self.fetcher._paths(self.primary['url'])
        body.write_bytes(b'changed')
        result = evaluate_pilot(self.db, self.run_id, self.cache)
        self.assertEqual(result['documents_evaluated'], 0)
        self.assertIn('digest', result['documents_unavailable'][0]['reason'])

    def test_scores_do_not_choose_a_candidate_using_the_expected_amount(self):
        labels = [{'label': event('reg')}, {'label': event('sp', component='special', amount='0.30')}]
        amount_only = {'fields': {'amount': '0.30'}}
        same_day = {'fields': {'record_date': '2026-11-12', 'amount': '0.30'}}
        explicit = {'component': 'special', **same_day}
        self.assertEqual([r['match'] for r in _scores(labels, [amount_only])], ['no_date_anchor'] * 2)
        self.assertEqual([r['match'] for r in _scores(labels, [same_day])], ['ambiguous'] * 2)
        scores = _scores(labels, [explicit])
        self.assertEqual(scores[1]['fields']['amount']['status'], 'correct')
