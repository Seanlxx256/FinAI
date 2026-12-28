"""Guard against hardcoding benchmark answers into extraction/agent code."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILES = ["d2d/sources/ca_extract.py", "d2d/ai/task_profiles.py", "tools/run_ca_agent.py"]
# Company / deal names that only appear in the benchmark answers (not generic rules).
FORBIDDEN = ["Solventum", "Kenvue", "Sandisk", "Ollin Biosciences", "Activision", "VMware",
             "Silo AI", "Autus", "ONE Medical", "IMC"]
TICKER_RX = re.compile(r"\b(CRWD|TSLA|AVGO|APH|ANET|NVDA|MMM|JNJ|WDC|MSFT|AMD|AMZN|AZO|EW)\b")


class NoAnswerLeakTests(unittest.TestCase):
    def test_extraction_code_has_no_benchmark_answers(self):
        for rel in FILES:
            text = (ROOT / rel).read_text()
            for name in FORBIDDEN:
                self.assertNotIn(name, text, f"{name} hardcoded in {rel}")
            # tickers may appear in docstrings/examples only; forbid them in code lines
            for lineno, line in enumerate(text.splitlines(), 1):
                code = line.split("#", 1)[0]
                hit = TICKER_RX.search(code)
                self.assertIsNone(hit, f"ticker {hit.group(0) if hit else ''} in {rel}:{lineno}")

    def test_prompt_does_not_embed_event_id(self):
        text = (ROOT / "tools/run_ca_agent.py").read_text()
        self.assertIn("def llm_verify(", text)
        body = text.split("def llm_verify(", 1)[1].split("def _same_value(", 1)[0]
        self.assertNotIn("event['id']", body)
        self.assertNotIn('event["id"]', body)


if __name__ == "__main__":
    unittest.main()
