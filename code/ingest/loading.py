"""Phase 1 — Data loading. Writes documents to data/raw/."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from datetime import date
from typing import Any

import requests
from bs4 import BeautifulSoup

from code.ingest.corpus import FUNDS, CorpusError, FundPage, get_fund, slug_for_url
from code.paths import DATA_RAW_DIR

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)
REQUEST_TIMEOUT_SEC = 45

_CHROME_TAGS = (
    "script",
    "style",
    "noscript",
    "svg",
    "header",
    "footer",
    "nav",
    "aside",
    "form",
    "iframe",
)
_WHITESPACE_RE = re.compile(r"\n{3,}")
_FOOTER_MARKERS = (
    "\nVaishnavi Tech Park",
    "\nHome\n>\nMutual Funds\n>",
    "\nGROWW\nAbout Us",
    "\nDownload the App\nGROWW",
)


@dataclass
class Document:
    fund_name: str
    source_url: str
    text: str
    ingested_at: str

    def to_dict(self) -> dict[str, str]:
        return asdict(self)


@dataclass
class LoadResult:
    fund_name: str
    source_url: str
    ok: bool
    document: Document | None = None
    error: str | None = None


def extract_page_text(html: str, fund_name: str | None = None) -> str:
    """Readable page text only. Strip chrome. Do not follow outbound links."""
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(_CHROME_TAGS):
        tag.decompose()
    text = soup.get_text(separator="\n", strip=True)
    text = _WHITESPACE_RE.sub("\n\n", text).strip()
    return _trim_site_chrome(text, fund_name)


def _trim_site_chrome(text: str, fund_name: str | None) -> str:
    """Drop Groww global menu/footer that is not in semantic nav/footer tags."""
    cut = len(text)
    for marker in _FOOTER_MARKERS:
        idx = text.find(marker)
        if idx != -1:
            cut = min(cut, idx)
    text = text[:cut].strip()

    start_candidates = [i for i in (text.find("NAV:"), text.find("Min. for SIP")) if i != -1]
    start = min(start_candidates) if start_candidates else 0
    body = text[start:].strip() if start else text
    if fund_name and not body.startswith(fund_name):
        body = f"{fund_name}\n{body}"
    return body


def fetch_html(source_url: str) -> str:
    get_fund(source_url)
    response = requests.get(
        source_url,
        headers={"User-Agent": USER_AGENT, "Accept": "text/html,application/xhtml+xml"},
        timeout=REQUEST_TIMEOUT_SEC,
    )
    response.raise_for_status()
    return response.text


def document_from_html(fund: FundPage, html: str, ingested_at: date | None = None) -> Document:
    text = extract_page_text(html, fund_name=fund.fund_name)
    if not text:
        raise ValueError(f"No readable text extracted from {fund.source_url}")
    day = ingested_at or date.today()
    return Document(
        fund_name=fund.fund_name,
        source_url=fund.source_url,
        text=text,
        ingested_at=day.isoformat(),
    )


def raw_document_path(source_url: str):
    DATA_RAW_DIR.mkdir(parents=True, exist_ok=True)
    return DATA_RAW_DIR / f"{slug_for_url(source_url)}.json"


def persist_document(document: Document) -> None:
    path = raw_document_path(document.source_url)
    payload: dict[str, Any] = document.to_dict()
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def load_fund(fund: FundPage, ingested_at: date | None = None) -> Document:
    """HTTP GET one allowlisted page. Persist JSON document on success."""
    html = fetch_html(fund.source_url)
    document = document_from_html(fund, html, ingested_at=ingested_at)
    persist_document(document)
    return document


def load_url(source_url: str, ingested_at: date | None = None) -> Document:
    """Load by URL. Rejects anything not in the five-page registry."""
    return load_fund(get_fund(source_url), ingested_at=ingested_at)


def load_all(ingested_at: date | None = None) -> list[LoadResult]:
    """
    Fetch only the corpus registry. A failed page is reported and skipped;
    no substitute URL is used (architecture Phase 1 failure rule).
    """
    results: list[LoadResult] = []
    for fund in FUNDS:
        try:
            document = load_fund(fund, ingested_at=ingested_at)
            results.append(
                LoadResult(
                    fund_name=fund.fund_name,
                    source_url=fund.source_url,
                    ok=True,
                    document=document,
                )
            )
        except CorpusError:
            raise
        except Exception as exc:
            results.append(
                LoadResult(
                    fund_name=fund.fund_name,
                    source_url=fund.source_url,
                    ok=False,
                    error=str(exc),
                )
            )
    return results


def main() -> int:
    print("Phase 1 - Data loading (five Groww URLs only)")
    results = load_all()
    exit_code = 0
    for item in results:
        if item.ok and item.document:
            print(
                f"OK  {item.fund_name}\n"
                f"    {item.source_url}\n"
                f"    chars={len(item.document.text)} ingested_at={item.document.ingested_at}\n"
                f"    file={raw_document_path(item.source_url)}"
            )
        else:
            exit_code = 1
            print(
                f"FAIL {item.fund_name}\n"
                f"    {item.source_url}\n"
                f"    error={item.error}\n"
                f"    (no substitute source; retry this URL only)"
            )
    ok_n = sum(1 for item in results if item.ok)
    print(f"Done: {ok_n}/{len(results)} documents in {DATA_RAW_DIR}")
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
