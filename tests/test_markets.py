import csv
import json
import unittest
from pathlib import Path
from zoneinfo import ZoneInfo

from tools.market_registry import (
    market, markets, parse_ric, registry, ric_for, suffixes_for, validate_gt_event,
)

ROOT = Path(__file__).resolve().parents[1]


class MarketRegistryTests(unittest.TestCase):
    def test_image_list_complete_and_suffixes_match(self):
        reg = registry()
        ids = [m["market_id"] for m in markets()]
        self.assertEqual(len(ids), 25)
        self.assertEqual(len(set(ids)), 25)
        self.assertEqual(set(ids), {"AU", "AT", "BE", "CA", "DK", "FI", "FR", "DE", "HK", "IE", "IT", "JP",
                                    "NL", "NZ", "NO", "PT", "SG", "ZA", "KR", "ES", "SE", "CH", "TW", "GB", "US"})
        # RIC suffix map from the image
        expected = {".AX": "AU", ".VI": "AT", ".BR": "BE", ".TO": "CA", ".CO": "DK", ".HE": "FI", ".PA": "FR",
                    ".DE": "DE", ".HK": "HK", ".I": "IE", ".MI": "IT", ".T": "JP", ".FU": "JP", ".AS": "NL",
                    ".NZ": "NZ", ".OL": "NO", ".LS": "PT", ".SI": "SG", ".J": "ZA", ".KS": "KR", ".MC": "ES",
                    ".ST": "SE", ".S": "CH", ".TW": "TW", ".L": "GB", ".N": "US", ".OQ": "US", ".PK": "US"}
        self.assertEqual(reg["ric_suffix_index"], expected)
        self.assertEqual(suffixes_for("JP"), [".T", ".FU"])
        self.assertEqual(suffixes_for("US"), [".N", ".OQ", ".PK"])

    def test_metadata_sanity(self):
        for m in markets():
            self.assertRegex(m["currency"], r"^[A-Z]{3}$")
            self.assertRegex(m["market_id"], r"^[A-Z]{2}$")
            self.assertEqual(len(m["iso3"]), 3)
            ZoneInfo(m["timezone"])  # raises if invalid IANA tz
            self.assertTrue(m["languages"])
            self.assertGreaterEqual(len(m["sources"]), 2)
            self.assertTrue(all(s["tier"].startswith(("T1", "T2", "T3")) for s in m["sources"]))
            self.assertTrue(any(s["tier"].startswith("T1") for s in m["sources"]))
        self.assertEqual(market("CA")["coverage_status"], "pilot")
        self.assertEqual(market("US")["coverage_status"], "pilot")
        self.assertEqual(market("Canada")["market_id"], "CA")

    def test_parse_ric(self):
        cases = {
            "RY.TO": ("CA", "RY", [".TO"]), "BHP.AX": ("AU", "BHP", [".AX"]), "7203.T": ("JP", "7203", [".T"]),
            "7203.FU": ("JP", "7203", [".FU"]), "005930.KS": ("KR", "005930", [".KS"]), "0005.HK": ("HK", "0005", [".HK"]),
            "SHEL.L": ("GB", "SHEL", [".L"]), "NESN.S": ("CH", "NESN", [".S"]), "AAPL.OQ": ("US", "AAPL", [".OQ"]),
            "JPM.N": ("US", "JPM", [".N"]), "XYZ.PK": ("US", "XYZ", [".PK"]), "VOLV-B.ST": ("SE", "VOLV-B", [".ST"]),
        }
        for ric, (mid, local, sfx) in cases.items():
            p = parse_ric(ric)
            self.assertIsNotNone(p, ric)
            self.assertEqual(p["market_id"], mid)
            self.assertEqual(p["local_ticker"], local)
            self.assertIn(p["suffix"], sfx)
        self.assertIsNone(parse_ric("NOTARIC"))
        self.assertIsNone(parse_ric("ABC.ZZ"))

    def test_ric_for(self):
        self.assertEqual(ric_for("BHP", "AU"), "BHP.AX")
        self.assertEqual(ric_for("RY", "CA"), "RY.TO")
        self.assertEqual(ric_for("7203", "JP"), "7203.T")
        self.assertEqual(ric_for("7203", "JP", exchange="Fukuoka"), "7203.FU")
        self.assertEqual(ric_for("AAPL", "US", exchange="Nasdaq"), "AAPL.OQ")
        self.assertEqual(ric_for("JPM", "US", exchange="NYSE"), "JPM.N")
        self.assertEqual(ric_for("XYZ", "US", exchange="OTC Pink"), "XYZ.PK")
        self.assertEqual(ric_for("RY.TO", "CA"), "RY.TO")
        with self.assertRaises(ValueError):
            ric_for("RY", "US")
        with self.assertRaises(KeyError):
            ric_for("RY", "ZZ")

    def test_seed_universe(self):
        rows = list(csv.DictReader((ROOT / "data/markets/seed-universe.csv").open()))
        self.assertEqual(len(rows), 75)
        self.assertEqual(len({r["market_id"] for r in rows}), 25)
        for r in rows:
            p = parse_ric(r["ric"])
            self.assertIsNotNone(p, r["ric"])
            self.assertEqual(p["market_id"], r["market_id"], r["ric"])
        self.assertEqual(len({r["ric"] for r in rows}), 75)

    def test_example_gt_events_validate(self):
        rows = [json.loads(l) for l in (ROOT / "data/markets/examples/gt-example.jsonl").read_text().splitlines() if l.strip()]
        self.assertEqual(len(rows), 2)
        for ev in rows:
            errs, warns = validate_gt_event(ev, check_market_currency=True)
            self.assertEqual(errs, [], ev["event_id"])
        wcn = next(r for r in rows if r["ric"] == "WCN.TO")
        self.assertEqual(wcn["currency"], "USD")  # market primary is CAD; USD-declaring issuer -> warning only
        errs, warns = validate_gt_event(wcn, check_market_currency=True)
        self.assertTrue(any("currency USD differs" in w for w in warns))

    def test_gt_schema_and_validation(self):
        schema = json.loads((ROOT / "data/markets/ca-gt.schema.json").read_text())
        self.assertIn("ric", schema["required"])
        good = {"event_id": "RY-CA-2026-12-03-CASH_DIVIDEND", "market_id": "CA", "exchange": "Toronto Stock Exchange (TSX)",
                "mic": "XTSE", "ric": "RY.TO", "local_ticker": "RY", "company": "Royal Bank of Canada",
                "family": "CASH_DIVIDEND", "currency": "CAD", "language": "en",
                "announcement_date": "2026-12-03", "record_date": "2027-01-26", "payment_date": "2027-02-24",
                "amount_per_share": 1.89, "frequency": "quarterly", "source_tier": "T3_ISSUER_IR_LEAD",
                "evidence_url": "https://www.rbc.com/investor-relations/share-information.html",
                "evidence_quote": "declared an increase to its quarterly common share dividend ... to $1.89 per share",
                "as_of": "2026-12-16", "verification_status": "verified", "extraction_method": "lead_table"}
        errs, warns = validate_gt_event(good, check_market_currency=True)
        self.assertEqual(errs, [])
        # USD-declaring Canadian issuer: currency differs from market primary -> warning only
        wcn = dict(good, event_id="WCN-CA", ric="WCN.TO", currency="USD", amount_per_share=0.385)
        errs, warns = validate_gt_event(wcn, check_market_currency=True)
        self.assertEqual(errs, [])
        self.assertTrue(any("currency USD differs" in w for w in warns))
        bad = dict(good, ric="RY.N", market_id="CA", announcement_date="2026/12/03", payment_date="2026-12-01")
        errs, _ = validate_gt_event(bad)
        self.assertTrue(any("cannot parse RIC" in e or "belongs to US" in e for e in errs))
        self.assertTrue(any("announcement_date" in e or "YYYY-MM-DD" in e for e in errs))
        self.assertTrue(any("record_date" in e and "payment_date" in e for e in errs))


