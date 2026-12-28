"""Unit tests for locally merged upstream optimizations adapted to the 11-CA engine."""
from __future__ import annotations

import json
import os
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest import mock

from d2d import ca_pilot, ledger, security_master
from d2d.ca_engine_benchmark import evaluate_engine_dataset
from d2d.ca_profiles import get_profile
from d2d.ca_resolution import (
    _normalize_engine_prediction,
    build_ca_case,
    classify_currency_basis,
    role_quote_ok,
)
from d2d.sources import ca_all_extract
from tools import run_ca_agent


class ModelFallbackTests(unittest.TestCase):
    def test_verify_and_escalate_model_fallback_for_deepseek(self):
        env = {
            "CA_EVIDENCE_MODEL_ID": "deepseek-v4.1-flash",
        }
        with mock.patch.dict(os.environ, env, clear=True):
            self.assertEqual(run_ca_agent.resolve_verify_model(None), "deepseek-v4.1-flash")
            self.assertIsNone(run_ca_agent.resolve_escalate_model(None))
            self.assertEqual(run_ca_agent.resolve_verify_model("custom-model"), "custom-model")

    def test_explicit_verify_and_escalate_env_take_precedence(self):
        env = {
            "CA_EVIDENCE_MODEL_ID": "deepseek-v4.1-flash",
            "CA_EVIDENCE_VERIFY_MODEL": "qwen-plus",
            "CA_EVIDENCE_ESCALATE_MODEL": "deepseek-reasoner",
        }
        with mock.patch.dict(os.environ, env, clear=True):
            self.assertEqual(run_ca_agent.resolve_verify_model(None), "qwen-plus")
            self.assertEqual(run_ca_agent.resolve_escalate_model(None), "deepseek-reasoner")


