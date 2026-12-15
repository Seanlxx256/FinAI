import unittest
from tools.build_issuer_registry import (declared_sites, discover_domains, host_candidates,
                                         extract_ir_links, detect_platform)


class IssuerRegistryHelperTests(unittest.TestCase):
    def test_declared_website_quote(self):
        text = "... Our investor relations website is located at investors.abbvie.com. More text."
        sites = declared_sites(text)
        self.assertTrue(any(s["host"] == "investors.abbvie.com" for s in sites))
        self.assertTrue(sites[0]["quote"].lower().find("investor relations website") >= 0)

    def test_broad_domains_scored_by_company(self):
        text = "See www.apple.com for details. Other links: www.nasdaq.com and sec.gov."
        doms = discover_domains(text, "Apple Inc.")
        hosts = [d["host"] for d in doms]
        self.assertIn("apple.com", hosts)
        self.assertNotIn("sec.gov", hosts)
        self.assertNotIn("nasdaq.com", hosts)

    def test_host_candidate_order_and_ticker_root(self):
        cands = host_candidates(["westerndigital.com"], "WDC")
        # Homepage www first, then IR subdomains; ticker-domain family follows declared brand family.
        self.assertLess(cands.index("www.westerndigital.com"), cands.index("investor.westerndigital.com"))
        self.assertIn("investor.wdc.com", cands)
        self.assertLess(cands.index("investor.westerndigital.com"), cands.index("investor.wdc.com"))

    def test_ir_links_and_platform(self):
        html = ('<a href="/investor-relations">Investor Relations</a>'
                '<a href="/news/press-release">Press Releases</a>'
                '<script src="https://s2.q4cdn.com/x.js"></script>')
        links = extract_ir_links(html, "ir.example.com")
        self.assertTrue(any("press-release" in l["url"] for l in links))
        self.assertEqual(detect_platform(html), "Q4")
        self.assertEqual(detect_platform("<html>plain</html>", "https://ir.example.com/gcs-web"), "gcs-web")


if __name__ == "__main__":
    unittest.main()

class NameGuessTests(unittest.TestCase):
    def test_name_and_ticker_domains(self):
        from tools.build_issuer_registry import name_domain_candidates
        got = name_domain_candidates("Western Digital Corp", "WDC")
        self.assertIn("westerndigital.com", got)
        self.assertIn("westerndigital.com", got)  # first-2-token guess
        self.assertIn("wdc.com", got)
        got2 = name_domain_candidates("AbbVie Inc", "ABBV")
        self.assertIn("abbvie.com", got2)
