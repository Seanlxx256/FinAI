import json
import tempfile
import unittest
from pathlib import Path

from tools.build_ca_daily_ledger import build_ledger, write_ledger
from tools import build_daily_webapp


def _snap(day, events, *, model_id="model-a", web_search=False, config_hash="h1"):
    d = {
        "schema_version": "ca-daily-watch-v1",
        "basket_id": "test-basket",
        "us_session_date": day,
        "generated_at": f"{day}T00:00:00Z",
        "status": "COMPLETE",
        "summary": {"raw_predictions": len(events)},
        "events": events,
        "model": {"model_id": model_id, "web_search": web_search, "model_mode": "required"},
    }
    if config_hash is not None:
        d["provenance"] = {"schema_version": "ca-field-registry-v1", "config_hash": config_hash}
    return d


def _event(key, ticker, amount, announcement=None):
    return {
        "event_key": key,
        "ticker": ticker,
        "action_type": "REGULAR_CASH_DIVIDEND",
        "announcement_date": announcement or ticker,
        "fields": {"amount_per_share": amount, "currency": "USD"},
        "field_status": {"amount_per_share": "PRESENT", "currency": "PRESENT"},
        "sources": [{"url": "https://example.test/x"}],
        "change": "NEW",
    }


class CADailyLedgerTests(unittest.TestCase):
    def _write(self, root, snapshots):
        for s in snapshots:
            p = root / s["us_session_date"] / "summary.json"
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(json.dumps(s), encoding="utf-8")

    def test_versions_first_last_and_changes(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            a1 = _event("AAA|DIV|2026-12-01", "AAA", "0.50", "2026-12-01")
            b1 = _event("BBB|DIV|2026-12-02", "BBB", "0.25", "2026-12-02")
            a2 = _event("AAA|DIV|2026-12-01", "AAA", "0.60", "2026-12-01")
            a3 = _event("AAA|DIV|2026-12-01", "AAA", "0.60", "2026-12-01")
            self._write(root, [
                _snap("2026-12-01", [a1]),
                _snap("2026-12-02", [b1, a2]),
                _snap("2026-12-03", [a3]),
            ])
            ledger = build_ledger(root, generated_at="2026-12-03T00:00:00Z")
            self.assertEqual(ledger["schema_version"], "ca-daily-ledger-v1")
            self.assertEqual(ledger["coverage"]["session_count"], 3)
            self.assertEqual(ledger["coverage"]["observation_count"], 4)
            self.assertEqual(ledger["coverage"]["event_count"], 2)
            self.assertEqual(ledger["coverage"]["versioned_event_count"], 1)
            ev = {e["event_key"]: e for e in ledger["events"]}["AAA|DIV|2026-12-01"]
            self.assertEqual(ev["first_observed_session"], "2026-12-01")
            self.assertEqual(ev["last_observed_session"], "2026-12-03")
            self.assertEqual([v["change"] for v in ev["versions"]], ["NEW", "UPDATED", "UNCHANGED"])
            self.assertEqual(ev["versions"][0]["version"], 1)
            self.assertEqual(ev["current_version"], 3)
            self.assertEqual(len(ledger["observations"]), 4)
            self.assertEqual(ledger["observations"][0]["observation_id"],
                             "2026-12-01::AAA|DIV|2026-12-01")

    def test_model_or_config_change_is_flagged(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            a = _event("AAA|DIV|2026-12-01", "AAA", "0.50", "2026-12-01")
            self._write(root, [
                _snap("2026-12-01", [a], model_id="model-a", config_hash="h1"),
                _snap("2026-12-02", [dict(a)], model_id="model-b", config_hash="h2"),
            ])
            ledger = build_ledger(root, generated_at="fixed")
            warnings = {w["type"] for w in ledger["warnings"]}
            self.assertIn("run_config_changed", warnings)
            self.assertIn("changed_run_config_observation", warnings)
            versions = ledger["events"][0]["versions"]
            self.assertEqual(versions[1]["comparability"], "changed_run_config")
            self.assertEqual(versions[1]["change"], "UNCHANGED")

    def test_legacy_snapshot_without_provenance_warns_but_builds(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            a = _event("AAA|DIV|2026-12-01", "AAA", "0.50", "2026-12-01")
            self._write(root, [_snap("2026-12-01", [a], config_hash=None)])
            ledger = build_ledger(root, generated_at="fixed")
            self.assertFalse(ledger["sessions"][0]["provenance_complete"])
            self.assertTrue(any(w["type"] == "incomplete_provenance" for w in ledger["warnings"]))
            self.assertEqual(ledger["coverage"]["event_count"], 1)

    def test_webapp_exposes_compact_ledger_summary(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            a = _event("AAA|DIV|2026-12-01", "AAA", "0.50", "2026-12-01")
            self._write(root, [_snap("2026-12-01", [a])])
            write_ledger(root)
            data = build_daily_webapp.build(root)
            summary = data["ledger_summary"]
            self.assertEqual(summary["schema_version"], "ca-daily-ledger-v1")
            self.assertEqual(summary["coverage"]["event_count"], 1)
            self.assertIn("warning_count", summary)

    def test_write_ledger_is_atomic_and_serialisable(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            a = _event("AAA|DIV|2026-12-01", "AAA", "0.50", "2026-12-01")
            self._write(root, [_snap("2026-12-01", [a])])
            out = root / "ledger.json"
            ledger = write_ledger(root, out)
            self.assertTrue(out.exists())
            loaded = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(loaded["schema_version"], ledger["schema_version"])
            self.assertEqual(loaded["coverage"]["event_count"], 1)
            self.assertFalse(out.with_name(out.name + ".tmp").exists())


if __name__ == "__main__":
    unittest.main()
