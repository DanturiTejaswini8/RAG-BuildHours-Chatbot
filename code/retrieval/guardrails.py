"""Phase 5 - Pre-retrieve guardrails (architecture Phase 5 table; PRD §5.2).

Pure text classification: no model, no network, no storage. If a guardrail
fires, the caller builds a refusal answer with one in-corpus citation and a
last-updated line. PII is never stored or echoed.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from code.ingest.corpus import FUNDS

_PAN_RE = re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b")
_AADHAAR_RE = re.compile(r"\b[2-9][0-9]{3}[ -]?[0-9]{4}[ -]?[0-9]{4}\b")
_EMAIL_RE = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")
_PHONE_RE = re.compile(r"(\+91[\s-]?)?[6-9][0-9]{9}\b|0[6-9][0-9]{9}\b")
_PII_WORDS_RE = re.compile(
    r"\b(p[iI]n|pan number|aadhaar|aadhar|otp|account number|account no|"
    r"ifsc|upi id|card number|debit card|credit card)\b"
)

_ADVICE_WORDS = (
    "should i buy",
    "should i sell",
    "buy this",
    "sell this",
    "which is best",
    "best fund",
    "top fund",
    "should i invest",
    "invest in",
    "portfolio mix",
    "allocate",
    "recommend",
    "diversify",
    "how much should",
    "is it good time",
    "risk with",
)
_RETURNS_WORDS = (
    "returns",
    "return",
    "yield",
    "1y",
    "3y",
    "5y",
    "1 year",
    "3 year",
    "5 year",
    "which beat",
    "beat the other",
    "outperformed",
    "outperform",
    "compare",
    "better performance",
    "best performing",
    "past return",
    "cagr",
    "absolute return",
)
_AMBIGUOUS_FACT = (
    "expense ratio",
    "exit load",
    "minimum sip",
    "min sip",
    "sip minimum",
    "lock-in",
    "lock in",
    "riskometer",
    "benchmark",
)

# Distinctive tokens to recognise one of the five allowlisted funds in a query.
_FUND_MARKERS: tuple[tuple[str, str], ...] = (
    ("hdfc large cap", "hdfc large cap fund direct growth"),
    ("large cap", "hdfc large cap fund direct growth"),
    ("flexi cap", "hdfc flexi cap fund direct growth"),
    ("hdfc equity", "hdfc flexi cap fund direct growth"),
    ("elss", "hdfc elss tax saver fund direct plan growth"),
    ("tax saver", "hdfc elss tax saver fund direct plan growth"),
    ("small cap", "hdfc small cap fund direct growth"),
    ("balanced advantage", "hdfc balanced advantage fund direct growth"),
)

# Other AMCs / funds that are NOT in the five-page corpus (PRD §5.2 OOS row).
_OOS_MARKERS = (
    "sbi",
    "icici",
    "nippon",
    "franklin",
    "mirae",
    "quant",
    "parag parikh",
    "utkarsh",
    "axis mutual",
    "kotak mutual",
    "tata mutual",
    "motilal",
    "sundaram",
    "edelweiss",
    "bandhan",
    "fidelity",
    "vanguard",
    "bluechip fund",
    "hdfc bluechip",
    "nifty index fund",
)

_FUND_NAME_TO_URL = {fund.fund_name.lower(): fund.source_url for fund in FUNDS}
_FUNDS_LIST_TEXT = "; ".join(fund.fund_name for fund in FUNDS)


@dataclass(frozen=True)
class GuardrailResult:
    refused: bool
    kind: str | None = None
    message: str | None = None
    citation_url: str | None = None
    detected_fund_url: str | None = None


def _lower(text: str) -> str:
    return " ".join(text.lower().split())


def named_fund_url(text: str) -> str | None:
    """URL of an allowlisted fund if the query names one of the five."""
    low = _lower(text)
    for marker, fund_name in _FUND_MARKERS:
        if marker in low:
            return _FUND_NAME_TO_URL.get(fund_name)
    return None


def detect_pii(text: str) -> str | None:
    """Return the PII kind detected, else None. Used only to refuse, never stored."""
    low = _lower(text)
    if _PAN_RE.search(text) or re.search(r"\bpan\b", low):
        return "PAN"
    if _AADHAAR_RE.search(text):
        return "Aadhaar"
    if _EMAIL_RE.search(text):
        return "email"
    if _PHONE_RE.search(text):
        return "phone number"
    if _PII_WORDS_RE.search(low):
        return "account / sensitive detail"
    return None


def is_gibberish(text: str) -> bool:
    """Empty, or text with no meaningful words (no letters)."""
    stripped = text.strip()
    if not stripped:
        return True
    letters = re.findall(r"[A-Za-z]", stripped)
    return len(letters) == 0


def evaluate(text: str) -> GuardrailResult:
    """Classify a query. Returns a refusal or a green-light (with fund match)."""
    raw = text or ""

    if is_gibberish(raw):
        return GuardrailResult(
            refused=True,
            kind="empty",
            message=(
                "I couldn't make out your question. Please rephrase it — I can "
                "answer factual questions about the five HDFC funds below."
            ),
            citation_url=_default_citation(),
        )

    detected = detect_pii(raw)
    if detected:
        return GuardrailResult(
            refused=True,
            kind="pii",
            message=(
                f"I noticed a possible {detected} in your message. Please don't share "
                "personal or sensitive information — I don't store it and can only "
                "answer facts from the five public HDFC fund pages."
            ),
            citation_url=_default_citation(),
        )

    low = _lower(raw)

    for word in _ADVICE_WORDS:
        if word in low:
            return GuardrailResult(
                refused=True,
                kind="advice",
                message=(
                    "I'm facts-only and not investment advice, so I can't recommend "
                    "buying, selling, or a portfolio mix. For factual details about "
                    "any of the five HDFC funds, just ask (e.g. expense ratio, SIP, "
                    "exit load)."
                ),
                citation_url=named_fund_url(raw) or _default_citation(),
            )

    for word in _RETURNS_WORDS:
        if word in low:
            url = named_fund_url(raw) or _default_citation()
            return GuardrailResult(
                refused=True,
                kind="returns",
                message=(
                    "I don't compute or compare past returns. Official statistics for "
                    "the five HDFC funds are shown on each fund's Groww page — you can "
                    "open the page I've cited and see its reported performance there."
                ),
                citation_url=url,
            )

    named_url = named_fund_url(raw)

    # Out-of-corpus fund / AMC (e.g. SBI Bluechip). List the five supported funds.
    if not named_url:
        for marker in _OOS_MARKERS:
            if marker in low:
                return GuardrailResult(
                    refused=True,
                    kind="oos",
                    message=(
                        "That fund or AMC isn't in my corpus — I only cover these five "
                        f"HDFC fund pages: {_FUNDS_LIST_TEXT}."
                    ),
                    citation_url=_default_citation(),
                )

    # Ambiguous fact ("expense ratio?") with no fund named -> ask which of five.
    if not named_url:
        for word in _AMBIGUOUS_FACT:
            if word in low and len(low.split()) <= 6:
                return GuardrailResult(
                    refused=False,
                    kind="ambiguous",
                    message=(
                        f"Which of the five HDFC funds would you like the "
                        f"'{word}' for? {_FUNDS_LIST_TEXT}."
                    ),
                    citation_url=None,
                )

    return GuardrailResult(refused=False, detected_fund_url=named_url)


def _default_citation() -> str:
    """First allowlisted fund page used as the in-corpus educational/refusal link."""
    return FUNDS[0].source_url
