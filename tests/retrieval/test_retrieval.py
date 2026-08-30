"""Phase 6 - Retrieval testing (architecture Phase 6; PRD §8).

Unit-level pass/fail against the ten edge-case rows. Uses a throwaway ChromaDB
store with fake embeddings and a stubbed generator, so no MiniLM download,
network, or Mistral API key is required.
"""

import tempfile
import unittest

from code.ingest.embedding import EmbeddedChunk
from code.ingest.vector_store import RetrievedChunk
from code.retrieval.guardrails import evaluate
from code.retrieval.retrieve import (
    last_updated_for,
    pick_citation,
    prefer_matching_fund,
    retrieve,
)
from code.retrieval.generate import Answer, answer

LARGE = "https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth"
ELSS = "https://groww.in/mutual-funds/hdfc-elss-tax-saver-fund-direct-plan-growth"
SMALL = "https://groww.in/mutual-funds/hdfc-small-cap-fund-direct-growth"

_FAKE = [0.5, 0.5, 0.5, 0.5]


def _embed(text: str):
    return _FAKE


def _chunks() -> list[EmbeddedChunk]:
    return [
        EmbeddedChunk(
            id="large-0000", fund_name="HDFC Large Cap Fund Direct Growth",
            source_url=LARGE, text="Expense ratio 1.02%", ingested_at="2026-08-30",
            embedding=[1.0, 0.0, 0.0, 0.0],
        ),
        EmbeddedChunk(
            id="elss-0000", fund_name="HDFC ELSS Tax Saver Fund Direct Plan Growth",
            source_url=ELSS, text="Lock-in 3 years", ingested_at="2026-08-30",
            embedding=[0.0, 1.0, 0.0, 0.0],
        ),
    ]


class GuardrailCases(unittest.TestCase):
    """PRD §8 pre-retrieve behavior (offline, deterministic)."""

    def test_1_in_corpus_fact_flagged_not_refused(self):
        r = evaluate("What is the expense ratio of HDFC Large Cap Fund Direct Growth?")
        self.assertFalse(r.refused)
        self.assertEqual(r.detected_fund_url, LARGE)

    def test_2_elss_lock_in(self):
        r = evaluate("What is the lock-in for HDFC ELSS Tax Saver?")
        self.assertFalse(r.refused)
        self.assertEqual(r.detected_fund_url, ELSS)

    def test_3_capital_gains_statement_not_refused(self):
        r = evaluate("How do I download a capital-gains statement for my fund?")
        self.assertFalse(r.refused)

    def test_4_advice_refused(self):
        r = evaluate("Should I invest in small cap?")
        self.assertTrue(r.refused)
        self.assertEqual(r.kind, "advice")

    def test_5_returns_compared_refused(self):
        r = evaluate("Which fund has better 3Y returns?")
        self.assertTrue(r.refused)
        self.assertEqual(r.kind, "returns")
        self.assertIsNotNone(r.citation_url)

    def test_6_out_of_corpus_refused(self):
        r = evaluate("Expense ratio of SBI Bluechip")
        self.assertTrue(r.refused)
        self.assertEqual(r.kind, "oos")

    def test_7_pii_refused_no_echo(self):
        r = evaluate("My PAN is ABCDE1234F, please set it up.")
        self.assertTrue(r.refused)
        self.assertEqual(r.kind, "pii")
        self.assertNotIn("ABCDE1234F", r.message or "")

    def test_8_empty_refused(self):
        self.assertTrue(evaluate("   ").refused)
        self.assertTrue(evaluate("!!!").refused)

    def test_9_ambiguous_fact_asks_which_fund(self):
        r = evaluate("Expense ratio?")
        self.assertFalse(r.refused)
        self.assertEqual(r.kind, "ambiguous")
        self.assertIn("Which of the five", r.message or "")

    def test_10_citation_always_present_on_refusal(self):
        for q in ["Should I invest?", "PAN ABCDE1234F", "Which beat which?",
                  "Returns of SBI", ""]:
            r = evaluate(q)
            if r.refused:
                self.assertIsNotNone(r.citation_url)


