"""Corpus registry: the five allowlisted Groww URLs (architecture §1)."""

from dataclasses import dataclass
from urllib.parse import urlparse


@dataclass(frozen=True)
class FundPage:
    fund_name: str
    source_url: str


FUNDS: tuple[FundPage, ...] = (
    FundPage(
        fund_name="HDFC Large Cap Fund Direct Growth",
        source_url="https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth",
    ),
    FundPage(
        fund_name="HDFC Flexi Cap Fund Direct Growth",
        source_url="https://groww.in/mutual-funds/hdfc-equity-fund-direct-growth",
    ),
    FundPage(
        fund_name="HDFC ELSS Tax Saver Fund Direct Plan Growth",
        source_url="https://groww.in/mutual-funds/hdfc-elss-tax-saver-fund-direct-plan-growth",
    ),
    FundPage(
        fund_name="HDFC Small Cap Fund Direct Growth",
        source_url="https://groww.in/mutual-funds/hdfc-small-cap-fund-direct-growth",
    ),
    FundPage(
        fund_name="HDFC Balanced Advantage Fund Direct Growth",
        source_url="https://groww.in/mutual-funds/hdfc-balanced-advantage-fund-direct-growth",
    ),
)

ALLOWED_URLS: frozenset[str] = frozenset(fund.source_url for fund in FUNDS)

_URL_TO_FUND: dict[str, FundPage] = {fund.source_url: fund for fund in FUNDS}


class CorpusError(ValueError):
    """Raised when a URL is not in the five-page allowlist."""


def get_fund(source_url: str) -> FundPage:
    fund = _URL_TO_FUND.get(source_url)
    if fund is None:
        raise CorpusError(
            f"URL is not in the corpus allowlist (architecture §1): {source_url!r}"
        )
    return fund


def slug_for_url(source_url: str) -> str:
    """Stable filename stem from the allowlisted path (no extra pages)."""
    get_fund(source_url)
    path = urlparse(source_url).path.rstrip("/")
    slug = path.rsplit("/", 1)[-1]
    if not slug:
        raise CorpusError(f"Could not derive slug from {source_url!r}")
    return slug
