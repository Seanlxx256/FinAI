"""Unit tests for the deterministic core. No network access.

Run:  python3 -m unittest discover -s tests -v
"""

import sys
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from d2d.contract import (af_dividend, af_delta, check_date_roles, derive_ex_date)
from d2d.extract import extract_dividend_fields, classify_event
from d2d.textutil import html_to_text, html_inline_text, parse_date
from d2d.sources.vendor import parse_dividend_table

APPLE_TEXT = (
    "Apple Inc. today announced financial results for its fiscal 2026 fourth quarter. "
    "Apple's board of directors has declared a cash dividend of $0.27 per share of the "
    "Company's common stock. The dividend is payable on November 16, 2026, to shareholders "
    "of record as of the close of business on November 12, 2026."
)


class TestExtraction(unittest.TestCase):
    def test_apple_declaration(self):
        got = {e.field_name: e.value for e in extract_dividend_fields(APPLE_TEXT)}
        self.assertEqual(got["distribution_amount"], Decimal("0.27"))
        self.assertEqual(got["pay_date"], date(2026, 11, 16))
        self.assertEqual(got["record_date"], date(2026, 11, 12))
        self.assertEqual(got["currency"], "USD")

    def test_ex_date_is_not_quoted(self):
        got = {e.field_name for e in extract_dividend_fields(APPLE_TEXT)}
        self.assertNotIn("ex_date", got, "issuer release does not state the ex-date")

    def test_evidence_span_is_verbatim(self):
        for e in extract_dividend_fields(APPLE_TEXT):
            self.assertIn(e.raw_value, e.quote)
            lo, hi = e.span
            self.assertTrue(APPLE_TEXT[lo:hi])

    def test_precision_preserved(self):
        txt = ("The board declared a quarterly cash dividend of $1.0885 per share, "
               "payable on November 16, 2026 to shareholders of record on October 23, 2026.")
        got = {e.field_name: e.value for e in extract_dividend_fields(txt)}
        self.assertEqual(got["distribution_amount"], Decimal("1.0885"))

    def test_explicit_usd_is_quotation(self):
        txt = "declared a cash dividend of US$0.50 per share payable on May 1, 2026"
        evs = [e for e in extract_dividend_fields(txt) if e.field_name == "currency"]
        self.assertTrue(evs)
        self.assertEqual(evs[0].extractor, "currency_explicit_v1")

    def test_bare_dollar_is_derivation(self):
        evs = [e for e in extract_dividend_fields(APPLE_TEXT) if e.field_name == "currency"]
        self.assertEqual(evs[0].extractor, "currency_symbol_derived_v1")

    def test_special_dividend_flag(self):
        kind, flags = classify_event("declared a special cash dividend of $2.00 per share")
        self.assertEqual(kind, "CASH_DISTRIBUTION")
        self.assertIn("SPECIAL_DIVIDEND", flags)

    def test_no_dividend_text(self):
        self.assertEqual(extract_dividend_fields("Apple reports quarterly revenue."), [])


class TestDates(unittest.TestCase):
    def test_formats(self):
        for s in ("November 16, 2026", "Nov. 16, 2026", "Nov 16 2026",
                  "16 November 2026", "2026-11-16"):
            self.assertEqual(parse_date(s), date(2026, 11, 16), s)

    def test_t_plus_1_derivation(self):
        d, rule = derive_ex_date(date(2026, 11, 12))
        self.assertEqual(d, date(2026, 11, 12))
        self.assertIn("T+1", rule)

    def test_pre_t1_derivation(self):
        d, _ = derive_ex_date(date(2024, 5, 24))  # Friday
        self.assertEqual(d, date(2024, 5, 23))

    def test_role_swapped_detected(self):
        problems = check_date_roles(date(2026, 11, 16), date(2026, 11, 12), date(2026, 11, 20))
        self.assertTrue(any("swapped" in p for p in problems))

    def test_pay_before_record_detected(self):
        problems = check_date_roles(date(2026, 11, 12), date(2026, 11, 12), date(2026, 11, 1))
        self.assertTrue(problems)


class TestCashDividendAdjustment(unittest.TestCase):
    def test_5a_matches_document_example(self):
        af = af_dividend(Decimal("100"), Decimal("2"), Decimal("0"))
        self.assertAlmostEqual(float(af), 100 / 98, places=9)

    def test_tenfold_amount_error(self):
        d = af_delta(Decimal("100"), Decimal("5.0"), Decimal("0.50"))
        # relative error = (P - D_true)/(P - D_claim) - 1 = 99.5/95 - 1
        self.assertAlmostEqual(float(d["relative_holdings_error"]), 99.5 / 95 - 1, places=9)

    def test_tax_reduces_factor(self):
        gross = af_dividend(Decimal("100"), Decimal("2"), Decimal("0"))
        net = af_dividend(Decimal("100"), Decimal("2"), Decimal("0.30"))
        self.assertLess(net, gross)


class TestTextHelpers(unittest.TestCase):
    def test_inline_span_not_split(self):
        raw = '<th><!---->Ex-Div<span class="x">idend</span> Date<!----></th>'
        self.assertEqual(html_inline_text(raw), "Ex-Dividend Date")
        self.assertNotEqual(html_to_text(raw), "Ex-Dividend Date")

    def test_vendor_table(self):
        raw = """<table><thead><tr>
        <th><!---->Ex-Div<span>idend</span> Date</th>
        <th><span>Cash</span> Amount</th><th>Record Date</th><th>Pay Date</th>
        </tr></thead><tbody>
        <tr><td>Nov 12, 2026</td><td>$0.270</td><td>Nov 12, 2026</td><td>Nov 16, 2026</td></tr>
        </tbody></table>"""
        rows = parse_dividend_table(raw)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["distribution_amount"], Decimal("0.270"))
        self.assertEqual(rows[0]["currency"], "USD")
        self.assertEqual(rows[0]["pay_date"], date(2026, 11, 16))

    def test_decimal_precision_equality(self):
        self.assertEqual(Decimal("0.270"), Decimal("0.27"))


class TestRegressionsFromRealFilings(unittest.TestCase):
    """Each case below is a gap found in a real held-out issuer document."""

    def test_exhibit_ranking_covers_all_filer_naming_styles(self):
        from d2d.sources.sec import score_document
        # Apple / PepsiCo style: "ex991" and "exhibit991"
        self.assertGreater(score_document("a8-kex991q4202609262026.htm", None), 0)
        self.assertGreater(score_document("q220268-kxexhibit991.htm", None), 0)
        # Home Depot style: underscore + "exhibit991"
        self.assertGreater(score_document("hd_exhibit991x08022026.htm", None), 0)
        # ExxonMobil style: no "ex" prefix at all, trailing exhibit number
        self.assertGreater(score_document("livef8k3q26991.htm", None), 0)

    def test_ca_discovery_can_include_generic_numeric_exhibits(self):
        from d2d.sources.sec import score_document
        self.assertEqual(score_document("ex_646620.htm", "plse20240327_8k.htm"), -100)
        self.assertGreaterEqual(score_document("ex_646620.htm", "plse20240327_8k.htm",
                                               include_generic_exhibits=True), 0)

    def test_sox_certifications_rank_below_press_release(self):
        from d2d.sources.sec import score_document
        cert = score_document("exhibit31109302026.htm", None)
        release = score_document("livef8k3q26991.htm", None)
        self.assertLess(cert, 0)
        self.assertGreater(release, cert)

    def test_record_date_with_security_qualifier(self):
        # XOM 3Q26 release, verbatim.
        from d2d.extract import RECORD_RX
        text = ("Declared a fourth-quarter dividend of $1.07 per share, payable on "
                "December 10, 2026, to shareholders of record of common stock at "
                "the close of business on November 16, 2026")
        m = RECORD_RX.search(text)
        self.assertIsNotNone(m)
        self.assertEqual(m.group("d"), "November 16, 2026")

    def test_record_date_existing_wordings_still_match(self):
        from d2d.extract import RECORD_RX
        for text, want in (
            ("to shareholders of record as of the close of business on November 12, 2026",
             "November 12, 2026"),
            ("to shareowners of record as of the close of business on September 15, 2026",
             "September 15, 2026"),
        ):
            m = RECORD_RX.search(text)
            self.assertIsNotNone(m, text)
            self.assertEqual(m.group("d"), want)

    def test_table_date_raw_value_is_source_token(self):
        # A citation is only checkable if raw_value is the literal source token,
        # not the normalised ISO date.
        from d2d.extract import extract_dividend_table
        from d2d.textutil import html_to_text
        raw = """<table><tr><th>Declaration Date</th><th>Record Date</th>
        <th>Payment Date</th><th>Dividend Per Share</th><th>Amount</th></tr>
        <tr><td>September 15, 2026</td><td>November 19, 2026</td>
        <td>December 10, 2026</td><td>$0.98</td><td>$7,279</td></tr></table>"""
        anchor = {"record_date": date(2026, 11, 19), "pay_date": date(2026, 12, 10)}
        got = extract_dividend_table(raw, html_to_text(raw), anchor)
        self.assertTrue(got)
        by_field = {e.field_name: e for e in got}
        self.assertEqual(by_field["record_date"].raw_value, "November 19, 2026")
        self.assertIn(by_field["record_date"].raw_value, by_field["record_date"].quote)
        self.assertNotEqual(by_field["distribution_amount"].value, Decimal("7279"))


class TestDeadPathSemantics(unittest.TestCase):
    """MAIN's IR page has real content; calling it a dead end was a bug."""

    def test_content_presence_detects_multi_amount_page(self):
        from d2d.extract import has_distribution_content
        main_like = ("Main Street announces regular monthly dividends of $0.27 "
                     "Per Share for each of January, February and March 2027 and a "
                     "supplemental dividend of $0.30 Per Share Payable in December 2026")
        self.assertTrue(has_distribution_content(main_like))

    def test_content_presence_rejects_navigation_only_page(self):
        from d2d.extract import has_distribution_content
        nav_like = "Investor Relations News Events Presentations Contact Us Privacy"
        self.assertFalse(has_distribution_content(nav_like))

    def test_extraction_gap_is_not_a_dead_path(self):
        import tempfile
        from pathlib import Path
        from d2d.playbook import PlaybookStore
        with tempfile.TemporaryDirectory() as td:
            st = PlaybookStore(Path(td))
            st.record_failure("MAIN", extraction_gaps=["https://x/press"],
                              dead_paths=["https://x/nav"], issuer_unproductive=False)
            pb = st.load("MAIN")
            self.assertEqual(pb.dead_paths, ["https://x/nav"])
            self.assertEqual(pb.extraction_gaps, ["https://x/press"])
            self.assertFalse(pb.issuer_unproductive)

    def test_productive_path_clears_previous_dead_marking(self):
        import tempfile
        from pathlib import Path
        from d2d.playbook import PlaybookStore
        with tempfile.TemporaryDirectory() as td:
            st = PlaybookStore(Path(td))
            st.record_failure("X", dead_paths=["https://x/p"])
            st.record_success("X", issuer_name="X", cik=1, ir_home="https://x/",
                              source="ISSUER", attempts=3, url="https://x/p")
            pb = st.load("X")
            self.assertIn("https://x/p", pb.productive_paths)
            self.assertNotIn("https://x/p", pb.dead_paths)

    def test_removed_dead_field_is_gone(self):
        from d2d.playbook import Playbook
        self.assertNotIn("sec_exhibit_hint", Playbook.__dataclass_fields__)


class TestTaskOneTrace(unittest.TestCase):
    def test_validation_checks_are_recorded(self):
        from decimal import Decimal
        from datetime import date
        from d2d.model import Claim, Security, SourceDocument, SourceType
        from d2d.extract import RawExtraction
        from d2d.verify import verify
        doc = SourceDocument(doc_id="d1", url="https://sec/x.htm",
                             source_type=SourceType.REGULATOR, fetched_at="2026-11-29",
                             published_at="2026-11-02", http_status=200, ok=True,
                             text="dividend of $0.27 per share")
        claim = Claim(case_id="C", ticker="AAPL", as_of_date="2026-11-28",
                      fields={"distribution_amount": Decimal("2.70"), "currency": "USD",
                              "ex_date": date(2026, 11, 12),
                              "record_date": date(2026, 11, 12),
                              "pay_date": date(2026, 11, 16)})
        sec = Security(ticker="AAPL", cik="0000320193", name="Apple Inc.", resolved=True)
        exs = [RawExtraction("distribution_amount", Decimal("0.27"), "$0.27",
                             "dividend of $0.27 per share", (0, 27), "amount_per_share_v1"),
               RawExtraction("record_date", date(2026, 11, 12), "November 12, 2026",
                             "record", (0, 6), "record_holders_v1"),
               RawExtraction("pay_date", date(2026, 11, 16), "November 16, 2026",
                             "payable", (0, 7), "pay_payable_v1")]
        out = verify(claim, sec, [doc], [(doc, exs)])
        ids = {c["check_id"] for c in out["diagnostics"]["checks"]}
        for want in ("security_identity", "as_of_cutoff", "event_identity",
                     "date_role_semantics", "event_type_finality",
                     "field_evidence_match", "schema_required_fields"):
            self.assertIn(want, ids)
        imp = out["diagnostics"]["downstream_impact_at_price_100"]
        self.assertIsNotNone(imp)
        self.assertGreater(float(imp["relative_holdings_error_pct"]), 0)