if __name__ == "__main__":
    unittest.main()


class MarketFoundationArtifactsTests(unittest.TestCase):
    def test_tracker_and_source_health_cover_all_markets(self):
        import csv as _csv
        rows = list(_csv.DictReader((ROOT / "data/markets/expansion-tracker.csv").open()))
        self.assertEqual(len(rows), 25)
        self.assertEqual({r["market_id"] for r in rows}, {m["market_id"] for m in markets()})
        health = json.loads((ROOT / "data/markets/source-health.json").read_text())
        self.assertEqual(set(health["by_market"]), {m["market_id"] for m in markets()})
        self.assertEqual(health["total"], len(health["results"]))
        # every market has 3 seed candidates and a next action
        seed = list(_csv.DictReader((ROOT / "data/markets/seed-universe.csv").open()))
        from collections import Counter
        cnt = Counter(r["market_id"] for r in seed)
        self.assertTrue(all(cnt.get(m["market_id"], 0) == 3 for m in markets()))
        self.assertTrue(all(r["next_action"].strip() for r in rows))
        # probe results are honest statuses only
        self.assertTrue(set(health["status_counts"]) <= {"ok", "http_error", "robots_blocked", "unreachable", "pilot_verified", "error", "failed", "skipped"})
        self.assertEqual(health["status_counts"].get("pilot_verified", 0), 2)


class MarketPlaybookTests(unittest.TestCase):
    def test_playbook_covers_all_markets_and_rules(self):
        import csv as _csv
        rows = {r["market_id"]: r for r in _csv.DictReader((ROOT / "data/markets/market-playbooks.csv").open())}
        self.assertEqual(len(rows), 25)
        for m in markets():
            r = rows[m["market_id"]]
            self.assertIn(r["ex_record_offset_bd"], {"-2", "-1", "0"})
            self.assertIn(r["market_id"], {"US", "CA"} if r["ex_record_offset_bd"] == "0" else {m["market_id"]})
            self.assertTrue(r["approval_regime"].strip())
            self.assertTrue(r["primary_sources"].strip())
            self.assertTrue(r["key_traps"].strip())
            # registry enriched fields must match playbook
            self.assertEqual(str(m["ex_record_offset_business_days"]), r["ex_record_offset_bd"])
            self.assertEqual(m["approval_regime"], r["approval_regime"])
        self.assertEqual(rows["US"]["ex_record_offset_bd"], "0")
        self.assertEqual(rows["CA"]["ex_record_offset_bd"], "0")
        self.assertEqual(rows["ZA"]["ex_record_offset_bd"], "-2")
        self.assertEqual(rows["TW"]["ex_record_offset_bd"], "-2")
        self.assertEqual(rows["KR"]["ex_record_offset_bd"], "-2")
        self.assertEqual(rows["JP"]["ex_record_offset_bd"], "-1")
        self.assertIn("T+1", rows["GB"]["settlement"])
    def test_deep_research_doc_exists_with_citations(self):
        doc = (ROOT / "docs/market-reuse-deep-research.md").read_text()
        self.assertIn("ex_record_offset", doc)
        self.assertIn("FINRA", doc)
        self.assertIn("market-playbooks.csv", doc)
