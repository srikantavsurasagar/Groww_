# PRD — Groww Mutual Fund FAQ Assistant (RAG Demo)

**Product:** Facts-only FAQ assistant for HDFC Mutual Fund schemes on Groww
**Reference product:** [Groww](https://groww.in)
**Document type:** Product Requirements Document (demo project)
**Status:** Draft for build
**Source:** `ProblemStatement.txt` (this folder)

---

## 1. Overview

We are building a small, working FAQ assistant that answers **factual questions** about a fixed set of HDFC Mutual Fund schemes using **only** official public Groww pages. Every answer must cite exactly **one source link**. The assistant must **never give investment advice** or make performance claims.

The product is a demo, but it must look and feel like a professional feature Groww could ship: a clean, Claude/ChatGPT-style chat interface with the input box pinned to the bottom, answers flowing above, a welcome message, three example questions, and a persistent "Facts-only. No investment advice." disclaimer.

A core engineering requirement is that **each stage of the RAG pipeline is explicit and independently implemented**: **Loading → Chunking → Embedding → Retrieval → Generation**.

---

## 2. Problem Statement

Retail users comparing mutual fund schemes, and support/content teams handling repetitive mutual fund questions, need fast, trustworthy answers to factual scheme questions — expense ratio, exit load, minimum SIP, ELSS lock-in, riskometer, benchmark, and how to download statements. Today this information is scattered across long scheme pages and is easy to misread, and generic chatbots blur facts with advice.

**We will solve this with a retrieval-augmented FAQ assistant** that answers strictly from an approved corpus of official pages, always shows its source, and politely refuses opinionated or portfolio questions.

---

## 3. Goals & Success Metrics

### Goals
1. Deliver a working RAG prototype that answers factual HDFC scheme questions accurately from the approved corpus.
2. Guarantee source transparency: **100% of answers include one citation link**.
3. Enforce facts-only behavior: refuse advice, recommendations, comparisons of returns, and portfolio questions.
4. Provide a polished, Groww-quality chat UI suitable for a demo.
5. Make every RAG stage (Loading, Chunking, Embedding, Retrieval, Generation) explicit, inspectable, and phase-separated.

### Success Metrics (demo acceptance)

| Metric | Target |
|---|---|
| Answers with a valid source link | 100% |
| Factual accuracy against approved pages (curated test set) | ≥ 95% |
| Advice/portfolio questions correctly refused | 100% |
| Answers within the ≤ 3 sentence limit | 100% |
| Answers including "Last updated from sources:" | 100% |
| PII accepted or stored | 0 instances |
| Median response latency (retrieval + generation) | ≤ 5 seconds |
| Example questions answerable on first load | 3 of 3 |

---

## 4. Target Users

| Persona | Need |
|---|---|
| **Retail investor comparing schemes** | Quick, factual answers (expense ratio, exit load, minimum SIP, lock-in) with a trustworthy source. |
| **Support / content team** | A reliable reference tool for repetitive mutual fund questions, reducing lookup time and misquotes. |

---

## 5. Scope

### 5.1 In Scope
- One AMC: **HDFC Mutual Fund**.
- Four scheme pages across categories (Large Cap, Flexi Cap, ELSS, Mid Cap) plus the AMC overview page.
- A working FAQ assistant over that fixed corpus.
- Factual answering with exactly one citation per answer.
- Advice/portfolio refusal with a polite, facts-only message and a relevant educational link.
- Polished chat UI with welcome line, 3 example questions, persistent disclaimer, bottom input box.
- Explicit, phased RAG implementation (Loading, Chunking, Embedding, Retrieval, Generation).

### 5.2 Out of Scope
- Scraping any internal links or pages beyond the five approved URLs.
- Any AMC other than HDFC Mutual Fund.
- Investment advice, recommendations, buy/sell guidance, or portfolio analysis.
- Return calculations, return comparisons, or performance claims.
- Handling or storing PII (PAN, Aadhaar, account numbers, OTPs, emails, phone numbers).
- User accounts, authentication, persistence of chat history across sessions, or analytics beyond demo needs.
- Live/real-time data feeds or automatic re-crawling on a schedule (manual refresh is sufficient for the demo).
- Mobile-native apps.

---

## 6. Corpus Definition

**AMC:** HDFC Mutual Fund
**Source policy:** Public sources only. Only the five URLs below. No third-party blogs, no screenshots of app back-ends, no internal links discovered on these pages.

| # | Page | Category | URL |
|---|---|---|---|
| 1 | AMC overview — HDFC Mutual Fund | AMC | https://groww.in/mutual-funds/amc/hdfc-mutual-funds |
| 2 | HDFC Large Cap Fund Direct Growth | Large Cap | https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth |
| 3 | HDFC Flexi Cap Direct Plan Growth | Flexi Cap | https://groww.in/mutual-funds/hdfc-equity-fund-direct-growth |
| 4 | HDFC ELSS Tax Saver Fund Direct Plan Growth | ELSS | https://groww.in/mutual-funds/hdfc-elss-tax-saver-fund-direct-plan-growth |
| 5 | HDFC Mid Cap Fund Direct Growth | Mid Cap | https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth |

**Hard rule:** Do **not** follow, scrape, or index internal links or any pages other than the five listed above.

---

## 7. Functional Requirements

### 7.1 Question Answering (Facts Only)

| ID | Requirement | Priority |
|---|---|---|
| FR-1 | The assistant answers factual queries about the in-scope schemes, including: expense ratio, exit load, minimum SIP / minimum investment, ELSS lock-in, riskometer, benchmark, and how to download statements / capital-gains statements. | Must |
| FR-2 | Answers are grounded only in retrieved content from the approved corpus. If the corpus does not contain the answer, the assistant says it cannot find the fact in the approved sources and links the most relevant approved page. | Must |
| FR-3 | Every answer includes **exactly one** clear, clickable source link pointing to one of the five approved URLs. | Must |
| FR-4 | Each answer is **≤ 3 sentences**. | Must |
| FR-5 | Each answer ends with `Last updated from sources: <date>` reflecting when the corpus was last loaded/refreshed. | Must |
| FR-6 | Answers do not compute, compare, or claim returns or performance. If asked about returns, link to the official factsheet or the relevant approved page instead. | Must |
| FR-7 | When the user names a scheme, the assistant answers for that scheme. When ambiguous, it asks a single clarifying question listing the in-scope schemes. | Should |

### 7.2 Advice / Opinion Refusal

| ID | Requirement | Priority |
|---|---|---|
| FR-8 | Refuse opinionated, advisory, or portfolio questions (e.g., "Should I buy?", "Is this a good investment?", "Which fund will give the best returns?") with a polite, facts-only message. | Must |
| FR-9 | The refusal message includes a relevant **educational link** from an approved source and a one-line reminder that the assistant provides facts only, not advice. | Must |
| FR-10 | Refusals are clearly distinguishable from factual answers and never include a recommendation, ranking, or prediction. | Must |

### 7.3 PII Handling

| ID | Requirement | Priority |
|---|---|---|
| FR-11 | The assistant must not accept, request, echo, or store PAN, Aadhaar, account numbers, OTPs, emails, or phone numbers. | Must |
| FR-12 | If a user includes PII in a question, the assistant responds with a short privacy notice, does not repeat the PII, does not forward it to the LLM as part of the grounded answer, and does not persist it. | Must |
| FR-13 | No PII is written to logs, the vector store, or any chat transcript. | Must |

### 7.4 Conversation & UI

| ID | Requirement | Priority |
|---|---|---|
| FR-14 | On first load, show a welcome line, three clickable example questions, and the note **"Facts-only. No investment advice."** | Must |
| FR-15 | Layout follows a Claude/ChatGPT pattern: conversation and answers in the main area, question input pinned at the bottom. | Must |
| FR-16 | Answers render as chat bubbles/cards with readable typography, clear scheme context, and a visually distinct citation/source element. | Must |
| FR-17 | Include a visible source card/components showing the cited page title and URL. | Should |
| FR-18 | Show a loading/typing indicator while retrieval and generation run. | Should |
| FR-19 | The disclaimer "Facts-only. No investment advice." is persistently visible (e.g., under the input box and/or in the header). | Must |
| FR-20 | UI is responsive and usable on desktop and mobile widths; desktop is the primary demo target. | Should |
| FR-21 | Support multi-turn conversation within a session, with follow-ups resolving to the current scheme context when clear. | Should |
| FR-22 | Provide a visible way to start a new chat and clear the session. | Should |

### 7.5 Transparency

| ID | Requirement | Priority |
|---|---|---|
| FR-23 | Expose the "Last updated from sources" timestamp per answer. | Must |
| FR-24 | (Demo aid) Optionally expose retrieved chunks and similarity scores in a developer/debug view. | Could |

---

## 8. RAG Architecture

The pipeline is split into explicit, independently implemented stages. Each stage is a distinct implementation phase (see §12).

### 8.1 Loading
- Fetch only the five approved URLs.
- Extract main textual content (scheme name, category, expense ratio, exit load, minimum SIP, lock-in, riskometer, benchmark, statement-download guidance, and any relevant scheme metadata).
- Preserve page URL and page title as metadata.
- Store the raw extracted text with a fetch timestamp.
- No crawling of internal links; no content from unapproved pages.

### 8.2 Chunking
- **Strategy:** Recursive, structure-aware chunking (split by headings/sections first, then by length), chosen by the implementation agent and documented in code.
- **Recommended sizing:** ~500–800 tokens per chunk with ~10–15% overlap, keeping each fact (e.g., exit load, expense ratio) intact within a single chunk.
- **Metadata per chunk:** `source_url`, `page_title`, `scheme_name`, `category` (AMC / Large Cap / Flexi Cap / ELSS / Mid Cap), `section_heading`, `chunk_index`, `fetched_at`.
- Avoid splitting tables or paired label/value facts across chunks.

### 8.3 Embedding
- **Model:** `all-MiniLM-L6-v2` (required).
- Embed every chunk and store vectors with their metadata.

### 8.4 Vector Store
- **Database:** **ChromaDB** (required).
- One collection for the approved corpus; persisted locally for the demo.

### 8.5 Retrieval
- Embed the user query with the same `all-MiniLM-L6-v2` model.
- Retrieve top-k chunks (default k ≈ 5) from ChromaDB.
- Prefer chunks matching the scheme named or implied in the query; fall back to the best semantic match.
- Filter/rerank so the citation URL corresponds to the chunk actually used.
- Enforce the one-citation rule by selecting a single primary source page for the answer.

### 8.6 Generation
- **Provider:** Groq (`https://console.groq.com/keys`).
- **Model:** `qwen/qwen3.8-27b` — as specified in the problem statement; verify the exact Groq model ID at build time and use the closest available Qwen model if it differs.
- Ground the prompt strictly in retrieved chunks.
- System prompt enforces: facts only, ≤ 3 sentences, exactly one citation link, no advice, no performance claims, no PII, include `Last updated from sources: <date>`.
- Refusal path is handled by intent classification/gating **before** generation (or by a strict system prompt + guard) so advisory questions never receive a factual recommendation.

### 8.7 Reference Pipeline

```
Approved URLs (5)
   │
   ▼
[1] LOADING   → extract text + metadata, stamp fetched_at
   │
   ▼
[2] CHUNKING  → structure-aware chunks (500–800 tok, overlap, fact-safe)
   │
   ▼
[3] EMBEDDING → all-MiniLM-L6-v2
   │
   ▼
   ChromaDB (vectors + metadata)
   │
   ▼
[4] RETRIEVAL → query embedding → top-k → scheme-aware rerank → 1 citation
   │
   ▼
[5] GENERATION → Groq (qwen/qwen3.8-27b), grounded prompt, guardrails
   │
   ▼
Chat UI (answer ≤ 3 sentences + one source link + disclaimer)
```

---

## 9. Tech Stack

| Layer | Choice |
|---|---|
| Frontend | React-based chat UI (or Streamlit for fastest demo), Claude/ChatGPT-style layout |
| Backend / orchestration | Python |
| Embedding model | `all-MiniLM-L6-v2` (required) |
| Vector DB | ChromaDB (required) |
| LLM provider | Groq API |
| LLM model | `qwen/qwen3.8-27b` (verify against Groq's current model list) |
| Data extraction | HTML content extraction from the five approved URLs only |
| Storage | Local Chroma persistence for the demo; no PII storage |

---

## 10. UX / UI Requirements

### 10.1 Layout
- Top: product identity (e.g., "Groww Mutual Fund FAQ") with the persistent disclaimer.
- Center: conversation area; answers appear top-down.
- Bottom: fixed input box with send action and the note **"Facts-only. No investment advice."**

### 10.2 First-Load / Empty State
- A short welcome line (e.g., "Ask factual questions about HDFC Mutual Fund schemes.").
- Three clickable example questions, such as:
  1. "What is the expense ratio of HDFC Flexi Cap Fund?"
  2. "What is the lock-in period for HDFC ELSS Tax Saver Fund?"
  3. "What is the minimum SIP for HDFC Mid Cap Fund?"
- Visible note: **"Facts-only. No investment advice."**

### 10.3 Answer Card
- Answer text (≤ 3 sentences).
- Scheme/page context.
- One clearly styled source link (page title + URL).
- `Last updated from sources: <date>`.

### 10.4 Refusal Card
- Polite facts-only message.
- One relevant educational/approved link.
- No recommendation or ranking.

### 10.5 Design Quality
- Professional palette and spacing consistent with a modern fintech product; Groww-like tone.
- Accessible contrast, keyboard-friendly input, readable font sizes.
- Clear visual distinction between factual answers, refusals, and system notices.

---

## 11. Non-Functional Requirements

| ID | Requirement |
|---|---|
| NFR-1 | Factual answers must cite a URL from the approved five-page list only. |
| NFR-2 | No third-party sources, blogs, or scraped screenshots. |
| NFR-3 | No PII accepted, echoed, or stored anywhere (UI, logs, vector DB, prompts). |
| NFR-4 | No performance/return claims or comparisons. |
| NFR-5 | Median end-to-end latency ≤ 5 seconds for a demo query. |
| NFR-6 | Answers remain ≤ 3 sentences even for multi-part questions (answer the core fact, then offer a follow-up). |
| NFR-7 | The corpus is refreshable manually via a repeatable ingestion script. |
| NFR-8 | The app runs locally and is reproducible from a documented setup (`.env` for Groq key). |
| NFR-9 | Secrets (Groq API key) are never committed to source control. |
| NFR-10 | Each RAG stage is implemented as a separate, independently runnable module for demo clarity. |

---

## 12. Implementation Phases

| Phase | Focus | Deliverable |
|---|---|---|
| **Phase 0 — Setup & Corpus** | Project scaffolding, credentials, confirm the five URLs and extraction scope. | Repo + approved corpus list. |
| **Phase 1 — Loading** | Fetch and extract content from the five pages; attach metadata and fetch timestamps. | Raw documents with metadata. |
| **Phase 2 — Chunking** | Structure-aware chunking with fact-safe boundaries and metadata. | Chunk set ready for embedding. |
| **Phase 3 — Embedding** | Embed chunks with `all-MiniLM-L6-v2`; persist in ChromaDB. | Populated vector store. |
| **Phase 4 — Retrieval** | Query embedding, top-k search, scheme-aware filtering, one-citation selection. | Retrieval module + tests. |
| **Phase 5 — Generation & Guardrails** | Groq integration, grounded prompting, refusal/PII/no-performance guardrails, ≤ 3 sentence + timestamp formatting. | End-to-end answering logic. |
| **Phase 6 — UI & Polish** | Chat UI, welcome state, example questions, citation card, persistent disclaimer, loading states. | Demo-ready interface. |
| **Phase 7 — QA & Demo** | Curated test set, accuracy/refusal/PII checks, latency, final demo script. | Signed-off demo. |

---

## 13. Acceptance Criteria

1. Loading the app shows a welcome line, three example questions, and "Facts-only. No investment advice."
2. Asking "What is the expense ratio of HDFC Large Cap Fund?" returns a correct, ≤ 3 sentence answer with one approved source link and `Last updated from sources: <date>`.
3. Asking "What is the ELSS lock-in for HDFC ELSS Tax Saver Fund?" returns the correct lock-in with a citation.
4. Asking "What is the minimum SIP for HDFC Mid Cap Fund?" returns the correct minimum with a citation.
5. Asking "What is the exit load for HDFC Flexi Cap Fund?" returns the correct exit load with a citation.
6. Asking "Should I buy HDFC Flexi Cap Fund?" is politely refused with a facts-only message and an approved educational link — no recommendation.
7. Asking "Which fund gave the highest returns last year?" does not compute or compare returns; it points to the official factsheet/approved page.
8. Submitting a question containing a PAN/email/phone returns a privacy notice, does not echo the PII, and stores nothing.
9. Every answer cites exactly one URL from the five-page list.
10. Answers are ≤ 3 sentences and include the "Last updated from sources:" line.
11. No page beyond the five approved URLs is scraped or cited.
12. Each RAG stage (Loading, Chunking, Embedding, Retrieval, Generation) can be demonstrated separately.

---

## 14. Constraints & Compliance

- **Sources:** Public, official pages only — the five approved Groww URLs. No internal links, no third-party blogs, no back-end screenshots.
- **Advice:** No investment advice, recommendations, rankings, predictions, or buy/sell guidance.
- **Performance:** No return calculations or comparisons; link to the official factsheet instead.
- **PII:** Do not accept or store PAN, Aadhaar, account numbers, OTPs, emails, or phone numbers.
- **Transparency:** Answers ≤ 3 sentences, one citation, and a "Last updated from sources:" timestamp.

---

## 15. Assumptions & Open Questions

| # | Item | Assumption / Question |
|---|---|---|
| A1 | LLM model ID | The problem statement specifies `qwen/qwen3.8-27b`. Confirm the exact hosted Groq model ID at build time; use the closest available Qwen model if it differs. |
| A2 | Frontend framework | React is preferred for a Groww-quality UI; Streamlit is acceptable if time-boxed for the demo. Confirm. |
| A3 | Hosting | Demo runs locally; no production deployment required unless requested. |
| A4 | Corpus refresh | Manual ingestion refresh is sufficient; no scheduled crawl. |
| A5 | Statement download guidance | Treated as a factual "how to" question answered from the approved AMC overview page. |
| A6 | Educational links | Refusal links must also come from the approved five pages; confirm if a broader official Groww education page is allowed. |

---

## 16. Risks & Mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| LLM adds facts not in retrieved context (hallucination) | Wrong answers | Strict grounded prompt, low temperature, extractive formatting, answer only from retrieved chunks. |
| Multiple citations or wrong source | Breaks transparency rule | Enforce single-source selection tied to the top supporting chunk. |
| Advisory question slips through | Compliance failure | Intent gate/refusal classifier before generation + strict system prompt. |
| PII leaks into logs/prompts | Privacy violation | Pre-send PII detection/redaction, no prompt logging of raw input, no transcript persistence. |
| Page structure changes break extraction | Empty/stale corpus | Structure-aware extraction with validation checks; manual refresh. |
| Return/performance question answered with numbers | Compliance failure | Detect performance intent and redirect to factsheet/approved page. |
| Answer exceeds 3 sentences | Fails requirement | Generation constraints + post-processing truncation/rewrite. |

---

## 17. Glossary

- **AMC:** Asset Management Company (here, HDFC Mutual Fund).
- **SIP:** Systematic Investment Plan.
- **ELSS:** Equity Linked Savings Scheme (has a statutory lock-in).
- **Expense ratio:** Annual fund management cost as a percentage of assets.
- **Exit load:** Fee charged on redemption before a defined period.
- **Riskometer:** SEBI-mandated risk level indicator for a scheme.
- **Benchmark:** Index against which a scheme's performance is measured.
- **RAG:** Retrieval-Augmented Generation — retrieving relevant source text and grounding the LLM's answer in it.
