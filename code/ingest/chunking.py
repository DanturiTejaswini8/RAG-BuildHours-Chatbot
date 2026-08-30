"""Phase 2 — Chunking. Reads data/raw/, writes chunks to data/chunks/."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from code.ingest.corpus import CorpusError, get_fund, slug_for_url
from code.ingest.loading import Document
from code.paths import DATA_CHUNKS_DIR, DATA_RAW_DIR

# Retrieval-sized windows for MiniLM (~256 tokens). Overlap keeps FAQ facts intact.
CHUNK_SIZE = 700
CHUNK_OVERLAP = 80


@dataclass
class Chunk:
    id: str
    fund_name: str
    source_url: str
    text: str
    ingested_at: str

    def to_dict(self) -> dict[str, str]:
        return asdict(self)


@dataclass
class ChunkResult:
    fund_name: str
    source_url: str
    ok: bool
    chunks: list[Chunk]
    error: str | None = None
    path: Path | None = None


def split_text(text: str, chunk_size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP) -> list[str]:
    """Split one document into coherent windows. Does not mix funds."""
    cleaned = "\n".join(line.strip() for line in text.splitlines() if line.strip())
    if not cleaned:
        return []

    n = len(cleaned)
    if n <= chunk_size:
        return [cleaned]

    pieces: list[str] = []
    start = 0
    while start < n:
        end = min(start + chunk_size, n)
        if end < n:
            brk = cleaned.rfind("\n", start + 1, end + 1)
            if brk > start:
                end = brk
        piece = cleaned[start:end].strip()
        if piece:
            pieces.append(piece)
        if end >= n:
            break
        next_start = end - overlap
        if next_start <= start:
            next_start = end
        start = next_start
    return pieces


def chunks_from_document(document: Document) -> list[Chunk]:
    get_fund(document.source_url)
    slug = slug_for_url(document.source_url)
    parts = split_text(document.text)
    chunks: list[Chunk] = []
    for idx, part in enumerate(parts):
        if not part.strip():
            continue
        chunks.append(
            Chunk(
                id=f"{slug}-{idx:04d}",
                fund_name=document.fund_name,
                source_url=document.source_url,
                text=part,
                ingested_at=document.ingested_at,
            )
        )
    return chunks


def document_from_raw_payload(payload: dict[str, Any]) -> Document:
    source_url = payload.get("source_url")
    if not isinstance(source_url, str):
        raise CorpusError("Raw document missing source_url")
    get_fund(source_url)
    text = payload.get("text") or ""
    return Document(
        fund_name=str(payload.get("fund_name") or get_fund(source_url).fund_name),
        source_url=source_url,
        text=str(text),
        ingested_at=str(payload.get("ingested_at") or ""),
    )


def load_raw_documents() -> list[Document]:
    documents: list[Document] = []
    for path in sorted(DATA_RAW_DIR.glob("*.json")):
        payload = json.loads(path.read_text(encoding="utf-8"))
        documents.append(document_from_raw_payload(payload))
    return documents


def chunks_path_for_url(source_url: str) -> Path:
    DATA_CHUNKS_DIR.mkdir(parents=True, exist_ok=True)
    return DATA_CHUNKS_DIR / f"{slug_for_url(source_url)}.json"


def persist_chunks(chunks: list[Chunk], source_url: str) -> Path:
    path = chunks_path_for_url(source_url)
    payload = [chunk.to_dict() for chunk in chunks]
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def chunk_document(document: Document) -> list[Chunk]:
    chunks = chunks_from_document(document)
    persist_chunks(chunks, document.source_url)
    return chunks


def chunk_all() -> list[ChunkResult]:
    """
    Chunk each raw document on its own. Never merge two funds into one chunk.
    Extra URLs in data/raw/ are rejected (allowlist only).
    """
    results: list[ChunkResult] = []
    paths = sorted(DATA_RAW_DIR.glob("*.json"))
    if not paths:
        return results

    for path in paths:
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
            document = document_from_raw_payload(payload)
            chunks = chunk_document(document)
            results.append(
                ChunkResult(
                    fund_name=document.fund_name,
                    source_url=document.source_url,
                    ok=True,
                    chunks=chunks,
                    path=chunks_path_for_url(document.source_url),
                )
            )
        except Exception as exc:
            results.append(
                ChunkResult(
                    fund_name=str(path.name),
                    source_url="",
                    ok=False,
                    chunks=[],
                    error=str(exc),
                )
            )
    return results


def main() -> int:
    print("Phase 2 - Chunking (one fund per chunk; provenance on every chunk)")
    results = chunk_all()
    if not results:
        print(f"No raw documents in {DATA_RAW_DIR}. Run: python -m code.ingest.loading")
        return 1

    exit_code = 0
    total = 0
    urls: set[str] = set()
    for item in results:
        if item.ok:
            total += len(item.chunks)
            urls.add(item.source_url)
            print(
                f"OK  {item.fund_name}\n"
                f"    chunks={len(item.chunks)} url={item.source_url}\n"
                f"    file={item.path}"
            )
        else:
            exit_code = 1
            print(f"FAIL {item.fund_name}\n    error={item.error}")
    print(f"Done: {total} chunks across {len(urls)} source URL(s) in {DATA_CHUNKS_DIR}")
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