class TestLabelProvenance(unittest.TestCase):
    """A machine attestation must never inflate the manual-review metric."""

    def _r(self, label, status="VERIFIED", expected="VERIFIED"):
        return {"ground_truth": {"label_source": label, "expected_status": expected},
                "status": status, "fields": [], "evidence": [], "attempts": [],
                "elapsed_ms": 1, "documents": []}

    def test_machine_attestation_excluded_from_manual_metric(self):
        from d2d.evaluate import metrics
        rows = [self._r("constructed"), self._r("machine_attestation", status="BLOCKED")]
        m = metrics(rows)
        self.assertEqual(m["labelled_cases"], 1)
        # A constructed case is not a human review. With no human_review row the
        # manual metric must be None, not borrowed from constructed accuracy.
        self.assertIsNone(m["manually_reviewed_correctness_pct"])
        self.assertEqual(m["human_reviewed_cases"], 0)
        self.assertEqual(m["constructed_correctness_pct"], 100.0)
        self.assertEqual(m["machine_attested_cases"], 1)
        self.assertEqual(m["evidence_reviewed_cases"], 2)
        self.assertEqual(m["evidence_reviewed_correctness_pct"], 50.0)

    def test_constructed_accuracy_is_not_reported_as_manual(self):
        from d2d.evaluate import metrics
        rows = [self._r("constructed") for _ in range(5)]
        m = metrics(rows)
        self.assertEqual(m["constructed_correctness_pct"], 100.0)
        self.assertIsNone(m["manually_reviewed_correctness_pct"])

    def test_real_human_review_populates_manual_metric(self):
        from d2d.evaluate import metrics
        rows = [self._r("human_review"),
                self._r("human_review", status="BLOCKED")]
        m = metrics(rows)
        self.assertEqual(m["human_reviewed_cases"], 2)
        self.assertEqual(m["manually_reviewed_correctness_pct"], 50.0)

    def test_over_abstention_is_measured(self):
        """The complementary error: should have verified, did not."""
        from d2d.evaluate import metrics
        rows = [self._r("machine_attestation"),
                self._r("machine_attestation", status="BLOCKED", expected="VERIFIED"),
                self._r("constructed", status="BLOCKED", expected="BLOCKED")]
        m = metrics(rows)
        self.assertEqual(m["should_verify_cases"], 2)
        self.assertEqual(m["over_abstention_pct"], 50.0)
        # Appropriate abstention stays perfect and hides this entirely.
        self.assertEqual(m["appropriate_abstention_pct"], 100.0)

    def test_unreviewed_blocked_cases_are_disclosed(self):
        from d2d.evaluate import metrics
        rows = [self._r("pending_review", status="BLOCKED", expected="VERIFIED"),
                self._r("constructed")]
        m = metrics(rows)
        self.assertEqual(m["unreviewed_expected_verified"], 1)
        self.assertEqual(m["unreviewed_not_verified"], 1)

    def test_pending_review_excluded_from_both(self):
        from d2d.evaluate import metrics
        m = metrics([self._r("pending_review"), self._r("constructed")])
        self.assertEqual(m["labelled_cases"], 1)
        self.assertEqual(m["evidence_reviewed_cases"], 1)


class TestMetricDefinitions(unittest.TestCase):
    def test_cache_reads_count_as_retrieval_attempts(self):
        from d2d.evaluate import _network_attempts
        r = {"attempts": [
            {"outcome": "CACHED", "url": "u1", "from_cache": True, "elapsed_ms": 1},
            {"outcome": "OK", "url": "u2", "from_cache": False, "elapsed_ms": 500},
            {"outcome": "SKIPPED_DEAD_END", "url": "u3", "from_cache": False,
             "elapsed_ms": 0},
        ]}
        self.assertEqual(_network_attempts(r), 2)

    def test_modeled_latency_charges_both_routes_identically(self):
        from d2d.evaluate import modeled_latency
        lat = {"u1": 1000.0, "u2": 2000.0}
        few = {"attempts": [{"outcome": "CACHED", "url": "u1"}]}
        many = {"attempts": [{"outcome": "CACHED", "url": "u1"},
                             {"outcome": "CACHED", "url": "u2"}]}
        self.assertEqual(modeled_latency(few, lat), 1000.0)
        self.assertEqual(modeled_latency(many, lat), 3000.0)


class TestIndependenceModel(unittest.TestCase):
    """A second copy of one release is not a second source."""

    def _doc(self, url, st, form="", items="", pub="2026-10-30", synthetic=False):
        from d2d.model import SourceDocument, SourceType
        return SourceDocument(
            doc_id=SourceDocument.make_id(url, b"x"), url=url, source_type=st,
            fetched_at="2026-11-28T00:00:00Z", http_status=200, ok=True,
            sha256="", snapshot_path="", published_at=pub, title="t", text="x",
            form=form, items=items, is_synthetic=synthetic)

    def _ev(self, doc, key, field="distribution_amount", val="1.07"):
        from d2d.verify import build_evidence
        from d2d.extract import RawExtraction
        raw = RawExtraction(field, Decimal(val) if field == "distribution_amount"
                            else val, val, "declared a dividend of $1.07 per share",
                            (0, 10), "amount_per_share_v1")
        return build_evidence(doc, raw, key)

    def test_same_declaration_key_two_hosts_is_echo_not_independent(self):
        from d2d.model import SourceType
        from d2d.provenance import corroboration_level, declaration_key
        k = declaration_key("1.07", "2026-12-10", "2026-11-16")
        sec = self._doc("https://www.sec.gov/a.htm", SourceType.REGULATOR,
                        form="8-K", items="2.02,7.01")
        ir = self._doc("https://investor.example.com/a", SourceType.ISSUER)
        fc = corroboration_level([self._ev(sec, k), self._ev(ir, k)])
        self.assertEqual(fc.level, "L2_ECHO")
        self.assertEqual(len(fc.independent_origins), 1)

    def test_distinct_declarations_from_distinct_families_are_independent(self):
        from d2d.model import SourceType
        from d2d.provenance import corroboration_level, declaration_key
        sec = self._doc("https://www.sec.gov/a.htm", SourceType.REGULATOR, form="8-K")
        ir = self._doc("https://investor.example.com/a", SourceType.ISSUER)
        fc = corroboration_level([
            self._ev(sec, declaration_key("1.07", "2026-12-10", "2026-11-16")),
            self._ev(ir, declaration_key("1.07", "2026-12-11", "2026-11-16"))])
        self.assertEqual(len(fc.independent_origins), 2)
        self.assertIn(fc.level, ("L3_WEAK", "L4_STRONG"))

    def test_synthetic_second_source_never_counts_as_corroboration(self):
        from d2d.model import SourceType
        from d2d.provenance import corroboration_level, declaration_key
        sec = self._doc("https://www.sec.gov/a.htm", SourceType.REGULATOR, form="8-K")
        syn = self._doc("synthetic://c/amount_x10", SourceType.REGULATOR,
                        synthetic=True)
        fc = corroboration_level([
            self._ev(sec, declaration_key("1.07", "a", "b")),
            self._ev(syn, declaration_key("10.7", "a", "b"), val="10.7")])
        self.assertEqual(fc.level, "L1_SINGLE")

    def test_furnished_vs_filed_is_read_from_items_not_domain(self):
        from d2d.model import SourceType
        from d2d.provenance import legal_character
        st = SourceType.REGULATOR
        self.assertEqual(
            legal_character(self._doc("https://www.sec.gov/a", st,
                                      form="8-K", items="2.02,9.01")), "FURNISHED")
        self.assertEqual(
            legal_character(self._doc("https://www.sec.gov/b", st, form="10-Q")),
            "FILED_CERTIFIED")

    def test_case_level_takes_minimum_not_average(self):
        from d2d.provenance import case_level
        self.assertEqual(case_level(["L4_STRONG", "L4_STRONG", "L1_SINGLE"]),
                         "L1_SINGLE")


class TestConflictAdjudication(unittest.TestCase):

    def test_unit_mismatch_recognised_but_not_auto_resolved(self):
        from d2d.verify import _classify_disagreement
        from d2d.model import Evidence, EvidenceMethod, SourceType

        def ev(v, q):
            return Evidence(evidence_id=v, field_name="distribution_amount",
                            value=Decimal(v), raw_value=v,
                            method=EvidenceMethod.QUOTATION, doc_id=v,
                            source_type=SourceType.REGULATOR, quote=q, span=(0, 1),
                            extractor="x")
        kind, _ = _classify_disagreement(
            "distribution_amount",
            [ev("0.27", "dividend of $0.27 per share"),
             ev("270000000", "dividend of $270000000 in aggregate total")],
            [Decimal("0.27"), Decimal("270000000")])
        self.assertEqual(kind, "UNIT_MISMATCH")

    def test_plain_value_disagreement_is_genuine(self):
        from d2d.verify import _classify_disagreement
        kind, _ = _classify_disagreement("pay_date", [], ["2026-11-16", "2026-11-23"])
        self.assertEqual(kind, "GENUINE_VALUE_CONFLICT")


class TestSyntheticConstruction(unittest.TestCase):

    def _base(self):
        from d2d.model import SourceDocument, SourceType
        t = ("The board declared a cash dividend of $0.27 per share. "
             "The dividend is payable on November 16, 2026 to holders of record "
             "as of November 12, 2026.")
        return SourceDocument(
            doc_id="real", url="https://www.sec.gov/real.htm",
            source_type=SourceType.REGULATOR, fetched_at="2026-11-28T00:00:00Z",
            http_status=200, ok=True, sha256="abc", snapshot_path="p",
            published_at="2026-11-02", title="real", text=t)

    def test_copy_never_mutates_the_original(self):
        from d2d.sources.synthetic import build_synthetic
        base = self._base()
        before = base.text
        syn = build_synthetic(base, "amount_x10", "C1")
        self.assertEqual(base.text, before)
        self.assertTrue(syn.is_synthetic)
        self.assertNotEqual(syn.doc_id, base.doc_id)
        self.assertTrue(syn.url.startswith("synthetic://"))

    def test_perturbed_amount_is_reextracted_not_hand_written(self):
        from d2d.sources.synthetic import build_synthetic
        syn = build_synthetic(self._base(), "amount_x10", "C1")
        got = {e.field_name: e.value for e in extract_dividend_fields(syn.text)}
        self.assertEqual(got["distribution_amount"], Decimal("2.70"))

    def test_future_publish_moves_publication_not_content(self):
        from d2d.sources.synthetic import build_synthetic
        base = self._base()
        syn = build_synthetic(base, "future_publish", "C1")
        self.assertEqual(syn.text, base.text)
        self.assertGreater(syn.published_at, "2026-11-28")


