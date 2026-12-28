import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from tools import build_daily_webapp
from d2d.ca_field_registry import SCHEMA_VERSION as CA_SCHEMA_VERSION
from tools.run_ca_daily_batch import (
    _config_hash,
    _event_record,
    select_web_search_tickers,
    _has_trusted_daily_source,
    _is_substantive_prediction,
    _upcoming_dates,
    build_snapshot,
    is_us_market_holiday,
    latest_us_session,
)
from tools.run_ca_blind_agent import _daily_capture_doc_trusted


def _pred(amount="0.50", ex="2026-10-29", status="PRESENT", action="REGULAR_CASH_DIVIDEND"):
    return {
        "action_type": action,
        "case_state": "awaiting_event_signoff",
        "confidence": {"level": "HIGH"},
        "direct_evidence": True,
        "fields": {"amount_per_share": amount, "ex_date": ex, "currency": "USD", "status": "announced"},
        "field_status": {k: status for k in ("amount_per_share", "ex_date", "currency", "status")},
        "quotes": {"amount_per_share": "$0.50 per share"},
        "sources": [{"url": "https://www.sec.gov/example", "form": "8-K", "filed": "2026-10-22"}],
        "issues": [],
    }


class DailySessionTests(unittest.TestCase):
    def test_latest_us_session_after_close_and_before_close(self):
        et = ZoneInfo("America/New_York")
        after = datetime(2026, 12, 24, 16, 30, tzinfo=et)
        self.assertEqual(latest_us_session(after).isoformat(), "2026-12-24")
        before = datetime(2026, 12, 24, 15, 30, tzinfo=et)
        self.assertEqual(latest_us_session(before).isoformat(), "2026-12-23")
        sunday = datetime(2026, 12, 27, 12, 0, tzinfo=et)
        # 2026-12-25 is a US market holiday (Christmas) and the 26th is a weekend.
        self.assertEqual(latest_us_session(sunday).isoformat(), "2026-12-24")

    def test_us_market_holidays(self):
        for iso in ("2026-01-01", "2026-01-19", "2026-02-16", "2026-04-03", "2026-05-25",
                    "2026-06-19", "2026-07-03", "2026-09-07", "2026-11-26", "2026-12-25"):
            self.assertTrue(is_us_market_holiday(__import__("datetime").date.fromisoformat(iso)), iso)
        self.assertFalse(is_us_market_holiday(__import__("datetime").date(2026, 12, 24)))

    def test_event_record_primary_and_upcoming(self):
        e = _event_record(_pred(), "TEST", "2026-10-22")
        self.assertEqual(e["event_key"], "TEST|REGULAR_CASH_DIVIDEND|2026-10-22")
        self.assertEqual(e["announcement_date"], "2026-10-22")
        self.assertEqual(e["status"], "AWAITING_SIGNOFF")
        self.assertEqual(e["confidence"], "HIGH")
        self.assertEqual(e["upcoming"][0]["field"], "ex_date")
        self.assertEqual(e["upcoming"][0]["days_from_session"], 7)
        self.assertEqual(_upcoming_dates({"ex_date": "2027-05-01"}, "2026-10-22"), [])

    def test_substantive_gate_suppresses_navigation_page_predictions(self):
        self.assertTrue(_is_substantive_prediction(_pred()))
        nav = {"action_type": "STOCK_SPLIT_REVERSE", "fields": {"split_ratio": "None", "ex_date": "None"},
               "field_status": {"split_ratio": "NOT_DISCLOSED_AT_ANNOUNCEMENT", "ex_date": "NOT_DISCLOSED_AT_ANNOUNCEMENT"}}
        self.assertFalse(_is_substantive_prediction(nav))
        sparse_merger = {"action_type": "MERGER_AND_ACQUISITION",
                         "fields": {"target_identity": "Target Inc.", "event_dates": {"announcement_date": "2026-12-24"}},
                         "field_status": {"target_identity": "PRESENT"}}
        self.assertTrue(_is_substantive_prediction(sparse_merger))

    def test_snapshot_sample_and_changes(self):
        e = _event_record(_pred(), "TEST", "2026-10-22")
        prev = {"events": [dict(e, fields=dict(e["fields"], amount_per_share="0.40"), field_status=dict(e["field_status"]), change="NEW", first_seen="2026-10-21")]}
        prev["events"][0]["fields"]["amount_per_share"] = "0.40"
        snap = build_snapshot("2026-10-22", ["TEST"], [{"ticker": "TEST", "status": "COMPLETED"}],
                              [e], prev, basket_id="b", started_at="x", selected_count=1, pool_count=218)
        self.assertEqual(snap["status"], "SAMPLE")
        self.assertEqual(snap["summary"]["pool"], 218)
        self.assertEqual(e["change"], "UPDATED")

    def test_build_daily_webapp_history(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "ca-daily"
            for day in ("2026-10-21", "2026-10-22"):
                d = build_snapshot(day, ["TEST"], [{"ticker": "TEST", "status": "COMPLETED"}], [],
                                   None, basket_id="b", started_at="x", selected_count=1, pool_count=1)
                (root / day).mkdir(parents=True)
                (root / day / "summary.json").write_text(json.dumps(d), encoding="utf-8")
            data = build_daily_webapp.build(root)
            self.assertEqual(data["latest_session"], "2026-10-22")
            self.assertEqual([h["us_session_date"] for h in data["history"]], ["2026-10-22", "2026-10-21"])
            self.assertIn("2026-10-22", data["snapshots"])


    def test_web_search_candidate_gate_rotation_and_priority(self):
        pool = [f"T{i:02d}" for i in range(10)]
        chosen = select_web_search_tickers(pool, "2026-12-01", 3, priority=["T05", "T07"])
        self.assertEqual(chosen[:2], ["T05", "T07"])
        self.assertEqual(len(chosen), 3)
        self.assertEqual(len(set(chosen)), 3)
        self.assertEqual(select_web_search_tickers(pool, "2026-12-01", 0), pool)
        self.assertEqual(select_web_search_tickers(pool, "2026-12-01", 999), pool)
        seen = set()
        from datetime import date, timedelta
        for i in range(10):
            seen.update(select_web_search_tickers(pool, (date(2026, 12, 1) + timedelta(days=i)).isoformat(), 3))
        self.assertEqual(seen, set(pool))

    def test_runtime_web_search_budget_defaults(self):
        root = Path(__file__).resolve().parents[1]
        runtime = json.loads((root / "config/ca-daily-us-218-v1/runtime.json").read_text(encoding="utf-8"))
        budget = runtime["web_search_budget"]
        self.assertEqual(budget["max_tickers_per_run"], 24)
        self.assertEqual(budget["max_tokens_per_run"], 1440000)
        self.assertEqual(budget["max_searches_per_ticker"], 3)
        self.assertEqual(budget["rotation"], "session_ordinal")

    def test_snapshot_provenance_and_config_hash(self):
        snapshot = build_snapshot(
            "2026-10-22", ["AAA"], [], [], None, basket_id="x",
            started_at="2026-10-22T00:00:00Z", selected_count=1, pool_count=1,
            provenance={"config_hash": "abc", "pipeline_version": "ca-daily-watch-v1"},
        )
        self.assertEqual(snapshot["provenance"]["schema_version"], CA_SCHEMA_VERSION)
        self.assertEqual(snapshot["provenance"]["config_hash"], "abc")
        self.assertEqual(snapshot["provenance"]["pipeline_version"], "ca-daily-watch-v1")
        policy = {"issuers": {"AAA": {"cik": "1"}}}
        runtime = {"budgets": {"max_model_calls": 8}, "web_search_default": True}
        h1 = _config_hash(policy, runtime)
        self.assertEqual(h1, _config_hash(policy, dict(runtime)))
        self.assertNotEqual(h1, _config_hash(policy, {**runtime, "web_search_default": False}))

    def test_daily_webapp_assets_consistent(self):
        root = Path(__file__).resolve().parents[1]
        data = json.loads((root / "webapp/daily_data.json").read_text(encoding="utf-8"))
        raw = (root / "webapp/daily_data.js").read_text(encoding="utf-8").strip()
        payload = json.loads(raw.split("=", 1)[1].rstrip(";"))
        self.assertEqual(payload, data)
        index = (root / "webapp/index.html").read_text(encoding="utf-8")
        self.assertIn("daily.html", index)
        page = (root / "webapp/daily.html").read_text(encoding="utf-8")
        self.assertIn("daily_data.js", page)
        self.assertIn("daily.js", page)
        self.assertIn("daily-scroll-tools", page)
        self.assertIn("daily.js?v=simplicity2", page)
        for header in ("Ticker", "CA type", "Announcement", "Ex-date / Event", "Record", "Pay",
                       "Amount / Term", "Currency", "Status", "Conf.", "Details"):
            self.assertIn(header, page)
        for label in ("CA events detected", "Basket", "Result", "Detected events", "Upcoming reminders", "Ticker pool", "Latest CA"):
            self.assertIn(label, page)
        self.assertNotIn("GT-FREE", page)
        self.assertNotIn("evidence-bound", page)
        self.assertNotIn("Primary ·", page)
        self.assertNotIn("Trading desk", page)
        self.assertNotIn("Lookforward", page)
        self.assertNotIn(">Method<", page)
        self.assertIn("guide.html", page)
        self.assertIn("guide.html", index)
        self.assertIn('src="ubs-logo.svg"', page)
        self.assertIn('alt="UBS"', page)
        self.assertIn("<title>UBS · US Daily Watch</title>", page)
        self.assertIn('src="ubs-logo.svg"', index)
        self.assertIn("<title>UBS · Corporate Actions Evidence</title>", index)
        self.assertTrue((root / "webapp/ubs-logo.svg").exists())
        self.assertIn(".brand-logo", (root / "webapp/styles.css").read_text(encoding="utf-8"))
        guide = (root / "webapp/guide.html").read_text(encoding="utf-8")
        self.assertIn("How to read US Daily Watch", guide)
        self.assertIn("What this tool does", guide)
        self.assertIn("Ticker + US session date", guide)
        self.assertIn("How to review an event", guide)
        self.assertIn("Present", guide)
        self.assertIn("Derived", guide)
        self.assertIn("ubs-logo.svg", guide)
        js = (root / "webapp/daily.js").read_text(encoding="utf-8")
        self.assertIn("wireTableScroll", js)
        self.assertIn("event.shiftKey", js)
        for token in ("date-cell", 'class="expand"', "function amountTerm", "function eventDate", "function renderSummary",
                      "function eventReview", "function reviewPanelHtml", "function wireReviewForms",
                      "function renderPool", "reminder-day", "data-review", "data-reopen"):
            self.assertIn(token, js)
        self.assertNotIn("keyFields", js)
        self.assertNotIn("renderDesk", js)


    def test_daily_source_trust_rejects_web_selected_old_sec(self):
        p = {"sources": [{"url": "https://www.sec.gov/Archives/edgar/data/1/000110465926134335/x.htm"}]}
        self.assertFalse(_has_trusted_daily_source(p, set(), "2026-12-24", "WEB_SEARCH"))
        self.assertTrue(_has_trusted_daily_source(p, set(), "2026-12-24", "SEC_FILINGS"))
        generic = {"sources": [{"url": "https://investor.x.com/shareholder-information/dividends"}]}
        self.assertFalse(_has_trusted_daily_source(generic, {"https://investor.x.com/shareholder-information/dividends"}, "2026-12-24", "ISSUER_IR"))
        press = {"sources": [{"url": "https://www.prnewswire.com/news-releases/x-123.html"}]}
        self.assertTrue(_has_trusted_daily_source(press, {"https://www.prnewswire.com/news-releases/x-123.html"}, "2026-12-24", "WEB_SEARCH"))

    def test_daily_capture_doc_trust(self):
        self.assertFalse(_daily_capture_doc_trusted({"form": "ISSUER_IR", "filed_basis": "anchor_fallback", "url": "https://x.com/news"}))
        self.assertFalse(_daily_capture_doc_trusted({"form": "ISSUER_IR", "filed_basis": "document_date", "url": "https://investor.x.com/shareholder-information/dividends"}))
        self.assertTrue(_daily_capture_doc_trusted({"form": "ISSUER_IR", "filed_basis": "document_date", "url": "https://x.com/news/2026-10-22-release"}))
        self.assertTrue(_daily_capture_doc_trusted({"form": "ISSUER_Q4", "filed_basis": "document_date", "url": "https://x.com/news/release"}))


if __name__ == "__main__":
    unittest.main()
