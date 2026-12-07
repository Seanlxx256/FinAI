import unittest

from d2d.coverage_matrix import build, cell_state, summarize
from d2d.event_contracts import FAMILIES


class CoverageMatrixTest(unittest.TestCase):
    def test_unexamined_cell_is_not_run(self):
        self.assertEqual(cell_state(False, False, False, False, True), "NOT_RUN")

    def test_insufficient_coverage_beats_found(self):
        self.assertEqual(cell_state(True, True, True, False, False), "COVERAGE_INSUFFICIENT")

    def test_searched_clean_distinguishes_ai(self):
        self.assertEqual(cell_state(True, False, False, False, True), "NOT_COMPLETED")
        self.assertEqual(cell_state(True, False, False, True, True), "SEARCHED_UNDETECTED")

    def test_verified_distinguishes_python_and_ai(self):
        self.assertEqual(cell_state(True, True, True, False, True), "PYTHON_VERIFIED")
        self.assertEqual(cell_state(True, True, True, True, True), "AI_VERIFIED")

    def test_found_but_unverified_is_pending(self):
        self.assertEqual(cell_state(True, True, False, True, True), "PENDING_VERIFICATION")

    def test_build_emits_one_row_per_ticker_family(self):
        rows = build(["AAPL"], {("AAPL", "CASH_DIVIDEND"): (True, True, True, False, True)})
        self.assertEqual(len(rows), len(FAMILIES))
        self.assertEqual({r["family"] for r in rows}, set(FAMILIES))
        by = {r["family"]: r["state"] for r in rows}
        self.assertEqual(by["CASH_DIVIDEND"], "PYTHON_VERIFIED")
        self.assertEqual(by["CASH_MERGER"], "NOT_RUN")  # no discoverer yet

    def test_summarize_counts(self):
        rows = build(["AAPL"], {("AAPL", "CASH_DIVIDEND"): (True, True, False, False, True)})
        s = summarize(rows)
        self.assertEqual(s["cells"], len(FAMILIES))
        self.assertEqual(s["states"]["PENDING_VERIFICATION"], 1)
        self.assertEqual(s["awaiting_review"], 1)
        self.assertEqual(s["verified_or_clear"], 0)


if __name__ == "__main__":
    unittest.main()