class TestEventShapeSentinel(unittest.TestCase):
    """Field agreement is not evidence that the event is the kind we model."""

    BASE = ("The Board declared a dividend of $0.27 per share, payable on "
            "November 16, 2026 to holders of record on November 12, 2026.")

    def _verify(self, text, *, source="REGULATOR", ok=True, resolved=True):
        from datetime import date as _d
        from d2d.model import SourceDocument, SourceType, Claim, Security
        from d2d.extract import extract_from_document
        from d2d.verify import verify
        doc = SourceDocument(
            doc_id="d1", url="https://www.sec.gov/x.htm",
            source_type=SourceType(source), fetched_at="2026-11-28T00:00:00Z",
            http_status=200 if ok else 503, ok=ok, sha256="", snapshot_path="",
            published_at="2026-11-02", title="8-K", text=text,
            form="8-K", items="8.01")
        claim = Claim(case_id="T", ticker="T", as_of_date="2026-11-28",
                      fields={"distribution_amount": Decimal("0.27"),
                              "currency": "USD", "record_date": _d(2026, 11, 12),
                              "pay_date": _d(2026, 11, 16),
                              "ex_date": _d(2026, 11, 12)})
        sec = Security(ticker="T", cik="1", name="T", resolved=resolved)
        ex = extract_from_document(doc, claim.fields)
        return verify(claim, sec, [doc], [(doc, ex)])

    def test_plain_cash_dividend_still_verifies(self):
        self.assertEqual(self._verify(self.BASE)["status"].value, "VERIFIED")

    def test_claim_without_comparable_official_evidence_remains_pending(self):
        cases = [(self.BASE, {"source": "VENDOR"}), (self.BASE, {"ok": False}),
                 (self.BASE, {"resolved": False}), ("", {}),
                 (self.BASE.replace("November", "October"), {})]
        for body, options in cases:
            with self.subTest(body=body, options=options):
                out = self._verify(body, **options)
                self.assertEqual(out["status"].value, "PENDING_EVIDENCE")
                gate = next(row for row in out["diagnostics"]["checks"]
                            if row["check_id"] == "independent_evidence_comparison")
                self.assertEqual(gate["result"], "PENDING")

    def test_partial_official_evidence_and_official_conflict_are_distinct(self):
        partial = self.BASE.replace(", payable on November 16, 2026", "")
        out = self._verify(partial)
        self.assertEqual(out["status"].value, "INDICATIVE")
        conflict = self._verify(self.BASE.replace("$0.27", "$0.50"))
        self.assertEqual(conflict["status"].value, "BLOCKED")
        amount = next(field for field in conflict["fields"] if field.field_name == "distribution_amount")
        self.assertEqual(amount.status.value, "CONFLICT")
        self.assertTrue(amount.evidence_ids)

    def test_elective_dividend_blocked_despite_all_fields_agreeing(self):
        out = self._verify(
            self.BASE + " Shareholders may elect to receive the dividend in cash "
            "or in newly issued shares under the Dividend Reinvestment Plan.")
        self.assertEqual(out["status"].value, "BLOCKED")
        self.assertIn("UNRECOGNISED_EVENT_SHAPE", [r.value for r in out["reasons"]])
        # every field still matched -- only the shape veto could catch this
        self.assertTrue(all(f["status"] != "CONFLICT" for f in
                            [f.__dict__ if hasattr(f, "__dict__") else f
                             for f in out["fields"]]))

    def test_scrip_instalment_and_conditional_all_blocked(self):
        for clause in (
                " The dividend will be satisfied by the issue of new shares "
                "unless shareholders elect otherwise.",
                " The dividend will be paid in two equal instalments.",
                " The dividend remains subject to shareholder approval."):
            self.assertEqual(self._verify(self.BASE + clause)["status"].value,
                             "BLOCKED", clause)

    def test_sentinel_is_scoped_to_the_declaration_not_the_document(self):
        from d2d.extract import event_shape_flags
        # Director compensation election far from any per-share amount.
        noise = ("Non-employee directors may elect to receive the annual cash "
                 "retainer in stock. " * 40)
        self.assertEqual(event_shape_flags(noise + self.BASE), [])

    def test_plain_drip_mention_is_not_an_anomaly(self):
        from d2d.extract import event_shape_flags
        # Open-market DRIP leaves the cash dividend untouched.
        t = self.BASE + (" Computershare administers a direct stock purchase and "
                         "dividend reinvestment plan for the company.")
        self.assertEqual(event_shape_flags(t), [])

    def test_annual_total_in_quarterly_instalments_is_normal(self):
        from d2d.extract import event_shape_flags
        t = ("For fiscal 2027, the annual dividend was or will be paid in four "
             "quarterly installments of $0.2475 per share.")
        self.assertEqual(event_shape_flags(t), [])


class TestDriftMetrics(unittest.TestCase):

    def test_gap_and_dead_path_are_counted_separately(self):
        from d2d.evaluate import drift_metrics
        rs = [{"diagnostics": {"content_no_extraction": ["u"],
                               "event_classes": {"UNKNOWN": 1}},
               "evidence": [], "documents": []},
              {"diagnostics": {"content_no_extraction": [],
                               "event_classes": {"CASH_DISTRIBUTION": 1}},
               "evidence": [], "documents": []}]
        m = drift_metrics(rs)
        self.assertEqual(m["extraction_gap_rate_pct"], 50.0)
        self.assertEqual(m["unknown_event_class_rate_pct"], 50.0)

    def test_novel_domain_uses_the_supplied_baseline_not_the_slice(self):
        from d2d.evaluate import drift_metrics
        r = {"diagnostics": {}, "documents": [{"doc_id": "a", "url": "https://new.host/x"}],
             "evidence": [{"doc_id": "a"}]}
        self.assertEqual(drift_metrics([r], {"www.sec.gov"})[
            "novel_evidence_domain_rate_pct"], 100.0)
        self.assertEqual(drift_metrics([r], {"new.host"})[
            "novel_evidence_domain_rate_pct"], 0.0)

    def test_synthetic_urls_are_not_counted_as_domains(self):
        from d2d.evaluate import drift_metrics
        r = {"diagnostics": {},
             "documents": [{"doc_id": "a", "url": "synthetic://CASE/shape_drip"}],
             "evidence": [{"doc_id": "a"}]}
        self.assertEqual(drift_metrics([r], {"www.sec.gov"})["evidence_domains"], {})


class TestSentinelCheckCommand(unittest.TestCase):
    """The guard must fail both ways, or it guards nothing."""

    def test_current_patterns_pass_both_sides(self):
        from d2d.sentinel_check import run_check
        r = run_check(Path(__file__).resolve().parents[1], scan_corpus=False)
        self.assertEqual(r["verdict"], "PASS")
        self.assertEqual(r["positive_controls_passed"], r["positive_controls_total"])
        self.assertEqual(r["negative_fixtures_passed"], r["negative_fixtures_total"])

    def test_deleting_all_patterns_is_rejected(self):
        """Zero false positives is trivially achievable by disabling the guard."""
        import d2d.extract as ex
        from d2d.sentinel_check import run_check
        saved = ex.SHAPE_PATTERNS
        try:
            ex.SHAPE_PATTERNS = ()
            r = run_check(Path(__file__).resolve().parents[1], scan_corpus=False)
            self.assertEqual(r["corpus_false_positives"], 0)   # looks perfect
            self.assertEqual(r["verdict"], "FAIL")             # but is not
            self.assertEqual(r["positive_controls_passed"], 0)
        finally:
            ex.SHAPE_PATTERNS = saved

    def test_over_broad_pattern_is_rejected(self):
        import re as _re
        import d2d.extract as ex
        from d2d.sentinel_check import run_check
        saved, saved_rx = ex.SHAPE_PATTERNS, ex._DIV_WORD_RX
        try:
            ex.SHAPE_PATTERNS = (("CASH_OR_STOCK_ELECTION",
                                  _re.compile(r"\belect\b", _re.I)),)
            ex._DIV_WORD_RX = _re.compile(r".", _re.S)
            r = run_check(Path(__file__).resolve().parents[1], scan_corpus=False)
            self.assertEqual(r["verdict"], "FAIL")
            self.assertLess(r["negative_fixtures_passed"],
                            r["negative_fixtures_total"])
        finally:
            ex.SHAPE_PATTERNS, ex._DIV_WORD_RX = saved, saved_rx


class TestExtractionScoping(unittest.TestCase):
    """Whole-document scanning produced wrong VALUES, not just gaps."""

    def test_euro_bond_note_does_not_set_dividend_currency(self):
        from d2d.extract import extract_dividend_fields
        t = ("The Board declared a dividend of $0.27 per share, payable on "
             "November 16, 2026 to holders of record on November 12, 2026. "
             + "Unrelated filler. " * 60
             + "These notes, issued in euros, were designated as net investment hedges.")
        got = {e.field_name: e.value for e in extract_dividend_fields(t)}
        self.assertNotEqual(got.get("currency"), "EUR")

    def test_annualised_rate_is_not_the_distribution(self):
        from d2d.extract import extract_dividend_fields
        t = ("We announced a 4% increase in our annualized dividend to $5.92 per "
             "share from $5.69 per share, effective with the dividend paid in June 2026.")
        got = {e.field_name: e.value for e in extract_dividend_fields(t)}
        self.assertNotEqual(got.get("distribution_amount"), Decimal("5.92"))

    def test_increase_to_x_from_y_is_read(self):
        from d2d.extract import extract_dividend_fields
        t = ("Today declared an increase in its common stock monthly cash dividend "
             "to $0.2740 per share from $0.2715 per share. The dividend is payable "
             "on December 15, 2026, to stockholders of record as of November 30, 2026.")
        got = {e.field_name: e.value for e in extract_dividend_fields(t)}
        self.assertEqual(got["distribution_amount"], Decimal("0.2740"))
        self.assertEqual(got["pay_date"], date(2026, 12, 15))

    def test_declaration_verb_disambiguates_from_a_history_table(self):
        from d2d.extract import extract_dividend_fields
        t = ("2026 Dividend increases: Jan $0.2700 per share dividend, "
             "Apr $0.2705 per share dividend, Jul $0.2710 per share dividend. "
             "In October 2026, we declared a dividend of $0.2715 per share to our "
             "common stockholders, which will be paid in November 2026.")
        got = {e.field_name: e.value for e in extract_dividend_fields(t)}
        self.assertEqual(got["distribution_amount"], Decimal("0.2715"))


class TestPeriodicFootnoteChannel(unittest.TestCase):

    def test_footnote_yields_amount_and_never_dates(self):
        from d2d.extract import extract_periodic_amount
        t = ("Cash dividends declared per common share were $ 1.4800 and $ 1.4225 "
             "for the 12 weeks ended June 13, 2026 and June 14, 2025, respectively.")
        got = extract_periodic_amount(t)
        self.assertEqual([e.field_name for e in got], ["distribution_amount"])
        self.assertEqual(got[0].value, Decimal("1.4800"))

    def test_footnote_cannot_anchor_identity(self):
        from d2d.model import SourceDocument, SourceType, Claim, Security
        from d2d.extract import extract_periodic_amount
        from d2d.verify import verify
        t = ("Cash dividends declared per common share were $ 1.4800 for the "
             "12 weeks ended June 13, 2026.")
        doc = SourceDocument(
            doc_id="p", url="https://www.sec.gov/p.htm",
            source_type=SourceType.REGULATOR, fetched_at="2026-11-28T00:00:00Z",
            http_status=200, ok=True, sha256="", snapshot_path="",
            published_at="2026-07-01", title="10-Q", text=t, form="10-Q")
        claim = Claim(case_id="T", ticker="T", as_of_date="2026-11-28",
                      fields={"distribution_amount": Decimal("1.48"),
                              "currency": "USD", "record_date": date(2026, 9, 4),
                              "pay_date": date(2026, 9, 30),
                              "ex_date": date(2026, 9, 4)})
        sec = Security(ticker="T", cik="1", name="T", resolved=True)
        out = verify(claim, sec, [doc], [(doc, extract_periodic_amount(t))])
        # amount-only evidence must not on its own carry a case to VERIFIED
        self.assertNotEqual(out["status"].value, "VERIFIED")
        self.assertIn("https://www.sec.gov/p.htm",
                      out["diagnostics"].get("corroboration_only_docs", []))

    def test_two_origins_lift_amount_but_not_the_case(self):
        from d2d.provenance import corroboration_level, declaration_key
        from d2d.model import SourceType
        from d2d.verify import build_evidence
        from d2d.extract import RawExtraction
        from d2d.model import SourceDocument

        def doc(url, form, items=""):
            return SourceDocument(
                doc_id=SourceDocument.make_id(url, b"x"), url=url,
                source_type=SourceType.REGULATOR, fetched_at="", http_status=200,
                ok=True, sha256="", snapshot_path="", published_at="2026-11-02",
                title="t", text="x", form=form, items=items)
        rel = RawExtraction("distribution_amount", Decimal("0.27"), "0.27",
                            "declared a dividend of $0.27 per share", (0, 5),
                            "amount_per_share_v1")
        foot = RawExtraction("distribution_amount", Decimal("0.27"), "0.27",
                             "quarterly cash dividend was $0.27 per share", (0, 5),
                             "amount_periodic_footnote_v1")
        e1 = build_evidence(doc("https://www.sec.gov/8k.htm", "8-K", "2.02"), rel,
                            declaration_key("0.27", "2026-11-16", "2026-11-12"))
        e2 = build_evidence(doc("https://www.sec.gov/10k.htm", "10-K"), foot,
                            declaration_key("0.27", "", ""))
        fc = corroboration_level([e1, e2])
        self.assertEqual(len(fc.independent_origins), 2)
        self.assertIn(fc.level, ("L3_WEAK", "L4_STRONG"))


if __name__ == "__main__":
    unittest.main()

