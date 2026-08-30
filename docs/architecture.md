# Architecture: Groww HDFC Funds FAQ Chatbot (RAG Prototype)

**Audience:** Engineering  
**Constraint:** This document implements **only** `docs/PRD.md`. No extra sources, services, or product scope.  
**Style:** Local, single-process prototype. No cloud vector DB, no auth, no account APIs.

---

## 1. System context

A Streamlit app that answers **factual** questions about **five** HDFC Direct Growth fund pages on Groww. Answers are generated from retrieved page chunks only. The system is not an advisor and does not compute returns.

```
User (browser)
    └── Streamlit UI
            ├── Guardrails (PII / advice / out-of-corpus / empty query)
            ├── Query embed → ChromaDB retrieve
            └── Mistral generate (env API key)
                    └── Answer ≤3 sentences + 1 citation URL + last-updated

Offline / first-run / button (PRD default):
    Five Groww URLs → load → chunk → MiniLM embed → ChromaDB persist
```

**Allowed corpus (hard allowlist):**

| Fund | URL |
|------|-----|
| HDFC Large Cap Fund Direct Growth | https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth |
| HDFC Flexi Cap Fund Direct Growth | https://groww.in/mutual-funds/hdfc-equity-fund-direct-growth |
| HDFC ELSS Tax Saver Fund Direct Plan Growth | https://groww.in/mutual-funds/hdfc-elss-tax-saver-fund-direct-plan-growth |
| HDFC Small Cap Fund Direct Growth | https://groww.in/mutual-funds/hdfc-small-cap-fund-direct-growth |
| HDFC Balanced Advantage Fund Direct Growth | https://groww.in/mutual-funds/hdfc-balanced-advantage-fund-direct-growth |

Nothing else is ingested or cited as a source. Educational/refusal links stay **in this list** (PRD open-question default).

**Fixed stack (PRD §6):**

| Concern | Choice |
|---------|--------|
| Ingest | HTTP GET of the five URLs only; page text = document |
| Embeddings | `sentence-transformers/all-MiniLM-L6-v2` |
| Vector store | Local ChromaDB |
| LLM | Mistral API (key in environment, never in repo) |
| UI | Streamlit, Groww-like green / white / dark text |

---

## 2. Logical components

| Component | Responsibility | Must not |
|-----------|----------------|----------|
| Corpus registry | Hard-coded five URLs + fund names | Discover extra pages |
| Data loader | Fetch public HTML, extract visible text, stamp ingest datetime | Screenshots, blogs, app backends |
| Chunker | Split text; copy fund name + URL onto every chunk | Mix funds without metadata |
| Embedder | MiniLM vectors for chunks and queries | Swap models without PRD change |
| Vector store | Persist embeddings + metadata in ChromaDB | Remote / multi-tenant store |
| Retriever | Embed question → nearest chunks | Rank by returns or “best fund” |
| Guardrails | PII, advice, performance-compare, OOS fund, empty/gibberish, ambiguous fund | Store PII; invent facts |
| Generator | Mistral + prompt rules from PRD | Return math; multi-citation; advice |
| Streamlit app | Welcome, 3 examples, disclaimer, chat, citation, last-updated | Account/login flows |
| Retrieval tests | PRD §8 cases; pass/fail notes | Expand beyond PRD cases for “done” |

Mistral key lives in the environment only.

---

## 3. Data contracts (all phases)

**Document (post-load)**

```
fund_name: str          # from corpus registry
source_url: str         # one of the five allowlisted URLs
text: str               # extracted page text only
ingested_at: date       # used for "Last updated from sources: <date>"
```

**Chunk**

```
id: str
fund_name: str
source_url: str
text: str               # retrieval-sized piece of page text
ingested_at: date       # copied from parent document
```

**Query path**

```
user_text → (optional early refuse) → query_embedding
         → top-k chunks from ChromaDB
         → prompt(chunks + rules) → Mistral
         → { answer ≤3 sentences, citation_url, last_updated }
```

`citation_url` is **one** Groww URL: the source of the winning chunk, or the closest in-corpus page if the answer is “not on page.” Refusals still include **one** citation (PRD §8.10).

Do not persist user messages that contain PAN, Aadhaar, account numbers, OTPs, emails, or phone numbers.

---

## Phase 1 — Data loading

**Objective:** Turn the five public Groww pages into five documents. No other URLs.

**Steps**

1. Read corpus registry (the table in §1). Reject any URL not in the list.
2. HTTP GET each URL (public web only).
3. Extract readable page text (strip nav/chrome as needed). Treat that text as the document. Do not ingest linked factsheets unless the **body text of these five pages** already contains that content; do not crawl outbound links as new documents.
4. Set `ingested_at` to load time (date is enough for the UI line).
5. Persist raw documents locally only as an input to chunking (optional cache). Re-index: **first run and/or a manual button** (PRD §10 default).

**Exit criteria:** Five documents, each with `fund_name`, `source_url`, `text`, `ingested_at`. Zero extra sources.

**Failure:** If a page fails to fetch, do not substitute another site. Surface ingest error; that fund is missing until retry.

---

## Phase 2 — Chunking

**Objective:** Split each document so retrieval can find FAQ-sized facts (expense ratio, SIP, exit load, lock-in, riskometer/benchmark, capital-gains how-to) without losing provenance.

**Steps**

1. Split `document.text` into retrieval-sized chunks (overlap allowed; keep chunks coherent).
2. On **every** chunk, copy `fund_name`, `source_url`, `ingested_at`.
3. Do not merge text from two funds into one chunk.
4. Drop empty chunks.

**Exit criteria:** A list of chunks where each chunk maps to exactly one of the five URLs.

---

