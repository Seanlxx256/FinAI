import unittest

from d2d.net import normalize_url


class IssuerArchiveUrl(unittest.TestCase):
    def test_literal_space_on_ascii_pdf_link(self):
        raw = 'https://example.com/news/Q2 Dividend.pdf?label=two words'
        encoded = 'https://example.com/news/Q2%20Dividend.pdf?label=two%20words'
        self.assertEqual(normalize_url(raw), encoded)
        self.assertEqual(normalize_url(encoded), encoded)