class TestNumericDatesAndTableHeaders(unittest.TestCase):
    """Both defects were found on real pages, not invented."""

    def test_numeric_us_dates_parse(self):
        from d2d.textutil import date_window
        got = [d for d, _s, _e in date_window("05/06/26 $1.48 06/05/26 06/30/26")]
        self.assertEqual(got, [date(2026, 5, 6), date(2026, 6, 5), date(2026, 6, 30)])

    def test_four_digit_year_numeric(self):
        from d2d.textutil import date_window
        got = [d for d, _s, _e in date_window("11/2/2026 1/8/2027 1/15/2027")]
        self.assertEqual(got, [date(2026, 11, 2), date(2027, 1, 8), date(2027, 1, 15)])

    def test_ambiguous_day_first_is_refused_not_guessed(self):
        from d2d.textutil import date_window
        # 25/06/26 cannot be MM/DD. Reinterpreting it as DD/MM would be a guess.
        self.assertEqual(date_window("25/06/26"), [])

    def test_hyphenated_and_short_headers_map(self):
        from d2d.extract import extract_dividend_table
        from d2d.textutil import html_to_text
        # Verbatim structure from Main Street's press release table.
        raw = ("<table><tr><th>Declared</th><th>Ex-Dividend Date</th>"
               "<th>Record Date</th><th>Payment Date</th><th>Amount Per Share</th></tr>"
               "<tr><td>11/2/2026</td><td>1/8/2027</td><td>1/8/2027</td>"
               "<td>1/15/2027</td><td>$0.27</td></tr></table>")
        got = {e.field_name: e.value for e in
               extract_dividend_table(raw, html_to_text(raw),
                                      {"record_date": date(2027, 1, 8)})}
        self.assertEqual(got.get("distribution_amount"), Decimal("0.27"))
        self.assertEqual(got.get("record_date"), date(2027, 1, 8))

    def test_short_headers_pepsico_shape(self):
        from d2d.extract import extract_dividend_table
        from d2d.textutil import html_to_text
        raw = ("<table><tr><th>Declared</th><th>Amount</th><th>Record</th>"
               "<th>Payable</th><th>Type</th></tr>"
               "<tr><td>05/06/26</td><td>$1.48</td><td>06/05/26</td>"
               "<td>06/30/26</td><td>Regular Cash</td></tr></table>")
        got = {e.field_name: e.value for e in
               extract_dividend_table(raw, html_to_text(raw),
                                      {"record_date": date(2026, 6, 5)})}
        self.assertEqual(got.get("pay_date"), date(2026, 6, 30))

    def test_no_matching_row_abstains(self):
        from d2d.extract import extract_dividend_table
        from d2d.textutil import html_to_text
        raw = ("<table><tr><th>Declared</th><th>Amount</th><th>Record</th>"
               "<th>Payable</th></tr><tr><td>05/06/26</td><td>$1.48</td>"
               "<td>06/05/26</td><td>06/30/26</td></tr></table>")
        self.assertEqual(extract_dividend_table(raw, html_to_text(raw),
                                                {"record_date": date(2026, 9, 4)}), [])


class TestEmbeddedJsonFallback(unittest.TestCase):

    NEXT = ('<html><body><div id="app"></div>'
            '<script id="__NEXT_DATA__" type="application/json">'
            '{"props":{"pageProps":{"html":"<table><tr><th>Declared</th>'
            '<th>Amount</th><th>Record</th><th>Payable</th></tr>'
            '<tr><td>05/06/26</td><td>$1.48</td><td>06/05/26</td>'
            '<td>06/30/26</td></tr></table>"}}}</script></body></html>')

    def test_visible_dom_is_empty_but_payload_has_rows(self):
        from d2d.textutil import html_to_text
        from d2d.extract import extract_dividend_fields
        self.assertEqual(extract_dividend_fields(html_to_text(self.NEXT)), [])

    def test_fragments_recovered(self):
        from d2d.embedded import recover_html
        self.assertIn("06/30/26", recover_html(self.NEXT))

    def test_recovery_feeds_the_same_extractors(self):
        from d2d.embedded import recover_html
        from d2d.textutil import html_to_text
        from d2d.extract import extract_dividend_table
        rec = recover_html(self.NEXT)
        got = {e.field_name: e.value for e in
               extract_dividend_table(rec, html_to_text(rec),
                                      {"record_date": date(2026, 6, 5)})}
        self.assertEqual(got.get("distribution_amount"), Decimal("1.48"))

    def test_no_payload_means_no_invention(self):
        from d2d.embedded import recover_html
        self.assertEqual(recover_html("<html><p>hello</p></html>"), "")


class TestPeriodScopeDiscipline(unittest.TestCase):
    """A standing rate is not a statement about this event."""

    def _doc(self, did, text, form="10-Q", pub="2026-11-03"):
        from d2d.model import SourceDocument, SourceType
        return SourceDocument(
            doc_id=did, url=f"https://www.sec.gov/{did}.htm",
            source_type=SourceType.REGULATOR, fetched_at="2026-11-28T00:00:00Z",
            http_status=200, ok=True, sha256="", snapshot_path="",
            published_at=pub, title=form, text=text, form=form)

    def test_footnote_for_another_period_is_rate_only(self):
        from d2d.extract import extract_periodic_amount
        t = ("Cash dividends declared per common share were $ 1.4800 for the "
             "12 weeks ended June 13, 2026.")
        got = extract_periodic_amount(t, anchor=date(2026, 9, 4))
        self.assertEqual(got[0].period_scope, "RATE_ONLY")

    def test_footnote_covering_the_event_is_exact(self):
        from d2d.extract import extract_periodic_amount
        t = ("Cash dividends declared per common share were $ 1.4800 for the "
             "12 weeks ended September 5, 2026.")
        got = extract_periodic_amount(t, anchor=date(2026, 9, 4))
        self.assertEqual(got[0].period_scope, "EXACT")

    def test_stale_rate_must_not_manufacture_a_conflict(self):
        """ExxonMobil: last reported rate 1.03, declaration under test 1.07."""
        from d2d.model import Claim, Security
        from d2d.extract import RawExtraction, extract_dividend_fields
        from d2d.verify import verify
        rel = ("Declared a fourth-quarter dividend of $1.07 per share, payable on "
               "December 10, 2026, to shareholders of record at the close of "
               "business on November 16, 2026")
        d1 = self._doc("rel", rel, form="8-K", pub="2026-10-30")
        d1.url = "https://www.sec.gov/ex991.htm"
        d2 = self._doc("stale", "x", form="10-Q", pub="2026-11-01")
        stale = [RawExtraction("distribution_amount", Decimal("1.03"), "1.03",
                               "quarterly cash dividend was $1.03 per share",
                               (0, 10), "amount_periodic_footnote_v1", "RATE_ONLY")]
        claim = Claim(case_id="X", ticker="X", as_of_date="2026-11-28",
                      fields={"distribution_amount": Decimal("1.07"),
                              "currency": "USD", "record_date": date(2026, 11, 16),
                              "pay_date": date(2026, 12, 10),
                              "ex_date": date(2026, 11, 16)})
        sec = Security(ticker="X", cik="1", name="X", resolved=True)
        out = verify(claim, sec, [d1, d2],
                     [(d1, extract_dividend_fields(rel)), (d2, stale)])
        self.assertEqual(out["status"].value, "VERIFIED")
        self.assertNotIn("FIELD_CONFLICT", [r.value for r in out["reasons"]])

    def test_rate_agreement_grades_below_true_corroboration(self):
        from d2d.provenance import corroboration_level, LEVEL_ORDER
        from d2d.model import Evidence, EvidenceMethod, SourceType

        def ev(did, origin, scope):
            return Evidence(evidence_id=did, field_name="distribution_amount",
                            value=Decimal("0.27"), raw_value="0.27",
                            method=EvidenceMethod.QUOTATION, doc_id=did,
                            source_type=SourceType.REGULATOR, origin_class=origin,
                            origin_fingerprint=did, period_scope=scope)
        fc = corroboration_level([ev("a", "ISSUER_RELEASE", "EXACT"),
                                  ev("b", "ISSUER_PERIODIC", "RATE_ONLY")])
        self.assertEqual(fc.level, "L2_RATE")
        self.assertLess(LEVEL_ORDER[fc.level], LEVEL_ORDER["L3_WEAK"])
        self.assertEqual(fc.rate_only_origins, ["ISSUER_PERIODIC"])

    def test_two_exact_origins_still_reach_l3(self):
        from d2d.provenance import corroboration_level
        from d2d.model import Evidence, EvidenceMethod, SourceType

        def ev(did, origin):
            return Evidence(evidence_id=did, field_name="distribution_amount",
                            value=Decimal("1.48"), raw_value="1.48",
                            method=EvidenceMethod.QUOTATION, doc_id=did,
                            source_type=SourceType.REGULATOR, origin_class=origin,
                            origin_fingerprint=did, period_scope="EXACT")
        fc = corroboration_level([ev("a", "ISSUER_RELEASE"), ev("b", "ISSUER_PERIODIC")])
        self.assertEqual(fc.level, "L3_WEAK")


class TestXbrlChannel(unittest.TestCase):

    FACTS = [
        {"start": "2025-09-28", "end": "2026-09-26", "val": 1.06, "form": "10-K",
         "filed": "2026-11-03", "currency": "USD", "accn": "a1"},
        {"start": "2026-06-14", "end": "2026-09-05", "val": 1.48, "form": "10-Q",
         "filed": "2026-10-01", "currency": "USD", "accn": "a2"},
    ]

    def test_annual_cumulative_is_not_a_payment(self):
        from d2d.sources.xbrl import _band
        self.assertIsNone(_band("2025-09-28", "2026-09-26"))
        self.assertEqual(_band("2026-06-14", "2026-09-05"), "QUARTERLY")

    def test_selection_uses_period_not_amount(self):
        from d2d.sources.xbrl import XbrlAdapter
        hit = XbrlAdapter.select(self.FACTS, {"record_date": date(2026, 9, 4)},
                                 "2026-11-28")
        self.assertIsNotNone(hit)
        self.assertEqual(hit["val"], 1.48)

    def test_no_period_match_returns_none(self):
        from d2d.sources.xbrl import XbrlAdapter
        self.assertIsNone(XbrlAdapter.select(
            self.FACTS, {"record_date": date(2026, 11, 12)}, "2026-11-28"))

    def test_future_filing_is_excluded(self):
        from d2d.sources.xbrl import XbrlAdapter
        self.assertIsNone(XbrlAdapter.select(
            self.FACTS, {"record_date": date(2026, 9, 4)}, "2026-09-01"))


class TestJsShellIsNotDeath(unittest.TestCase):

    def test_js_shell_detected(self):
        from d2d.embedded import looks_js_rendered
        raw = "<html><div id=\"app\"></div>" + ("x" * 3000) + "__NEXT_DATA__</html>"
        self.assertTrue(looks_js_rendered(raw))

    def test_small_dead_page_is_not_called_js(self):
        from d2d.embedded import looks_js_rendered
        self.assertFalse(looks_js_rendered("<html><p>404</p></html>"))

    def test_plain_page_is_not_js(self):
        from d2d.embedded import looks_js_rendered
        self.assertFalse(looks_js_rendered("<html>" + ("dividend " * 500) + "</html>"))


class TestSameFilingTwoRepresentations(unittest.TestCase):

    def test_xbrl_and_html_of_one_filing_are_one_origin(self):
        from d2d.model import SourceDocument, SourceType
        from d2d.extract import RawExtraction
        from d2d.verify import build_evidence
        from d2d.provenance import corroboration_level
        accn = "0000858877-26-000185"
        d = SourceDocument(
            doc_id="q", url="https://www.sec.gov/x.htm",
            source_type=SourceType.REGULATOR, fetched_at="2026-11-28T00:00:00Z",
            http_status=200, ok=True, sha256="", snapshot_path="",
            published_at="2026-10-01", title="10-Q", text="t", form="10-Q",
            accession=accn)
        a = build_evidence(d, RawExtraction(
            "distribution_amount", Decimal("0.42"), "0.42",
            "dividends declared per common share $0.42", (0, 5),
            "amount_periodic_footnote_v1"))
        b = build_evidence(d, RawExtraction(
            "distribution_amount", Decimal("0.42"), "0.42",
            "CommonStockDividendsPerShareDeclared = 0.42 USD/shares", (0, 5),
            "amount_xbrl_fact_v1"))
        self.assertEqual(a.origin_fingerprint, b.origin_fingerprint)
        self.assertEqual(corroboration_level([a, b]).level, "L2_ECHO")

    def test_two_different_filings_stay_two_origins(self):
        from d2d.model import SourceDocument, SourceType
        from d2d.extract import RawExtraction
        from d2d.verify import build_evidence
        from d2d.provenance import corroboration_level
        evs = []
        for did, accn, form in (("k", "0000858877-26-000132", "10-K"),
                                ("q", "0000858877-26-000185", "10-Q")):
            d = SourceDocument(
                doc_id=did, url=f"https://www.sec.gov/{did}.htm",
                source_type=SourceType.REGULATOR, fetched_at="2026-11-28T00:00:00Z",
                http_status=200, ok=True, sha256="", snapshot_path="",
                published_at="2026-10-01", title=form, text="t", form=form,
                accession=accn)
            evs.append(build_evidence(d, RawExtraction(
                "distribution_amount", Decimal("0.42"), "0.42",
                "dividends declared per common share $0.42", (0, 5),
                "amount_periodic_footnote_v1")))
        self.assertEqual(corroboration_level(evs).level, "L3_WEAK")