class CurrencyRigorAndConfidenceTests(unittest.TestCase):
    def test_no_blind_usd_default_in_pilot_and_extractors(self):
        self.assertIsNone(ca_pilot._currency("Board approved a share repurchase program of 5 million shares."))
        bb = ca_pilot.extract_buyback("The Board authorized a share repurchase program for 10 million shares.")
        self.assertNotIn("currency", bb)

        # Bare '$' without adjacent amount must not infer USD
        ccy, basis = classify_currency_basis("Currency symbol $ mentioned without amount")
        self.assertIsNone(ccy)
        self.assertIsNone(basis)

        # Amount-adjacent '$' -> symbol_derived
        ccy, basis = classify_currency_basis("declared a quarterly dividend of $0.75 per share")
        self.assertEqual((ccy, basis), ("USD", "symbol_derived"))

        # Explicit ISO / US$ / U.S. dollars -> explicit
        ccy, basis = classify_currency_basis("declared a dividend of $0.75 per share payable in U.S. dollars")
        self.assertEqual((ccy, basis), ("USD", "explicit"))

        # All-stock merger with no currency mention should not fabricate currency
        m = ca_all_extract.extract_merger(
            "Alpha Corp. agreed to acquire Beta Inc. in an all-stock transaction where Beta holders receive 0.5 shares."
        )
        self.assertNotIn("currency", m)

    def test_dividend_prediction_keeps_high_confidence_with_direct_evidence_flag(self):
        profile = get_profile("REGULAR_CASH_DIVIDEND")
        pred = _normalize_engine_prediction(
            profile,
            "AAPL",
            "0000320193",
            "Apple Inc.",
            {"amount_per_share": "0.26", "record_date": "2026-05-11", "payment_date": "2026-05-14"},
            {"amount_per_share": "cash dividend of $0.26 per share"},
            set(),
            [{"url": "https://www.sec.gov/example", "form": "8-K", "filed": "2026-05-01"}],
            "rule",
            "awaiting_event_signoff",
            [],
            announcement_date="2026-05-01",
        )
        self.assertEqual(pred["fields"]["currency"], "USD")
        self.assertEqual(pred["currency_basis"], "symbol_derived")
        self.assertEqual(pred["field_status"]["currency"], "DERIVED")
        self.assertEqual(pred["fields"]["ex_date"], "2026-05-11")
        self.assertEqual(pred["ex_date_basis"], "t_plus_1_derived")
        self.assertEqual(pred["field_status"]["ex_date"], "DERIVED")
        # User-approved Option A: preserve HIGH while explicitly tagging direct_evidence=False
        self.assertEqual(pred["confidence"]["level"], "HIGH")
        self.assertFalse(pred["direct_evidence"])
        self.assertEqual(pred["evidence_authority"], "includes_derived")

    def test_dividend_without_any_currency_evidence_does_not_fabricate_usd(self):
        profile = get_profile("REGULAR_CASH_DIVIDEND")
        pred = _normalize_engine_prediction(
            profile,
            "TEST",
            None,
            "Test Corp",
            {"amount_per_share": "0.50", "record_date": "2026-06-10", "payment_date": "2026-06-20"},
            {"amount_per_share": "cash dividend of 0.50 per share"},
            set(),
            [],
            "rule",
            "awaiting_event_signoff",
            [],
            announcement_date="2026-06-01",
        )
        self.assertIsNone(pred["fields"].get("currency"))
        self.assertEqual(pred["field_status"]["currency"], "NOT_DISCLOSED_AT_ANNOUNCEMENT")

    def test_dual_metrics_contract_vs_strict_explicit(self):
        ref = {
            "reference_id": "div-dual-1",
            "action_type": "REGULAR_CASH_DIVIDEND",
            "engine_fields": {
                "issuer_identity": {"value": {"ticker": "AAPL"}, "status": "PRESENT"},
                "ex_date": {"value": "2026-05-11", "status": "DERIVED"},
                "record_date": {"value": "2026-05-11", "status": "PRESENT"},
                "payment_date": {"value": "2026-05-14", "status": "PRESENT"},
                "amount_per_share": {"value": "0.26", "status": "PRESENT"},
                "currency": {"value": "USD", "status": "PRESENT"},
            },
        }
        profile = get_profile("REGULAR_CASH_DIVIDEND")
        pred = _normalize_engine_prediction(
            profile,
            "AAPL",
            "0000320193",
            "Apple Inc.",
            {"amount_per_share": "0.26", "record_date": "2026-05-11", "payment_date": "2026-05-14"},
            {"amount_per_share": "cash dividend of $0.26 per share"},
            set(),
            [],
            "rule",
            "awaiting_event_signoff",
            [],
            announcement_date="2026-05-01",
        )
        ev = evaluate_engine_dataset([ref], {"div-dual-1": [pred]})
        # REGULAR_CASH_DIVIDEND ENGINE_REQUIRED_FIELDS has 4 fields:
        # issuer_identity, ex_date, amount_per_share, currency
        self.assertEqual(ev["dual_metrics"]["contract"]["value_hits"], 4)
        self.assertEqual(ev["dual_metrics"]["contract"]["value_total"], 4)
        # Strict explicit-only excludes derived ex_date + symbol_derived currency (2/4)
        self.assertEqual(ev["dual_metrics"]["strict_explicit"]["value_hits"], 2)
        self.assertEqual(ev["dual_metrics"]["strict_explicit"]["derived_field_count"], 2)


class DateRoleGuardTests(unittest.TestCase):
    def test_role_quote_ok_blocks_announcement_as_completion(self):
        self.assertFalse(
            role_quote_ok("completion_date", "On May 1, 2026, Company announced the completion of the acquisition.")
        )
        self.assertTrue(
            role_quote_ok("completion_date", "The acquisition was completed on May 15, 2026.")
        )
        self.assertFalse(
            role_quote_ok("effective_date", "On May 1, 2026, the Board announced a 2-for-1 stock split.")
        )
        self.assertTrue(
            role_quote_ok("effective_date", "Shares will begin trading on a split-adjusted basis on June 10, 2026.")
        )

    def test_build_ca_case_blocks_role_mismatched_date_override(self):
        profile = get_profile("STOCK_SPLIT_REVERSE")
        text = (
            "On May 1, 2026, the Board announced a 2-for-1 forward stock split. "
            "The split will become effective on June 10, 2026."
        )
        # Simulated grounded discovery proposal attempting to move effective_date to announcement date
        quote = "On May 1, 2026, the Board announced a 2-for-1 forward stock split."
        row = {
            "ticker": "ACME",
            "candidates": [
                {
                    "url": "https://www.sec.gov/acme-8k",
                    "sha256": "abc123",
                    "publication_date": "2026-05-01",
                    "form": "8-K",
                    "_inline_text": text,
                    "field_suggestions": [
                        {"field": "split_ratio", "value": "2:1", "quote": "2-for-1 forward stock split"},
                        {"field": "split_direction", "value": "forward", "quote": "forward stock split"},
                        {"field": "effective_date", "value": "2026-06-10", "quote": "effective on June 10, 2026"},
                    ],
                    "discovery_context": {
                        "status": "grounded_proposal",
                        "document_sha256": "abc123",
                        "kind": "current",
                        "quote": quote,
                        "span": [0, len(quote)],
                        "proposed_terms": {
                            "effective_date": {
                                "value": "2026-05-01",
                                "quote": "May 1, 2026",
                                "span": [3, 14],
                            }
                        },
                        "not_disclosed": [],
                    },
                }
            ],
        }
        _case, pred = build_ca_case(row, profile, None, ["2026-05-01"], model=None, use_semantic_check=False)
        self.assertIsNotNone(pred)
        # Rule value 2026-06-10 MUST be preserved; role-mismatched override blocked
        self.assertEqual(pred["fields"]["effective_date"], "2026-06-10")
        self.assertEqual(pred["verdict_log"]["effective_date"], "override_blocked_role_mismatch")


