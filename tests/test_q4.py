import json
import unittest

from d2d.sources.q4 import Q4Adapter, dividend_fields, strip_html

BODY = (
    '<div class="q4default"><p>Wells Fargo &amp; Company announced that its Board of Directors '
    'declared a quarterly cash dividend of $0.50 per share, payable Dec. 1, 2026, to stockholders '
    'of record on Nov. 6, 2026.</p></div>'
)
PAYLOAD = {"GetPressReleaseListResult": [
    {"Headline": "Wells Fargo Investment Institute: Outlook", "PressReleaseDate": "10/28/2026 08:50:00",
     "Body": "<p>Market outlook commentary.</p>", "LinkToDetailPage": "/news-details/outlook/default.aspx"},
    {"Headline": "Wells Fargo & Company Announces Common Stock Dividend",
     "PressReleaseDate": "10/27/2026 12:00:00", "Body": BODY,
     "LinkToDetailPage": "/news-details/2026/dividend/default.aspx"},
]}


class _Doc:
    def __init__(self, text):
        self.text = text
        self.ok = True


class _Fetcher:
    def __init__(self, payload):
        self.payload = payload

    def fetch(self, url, **kwargs):
        return _Doc(json.dumps(self.payload))


CAT_BODY = (
    '<p>The Board of Directors of Caterpillar Inc. voted to maintain the quarterly dividend '
    'of one dollar and sixty-three cents ($1.63) per share of common stock payable Nov. 19 '
    'to shareholders of record at the close of business Oct. 26.</p>'
)


class Q4Tests(unittest.TestCase):
    def test_release_body_yields_amount_record_and_pay(self):
        fields = dividend_fields(BODY)
        self.assertEqual(fields["distribution_amount"], "0.50")
        self.assertEqual(fields["record_date"], "2026-11-06")
        self.assertEqual(fields["pay_date"], "2026-12-01")

    def test_yearless_record_and_pay_dates_resolve_against_announcement(self):
        from datetime import date
        fields = dividend_fields(CAT_BODY, announced=date(2026, 10, 14))
        self.assertEqual(fields["distribution_amount"], "1.63")
        self.assertEqual(fields["record_date"], "2026-10-26")
        self.assertEqual(fields["pay_date"], "2026-11-19")

    def test_yearless_payment_rolls_over_year_end(self):
        from datetime import date
        body = ("<p>dividend of $0.50 per share payable Feb. 19 to shareholders of record "
                "at the close of business Jan. 22.</p>")
        fields = dividend_fields(body, announced=date(2026, 12, 15))
        self.assertEqual(fields["record_date"], "2027-01-22")
        self.assertEqual(fields["pay_date"], "2027-02-19")

    def test_adapter_prefers_the_dividend_release(self):
        found = Q4Adapter(_Fetcher(PAYLOAD)).find_dividend("https://newsroom.wf.com", "2026-10-27")
        self.assertIsNotNone(found)
        self.assertEqual(found["fields"]["record_date"], "2026-11-06")
        self.assertEqual(found["fields"]["pay_date"], "2026-12-01")
        self.assertTrue(found["url"].endswith("/dividend/default.aspx"))

    def test_adapter_ignores_releases_outside_the_window(self):
        self.assertIsNone(Q4Adapter(_Fetcher(PAYLOAD)).find_dividend("https://newsroom.wf.com", "2025-01-01"))

    def test_strip_html_collapses_entities(self):
        self.assertIn("Wells Fargo & Company", strip_html(BODY))
        self.assertNotIn("<p>", strip_html(BODY))


if __name__ == "__main__":
    unittest.main()
