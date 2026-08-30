"""Phase 4 vector store: local ChromaDB, idempotent re-index, metadata contract.

Tests use a throwaway PersistentClient + fake embeddings, so no MiniLM model or
network download is required.
"""

import tempfile
import unittest
from pathlib import Path

from code.ingest.embedding import EmbeddedChunk
from code.ingest.vector_store import COLLECTION_NAME, get_collection, query, reindex

LARGE = "https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth"
SMALL = "https://groww.in/mutual-funds/hdfc-small-cap-fund-direct-growth"


def _chunks() -> list[EmbeddedChunk]:
    # Distinct directions so cosine ranks fund-specific chunks distinctly in
    # the two-fund probe below.
    return [
        EmbeddedChunk(
            id="large-0000",
            fund_name="HDFC Large Cap Fund Direct Growth",
            source_url=LARGE,
            text="Expense ratio 1.02%",
            ingested_at="2026-08-30",
            embedding=[1.0, 0.0, 0.0],
        ),
        EmbeddedChunk(
            id="small-0000",
            fund_name="HDFC Small Cap Fund Direct Growth",
            source_url=SMALL,
            text="Min SIP 100",
            ingested_at="2026-08-30",
            embedding=[0.0, 1.0, 0.0],
        ),
    ]


class VectorStoreTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.mkdtemp(prefix="vs-")
        self.client = __import__("code.ingest.vector_store", fromlist=["get_client"]).get_client(
            path=self._tmp
        )

    def tearDown(self):
        self._clean(self.client)

    @staticmethod
    def _clean(client):
        import shutil

        try:
            for name in client.list_collections():
                try:
                    client.delete_collection(name)
                except Exception:
                    pass
            del client
        except Exception:
            pass

    def test_reindex_is_idempotent_no_duplicates(self):
        first = reindex(embedded=_chunks(), client=self.client)
        collection = get_collection(create=False, client=self.client)
        self.assertEqual(first, 2)
        self.assertEqual(collection.count(), 2)

        # Rebuild again -> should replace, never double.
        second = reindex(embedded=_chunks(), client=self.client)
        self.assertEqual(second, 2)
        got = get_collection(create=False, client=self.client).get(include=[])
        self.assertEqual(len(got["ids"]), 2)
        self.assertEqual(len(set(got["ids"])), 2)

    def test_metadata_contract_only_allowed_keys(self):
        reindex(embedded=_chunks(), client=self.client)
        got = get_collection(create=False, client=self.client).get(include=["metadatas"])
        for meta in got["metadatas"]:
            self.assertEqual(
                set(meta),
                {"fund_name", "source_url", "ingested_at"},
            )

    def test_query_returns_nearest_chunk_with_provenance(self):
        reindex(embedded=_chunks(), client=self.client)
        # Query very close to the large-cap chunk.
        rows = query([1.0, 0.0, 0.0], k=2, client=self.client)
        self.assertEqual(len(rows), 2)
        top = rows[0]
        self.assertEqual(top.id, "large-0000")
        self.assertEqual(top.source_url, LARGE)
        self.assertEqual(top.fund_name, "HDFC Large Cap Fund Direct Growth")
        self.assertEqual(top.text, "Expense ratio 1.02%")
        self.assertEqual(top.ingested_at, "2026-08-30")

    def test_cosine_ranks_fund_specific_result_first(self):
        reindex(embedded=_chunks(), client=self.client)
        rows = query([0.0, 1.0, 0.0], k=2, client=self.client)
        self.assertEqual(rows[0].source_url, SMALL)

    def test_empty_index_returns_empty(self):
        rows = query([1.0, 0.0, 0.0], k=2, client=self.client)
        self.assertEqual(rows, [])


if __name__ == "__main__":
    unittest.main()
