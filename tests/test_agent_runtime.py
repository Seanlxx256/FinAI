"""LLM-first agent runtime: global control, guardrails, budgets and evidence."""
from __future__ import annotations

import json
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from d2d.ai.client import ModelResponse
from d2d.agent_runtime import (
    AgentRuntime,
    Budget,
    DocumentRecord,
    GuardrailEngine,
    ReplayCorpus,
    ResearchState,
    ToolRegistry,
    build_system_prompt,
    parse_decision,
    register_contract_tools,
)
from d2d.agent_runtime.replay_tools import register_replay_tools
from d2d.agent_runtime.state import parse_event_proposals
from d2d.agent_runtime.agent import _document_index, _format_observations
from d2d.agent_runtime.guardrails import _suggest_quote

TICKER = "IBCP"
DATE = "2026-03-18"
DOC_URL = "https://www.sec.gov/Archives/edgar/data/39311/000003931126000020/ibcp-20260318ex991jointpre.htm"
DOC_TEXT = (
    "Independent Bank Corporation and HCB Financial Corp. Announce Definitive Merger Agreement "
    "March 18, 2026. Under the terms of the merger agreement, HCB Financial Corp. will merge with "
    "and into Independent Bank Corporation. The all-cash consideration of $17.51 per share will be "
    "paid in USD to holders of HCB Financial Corp. common stock. The merger agreement provides for "
    "a fixed cash consideration with no holder election. The transaction is expected to close in "
    "the third quarter of 2026. The boards of directors of both companies have approved the merger "
    "agreement. The transaction is subject to regulatory approvals and customary closing conditions."
)


def make_document() -> DocumentRecord:
    return DocumentRecord(
        url=DOC_URL, text=DOC_TEXT, title="8-K filed 2026-03-18 (ibcp-20260318ex991jointpre.htm)",
        form="8-K", filed=DATE, source_type="REGULATOR", sha256="a" * 64,
    )


def make_corpus() -> ReplayCorpus:
    return ReplayCorpus(
        [make_document()],
        name="test:ibcp",
        task_input={"ticker": TICKER, "announcement_date": DATE},
        company_name="Independent Bank Corporation",
    )


def make_registry(corpus: ReplayCorpus) -> ToolRegistry:
    registry = ToolRegistry()
    register_contract_tools(registry)
    register_replay_tools(registry, corpus)
    return registry


def valid_fields(*, quote_override: dict | None = None, document_url: str = DOC_URL) -> dict:
    quote_override = quote_override or {}
    target_quote = "HCB Financial Corp. will merge with and into Independent Bank Corporation."
    acquirer_quote = (
        "Independent Bank Corporation and HCB Financial Corp. Announce Definitive Merger Agreement "
        "March 18, 2026.")
    cash_quote = (
        "The all-cash consideration of $17.51 per share will be paid in USD to holders of "
        "HCB Financial Corp. common stock.")
    dates_quote = (
        "Independent Bank Corporation and HCB Financial Corp. Announce Definitive Merger Agreement "
        "March 18, 2026.")
    return {
        "target_identity": {
            "status": "PRESENT", "value": "HCB Financial Corp.",
            "quote": quote_override.get("target_identity", target_quote), "document_url": document_url,
        },
        "acquirer_identity": {
            "status": "PRESENT", "value": "Independent Bank Corporation",
            "quote": quote_override.get("acquirer_identity", acquirer_quote), "document_url": document_url,
        },
        "cash_term": {
            "status": "PRESENT", "value": "17.51",
            "quote": quote_override.get("cash_term", cash_quote), "document_url": document_url,
        },
        "cash_ccy": {
            "status": "PRESENT", "value": "USD",
            "quote": quote_override.get("cash_ccy", cash_quote), "document_url": document_url,
        },
        "event_dates": {
            "status": "PRESENT", "value": {"announcement_date": DATE},
            "quote": quote_override.get("event_dates", dates_quote), "document_url": document_url,
        },
        "option_election": {
            "status": "NOT_APPLICABLE", "value": None,
            "quote": "The merger agreement provides for a fixed cash consideration with no holder election.",
            "document_url": document_url,
            "note": "Fixed cash consideration; no holder election.",
        },
        "stock_term": {
            "status": "NOT_APPLICABLE", "value": None,
            "basis": "All-cash merger; no stock consideration.",
        },
        "receiving_security": {
            "status": "NOT_APPLICABLE", "value": None,
            "basis": "All-cash merger; no receiving security.",
        },
        "receiving_currency": {
            "status": "NOT_APPLICABLE", "value": None,
            "basis": "All-cash merger; no receiving currency.",
        },
    }


def valid_finish(*, quote_override: dict | None = None, document_url: str = DOC_URL) -> dict:
    return {
        "action": "finish",
        "reason": "The merger press release supports all applicable required fields.",
        "events": [{
            "action_type": "MERGER_AND_ACQUISITION",
            "summary": "All-cash merger of HCB Financial Corp. into Independent Bank Corporation.",
            "fields": valid_fields(quote_override=quote_override, document_url=document_url),
        }],
    }