class IRRegistryAndLedgerAdapterTests(unittest.TestCase):
    def test_merged_ir_origins_combines_upstream_and_local(self):
        origins = security_master.merged_ir_origins()
        self.assertIn("NVDA", origins)
        self.assertTrue(origins["NVDA"]["ir_home"].startswith("https://"))
        self.assertGreaterEqual(len(origins), 30)

    def test_record_ca_prediction_authority_and_bitemporal_upgrade(self):
        profile = get_profile("REGULAR_CASH_DIVIDEND")
        pred_derived = _normalize_engine_prediction(
            profile,
            "AAPL",
            "0000320193",
            "Apple Inc.",
            {"amount_per_share": "0.26", "record_date": "2026-05-11", "payment_date": "2026-05-14"},
            {"amount_per_share": "cash dividend of $0.26 per share"},
            set(),
            [{"url": "https://www.sec.gov/aapl-1", "form": "8-K", "filed": "2026-05-01"}],
            "rule",
            "awaiting_event_signoff",
            [],
            announcement_date="2026-05-01",
        )
        pred_explicit = _normalize_engine_prediction(
            profile,
            "AAPL",
            "0000320193",
            "Apple Inc.",
            {
                "amount_per_share": "0.26",
                "record_date": "2026-05-11",
                "ex_date": "2026-05-08",
                "payment_date": "2026-05-14",
                "currency": "USD",
            },
            {
                "amount_per_share": "cash dividend of $0.26 per share in U.S. dollars",
                "ex_date": "ex-dividend date of May 8, 2026",
            },
            set(),
            [{"url": "https://www.sec.gov/aapl-2", "form": "8-K", "filed": "2026-05-02"}],
            "llm+rule",
            "awaiting_event_signoff",
            [],
            announcement_date="2026-05-01",
        )
        with tempfile.TemporaryDirectory() as td:
            db_path = Path(td) / "ledger.sqlite"
            with closing(ledger.connect(db_path)) as conn:
                ledger.run_start(conn, "r1")
                r1 = ledger.record_ca_prediction(
                    conn, "r1", "AAPL", "2026-05-01", pred_derived, observed_at="2026-05-01T12:00:00+00:00"
                )
                self.assertEqual(r1["version"], 1)
                self.assertEqual(r1["fields"]["ex_date"], "2026-05-11")

                # Explicit ex_date (authority 4) supersedes derived ex_date (authority 2)
                ledger.run_start(conn, "r2")
                r2 = ledger.record_ca_prediction(
                    conn, "r2", "AAPL", "2026-05-01", pred_explicit, observed_at="2026-05-02T12:00:00+00:00"
                )
                self.assertEqual(r2["version"], 2)
                self.assertEqual(r2["fields"]["ex_date"], "2026-05-08")

                # Knowledge-time as_of() reproduces earlier derived state
                snap1 = ledger.as_of(conn, "2026-05-01T23:59:59+00:00")
                self.assertEqual(snap1["AAPL:REGULAR_CASH_DIVIDEND:2026-05-01"]["fields"]["ex_date"], "2026-05-11")


if __name__ == "__main__":
    unittest.main()
