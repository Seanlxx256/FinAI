import json
import unittest
from datetime import date

from d2d.us_discovery import _issuer_publication_day


class IssuerPublicationDate(unittest.TestCase):
    def test_only_unambiguous_publication_of_this_article_counts(self):
        url = "https://issuer.test/news/release"
        article = {"@type": "NewsArticle", "url": url, "datePublished": "2026-11-05T23:50:00-05:00",
                   "dateModified": "2026-11-25"}
        def day(*entries):
            raw = ('<script type="application/ld+json">'+json.dumps(entries)+'</script>').encode()
            return _issuer_publication_day(raw, url)
        self.assertEqual(day(article, dict(article, url=url+"-other")), date(2026, 11, 5))
        self.assertIsNone(day(article, dict(article, datePublished="2026-11-22")))
        self.assertIsNone(day(dict(article, url=url+"-other")))
        self.assertIsNone(day(dict(article, datePublished="invalid")))
