import unittest

from d2d.sources.exchange_render import ExchangeRow, nearest, parse_dividend_table

NYSE_HTML = """
<html><body><table class="dividend-table">
<thead><tr><th>Ex-Dividend Date</th><th>Record Date</th><th>Payable Date</th><th>Declaration Date</th><th>Amount</th></tr></thead>
<tbody>
<tr><td>10/09/2026</td><td>10/09/2026</td><td>11/10/2026</td><td>09/28/2026</td><td>$0.95</td></tr>
<tr><td>07/10/2026</td><td>07/10/2026</td><td>08/10/2026</td><td>06/26/2026</td><td>$0.82</td></tr>
</tbody></table></body></html>
"""

TMX_HTML = """
<html><body><table><thead><tr><th>Dividend Amount</th><th>Ex-Dividend Date</th><th>Record Date</th><th>Payable Date</th></tr></thead>
<tbody><tr><td>1.42</td><td>2026-10-01</td><td>2026-10-02</td><td>2026-11-02</td></tr></tbody></table></body></html>
"""


class RenderParserTests(unittest.TestCase):
    def test_nyse_rows_are_mapped_by_header(self):
        rows = parse_dividend_table(NYSE_HTML)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0].record_date, "2026-10-09")
        self.assertEqual(rows[0].payment_date, "2026-11-10")
        self.assertEqual(rows[0].amount, "0.95")
        self.assertEqual(rows[1].payment_date, "2026-08-10")

    def test_tmx_rows_use_iso_dates(self):
        rows = parse_dividend_table(TMX_HTML)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].record_date, "2026-10-02")
        self.assertEqual(rows[0].payment_date, "2026-11-02")
        self.assertEqual(rows[0].amount, "1.42")

    def test_nearest_uses_the_announcement(self):
        rows = parse_dividend_table(NYSE_HTML)
        row = nearest(rows, "2026-09-28")
        self.assertEqual(row.payment_date, "2026-11-10")

    def test_nearest_rejects_distant_rows(self):
        rows = parse_dividend_table(NYSE_HTML)
        self.assertIsNone(nearest(rows, "2024-01-01"))

    def test_tables_without_dates_are_ignored(self):
        html = "<table><thead><tr><th>Amount</th></tr></thead><tbody><tr><td>$1.00</td></tr></tbody></table>"
        self.assertEqual(parse_dividend_table(html), [])


if __name__ == "__main__":
    unittest.main()