class ScriptedLLM:
    model_id = "fixture-lead-model"

    def __init__(self, responses: list[dict | str]):
        self.responses = list(responses)
        self.prompts: list[dict] = []

    def complete(self, *, system: str, user: str, max_output_tokens: int, timeout: float):
        self.prompts.append({"system": system, "user": user,
                             "max_output_tokens": max_output_tokens, "timeout": timeout})
        if not self.responses:
            return ModelResponse(error="fixture exhausted", error_kind="fixture_exhausted",
                                 model_id=self.model_id)
        item = self.responses.pop(0)
        if isinstance(item, ModelResponse):
            return item
        text = item if isinstance(item, str) else json.dumps(item, ensure_ascii=False)
        return ModelResponse(text=text, input_tokens=120, output_tokens=60,
                             finish_reason="stop", model_id=self.model_id,
                             usage_known=True, latency_ms=5)


class GuardrailTests(unittest.TestCase):
    def setUp(self):
        self.state = ResearchState(input={"ticker": TICKER, "announcement_date": DATE})
        self.state.documents[DOC_URL] = make_document()
        self.engine = GuardrailEngine(allowed_urls={DOC_URL})

    def events(self, fields: dict):
        return parse_event_proposals([{
            "action_type": "MERGER_AND_ACQUISITION",
            "summary": "test",
            "fields": fields,
        }])

    def test_valid_m_and_a_proposal_passes(self):
        report = self.engine.check(self.state, self.events(valid_fields()))
        self.assertTrue(report.ok, report.to_dict())
        self.assertEqual(report.metrics["required_fields"], 5)
        self.assertEqual(report.metrics["resolved_fields"], 5)
        self.assertEqual(report.metrics["grounded_claims"], 5)
        self.assertFalse([w for w in report.warnings if w.severity == "error"])

    def test_unread_document_is_rejected(self):
        self.state.documents.clear()
        report = self.engine.check(self.state, self.events(valid_fields()))
        self.assertFalse(report.ok)
        self.assertIn("document_not_read", [e.code for e in report.errors])

    def test_quote_not_grounded_is_rejected(self):
        fields = valid_fields(quote_override={
            "target_identity": "HCB Financial Corp. will merge with and into Some Other Bank."
        })
        report = self.engine.check(self.state, self.events(fields))
        self.assertFalse(report.ok)
        self.assertIn("quote_not_grounded", [e.code for e in report.errors])

    def test_quote_grounding_error_suggests_contiguous_excerpt_containing_value(self):
        fields = valid_fields(quote_override={
            "event_dates": "Walgreens-style non-verbatim announcement heading"
        })
        report = self.engine.check(self.state, self.events(fields))
        errors = [e for e in report.errors if e.code == "quote_not_grounded" and e.field == "event_dates"]
        self.assertTrue(errors)
        message = errors[0].message
        self.assertIn("A contiguous excerpt", message)
        self.assertIn("March 18, 2026", message)
        self.assertIn("March 18, 2026", errors[0].suggested_quote)
        self.assertEqual(errors[0].suggested_document_url, DOC_URL)

    def test_missing_required_field_is_rejected(self):
        fields = valid_fields()
        fields.pop("cash_ccy")
        report = self.engine.check(self.state, self.events(fields))
        self.assertFalse(report.ok)
        self.assertIn("missing_required_field", [e.code for e in report.errors])

    def test_invalid_currency_is_rejected(self):
        fields = valid_fields()
        fields["cash_ccy"] = {"status": "PRESENT", "value": "US dollars",
                              "quote": "The all-cash consideration of $17.51 per share will be paid in USD to holders of HCB Financial Corp. common stock.",
                              "document_url": DOC_URL}
        report = self.engine.check(self.state, self.events(fields))
        self.assertFalse(report.ok)
        self.assertIn("invalid_currency", [e.code for e in report.errors])

    def test_not_disclosed_requires_basis(self):
        fields = valid_fields()
        fields["cash_ccy"] = {"status": "NOT_DISCLOSED_AT_ANNOUNCEMENT", "value": None}
        report = self.engine.check(self.state, self.events(fields))
        self.assertFalse(report.ok)
        self.assertIn("not_disclosed_without_basis", [e.code for e in report.errors])

    def test_not_disclosed_with_grounded_excerpt_is_reviewable(self):
        fields = valid_fields()
        fields["cash_ccy"] = {
            "status": "NOT_DISCLOSED_AT_ANNOUNCEMENT", "value": None,
            "basis": "The announcement states only a per-share cash amount and does not state a currency code.",
            "quote": "The all-cash consideration of $17.51 per share will be paid in USD to holders of HCB Financial Corp. common stock.",
            "document_url": DOC_URL,
        }
        report = self.engine.check(self.state, self.events(fields))
        self.assertTrue(report.ok, report.to_dict())

    def test_not_disclosed_with_document_but_no_quote_is_reviewable(self):
        fields = valid_fields()
        fields["cash_ccy"] = {
            "status": "NOT_DISCLOSED_AT_ANNOUNCEMENT", "value": None,
            "basis": "The announcement does not state a currency code.",
            "document_url": DOC_URL,
        }
        report = self.engine.check(self.state, self.events(fields))
        self.assertTrue(report.ok, report.to_dict())
        self.assertIn("not_disclosed_without_excerpt", [w.code for w in report.warnings])

    def test_value_not_in_quote_is_warning_only(self):
        fields = valid_fields()
        fields["target_identity"]["value"] = "Another Target Corp."
        report = self.engine.check(self.state, self.events(fields))
        self.assertTrue(report.ok, report.to_dict())
        self.assertIn("value_not_in_quote", [w.code for w in report.warnings])

    def test_cash_only_receiving_fields_get_a_review_warning(self):
        fields = valid_fields()
        fields["stock_term"] = {"status": "NOT_APPLICABLE", "value": None, "basis": "all cash"}
        fields["receiving_security"] = {
            "status": "PRESENT", "value": "Independent Bank Corporation",
            "quote": "Independent Bank Corporation and HCB Financial Corp. Announce Definitive Merger Agreement March 18, 2026.",
            "document_url": DOC_URL,
        }
        report = self.engine.check(self.state, self.events(fields))
        self.assertTrue(report.ok, report.to_dict())
        self.assertIn("receiving_fields_on_cash_only_deal", [w.code for w in report.warnings])

    def test_regular_dividend_contract_accepts_issuer_identity_and_derived_ex_date(self):
        dividend_doc = DocumentRecord(
            url="https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm",
            text=(
                "Apple Inc. today announced that its Board of Directors has declared a cash dividend of "
                "$0.27 per share of the Company's common stock. The dividend is payable on November 16, "
                "2026 to shareholders of record as of November 12, 2026."
            ),
            title="8-K Apple dividend", form="8-K", filed="2026-11-02",
            source_type="REGULATOR", sha256="b" * 64,
        )
        state = ResearchState(input={"ticker": "AAPL", "announcement_date": "2026-11-02"})
        state.documents[dividend_doc.url] = dividend_doc
        engine = GuardrailEngine(allowed_urls={dividend_doc.url})
        fields = {
            "amount_per_share": {
                "status": "PRESENT", "value": "0.27",
                "quote": "declared a cash dividend of $0.27 per share of the Company's common stock",
                "document_url": dividend_doc.url,
            },
            "currency": {
                "status": "DERIVED", "value": "USD", "basis": "USD implied by the dollar amount",
                "quote": "declared a cash dividend of $0.27 per share of the Company's common stock",
                "document_url": dividend_doc.url,
            },
            "ex_date": {
                "status": "DERIVED", "value": "2026-11-12",
                "basis": "US T+1 settlement rule: ex-date equals record date",
                "quote": "shareholders of record as of November 12, 2026",
                "document_url": dividend_doc.url,
            },
            "record_date": {
                "status": "PRESENT", "value": "2026-11-12",
                "quote": "shareholders of record as of November 12, 2026",
                "document_url": dividend_doc.url,
            },
            "issuer_identity": {
                "status": "PRESENT",
                "value": {"ticker": "AAPL", "name": "Apple Inc.", "cik": "0000320193"},
                "quote": "Apple Inc. today announced that its Board of Directors has declared a cash dividend",
                "document_url": dividend_doc.url,
            },
        }
        events = parse_event_proposals([{
            "action_type": "REGULAR_CASH_DIVIDEND", "fields": fields,
        }])
        report = engine.check(state, events)
        self.assertTrue(report.ok, report.to_dict())
        self.assertEqual(report.metrics["required_fields"], 4)
        self.assertEqual(report.metrics["resolved_fields"], 4)

    def test_us_t_plus_1_rejects_old_t_plus_2_derived_ex_date(self):
        dividend_doc = DocumentRecord(
            url="https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm",
            text=(
                "Apple Inc. today announced that its Board of Directors has declared a cash dividend of "
                "$0.27 per share of the Company's common stock. The dividend is payable on November 16, "
                "2026 to shareholders of record as of November 12, 2026."
            ),
            title="8-K Apple dividend", form="8-K", filed="2026-11-02",
            source_type="REGULATOR", sha256="b" * 64,
        )
        state = ResearchState(input={"ticker": "AAPL", "announcement_date": "2026-11-02"})
        state.documents[dividend_doc.url] = dividend_doc
        engine = GuardrailEngine(allowed_urls={dividend_doc.url})
        fields = {
            "amount_per_share": {
                "status": "PRESENT", "value": "0.27",
                "quote": "declared a cash dividend of $0.27 per share of the Company's common stock",
                "document_url": dividend_doc.url,
            },
            "currency": {
                "status": "DERIVED", "value": "USD", "basis": "USD implied by the dollar amount",
                "quote": "declared a cash dividend of $0.27 per share of the Company's common stock",
                "document_url": dividend_doc.url,
            },
            "record_date": {
                "status": "PRESENT", "value": "2026-11-12",
                "quote": "shareholders of record as of November 12, 2026",
                "document_url": dividend_doc.url,
            },
            "ex_date": {
                "status": "DERIVED", "value": "2026-11-10", "basis": "old T+2 convention",
                "quote": "shareholders of record as of November 12, 2026",
                "document_url": dividend_doc.url,
            },
            "issuer_identity": {
                "status": "PRESENT",
                "value": {"ticker": "AAPL", "name": "Apple Inc.", "cik": "0000320193"},
                "quote": "Apple Inc. today announced that its Board of Directors has declared a cash dividend",
                "document_url": dividend_doc.url,
            },
        }
        events = parse_event_proposals([{
            "action_type": "REGULAR_CASH_DIVIDEND", "fields": fields,
        }])
        report = engine.check(state, events)
        self.assertFalse(report.ok)
        self.assertIn("t_plus_1_derivation_mismatch", [e.code for e in report.errors])
        mismatch = [e for e in report.errors if e.code == "t_plus_1_derivation_mismatch"][0]
        self.assertIn("Set ex_date to '2026-11-12'", mismatch.message)

    def test_us_t_plus_1_derived_ex_date_requires_record_date_claim(self):
        dividend_doc = DocumentRecord(
            url="https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm",
            text=(
                "Apple Inc. today announced that its Board of Directors has declared a cash dividend of "
                "$0.27 per share of the Company's common stock. The dividend is payable on November 16, "
                "2026 to shareholders of record as of November 12, 2026."
            ),
            title="8-K Apple dividend", form="8-K", filed="2026-11-02",
            source_type="REGULATOR", sha256="b" * 64,
        )
        state = ResearchState(input={"ticker": "AAPL", "announcement_date": "2026-11-02"})
        state.documents[dividend_doc.url] = dividend_doc
        engine = GuardrailEngine(allowed_urls={dividend_doc.url})
        fields = {
            "amount_per_share": {
                "status": "PRESENT", "value": "0.27",
                "quote": "declared a cash dividend of $0.27 per share of the Company's common stock",
                "document_url": dividend_doc.url,
            },
            "currency": {
                "status": "DERIVED", "value": "USD", "basis": "USD implied by the dollar amount",
                "quote": "declared a cash dividend of $0.27 per share of the Company's common stock",
                "document_url": dividend_doc.url,
            },
            "ex_date": {
                "status": "DERIVED", "value": "2026-11-12", "basis": "US T+1",
                "quote": "shareholders of record as of November 12, 2026",
                "document_url": dividend_doc.url,
            },
            "issuer_identity": {
                "status": "PRESENT",
                "value": {"ticker": "AAPL", "name": "Apple Inc.", "cik": "0000320193"},
                "quote": "Apple Inc. today announced that its Board of Directors has declared a cash dividend",
                "document_url": dividend_doc.url,
            },
        }
        events = parse_event_proposals([{
            "action_type": "REGULAR_CASH_DIVIDEND", "fields": fields,
        }])
        report = engine.check(state, events)
        self.assertFalse(report.ok)
        self.assertIn("t_plus_1_record_date_required", [e.code for e in report.errors])

    def test_disallowed_citation_is_rejected(self):
        engine = GuardrailEngine(allowed_urls={"https://www.sec.gov/other.htm"})
        report = engine.check(self.state, self.events(valid_fields()))
        self.assertFalse(report.ok)
        self.assertIn("document_not_allowed", [e.code for e in report.errors])

    def test_quote_suggestion_uses_other_read_document_when_cited_doc_lacks_value(self):
        other_url = "https://www.sec.gov/Archives/edgar/data/39311/000003931126000020/other.htm"
        other = DocumentRecord(
            url=other_url,
            text="The parties expect the transaction to close on March 19, 2026.",
            title="other", form="8-K", filed="2026-03-19", source_type="REGULATOR",
            sha256="c" * 64,
        )
        state = ResearchState(input={"ticker": TICKER, "announcement_date": DATE})
        state.documents[DOC_URL] = make_document()
        state.documents[other_url] = other
        engine = GuardrailEngine(allowed_urls={DOC_URL, other_url})
        fields = valid_fields(quote_override={
            "event_dates": "This quote is not in the cited document."})
        fields["event_dates"]["value"] = {"announcement_date": "2026-03-19"}
        report = engine.check(state, self.events(fields))
        error = [e for e in report.errors
                 if e.code == "quote_not_grounded" and e.field == "event_dates"][0]
        self.assertIn("another document you read", error.message)
        self.assertIn(other_url, error.message)
        self.assertIn("March 19, 2026", error.message)
        self.assertEqual(error.suggested_document_url, other_url)
        self.assertIn("March 19, 2026", error.suggested_quote)

    def test_date_quote_error_hints_derivation_when_value_not_locatable(self):
        url = ("https://www.sec.gov/Archives/edgar/data/1556263/000119312525042498/"
               "d926755dex991.htm")
        doc = DocumentRecord(
            url=url,
            text=("The Company intends to file a Form 25 on or about March 10, 2025 and expects "
                  "the delisting to become effective 10 days after the filing."),
            title="press release", form="8-K", filed="2025-02-28",
            source_type="REGULATOR", sha256="d" * 64,
        )
        state = ResearchState(input={"ticker": "SYRS", "announcement_date": "2025-02-28"})
        state.documents[url] = doc
        engine = GuardrailEngine(allowed_urls={url})
        events = parse_event_proposals([{
            "action_type": "DELISTING",
            "fields": {
                "delisting_effective_date": {
                    "status": "PRESENT", "value": "2025-03-20",
                    "quote": "The delisting will become effective on March 20, 2025.",
                    "document_url": url,
                },
            },
        }])
        report = engine.check(state, events)
        error = [e for e in report.errors
                 if e.code == "quote_not_grounded" and e.field == "delisting_effective_date"][0]
        self.assertIn("derived from disclosed facts", error.message)
        self.assertIn("do not synthesize a quote", error.message)

    def test_event_dates_error_hints_task_anchor_is_not_the_announcement_date(self):
        state = ResearchState(input={"ticker": "AFBI", "announcement_date": "2026-03-31"})
        state.documents[DOC_URL] = make_document()
        engine = GuardrailEngine(allowed_urls={DOC_URL})
        fields = valid_fields(quote_override={
            "event_dates": "today jointly announced the signing of a definitive merger agreement ..."})
        fields["event_dates"]["value"] = {"announcement_date": "2026-03-31"}
        report = engine.check(state, self.events(fields))
        error = [e for e in report.errors
                 if e.code == "quote_not_grounded" and e.field == "event_dates"][0]
        self.assertIn("retrieval anchor", error.message)
        self.assertIn("disclosed date", error.message)

    def test_quote_suggestion_starts_at_sentence_boundary(self):
        text = (
            "Adjusted diluted EPS in the first fiscal year post-close and accretive in the "
            "second fiscal year and beyond 1\nRochester, N.Y. (January 7, 2025) – Paychex, Inc. "
            "(Nasdaq: PAYX) announced a definitive agreement. Paychex will host a call."
        )
        suggestion = _suggest_quote(text, "event_dates", {"announcement_date": "2025-01-07"})
        self.assertTrue(suggestion.startswith("Rochester, N.Y. (January 7, 2025)"))
        self.assertNotIn("first fiscal year", suggestion)

    def test_currency_quote_error_hints_bare_dollar_derivation(self):
        url = ("https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/"
               "a8-kex991q4202609262026.htm")
        doc = DocumentRecord(
            url=url,
            text=("Apple Inc. today announced a cash dividend of $0.27 per share of the "
                  "Company's common stock. The dividend is payable on November 16, 2026 to "
                  "shareholders of record as of November 12, 2026."),
            title="8-K Apple dividend", form="8-K", filed="2026-11-02",
            source_type="REGULATOR", sha256="e" * 64,
        )
        state = ResearchState(input={"ticker": "AAPL", "announcement_date": "2026-11-02"})
        state.documents[url] = doc
        engine = GuardrailEngine(allowed_urls={url})
        fields = {
            "amount_per_share": {
                "status": "PRESENT", "value": "0.27",
                "quote": "declared a cash dividend of $0.27 per share of the Company's common stock",
                "document_url": url,
            },
            "currency": {
                "status": "DERIVED", "value": "USD",
                "basis": "USD implied by the dollar symbol",
                "quote": "The dividend is paid in United States dollars.",
                "document_url": url,
            },
            "ex_date": {
                "status": "DERIVED", "value": "2026-11-12",
                "basis": "US T+1 settlement rule: ex-date equals record date",
                "quote": "shareholders of record as of November 12, 2026",
                "document_url": url,
            },
            "record_date": {
                "status": "PRESENT", "value": "2026-11-12",
                "quote": "shareholders of record as of November 12, 2026",
                "document_url": url,
            },
            "issuer_identity": {
                "status": "PRESENT",
                "value": {"ticker": "AAPL", "name": "Apple Inc.", "cik": "0000320193"},
                "quote": "Apple Inc. today announced a cash dividend",
                "document_url": url,
            },
        }
        report = engine.check(state, parse_event_proposals([{
            "action_type": "REGULAR_CASH_DIVIDEND", "fields": fields,
        }]))
        error = [e for e in report.errors
                 if e.code == "quote_not_grounded" and e.field == "currency"][0]
        self.assertIn("bare '$'", error.message)
        self.assertIn("DERIVED", error.message)


