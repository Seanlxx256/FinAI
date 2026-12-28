import unittest
from datetime import date

from d2d.content.official_article import same_article
from d2d.extract import extract_dividend_fields, has_distribution_content
from d2d.us_discovery import _issuer_publication


class HoldoutDiscoveryFixTests(unittest.TestCase):
    def test_ordinary_share_wording_and_payable_on(self):
        text = (
            "The board of directors of Medtronic plc on Thursday, December 3, 2026, approved the "
            "company's cash dividend for the third quarter of fiscal year 2027 of $0.72 per ordinary "
            "share. The dividend is payable on January 15, 2027, to shareholders of record at the "
            "close of business on December 23, 2026."
        )
        self.assertTrue(has_distribution_content(text))
        fields = {f.field_name: str(f.value) for f in extract_dividend_fields(text)}
        self.assertEqual(fields["distribution_amount"], "0.72")
        self.assertEqual(fields["pay_date"], "2027-01-15")
        self.assertEqual(fields["record_date"], "2026-12-23")

    def test_same_article_accepts_one_matching_canonical_in_list(self):
        url = "https://news.lockheedmartin.com/2026-10-09-Lockheed-Martin-Declares-Fourth-Quarter-2026-Dividend"
        self.assertTrue(same_article(url, {
            "https://www.lockheedmartin.com/en-us/index.html",
            url,
        }))
        self.assertFalse(same_article(url, {"https://www.lockheedmartin.com/en-us/index.html"}))
        self.assertFalse(same_article(url, {"/other"}))

    def test_same_article_treats_www_and_bare_host_as_same(self):
        url = "https://up.com/press-releases/financial/4q26-dividend-declared-261123"
        self.assertTrue(same_article(url, {"https://www.up.com/press-releases/financial/4q26-dividend-declared-261123"}))

    def test_publication_date_falls_back_to_date_class_and_itemdate(self):
        url = "https://news.example.test/2026-10-09-dividend"
        class_html = (
            f'<html><head><link rel="canonical" href="{url}"></head>'
            '<body><p class="hero-date">Oct. 9, 2026</p><p>Dividend declared.</p></body></html>'
        )
        self.assertEqual(_issuer_publication(class_html.encode(), url), (date(2026, 10, 9), "publisher date class"))
        comment_html = (
            f'<html><head><link rel="canonical" href="{url}"></head>'
            '<body><!-- ITEMDATE: 2026-10-09 16:30:00 EDT --><p>Dividend declared.</p></body></html>'
        )
        self.assertEqual(_issuer_publication(comment_html.encode(), url), (date(2026, 10, 9), "publisher metadata date"))


class AutoRegistrySanitizeTests(unittest.TestCase):
    def test_q4_origin_wins(self):
        from tools.sanitize_auto_ir_registry import sanitize
        entry = {"q4_feed": {"url": "https://investors.example.com/feed/x?year=2026"}, "homepage": "https://example.com/", "ir_home": "https://investors.example.com/{{docUrl}}"}
        self.assertEqual(sanitize(entry), ("https://investors.example.com/", "q4_feed_origin"))

    def test_news_host_from_attempts_beats_bad_or_pdf_ir(self):
        from tools.sanitize_auto_ir_registry import sanitize
        entry = {
            "homepage": "https://investorrelations.example.com/",
            "ir_home": "https://investorrelations.example.com/image/release.pdf",
            "external_hosts": ["news.example.com", "connect.example.com"],
            "attempts": [{"host": "news.example.com", "ok": True}, {"host": "connect.example.com", "ok": True}],
        }
        self.assertEqual(sanitize(entry), ("https://news.example.com/", "news_host_from_attempts"))

    def test_bad_subdomain_and_article_fall_back(self):
        from tools.sanitize_auto_ir_registry import sanitize
        entry = {"homepage": "https://example.com/", "ir_home": "https://sustainability.example.com/", "attempts": []}
        self.assertEqual(sanitize(entry)[0], "https://example.com/")
        entry = {"homepage": "https://example.com/", "ir_home": "https://investors.example.com/press/release/2026/11/q3", "attempts": []}
        self.assertEqual(sanitize(entry), ("https://example.com/", "sanitized_article_or_asset"))

    def test_press_archive_listing_is_kept(self):
        from tools.sanitize_auto_ir_registry import sanitize
        entry = {"homepage": "https://up.com/", "ir_home": "https://up.com/press-releases", "attempts": []}
        self.assertEqual(sanitize(entry), ("https://up.com/press-releases", "ir_home"))


if __name__ == "__main__":
    unittest.main()
