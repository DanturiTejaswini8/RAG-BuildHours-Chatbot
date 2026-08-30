"""Minimal terminal chatbot - backend only (no Streamlit).

Lets you type a question normally and get the answer normally.

Usage:
    python -m code.cli
    python -m code.cli "What is the lock-in for HDFC ELSS Tax Saver?"
"""

from __future__ import annotations

import sys

from code.paths import PROJECT_ROOT
from code.retrieval.generate import answer


def _print_answer(q: str) -> None:
    a = answer(q)
    print(f"\nQ: {q}")
    print(f"A: {a.text}")
    print(f"Source: {a.citation_url}")
    print(f"Last updated from sources: {a.last_updated}")


def main() -> int:
    args = sys.argv[1:]
    if args:
        _print_answer(" ".join(args))
        return 0

    print("Terminal FAQ bot (backend only). Type a question; type 'quit' to exit.\n")
    while True:
        try:
            q = input("> ")
        except (EOFError, KeyboardInterrupt):
            print("\nbye")
            return 0
        if q.strip().lower() in ("quit", "exit", "q"):
            print("bye")
            return 0
        if not q.strip():
            continue
        try:
            _print_answer(q)
        except Exception as exc:  # noqa: BLE001 - keep the loop alive
            print(f"\nError: {exc}")
        print()


if __name__ == "__main__":
    raise SystemExit(main())