class TestEventAwareRouting(unittest.TestCase):
    """Fixes for failures observed on real issuers, not hypothetical ones."""

    def test_link_date_from_url_shapes(self):
        from d2d.sources.issuer import link_date
        self.assertEqual(link_date(
            "https://ir.homedepot.com/news-releases/2026/11-19-2026-211556176"),
            date(2026, 11, 19))
        self.assertEqual(link_date(
            "https://www.sec.gov/x/hd-20260818.htm"), date(2026, 8, 18))
        self.assertEqual(link_date("https://x.com/2026-08-20/r"), date(2026, 8, 20))

    def test_date_aware_ranking_demotes_a_later_event(self):
        from d2d.sources.issuer import rank_links
        raw = ('<a href="/news-releases/2026/11-19-2026-1">Dividend declared</a>'
               '<a href="/stock-information/dividend-history">Dividend history</a>')
        anchor = {"ex_date": date(2026, 9, 3)}
        naive = rank_links("https://ir.x.com/", raw, limit=2)
        aware = rank_links("https://ir.x.com/", raw, limit=2, anchor=anchor)
        self.assertIn("11-19-2026", naive[0][1])
        self.assertIn("dividend-history", aware[0][1])

    def test_early_stop_ignores_a_different_event(self):
        """JNJ: a 10-Q describing the August payment looked like a full field set."""
        from d2d.router import _covered
        from d2d.extract import RawExtraction
        wrong = [
            RawExtraction("distribution_amount", Decimal("1.34"), "1.34", "q", (0, 1), "a"),
            RawExtraction("currency", "USD", "USD", "q", (0, 1), "c"),
            RawExtraction("record_date", date(2026, 8, 25), "x", "q", (0, 1), "r"),
            RawExtraction("pay_date", date(2026, 9, 8), "x", "q", (0, 1), "p"),
        ]
        claim = {"record_date": date(2026, 11, 24), "pay_date": date(2026, 12, 8)}
        self.assertTrue(_covered([(None, wrong)]))               # naive: stops
        self.assertFalse(_covered([(None, wrong)], claim))       # aware: keeps looking

    def test_early_stop_accepts_the_matching_event(self):
        from d2d.router import _covered
        from d2d.extract import RawExtraction
        right = [
            RawExtraction("distribution_amount", Decimal("1.34"), "1.34", "q", (0, 1), "a"),
            RawExtraction("currency", "USD", "USD", "q", (0, 1), "c"),
            RawExtraction("record_date", date(2026, 11, 24), "x", "q", (0, 1), "r"),
            RawExtraction("pay_date", date(2026, 12, 8), "x", "q", (0, 1), "p"),
        ]
        claim = {"record_date": date(2026, 11, 24), "pay_date": date(2026, 12, 8)}
        self.assertTrue(_covered([(None, right)], claim))

    def test_amount_only_channel_never_satisfies_coverage(self):
        from d2d.router import _covered
        from d2d.extract import RawExtraction
        evs = [RawExtraction("distribution_amount", Decimal("1.48"), "1.48", "q",
                             (0, 1), "amount_xbrl_fact_v1"),
               RawExtraction("currency", "USD", "USD/shares", "q", (0, 1),
                             "currency_xbrl_unit_v1")]
        self.assertFalse(_covered([(None, evs)], {"record_date": date(2026, 9, 4)}))


class TestTemplateShellDetection(unittest.TestCase):

    JNJ = ('<table><tr><th>Ex-Dividend date</th><th>Record date</th>'
           '<th>Payable date</th><th>Amount per share</th></tr>'
           '<tr><td>{{ExDate}}</td><td>{{RecordDate}}</td><td>{{PayDate}}</td>'
           '<td>${{DividendAmount}}</td><td>{{Currency}}</td></tr></table>')

    def test_template_shell_detected(self):
        from d2d.embedded import is_template_shell
        self.assertTrue(is_template_shell(self.JNJ))

    def test_real_values_are_not_a_template(self):
        from d2d.embedded import is_template_shell
        real = self.JNJ.replace("{{ExDate}}", "11/24/26").replace(
            "{{RecordDate}}", "11/24/26").replace("{{PayDate}}", "12/08/26").replace(
            "{{DividendAmount}}", "1.34").replace("{{Currency}}", "USD")
        self.assertFalse(is_template_shell(real))

    def test_script_template_strings_do_not_make_it_a_shell(self):
        # Apple's dividend-history page ships {{...}} placeholders only inside a
        # <script> error template, while the real dividend rows are present.
        from d2d.embedded import is_template_shell
        html = ('<script>var t = "<span>{{errorMessage}}</span> {{name}} {{message}}";</script>'
                '<table><tr><th>Declared</th><th>Record</th><th>Payable</th><th>Amount</th></tr>'
                '<tr><td>November 2, 2026</td><td>November 12, 2026</td>'
                '<td>November 16, 2026</td><td>$0.27</td></tr></table>')
        self.assertFalse(is_template_shell(html))

    def test_headers_alone_do_not_make_it_readable(self):
        from d2d.extract import extract_dividend_table
        from d2d.textutil import html_to_text
        self.assertEqual(extract_dividend_table(
            self.JNJ, html_to_text(self.JNJ),
            {"record_date": date(2026, 11, 24)}), [])


class TestTotalResponseDeadline(unittest.TestCase):
    """A dribbling server must not hold a case open indefinitely."""

    class Dribbler:
        def __init__(self, forever=False):
            self.forever = forever
            self.reads = 0

        def read(self, n):
            import time as _t
            self.reads += 1
            _t.sleep(0.02)
            if self.forever:
                return b"x" * 64
            return b"abc" if self.reads < 3 else b""

    def test_normal_body_is_read_fully(self):
        from d2d.net import Fetcher
        self.assertEqual(Fetcher._read_bounded(self.Dribbler(), 5.0), b"abcabc")

    def test_endless_body_hits_the_deadline(self):
        from d2d.net import Fetcher
        with self.assertRaises(TimeoutError):
            Fetcher._read_bounded(self.Dribbler(forever=True), 0.05, hard_cap=0.3)


class TestHostCircuitBreaker(unittest.TestCase):

    def test_open_circuit_short_circuits_without_network(self):
        from pathlib import Path as _P
        from d2d.net import Fetcher, Recorder
        f = Fetcher(_P("/tmp/ca-evidence-circuit-test"), Recorder("t"), mode="live")
        f._host_timeouts = {"slow.example": 2}
        raw, status, ctype, err = f._network("https://slow.example/page")
        self.assertIsNone(raw)
        self.assertEqual(err, "host circuit open")

    def test_healthy_host_is_not_blocked(self):
        from pathlib import Path as _P
        from d2d.net import Fetcher, Recorder
        f = Fetcher(_P("/tmp/ca-evidence-circuit-test"), Recorder("t"), mode="live")
        f._host_timeouts = {"slow.example": 2}
        self.assertEqual(f._host_timeouts.get("other.example", 0), 0)

    def test_elapsed_cooldown_probes_once_and_reopens_on_timeout(self):
        from unittest.mock import Mock, patch
        from d2d.net import Fetcher, Recorder
        f=Fetcher(Path("/tmp/ca-evidence-circuit-test"),Recorder("t"),opener=Mock(side_effect=TimeoutError))
        host="slow.example"
        url=f"https://{host}/release"
        f._host_timeouts={host:2}
        f._host_probe_after={host:100}
        with patch("d2d.net.time.monotonic",return_value=99):
            self.assertEqual(f._network(url)[3],"host circuit open")
        f.opener.assert_not_called()
        with patch("d2d.net.time.monotonic",return_value=100), patch.object(f,"_throttle"):
            self.assertTrue(f._network(url)[3].startswith("timeout"))
            self.assertEqual(f._network(url)[3],"host circuit open")
        f.opener.assert_called_once()


class TestOperationalTimeAnchor(unittest.TestCase):
    """An undated web page cannot prove it existed at the event date."""

    def _claim(self, strict):
        from d2d.model import Claim
        return Claim(case_id="X", ticker="HD", as_of_date="2026-09-03",
                     fields={"ex_date": date(2026, 9, 3),
                             "record_date": date(2026, 9, 3),
                             "pay_date": date(2026, 9, 17),
                             "distribution_amount": Decimal("2.330"),
                             "currency": "USD"},
                     strict_temporal=strict)

    def _doc(self, pub):
        from d2d.model import SourceDocument, SourceType
        return SourceDocument(
            doc_id="d1", url="https://ir.homedepot.com/stock-information/dividend-history",
            source_type=SourceType.ISSUER, fetched_at="2026-11-29T00:00:00Z",
            http_status=200, ok=True, sha256="", snapshot_path="",
            published_at=pub, title="Dividend history",
            text=("The Home Depot today declared a quarterly cash dividend of "
                  "$2.33 per share, payable on September 17, 2026 to shareholders "
                  "of record as of September 3, 2026."))

    def test_undated_page_allowed_in_reconstruction(self):
        from d2d.model import Security
        from d2d.extract import extract_from_document
        from d2d.verify import verify
        d = self._doc(None)
        r = verify(self._claim(False), Security(ticker="HD", resolved=True),
                   [d], [(d, extract_from_document(d, self._claim(False).fields))])
        self.assertEqual(r["diagnostics"]["availability_unproven_docs"], [])

    def test_undated_page_excluded_in_operational_mode(self):
        from d2d.model import Security
        from d2d.extract import extract_from_document
        from d2d.verify import verify
        d = self._doc(None)
        c = self._claim(True)
        r = verify(c, Security(ticker="HD", resolved=True),
                   [d], [(d, extract_from_document(d, c.fields))])
        self.assertEqual(len(r["diagnostics"]["availability_unproven_docs"]), 1)
        self.assertIn("AVAILABILITY_UNPROVEN", [getattr(x, "value", x) for x in r["reasons"]])

    def test_dated_filing_still_usable_in_operational_mode(self):
        from d2d.model import Security
        from d2d.extract import extract_from_document
        from d2d.verify import verify
        d = self._doc("2026-08-20")
        c = self._claim(True)
        r = verify(c, Security(ticker="HD", resolved=True),
                   [d], [(d, extract_from_document(d, c.fields))])
        self.assertEqual(r["diagnostics"]["availability_unproven_docs"], [])


class TestHonestDenominators(unittest.TestCase):
    """The metrics must not hide their own selection effects."""

    def _r(self, cid, cat, status, label, base=None, pub=None, ex="2026-09-03"):
        return {"case_id": cid, "category": cat, "status": status,
                "split": "dev", "base_case_id": base,
                "claim_fields": {"ex_date": ex},
                "ground_truth": {"expected_status": "VERIFIED", "label_source": label},
                "evidence": ([{"published_at": pub, "field_name": "ex_date",
                               "quote": "record as of 09/03/26", "raw_value": "09/03/26",
                               "value": ex, "doc_id": "d", "method": "QUOTATION",
                               "span": [1, 9], "derivation_rule": ""}] if pub else []),
                "documents": [], "fields": {}, "elapsed_ms": 1, "attempts": []}

    def test_blocked_real_case_counts_as_over_abstention(self):
        from d2d.evaluate import metrics
        rs = [self._r("A-1", "normal", "VERIFIED", "machine_attestation", pub="2026-08-01"),
              self._r("B-1", "normal", "BLOCKED", "pending_review")]
        m = metrics(rs)
        self.assertEqual(m["over_abstention_reviewed_only_pct"], 0.0)
        self.assertEqual(m["over_abstention_real_upper_bound_pct"], 50.0)
        self.assertEqual(m["real_payer_not_verified"], 1)

    def test_operational_cases_never_enter_correctness(self):
        from d2d.evaluate import metrics
        rs = [self._r("A-1", "normal", "VERIFIED", "constructed"),
              self._r("A-1-OPS", "operational", "BLOCKED", "scenario_unlabelled")]
        m = metrics(rs)
        self.assertEqual(m["cases"], 1)
        self.assertEqual(m["operational_cases"], 1)
        self.assertEqual(m["operational_verified_pct"], 0.0)

    def test_sample_shape_exposes_pseudo_replication(self):
        from d2d.evaluate import metrics
        rs = [self._r("A-1", "normal", "VERIFIED", "constructed")]
        rs += [self._r(f"A-1-V{i}", "amount_error", "BLOCKED", "constructed", base="A-1")
               for i in range(5)]
        m = metrics(rs)
        self.assertEqual(m["distinct_base_events"], 1)
        self.assertEqual(m["max_cases_from_one_event"], 6)

    def test_earlier_filing_clears_lookahead_flag(self):
        """CSCO: a later 10-Q does not invalidate an earlier usable filing."""
        from d2d.evaluate import metrics
        r = self._r("C-1", "normal", "VERIFIED", "machine_attestation", pub="2026-09-02")
        r["evidence"].append(dict(r["evidence"][0], published_at="2026-11-17"))
        m = metrics([r])
        self.assertEqual(m["verified_lookahead_cases"], 0)
        self.assertEqual(m["verified_time_anchorable_pct"], 100.0)

    def test_lookahead_is_counted(self):
        from d2d.evaluate import metrics
        rs = [self._r("C-1", "normal", "VERIFIED", "machine_attestation", pub="2026-11-17"),
              self._r("D-1", "normal", "VERIFIED", "machine_attestation")]  # D-1 undated
        m = metrics(rs)
        self.assertEqual(m["verified_lookahead_cases"], 1)
        self.assertEqual(m["verified_undated_evidence_cases"], 1)
        self.assertEqual(m["verified_time_anchorable_pct"], 0.0)


