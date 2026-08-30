"""Phase 4 - Vector store. Local ChromaDB holding chunk vectors + metadata.

Persists under data/vector_db/ (architecture §1 fixed stack: local ChromaDB only).
Upserts embedding + {fund_name, source_url, ingested_at} + chunk text.
Re-index is idempotent: the collection is replaced, so a button/first-run rebuild
never duplicates funds.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import chromadb

from code.ingest.embedding import EmbeddedChunk, embed_all, load_embedded_chunks
from code.paths import DATA_VECTOR_DB_DIR

COLLECTION_NAME = "groww_hdfc_prototype"

_client: chromadb.ClientAPI | None = None


def get_client(path: str | None = None) -> chromadb.ClientAPI:
    """Lazy local PersistentClient. Never remote / multi-tenant.

    ``path`` overrides the default store location (used by tests).
    """
    global _client
    if path is not None:
        return chromadb.PersistentClient(path=path)
    if _client is None:
        _client = chromadb.PersistentClient(path=str(DATA_VECTOR_DB_DIR))
    return _client


def get_collection(create: bool = True, client: chromadb.ClientAPI | None = None):
    """The prototype collection. Created on demand (cosine for text similarity)."""
    client = client or get_client()
    if create:
        return client.get_or_create_collection(
            name=COLLECTION_NAME,
            metadata={"hnsw:space": "cosine"},
        )
    try:
        return client.get_collection(name=COLLECTION_NAME)
    except Exception:
        raise


def _upsert(collection, embedded: list[EmbeddedChunk]) -> int:
    """Upsert one batch. Metadata is scalar-only (no PII is ever stored)."""
    if not embedded:
        return 0
    collection.upsert(
        ids=[ec.id for ec in embedded],
        embeddings=[ec.embedding for ec in embedded],
        metadatas=[
            {
                "fund_name": ec.fund_name,
                "source_url": ec.source_url,
                "ingested_at": ec.ingested_at,
            }
            for ec in embedded
        ],
        documents=[ec.text for ec in embedded],
    )
    return len(embedded)


def reindex(embedded: list[EmbeddedChunk] | None = None, client: chromadb.ClientAPI | None = None) -> int:
    """
    Idempotent rebuild: replace the collection with the given (or persisted)
    embedded chunks so a rebuild does not duplicate funds.
    """
    client = client or get_client()
    try:
        client.delete_collection(COLLECTION_NAME)
    except Exception:
        pass
    collection = get_collection(create=True, client=client)
    chunks = embedded if embedded is not None else load_embedded_chunks()
    return _upsert(collection, chunks)


def build_index_from_embeddings() -> int:
    """Re-index from whatever is persisted in data/embeddings/."""
    return reindex()


def query(
    query_embedding: list[float],
    k: int = 5,
    client: chromadb.ClientAPI | None = None,
) -> list["RetrievedChunk"]:
    """Nearest chunks for an embedding. k is small (prototype scale)."""
    collection = get_collection(create=True, client=client)
    result = collection.query(query_embeddings=[query_embedding], n_results=k)
    rows: list[RetrievedChunk] = []
    ids: list[str] = result.get("ids", [[]])[0]
    metas: list[Any] = result.get("metadatas", [[]])[0]
    documents: list[str] = result.get("documents", [[]])[0]
    distances: list[float] = result.get("distances", [[]])[0]
    for cid, meta, doc, distance in zip(ids, metas, documents, distances):
        m = meta or {}
        rows.append(
            RetrievedChunk(
                id=cid,
                fund_name=str(m.get("fund_name") or ""),
                source_url=str(m.get("source_url") or ""),
                text=str(doc or ""),
                ingested_at=str(m.get("ingested_at") or ""),
                distance=float(distance),
            )
        )
    return rows


def query_text(text: str, k: int = 5) -> list["RetrievedChunk"]:
    """Embed a query with the same MiniLM model, then retrieve nearest chunks."""
    from code.ingest.embedding import embed_text

    return query(embed_text(text), k=k)


def ingested_at_for_url(source_url: str, client: Any = None) -> str:
    """ingested_at for a specific fund page (used for the last-updated line on a
    refusal/citation when we don't run a full vector query)."""
    try:
        collection = get_collection(create=False, client=client)
        got = collection.get(where={"source_url": source_url}, include=["metadatas"])
        metas = got.get("metadatas") or []
        if metas and metas[0]:
            return str(metas[0].get("ingested_at") or "")
    except Exception:
        pass
    return ""


@dataclass
class RetrievedChunk:
    id: str
    fund_name: str
    source_url: str
    text: str
    ingested_at: str
    distance: float


def main() -> int:
    print(f"Phase 4 - Vector store (local ChromaDB, collection={COLLECTION_NAME!r})")
    try:
        count = reindex()
    except Exception as exc:
        print(f"FAIL reindex: {exc}")
        return 1
    collection = get_collection(create=False)
    print(f"Done: index rebuilt with {count} chunks; collection count={collection.count()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
