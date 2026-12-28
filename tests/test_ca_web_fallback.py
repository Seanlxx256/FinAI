import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from d2d.ca_web_fallback import (
    _is_listing_page,
    _mentions_date,
    _page_mentions_issuer,
    _published_metadata_matches,
    _url_has_date,
)


class WebFallbackGateTests(unittest.TestCase):
    def test_date_must_be_in_article_header_not_random_old_mention(self):
        body = ("NextEra Energy board declares quarterly dividend. St. Augustine, Fla., "
                "Oct. 22, 2026 / PRNewswire / -- The board declared $0.6232 per share. " + "x" * 6500
                + " An old February 12, 2024 dividend is mentioned deep in the annual report.")
        self.assertTrue(_mentions_date(body, "2026-10-22"))
        self.assertFalse(_mentions_date(body, "2024-02-12"))
        self.assertTrue(_url_has_date("https://newsroom.example.com/2026-10-22-dividend", "2026-10-22"))

    def test_listing_and_search_pages_are_rejected(self):
        self.assertTrue(_is_listing_page("https://newsroom.example.com/news-releases?category=771&l=25"))
        self.assertTrue(_is_listing_page("https://www.investor.example.com/site-services/search-results?q=nee"))
        self.assertTrue(_is_listing_page("https://issuer.example.com/news-releases"))
        self.assertFalse(_is_listing_page("https://newsroom.example.com/2026-10-22-board-declares-dividend"))
        self.assertFalse(_is_listing_page("https://www.prnewswire.com/news-releases/issuer-declares-dividend-302931243.html"))

    def test_publication_metadata_reads_jsonld(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "page.html"
            p.write_text('<script type="application/ld+json">{"datePublished": "2026-11-05T21:00:00Z"}</script>', encoding="utf-8")
            doc = SimpleNamespace(snapshot_path=str(p))
            self.assertTrue(_published_metadata_matches(doc, "2026-11-05"))
            self.assertFalse(_published_metadata_matches(doc, "2026-11-06"))

    def test_unrelated_issuer_pages_are_rejected(self):
        self.assertTrue(_page_mentions_issuer("Dover declares a quarterly dividend", "DOV", "Dover Corporation"))
        self.assertFalse(_page_mentions_issuer("Laboratoires Pierre Fabre third quarter results", "DOV", "Dover Corporation"))
        self.assertFalse(_page_mentions_issuer("Bank of Botetourt moves its house dividend", "LQR", "LQR House Inc."))


if __name__ == "__main__":
    unittest.main()
