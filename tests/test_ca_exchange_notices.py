import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

from d2d.ca_exchange_notices import (
    discover_special_cash_notice,
    parse_alert_results,
    parse_occ_memo,
    recover_special_cash_prediction,
    should_check_exchange_notice,
)

MEMO = (
    "#57110 Date: August 20, 2025 Subject: TransDigm Group Incorporated - Cash Distribution "
    "Option Symbol: TDG Date: 09/02/2025 TransDigm Group Incorporated (TDG) has announced a "
    "Special Cash Dividend of $90.00 per TDG Common Share. The record date is September 2, "
    "2025; the payable date is September 12, 2025. The ex- distribution date for this "
    "distribution will be September 2, 2025. Contract Adjustment Effective Date: September 2, "
    "2025"
)

CARD = (
    '<article about="/alert/2025/08/29/miax-exchange-group-options-markets-corporate-action-alert-site-centers" '
    'class="node node--type-alert">'
    '<div class="subheading datetime"><p>August 29, 2025 | 11:06 AM</p></div>'
    '<h6 class="heading-text">MIAX Exchange Group - Options Markets - Corporate Action Alert - '
    'SITE Centers Corporation (SITC) and TransDigm Group Incorporated (TDG)</h6>'
    '<a data-text="SITC Distribution 57019" href="/sites/default/files/alert-files/SITC_Distribution__57019.pdf">SITC</a>'
    '<a data-text="TDG Distribution 57110" href="/sites/default/files/alert-files/TDG_Distribution__57110.pdf">TDG</a>'
    '<a href="/alert/2025/08/29/miax-exchange-group-options-markets-corporate-action-alert-site-centers">more</a>'
    '</article>'
)


class FakeFetcher:
    """Deterministic in-process MIAX listing + memo fetcher."""

    def __init__(self, root: Path):
        self.root = root
        self.calls = []

    def fetch(self, url, *, source_type, step, published_at=None):
        self.calls.append(url)
        if "alerts?" in url:
            query = parse_qs(urlsplit(url).query)
            keys = (query.get("keys") or [""])[0]
            page = (query.get("page") or ["0"])[0]
            body = CARD if keys == "TDG" and page == "0" else "<html></html>"
            path = self.root / f"search-{len(self.calls)}.html"
            path.write_text(body, encoding="utf-8")
            return SimpleNamespace(ok=True, snapshot_path=str(path), text=body, url=url)
        return SimpleNamespace(
            ok=True, snapshot_path="", text=MEMO, url=url,
            sha256="a" * 64, fetched_at="2025-08-20T00:00:00Z", doc_id="notice-1",
        )


class ExchangeNoticeTests(unittest.TestCase):
    def test_parse_same_day_memo(self):
        out = parse_occ_memo(MEMO, "TDG", "2025-08-20")
        self.assertEqual(out["memo_number"], "57110")
        self.assertEqual(out["memo_date"], "2025-08-20")
        self.assertEqual(out["amount_per_share"], "90.00")
        self.assertEqual(out["ex_date"], "2025-09-02")
        self.assertEqual(out["record_date"], "2025-09-02")
        self.assertEqual(out["payment_date"], "2025-09-12")
        self.assertIsNone(parse_occ_memo(MEMO, "TDG", "2025-08-21"))
        self.assertIsNone(parse_occ_memo(MEMO, "SWI", "2025-08-20"))

    def test_alert_card_extracts_date_and_memo_links(self):
        cards = parse_alert_results(CARD)
        self.assertEqual(len(cards), 1)
        self.assertEqual(cards[0]["alert_date"], "2025-08-29")
        self.assertTrue(cards[0]["alert_url"].endswith("/alert/2025/08/29/miax-exchange-group-options-markets-corporate-action-alert-site-centers"))
        urls = [p["url"] for p in cards[0]["pdfs"]]
        self.assertTrue(any(url.endswith("TDG_Distribution__57110.pdf") for url in urls))

    def test_recovery_merges_missing_ex_date_and_creates_event(self):
        existing = {
            "action_type": "SPECIAL_CASH_DIVIDEND",
            "fields": {
                "amount_per_share": "90.00", "currency": "USD", "ex_date": None,
                "issuer_identity": {"ticker": "TDG"},
            },
            "field_status": {"ex_date": "NOT_DISCLOSED_AT_ANNOUNCEMENT"},
        }
        notice = parse_occ_memo(MEMO, "TDG", "2025-08-20")
        notice.update({
            "url": "https://www.miaxglobal.com/memo.pdf", "sha256": "b" * 64,
            "title": "OCC memo", "alert_url": "https://www.miaxglobal.com/alert/x",
            "alert_date": "2025-08-29", "company_name": "TransDigm Group Incorporated",
        })
        preds, audit = recover_special_cash_prediction(
            [existing], notice, ticker="TDG",
            company_name="TransDigm Group Incorporated", cik="1260221",
        )
        self.assertEqual(len(preds), 1)
        self.assertEqual(preds[0]["fields"]["ex_date"], "2025-09-02")
        self.assertEqual(preds[0]["field_status"]["ex_date"], "PRESENT")
        self.assertFalse(audit["created_prediction"])

        preds, audit = recover_special_cash_prediction(
            [], notice, ticker="TDG",
            company_name="TransDigm Group Incorporated", cik="1260221",
        )
        self.assertEqual(len(preds), 1)
        self.assertTrue(audit["created_prediction"])
        self.assertEqual(preds[0]["fields"]["ex_date"], "2025-09-02")
        self.assertEqual(preds[0]["fields"]["currency"], "USD")
        self.assertEqual(preds[0]["fields"]["issuer_identity"]["cik"], "1260221")

    def test_predicate_gates_extra_lookup(self):
        self.assertTrue(should_check_exchange_notice({"docs": []}, []))
        self.assertTrue(should_check_exchange_notice(
            {"docs": [{"text": "The board declared a special cash dividend of $1.00 per share."}]}, []))
        self.assertTrue(should_check_exchange_notice(
            {"docs": [{"text": "Email alerts menu, no publication date"}]}, []))
        self.assertFalse(should_check_exchange_notice(
            {"docs": [{"text": "On November 5, 2026 the board declared a quarterly dividend of $1.00 per share."}]}, []))
        self.assertTrue(should_check_exchange_notice(
            {"docs": [{"text": "On November 5, 2026 the board declared a special dividend."}]},
            [{"action_type": "SPECIAL_CASH_DIVIDEND", "fields": {"amount_per_share": "1.00"}}],
        ))

    def test_discovery_uses_plain_ticker_primary_query(self):
        with tempfile.TemporaryDirectory() as tmp:
            fake = FakeFetcher(Path(tmp))
            notice, attempts = discover_special_cash_notice(
                "TDG", "TransDigm Group Incorporated", "2025-08-20", fake,
            )
            self.assertIsNotNone(notice)
            self.assertEqual(notice["memo_number"], "57110")
            self.assertEqual(notice["ex_date"], "2025-09-02")
            self.assertEqual(attempts[0]["query"], "TDG")
            search_calls = [c for c in fake.calls if "alerts?" in c]
            self.assertTrue(search_calls)
            self.assertEqual(parse_qs(urlsplit(search_calls[0]).query)["keys"], ["TDG"])


if __name__ == "__main__":
    unittest.main()
