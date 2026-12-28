"""Unit and offline integration tests for the 11-CA blind Workflow B replication."""
from __future__ import annotations

from contextlib import closing
from datetime import date
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from d2d import batch_audit, snapshots
from d2d.ai.client import EnvHttpClient, FixtureClient, ModelResponse
from d2d.ca_action_spec import ACTION_TYPES
from d2d.ca_blind_router import build_family_seed_report, route_ca_families
from d2d.ca_profiles import (
    ALL_SEC_CA_FORMS,
    PROFILES_BY_ACTION,
    core_fields_complete,
    get_profile,
    rule_field_suggestions,
)
from d2d.ca_resolution import (
    build_ca_case,
    ca_passages,
    ca_semantic_check,
    ca_verify_terms,
)
from d2d.model import SourceType
from d2d.net import Fetcher, Recorder
from d2d.research_agent import investigate
from d2d.research_resolution import publish_research_states, review_work


class _DummyFixtureClient:
    """Minimal deterministic model stub returning queued raw text payloads."""

    def __init__(self, replies):
        self._replies = list(replies)
        self.model_id = "fixture-ca-test"
        self.calls = 0

    def complete(self, *, system, user, max_output_tokens, timeout):
        self.calls += 1
        text = self._replies.pop(0) if self._replies else "{}"
        if not isinstance(text, str):
            text = json.dumps(text)
        return ModelResponse(
            text=text,
            finish_reason="stop",
            input_tokens=120,
            output_tokens=60,
            usage_known=True,
            latency_ms=5,
            model_id=self.model_id,
        )


class CABlindWorkflowTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.cache = self.root / "cache"
        self.cache.mkdir()
        self.fetcher = Fetcher(
            self.cache,
            Recorder("ca-blind-test"),
            mode="replay",
            allowed_hosts={"www.sec.gov", "data.sec.gov", "ir.example.test"},
            content_parse=True,
        )

    def tearDown(self):
        self._tmp.cleanup()

    def _pin(self, url: str, body: str, content_type: str = "text/html; charset=utf-8") -> dict:
        return self.fetcher._write_cache(url, body.encode("utf-8"), 200, content_type, official=True)

    # 1. All 11 CAProfile definitions
    def test_all_eleven_profiles_registered_and_valid(self):
        self.assertEqual(set(PROFILES_BY_ACTION.keys()), set(ACTION_TYPES))
        self.assertEqual(len(PROFILES_BY_ACTION), 11)
        for form in ("8-K", "25", "25-NSE", "SC TO-I", "S-4", "425", "10-12B", "424B5"):
            self.assertIn(form, ALL_SEC_CA_FORMS)
        from d2d.ca_engine_spec import ENGINE_REQUIRED_FIELDS
        for action in ACTION_TYPES:
            p = get_profile(action)
            self.assertEqual(p.action_type, action)
            self.assertTrue(p.core_fields)
            self.assertEqual(p.engine_fields, ENGINE_REQUIRED_FIELDS[action])
            self.assertTrue(p.plan_system("default"))
            self.assertTrue(p.step_critic_system())
            self.assertTrue(p.context_system())
            self.assertIsNotNone(p.link_anchor_rx())
            self.assertIsNotNone(p.link_action_rx())
            self.assertIsNotNone(p.passage_anchor_rx())

    # 2. Local passage window slicing (token reduction)
    def test_ca_passages_isolates_event_clause_from_long_filing(self):
        profile = get_profile("STOCK_SPLIT_REVERSE")
        boilerplate = "Forward-looking statements involve risks and uncertainties. " * 140
        clause = (
            "On July 1, 2026, Example Corp announced that its Board of Directors approved a "
            "4-for-1 forward stock split of its common stock. Shareholders of record on July 10, 2026 "
            "will receive three additional shares for each share held, with trading on a split-adjusted "
            "basis beginning July 15, 2026."
        )
        full_text = boilerplate + "\n\n" + clause + "\n\n" + boilerplate
        self.assertGreater(len(full_text), 14_000)

        blocks = ca_passages(full_text, profile, {})
        self.assertTrue(1 <= len(blocks) <= 3)
        for _off, snippet in blocks:
            self.assertLessEqual(len(snippet), 1100)
        joined = " ".join(s for _, s in blocks)
        self.assertIn("4-for-1 forward stock split", joined)
        self.assertIn("July 15, 2026", joined)

    # 3. Grounding veto: accepts grounded quote, rejects hallucinated values & reversed dates
    def test_ca_semantic_check_and_grounding_veto(self):
        profile = get_profile("STOCK_SPLIT_REVERSE")
        text = (
            "Example Corp announced a 4-for-1 forward stock split of its common stock. "
            "Shareholders of record on July 10, 2026 will receive additional shares, "
            "effective July 15, 2026."
        )
        quote = (
            "Example Corp announced a 4-for-1 forward stock split of its common stock. "
            "Shareholders of record on July 10, 2026 will receive additional shares, "
            "effective July 15, 2026."
        )
        # Valid grounded reply
        good_model = _DummyFixtureClient([{
            "kind": "current",
            "passage": 1,
            "quote": quote,
            "terms": {
                "split_ratio": ["4:1", "4-for-1"],
                "direction": ["forward", "forward stock split"],
                "record_date": ["2026-07-10", "July 10, 2026"],
                "effective_date": ["2026-07-15", "July 15, 2026"],
            },
            "not_disclosed": [],
        }])
        res = ca_semantic_check(good_model, "EXMP", "case-1", {"sha256": "abc", "publication_date": "2026-07-01"}, text, profile)
        self.assertEqual(res["status"], "grounded_proposal")
        self.assertEqual(res["proposed_terms"]["split_ratio"]["value"], "4:1")
        self.assertEqual(res["proposed_terms"]["effective_date"]["value"], "2026-07-15")
        self.assertEqual(res["rejected_terms"], [])

        # Hallucinated ratio ("10:1") + reversed date order (effective before record) MUST be vetoed!
        bad_terms, errs = ca_verify_terms(
            quote,
            0,
            {
                "split_ratio": ["10:1", "4-for-1"],
                "record_date": ["2026-07-15", "July 15, 2026"],
                "effective_date": ["2026-07-10", "July 10, 2026"],
            },
            profile,
        )
        self.assertNotIn("split_ratio", bad_terms)
        self.assertNotIn("effective_date", bad_terms)
        self.assertTrue(any("split_ratio" in e for e in errs))
        self.assertTrue(any("date_order" in e for e in errs))

    # 4. Blind routing: deterministic single-event, same-day multi-event, and LLM fallback
    def test_blind_router_single_and_multi_event_and_llm_fallback(self):
        # 4a. Form 25 -> DELISTING
        f25_doc = {
            "url": "https://www.sec.gov/Archives/edgar/data/1/25.htm",
            "sha256": "sha_f25",
            "form": "25-NSE",
            "items": "",
            "filed": "2026-08-01",
            "text": "NOTIFICATION OF REMOVAL FROM LISTING AND/OR REGISTRATION UNDER SECTION 12(b). "
                    "Nasdaq hereby notifies the SEC of the removal from listing of Example Corp common stock effective August 11, 2026.",
        }
        r_delist = route_ca_families("EXMP", "2026-08-01", [f25_doc])
        self.assertEqual(r_delist["families"][0], "DELISTING")
        self.assertEqual(r_delist["router_mode"], "deterministic")

        # 4b. SEC 12(k) order -> TRADING_SUSPENSION
        s12k_doc = {
            "url": "https://www.sec.gov/files/litigation/suspensions/2026/34-99999.pdf",
            "sha256": "sha_12k",
            "form": "SEC 12(k) order",
            "items": "",
            "filed": "2026-08-05",
            "text": "ORDER OF SUSPENSION OF TRADING. It appears to the Securities and Exchange Commission that "
                    "trading in the securities of Example Corp should be suspended from 9:30 a.m. EDT on August 5, 2026 "
                    "through 11:59 p.m. EDT on August 18, 2026.",
        }
        r_susp = route_ca_families("EXMP", "2026-08-05", [s12k_doc])
        self.assertEqual(r_susp["families"], ["TRADING_SUSPENSION"])

        # 4c. Same-day multi-event: Regular cash dividend + Share repurchase program
        multi_doc = {
            "url": "https://www.sec.gov/Archives/edgar/data/2/ex99.htm",
            "sha256": "sha_multi",
            "form": "8-K",
            "items": "8.01",
            "filed": "2026-09-01",
            "text": "The Board of Directors declared a regular quarterly cash dividend of $0.50 per share of common stock, "
                    "payable on October 1, 2026 to shareholders of record on September 15, 2026. "
                    "In addition, the Board authorized a new $2.5 billion share repurchase program to buy back shares of common stock.",
        }
        r_multi = route_ca_families("EXMP", "2026-09-01", [multi_doc])
        self.assertIn("REGULAR_CASH_DIVIDEND", r_multi["families"])
        self.assertIn("BUYBACK_OR_TENDER", r_multi["families"])

        # 4d. Ambiguous doc -> falls back to tiny LLM router
        ambig_doc = {
            "url": "https://www.sec.gov/Archives/edgar/data/3/ex99.htm",
            "sha256": "sha_ambig",
            "form": "8-K",
            "items": "8.01",
            "filed": "2026-09-02",
            "text": "Example Corp issued a notice regarding its corporate restructuring transaction.",
        }
        router_llm = _DummyFixtureClient([{"families": ["DEMERGER_OR_SPIN_OFF"], "reason": "restructuring spin-off"}])
        r_llm = route_ca_families("EXMP", "2026-09-02", [ambig_doc], model=router_llm)
        self.assertEqual(router_llm.calls, 1)
        self.assertEqual(r_llm["families"], ["DEMERGER_OR_SPIN_OFF"])
        self.assertEqual(r_llm["router_mode"], "llm")

    # 5. Cross-document corroboration & official_terms_conflict -> persistent human hold
    def test_cross_document_corroboration_and_conflict_human_hold(self):
        profile = get_profile("STOCK_SPLIT_REVERSE")
        u1 = "https://www.sec.gov/Archives/edgar/data/10/d1.htm"
        u2 = "https://www.sec.gov/Archives/edgar/data/10/d2.htm"
        t1 = (
            "On July 1, 2026, Example Corp approved a 4-for-1 forward stock split of its common stock "
            "for shareholders of record on July 10, 2026."
        )
        t2_agree = (
            "Pursuant to the 4-for-1 forward stock split, shares will trade on a "
            "split-adjusted basis effective July 15, 2026."
        )
        m1 = self._pin(u1, f"<html><body><p>{t1}</p></body></html>")
        m2 = self._pin(u2, f"<html><body><p>{t2_agree}</p></body></html>")

        row_agree = {
            "ticker": "EXMP",
            "sec": {"cik": "10", "status": "examined"},
            "candidates": [
                {
                    "url": u1, "sha256": m1["sha256"], "source_type": "REGULATOR",
                    "publication_date": "2026-07-01",
                    "field_suggestions": rule_field_suggestions(profile, t1, "EXMP", "2026-07-01"),
                },
                {
                    "url": u2, "sha256": m2["sha256"], "source_type": "REGULATOR",
                    "publication_date": "2026-07-01",
                    "field_suggestions": rule_field_suggestions(profile, t2_agree, "EXMP", "2026-07-01"),
                },
            ],
        }
        case_ok, pred_ok = build_ca_case(row_agree, profile, self.cache, ("2026-06-25", "2026-07-08"),
                                         model=None, company_name="Example Corp", use_semantic_check=False)
        self.assertEqual(case_ok["state"], "awaiting_event_signoff")
        self.assertIsNotNone(pred_ok)
        self.assertIn(pred_ok["fields"]["split_ratio"], ("4:1", "4-for-1"))
        self.assertEqual(pred_ok["fields"]["ex_date"], "2026-07-15")

        # Now test conflicting official ratio (4:1 vs 5:1) -> human_review_required + persistent hold in SQLite
        u3 = "https://www.sec.gov/Archives/edgar/data/10/d3.htm"
        t3_conflict = "Example Corp approved a 5-for-1 forward stock split effective July 15, 2026."
        m3 = self._pin(u3, f"<html><body><p>{t3_conflict}</p></body></html>")
        row_conflict = {
            "ticker": "EXMP",
            "sec": {"cik": "10", "status": "examined"},
            "candidates": [
                row_agree["candidates"][0],
                {
                    "url": u3, "sha256": m3["sha256"], "source_type": "REGULATOR",
                    "publication_date": "2026-07-01",
                    "field_suggestions": rule_field_suggestions(profile, t3_conflict, "EXMP", "2026-07-01"),
                },
            ],
        }
        case_bad, _pred_bad = build_ca_case(row_conflict, profile, self.cache, ("2026-06-25", "2026-07-08"),
                                            model=None, company_name="Example Corp", use_semantic_check=False)
        self.assertEqual(case_bad["state"], "human_review_required")
        self.assertTrue(any(i["reason"] == "official_terms_conflict" for i in case_bad["issues"]))

        db_path = self.root / "events.sqlite"
        with closing(sqlite3.connect(db_path)) as db:
            published = publish_research_states(db, [case_bad])
            self.assertEqual(published[0]["state"], "human_review_required")
            work = review_work(db)
            self.assertTrue(any(w["reason"] == "official_terms_conflict" for w in work))

    # 6. End-to-end parameterized research_agent.investigate(task_profile="STOCK_SPLIT_REVERSE")
    def test_investigate_non_dividend_stock_split_end_to_end(self):
        home = "https://ir.example.test/news"
        release = "https://ir.example.test/news/2026-07-01-stock-split"
        self._pin("https://ir.example.test/robots.txt", "User-agent: *\nAllow: /\n", content_type="text/plain")
        home_meta = self._pin(home, '<html><body><a href="/news/2026-07-01-stock-split">Example Corp Announces 10-for-1 Stock Split</a></body></html>')
        self._pin(
            release,
            '<html><head><link rel="canonical" href="' + release + '">'
            '<meta property="article:published_time" content="2026-07-01"></head>'
            '<body><h1>Example Corp Announces 10-for-1 Forward Stock Split</h1>'
            '<p>On July 1, 2026, Example Corp announced a 10-for-1 forward stock split of its common stock. '
            'Shareholders of record on July 10, 2026 will receive nine additional shares for each share held, '
            'effective July 15, 2026.</p></body></html>',
        )
        seed = {
            "start": "2026-06-28",
            "end": "2026-07-05",
            "mode": "replay",
            "securities": [{
                "ticker": "EXMP",
                "sec": {"status": "examined", "cik": "1234", "filings": []},
                "ir": {"status": "examined", "dated_articles": [],
                       "archive_pages": [{"url": home, "sha256": home_meta["sha256"]}]},
                "candidates": [],
                "review_leads": [],
                "attempts": [],
            }],
            "candidate_count": 0,
        }
        journal = self.root / "split_journal.sqlite"
        out = investigate(
            seed,
            entry={"ir_home": home},
            fetchers={"ir.example.test": self.fetcher},
            sec_fetcher=self.fetcher,
            mode="rules",
            db_path=journal,
            evidence_cache=self.cache,
            task_profile="STOCK_SPLIT_REVERSE",
        )
        cands = out["securities"][0]["candidates"]
        self.assertTrue(cands, "expected STOCK_SPLIT_REVERSE candidate from parameterized research loop")
        fields = {s["field"]: s["value"] for s in cands[0].get("field_suggestions", [])}
        self.assertIn(fields.get("split_ratio"), ("10:1", "10-for-1"))
        with closing(sqlite3.connect(journal)) as db:
            entries = batch_audit.read(db)["entries"]
            self.assertTrue(any(e["action"] == "observed" for e in entries))

    # 7. DashScope enable_thinking=False guard on profile="chat"
    def test_dashscope_chat_profile_disables_thinking_by_default(self):
        client = EnvHttpClient(
            endpoint="https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions",
            api_key="test-key-not-real",
            model_id="deepseek-v4.1-flash",
            allowed_hosts=("dashscope.aliyuncs.com",),
            profile="chat",
            transport="python",
        )
        captured = {}

        class _FakeResp:
            def __init__(self, raw):
                self._raw = raw
            def read(self, _n=-1):
                return self._raw
            def __enter__(self):
                return self
            def __exit__(self, *a):
                return False

        class _FakeOpener:
            def open(self, req, timeout=10):
                captured["payload"] = json.loads(req.data.decode("utf-8"))
                return _FakeResp(json.dumps({
                    "model": "deepseek-v4.1-flash",
                    "choices": [{"message": {"content": '{"ok":true}'}, "finish_reason": "stop"}],
                    "usage": {"prompt_tokens": 10, "completion_tokens": 5},
                }).encode("utf-8"))

        with patch("d2d.ai.client.urllib.request.build_opener", return_value=_FakeOpener()):
            resp = client.complete(system="sys", user="usr", max_output_tokens=128, timeout=10)
        self.assertTrue(resp.ok)
        self.assertIs(captured["payload"].get("enable_thinking"), False)

    # 8. Step A fixes: par-value guard, bonus direction, T+1 derived ex_date, merger event_dates, historical CIKs
    def test_step_a_field_alignment_and_par_value_guards(self):
        from d2d.security_master import historical_identities
        from d2d.sources.ca_all_extract import extract_merger, extract_rights, _distribution_fields

        # Historical CIK master has verified integer CIKs only
        hist = historical_identities()
        self.assertGreaterEqual(len(hist), 20)
        self.assertEqual(hist.get("YOSH"), 1898604)
        self.assertEqual(hist.get("SPR"), 1364885)

        # Merger par value $0.01 must NOT become cash_per_share
        m_fields = extract_merger("Common Stock, $0.01 par value per share. Ingersoll Rand to acquire ILC Dover in an all-cash deal.")
        self.assertNotIn("cash_per_share", m_fields)

        # Rights par value $0.001 must NOT become subscription_price; transferable subscription right ratio extracted
        r_fields = extract_rights(
            "Common Stock, par value $0.001 per share. For each share of common stock held on March 6, 2024, "
            "holders will receive one transferable subscription right to purchase shares."
        )
        self.assertNotIn("subscription_price", r_fields)
        self.assertEqual(r_fields.get("subscription_ratio"), "1 right per 1 common share")

        # BGSF-style '<DATE> ex-dividend date' extraction
        act, d_fields = _distribution_fields(
            "Board declared a special cash dividend of $2.00 per share payable September 30, 2025 "
            "to holders of record September 23, 2025, the last day before the October 1, 2025 ex-dividend date."
        )
        self.assertEqual(act, "SPECIAL_CASH_DIVIDEND")
        self.assertEqual(d_fields.get("ex_date"), "2025-10-01")

        # T+1 DERIVED ex_date for REGULAR_CASH_DIVIDEND
        u_div = "https://www.sec.gov/Archives/edgar/data/320193/div.htm"
        t_div = "The Board declared a regular quarterly cash dividend of $0.27 per share payable November 16, 2026 to shareholders of record November 12, 2026."
        m_div = self._pin(u_div, f"<html><body><p>{t_div}</p></body></html>")
        p_div = get_profile("REGULAR_CASH_DIVIDEND")
        _, pred_div = build_ca_case(
            {"ticker": "AAPL", "sec": {"cik": "320193"}, "candidates": [{
                "url": u_div, "sha256": m_div["sha256"], "source_type": "REGULATOR",
                "publication_date": "2026-11-02",
                "field_suggestions": rule_field_suggestions(p_div, t_div, "AAPL", "2026-11-02"),
            }]},
            p_div, self.cache, ("2026-10-26", "2026-11-09"),
            use_semantic_check=False, announcement_date="2026-11-02",
        )
        self.assertEqual(pred_div["fields"]["ex_date"], "2026-11-12")
        self.assertEqual(pred_div["field_status"]["ex_date"], "DERIVED")

        # STOCK_OR_BONUS_DIVIDEND: split_direction='bonus' and ex_date from distribution_date
        u_sd = "https://www.sec.gov/Archives/edgar/data/928465/sd.htm"
        t_sd = "Board declared a 50% stock dividend on common stock payable on March 20, 2026 to holders of record on March 6, 2026."
        m_sd = self._pin(u_sd, f"<html><body><p>{t_sd}</p></body></html>")
        p_sd = get_profile("STOCK_OR_BONUS_DIVIDEND")
        _, pred_sd = build_ca_case(
            {"ticker": "DIT", "sec": {"cik": "928465"}, "candidates": [{
                "url": u_sd, "sha256": m_sd["sha256"], "source_type": "REGULATOR",
                "publication_date": "2026-02-10",
                "field_suggestions": rule_field_suggestions(p_sd, t_sd, "DIT", "2026-02-10"),
            }]},
            p_sd, self.cache, ("2026-02-03", "2026-02-17"),
            use_semantic_check=False, announcement_date="2026-02-10",
        )
        self.assertEqual(pred_sd["fields"]["split_direction"], "bonus")
        self.assertEqual(pred_sd["fields"]["ex_date"], "2026-03-20")

        # MERGER_AND_ACQUISITION: event_dates dict populated
        u_mg = "https://www.sec.gov/Archives/edgar/data/1699150/mg.htm"
        t_mg = "Ingersoll Rand announced an agreement to acquire ILC Dover."
        m_mg = self._pin(u_mg, f"<html><body><p>{t_mg}</p></body></html>")
        p_mg = get_profile("MERGER_AND_ACQUISITION")
        _, pred_mg = build_ca_case(
            {"ticker": "IR", "sec": {"cik": "1699150"}, "candidates": [{
                "url": u_mg, "sha256": m_mg["sha256"], "source_type": "REGULATOR",
                "publication_date": "2024-03-25",
                "field_suggestions": rule_field_suggestions(p_mg, t_mg, "IR", "2024-03-25"),
            }]},
            p_mg, self.cache, ("2024-03-18", "2024-04-01"),
            use_semantic_check=False, announcement_date="2024-03-25",
        )
        self.assertEqual(pred_mg["fields"]["event_dates"]["announcement_date"], "2024-03-25")

    # 9. End-to-end _run_one_task (validates investigate() args) + co-occurring dividend & buyback
    def test_runner_investigate_args_and_cooccurring_dividend_buyback(self):
        from types import SimpleNamespace
        from d2d.sources.ca_all_extract import detect_actions
        from d2d.sources.sec import SecAdapter
        from d2d.net import SourceAccessBatch
        import tools.run_ca_blind_agent as runner

        # 9a. Co-occurring regular quarterly dividend + buyback in one release must keep BOTH
        combo_text = (
            "Mastercard Incorporated today announced that its Board of Directors has declared "
            "a quarterly cash dividend of $1.00 per share payable on February 9, 2027 to holders "
            "of record on January 9, 2027, and authorized a new $16 billion share repurchase program."
        )
        detected_types = {x["action_type"] for x in detect_actions(combo_text, "MA", "2026-12-01")}
        self.assertIn("REGULAR_CASH_DIVIDEND", detected_types)
        self.assertIn("BUYBACK_OR_TENDER", detected_types)

        # 9b. _run_one_task invokes research_agent.investigate() cleanly with zero TypeError/ValueError
        sec_url = "https://www.sec.gov/Archives/edgar/data/12345/000001234526000001/test8k.htm"
        sec_html = (
            "<html><body><p>Item 8.01 Other Events. On December 1, 2026, the Board declared a "
            "quarterly cash dividend of $0.50 per share payable on January 15, 2027.</p></body></html>"
        )
        meta = self._pin(sec_url, sec_html)
        fake_capture = {
            "ticker": "TEST",
            "announcement_date": "2026-12-01",
            "company_name": "Test Corp.",
            "start": "2026-11-24",
            "end": "2026-12-08",
            "discovery": "SEC_FILINGS",
            "docs": [{
                "doc_id": "sec-test-1",
                "url": sec_url,
                "sha256": meta["sha256"],
                "form": "8-K",
                "items": "8.01",
                "filed": "2026-12-01",
                "source_type": SourceType.REGULATOR.value,
                "accession": "0000012345-26-000001",
                "fetched_at": "2026-12-01T12:00:00Z",
                "text": "Item 8.01 Other Events. On December 1, 2026, the Board declared a quarterly cash dividend of $0.50 per share payable on January 15, 2027.",
                "title": "8-K 2026-12-01",
            }],
            "report": {
                "start": "2026-11-24",
                "end": "2026-12-08",
                "mode": "replay",
                "securities": [{
                    "ticker": "TEST",
                    "sec": {"status": "examined", "cik": "12345", "filings": []},
                    "ir": {"status": "not_examined", "dated_articles": [], "archive_pages": []},
                    "candidates": [],
                    "review_leads": [],
                    "candidate_checks": [],
                    "documents_available": 1,
                    "attempt_counts": {},
                    "attempts": [],
                }],
                "candidate_count": 0,
            },
        }
        task = SimpleNamespace(
            task_id="ca-test-0001",
            ticker="TEST",
            announcement_date="2026-12-01",
            cohort="test",
            as_input=lambda: {"task_id": "ca-test-0001", "ticker": "TEST", "announcement_date": "2026-12-01"},
        )
        args = SimpleNamespace(
            lookback_days=7, lookahead_days=7, max_filings=4, max_docs=4,
            no_12k=True, no_issuer_q4=True, max_families=3,
            max_research_actions=2, max_research_plans=1, max_research_seconds=20,
            critic_reads=1, review_candidates=False, step_critic=False,
            skip_research=False, no_semantic_check=True,
        )
        out_dir = self.root / "out"
        out_dir.mkdir()
        with patch.object(runner, "blind_initial_capture", return_value=fake_capture):
            res = runner._run_one_task(
                task,
                sec_fetcher=self.fetcher,
                sec_adapter=SecAdapter(self.fetcher),
                titles={},
                builtin_ciks={"TEST": 12345},
                builtin_homes={},
                shared_model=None,
                cache_dir=self.cache,
                out_dir=out_dir,
                access_batch=SourceAccessBatch(),
                args=args,
            )
        self.assertTrue(res["family_runs"])
        fr = res["family_runs"][0]
        self.assertEqual(fr["action_type"], "REGULAR_CASH_DIVIDEND")
        self.assertEqual(fr["research_status"], "ran", f"investigate() failed: {fr.get('research_error')}")
        self.assertEqual(fr["research_error"], "")
        self.assertTrue(res["predictions"])

    # 10. Common/preferred stock dividend disambiguation + router doc ranking + multi-family snippets + 0-day lookback
    def test_common_stock_dividend_and_router_ranking_snippets(self):
        from datetime import date
        from d2d.extract import classify_event, has_stock_distribution_phrase
        from d2d.sources.ca_all_extract import detect_actions
        from d2d.ca_blind_router import (
            _compact_router_snippet,
            _router_doc_rank,
            blind_initial_capture,
        )
        import inspect

        # 1. 'common stock dividend' / 'preferred stock dividend' are REGULAR_CASH_DIVIDEND, NOT STOCK_OR_BONUS_DIVIDEND
        wfc_text = (
            "Wells Fargo & Company Announces Common Stock Dividend. "
            "On October 27, 2026, the Board declared a quarterly common stock dividend of $0.45 per share "
            "payable December 1, 2026 to stockholders of record November 6, 2026."
        )
        self.assertFalse(has_stock_distribution_phrase(wfc_text))
        ev_type, flags = classify_event(wfc_text)
        self.assertEqual(ev_type, "CASH_DISTRIBUTION")
        self.assertNotIn("STOCK_DISTRIBUTION", flags)
        acts = {a["action_type"] for a in detect_actions(wfc_text, "WFC", "2026-10-27")}
        self.assertIn("REGULAR_CASH_DIVIDEND", acts)
        self.assertNotIn("STOCK_OR_BONUS_DIVIDEND", acts)

        # Table-header concatenation 'Dividend Per Share Dividend Per Depositary Share' must NOT trigger stock dividend
        self.assertFalse(has_stock_distribution_phrase("Dividend Per Share Dividend Per Depositary Share"))

        # Genuine 5% stock dividend still triggers STOCK_OR_BONUS_DIVIDEND
        stk_text = "The Board declared a 5% stock dividend on common stock to holders of record May 15, 2026."
        self.assertTrue(has_stock_distribution_phrase(stk_text))
        stk_acts = {a["action_type"] for a in detect_actions(stk_text, "STKD", "2026-05-01")}
        self.assertIn("STOCK_OR_BONUS_DIVIDEND", stk_acts)

        # 2. Router doc ranking: same-day ISSUER_Q4 dividend release outranks 10-Q & EX-22.1 boilerplate
        anchor = date(2026, 10, 27)
        d_10q = {"form": "10-Q", "filed": "2026-10-28", "url": "https://www.sec.gov/Archives/edgar/data/1/bkr-20260930.htm"}
        d_ex22 = {"form": "10-Q", "filed": "2026-10-28", "url": "https://www.sec.gov/Archives/edgar/data/1/bkr20260930exhibit221.htm"}
        d_q4 = {"form": "ISSUER_Q4", "filed": "2026-10-27", "url": "https://investors.bakerhughes.com/news-releases/Baker-Hughes-Declares-Quarterly-Dividend/default.aspx"}
        ranked = sorted(
            [d_10q, d_ex22, d_q4],
            key=lambda d: _router_doc_rank(d, anchor, ["REGULAR_CASH_DIVIDEND"] if d is d_q4 else ["MERGER_AND_ACQUISITION"]),
        )
        self.assertIs(ranked[0], d_q4)
        self.assertIs(ranked[-1], d_ex22)

        # 3. Multi-family snippet exposes BOTH early merger recap AND late dividend paragraph in 20KB+ release
        long_text = (
            "Third quarter results reflect the completed acquisition of Apogee Therapeutics. "
            + ("Routine quarterly revenue and operating expense commentary. " * 320)
            + "Additionally, the Board of Directors declared a quarterly cash dividend of $1.73 per share payable February 13, 2027."
        )
        snip = _compact_router_snippet(
            {"title": "AbbVie Reports Q3 2026 Results", "text": long_text},
            families=["MERGER_AND_ACQUISITION", "REGULAR_CASH_DIVIDEND"],
        )
        self.assertIn("$1.73", snip)
        self.assertIn("acquisition of Apogee", snip)

        # 4. Default capture window is lookback_days=0, lookahead_days=6
        sig = inspect.signature(blind_initial_capture)
        self.assertEqual(sig.parameters["lookback_days"].default, 0)
        self.assertEqual(sig.parameters["lookahead_days"].default, 0)

    # 11. Runtime stopping / review / hold gates aligned with ENGINE_REQUIRED_FIELDS
    def test_runtime_gates_aligned_with_engine_required_fields(self):
        from types import SimpleNamespace
        from d2d.ca_profiles import (
            missing_required_fields,
            required_fields_complete,
        )
        from d2d.research_agent import followup_need

        # 1) BUYBACK_OR_TENDER: old core shortcut (event_stage + authorization_amount) must NOT stop early
        p_bb = get_profile("BUYBACK_OR_TENDER")
        bb_auth_only = [{
            "publication_date": "2026-10-01",
            "sha256": "abc",
            "field_suggestions": [
                {"field": "event_stage", "value": "authorization"},
                {"field": "authorization_amount", "value": "1000000000"},
            ],
        }]
        self.assertFalse(required_fields_complete(p_bb, bb_auth_only))
        need = followup_need(bb_auth_only, profile=p_bb)
        self.assertEqual(need["missing"], ["buyback_price", "buyback_ratio", "event_date"])
        self.assertEqual(need["action"], "find_corroborating_official_terms")
        # Once event_date is present and grounded review confirms price/ratio not disclosed -> complete!
        bb_resolved = [{
            "publication_date": "2026-10-01",
            "sha256": "abc",
            "field_suggestions": [
                {"field": "event_stage", "value": "authorization"},
                {"field": "authorization_amount", "value": "1000000000"},
                {"field": "event_date", "value": "2026-10-01"},
            ],
            "discovery_context": {
                "status": "grounded_proposal",
                "proposed_terms": {},
                "not_disclosed": ["buyback_price", "buyback_ratio"],
            },
        }]
        self.assertTrue(required_fields_complete(p_bb, bb_resolved))

        # 2) MERGER_AND_ACQUISITION: stock-only deal with only target + stock_term must NOT stop early
        p_ma = get_profile("MERGER_AND_ACQUISITION")
        self.assertEqual(
            set(missing_required_fields(p_ma, {"target_identity": "Tgt", "stock_term": "0.5", "consideration_type": "stock"})),
            {"acquirer_identity", "receiving_security", "receiving_currency", "event_dates"},
        )
        # Cash-only deal with all applicable cash fields is complete without stock_term/receiving_*
        self.assertEqual(
            missing_required_fields(p_ma, {
                "target_identity": "Tgt",
                "acquirer_identity": "Acq",
                "cash_term": "25.00",
                "cash_ccy": "USD",
                "event_dates": "2026-10-01",
                "consideration_type": "cash",
            }),
            [],
        )

        # 3) DEMERGER_OR_SPIN_OFF requires child_ccy and child_issuance (not just old core_fields)
        p_sp = get_profile("DEMERGER_OR_SPIN_OFF")
        self.assertEqual(
            set(missing_required_fields(p_sp, {"stock_rate": "1:4", "child_ticker": "SPN", "ex_date": "2026-10-15"})),
            {"child_ccy", "child_issuance"},
        )

        # 4) REGULAR_CASH_DIVIDEND derives ex_date from record_date >= 2024-05-28 (US T+1)
        p_div = get_profile("REGULAR_CASH_DIVIDEND")
        self.assertEqual(
            missing_required_fields(p_div, {"distribution_amount": "0.27", "currency": "USD", "record_date": "2026-11-12"}),
            [],
        )
        self.assertEqual(
            missing_required_fields(p_div, {"distribution_amount": "0.27", "record_date": "2026-11-12"}),
            ["currency"],
        )

        # 5) Runtime targets follow the active engine contract.  The 229
        # candidate GT scores delisting_effective_date only for DELISTING;
        # TRADING_SUSPENSION still requires three runtime fields (issuer_identity
        # is supplied by the case identity, not requested as a date/market field).
        self.assertEqual(get_profile("DELISTING").runtime_required_fields(), ("delisting_effective_date",))
        self.assertEqual(get_profile("TRADING_SUSPENSION").runtime_required_fields(), ("halt_start_at", "trading_resumption_at", "affected_market"))

        # 6) build_ca_case must trigger semantic check when buyback lacks engine required fields even if old core_fields present
        u = "https://www.sec.gov/Archives/edgar/data/99/bb.htm"
        txt = "On October 1, 2026, Example Corp authorized a $500 million open-market share repurchase program."
        meta = self._pin(u, f"<html><body><p>{txt}</p></body></html>")
        called = {"n": 0}

        class _MockBuybackModel:
            def complete(self, *, system, user, max_output_tokens=400, timeout=45):
                called["n"] += 1
                payload = {
                    "kind": "current",
                    "passage": 1,
                    "quote": txt,
                    "terms": {"event_date": ["2026-10-01", "October 1, 2026"]},
                    "not_disclosed": ["buyback_price", "buyback_ratio"],
                }
                return SimpleNamespace(
                    ok=True, finish_reason="stop", text=json.dumps(payload),
                    usage_event_id="u-bb-1", skipped=False, cached=False,
                    model_id="mock", usage_known=True, input_tokens=50, output_tokens=30,
                )

        row = {
            "ticker": "EXMP",
            "sec": {"cik": "99", "status": "examined"},
            "candidates": [{
                "url": u, "sha256": meta["sha256"], "source_type": "REGULATOR",
                "publication_date": "2026-10-01",
                "field_suggestions": [
                    {"field": "event_stage", "value": "authorization", "quote": txt, "span": [0, len(txt)]},
                    {"field": "authorization_amount", "value": "500000000", "quote": "$500 million", "span": [45, 57]},
                ],
            }],
        }
        case, pred = build_ca_case(row, p_bb, self.cache, ("2026-10-01", "2026-10-07"),
                                   model=_MockBuybackModel(), company_name="Example Corp", use_semantic_check=True)
        self.assertEqual(called["n"], 1, "expected semantic check to run because ENGINE_REQUIRED_FIELDS were missing")
        self.assertEqual(case["state"], "awaiting_event_signoff")
        self.assertEqual(pred["fields"]["event_date"], "2026-10-01")
        self.assertEqual(pred["field_status"]["buyback_price"], "NOT_DISCLOSED_AT_ANNOUNCEMENT")

    # 12. MERGER anti-fabrication + stock/mixed normalization & BUYBACK price/ratio/event_date
    def test_merger_and_buyback_extraction_and_grounding_guards(self):
        from d2d.sources.ca_all_extract import extract_buyback, extract_merger
        from d2d.ca_resolution import ca_verify_terms

        # 1) All-stock merger with implied per-share value must NOT fabricate cash_term
        all_stock_txt = (
            "Fulton Financial Corporation to acquire Blue Foundry Bancorp in an all-stock transaction. "
            "Each share of Blue Foundry common stock will be converted into 0.6500 shares of Fulton common stock, "
            "representing an implied value of $11.67 per share based on Fulton's closing stock price."
        )
        m_stock = extract_merger(all_stock_txt, "2025-11-24")
        self.assertNotIn("cash_per_share", m_stock)
        self.assertEqual(m_stock.get("exchange_ratio"), "0.6500")
        self.assertEqual(m_stock.get("consideration_type"), "stock")

        # Grounding veto rejects implied stock value as cash_term AND non-numeric prose as stock_term
        p_ma = get_profile("MERGER_AND_ACQUISITION")
        rej = {}
        terms, _errs = ca_verify_terms(
            all_stock_txt,
            0,
            {
                "cash_term": ["11.67", "implied value of $11.67 per share"],
                "stock_term": ["all-stock transaction", "all-stock transaction"],
            },
            p_ma,
            field_rejections=rej,
        )
        self.assertNotIn("cash_term", terms)
        self.assertNotIn("stock_term", terms)
        self.assertIn("cash_term", rej)
        self.assertIn("stock_term", rej)

        # 2) Mixed merger with cash + stock + election extracts all cleanly and resolves receiving_security/currency
        mixed_txt = (
            "Eastern Bankshares, Inc. announced a cash and stock transaction to acquire HarborOne Bancorp. "
            "Shareholders may elect to receive either $12.00 per share in cash or 0.765 shares of Eastern common stock."
        )
        m_mix = extract_merger(mixed_txt, "2025-04-24")
        self.assertEqual(m_mix.get("cash_per_share"), "$12.00")
        self.assertEqual(m_mix.get("exchange_ratio"), "0.765")
        self.assertEqual(m_mix.get("option_election"), {"election_type": "stock_or_cash"})
        u_m = "https://www.sec.gov/Archives/edgar/data/100/m.htm"
        meta_m = self._pin(u_m, f"<html><body><p>{mixed_txt}</p></body></html>")
        row_m = {
            "ticker": "EBC",
            "sec": {"cik": "100", "status": "examined"},
            "candidates": [{
                "url": u_m, "sha256": meta_m["sha256"], "source_type": "REGULATOR",
                "publication_date": "2025-04-24",
                "field_suggestions": rule_field_suggestions(p_ma, mixed_txt, "EBC", "2025-04-24"),
            }],
        }
        _case_m, pred_m = build_ca_case(
            row_m, p_ma, self.cache, ("2025-04-24", "2025-04-30"),
            model=None, company_name="Eastern Bankshares, Inc.",
            use_semantic_check=False, announcement_date="2025-04-24",
        )
        self.assertEqual(pred_m["fields"]["cash_term"], "12.00")
        self.assertEqual(pred_m["fields"]["cash_ccy"], "USD")
        self.assertEqual(pred_m["fields"]["stock_term"], "0.765")
        self.assertEqual(pred_m["fields"]["acquirer_identity"], "Eastern Bankshares, Inc.")
        self.assertEqual(pred_m["fields"]["receiving_security"], "Eastern Bankshares, Inc.")
        self.assertEqual(pred_m["fields"]["receiving_currency"], "USD")
        self.assertEqual(pred_m["fields"]["option_election"], {"election_type": "stock_or_cash"})

        # 3) Numeric-only target like "100" from "acquire 100% of ..." is rejected
        m_num = extract_merger("Example Corp to acquire 100% of the shares of Target Co in an all-cash deal for $25.00 per share in cash.")
        self.assertNotEqual(m_num.get("target"), "100")

        # 4) BUYBACK extracts average buyback_price, buyback_ratio, and defaults event_date to announcement_date
        bb_exec = extract_buyback(
            "The Company has completed its $30 million Share Repurchase Program for 2,545,402 shares "
            "at an average price per share of $11.79, representing approximately 6% of outstanding common stock."
        )
        self.assertEqual(bb_exec.get("buyback_price"), "$11.79 per share")
        self.assertEqual(bb_exec.get("buyback_ratio"), "approximately 6%")

        bb_open = extract_buyback("Board of Directors authorized a $250 million open-market share repurchase program.")
        self.assertNotIn("buyback_price", bb_open)
        self.assertNotIn("buyback_ratio", bb_open)

    # 13. RETURN_OF_CAPITAL annual 1099-DIV / tax-character routing and anti-fabrication guards
    def test_roc_tax_reporting_routing_and_amount_guard(self):
        from d2d.sources.ca_all_extract import _distribution_fields

        # 8-K cover page announcing annual tax reporting info routes to RETURN_OF_CAPITAL, NOT REGULAR_CASH_DIVIDEND
        cover_doc = {
            "url": "https://www.sec.gov/Archives/edgar/data/1574085/8k.htm",
            "sha256": "sha_roc_cover",
            "form": "8-K",
            "items": "7.01",
            "filed": "2026-01-27",
            "text": "On January 27, 2026, Braemar Hotels & Resorts Inc. announced certain tax reporting information "
                    "related to its 2025 common and preferred share distributions.",
        }
        ex_rwt = {
            "url": "https://www.sec.gov/Archives/edgar/data/930236/ex99.htm",
            "sha256": "sha_roc_rwt",
            "form": "8-K",
            "items": "7.01",
            "filed": "2024-01-30",
            "text": "Redwood Trust Announces Dividend Distribution Tax Information for 2023. "
                    "All common stock dividend distributions paid during 2023 include the first quarter 2023 "
                    "regular dividend distribution of $0.23 per share and Series A Preferred dividend of $0.625 per share. "
                    "A portion of 2023 distributions constitutes a return of capital for federal income tax purposes.",
        }
        routed = route_ca_families("BHR", "2026-01-27", [cover_doc])
        self.assertEqual(routed["families"], ["RETURN_OF_CAPITAL"])
        self.assertEqual(routed["router_mode"], "deterministic")

        # Multi-quarter / preferred tax table MUST NOT pull $0.23 or $0.625 as amount_per_share
        act_rwt, f_rwt = _distribution_fields(ex_rwt["text"])
        self.assertEqual(act_rwt, "RETURN_OF_CAPITAL")
        self.assertEqual(f_rwt.get("distribution_nature"), "return_of_capital_tax_character")
        self.assertNotIn("amount_per_share", f_rwt)
        self.assertNotIn("ex_date", f_rwt)

        # Single 100% Return-of-Capital Common Stock 1099-DIV row extracts exact per-share amount ($0.2000000)
        bhr_2026 = (
            "BRAEMAR HOTELS & RESORTS ANNOUNCES TAX REPORTING INFORMATION FOR 2025 COMMON AND PREFERRED SHARE DISTRIBUTIONS. "
            "Security Description CUSIP Ticker Symbol Distributions Per Share Ordinary Taxable Dividend "
            "Section 199A Dividend Capital Gain Distribution Return of Capital "
            "Common Stock 10482B101 BHR $0.2000000 $0.0000000 $0.0000000 $0.0000000 $0.2000000 "
            "Series B Preferred Stock 10482B200 BHRPrB $1.3752000 $0.0000000 $0.0000000 $0.0000000 $1.3752000"
        )
        act_bhr, f_bhr = _distribution_fields(bhr_2026)
        self.assertEqual(act_bhr, "RETURN_OF_CAPITAL")
        self.assertEqual(f_bhr.get("amount_per_share"), "$0.2000000")

    # 14. TRADING_SUSPENSION full-month parsing, ticker-in-PDF fallback, and unconditional 12(k) capture
    def test_sec_12k_full_month_parsing_and_ticker_pdf_fallback(self):
        from d2d.sources import sec_trading_suspensions as s12k

        sample_html = (
            '<div><time datetime="2026-06-12T01:09:01Z">June 11, 2026</time>'
            '<div class="release-view__respondents">'
            '<a href="https://www.sec.gov/files/litigation/suspensions/2026/34-105675.pdf">'
            'Happy City Holdings Limited</a></div></div>'
            '<div><time datetime="2026-02-02T00:50:54Z">Feb. 1, 2026</time>'
            '<div class="release-view__respondents">'
            '<a href="https://www.sec.gov/files/litigation/suspensions/2026/34-104763.pdf">'
            'TechCreate Group Ltd.</a></div></div>'
        )
        entries = s12k.parse_entries(sample_html)
        self.assertEqual(len(entries), 2)
        self.assertEqual(entries[0]["published"], "2026-06-11")
        self.assertEqual(entries[1]["published"], "2026-02-01")

        # Issuer missing from company_tickers.json is still matched via ticker cited inside the 12(k) PDF
        fake_pdf_text = (
            "ORDER OF SUSPENSION OF TRADING. Trading in the securities of TechCreate Group Ltd. "
            "(“TCGL”) (CIK No. 0002047190) is suspended from 9:30 a.m. EDT on February 2, 2026."
        )
        with patch.object(s12k, "_entries_for_year", return_value=entries), \
             patch.object(s12k, "_fetch_pdf_text", return_value=fake_pdf_text):
            order = s12k.find_order("TCGL", "2026-02-01", titles={}, max_day_diff=0)
        self.assertIsNotNone(order)
        self.assertEqual(order["company"], "TechCreate Group Ltd.")
        self.assertEqual(order["filed"], "2026-02-01")

    # 15. BUYBACK_OR_TENDER equity-plan ratio guard (ZYME 20% reserved-for-issuance rejection)
    def test_buyback_ratio_rejects_equity_plan_percentage(self):
        from d2d.ca_pilot import extract_buyback

        zyme_like = (
            "The Board authorized a $60 million share repurchase program. "
            "Awards may be granted with respect to a maximum fixed amount equal to 20% of the Shares "
            "reserved for issuance under the Plan at the Effective Date."
        )
        out = extract_buyback(zyme_like)
        self.assertEqual(out.get("authorization_amount"), "60000000")
        self.assertNotIn("buyback_ratio", out)

        valid_ratio = (
            "The Board authorized a share repurchase program to buy back up to 10% of its outstanding common stock."
        )
        out_ok = extract_buyback(valid_ratio)
        self.assertEqual(out_ok.get("buyback_ratio"), "up to 10%")


if __name__ == "__main__":
    unittest.main()
