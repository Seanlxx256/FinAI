import unittest

from d2d.disclosure_inputs import origin_link


class UrlResolutionTest(unittest.TestCase):
    def test_scheme_relative_off_site_is_rejected(self):
        # "www.apple.com/..." has no scheme; urljoin would fold it into the base
        # directory. It must be treated as off-site and rejected.
        base = "https://investor.apple.com/dividend-history/default.aspx"
        self.assertIsNone(origin_link(base, "www.apple.com/us/shop/goto/exitstore"))
        self.assertIsNone(origin_link(base, "WWW.APPLE.COM/us/shop/goto/home"))

    def test_relative_paths_are_preserved(self):
        base = "https://investor.apple.com/x"
        self.assertEqual(origin_link(base, "/investor-relations/default.aspx"),
                         "https://investor.apple.com/investor-relations/default.aspx")
        self.assertEqual(origin_link(base, "dividend-history/default.aspx"),
                         "https://investor.apple.com/dividend-history/default.aspx")

    def test_same_host_absolute_is_preserved(self):
        self.assertEqual(origin_link("https://investor.apple.com/x", "https://investor.apple.com/y"),
                         "https://investor.apple.com/y")


if __name__ == "__main__":
    unittest.main()
