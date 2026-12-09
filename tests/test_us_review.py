import copy
import json
import os
import pwd
import tempfile
import unittest
from pathlib import Path

from d2d import us_review, us_store
from d2d.ai import SCHEMA_VERSION
from d2d.ai.references import REFERENCE_SCHEMA_VERSION
from d2d.ai.client import FixtureClient
from d2d.content import EVIDENCE_TEXT_VERSION
from d2d.us_pilot_eval import _compare_events, evaluate_pilot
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
        self.reviewer = pwd.getpwuid(os.geteuid()).pw_name
        self.roster = Path(tmp.name) / 'reviewers.json'
        self.roster.write_text(json.dumps([self.reviewer]))
        self.roster.chmod(0o600)
        ctx = us_store.connect(Path(tmp.name) / 'events.sqlite')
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
        component = 'regular' if amount == '0.27' else 'special'
        evidence = {key: {'quote': value, 'span': [document.index(value), document.index(value) + len(value)]}
                    for key, value in phrases.items()}
        # Component-specific values carry an explicit binding so a reviewer cannot
        # borrow the same page's other component amount as this component's amount.
        for field in ('amount', 'amount_basis'):
            evidence[field]['component'] = component
        return {'event': item, 'evidence': evidence}

    def signoff(self):
        return {'submission_id': 'fixture-approval', 'reviewer': self.reviewer,
                'source_id': 'official', 'authorization_ref': 'fixture',
                'decisions': [{'candidate_id': self.primary_id, 'mirror_ids': [self.mirror_id],
                               'action': 'approve', 'note': 'fixture contains both components',
                               'parser_version': self.document['parser_version'],
                               'retain_until': '2099-01-01T00:00:00Z',
                               'events': [self.reviewed(event('reg'), '0.27'),
                                          self.reviewed(event('special', amount='0.30', component='special'), '0.30')]}]}

    def test_approved_corroboration_does_not_replace_version_evidence(self):
        submission = self.signoff()
        us_review.sign_discovery(self.db, submission, self.cache)
        duplicate = self.candidate("https://issuer.test/follow-up", "ISSUER")
        us_review.enqueue_discovery(self.db, {"securities": [{"ticker": "EXM", "candidates": [duplicate]}]})
        follow_up = next(c for c in us_review.list_candidates(self.db)["candidates"]
                         if c["url"] == duplicate["url"])
        submission["submission_id"] = "corroboration"
        decision = submission["decisions"][0]
        decision.update(candidate_id=follow_up["id"], mirror_ids=[],
                        events=[self.reviewed(event("reg", disclosure_kind="report",
                                                    published_at="2026-11-01T20:00:00Z"), "0.27")])
        result = us_review.sign_discovery(self.db, submission, self.cache)
        self.assertEqual(result["official_import"]["versions_added"], 0)
        self.assertEqual(self.db.execute("SELECT count(*) FROM discovery_disclosure_review").fetchone()[0], 1)
        self.assertEqual(self.db.execute("SELECT count(*) FROM discovery_signed_event").fetchone()[0], 2)
        history = us_store.event_history(self.db, "official", "reg")
        self.assertEqual([r["url"] for r in history["disclosures"]], [self.primary["url"], duplicate["url"]])

    def test_unauthorized_signoff_leaves_queue_and_official_feed_unchanged(self):
        self.roster.write_text('[]')
        with self.assertRaisesRegex(ValueError, 'not an enrolled reviewer'):
            us_review.sign_discovery(self.db, self.signoff(), self.cache)
        self.assertEqual(len(us_review.list_candidates(self.db)['candidates']), 2)
        self.assertEqual(self.db.execute('SELECT count(*) FROM event').fetchone()[0], 0)
        self.roster.write_text(json.dumps([self.reviewer]))
        us_review.sign_discovery(self.db, self.signoff(), self.cache)
        with self.assertRaisesRegex(ValueError, 'not an enrolled reviewer'):
            us_review.sign_discovery(self.db, dict(self.signoff(), reviewer='other-fixture-account'), self.cache)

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

    def test_signed_history_reads_actual_signoff_and_preserves_concurrent_components(self):
        from contextlib import closing
        from d2d.history import signed_view,query
        us_review.sign_discovery(self.db,self.signoff(),self.cache)
        with closing(signed_view(self.cache.parent/'events.sqlite')) as mem:
            rows=query(mem,latest=True)
            self.assertEqual({r['terms']['component'] for r in rows},{'regular','special'})
            self.assertTrue(all(r['url']==self.primary['url'] and len(r['terms']['evidence'])==10 for r in rows))
            self.assertEqual(len(query(mem,on='pay_date',start='2026-11-16',end='2026-11-16')),2)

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

    def test_signed_record_date_cannot_cite_ex_dividend_label_even_when_both_dates_match(self):
        review = self.signoff()
        pins = review["decisions"][0]["events"][0]["evidence"]
        pins["record_date"] = pins["ex_date"]
        with self.assertRaisesRegex(ValueError,"different role"):
            us_review.sign_discovery(self.db,review,self.cache)
        self.assertEqual(self.db.execute("SELECT count(*) FROM event").fetchone()[0],0)

    def test_signed_currency_and_component_cannot_contradict_the_source(self):
        for field,value in (("currency","CAD"),("component","special")):
            with self.subTest(field=field):
                review = self.signoff()
                review["decisions"][0]["events"][0]["event"][field] = value
                with self.assertRaisesRegex(ValueError,"review quote names"):
                    us_review.sign_discovery(self.db,review,self.cache)

    def test_signed_amount_must_bind_the_signed_component(self):
        # A reviewer selecting the special distribution's amount for the regular
        # distribution must be rejected, even though both amounts are on the same page.
        signoff = self.signoff()
        regular, special = signoff["decisions"][0]["events"]
        regular["event"]["amount"] = special["event"]["amount"]
        regular["evidence"]["amount"] = special["evidence"]["amount"]
        with self.assertRaisesRegex(ValueError, "bound to the signed component"):
            us_review.sign_discovery(self.db, signoff, self.cache)
        self.assertEqual(self.db.execute("SELECT count(*) FROM event").fetchone()[0], 0)

    def test_conflicting_official_version_freezes_the_bound_claim(self):
        from d2d import decision_ops, publication
        from d2d.model import Claim
        us_review.sign_discovery(self.db, self.signoff(), self.cache)
        journal = self.cache.parent / 'decisions.sqlite'
        claim = Claim('c', 'EXM', '2026-12-03', fields={'distribution_amount': '0.270'})
        rule = dict(status='VERIFIED', route_version='fixture', fields=[], reason_codes=[],
                    documents=[dict(doc_id='d', sha256=self.primary['sha256'])],
                    evidence=[dict(doc_id='d', quote='Regular gross per share USD 0.27')])
        publication.publish(journal, claim, rule, None, 0)
        cursor = self.db.execute("select cursor from source where id='official'").fetchone()[0]
        result = us_store.import_batch(self.db, batch('official', [event('reg', amount='0.28')], cursor, 'same-time'))
        self.assertEqual(result['revision_conflicts_added'], 1)
        receipt = decision_ops.sync_official_versions(journal, self.cache.parent / 'events.sqlite')
        key = publication.claim_key(claim)
        self.assertEqual(publication.read_current(journal, key)['status'], 'REVIEW_REQUIRED')
        self.assertIn(key, receipt['affected_claims'])



    def test_signed_currency_requires_quote_with_a_denomination(self):
        review = self.signoff()
        evidence = review["decisions"][0]["events"][0]["evidence"]
        evidence["currency"] = evidence["amount"]
        with self.assertRaisesRegex(ValueError, "no currency"):
            us_review.sign_discovery(self.db, review, self.cache)
        self.assertEqual(self.db.execute("SELECT count(*) FROM event").fetchone()[0], 0)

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
        client = FixtureClient([{'schema_version': REFERENCE_SCHEMA_VERSION, 'events': []}])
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

    def test_prior_text_pins_survive_the_table_grid_upgrade(self):
        signoff = self.signoff()
        signoff['decisions'][0].update(parser_version=EVIDENCE_TEXT_VERSION, evaluation_complete=True)
        us_review.sign_discovery(self.db, signoff, self.cache)
        with self.db:
            self.db.execute('UPDATE discovery_review_evidence SET parser_version=?', (EVIDENCE_TEXT_VERSION,))
            self.db.execute('UPDATE discovery_evaluation_scope SET parser_version=?', (EVIDENCE_TEXT_VERSION,))
        replay = evaluate_pilot(self.db, self.run_id, self.cache)
        self.assertEqual(replay['documents_evaluated'], 1)
        with self.db:
            self.db.execute('UPDATE discovery_review_evidence SET parser_version=?', ('changed-text-version',))
        rejected = evaluate_pilot(self.db, self.run_id, self.cache)
        self.assertEqual(rejected['documents_evaluated'], 0)

    def test_scores_do_not_choose_a_candidate_using_the_expected_amount(self):
        labels = [{'label': event('reg')}, {'label': event('sp', component='special', amount='0.30')}]
        amount_only = {'fields': {'amount': '0.30'}}
        same_day = {'fields': {'record_date': '2026-11-12', 'amount': '0.30'}}
        explicit = {'component': 'special', **same_day}
        compare = lambda candidates: _compare_events(labels, candidates, complete=True)['events']
        self.assertEqual([r['status'] for r in compare([amount_only])], ['missed'] * 2)
        self.assertEqual([r['status'] for r in compare([same_day])], ['ambiguous'] * 2)
        scores = compare([explicit])
        self.assertEqual(scores[1]['fields']['amount']['status'], 'correct')

    def test_event_errors_and_unsigned_extras_are_separate(self):
        labels = [{'label': event('reg')}]
        wrong_component = {'component': 'special', 'fields': {'amount': '0.270', 'record_date': '2026-11-12'}}
        extra = {'component': 'regular', 'fields': {'amount': '0.50', 'record_date': '2026-12-12'}}
        partial = _compare_events(labels, [wrong_component, extra], complete=False)
        self.assertEqual(partial['events'][0]['component_status'], 'different')
        self.assertEqual(partial['counts']['incorrect_events'], 1)
        self.assertEqual(partial['counts']['unmatched_unconfirmed_candidates'], 1)
        self.assertNotIn('false_positive_candidates', partial['counts'])
        full = _compare_events(labels, [wrong_component, extra], complete=True)
        self.assertEqual(full['counts']['false_positive_candidates'], 1)

    def test_legacy_arm_has_separate_usage_and_exclusions_precede_calls(self):
        signoff = self.signoff()
        signoff['decisions'][0]['evaluation_complete'] = True
        us_review.sign_discovery(self.db, signoff, self.cache)
        client = FixtureClient([{'schema_version': schema, 'events': []}
                                for schema in (REFERENCE_SCHEMA_VERSION, SCHEMA_VERSION)])
        excluded = evaluate_pilot(self.db, self.run_id, self.cache, client=client, compare_legacy=True,
                                  exclude_sha256=[self.primary['sha256']])
        self.assertEqual(excluded['documents_excluded_by_sha256'], 1)
        self.assertFalse(client.calls)
        result = evaluate_pilot(self.db, self.run_id, self.cache, client=client, compare_legacy=True)
        self.assertEqual(len(client.calls), 2)
        self.assertTrue(result['documents'][0]['evaluation_complete'])
        self.assertEqual(result['model_usage']['simulated']['calls'], 1)
        self.assertEqual(result['legacy_model_usage']['simulated']['calls'], 1)
        self.assertEqual(result['paired_legacy_vs_reference_ai']['documents'], 1)

    def test_signed_historical_table_counts_a_model_false_positive(self):
        html = b'''<p>Historical Regular Dividends</p><table>
        <tr><th>Declared</th><th>Record Date</th><th>Payment Date</th><th>Amount Per Share</th></tr>
        <tr><td>10/1/2026</td><td>10/8/2026</td><td>10/15/2026</td><td>$0.27</td></tr></table>'''
        url = 'https://www.sec.gov/fixture-negative'
        meta = self.fetcher._write_cache(url, html, 200, 'text/html')
        queued = us_review.enqueue_discovery(self.db, {'securities': [{'ticker': 'EXM', 'candidates': [{
            'url': url, 'source_type': 'REGULATOR', 'sha256': meta['sha256'], 'publication_date': '2026-11-01',
        }]}]})
        candidate = next(row for row in us_review.list_candidates(self.db)['candidates'] if row['url'] == url)
        parsed = us_review.read_document(self.db, candidate['id'], self.cache)
        signoff = self.signoff()
        signoff['decisions'] = [{'candidate_id': candidate['id'], 'action': 'no_new_dividend',
                                 'note': 'Fixture contains a historical dividend only',
                                 'parser_version': parsed['parser_version'], 'retain_until': '2099-01-01T00:00:00Z'}]
        signed = us_review.sign_discovery(self.db, signoff, self.cache)
        self.assertIsNone(signed['official_import'])
        client = FixtureClient([{'schema_version': REFERENCE_SCHEMA_VERSION, 'events': [
            {'table_id': 't1', 'row_id': 'r1', 'component': 'regular'},
        ]}])
        scored = evaluate_pilot(self.db, queued['run_id'], self.cache, client=client)
        self.assertEqual(scored['signed_event_versions'], 0)
        self.assertEqual(scored['documents_evaluated'], 1)
        self.assertEqual(scored['arm_summaries']['reference_ai']['false_positive_candidates'], 1)
        self.assertEqual(scored['paired_rule_vs_reference_ai']['rules_false_positive_candidates'], 0)

    def test_new_classification_is_a_gain_without_claiming_a_missed_event(self):
        declaration = ("The board declared a cash dividend of $0.27 per share. "
                       "The dividend is payable on November 16, 2026, to shareholders of record "
                       "as of November 12, 2026, and the ex-dividend date is November 12, 2026.")
        url = 'https://www.sec.gov/fixture-classification'
        body = f'<p>{_TEXT}</p><p>{declaration}</p>'.encode()
        meta = self.fetcher._write_cache(url, body, 200, 'text/html')
        queued = us_review.enqueue_discovery(self.db, {'securities': [{'ticker': 'EXM', 'candidates': [{
            'url': url, 'source_type': 'REGULATOR', 'sha256': meta['sha256'], 'publication_date': '2026-11-01',
        }]}]})
        candidate = next(row for row in us_review.list_candidates(self.db)['candidates'] if row['url'] == url)
        self.document = us_review.read_document(self.db, candidate['id'], self.cache)
        signoff = self.signoff()
        decision = signoff['decisions'][0]
        decision.update(candidate_id=candidate['id'], mirror_ids=[], events=decision['events'][:1])
        us_review.sign_discovery(self.db, signoff, self.cache)

        class Reviewer(FixtureClient):
            def complete(self, **kwargs):
                prompt = json.loads(kwargs['user'])
                ref = next(p['paragraph_id'] for p in prompt['paragraphs'] if 'board declared' in p['text'])
                self._responses.append({'schema_version': REFERENCE_SCHEMA_VERSION, 'events': [
                    {'paragraph_id': ref, 'component': 'regular'},
                ]})
                return super().complete(**kwargs)

        report = evaluate_pilot(self.db, queued['run_id'], self.cache, client=Reviewer([]))
        paired = report['paired_rule_vs_reference_ai']
        self.assertEqual(paired['event_transitions'], {'incomplete_to_correct': 1})
        self.assertEqual(paired['recovered_missed_events'], 0)
        self.assertEqual(paired['net_correct_events'], 1)
        self.assertEqual(paired['tokens_per_net_correct_event']['basis'], 'simulated')
