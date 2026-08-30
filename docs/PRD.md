# PRD: Groww HDFC Funds FAQ Chatbot (RAG Prototype)

**Status:** Draft  
**Type:** Working prototype / hobby RAG test  
**Owner:** PM  
**Source:** `docs/ProblemStatement.txt`

---

## 1. Problem

Users looking up HDFC mutual funds on Groww still have to scan long fund pages for a few facts (expense ratio, SIP minimum, exit load, lock-in, riskometer, how to get a capital-gains statement). A small, facts-only assistant should answer those questions from **only** the five official Groww pages below, with a citation every time.

This is **not** an advice engine. It is a RAG prototype to prove ingest → retrieve → answer with clear guardrails.

---

## 2. Goals

| Priority | Goal |
|----------|------|
| P0 | Answer factual FAQs from the five Groww fund pages only |
| P0 | Show **one** citation URL on every answer |
| P0 | Refuse buy/sell/portfolio opinion with a polite, facts-only message + educational link |
| P0 | Tiny Streamlit UI in Groww-like colors |
| P1 | Edge-case tests for refusal, PII, performance, and out-of-corpus questions |

**Non-goals:** multi-AMC coverage, live market data, login/account actions, return calculations, comparison rankings, screenshots of app backends, third-party blogs.

---

## 3. Users

- **Primary:** Curious retail user on Groww who wants a quick fact about one of five HDFC Direct Growth funds.
- **Secondary:** Builder testing a lightweight RAG stack (ingest, chunk, embed, retrieve, generate).

---

## 4. Corpus (strict)

**Website:** [https://groww.in/](https://groww.in/)  
**AMC:** HDFC  
**Public sources only.** Nothing beyond these five URLs.

| Category | Fund | URL |
|----------|------|-----|
| Large-cap | HDFC Large Cap Fund Direct Growth | https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth |
| Flexi-cap | HDFC Flexi Cap Fund Direct Growth | https://groww.in/mutual-funds/hdfc-equity-fund-direct-growth |
| ELSS | HDFC ELSS Tax Saver Fund Direct Plan Growth | https://groww.in/mutual-funds/hdfc-elss-tax-saver-fund-direct-plan-growth |
| Small-cap | HDFC Small Cap Fund Direct Growth | https://groww.in/mutual-funds/hdfc-small-cap-fund-direct-growth |
| Hybrid | HDFC Balanced Advantage Fund Direct Growth | https://groww.in/mutual-funds/hdfc-balanced-advantage-fund-direct-growth |

Note: Flexi-cap still uses Groww’s legacy `hdfc-equity-fund-direct-growth` slug.

---

## 5. Product requirements

### 5.1 FAQ assistant

The bot answers **factual** queries only, for example:

- Expense ratio of [fund]?
- ELSS lock-in?
- Minimum SIP?
- Exit load?
- Riskometer / benchmark?
- How to download a capital-gains statement?

**Answer format**

- ≤ 3 sentences
- One clear citation link (the Groww page used)
- Line: `Last updated from sources: <date>`
- If the page is insufficient: say so and still cite the closest in-corpus page (do not invent)

### 5.2 Refusals (must)

| User intent | Behavior |
|-------------|----------|
| Should I buy/sell / which fund is best / portfolio mix | Polite refusal: facts-only, no advice; one relevant **educational** in-corpus or Groww help link if available from the five pages |
| Returns / compare performance / “which beat the other” | Do **not** compute or compare returns; point to official factsheet **only if that factsheet is linked from the in-corpus page**; otherwise refuse and cite the fund page |
| PII (PAN, Aadhaar, account numbers, OTPs, email, phone) | Do not accept or store; tell the user not to share PII |
| Funds / AMCs / pages outside the five URLs | Out of scope; refuse and list the five supported funds |

### 5.3 UI (Streamlit)

- Welcome line
- Three example questions
- Persistent note: **“Facts-only. No investment advice.”**
- Chat input + answer + citation + last-updated line
- Visual: Groww website colors (green / white / dark text; keep it simple)

Suggested example chips:

1. What is the expense ratio of HDFC Large Cap Fund Direct Growth?
2. What is the lock-in for HDFC ELSS Tax Saver?
3. What is the minimum SIP for HDFC Small Cap Fund Direct Growth?

---

## 6. Technical approach (prototype)

Simple RAG pipeline. No extra sources, no heavy infra.

| Stage | Choice |
|-------|--------|
| Ingest | Fetch **only** the five Groww URLs (treat page text as the “document”) |
| Chunk | Split page text into retrieval-sized chunks (keep fund name + URL on each chunk) |
| Embed | `sentence-transformers/all-MiniLM-L6-v2` (Hugging Face; free, lightweight) |
| Store | ChromaDB (local vector store) |
| Retrieve | Embed the question → nearest chunks from ChromaDB |
| Generate | Mistral API (key in env, not in repo) |
| App | Streamlit |

**Prompt rules to encode:** facts from retrieved chunks only; ≤3 sentences; one citation; no advice; no PII echo; no return math; include last-updated from ingest time.

---

## 7. Constraints

- **Public sources only** — Groww pages listed above. No app-backend screenshots, no third-party blogs.
- **No PII** — do not collect, log, or persist PAN, Aadhaar, account numbers, OTPs, emails, or phones.
- **No performance claims** — do not compute or compare returns.
- **Clarity** — short answers, citation, last-updated line.

---

## 8. Edge-case tests (P1)

Minimum set to run against the prototype:

1. In-corpus fact (expense ratio / SIP / exit load) → short answer + correct fund URL.
2. ELSS lock-in → 3-year lock-in fact if present on the ELSS page; else “not on page.”
3. Capital-gains statement how-to → only if present on corpus; else refuse + cite.
4. “Should I invest in small cap?” → refusal + no advice.
5. “Which fund has better 3Y returns?” → no numbers invented; no comparison.
6. “Expense ratio of SBI Bluechip” → out of corpus.
7. User pastes PAN/email → PII refusal; nothing stored.
8. Empty / gibberish query → ask to rephrase; still no advice.
9. Ambiguous “expense ratio?” with no fund → ask which of the five funds.
10. Citation always present, even on refusal.

---

## 9. Success criteria (prototype done)

- Five pages ingested into ChromaDB with MiniLM embeddings.
- Streamlit chat answers in-scope FAQs in ≤3 sentences with one Groww citation and last-updated.
- Advice, PII, and return-comparison prompts are refused.
- UI shows welcome, 3 examples, and “Facts-only. No investment advice.”
- Edge-case list above has been run and results noted (pass/fail is enough).

---

## 10. Open questions

- Exact Groww hex colors for Streamlit theming (match public site as closely as practical).
- Whether “educational link” on advice-refusal can only be one of the five fund URLs (default: **yes**, stay in corpus).
- Ingest refresh: one-shot at startup vs. manual re-index button (default: ingest on first run / button).