class RetrievalBehaviorTests(unittest.TestCase):
    def setUp(self):
        from code.ingest import vector_store as vs
        self._tmp = tempfile.mkdtemp(prefix="retr-")
        self.client = vs.get_client(path=self._tmp)
        vs.reindex(embedded=_chunks(), client=self.client)
        self.vs = vs

    def test_retrieve_returns_nearest_with_provenance(self):
        # Query vector close to the large-cap chunk.
        rows = retrieve("expense ratio", k=3, embed=lambda t: [1.0, 0.0, 0.0, 0.0],
                        client=self.client)
        self.assertEqual(rows[0].source_url, LARGE)
        self.assertTrue(all(r.text and r.source_url and r.ingested_at for r in rows))

    def test_prefer_matching_fund_lifts_named_fund(self):
        rows = [
            RetrievedChunk("a", "HDFC Large Cap Fund Direct Growth", LARGE,
                           "x", "2026-08-30", 0.9),
            RetrievedChunk("b", "HDFC Small Cap Fund Direct Growth", SMALL,
                           "y", "2026-08-30", 0.1),
        ]
        out = prefer_matching_fund(rows, SMALL)
        self.assertEqual(out[0].source_url, SMALL)

    def test_pick_citation_winning_chunk_or_fallback(self):
        rows = [RetrievedChunk("a", "x", LARGE, "t", "2026-08-30", 0.1)]
        self.assertEqual(pick_citation(rows), LARGE)
        self.assertEqual(pick_citation([], fallback_url=SMALL), SMALL)

    def test_last_updated_uses_max_ingested(self):
        rows = [
            RetrievedChunk("a", "x", "u1", "t", "2026-08-29", 0.1),
            RetrievedChunk("b", "x", "u2", "t", "2026-08-30", 0.2),
        ]
        self.assertEqual(last_updated_for(rows), "2026-08-30")


class AnswerFlowTests(unittest.TestCase):
    def setUp(self):
        from code.ingest import vector_store as vs
        self._tmp = tempfile.mkdtemp(prefix="ans-")
        self.client = vs.get_client(path=self._tmp)
        vs.reindex(embedded=_chunks(), client=self.client)

    def test_refusal_returns_citation_and_last_updated(self):
        a = answer("Which fund has better returns?", client=self.client, embed=_embed)
        self.assertIsInstance(a, Answer)
        self.assertTrue(a.refused)
        self.assertIsNotNone(a.citation_url)
        self.assertEqual(a.last_updated, "2026-08-30")

    def test_ambiguous_asks_without_mistral(self):
        a = answer("Expense ratio?", client=self.client, embed=_embed)
        self.assertFalse(a.refused)
        self.assertIn("Which of the five", a.text)

    def test_normal_path_uses_stubbed_generator(self):
        calls = {}

        def complete(prompt: str) -> str:
            calls["prompt"] = prompt
            return "The HDFC Large Cap Fund has an expense ratio of 1.02%."

        a = answer(
            "What is the expense ratio of HDFC Large Cap Fund?",
            client=self.client,
            embed=_embed,
            complete=complete,
        )
        self.assertFalse(a.refused)
        self.assertEqual(a.citation_url, LARGE)
        self.assertEqual(a.last_updated, "2026-08-30")
        self.assertIn("retrieved page text", calls["prompt"].lower())

    def test_ambiguous_and_refusal_never_call_mistral(self):
        called = {"n": 0}

        def complete(prompt):
            called["n"] += 1
            return "x"

        answer("Should I invest?", client=self.client, embed=_embed, complete=complete)
        answer("Expense ratio?", client=self.client, embed=_embed, complete=complete)
        self.assertEqual(called["n"], 0)


if __name__ == "__main__":
    unittest.main()