class TestAblationAndAfAssumptions(unittest.TestCase):

    def test_flags_default_on_and_are_independent(self):
        from d2d.router import Router
        self.assertTrue(all(Router.DEFAULT_FLAGS.values()))
        self.assertIn("exhibits", Router.DEFAULT_FLAGS)
        self.assertIn("date_aware", Router.DEFAULT_FLAGS)

    def test_embedded_channel_can_be_disabled(self):
        from d2d.extract import extract_from_document
        from d2d.model import SourceDocument, SourceType
        body = ('<script id="__NEXT_DATA__" type="application/json">{"props":'
                '{"rows":[{"declared":"May 6, 2026","amount":"$1.48",'
                '"record":"June 5, 2026","payable":"June 30, 2026"}]}}</script>')
        import tempfile, os
        fd, path = tempfile.mkstemp(suffix=".body"); os.write(fd, body.encode()); os.close(fd)
        self.addCleanup(os.unlink, path)
        d = SourceDocument(doc_id="e", url="https://x.test/div",
                           source_type=SourceType.ISSUER, fetched_at="",
                           http_status=200, ok=True, sha256="", snapshot_path=path,
                           published_at=None, title="t", text="Dividends")
        on = extract_from_document(d, None, embedded=True)
        off = extract_from_document(d, None, embedded=False)
        self.assertGreaterEqual(len(on), len(off))

    def test_af_output_declares_its_assumptions(self):
        from d2d.contract import af_delta
        out = af_delta(Decimal("100"), Decimal("2.70"), Decimal("0.27"))
        self.assertTrue(out["illustrative"])
        self.assertEqual(out["tax_basis"], "assumed_zero_no_incorporation_rate_table")
        self.assertEqual(set(out["holdings_error_pct_by_tax"]), {"0", "0.15", "0.30"})

    def test_tax_assumption_actually_moves_the_answer(self):
        from d2d.contract import af_delta
        out = af_delta(Decimal("100"), Decimal("2.70"), Decimal("0.27"))
        band = out["holdings_error_pct_by_tax"]
        self.assertNotEqual(band["0"], band["0.30"])


class TestExternalReviewFixes(unittest.TestCase):
    """Regressions for the gaps found by the third-party design review.

    Each test here corresponds to a failure that was REPRODUCED before the fix,
    not to a hypothetical concern.
    """

    def _verify_text(self, text):
        from d2d.model import Claim, Security, SourceDocument, SourceType
        from d2d.extract import extract_from_document
        from d2d.verify import verify
        fields = {"ex_date": date(2026, 11, 12), "record_date": date(2026, 11, 12),
                  "pay_date": date(2026, 11, 16),
                  "distribution_amount": Decimal("0.27"), "currency": "USD"}
        claim = Claim(case_id="T", ticker="AAPL", as_of_date="2026-11-28", fields=fields)
        sec = Security(ticker="AAPL", cik="0000320193", name="Apple Inc.", resolved=True)
        doc = SourceDocument(doc_id="d", url="https://www.sec.gov/x.htm",
                             source_type=SourceType.REGULATOR, fetched_at="",
                             http_status=200, ok=True, published_at="2026-11-02",
                             title="8-K", text=text, form="8-K", items="8.01",
                             accession="a")
        return verify(claim, sec, [doc], [(doc, extract_from_document(doc, fields))])

    # ---- quote faithfulness is not entailment ----
    def test_declared_control_still_verifies(self):
        self.assertEqual(self._verify_text(APPLE_TEXT)["status"].value, "VERIFIED")

    def test_non_final_wording_cannot_verify(self):
        tail = (" The dividend is payable on November 16, 2026, to shareholders of "
                "record as of the close of business on November 12, 2026.")
        for head in (
            "Apple's board of directors expects to declare a cash dividend of "
            "$0.27 per share of the Company's common stock.",
            "Apple's board of directors proposed a cash dividend of $0.27 per share "
            "of the Company's common stock.",
            "Management recommends a cash dividend of $0.27 per share of the "
            "Company's common stock.",
        ):
            with self.subTest(head=head[:40]):
                res = self._verify_text(head + tail)
                self.assertEqual(res["status"].value, "BLOCKED")
                self.assertIn("UNRECOGNISED_EVENT_SHAPE",
                              [getattr(r, "value", r) for r in res["reasons"]])

    def test_benign_proposal_does_not_block(self):
        from d2d.extract import event_shape_flags
        benign = APPLE_TEXT + " The Board proposed an amendment to the Company's by-laws."
        self.assertEqual(event_shape_flags(benign), [])

    # ---- exchange calendar ----
    def test_holiday_record_date_rolls_back(self):
        # 2026-07-04 is a Saturday, so the exchange closes Friday 2026-07-03.
        from d2d.contract import is_business_day
        self.assertFalse(is_business_day(date(2026, 7, 3)))
        ex, _ = derive_ex_date(date(2026, 7, 3))
        self.assertEqual(ex, date(2026, 7, 2))

    def test_weekend_record_date_rolls_back_under_t_plus_1(self):
        ex, _ = derive_ex_date(date(2026, 11, 14))  # Saturday
        self.assertEqual(ex, date(2026, 11, 13))

    def test_pre_t_plus_1_skips_holiday_not_just_weekend(self):
        # 2024-01-16 is a Tuesday before T+1; the preceding Monday is MLK Day,
        # so the ex-date must land on Friday 2024-01-12, not Monday.
        ex, _ = derive_ex_date(date(2024, 1, 16))
        self.assertEqual(ex, date(2024, 1, 12))

    def test_known_exchange_holidays(self):
        from d2d.contract import exchange_holidays
        h = exchange_holidays(2026)
        self.assertIn(date(2026, 11, 26), h)   # Thanksgiving
        self.assertIn(date(2026, 4, 3), h)     # Good Friday
        self.assertIn(date(2026, 6, 19), h)    # Juneteenth
        self.assertNotIn(date(2026, 10, 12), h)  # Columbus Day: exchange is open

    def test_large_distribution_refuses_derivation(self):
        ex, why = derive_ex_date(date(2026, 11, 12), ["SPECIAL_DIVIDEND"])
        self.assertIsNone(ex)
        self.assertIn("25%", why)

    def test_ex_date_method_is_disclosed(self):
        res = self._verify_text(APPLE_TEXT)
        self.assertIn(res["diagnostics"]["ex_date_method"],
                      ("EXPLICIT", "RULE_DERIVED"))

    # ---- security class, not just issuer ----
    def test_preferred_distribution_is_not_common(self):
        from d2d.extract import security_class_flags
        txt = ("The Board declared a quarterly dividend of $0.27 per share on its "
               "preferred stock, payable November 16, 2026.")
        self.assertTrue(security_class_flags(txt))

    def test_class_a_common_is_still_common(self):
        from d2d.extract import security_class_flags
        txt = ("The Board declared a dividend of $0.27 per share on its Class A "
               "common stock, payable November 16, 2026.")
        self.assertEqual(security_class_flags(txt), [])

    # ---- window retry is a real, ablatable mechanism ----
    def test_window_retry_is_ablatable(self):
        from d2d.router import Router
        self.assertIn("window_retry", Router.DEFAULT_FLAGS)

    def test_amended_periodic_forms_are_searched(self):
        from d2d.sources.sec import DEFAULT_FORMS
        for form in ("8-K/A", "10-Q/A", "10-K/A"):
            self.assertIn(form, DEFAULT_FORMS)

    # ---- honest denominators ----
    def test_false_verification_bound_uses_verified_denominator(self):
        # 0 failures in n trials does not license a 0% claim. The bound must be
        # computed on VERIFIED outputs, which is smaller than the case count.
        n = 11
        bound = round(100.0 * (1.0 - 0.05 ** (1.0 / n)), 2)
        self.assertGreater(bound, 20.0)
        self.assertLess(bound, 30.0)


