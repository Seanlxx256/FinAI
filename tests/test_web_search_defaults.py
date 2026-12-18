import os
import subprocess
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from tools.run_independent_discovery import resolve_web_search

ROOT = Path(__file__).resolve().parents[1]


class WebSearchDefaultTests(unittest.TestCase):
    def test_agent_auto_prefers_openai_when_model_supports_search(self):
        model = SimpleNamespace(web_search_client=lambda: object())
        with patch.dict(os.environ, {"BRAVE_SEARCH_API_KEY": ""}):
            self.assertEqual(resolve_web_search("auto", "agent", model), "openai")
            self.assertEqual(resolve_web_search("openai", "agent", model), "openai")
            self.assertEqual(resolve_web_search("off", "agent", model), "off")

    def test_agent_auto_falls_back_to_brave_then_fails_loudly(self):
        plain = SimpleNamespace()
        with patch.dict(os.environ, {"BRAVE_SEARCH_API_KEY": ""}):
            with self.assertRaises(ValueError) as err:
                resolve_web_search("auto", "agent", plain)
            self.assertIn("--web-search off", str(err.exception))
        with patch.dict(os.environ, {"BRAVE_SEARCH_API_KEY": "test-key"}):
            self.assertEqual(resolve_web_search("auto", "agent", plain), "brave")

    def test_rules_and_baseline_stay_offline_by_default(self):
        model = SimpleNamespace(web_search_client=lambda: object())
        with patch.dict(os.environ, {"BRAVE_SEARCH_API_KEY": "test-key"}):
            self.assertEqual(resolve_web_search("auto", "rules", model), "off")
            self.assertEqual(resolve_web_search("auto", "baseline", model), "off")
            self.assertEqual(resolve_web_search("off", "rules", model), "off")

    def test_cli_defaults_are_auto_and_batch_passes_through(self):
        runner = subprocess.run([sys.executable, str(ROOT / "tools/run_independent_discovery.py"), "--help"],
                                capture_output=True, text=True)
        self.assertEqual(runner.returncode, 0, runner.stderr[-300:])
        self.assertIn("--web-search {auto,off,openai,brave}", runner.stdout)
        batch = subprocess.run([sys.executable, str(ROOT / "tools/run_incident_tasks.py"), "--help"],
                               capture_output=True, text=True)
        self.assertEqual(batch.returncode, 0, batch.stderr[-300:])
        self.assertIn("--web-search {auto,off,openai,brave}", batch.stdout)
        source = (ROOT / "tools/run_incident_tasks.py").read_text()
        self.assertIn('"--web-search", args.web_search', source)
        self.assertNotIn('"--web-search", "off"', source)


if __name__ == "__main__":
    unittest.main()
