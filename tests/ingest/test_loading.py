"""Phase 1 extract: chrome stripped, no extra URLs crawled."""

import unittest

from code.ingest.loading import extract_page_text


class ExtractPageTextTests(unittest.TestCase):
    def test_strips_nav_and_scripts(self):
        html = """
        <html><body>
          <nav>Skip this chrome</nav>
          <script>var secret = 1;</script>
          <p>Expense ratio 0.5%</p>
          <footer>Footer chrome</footer>
        </body></html>
        """
        text = extract_page_text(html)
        self.assertIn("Expense ratio 0.5%", text)
        self.assertNotIn("Skip this chrome", text)
        self.assertNotIn("secret", text)
        self.assertNotIn("Footer chrome", text)

    def test_trims_groww_menu_and_footer(self):
        html = """
        <html><body>
          <p>Stocks</p><p>Invest in Stocks</p>
          <p>NAV: 28 Aug '26</p>
          <p>Min. for SIP</p><p>100</p>
          <p>Expense ratio</p><p>1.02%</p>
          <p>Home</p><p>&gt;</p><p>Mutual Funds</p><p>&gt;</p><p>HDFC Mutual Fund</p>
          <p>Vaishnavi Tech Park</p>
        </body></html>
        """
        text = extract_page_text(html, fund_name="HDFC Large Cap Fund Direct Growth")
        self.assertIn("Expense ratio", text)
        self.assertIn("Min. for SIP", text)
        self.assertNotIn("Invest in Stocks", text)
        self.assertNotIn("Vaishnavi Tech Park", text)


if __name__ == "__main__":
    unittest.main()
