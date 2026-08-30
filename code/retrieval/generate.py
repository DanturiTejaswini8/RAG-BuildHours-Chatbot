"""Phase 5 - Generate (architecture §5 request sequence; PRD §5.1 / §8).

Mistral completion with the PRD prompt rules, plus the top-level orchestrator
`answer()` that runs guardrails -> retrieve -> generate and always returns one
citation and a last-updated line. The Mistral key comes from the environment
(MISTRAL_API_KEY) and is never stored in the repo.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

import requests
from dotenv import load_dotenv

# Load API keys from a local .env (never committed — see .gitignore and .env.example).
load_dotenv(Path(__file__).resolve().parent.parent.parent / ".env")

from code.ingest.corpus import FUNDS
from code.ingest.vector_store import RetrievedChunk
from code.retrieval import guardrails
from code.retrieval.retrieve import (
    DEFAULT_K,
    last_updated_for,
    pick_citation,
    prefer_matching_fund,
    retrieve,
)
from code.ingest.vector_store import ingested_at_for_url

MISTRAL_URL = "https://api.mistral.ai/v1/chat/completions"
MISTRAL_MODEL = os.environ.get("MISTRAL_MODEL", "mistral-small-latest")
MISTRAL_KEY_ENV = "MISTRAL_API_KEY"

_PROMPT_RULES = (
    "You are a facts-only assistant for exactly these HDFC Direct Growth fund pages. "
    "Answer using ONLY the retrieved page text below. Rules:\n"
    "- Facts only; no investment advice, no buy/sell opinion, no portfolio advice.\n"
    "- Never compute or compare returns; never invent numbers.\n"
    "- Answer in at most 3 sentences.\n"
    "- Do not echo or request any personal/sensitive info (PAN, Aadhaar, phones, emails).\n"
    "- If the retrieved text does not contain the fact, say the page is insufficient "
    "and do not guess.\n"
    "Retrieved page text (chunks):\n"
)


@dataclass(frozen=True)
class Answer:
    text: str
    citation_url: str | None
    last_updated: str
    refused: bool = False


def build_prompt(question: str, chunks: list[RetrievedChunk]) -> str:
    """Chunks + PRD rules. Only retrieved text is knowledge."""
    if not chunks:
        return _PROMPT_RULES + "\n(no retrieved chunks)\n" + f"\nQuestion: {question}"
    block = "\n---\n".join(f"[{c.fund_name}] {c.text}" for c in chunks)
    return _PROMPT_RULES + block + f"\n\nQuestion: {question}"


def mistral_complete(
    prompt: str,
    key: str | None = None,
    model: str = MISTRAL_MODEL,
) -> str:
    """Call Mistral chat completions. Raises if MISTRAL_API_KEY is not set."""
    api_key = key or os.environ.get(MISTRAL_KEY_ENV)
    if not api_key:
        raise RuntimeError(
            f"{MISTRAL_KEY_ENV} is not set. Set it in the environment to call Mistral."
        )
    response = requests.post(
        MISTRAL_URL,
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        json={
            "model": model,
            "messages": [
                {"role": "system", "content": _PROMPT_RULES},
                {"role": "user", "content": prompt},
            ],
            "max_tokens": 250,
            "temperature": 0.1,
        },
        timeout=60,
    )
    response.raise_for_status()
    data = response.json()
    try:
        return data["choices"][0]["message"]["content"].strip()
    except (KeyError, IndexError) as exc:
        raise RuntimeError(f"Unexpected Mistral response: {data}") from exc


def answer(
    question: str,
    k: int = DEFAULT_K,
    embed: Callable[[str], list[float]] | None = None,
    client: Any = None,
    complete: Callable[[str], str] | None = None,
) -> Answer:
    """Full request path: guardrails -> embed/retrieve -> generate.

    ``complete`` is the Mistral call (injectable for tests); default uses the env key.
    Always returns a citation_url and a last-updated line (refusals included).
    """
    verdict = guardrails.evaluate(question)
    fund_url = verdict.detected_fund_url

    chunks: list[RetrievedChunk] = []
    if not (verdict.refused and verdict.kind in ("empty", "pii")):
        # Retrieve so the citation/last-updated always map to a real in-corpus page.
        # When a fund is detected, pull a larger pool so the fund-specific facts
        # (e.g. expense ratio, SIP minimum) are present before we filter to them.
        pool_k = 200 if fund_url else k
        chunks = retrieve(
            question, k=pool_k, embed=embed or _default_embed, client=client
        )
        chunks = prefer_matching_fund(chunks, fund_url)

    citation = pick_citation(
        chunks, fallback_url=verdict.citation_url or FUNDS[0].source_url
    )
    last_updated = last_updated_for(chunks)
    if not last_updated and citation:
        last_updated = ingested_at_for_url(citation, client=client)

    if verdict.refused:
        return Answer(
            text=verdict.message or "",
            citation_url=citation,
            last_updated=last_updated,
            refused=True,
        )

    if verdict.kind == "ambiguous":
        return Answer(
            text=verdict.message or "",
            citation_url=citation,
            last_updated=last_updated,
            refused=False,
        )

    generator = complete or mistral_complete
    prompt = build_prompt(question, chunks)
    text = generator(prompt)
    return Answer(
        text=text,
        citation_url=citation,
        last_updated=last_updated,
        refused=False,
    )


def _default_embed(text: str) -> list[float]:
    from code.ingest.embedding import embed_text

    return embed_text(text)