class ToolTests(unittest.TestCase):
    def test_replay_tools_are_agent_callable_and_metadata_is_not_evidence(self):
        corpus = make_corpus()
        registry = make_registry(corpus)
        state = ResearchState(input={"ticker": TICKER, "announcement_date": DATE})
        search = registry.execute("search_documents", {"query": "merger cash consideration"}, state)
        self.assertTrue(search.ok)
        self.assertEqual(search.data["matches"][0]["url"], DOC_URL)
        listing = registry.execute("list_documents", {"form": "8-K"}, state)
        self.assertTrue(listing.ok)
        self.assertEqual(listing.data["count"], 1)
        read = registry.execute("read_document", {"url": DOC_URL, "offset": 0, "max_chars": 500}, state)
        self.assertTrue(read.ok)
        self.assertIn("Independent Bank Corporation", read.data["text"])
        self.assertEqual(read.documents[0].url, DOC_URL)
        self.assertIsNotNone(read.data["next_offset"])
        denied = registry.execute("read_document", {"url": "https://example.com/not-allowed"}, state)
        self.assertFalse(denied.ok)

    def test_contract_and_argument_validation(self):
        state = ResearchState(input={"ticker": TICKER, "announcement_date": DATE})
        registry = make_registry(make_corpus())
        contract = registry.execute("get_action_contract", {"action_type": "MERGER_AND_ACQUISITION"}, state)
        self.assertTrue(contract.ok)
        self.assertIn("target_identity", contract.data["required_fields"])
        self.assertIn("conditional_notes", contract.data)
        bad = registry.execute("search_documents", {"query": "x"}, state)
        self.assertFalse(bad.ok)
        self.assertIn("too short", bad.error)

    def test_contract_notes_cover_demerger_and_trading_suspension_semantics(self):
        state = ResearchState(input={"ticker": TICKER, "announcement_date": DATE})
        registry = make_registry(make_corpus())
        demerger = registry.execute("get_action_contract", {"action_type": "DEMERGER_OR_SPIN_OFF"}, state)
        self.assertTrue(demerger.ok)
        notes = " ".join(demerger.data["conditional_notes"])
        self.assertIn("NOT_DISCLOSED_AT_ANNOUNCEMENT", notes)
        self.assertIn("one-for-one", notes)
        self.assertIn("announcement date", notes)
        suspension = registry.execute("get_action_contract", {"action_type": "TRADING_SUSPENSION"}, state)
        self.assertTrue(suspension.ok)
        notes = " ".join(suspension.data["conditional_notes"])
        self.assertIn("scheduled suspension end date", notes)
        self.assertIn("NOT_DISCLOSED_AT_ANNOUNCEMENT", notes)
        self.assertIn("halt_start_at", notes)
        merger = registry.execute("get_action_contract", {"action_type": "MERGER_AND_ACQUISITION"}, state)
        notes = " ".join(merger.data["conditional_notes"])
        self.assertIn("Merger Sub", notes)
        self.assertIn("all-cash merger", notes)
        self.assertIn("announcement_date", notes)
        self.assertIn("task anchor", notes)
        delisting = registry.execute("get_action_contract", {"action_type": "DELISTING"}, state)
        notes = " ".join(delisting.data["conditional_notes"])
        self.assertIn("Form 25", notes)
        self.assertIn("expected to become effective", notes)
        dividend = registry.execute(
            "get_action_contract", {"action_type": "STOCK_OR_BONUS_DIVIDEND"}, state)
        notes = " ".join(dividend.data["conditional_notes"])
        self.assertIn("distribution_date", notes)
        self.assertIn("duplicate_field_alias", notes)


