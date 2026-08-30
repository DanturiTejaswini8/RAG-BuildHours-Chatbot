"""Phase 3 embedding: contract and path helpers (no model download needed)."""

import unittest

from code.ingest.corpus import CorpusError
from code.ingest.embedding import EMBEDDING_DIM, EMBEDDING_MODEL, EmbeddedChunk, embeddings_path_for_url

LARGE = "https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth"


class EmbeddingContractTests(unittest.TestCase):
    def test_model_is_fixed_minilm(self):
        self.assertEqual(EMBEDDING_MODEL, "sentence-transformers/all-MiniLM-L6-v2")
        self.assertEqual(EMBEDDING_DIM, 384)

    def test_embedded_chunk_contract_fields(self):
        chunk = EmbeddedChunk(
            id="large-0000",
            fund_name="HDFC Large Cap Fund Direct Growth",
            source_url=LARGE,
            text="Expense ratio 1.02%",
            ingested_at="2026-08-30",
            embedding=[0.1] * EMBEDDING_DIM,
        )
        self.assertEqual(
            set(chunk.to_dict()),
            {"id", "fund_name", "source_url", "text", "ingested_at", "embedding"},
        )

    def test_embedding_path_from_allowlisted_url(self):
        p = embeddings_path_for_url(LARGE)
        self.assertTrue(str(p).endswith("hdfc-large-cap-fund-direct-growth.json"))
        self.assertIn("embeddings", str(p))

    def test_embedding_path_rejects_out_of_corpus(self):
        with self.assertRaises(CorpusError):
            embeddings_path_for_url("https://groww.in/mutual-funds/sbi-bluechip")


if __name__ == "__main__":
    unittest.main()
