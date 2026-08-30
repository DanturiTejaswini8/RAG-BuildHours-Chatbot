"""Phase 5 - Retrieval logic (architecture Phase 5).

Embed the question with MiniLM, pull the nearest chunks from the local ChromaDB
store, prefer chunks whose fund matches a fund named in the question, and pick
exactly one citation URL. Never ranks by returns.
"""

from __future__ import annotations

from typing import Any, Callable

from code.ingest.embedding import embed_text
from code.ingest.vector_store import RetrievedChunk, get_collection, query

DEFAULT_K = 5


def retrieve(
    question: str,
    k: int = DEFAULT_K,
    embed: Callable[[str], list[float]] = embed_text,
    client: Any = None,
) -> list[RetrievedChunk]:
    """Embed the question and return the nearest chunks (small k)."""
    query_embedding = embed(question)
    return query(query_embedding, k=k, client=client)


def prefer_matching_fund(
    chunks: list[RetrievedChunk], fund_url: str | None
) -> list[RetrievedChunk]:
    """Keep only chunks from the fund named in the question (fall back to all).

    Receives a larger pooled result set; if any chunk matches the detected fund,
    only those chunks are returned so the model never sees another fund's data.
    """
    if not fund_url:
        return chunks[:5]
    matching = [c for c in chunks if c.source_url == fund_url]
    if matching:
        return matching[:5]
    return chunks[:5]


def pick_citation(
    chunks: list[RetrievedChunk],
    fallback_url: str | None = None,
) -> str | None:
    """One citation URL: winning chunk, else the fallback (closest in-corpus)."""
    if chunks:
        return chunks[0].source_url
    return fallback_url


def last_updated_for(chunks: list[RetrievedChunk]) -> str:
    """Max ingested_at among the evidence chunks (drives the 'last updated' line)."""
    dates = [c.ingested_at for c in chunks if c.ingested_at]
    if not dates:
        return ""
    return max(dates)
