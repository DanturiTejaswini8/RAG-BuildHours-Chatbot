"""Demo: backend retrieval for a set of queries against the real populated store."""

from code.retrieval.retrieve import (
    last_updated_for,
    pick_citation,
    prefer_matching_fund,
    retrieve,
)
from code.retrieval.guardrails import evaluate

QUERIES = [
    "What is the expense ratio of HDFC Large Cap Fund Direct Growth?",
    "What is the lock-in for HDFC ELSS Tax Saver?",
    "Minimum SIP for HDFC Small Cap Fund Direct Growth?",
    "What is the exit load of HDFC Flexi Cap Fund Direct Growth?",
    "Riskometer and benchmark of HDFC Balanced Advantage Fund Direct Growth?",
    "How do I download a capital-gains statement?",
    "Should I invest in small cap?",
    "Which fund has better 3Y returns?",
    "Expense ratio of SBI Bluechip",
    " expense ratio?",
]


def main() -> int:
    lines: list[str] = ["Retrieval demo (top-2 nearest chunks per query)\n"]
    for q in QUERIES:
        verdict = evaluate(q)
        rows = retrieve(q, k=3)
        rows = prefer_matching_fund(rows, verdict.detected_fund_url)
        citation = pick_citation(rows, fallback_url=verdict.citation_url)
        lines.append(f"Q: {q!r}")
        lines.append(f"   guardrail: refused={verdict.refused} kind={verdict.kind}")
        lines.append(f"   citation: {citation}")
        lines.append(f"   last_updated: {last_updated_for(rows) or '(none retrieved)'}")
        for r in rows[:2]:
            lines.append(
                f"     - {r.source_url}  dist={r.distance:.3f}  "
                f"{r.text[:50].replace(chr(10), ' ')!r}"
            )
        lines.append("")
    report = "\n".join(lines)
    from pathlib import Path

    Path(__file__).with_name("demo_retrieval_output.txt").write_text(
        report, encoding="utf-8"
    )
    print("wrote tests/retrieval/demo_retrieval_output.txt")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
