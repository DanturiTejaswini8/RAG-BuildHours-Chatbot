"""Phase 3 - Embedding. MiniLM (all-MiniLM-L6-v2). Writes to data/embeddings/."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from sentence_transformers import SentenceTransformer

from code.ingest.chunking import Chunk
from code.ingest.corpus import CorpusError, get_fund, slug_for_url
from code.paths import DATA_CHUNKS_DIR, DATA_EMBEDDINGS_DIR

# Fixed PRD model (architecture §1 / §3). No second embedding model.
EMBEDDING_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
EMBEDDING_DIM = 384

_MODEL: SentenceTransformer | None = None


def get_model() -> SentenceTransformer:
    """Lazy singleton so import never downloads; first call loads from Hugging Face."""
    global _MODEL
    if _MODEL is None:
        _MODEL = SentenceTransformer(EMBEDDING_MODEL)
    return _MODEL


def embed_texts(texts: list[str]) -> list[list[float]]:
    """Encode a batch of texts. Same model as ingest and query (PRD §6)."""
    vectors = get_model().encode(
        texts,
        normalize_embeddings=True,
        convert_to_numpy=True,
    )
    return [v.tolist() for v in vectors]


def embed_text(text: str) -> list[float]:
    """Embed a single text (queries reuse the same function at retrieval time)."""
    return embed_texts([text])[0]


@dataclass
class EmbeddedChunk:
    id: str
    fund_name: str
    source_url: str
    text: str
    ingested_at: str
    embedding: list[float]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def load_chunks() -> list[Chunk]:
    """Read persisted chunks from data/chunks/. Reject any URL outside allowlist."""
    chunks: list[Chunk] = []
    for path in sorted(DATA_CHUNKS_DIR.glob("*.json")):
        payload = json.loads(path.read_text(encoding="utf-8"))
        for item in payload:
            source_url = item.get("source_url")
            if not isinstance(source_url, str):
                raise CorpusError("Chunk missing source_url")
            get_fund(source_url)
            chunks.append(
                Chunk(
                    id=str(item.get("id") or ""),
                    fund_name=str(item.get("fund_name") or ""),
                    source_url=source_url,
                    text=str(item.get("text") or ""),
                    ingested_at=str(item.get("ingested_at") or ""),
                )
            )
    return chunks


def embed_chunks(chunks: list[Chunk]) -> list[EmbeddedChunk]:
    """Embed every non-empty chunk. Drops empty chunks (architecture Phase 2 rule)."""
    if not chunks:
        return []
    vectors = embed_texts([c.text for c in chunks])
    embedded: list[EmbeddedChunk] = []
    for chunk, vector in zip(chunks, vectors):
        if not chunk.text.strip():
            continue
        embedded.append(
            EmbeddedChunk(
                id=chunk.id,
                fund_name=chunk.fund_name,
                source_url=chunk.source_url,
                text=chunk.text,
                ingested_at=chunk.ingested_at,
                embedding=vector,
            )
        )
    return embedded


def embeddings_path_for_url(source_url: str) -> Path:
    DATA_EMBEDDINGS_DIR.mkdir(parents=True, exist_ok=True)
    return DATA_EMBEDDINGS_DIR / f"{slug_for_url(source_url)}.json"


def persist_embeddings(embedded_chunks: list[EmbeddedChunk], source_url: str) -> Path:
    """Write embedded chunks grouped by source URL (one file per fund)."""
    path = embeddings_path_for_url(source_url)
    payload = [ec.to_dict() for ec in embedded_chunks]
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return path


def load_embedded_chunks() -> list[EmbeddedChunk]:
    """Read persisted embedded chunks from data/embeddings/."""
    embedded: list[EmbeddedChunk] = []
    for path in sorted(DATA_EMBEDDINGS_DIR.glob("*.json")):
        payload = json.loads(path.read_text(encoding="utf-8"))
        for item in payload:
            embedded.append(
                EmbeddedChunk(
                    id=str(item.get("id") or ""),
                    fund_name=str(item.get("fund_name") or ""),
                    source_url=str(item.get("source_url") or ""),
                    text=str(item.get("text") or ""),
                    ingested_at=str(item.get("ingested_at") or ""),
                    embedding=[float(v) for v in item.get("embedding") or []],
                )
            )
    return embedded


def embed_all() -> list[EmbeddedChunk]:
    """Embed every chunk currently in data/chunks/ and persist grouped by fund."""
    chunks = load_chunks()
    embedded = embed_chunks(chunks)
    by_url: dict[str, list[EmbeddedChunk]] = {}
    for ec in embedded:
        by_url.setdefault(ec.source_url, []).append(ec)
    for source_url, group in sorted(by_url.items()):
        persist_embeddings(group, source_url)
    return embedded


def main() -> int:
    print(f"Phase 3 - Embedding ({EMBEDDING_MODEL}, dim={EMBEDDING_DIM})")
    try:
        embedded = embed_all()
    except Exception as exc:
        print(f"FAIL embed_all: {exc}")
        return 1
    if not embedded:
        print(f"No chunks in {DATA_CHUNKS_DIR}. Run: python -m code.ingest.chunking")
        return 1

    urls: set[str] = set()
    for ec in embedded:
        urls.add(ec.source_url)
    print(
        f"Done: {len(embedded)} embedded chunks across {len(urls)} fund(s) "
        f"in {DATA_EMBEDDINGS_DIR}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