class CorpusTests(unittest.TestCase):
    def test_supplemental_cache_supplies_documents_missing_from_primary_cache(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            url = "https://www.sec.gov/files/litigation/suspensions/2026/34-999999.pdf"
            supplement = root / "supplemental"
            body = (
                b"<html><body>ORDER OF SUSPENSION: trading in the securities of TEST is "
                b"suspended for the period from 8:00 PM ET on December 14, 2026, through "
                b"7:59 PM ET on December 28, 2026.</body></html>"
            )
            key = hashlib.sha256(url.encode()).hexdigest()
            sub = supplement / key[:2]
            sub.mkdir(parents=True)
            (sub / f"{key}.body").write_bytes(body)
            (sub / f"{key}.json").write_text(json.dumps({
                "url": url, "fetched_at": "2026-12-30T00:00:00+00:00",
                "http_status": 200, "content_type": "text/html; charset=utf-8",
                "sha256": hashlib.sha256(body).hexdigest(),
                "bytes": len(body), "content_encoding": "",
            }), encoding="utf-8")
            case_dir = root / "case"
            (case_dir / "tasks").mkdir(parents=True)
            (case_dir / "tasks" / "ca-0000.json").write_text(json.dumps({
                "input": {"ticker": "TEST", "announcement_date": "2026-12-14"},
                "company_name": "Test Holdings Limited",
                "documents": [{"url": url, "form": "SEC 12(k) order", "filed": "2026-12-14"}],
            }), encoding="utf-8")
            primary = root / "primary"
            primary.mkdir()
            corpus = ReplayCorpus.from_case_artifacts(
                case_dir, primary, extra_cache_dirs=[supplement])
            self.assertEqual(len(corpus), 1)
            self.assertEqual(corpus.load_report.supplemental, [url])
            self.assertEqual(corpus.load_report.extra_cache_dirs, [str(supplement)])
            self.assertIn("8:00 PM ET on December 14, 2026", corpus.get(url).text)


class RuntimeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.out = Path(self.tmp.name) / "run"
        self.corpus = make_corpus()
        self.registry = make_registry(self.corpus)
        self.guardrails = GuardrailEngine(allowed_urls=set(self.corpus.urls()))
        self.task = {"ticker": TICKER, "announcement_date": DATE}

    def runtime(self, llm, budgets=None, **kwargs):
        return AgentRuntime(
            task=self.task, llm=llm, tools=self.registry, guardrails=self.guardrails,
            out_dir=self.out, budgets=budgets or Budget(
                max_steps=8, max_model_calls=8, max_tool_calls=6,
                max_total_input_tokens=500_000, max_total_output_tokens=100_000,
                max_seconds=300.0),
            source_policy={"mode": "replay", "documents": [DOC_URL]},
            run_id="test-run", **kwargs)

    def test_agent_controls_tools_and_guardrail_feedback_triggers_replan(self):
        llm = ScriptedLLM([
            valid_finish(),  # fails: the cited document has not been read yet
            {"action": "call_tool", "tool": "read_document",
             "arguments": {"url": DOC_URL, "max_chars": 12000},
             "reason": "The guardrail says the cited document was not read; read it now."},
            valid_finish(),
        ])
        report = self.runtime(llm).run()
        self.assertEqual(report["status"], "REVIEW_REQUIRED")
        self.assertTrue(report["requires_human_review"])
        self.assertEqual(report["stop_reason"], "guardrail_passed")
        self.assertTrue(report["guardrail"]["ok"])
        self.assertEqual(len(report["events"]), 1)
        self.assertEqual(report["research"]["tools_used"], ["read_document"])
        self.assertEqual(report["research"]["guardrail_attempts"], 2)
        self.assertEqual(report["research"]["tool_calls"], 1)
        # The first prompt contains the tool catalog; the second contains guardrail feedback.
        self.assertIn("read_document", llm.prompts[0]["system"])
        self.assertIn("list_documents", llm.prompts[0]["system"])
        self.assertIn("GUARDRAIL FEEDBACK", llm.prompts[1]["user"])
        self.assertIn("document_not_read", llm.prompts[1]["user"])
        self.assertIn("LAST FINISH PROPOSAL", llm.prompts[1]["user"])
        # Artifacts and provenance.
        self.assertTrue((self.out / "report.json").is_file())
        self.assertTrue((self.out / "trajectory.jsonl").is_file())
        self.assertTrue((self.out / "documents.json").is_file())
        envelope = json.loads((self.out / "envelope.json").read_text())
        self.assertEqual(envelope["model_id"], "fixture-lead-model")
        self.assertEqual(envelope["prompt_version"], "ca-agent-prompt-v15")
        self.assertIn("read_document", envelope["tool_versions"])
        self.assertIn("config_hash", envelope)
        docs = json.loads((self.out / "documents.json").read_text())
        self.assertEqual(docs[0]["url"], DOC_URL)
        self.assertIn("Independent Bank Corporation", docs[0]["text"])
        trajectory = [json.loads(line) for line in (self.out / "trajectory.jsonl").read_text().splitlines()]
        self.assertTrue(any(row["event"] == "finish_attempt" and row["attempt"]["ok"] is False
                            for row in trajectory))
        self.assertTrue(any(row["event"] == "finish_attempt" and row["attempt"]["ok"] is True
                            for row in trajectory))

    def test_agent_can_choose_search_first_without_rule_menu(self):
        llm = ScriptedLLM([
            {"action": "call_tool", "tool": "search_documents",
             "arguments": {"query": "HCB Financial merger cash consideration"},
             "reason": "Find the merger announcement."},
            {"action": "call_tool", "tool": "read_document",
             "arguments": {"url": DOC_URL},
             "reason": "Read the announcement found by search."},
            valid_finish(),
        ])
        report = self.runtime(llm).run()
        self.assertEqual(report["status"], "REVIEW_REQUIRED")
        self.assertEqual(report["research"]["tools_used"], ["search_documents", "read_document"])
        self.assertEqual(report["research"]["tool_calls"], 2)
        self.assertEqual(report["research"]["finish_attempts"], 1)

    def test_tool_budget_stops_without_publishing(self):
        llm = ScriptedLLM([
            {"action": "call_tool", "tool": "search_documents",
             "arguments": {"query": "merger"}, "reason": "search"},
            {"action": "call_tool", "tool": "search_documents",
             "arguments": {"query": "merger cash"}, "reason": "search again"},
            {"action": "call_tool", "tool": "search_documents",
             "arguments": {"query": "merger cash again"}, "reason": "search a third time"},
        ])
        budgets = Budget(max_steps=5, max_model_calls=5, max_tool_calls=1,
                         max_total_input_tokens=500_000, max_total_output_tokens=100_000,
                         max_seconds=300.0)
        report = self.runtime(llm, budgets=budgets).run()
        self.assertEqual(report["status"], "ESCALATED")
        self.assertEqual(report["stop_reason"], "tool_call_budget")
        self.assertEqual(report["events"], [])
        self.assertEqual(report["proposed_events"], [])

    def test_tool_budget_denial_allows_finish_from_read_evidence(self):
        llm = ScriptedLLM([
            {"action": "call_tool", "tool": "read_document",
             "arguments": {"url": DOC_URL}, "reason": "read the announcement"},
            {"action": "call_tool", "tool": "search_documents",
             "arguments": {"query": "merger cash"}, "reason": "try one more search"},
            valid_finish(),
        ])
        budgets = Budget(max_steps=5, max_model_calls=5, max_tool_calls=1,
                         max_total_input_tokens=500_000, max_total_output_tokens=100_000,
                         max_seconds=300.0)
        report = self.runtime(llm, budgets=budgets).run()
        self.assertEqual(report["status"], "REVIEW_REQUIRED")
        self.assertEqual(report["stop_reason"], "guardrail_passed")
        self.assertEqual(report["research"]["tool_calls"], 1)
        self.assertEqual(len(report["events"]), 1)
        self.assertTrue(any("tool call budget is exhausted" in p["user"]
                            for p in llm.prompts))

    def test_combined_token_budget_stops_with_total_token_budget(self):
        llm = ScriptedLLM([
            {"action": "call_tool", "tool": "search_documents",
             "arguments": {"query": "merger"}, "reason": "search"},
            {"action": "call_tool", "tool": "search_documents",
             "arguments": {"query": "merger cash"}, "reason": "search again"},
        ])
        budgets = Budget(max_steps=5, max_model_calls=5, max_tool_calls=3,
                         max_total_input_tokens=500_000, max_total_output_tokens=100_000,
                         max_total_tokens=250, max_seconds=300.0)
        report = self.runtime(llm, budgets=budgets).run()
        self.assertEqual(report["status"], "ESCALATED")
        self.assertEqual(report["stop_reason"], "total_token_budget")
        self.assertEqual(report["events"], [])
        self.assertEqual(report["proposed_events"], [])
        self.assertIn('"total_tokens"', llm.prompts[1]["user"])

    def test_invalid_output_does_not_fall_back_to_rules(self):
        llm = ScriptedLLM(["not json at all", "still not json", "never reached"])
        budgets = Budget(max_steps=5, max_model_calls=5, max_tool_calls=3,
                         max_total_input_tokens=500_000, max_total_output_tokens=100_000,
                         max_seconds=300.0)
        report = self.runtime(llm, budgets=budgets, max_invalid_outputs=1).run()
        self.assertEqual(report["status"], "ESCALATED")
        self.assertEqual(report["stop_reason"], "invalid_model_output")
        self.assertEqual(report["events"], [])
        self.assertGreaterEqual(report["research"]["invalid_outputs"], 2)

    def test_model_error_does_not_bypass_guardrails(self):
        llm = ScriptedLLM([ModelResponse(error="provider down", model_id="fixture-lead-model")])
        report = self.runtime(llm, max_model_errors=1).run()
        self.assertEqual(report["status"], "ESCALATED")
        self.assertEqual(report["stop_reason"], "model_error")
        self.assertEqual(report["events"], [])

    def test_guardrail_failure_exhausted_budget_is_not_presented_as_complete(self):
        llm = ScriptedLLM([
            valid_finish(quote_override={"target_identity": "not in the document at all"}),
        ])
        budgets = Budget(max_steps=2, max_model_calls=1, max_tool_calls=3,
                         max_total_input_tokens=500_000, max_total_output_tokens=100_000,
                         max_seconds=300.0)
        report = self.runtime(llm, budgets=budgets).run()
        self.assertEqual(report["status"], "ESCALATED")
        self.assertEqual(report["events"], [])
        self.assertEqual(len(report["proposed_events"]), 1)
        self.assertFalse(report["guardrail"]["ok"])

    def test_escalate_action_is_respected(self):
        llm = ScriptedLLM([
            {"action": "escalate", "reason": "The corpus has no announcement for this ticker/date.",
             "questions": ["Should another source be allowed?"]},
        ])
        report = self.runtime(llm).run()
        self.assertEqual(report["status"], "ESCALATED")
        self.assertEqual(report["stop_reason"], "agent_escalated")
        self.assertTrue(report["requires_human_review"])


class ProtocolTests(unittest.TestCase):
    def test_parse_decision_accepts_fenced_json_and_aliases(self):
        decision = parse_decision(
            "```json\n" + json.dumps({"action": "tool_call", "tool": "search_documents",
                                      "arguments": {"query": "merger"}}) + "\n```")
        self.assertEqual(decision["action"], "call_tool")
        self.assertEqual(decision["tool"], "search_documents")

    def test_parse_decision_accepts_tool_name_in_action_slot(self):
        decision = parse_decision(
            json.dumps({"action": "read_document", "arguments": {"url": DOC_URL}}),
            tool_names={"read_document", "search_documents"})
        self.assertEqual(decision["action"], "call_tool")
        self.assertEqual(decision["tool"], "read_document")

    def test_parse_decision_ignores_trailing_block_after_complete_object(self):
        raw = (json.dumps({"action": "escalate", "reason": "need help"})
               + ',"plan": [],"hypotheses": []}')
        decision = parse_decision(raw)
        self.assertEqual(decision["action"], "escalate")

    def test_parse_decision_rejects_unknown_action(self):
        with self.assertRaises(Exception):
            parse_decision(json.dumps({"action": "invent_field", "events": []}))

    def test_system_prompt_exposes_tools_not_a_rule_menu(self):
        prompt = build_system_prompt(make_registry(make_corpus()))
        self.assertIn("You own the entire investigation", prompt)
        self.assertIn("read_document", prompt)
        self.assertIn("get_action_contract", prompt)
        self.assertIn("not a pre-built research menu", prompt)
        self.assertIn("Before your first finish proposal", prompt)
        self.assertIn("bare '$'", prompt)

    def test_context_dedupes_repeated_reads_and_reports_read_ranges(self):
        state = ResearchState(input={"ticker": TICKER, "announcement_date": DATE})
        state.documents[DOC_URL] = make_document()
        state.tool_history.append({
            "step": 1, "tool": "read_document", "arguments": {"url": DOC_URL, "offset": 0, "max_chars": 500},
            "ok": True, "summary": "read", "error": "", "duration_s": 0.0, "documents": [],
        })
        state.observations.extend([
            {"kind": "tool_result", "step": 1, "tool": "read_document",
             "arguments": {"url": DOC_URL, "offset": 0, "max_chars": 500},
             "ok": True, "summary": "first", "error": "", "data": {"text": "first"}},
            {"kind": "tool_result", "step": 2, "tool": "read_document",
             "arguments": {"url": DOC_URL, "offset": 0, "max_chars": 500},
             "ok": True, "summary": "second", "error": "", "data": {"text": "second"}},
        ])
        formatted = _format_observations(state, 16000)
        self.assertEqual(formatted.count("--- observation ---"), 1)
        self.assertIn("duplicate/older observation", formatted)
        index = _document_index(state)
        self.assertIn("read_ranges=0-500", index)

    def test_context_pins_contract_and_list_observations_under_budget(self):
        state = ResearchState(input={"ticker": TICKER, "announcement_date": DATE})
        state.observations = [
            {"kind": "tool_result", "step": 1, "tool": "list_documents",
             "arguments": {}, "ok": True, "summary": "listed", "error": "",
             "data": {"documents": [{"url": DOC_URL}]}},
            {"kind": "tool_result", "step": 2, "tool": "get_action_contract",
             "arguments": {"action_type": "MERGER_AND_ACQUISITION"}, "ok": True,
             "summary": "contract", "error": "",
             "data": {"required_fields": ["target_identity", "cash_term"]}},
            {"kind": "tool_result", "step": 3, "tool": "read_document",
             "arguments": {"url": "https://www.sec.gov/a.htm", "offset": 0},
             "ok": True, "summary": "read", "error": "",
             "data": {"text": "x" * 5000}},
            {"kind": "tool_result", "step": 4, "tool": "read_document",
             "arguments": {"url": "https://www.sec.gov/b.htm", "offset": 0},
             "ok": True, "summary": "read2", "error": "",
             "data": {"text": "y" * 5000}},
        ]
        formatted = _format_observations(state, 1200)
        self.assertIn("get_action_contract", formatted)
        self.assertIn("target_identity", formatted)
        self.assertIn("list_documents", formatted)
        self.assertIn("Older or lower-priority", formatted)


if __name__ == "__main__":
    unittest.main()