class TestRobotsCompliance(unittest.TestCase):
    """Access policy must be enforced at the network entry point, offline-tested
    by seeding the policy cache so no test ever touches the network."""

    def _policy(self, tmp, body, state="parsed", host="example.com", extra=""):
        from datetime import datetime, timezone
        import json
        from d2d.robots import RobotsPolicy
        d = Path(tmp)
        (d / f"{host}.txt").write_text(body)
        (d / f"{host}.json").write_text(json.dumps(
            {"host": host, "state": state,
             "fetched_at": datetime.now(timezone.utc).isoformat()}))
        return RobotsPolicy(d, "CA-Evidence-Test/0.1 (test@example.com)")

    def test_vendor_terms_exception_is_actually_earned(self):
        # The vendor forbids automation except for crawlers that follow
        # robots.txt. Following it means honouring the disallowed prefixes too,
        # not just reading the file and ignoring it.
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            p = self._policy(tmp, "User-agent: *\nDisallow: /e/\nDisallow: /p/\n")
            ok, _ = p.check("https://example.com/stocks/aapl/dividend/")
            self.assertTrue(ok)
            for path in ("/e/123", "/p/abc"):
                ok, why = p.check(f"https://example.com{path}")
                self.assertFalse(ok)
                self.assertIn("disallowed", why)

    def test_absent_policy_allows_but_denied_policy_blocks_everything(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            # 404 means the site publishes no rules (RFC 9309): nothing excluded.
            p = self._policy(tmp, "", state="absent", host="absent.example")
            self.assertTrue(p.check("https://absent.example/anything")[0])
        with tempfile.TemporaryDirectory() as tmp:
            # 401/403 on robots.txt itself means the whole host is off limits.
            p = self._policy(tmp, "", state="denied", host="denied.example")
            self.assertFalse(p.check("https://denied.example/")[0])
        with tempfile.TemporaryDirectory() as tmp:
            # Unreachable is NOT permission. Fail closed.
            p = self._policy(tmp, "", state="unreachable", host="down.example")
            ok, why = p.check("https://down.example/")
            self.assertFalse(ok)
            self.assertIn("not assuming permission", why)

    def test_published_crawl_delay_raises_the_throttle_floor(self):
        import tempfile
        from d2d.net import Fetcher, Recorder
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            f = Fetcher(root / "snapshots", Recorder("t"), mode="live")
            body = "User-agent: *\nCrawl-delay: 30\nDisallow:\n"
            (f.robots.cache_dir / "example.com.txt").write_text(body)
            import json
            from datetime import datetime, timezone
            (f.robots.cache_dir / "example.com.json").write_text(json.dumps(
                {"host": "example.com", "state": "parsed",
                 "fetched_at": datetime.now(timezone.utc).isoformat()}))
            self.assertEqual(f.robots.crawl_delay("https://example.com/x"), 30)

    def test_replay_reads_snapshots_without_any_policy_check(self):
        # Reading our own disk is not a request to the site. Replay must keep
        # working for a path the live policy would refuse.
        import tempfile
        from d2d.net import Fetcher, Recorder
        from d2d.model import SourceType
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            live = Fetcher(root / "snapshots", Recorder("t"), mode="live")
            url = "https://blocked.example/e/9"
            live._write_cache(url, b"<html>cached body</html>", 200, "text/html")
            (live.robots.cache_dir / "blocked.example.txt").write_text(
                "User-agent: *\nDisallow: /\n")
            import json
            from datetime import datetime, timezone
            (live.robots.cache_dir / "blocked.example.json").write_text(json.dumps(
                {"host": "blocked.example", "state": "parsed",
                 "fetched_at": datetime.now(timezone.utc).isoformat()}))
            self.assertFalse(live.robots.check(url)[0])
            rep = Fetcher(root / "snapshots", Recorder("t"), mode="replay")
            doc = rep.fetch(url, source_type=SourceType.VENDOR, step="s")
            self.assertTrue(doc.ok)
            self.assertIn("cached body", doc.text)

    def test_gate_sits_on_the_shared_fetch_path(self):
        # fetch_json must not be a side door around the gate.
        import inspect
        from d2d.net import Fetcher
        src = inspect.getsource(Fetcher.fetch_json)
        self.assertIn("self.fetch(", src)
        self.assertIn("robots.check", inspect.getsource(Fetcher.fetch))


class TestRobotsSoft404(unittest.TestCase):
    """A 200 carrying an HTML page is not a policy. Parsing it yields zero
    directives, which reads as allow-all -- so the defect fails OPEN, silently.

    Not hypothetical: investors.pepsico.com served a 112 KB HTML page for
    /robots.txt and the cache recorded state="parsed".
    """

    PEP_SHAPE = ('<!DOCTYPE html>\n<html lang="en">\n  <head>\n'
                 '    <meta charset="UTF-8" />\n    <title>Investor Relations'
                 '</title>\n  </head>\n  <body></body>\n</html>\n')

    def _seed(self, tmp, body, state="parsed", host="soft404.example", ctype=None):
        import json
        from datetime import datetime, timezone
        from d2d.robots import RobotsPolicy
        d = Path(tmp)
        (d / f"{host}.txt").write_text(body)
        meta = {"host": host, "state": state,
                "fetched_at": datetime.now(timezone.utc).isoformat()}
        if ctype:
            meta["content_type"] = ctype
        (d / f"{host}.json").write_text(json.dumps(meta))
        return RobotsPolicy(d, "CA-Evidence-Test/0.1 (test@example.com)")

    def test_cached_html_labelled_parsed_is_reclassified_on_load(self):
        # The stored label says parsed; the body says otherwise. The body wins,
        # so caches written before the fix are corrected without a refetch. An
        # unparseable policy is "unavailable" (RFC 9309): it excludes nothing.
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            p = self._seed(tmp, self.PEP_SHAPE)
            ok, why = p.check("https://soft404.example/news/dividend")
            self.assertTrue(ok)
            self.assertIn("not a policy", why)
            self.assertEqual(p.report()["soft404.example"]["state"], "not_a_policy")

    def test_genuine_policies_are_still_accepted(self):
        from d2d.robots import looks_like_policy
        for body in ("User-agent: *\nDisallow: /e/\n",
                     "User-agent: *\nDisallow:\n",
                     "Sitemap: https://x/sitemap.xml\n",
                     "",                       # empty = excludes nothing
                     "\n  \n",
                     "# just a comment\n# another\n"):
            self.assertTrue(looks_like_policy(body), repr(body))
        # A genuine file served with an odd content-type must not fail closed.
        self.assertTrue(looks_like_policy("User-agent: *\nDisallow: /a\n",
                                          "application/octet-stream"))
        self.assertTrue(looks_like_policy("User-agent: *\nDisallow: /a\n", None))

    def test_pages_and_prose_are_rejected(self):
        from d2d.robots import looks_like_policy
        for body in (self.PEP_SHAPE,
                     "<html><head></head><body>404</body></html>",
                     "  \ufeff<!doctype html><html></html>",
                     '{"error":"not found"}',
                     "Page Not Available\nPlease try again later."):
            self.assertFalse(looks_like_policy(body), repr(body))

    def test_html_content_type_does_not_override_a_clean_policy_body(self):
        # Many hosts serve a genuine robots.txt with text/html by mistake; the
        # body carries line-anchored directives and no markup, so it IS a policy.
        from d2d.robots import looks_like_policy
        self.assertTrue(looks_like_policy("User-agent: *\nDisallow:\n", "text/html"))
        # Positive evidence of a page in the body still wins over a stray
        # "Disallow:" quoted inside HTML markup.
        self.assertFalse(looks_like_policy(
            "<!doctype html><html><body>Disallow: /x</body></html>", "text/html"))
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            p = self._seed(tmp, "User-agent: *\nDisallow: /x\n", ctype="text/html; charset=utf-8")
            self.assertFalse(p.check("https://soft404.example/x")[0])
            self.assertTrue(p.check("https://soft404.example/ok")[0])

    def test_live_fetch_does_not_block_a_soft404_host(self):
        # An unparseable robots.txt is unavailable per RFC 9309, i.e. no
        # restrictions. The HTML body is never used as a policy; whether the
        # site's content is useful is decided later by the content filter.
        import tempfile
        from d2d.net import Fetcher, Recorder
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            f = Fetcher(root / "snapshots", Recorder("t"), mode="live")
            url = "https://soft404.example/press/dividend"
            (f.robots.cache_dir / "soft404.example.txt").write_text(self.PEP_SHAPE)
            import json
            from datetime import datetime, timezone
            (f.robots.cache_dir / "soft404.example.json").write_text(json.dumps(
                {"host": "soft404.example", "state": "parsed",
                 "fetched_at": datetime.now(timezone.utc).isoformat()}))
            ok, why = f.robots.check(url)
            self.assertTrue(ok)
            self.assertIn("not a policy", why)

    def test_replay_still_reads_a_snapshot_from_a_soft404_host(self):
        # The gate governs requests, not our own disk. Blocking replay here
        # would destroy the offline fixture for a host we already hold.
        import tempfile
        from d2d.net import Fetcher, Recorder
        from d2d.model import SourceType
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            live = Fetcher(root / "snapshots", Recorder("t"), mode="live")
            url = "https://soft404.example/press/dividend"
            live._write_cache(url, b"<html>held snapshot</html>", 200, "text/html")
            (live.robots.cache_dir / "soft404.example.txt").write_text(self.PEP_SHAPE)
            import json
            from datetime import datetime, timezone
            (live.robots.cache_dir / "soft404.example.json").write_text(json.dumps(
                {"host": "soft404.example", "state": "parsed",
                 "fetched_at": datetime.now(timezone.utc).isoformat()}))
            rep = Fetcher(root / "snapshots", Recorder("t"), mode="replay")
            doc = rep.fetch(url, source_type=SourceType.ISSUER, step="s")
            self.assertTrue(doc.ok)
            self.assertIn("held snapshot", doc.text)


class TestNegatedAndHistoricalContext(unittest.TestCase):
    """A pending-declaration phrase in a withdrawn or closed aside must not
    block a genuine declaration sitting next to it -- and must still block when
    it is the only statement there is."""

    DECL = ("Apple's board of directors has declared a cash dividend of $0.27 per "
            "share of the Company's common stock. The dividend is payable on "
            "November 16, 2026, to shareholders of record as of the close of "
            "business on November 12, 2026.")
    HIST = "Shareholders last year rejected a proposed dividend of $0.50."
    NEG = "The Company no longer expects to declare a special dividend."

    def _shapes(self, text):
        from d2d.extract import event_shape_flags
        return [f["shape"] for f in event_shape_flags(text)]

    def test_closed_aside_does_not_block_a_real_declaration(self):
        self.assertEqual(self._shapes(self.DECL + " " + self.HIST), [])

    def test_withdrawn_aside_does_not_block_a_real_declaration(self):
        self.assertEqual(self._shapes(self.DECL + " " + self.NEG), [])

    def test_order_does_not_matter(self):
        self.assertEqual(self._shapes(self.HIST + " " + self.DECL), [])

    def test_withdrawn_alone_still_blocks(self):
        # Suppression is gated on a final declaration existing. Without one,
        # "no longer expects to declare" is the whole story and must not pass.
        self.assertIn("NON_FINAL_DECLARATION", self._shapes(
            "The Company no longer expects to declare a special dividend of "
            "$1.00 per share."))

    def test_failed_vote_alone_still_blocks(self):
        self.assertIn("NON_FINAL_DECLARATION", self._shapes(self.HIST))

    def test_previously_is_not_a_qualifier(self):
        # "previously proposed" with a future vote is still pending. Bare
        # "previously" must never be treated as a closed historical reference.
        self.assertIn("NON_FINAL_DECLARATION", self._shapes(
            "The board previously proposed a dividend of $0.50 and will submit "
            "it for shareholder approval next month."))

    def test_unnegated_expectation_still_blocks(self):
        self.assertIn("NON_FINAL_DECLARATION", self._shapes(
            "The Company expects to declare a special dividend of $1.00 per "
            "share in December 2026."))

    def test_suppression_never_creates_a_value(self):
        # The shape sentinel is a blocker, not an extractor. Relaxing it must
        # not change a single extracted number.
        from d2d.extract import extract_dividend_fields
        plain = {e.field_name: e.value for e in extract_dividend_fields(self.DECL)}
        with_aside = {e.field_name: e.value
                      for e in extract_dividend_fields(self.DECL + " " + self.HIST)}
        self.assertEqual(plain["distribution_amount"],
                         with_aside["distribution_amount"])


class TestRealOnlyConfidenceBound(unittest.TestCase):
    def test_constructed_releases_must_not_tighten_the_bound(self):
        # Pooling constructed releases into n makes the bound look better while
        # adding no information about the real world. 12 pooled vs 10 real.
        pooled = round(100.0 * (1.0 - 0.05 ** (1.0 / 12)), 2)
        real = round(100.0 * (1.0 - 0.05 ** (1.0 / 10)), 2)
        self.assertEqual(pooled, 22.09)
        self.assertEqual(real, 25.89)
        self.assertGreater(real, pooled)

    def test_real_bound_is_reported_separately(self):
        from d2d import evaluate
        import inspect
        src = inspect.getsource(evaluate.metrics)
        self.assertIn("false_verification_real_upper95_pct", src)
        self.assertIn("verified_real", src)

    def test_review_import_rejects_unusable_signoffs(self):
        import inspect
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            "ca_evidence_cli", Path(__file__).resolve().parents[1] / "cli.py")
        cli = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cli)
        src = inspect.getsource(cli._review_import)
        # A verdict with no reason is not an audit trail.
        self.assertIn("empty human_note", src)
        # A constructed expectation must not be silently relabelled as human.
        self.assertIn("constructed case", src)
        self.assertIn('valid = {"VERIFIED", "INDICATIVE", "BLOCKED"}', src)


class TestDisplayRanking(unittest.TestCase):
    """Ordering matched documents is a display decision, not an adjudication."""

    def _doc(self, url, form, items, pub, st=None, text=""):
        from d2d.model import SourceDocument, SourceType
        return SourceDocument(
            doc_id=url, url=url, source_type=st or SourceType.REGULATOR,
            fetched_at=pub, http_status=200, ok=True, published_at=pub,
            form=form, items=items, text=text)

    DECL = ("The board has declared a dividend of $0.27 per share, payable on "
            "November 16, 2026 to holders of record on November 12, 2026.")
    PEND = ("The board proposed a dividend of $0.27 per share, payable on "
            "November 16, 2026 to holders of record on November 12, 2026.")

    def _rank(self, d):
        from d2d.provenance import display_rank
        from d2d.verify import _states_final_declaration
        return display_rank(d, final=_states_final_declaration(d))

    def test_amendment_outranks_the_original_it_corrects(self):
        orig = self._doc("a", "8-K", "8.01", "2026-10-01", text=self.DECL)
        amd = self._doc("b", "8-K/A", "8.01", "2026-10-05", text=self.DECL)
        self.assertGreater(self._rank(amd), self._rank(orig))

    def test_furnished_is_not_equal_to_filed(self):
        # Both are "regulator". Ranking on publisher alone called them equal.
        filed = self._doc("a", "8-K", "8.01", "2026-10-01", text=self.DECL)
        furn = self._doc("b", "8-K", "7.01", "2026-10-09", text=self.DECL)
        self.assertGreater(self._rank(filed), self._rank(furn))

    def test_non_final_outranked_even_when_newer(self):
        final = self._doc("a", "8-K", "8.01", "2026-10-01", text=self.DECL)
        pend = self._doc("b", "8-K", "8.01", "2026-10-22", text=self.PEND)
        self.assertGreater(self._rank(final), self._rank(pend))

    def test_later_publication_wins_when_all_else_equal(self):
        early = self._doc("a", "8-K", "8.01", "2026-10-01", text=self.DECL)
        late = self._doc("b", "8-K", "8.01", "2026-10-08", text=self.DECL)
        self.assertGreater(self._rank(late), self._rank(early))

    def test_ranking_does_not_touch_adjudication(self):
        # The sort must not be able to prefer a convenient value: conflict
        # detection compares every evidenced value, not just the first.
        import inspect
        from d2d import verify
        src = inspect.getsource(verify.verify)
        self.assertIn("Display order only", src)
        self.assertIn("for e in evs", src.replace("for ev in evs", "for e in evs"))


class TestAttestationNaming(unittest.TestCase):
    def test_machine_label_is_not_spelled_like_a_review(self):
        from d2d.evaluate import MACHINE_LABELS, HUMAN_LABELS, LABELLED_LABELS
        self.assertEqual(MACHINE_LABELS[0], "machine_attestation")
        # Whatever it is called, it must never enter the manual-review metric.
        for m in MACHINE_LABELS:
            self.assertNotIn(m, LABELLED_LABELS)
            self.assertNotIn(m, HUMAN_LABELS)

    def test_legacy_spelling_still_reads(self):
        # Older artifacts on disk carry the old name. Reading them must not
        # silently reclassify a machine attestation as unlabelled.
        from d2d.evaluate import _attested, _human
        r = {"ground_truth": {"label_source": "agent_review"}}
        self.assertTrue(_attested(r))
        self.assertFalse(_human(r))


