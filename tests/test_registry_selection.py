import json
import os
import tempfile
import unittest
from pathlib import Path
from tools.run_independent_discovery import reference_data


class RegistrySelectionTests(unittest.TestCase):
    def test_prefers_merged_registry(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "symbols").write_text("AAA\n")
            (root / "watchlist.json").write_text(json.dumps({"issuers": {"AAA": 1}}))
            (root / "ir.json").write_text(json.dumps({"AAA": {"ir_home": "https://manual.example.com/"}}))
            (root / "ir_merged.json").write_text(json.dumps({"AAA": {"ir_home": "https://auto.example.com/"}}))
            ids, entry = reference_data(root / "symbols", root)
            self.assertEqual(entry["AAA"]["ir_home"], "https://auto.example.com/")
            os.environ["CA_IR_SOURCE"] = "manual"
            try:
                ids, entry = reference_data(root / "symbols", root)
                self.assertEqual(entry["AAA"]["ir_home"], "https://manual.example.com/")
            finally:
                os.environ.pop("CA_IR_SOURCE", None)

    def test_manual_fallback_without_merged(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "symbols").write_text("AAA\n")
            (root / "watchlist.json").write_text(json.dumps({"issuers": {"AAA": 1}}))
            (root / "ir.json").write_text(json.dumps({"AAA": {"ir_home": "https://manual.example.com/"}}))
            ids, entry = reference_data(root / "symbols", root)
            self.assertEqual(entry["AAA"]["ir_home"], "https://manual.example.com/")


if __name__ == "__main__":
    unittest.main()
