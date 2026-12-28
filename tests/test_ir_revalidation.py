import json
import unittest
from pathlib import Path
from tools.revalidate_ir_registry import official_content

ROOT = Path(__file__).resolve().parents[1]


class IRRevalidationTests(unittest.TestCase):
    def test_official_content_identity(self):
        self.assertTrue(official_content("Wells Fargo Newsroom — press releases", "WFC", "WELLS FARGO & COMPANY/MN"))
        self.assertTrue(official_content("Welcome to U.S. Bank", "USB", "US BANCORP \\DE\\"))
        self.assertFalse(official_content("Example Domain — nothing here", "WFC", "WELLS FARGO & COMPANY/MN"))

    def test_health_and_manifest_consistency(self):
        health = json.loads((ROOT / "data/registries/ir_health.json").read_text())
        manifest = json.loads((ROOT / "data/registries/ir_merge_manifest.json").read_text())
        review = json.loads((ROOT / "data/registries/ir_review.json").read_text())
        self.assertEqual(len(health), 46)
        self.assertTrue(all(m.get("last_verified_at") for m in manifest.values()))
        for r in review:
            self.assertIn(r["ticker"], health)
        # WFC/USB resolved via verified official leads and Q4 feeds
        for t in ("WFC", "USB"):
            self.assertEqual(manifest[t].get("source"), "lead_verified")
            self.assertEqual(health[t].get("platform"), "Q4")
            self.assertGreater(health[t].get("q4_releases_2026", 0), 0)
            self.assertNotIn(t, [x["ticker"] for x in review])


if __name__ == "__main__":
    unittest.main()
