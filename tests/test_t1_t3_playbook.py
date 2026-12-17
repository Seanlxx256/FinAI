import csv
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CSV = ROOT / "data/markets/t1-t3-playbook.csv"
DOC = ROOT / "docs/t1-t3-market-feasibility.md"
HEALTH = ROOT / "data/markets/t1-t3-source-health.json"


class T1T3PlaybookTests(unittest.TestCase):
    def setUp(self):
        self.rows = {r["market_id"]: r for r in csv.DictReader(CSV.open())}
        self.markets = json.loads((ROOT / "data/markets/markets.json").read_text())["markets"]

    def test_25_markets_and_columns(self):
        self.assertEqual(len(self.rows), 25)
        self.assertEqual(set(self.rows), {m["market_id"] for m in self.markets})
        for mid, r in self.rows.items():
            for col in ("path", "t1_f_primary", "t1_f_status", "t1_d_primary", "t1_d_status", "t2_status",
                        "t3_primary", "t3_status", "key_traps", "gate_next", "probe_ref"):
                self.assertTrue(r[col].strip(), f"{mid} missing {col}")

    def test_paths_and_key_market_decisions(self):
        r = self.rows
        # Path A / A-key: T1-F ready
        for mid in ("US", "CA", "HK", "IE", "FR"):
            self.assertTrue(r[mid]["path"].startswith("A"), mid)
        self.assertIn("OpenDART", r["KR"]["t1_f_primary"])
        self.assertIn("free key", r["KR"]["path"])
        # Path B: T1-D or T1-F lists + T3
        self.assertIn("T1D", r["AU"]["path"])
        self.assertIn("dividends.do", r["AU"]["t1_d_primary"])
        self.assertIn("terms-gated", r["AU"]["t1_f_status"])
        self.assertIn("FCA NSM", r["GB"]["t1_f_primary"])
        self.assertIn("TLS", r["GB"]["t1_f_status"])
        self.assertIn("OAM", r["IE"]["t1_f_primary"])
        self.assertIn("NZX dividends table", r["NZ"]["t1_d_primary"])
        self.assertIn("Borsa Italiana", r["IT"]["t1_d_primary"])
        self.assertIn("Div. Cda", r["IT"]["t1_d_primary"])
        self.assertIn("TWSE OpenAPI", r["TW"]["t1_d_primary"])
        self.assertIn("MOPS", r["TW"]["t1_f_primary"])
        # Path C: T1-F blocked / T3-first
        for mid in ("AT", "CH", "SE", "DK", "FI", "SG", "ZA", "JP"):
            self.assertTrue(r[mid]["path"].startswith("C"), (mid, r[mid]["path"]))
        self.assertIn("TDnet", r["JP"]["t1_f_primary"])
        self.assertIn("Disallow", r["JP"]["t1_f_primary"])
        self.assertIn("JSE", r["ZA"]["t1_f_primary"])
        self.assertIn("SGX", r["SG"]["t1_f_primary"])
        # T2: only CA TMX verified; AU table is T1-D not T2
        self.assertIn("TMX", r["CA"]["t2_status"])
        self.assertIn("dividends.do", r["AU"]["t1_d_primary"])
        self.assertIn("none", r["AU"]["t2_status"].lower())
        self.assertNotIn("tmx", r["AU"]["t2_status"].lower())

    def test_source_health_and_doc(self):
        h = json.loads(HEALTH.read_text())
        self.assertEqual(len(h["markets"]), 25)
        self.assertTrue({"T1-F", "T1-D", "T2", "T3"} <= set(h["tier_taxonomy"]))
        self.assertTrue({"A-T1F", "B-T1D+T3", "B-T1F+T3"} <= set(h["paths"]))
        doc = DOC.read_text()
        for needle in ("T1-F", "T1-D", "T2", "T3", "T1–T3", "TDnet", "OpenDART", "TWSE OpenAPI", "FCA NSM", "OAM", "决定", "T1-F-only"):
            self.assertIn(needle, doc, needle)


if __name__ == "__main__":
    unittest.main()