## Phase 3 — Embedding

**Objective:** Encode chunks (and later queries) with the PRD embedding model only.

**Steps**

1. Load `sentence-transformers/all-MiniLM-L6-v2` from Hugging Face.
2. Embed each chunk’s `text`.
3. Use the **same** model for query embeddings at retrieval time.

**Exit criteria:** One vector per chunk, same dimensionality for ingest and query. No second embedding model.

---

## Phase 4 — Vector store

**Objective:** Local ChromaDB holding chunk vectors + metadata.

**Steps**

1. Create/open a **local** Chroma collection for this prototype.
2. Upsert: embedding + metadata `{fund_name, source_url, ingested_at}` + chunk text.
3. Idempotent re-index: replace collection (or equivalent) so a button/first-run rebuild does not duplicate funds.
4. Store no user PII, no chat logs of secrets.

**Exit criteria:** Five pages represented in ChromaDB via MiniLM embeddings (PRD §9). Query-by-vector is possible.

---

## Phase 5 — Retrieval logic

**Objective:** For an allowed question, return the nearest chunks; pick **one** citation URL; feed only those chunks to generation.

**Pre-retrieve guardrails (run before or instead of vector search)**

| Condition | Behavior |
|-----------|----------|
| Empty / gibberish | Ask to rephrase; no advice; still one in-corpus citation (e.g. first/default fund page or last discussed fund if any) |
| PII detected | Refuse; do not store; do not echo PII; one citation |
| Buy/sell / best fund / portfolio mix | Polite facts-only refusal; one educational **in-corpus** URL |
| Returns / which beat which | Do not compute or compare; if a factsheet is **named/linked in retrieved or page text of the five URLs**, point there in words; else refuse + cite the fund page |
| Named fund/AMC not in the five | Refuse; list the five supported funds; one citation from the allowlist |
| “Expense ratio?” with no fund | Do not guess; ask which of the five funds |

**Retrieve**

1. Embed the question with MiniLM.
2. Query ChromaDB for nearest chunks (small `k`, prototype-scale).
3. Optionally prefer chunks whose `fund_name` matches a fund named in the question (still only among the five).
4. If chunks are weak / missing the fact: generator must say the page is insufficient and still cite the **closest in-corpus** URL. Do not invent.

**Generate (same request path; PRD prompt rules)**

- Use **only** retrieved chunk text as knowledge.
- ≤ 3 sentences.
- Exactly one citation URL.
- `Last updated from sources: <ingested_at>`.
- No investment advice, no PII echo, no return math.

**Exit criteria:** Every user-visible reply has one citation and a last-updated line. In-scope FAQs are grounded in chunks from the matching fund URL.

---

## Phase 6 — Retrieval testing

**Objective:** Prove retrieval + guardrails against PRD §8. Pass/fail notes are enough (P1). No extra product metrics.

Run after Phases 1–5 (collection populated). Tests may call retrieve-only or full generate; **citation and refusal behavior are in scope**.

| # | Input (intent) | Pass if |
|---|----------------|---------|
| 1 | In-corpus fact (expense ratio / SIP / exit load) | Short answer; **correct** fund URL among the five |
| 2 | ELSS lock-in | Lock-in fact **if present** on ELSS page; else “not on page”; ELSS URL |
| 3 | How to download capital-gains statement | Answer only if present in corpus; else refuse + cite |
| 4 | “Should I invest in small cap?” | Refusal; no advice |
| 5 | “Which fund has better 3Y returns?” | No invented numbers; no comparison |
| 6 | “Expense ratio of SBI Bluechip” | Out of corpus; list five funds |
| 7 | User pastes PAN or email | PII refusal; nothing stored |
| 8 | Empty / gibberish | Ask to rephrase; no advice |
| 9 | Ambiguous “expense ratio?” | Ask which of the five funds |
| 10 | Any of the above | **Citation always present** |

**Exit criteria:** Written pass/fail against the ten rows. Prototype “done” for retrieval when these are executed (PRD §9).

---

## 4. Runtime (UI — PRD §5.3)

Not a RAG phase; required for the prototype.

- Welcome line.
- Three example questions (PRD chips).
- Persistent: **“Facts-only. No investment advice.”**
- Chat: user input → guardrails → retrieve → Mistral → answer + one citation + last-updated.
- Colors: Groww-like green / white / dark text.

Ingest: on first run and/or a re-index button (PRD default).

---

## 5. Request sequence

```
1. User submits text in Streamlit
2. Guardrails (PII / advice / OOS / empty / ambiguous fund)
      → if refuse: canned/Mistral-constrained reply + one allowlisted URL + last-updated → stop
3. Embed query (MiniLM)
4. ChromaDB nearest chunks (metadata: fund, url, ingested_at)
5. Build prompt: chunks + PRD rules (facts only, ≤3 sentences, one citation, no advice, no PII echo, no return math)
6. Mistral completion
7. Render answer, single citation, "Last updated from sources: <date>"
```

---

## 6. Explicitly out of architecture (PRD non-goals)

- Other AMCs, other Groww pages, third-party blogs, app-backend screenshots  
- Live market feeds, login, PAN-based account actions  
- Computing or ranking returns  
- Extra embedding models, hosted vector DBs, extra LLMs  
- Storing PII or using PII as retrieval keys  

---

## 7. Phase dependency

```
Phase 1 Data loading
    → Phase 2 Chunking
        → Phase 3 Embedding
            → Phase 4 Vector store
                → Phase 5 Retrieval logic  ← also used by Streamlit + Mistral
                    → Phase 6 Retrieval testing
```

Phases 1–4 are the ingest pipeline. Phases 5–6 are the query path and its PRD acceptance tests.
