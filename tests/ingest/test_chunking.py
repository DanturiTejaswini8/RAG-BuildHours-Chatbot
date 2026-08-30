"""Phase 2 chunking: provenance, no fund merge, drop empties."""

import unittest

from code.ingest.chunking import Chunk, chunks_from_document, split_text
from code.ingest.corpus import CorpusError
from code.ingest.loading import Document


class SplitTextTests(unittest.TestCase):
    def test_drops_empty(self):
        self.assertEqual(split_text("   \n\n  "), [])

    def test_short_text_is_one_chunk(self):
        parts = split_text("Expense ratio\n1.02%")
        self.assertEqual(parts, ["Expense ratio\n1.02%"])

    def test_overlap_keeps_boundary_text(self):
        lines = [f"line-{i:03d} " + ("x" * 40) for i in range(40)]
        text = "\n".join(lines)
        parts = split_text(text, chunk_size=200, overlap=40)
        self.assertGreater(len(parts), 1)
        joined = "\n".join(parts)
        self.assertIn("line-000", joined)
        self.assertIn("line-039", joined)


class ChunkFromDocumentTests(unittest.TestCase):
    def _doc(self, name: str, url: str, text: str) -> Document:
        return Document(fund_name=name, source_url=url, text=text, ingested_at="2026-08-30")

    def test_copies_provenance_onto_every_chunk(self):
        url = "https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth"
        body = "\n".join(f"fact {i} " + ("a" * 80) for i in range(30))
        chunks = chunks_from_document(self._doc("HDFC Large Cap Fund Direct Growth", url, body))
        self.assertGreater(len(chunks), 1)
        for chunk in chunks:
            self.assertEqual(chunk.fund_name, "HDFC Large Cap Fund Direct Growth")
            self.assertEqual(chunk.source_url, url)
            self.assertEqual(chunk.ingested_at, "2026-08-30")
            self.assertTrue(chunk.id.startswith("hdfc-large-cap-fund-direct-growth-"))
            self.assertTrue(chunk.text.strip())

    def test_does_not_merge_two_funds(self):
        large = "https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth"
        small = "https://groww.in/mutual-funds/hdfc-small-cap-fund-direct-growth"
        a = chunks_from_document(
            self._doc("HDFC Large Cap Fund Direct Growth", large, "Expense ratio 1.02%")
        )
        b = chunks_from_document(
            self._doc("HDFC Small Cap Fund Direct Growth", small, "Expense ratio 0.76%")
        )
        self.assertEqual(len(a), 1)
        self.assertEqual(len(b), 1)
        self.assertEqual(a[0].source_url, large)
        self.assertEqual(b[0].source_url, small)
        self.assertNotEqual(a[0].id, b[0].id)

    def test_rejects_url_outside_allowlist(self):
        with self.assertRaises(CorpusError):
            chunks_from_document(
                self._doc(
                    "SBI Bluechip",
                    "https://groww.in/mutual-funds/sbi-bluechip",
                    "Expense ratio 1%",
                )
            )

    def test_chunk_contract_fields(self):
        chunk = Chunk(
            id="x-0000",
            fund_name="HDFC Large Cap Fund Direct Growth",
            source_url="https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth",
            text="Min. for SIP 100",
            ingested_at="2026-08-30",
        )
        self.assertEqual(
            set(chunk.to_dict()),
            {"id", "fund_name", "source_url", "text", "ingested_at"},
        )


if __name__ == "__main__":
    unittest.main()