class TestQualifiedAmountPhrasings(unittest.TestCase):
    """Verbatim sentences from real filings where the amount did not sit right
    after the word "dividend". Both produced SUPPORTED dates next to a MISSING
    amount, because the date regexes are independent of the amount regex."""

    EMR = ("Emerson also declared a 7% quarterly cash dividend increase to "
           "$0.595 per share of common stock payable December 10, 2026 to "
           "stockholders of record November 13, 2026.")
    PAYX = ("The Board of Directors of Paychex, Inc. (Nasdaq: PAYX) declared a "
            "regular quarterly cash dividend on Paychex common stock of $1.19 "
            "per share, payable on November 25, 2026, to shareholders of record "
            "as of October 26, 2026.")
    NUE = ("In September 2026, Nucor's Board of Directors declared a quarterly "
           "cash dividend on Nucor's common stock of $0.56 per share, payable "
           "on November 10, 2026 to stockholders of record on September 30, 2026.")

    def _got(self, text):
        return {e.field_name: e.value for e in extract_dividend_fields(text)}

    def test_increase_without_a_prior_rate(self):
        # "increase to X" with no "from Y" quoted. Requiring "from" lost it.
        g = self._got(self.EMR)
        self.assertEqual(g["distribution_amount"], Decimal("0.595"))
        self.assertEqual(str(g["pay_date"]), "2026-12-10")
        self.assertEqual(str(g["record_date"]), "2026-11-13")

    def test_security_named_between_dividend_and_amount(self):
        g = self._got(self.PAYX)
        self.assertEqual(g["distribution_amount"], Decimal("1.19"))
        self.assertEqual(str(g["pay_date"]), "2026-11-25")

    def test_same_construction_on_a_second_issuer(self):
        g = self._got(self.NUE)
        self.assertEqual(g["distribution_amount"], Decimal("0.56"))

    def test_declaration_window_opens_for_these_phrasings(self):
        from d2d.extract import declaration_windows
        for t in (self.EMR, self.PAYX, self.NUE):
            self.assertGreaterEqual(len(declaration_windows(t)), 1)

    def test_percentage_increase_is_not_taken_as_the_amount(self):
        # "a 7% ... increase" must never yield 7 as the per-share distribution.
        self.assertNotEqual(self._got(self.EMR)["distribution_amount"], Decimal("7"))

    def test_paid_dividends_are_still_not_a_declaration_anchor(self):
        # Paychex's cash-flow line carries the same number. It must not acquire
        # a date anchor it does not have.
        g = self._got("For the first quarter. Paid dividends of $1.19 per share "
                      "totaling $424.1 million.")
        self.assertNotIn("pay_date", g)
        self.assertNotIn("record_date", g)

    def test_zero_extraction_documents_are_recorded(self):
        # The blind spot that made this bug hard to find: an authoritative page
        # that yielded nothing used to disappear without a diagnostic trace.
        import inspect
        from d2d import verify
        src = inspect.getsource(verify.verify)
        self.assertIn("no_extraction_docs", src)

    # Real IR pages carry a long navigation block; the declaration sits far
    # below it. Reproduce that distance rather than pasting the two together.
    _NAV = ("Financial Info Overview Financial Results Annual Reports & Proxies "
            "Income Statement Balance Sheet Cash Flow Stock Data Quote Charts "
            "Historical Data Stock Split History Investors Choice Dividend "
            "History Analyst Coverage SEC Filings Overview All SEC Filings "
            "Annual Reports Quarterly Reports Section 16 Filings Insider "
            "Transactions Corporate Governance Board of Directors Committee "
            "Composition Governance Documents Contacts Email Alerts RSS Feeds "
            "Investor Kit Request Printed Materials Frequently Asked Questions ")

    def test_nav_menu_does_not_classify_the_event(self):
        # Paychex's IR navigation carries a "Stock Split History" link. Reading
        # it as the event refused ex-date derivation and blocked a case whose
        # four other fields were all supported.
        kind, flags = classify_event(self._NAV + self.PAYX)
        self.assertEqual(kind, "CASH_DISTRIBUTION")
        self.assertNotIn("STOCK_DISTRIBUTION", flags)

    def test_known_limit_chrome_inside_the_window_still_fires(self):
        # The anchor is a +/-420 character window, not a parsed DOM. Chrome that
        # sits immediately next to the amount is still read. Recorded as a
        # limitation, not hidden: a page that interleaves navigation with the
        # declaration would still be misclassified.
        _, flags = classify_event("Stock Split History. " + self.PAYX)
        self.assertIn("STOCK_DISTRIBUTION", flags)

    def test_stock_only_document_keeps_its_flag(self):
        # No cash amount means no window to anchor on. The whole text is then
        # scanned, so a stock distribution cannot lose its flag by quoting no
        # cash figure.
        kind, flags = classify_event(
            "The Board declared a stock dividend of 5% payable in shares.")
        self.assertIn("STOCK_DISTRIBUTION", flags)

    def test_historical_tax_statistic_is_not_this_event(self):
        # Realty Income: "33.6% of distributions made in 2025 were classified
        # as a return of capital". A prior-year tax statistic, not this payout.
        text = (self.PAYX + " " + self._NAV + " Approximately 33.6% of the "
                "distributions to our common stockholders, made or deemed to "
                "have been made in 2025, were classified as a return of capital "
                "for federal income tax purposes.")
        self.assertNotIn("RETURN_OF_CAPITAL", classify_event(text)[1])

    def test_classification_agrees_with_what_can_be_extracted(self):
        # has_cash_amount used a raw regex while extraction used the annualised
        # filter, so the two could disagree about the same document.
        for t in (self.EMR, self.PAYX, self.NUE):
            kind, _ = classify_event(t)
            got = {e.field_name for e in extract_dividend_fields(t)}
            self.assertEqual(kind, "CASH_DISTRIBUTION")
            self.assertIn("distribution_amount", got)


class TestReportConsistency(unittest.TestCase):
    """Guards against the report contradicting itself or the changelog."""

    def test_cost_metrics_use_the_scored_denominator(self):
        # 1026/68 = 15.09, not 1026/45. Coverage, retrieval and latency are
        # computed over every scored case, not the labelled subset.
        import inspect
        from d2d import evaluate
        src = inspect.getsource(evaluate.markdown_report)
        self.assertIn('SAMPLE = f"scored cases ({n_case})"', src)
        for key in ("retrieval_attempts_mean", "retrieval_attempts_total",
                    "modeled_live_ms_p95", "complete_field_coverage_pct"):
            self.assertIn(f'"{key}": SAMPLE', src)

    def test_round_trip_of_the_published_mean(self):
        self.assertEqual(round(1026 / 68, 2), 15.09)
        self.assertEqual(round(862 / 68, 2), 12.68)
        self.assertNotEqual(round(1026 / 45, 2), 15.09)

    def test_regressions_are_computed_not_cherry_picked(self):
        from d2d.evaluate import _DIRECTIONAL
        keys = {k for k, _, _ in _DIRECTIONAL}
        # The tail metrics the average hides must be in the sweep.
        for k in ("modeled_live_ms_p95", "elapsed_ms_p95",
                  "retrieval_attempts_mean"):
            self.assertIn(k, keys)

    def test_fresh_split_is_no_longer_claimed_pristine(self):
        import inspect
        from d2d import evaluate
        src = inspect.getsource(evaluate.markdown_report)
        self.assertNotIn("no rule was changed after it was fetched", src)
        self.assertNotIn("never used in development", src)

    def test_constructed_cases_cannot_enter_the_signoff_priorities(self):
        # The import step refuses to relabel a constructed case, so queueing one
        # for human sign-off would contradict the acceptance rule.
        import csv
        p = Path(__file__).resolve().parents[1] / "runs" / "review_queue.csv"
        if not p.exists():
            self.skipTest("run `cli.py review --export` first")
        with p.open(newline="", encoding="utf-8") as review_queue:
            rows = list(csv.DictReader(review_queue))
        bad = [r["case_id"] for r in rows
               if r["priority"] in ("1", "2")
               and r["current_label"] == "constructed"]
        self.assertEqual(bad, [])

    def test_machine_attestation_terminology_is_uniform(self):
        import inspect
        from d2d import evaluate
        src = inspect.getsource(evaluate)
        self.assertNotIn("Agent-attested", src)
        self.assertNotIn("agent_attested", src)


class TestFreezeAndConsistency(unittest.TestCase):
    def _cli(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            "ca_evidence_cli2", Path(__file__).resolve().parents[1] / "cli.py")
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        return m

    def test_consistency_checker_covers_values_and_denominators(self):
        cli = self._cli()
        import inspect
        src = inspect.getsource(cli.cmd_consistency)
        self.assertIn("denominator", src)
        self.assertIn("raise SystemExit(1)", src)
        # Every headline row must be mapped, or a drifted row goes unchecked.
        self.assertGreaterEqual(len(cli._CONSISTENCY_ROWS), 12)

    def test_number_parser_handles_bold_percent_and_thousands(self):
        cli = self._cli()
        self.assertEqual(cli._first_num("**52.17% (12)**"), 52.17)
        self.assertEqual(cli._first_num("1,026"), 1026.0)
        self.assertEqual(cli._first_num("12600 ms"), 12600.0)
        self.assertIsNone(cli._first_num("—"))

    def test_freeze_records_limitations_not_only_successes(self):
        p = Path(__file__).resolve().parents[1] / "runs" / "freeze-v3.1.json"
        if not p.exists():
            self.skipTest("run `cli.py freeze` first")
        import json
        d = json.loads(p.read_text())
        self.assertEqual(d["third_party_dependencies"], [])
        self.assertEqual(d["data"]["snapshot_count"], 841)
        lim = " ".join(d["known_limitations"])
        self.assertIn("human_reviewed_cases = 0", lim)
        self.assertIn("NOT routing improvement", lim)
        self.assertIn("data usage rights unconfirmed", lim)

    def test_shared_extractor_gain_is_not_claimed_as_routing(self):
        # The fix lives in the shared kernel, so baseline rises too. The
        # routing-attributable figure is the difference, not the level.
        p = Path(__file__).resolve().parents[1] / "runs" / "comparison.json"
        if not p.exists():
            self.skipTest("run `cli.py eval` first")
        import json
        a = json.loads(p.read_text())["all"]
        gap = round(a["candidate"]["real_payer_verified_pct"]
                    - a["baseline"]["real_payer_verified_pct"], 2)
        self.assertEqual(gap, 30.43)
        self.assertLess(gap, a["candidate"]["real_payer_verified_pct"])


class GroundingTolerance(unittest.TestCase):
    """Formatting differences must not fail a real quote; fabrication still must."""

    TEXT = ("The board declared a dividend of $0.32 per share to shareholders "
            "of record on December 4, 2026.")

    def test_formatting_differences_still_ground(self):
        from d2d.ai.schema import _normalized_span
        for quote in ("dividend of $0.32 per share",
                      "dividend of  $0.32  per share",
                      "dividend of&nbsp;$0.32 per share",
                      "dividend of\n$0.32\r\nper share"):
            self.assertIsNotNone(_normalized_span(self.TEXT, quote), repr(quote))

    def test_fabricated_or_reworded_quotes_are_rejected(self):
        from d2d.ai.schema import _normalized_span
        for quote in ("dividend of $0.99 per share",
                      "declared a payout of $0.32 per share",
                      ""):
            self.assertIsNone(_normalized_span(self.TEXT, quote), repr(quote))

class SecDocumentRelevanceTests(unittest.TestCase):
    def test_non_dividend_exhibits_are_skipped(self):
        from d2d.sources.sec import score_document
        for name in ("a10-kexhibit101309262026.htm", "a10-kexhibit21109262026.htm",
                     "a10-kexhibit4109262026.htm", "ef20085077_ex1-1.htm",
                     "ef20085077_ex4-1.htm", "ef20085077_ex5-1.htm"):
            self.assertLess(score_document(name, "aapl-20260926.htm"), 0, name)
        self.assertLess(score_document("a10-kexhibit21109262026.htm", None), 0)

    def test_primary_and_ex99_still_selected(self):
        from d2d.sources.sec import score_document
        self.assertGreater(score_document("a8-kex991q4202609262026.htm", "aapl-20261102.htm"), 0)
        self.assertGreater(score_document("livef8k3q26991.htm", None), 0)
        self.assertGreater(score_document("aapl-20260926.htm", "aapl-20260926.htm"), 0)
        self.assertGreater(score_document("exhibit991.htm", None), 0)
