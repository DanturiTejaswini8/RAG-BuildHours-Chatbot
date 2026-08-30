"""Corpus allowlist: no URL outside the five Groww pages."""

import unittest

from code.ingest.corpus import ALLOWED_URLS, FUNDS, CorpusError, get_fund, slug_for_url


class CorpusRegistryTests(unittest.TestCase):
    def test_exactly_five_funds(self):
        self.assertEqual(len(FUNDS), 5)
        self.assertEqual(len(ALLOWED_URLS), 5)

    def test_rejects_url_not_in_allowlist(self):
        with self.assertRaises(CorpusError):
            get_fund("https://groww.in/mutual-funds/sbi-bluechip")

    def test_slug_only_for_allowlisted_url(self):
        self.assertEqual(
            slug_for_url(FUNDS[0].source_url),
            "hdfc-large-cap-fund-direct-growth",
        )
        with self.assertRaises(CorpusError):
            slug_for_url("https://example.com/other")


if __name__ == "__main__":
    unittest.main()
