import json
import unittest

from d2d.sources.exchange import NasdaqAdapter


class _Doc:
    def __init__(self, text):
        self.text = text
        self.ok = True


class _Fetcher:
    def __init__(self, payload):
        self.payload = payload
        self.urls = []

    def fetch(self, url, **kwargs):
        self.urls.append(url)
        return _Doc(json.dumps(self.payload))


PAYLOAD = {"data": {"dividends": {"rows": [
    {"exOrEffDate": "12/14/2026", "recordDate": "12/14/2026", "paymentDate": "12/22/2026",
     "declarationDate": "12/03/2026", "amount": "$0.525"},
    {"exOrEffDate": "09/21/2026", "recordDate": "09/21/2026", "paymentDate": "09/28/2026",
     "declarationDate": "09/10/2026", "amount": "$0.525"},
]}}}


class ExchangeT2Tests(unittest.TestCase):
    def test_nearest_dividend_uses_the_announcement_window(self):
        adapter = NasdaqAdapter(_Fetcher(PAYLOAD))
        record = adapter.nearest("META", "2026-09-10")
        self.assertIsNotNone(record)
        self.assertEqual(record.record_date, "2026-09-21")
        self.assertEqual(record.payment_date, "2026-09-28")
        self.assertEqual(record.amount, "0.525")

    def test_december_event_does_not_steal_the_september_record(self):
        adapter = NasdaqAdapter(_Fetcher(PAYLOAD))
        record = adapter.nearest("META", "2026-12-03")
        self.assertEqual(record.record_date, "2026-12-14")

    def test_suggestions_carry_the_exchange_provenance(self):
        record = NasdaqAdapter(_Fetcher(PAYLOAD)).nearest("META", "2026-09-10")
        suggestions = {s["field"]: s for s in record.as_suggestions("https://api.nasdaq.com/x")}
        self.assertEqual(suggestions["record_date"]["value"], "2026-09-21")
        self.assertEqual(suggestions["pay_date"]["value"], "2026-09-28")
        self.assertEqual(suggestions["distribution_amount"]["value"], "0.525")
        self.assertEqual(suggestions["record_date"]["extractor"], "exchange_t2_v1")
        self.assertEqual(suggestions["record_date"]["source_url"], "https://api.nasdaq.com/x")

    def test_rows_without_both_dates_are_ignored(self):
        payload = {"data": {"dividends": {"rows": [
            {"recordDate": "09/21/2026", "paymentDate": "", "amount": "$0.525"},
        ]}}}
        self.assertEqual(NasdaqAdapter(_Fetcher(payload)).dividends("META"), [])


if __name__ == "__main__":
    unittest.main()
