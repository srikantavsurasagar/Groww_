# Architecture — Groww Mutual Fund FAQ Assistant (RAG Demo)

**Product:** Facts-only FAQ assistant for HDFC Mutual Fund schemes
**Companion documents:** `PRD.md`, `Implementation.md`
**Document type:** Technical Architecture
**Status:** Draft for build
**Last updated:** 2026-12-05

---

## 1. Purpose

This document describes how the product defined in `PRD.md` is built: the system context, components, data contracts, RAG pipeline stages, guardrails, runtime flows, failure handling, and the decisions behind them.

The architecture is optimized for a **demo**, so it favors:

- A **single local deployment** (no managed infrastructure).
- **Explicit, independently runnable RAG stages** so each phase can be demonstrated.
- **Deterministic compliance guardrails** (PII, advice, performance, citations) that do not rely on the LLM behaving.
- A **replaceable model layer**, so the Groq model can be swapped without touching product logic.

### 1.1 Architectural drivers (from PRD)

| Driver | Architectural consequence |
|---|---|
| Facts only, one citation per answer | Retrieval must resolve a single primary source; output is validated against a URL allowlist. |
| No advice / no performance claims | Intent gate runs **before** generation; refusals bypass the factual prompt. |
| No PII | PII detection runs **before** retrieval and LLM calls; sessions are in-memory only; logs are redacted. |
| ≤ 3 sentences + "Last updated from sources" | Deterministic post-processing; timestamp injected server-side from the corpus manifest. |
| Only 5 approved URLs, no link-following | Loader is allowlist-driven; crawler never discovers links; citation allowlist is enforced. |
| Explicit RAG stages | Separate modules and separate CLI commands per stage (load → chunk → embed → index → retrieve → generate). |
| `all-MiniLM-L6-v2` + ChromaDB + Groq | Fixed embedding store and vector DB; LLM behind a provider interface. |
| Polished chat UI | React SPA with streaming-ready API; persistent disclaimer and citation cards. |

---

## 2. System Context

```mermaid
flowchart LR
    U[Retail user / support team] -->|question| UI[Chat UI - React]
    UI -->|POST /api/chat| API[FastAPI Backend]
    API -->|query| RAG[RAG Service]
    RAG -->|vectors| CH[(ChromaDB - local)]
    RAG -->|grounded prompt| G[Groq API]
    G -->|answer text| RAG
    RAG -->|answer + citation| API
    API -->|JSON| UI

    subgraph Offline ingest [Offline ingestion - manual refresh]
        S[5 approved Groww URLs] --> L[Loader]
        L --> C[Chunker]
        C --> E[Embedder - all-MiniLM-L6-v2]
        E --> CH
    end
```

**Trust boundaries**

- The browser never sees the Groq API key.
- The backend never fetches any URL outside the five-entry allowlist.
- ChromaDB is a local artifact; no remote vector service.
- No PII leaves the process; raw user input is not persisted.

---

## 3. High-Level Components

| # | Component | Responsibility | Key module |
|---|---|---|---|
| 1 | **Chat UI** | Chat layout, empty state, example questions, citation card, disclaimer, session reset. | `frontend/src` |
| 2 | **API layer** | HTTP contracts, validation, session handling, error mapping, CORS. | `backend/app/api` |
| 3 | **Orchestrator** | Runs the query pipeline in order; owns timeouts and fallbacks. | `backend/app/services/rag/pipeline.py` |
| 4 | **PII Guard** | Detects/redacts PAN, Aadhaar, account numbers, OTPs, emails, phones. | `services/rag/pii.py` |
| 5 | **Intent Gate** | Classifies FACTUAL / ADVISORY / PERFORMANCE / OUT_OF_SCOPE / GREETING. | `services/rag/intent.py` |
| 6 | **Retriever** | Query embedding, Chroma top-k, scheme-aware boost/filter, thresholding. | `services/rag/retrieval.py` |
| 7 | **Citation Resolver** | Groups chunks by source page and selects exactly one primary citation. | `services/rag/citation.py` |
| 8 | **Prompt Builder** | Builds grounded prompt with context blocks and policy rules. | `services/rag/prompt.py` |
| 9 | **Generator** | Calls Groq behind a provider interface; retries/timeout. | `services/rag/generator.py` |
| 10 | **Response Formatter** | Enforces ≤ 3 sentences, appends citation + timestamp, builds typed response. | `services/rag/formatter.py` |
| 11 | **Output Guard** | Validates citation allowlist, strips advice/performance leakage, rejects PII echo. | `services/rag/guard.py` |
| 12 | **Ingestion Pipeline** | Load → Extract → Chunk → Embed → Index, with manifest and content hashes. | `services/ingestion/*` |
| 13 | **Session Store** | In-memory conversation state (scheme context, last turns). No persistence. | `services/session.py` |
| 14 | **Config & Manifest** | Source allowlist, model IDs, chunking params, corpus version/timestamp. | `config/`, `corpus/manifest.json` |

---

## 4. Repository Layout

```
GrowApp/
├─ Data/                        # project docs (not the runtime corpus)
│  ├─ ProblemStatement.txt
│  ├─ PRD.md
│  ├─ architecture.md
│  └─ Implementation.md
├─ .env.example
├─ config/
│  ├─ sources.yaml              # the 5 approved URLs (single source of truth)
│  └─ settings.yaml             # chunk sizes, top-k, thresholds, model IDs
├─ corpus/                      # runtime artifacts (kept separate from Data/ docs)
│  ├─ raw/                      # extracted page JSON (per source)
│  ├─ chunks.jsonl              # chunked corpus + metadata
│  ├─ embeddings.jsonl          # cached embeddings (chunk_id + 384-dim vector)
│  ├─ chroma/                   # persistent ChromaDB
│  └─ manifest.json             # corpus version, fetched_at, counts, hashes
├─ backend/
│  ├─ app/
│  │  ├─ main.py
│  │  ├─ api/
│  │  │  ├─ chat.py             # POST /api/chat, POST /api/session/reset
│  │  │  ├─ catalog.py          # GET /api/sources, GET /api/examples
│  │  │  └─ admin.py            # POST /api/admin/ingest (local only)
│  │  ├─ core/
│  │  │  ├─ config.py
│  │  │  ├─ logging.py          # redacting formatter
│  │  │  └─ errors.py
│  │  ├─ models/
│  │  │  └─ schemas.py          # Pydantic request/response models
│  │  ├─ services/
│  │  │  ├─ session.py
│  │  │  ├─ ingestion/
│  │  │  │  ├─ sources.py        # allowlist loader / validator
│  │  │  │  ├─ loader.py
│  │  │  │  ├─ extractor.py
│  │  │  │  ├─ chunker.py
│  │  │  │  ├─ embedder.py
│  │  │  │  └─ indexer.py
│  │  │  └─ rag/
│  │  │     ├─ pipeline.py
│  │  │     ├─ pii.py
│  │  │     ├─ intent.py
│  │  │     ├─ query.py         # context resolution / rewrite
│  │  │     ├─ retrieval.py
│  │  │     ├─ citation.py
│  │  │     ├─ prompt.py
│  │  │     ├─ generator.py
│  │  │     ├─ formatter.py
│  │  │     ├─ templates.py     # refusal / privacy / redirect copy
│  │  │     └─ guard.py
│  │  └─ cli/
│  │     ├─ ingest.py           # load / chunk / embed / index subcommands
│  │     ├─ retrieve.py         # retrieval-only demo (no LLM)
│  │     └─ eval.py
│  └─ tests/
│     ├─ unit/
│     ├─ integration/
│     └─ eval/golden.yaml
├─ frontend/
│  └─ src/
│     ├─ App.tsx
│     ├─ components/{ChatWindow,MessageList,MessageBubble,CitationCard,Composer,Disclaimer,EmptyState,ExampleChips,TypingIndicator}.tsx
│     ├─ hooks/useChat.ts
│     └─ styles/
└─ scripts/
   ├─ dev.ps1
   └─ refresh_corpus.ps1
```

> **Path note:** on Windows `Data/` and `data/` resolve to the same folder. Runtime artifacts therefore live in `corpus/` so the docs in `Data/` are never mixed with the vector store or extracted pages.

---

## 5. Data Model

### 5.1 Source allowlist (`config/sources.yaml`)

```yaml
amc: HDFC Mutual Fund
sources:
  - id: amc-overview
    category: AMC
    scheme_name: HDFC Mutual Fund
    title: "AMC overview — HDFC Mutual Fund"
    url: "https://groww.in/mutual-funds/amc/hdfc-mutual-funds"
  - id: hdfc-large-cap
    category: Large Cap
    scheme_name: HDFC Large Cap Fund Direct Growth
    title: "HDFC Large Cap Fund Direct Growth"
    url: "https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth"
  - id: hdfc-flexi-cap
    category: Flexi Cap
    scheme_name: HDFC Flexi Cap Direct Plan Growth
    title: "HDFC Flexi Cap Direct Plan Growth"
    url: "https://groww.in/mutual-funds/hdfc-equity-fund-direct-growth"
  - id: hdfc-elss
    category: ELSS
    scheme_name: HDFC ELSS Tax Saver Fund Direct Plan Growth
    title: "HDFC ELSS Tax Saver Fund Direct Plan Growth"
    url: "https://groww.in/mutual-funds/hdfc-elss-tax-saver-fund-direct-plan-growth"
  - id: hdfc-mid-cap
    category: Mid Cap
    scheme_name: HDFC Mid Cap Fund Direct Growth
    title: "HDFC Mid Cap Fund Direct Growth"
    url: "https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth"
```

The loader and the output URL guard both read this file. Adding a source is a config + re-ingest operation, not a code change.

### 5.2 Raw document (`corpus/raw/<id>.json`)

```json
{
  "source_id": "hdfc-elss",
  "url": "https://groww.in/mutual-funds/hdfc-elss-tax-saver-fund-direct-plan-growth",
  "title": "HDFC ELSS Tax Saver Fund Direct Plan Growth",
  "category": "ELSS",
  "scheme_name": "HDFC ELSS Tax Saver Fund Direct Plan Growth",
  "fetched_at": "2026-12-05T10:12:00Z",
  "content_hash": "sha256:…",
  "text": "…normalized page text…",
  "sections": [
    { "heading": "Fund details", "text": "…" },
    { "heading": "Exit load", "text": "…" }
  ]
}
```

### 5.3 Chunk (`corpus/chunks.jsonl`)

```json
{
  "chunk_id": "hdfc-elss:0042",
  "text": "The lock-in period for HDFC ELSS Tax Saver Fund is 3 years from the date of investment.",
  "metadata": {
    "source_id": "hdfc-elss",
    "source_url": "https://groww.in/mutual-funds/hdfc-elss-tax-saver-fund-direct-plan-growth",
    "page_title": "HDFC ELSS Tax Saver Fund Direct Plan Growth",
    "scheme_name": "HDFC ELSS Tax Saver Fund Direct Plan Growth",
    "category": "ELSS",
    "section_heading": "Lock-in",
    "fact_type": "lock_in",
    "chunk_index": 42,
    "fetched_at": "2026-12-05T10:12:00Z",
    "corpus_version": "2026-12-05.1"
  }
}
```

`fact_type` ∈ `{expense_ratio, exit_load, minimum_sip, minimum_investment, lock_in, riskometer, benchmark, statements, amc_overview, other}`. It is derived during chunking from the section heading and label patterns and is used for light boosting at retrieval time.

### 5.4 Corpus manifest (`corpus/manifest.json`)

```json
{
  "corpus_version": "2026-12-05.1",
  "built_at": "2026-12-05T10:20:00Z",
  "oldest_fetched_at": "2026-12-05T10:12:00Z",
  "embedding_model": "all-MiniLM-L6-v2",
  "embedding_dim": 384,
  "chunk_count": 118,
  "sources": [
    { "source_id": "hdfc-elss", "url": "…", "fetched_at": "…", "content_hash": "sha256:…", "chunk_count": 24 }
  ]
}
```

`oldest_fetched_at` (or per-source `fetched_at`) drives the **"Last updated from sources:"** line. The timestamp is never produced by the LLM.

### 5.5 Session state (in memory)

```json
{
  "session_id": "…",
  "turns": [
    { "role": "user", "text_redacted": "…" },
    { "role": "assistant", "type": "answer", "source_id": "hdfc-elss" }
  ],
  "active_scheme_id": "hdfc-elss",
  "created_at": "…",
  "last_activity_at": "…"
}
```

- TTL eviction (e.g., 30 minutes idle), hard cap of turns (e.g., 12).
- Never written to disk. On process restart, sessions are gone — acceptable for the demo.

---

## 6. RAG Stage 1 — Loading

**Goal:** Produce one normalized document per approved URL, with metadata and fetch timestamp.

```mermaid
flowchart LR
    A[sources.yaml allowlist] --> B[Fetch URL]
    B --> C{HTTP 200 + allowed host?}
    C -- no --> X[Record failure, keep previous doc]
    C -- yes --> D[Extract main content]
    D --> E[Normalize whitespace/tables]
    E --> F[Split into sections by headings]
    F --> G[Write corpus/raw/id.json]
    G --> H[Update manifest]
```

Rules:

1. **Allowlist only.** The loader iterates `config/sources.yaml`. It does not parse or follow links. Any URL not in the allowlist is rejected before a request is made.
2. **One request per source per refresh.** No crawling, no pagination, no query-string variants.
3. **Polite fetching.** Identify a user agent, respect rate limits, cache the raw HTML under `corpus/raw/_html/` for reproducibility.
4. **Extraction.** Prefer structured content (tables, definition lists) before free text. Keep label→value pairs together (e.g., "Exit load" + value).
5. **No link mining.** Anchor text/URLs inside the page are not candidates for the corpus.
6. **Validation.** A document fails ingestion if it has no recognizable scheme name, or fewer than N content characters, or is missing all required fact sections for a scheme page. Failures are reported, not silently indexed.
7. **Content hash.** Skip re-embedding unchanged pages (incremental refresh).

**Output:** `corpus/raw/<id>.json` + manifest entries.

---

## 7. RAG Stage 2 — Chunking

**Goal:** Fact-preserving chunks that retrieve well and never split a label/value pair.

### 7.1 Strategy

Structure-aware recursive chunking:

1. Split by `sections[]` (heading boundaries).
2. Within a section, split by paragraph / table-row groups.
3. If a block exceeds `max_chunk_tokens` (default **800**), split on sentence boundaries.
4. Apply `overlap_tokens` (default **100**, ~12%) between adjacent chunks in the same section.
5. Merge tiny trailing chunks (< 80 tokens) into the previous chunk in the same section.

### 7.2 Fact-safety rules

- Never split a row of a table, or a "label: value" pair.
- Never separate a fact from its hedging/qualifier sentence (e.g., "w.e.f. …").
- Prepend the page/section context to the chunk text when the chunk is context-dependent, e.g.:
  `"HDFC ELSS Tax Saver Fund — Exit load: …"`
- Attach `fact_type` from heading and label patterns.
- Guarantee each chunk carries `source_url` + `page_title` + `scheme_name` in metadata so a citation can always be produced without a second lookup.

### 7.3 Parameters (configurable, not hard-coded)

| Parameter | Default |
|---|---|
| `max_chunk_tokens` | 800 |
| `min_chunk_tokens` | 80 |
| `overlap_tokens` | 100 |
| `tokenizer` | model tokenizer (`all-MiniLM-L6-v2`) |
| `keep_tables_intact` | true |

### 7.4 Output

`corpus/chunks.jsonl`, one JSON object per chunk (see §5.3), plus `chunk_count` in the manifest.

---

## 8. RAG Stage 3 — Embedding & Indexing

**Goal:** Persist a reproducible vector index.

| Decision | Value |
|---|---|
| Model | `all-MiniLM-L6-v2` (SentenceTransformers) |
| Dimension | 384 |
| Normalization | L2-normalized embeddings |
| Similarity | Cosine |
| Vector DB | ChromaDB, persistent local client |
| Collection naming | `hdfc_mf_corpus_v<corpus_version>` |
| Distance | `hnsw:space = cosine` |
| Batch size | 32–64 chunks |
| Device | CPU (demo) |

Implementation rules:

1. Load the model **once** at process start; warm it with a dummy encode to avoid first-query latency.
2. Embed `chunk.text` (which already includes scheme/section context).
3. Store `chunk_id` as Chroma ID and the full metadata dict; store the original text in the document field.
4. **Atomic rebuild:** write to a new versioned collection, validate counts, then update `active_collection` in the manifest. The API reads `active_collection` at startup and on refresh. Never serve a half-built index.
5. Re-embed only sources whose `content_hash` changed; for a full demo refresh, rebuild is acceptable but the versioned swap still applies.
6. Persist embeddings under `corpus/chroma/`.

**Refresh command (phase-demonstrable):**

```powershell
python -m backend.app.cli.ingest load    # Stage 1
python -m backend.app.cli.ingest chunk   # Stage 2
python -m backend.app.cli.ingest embed   # Stage 3
python -m backend.app.cli.ingest index   # Stage 3 (Chroma write + swap)
```

---

## 9. RAG Stage 4 — Retrieval

### 9.1 Pipeline

```mermaid
flowchart TD
    Q[User question] --> N[Normalize]
    N --> QC[Context resolution: carry active scheme for follow-ups]
    QC --> QE[Embed query - all-MiniLM-L6-v2]
    QE --> VS[Chroma query top-k = 8]
    VS --> F[Filter: score >= 0.25]
    F --> B[Boost: scheme match + fact_type match]
    B --> S[Sort, keep top 5]
    S --> CR[Citation resolver: one source page]
    CR --> OK{Any chunk above threshold?}
    OK -- yes --> OUT[Context blocks + primary citation]
    OK -- no --> EMPTY[No-context path]
```

### 9.2 Scoring

```
final_score = cosine_similarity
            + 0.15 * scheme_match        # scheme named/implied in query == chunk.scheme_name
            + 0.10 * fact_type_match     # query asks expense ratio == chunk.fact_type
            + 0.05 * lexical_overlap     # keyword overlap on fact label / scheme tokens
```

- `top_k_query = 8`, `top_k_context = 5`, `min_score = 0.25` (configurable).
- If the question names a scheme, retrieval may apply a hard metadata filter on `source_id`; if that filter returns nothing, fall back to unfiltered search and mark the answer as AMC-level context.
- Follow-up handling: if the question has no scheme and the session has `active_scheme_id`, add that scheme to the query string and boost it. If still ambiguous, the response is a single clarifying question (FR-7).

### 9.3 Citation resolution (single source rule)

1. Group candidate chunks by `source_url`.
2. Score each page as the sum of its top-2 chunk scores.
3. Pick the highest-scoring page as the **primary citation**.
4. Use only chunks from that page for the answer when possible; add cross-page chunks only if needed to answer, but never cite more than one URL.
5. If the primary page is the AMC overview (e.g., statement download), that is the citation.

### 9.4 No-context path

If no chunk clears the threshold:

- Return a typed `no_answer` response: "I couldn't find this in the approved HDFC Mutual Fund pages."
- Cite the most relevant approved page (default: AMC overview) — still exactly one link.
- Do **not** call the LLM to improvise.

---

## 10. RAG Stage 5 — Generation

### 10.1 Provider interface

```python
class LLMProvider(Protocol):
    async def complete(self, messages: list[Message], *, temperature: float, max_tokens: int) -> str: ...
```

- Default implementation: `GroqProvider` using the Groq OpenAI-compatible endpoint.
- Model ID is read from config: `LLM_MODEL` (per PRD: `qwen/qwen3.8-27b`; verify the exact Groq model ID at build time — see PRD A1). Changing the model is a config change.
- Settings: `temperature = 0.1`, `max_tokens = 220`, `timeout = 12s`, `retries = 1` (only on 429/5xx).
- The API key comes from `.env` / environment; never sent to the browser and never logged.

### 10.2 Prompt structure

**System prompt (policy, constant):**

```
You answer factual questions about HDFC Mutual Fund schemes using ONLY the
provided context from approved Groww pages.

Rules:
- Facts only. Never give investment advice, recommendations, rankings,
  predictions, or buy/sell guidance.
- Never compute, compare, or claim returns or performance.
- Answer in at most 3 sentences.
- Use only facts present in the context. If the context does not contain the
  answer, say you cannot find it in the approved sources.
- Do not include URLs; the system attaches the citation.
- Do not ask for or repeat PAN, Aadhaar, account numbers, OTPs, emails, or
  phone numbers.
```

**User prompt (per request):**

```
Context (approved source pages):
[S1] page: HDFC ELSS Tax Saver Fund Direct Plan Growth
     section: Lock-in
     text: ...

[S2] ...

Conversation so far (redacted, last 2 turns):
...

Question: <normalized question>
```

Design decisions:

- The LLM is told **not** to emit URLs. Citations are appended deterministically from the resolver. This removes URL hallucination entirely.
- The timestamp is appended by the formatter, not generated.
- Context is labeled `[S1]…[S5]`; the system prompt forbids citing by label in the answer text (the UI shows the citation card).
- Raw PII is never placed in the prompt; the PII guard short-circuits before this stage.

### 10.3 Generation outcomes

| Outcome | Handling |
|---|---|
| Normal answer | Pass to formatter + output guard. |
| Refusal-shaped answer (model self-refuses) | Treat as refusal type; attach approved educational link. |
| Empty/timeout | Fallback extractive answer from top chunk (first 2–3 sentences) + citation; mark `degraded: true`. |
| > 3 sentences | Trim to 3 at sentence boundaries; if sentence 3 is incomplete, regenerate once with a stricter instruction, else trim. |
| Contains a URL | Strip all URLs; formatter appends the resolved citation. |
| Contains advice/performance language | Output guard replaces with the refusal template (fail-safe). |

---

## 11. Query Orchestration & Guardrails

### 11.1 End-to-end flow

```mermaid
sequenceDiagram
    autonumber
    participant UI as Chat UI
    participant API as FastAPI
    participant PII as PII Guard
    participant INT as Intent Gate
    participant RET as Retriever
    participant CH as ChromaDB
    participant GEN as Generator
    participant FMT as Formatter/Guard
    participant GQ as Groq

    UI->>API: POST /api/chat {session_id, message}
    API->>API: validate length/type, load session
    API->>PII: scan(message)
    alt PII detected
        PII-->>API: redacted + pii_found
        API-->>UI: privacy response (no LLM, nothing stored)
    else clean
        API->>INT: classify(message)
        alt ADVISORY
            INT-->>API: refusal
            API-->>UI: refusal + educational link
        else PERFORMANCE
            INT-->>API: redirect
            API-->>UI: factsheet/approved link, no numbers
        else OUT_OF_SCOPE
            INT-->>API: out_of_scope
            API-->>UI: scope message + AMC link
        else FACTUAL/GREETING
            API->>RET: retrieve(query, session)
            RET->>CH: query top-8
            CH-->>RET: chunks
            RET-->>API: top-5 + primary citation
            alt no context
                API-->>UI: no_answer + approved link
            else context found
                API->>GEN: grounded prompt
                GEN->>GQ: chat completion
                GQ-->>GEN: text
                GEN-->>FMT: draft
                FMT->>FMT: enforce sentences, strip URLs, allowlist citation, append timestamp
                FMT-->>API: typed response
                API-->>UI: answer + citation + last_updated
            end
        end
    end
    API->>API: update in-memory session (redacted)
```

### 11.2 PII guard (`pii.py`)

Runs **first**, before intent classification and before any network call.

Detected classes:

| Class | Example pattern shape |
|---|---|
| PAN | 5 letters + 4 digits + 1 letter |
| Aadhaar | 12 digits, optionally spaced in 4s |
| Email | standard email pattern |
| Phone | 10-digit Indian mobile with optional +91/spaces |
| OTP | 4–8 digit standalone code near "otp"/"code" |
| Account number | 9–18 digit standalone number near "account"/"a/c" |

Behavior:

- If detected: return a `privacy` response, do **not** echo the value, do **not** call the LLM, do **not** persist the turn. Add only a redacted turn marker (`[redacted]`) if session continuity requires it.
- Defensive second pass on the model output (model must not echo PII even from context — context pages contain none).

### 11.3 Intent gate (`intent.py`)

Deterministic rule/lexicon classifier first (fast, testable), optional single LLM classification only when rules are inconclusive. The gate runs before retrieval so advisory questions can never be answered with a "helpful" fact set.

| Intent | Signals (examples) | Action |
|---|---|---|
| `PII` | regex match | Privacy response |
| `ADVISORY` | "should i", "buy", "sell", "invest in", "recommend", "best fund", "good investment", "worth it", "hold or exit", "suggest" | Refusal template + approved educational link |
| `PERFORMANCE` | "returns", "cagr", "xirr", "profit", "performance", "beat", "compare returns", "how much will i make" | Facts-only redirect + factsheet/approved page link; no numbers |
| `OUT_OF_SCOPE` | other AMC names, non-mutual-fund topics, account-specific requests | Scope message + AMC overview link |
| `FACTUAL` | fact keywords + in-scope scheme/AMC | Retrieval + generation |
| `GREETING` | "hi", "hello", "what can you do" | Static welcome + example questions; no retrieval |

Boundary rule: a question that is both factual and advisory ("What is the exit load? Should I buy?") is treated as **ADVISORY** for the advice portion — the response refuses the advice and may include the factual answer only if it can do so in ≤ 3 sentences without recommending.

### 11.4 Output guard (`guard.py`)

Runs on every model draft and on extracts:

1. **Citation allowlist** — the final URL must be exactly one of the five configured URLs; otherwise use the resolver's primary citation.
2. **No URLs from the model** — strip all URL-like strings from the body.
3. **Advice/performance lexicon** — if the draft contains recommendation phrases ("you should", "I recommend", "best", "guaranteed", "will give returns"), replace with the refusal template.
4. **Sentence limit** — max 3 sentences in the body (excluding the citation/timestamp footer).
5. **PII echo** — reject and fall back to a generic privacy response.
6. **No-advice disclaimer** — refusal responses always carry the facts-only reminder.

### 11.5 Response types

| Type | UI treatment | Contains citation |
|---|---|---|
| `answer` | Standard message bubble | Yes, exactly 1 |
| `refusal` | Distinct style + educational link | Yes (approved link) |
| `privacy` | System notice style | No (privacy policy/corpus link optional) |
| `performance_redirect` | Standard + factsheet/approved link | Yes |
| `out_of_scope` | System notice + AMC link | Yes |
| `no_answer` | Standard + approved fallback link | Yes |
| `error` | Error notice + retry hint | No |

The footer line `Last updated from sources: <manifest date>` is present on `answer`, `refusal`, `performance_redirect`, `out_of_scope`, and `no_answer`.

---

## 12. API Contracts

Base URL: `http://localhost:8000`

### 12.1 `POST /api/chat`

Request:

```json
{
  "session_id": "optional-uuid",
  "message": "What is the lock-in period for HDFC ELSS Tax Saver Fund?"
}
```

Validation: `message` 1–500 chars, string, no HTML control characters; `session_id` optional.

Response `200`:

```json
{
  "session_id": "uuid",
  "message_id": "uuid",
  "type": "answer",
  "answer": "The lock-in period for HDFC ELSS Tax Saver Fund is 3 years from the date of investment.",
  "citation": {
    "title": "HDFC ELSS Tax Saver Fund Direct Plan Growth",
    "url": "https://groww.in/mutual-funds/hdfc-elss-tax-saver-fund-direct-plan-growth",
    "scheme": "HDFC ELSS Tax Saver Fund Direct Plan Growth",
    "category": "ELSS"
  },
  "last_updated": "2026-12-05",
  "degraded": false
}
```

Response `429` when the per-session rate limit is exceeded; `503` when the LLM is unavailable and no extractive fallback is possible.

### 12.2 Other endpoints

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/api/session/reset` | Clear in-memory session |
| `GET` | `/api/sources` | Return the 5 approved sources (for the UI's source list/debug view) |
| `GET` | `/api/examples` | Return the 3 example questions |
| `GET` | `/api/health` | Liveness + corpus version + model status |
| `POST` | `/api/admin/ingest` | Local-only refresh trigger (disabled by default) |
| `GET` | `/api/debug/last-retrieval` | Debug view: chunks + scores (FR-24), local-only |

### 12.3 Error envelope

```json
{ "detail": { "code": "llm_timeout", "message": "The answer service is temporarily unavailable." } }
```

Internal exception text, stack traces, prompts, and keys are never returned to the client.

---

## 13. Frontend Architecture

### 13.1 Stack

React + TypeScript + Vite. Component-local state plus a `useChat` hook; no global store needed for the demo. Tailwind or CSS modules for styling — chosen at build time, but tokens (color, spacing, radius) are centralized.

> Streamlit is an acceptable fallback per PRD A2, but it must consume the same `/api/chat` contract so the backend and guardrails are unchanged.

### 13.2 Layout

```
┌──────────────────────────────────────────────┐
│  Groww Mutual Fund FAQ      Facts-only.      │  header (persistent disclaimer)
├──────────────────────────────────────────────┤
│                                              │
│   assistant message + citation card          │
│   user message                               │
│   assistant typing indicator                 │
│                                              │
│   [empty state: welcome + 3 example chips]   │
│                                              │
├──────────────────────────────────────────────┤
│  [ Ask about HDFC schemes…            ➤ ]    │  composer (pinned bottom)
│  Facts-only. No investment advice.           │  persistent note
└──────────────────────────────────────────────┘
```

### 13.3 Components

| Component | Responsibility |
|---|---|
| `ChatWindow` | Layout, scroll behavior, composer pinning |
| `EmptyState` | Welcome line + 3 example questions + disclaimer |
| `MessageList` / `MessageBubble` | Render `answer`, `refusal`, `privacy`, `error` variants |
| `CitationCard` | Page title + link, `rel="noopener noreferrer"`, target `_blank` |
| `Composer` | Autosize input, Enter to send, Shift+Enter newline, disabled while pending |
| `TypingIndicator` | Shown during request (FR-18) |
| `Disclaimer` | Persistent "Facts-only. No investment advice." |
| `NewChatButton` | Calls `/api/session/reset` |

### 13.4 Rendering safety

- Render answers as **plain text** (no raw HTML injection). If markdown is enabled, sanitize first.
- Links come from the API response only, never parsed out of model text.
- Long answers: cap the bubble's content; 3 sentences keeps this small by design.

### 13.5 Accessibility

- Input has an accessible label; send is keyboard-operable.
- Status changes use `aria-live="polite"`.
- Contrast meets WCAG AA; focus rings visible.

---

## 14. Configuration

### 14.1 Environment (`.env`, git-ignored)

```
GROQ_API_KEY=...
LLM_MODEL=qwen/qwen3.8-27b
LLM_TEMPERATURE=0.1
LLM_TIMEOUT_SECONDS=12
EMBEDDING_MODEL=all-MiniLM-L6-v2
CHROMA_PATH=./corpus/chroma
ACTIVE_COLLECTION=hdfc_mf_corpus_v2026-12-05.1
TOP_K_QUERY=8
TOP_K_CONTEXT=5
MIN_SCORE=0.25
MAX_MESSAGE_CHARS=500
SESSION_TTL_MINUTES=30
APP_ENV=local
```

### 14.2 Config precedence

`environment variables` → `config/settings.yaml` → code defaults.

### 14.3 Secrets

- `.env` is git-ignored; `.env.example` documents keys with empty values.
- The key is loaded only in the backend process.
- Logs redact `Authorization` headers and any key-shaped string.

---

## 15. Performance & Reliability

### 15.1 Latency budget (target median ≤ 5 s)

| Step | Budget |
|---|---|
| Input validation + session load | ~5 ms |
| PII scan | < 5 ms |
| Intent classification (rules) | < 10 ms |
| Query embedding (warm model) | 20–50 ms |
| Chroma top-k query | 20–40 ms |
| Citation resolution + prompt build | < 10 ms |
| Groq generation | 1.5–4 s |
| Formatting + output guard | < 20 ms |
| **Total median** | **~2–4 s** |

Cold start: embedding model load and Chroma open happen once at startup; a warm-up encode runs before the server reports healthy.

### 15.2 Reliability measures

- LLM timeout + one retry on 429/5xx.
- Extractive fallback from the top chunk when generation fails (never blank).
- Deterministic fallback citation when the model output is unusable.
- Corpus atomic swap so a failed ingest never breaks the running index.
- Health endpoint reports corpus version and whether the collection is loaded.
- Idempotent ingest: same input → same chunk IDs → same collection contents.

### 15.3 Caching

- One process-level embedding model instance.
- Optional in-memory LRU for repeated identical questions (key: normalized question + corpus version), TTL 10 minutes. Disabled by default in debug to keep retrieval inspectable.
- Raw HTML cached per fetch for reproducibility; not served to clients.

---

## 16. Failure Modes & Fallbacks

| Failure | Detection | Behavior |
|---|---|---|
| Approved page fetch fails | Non-200 / timeout / validation | Keep previous extraction; mark source stale in manifest; do not index partial content. |
| Extraction returns empty | Character/section threshold | Fail the ingest for that source; surface in ingest report. |
| Chroma collection missing | Startup check | Serve `503` with setup guidance; do not start chat silently. |
| No chunk above threshold | Retrieval score filter | `no_answer` response + AMC overview citation. |
| Groq 401/403 | Provider error | Log (redacted), return `503` "answer service unavailable". |
| Groq 429/5xx | Provider error | One retry, then extractive fallback. |
| Groq timeout | Timeout | Extractive fallback + `degraded: true`. |
| Model emits URL | Output guard | Strip; append resolved citation. |
| Model emits advice | Lexicon guard | Replace with refusal template. |
| Model emits > 3 sentences | Sentence counter | Trim/regenerate once. |
| PII in input | PII regex | Privacy response; no LLM call; no persistence. |
| Session expiry | TTL | Start a fresh session; response includes a new `session_id`. |

---

## 17. Security & Privacy

- **No PII at rest.** Sessions in memory only; logs redact input text and store only a correlation ID, intent, latency, and source ID.
- **No transcripts.** The UI may keep messages in memory for the current tab; the backend does not write them to disk.
- **Input hardening.** Length cap (500 chars), control-character stripping, JSON-only API, CORS restricted to the local frontend origin.
- **Output hardening.** URL allowlist, HTML escaping, no raw model HTML, `rel="noopener noreferrer"`.
- **Secret handling.** `GROQ_API_KEY` server-side only; `.env` ignored; redaction in logs.
- **Fetch safety.** HTTPS-only, allowlisted hosts/paths, single fetch per refresh, no redirect-following to other domains.
- **Rate limiting.** Per-session and per-IP (local demo: simple in-memory token bucket, e.g., 20 requests/min).
- **Debug endpoints** are disabled unless `APP_ENV=local`.

---

## 18. Observability (Demo Scope)

Structured JSON logs per request (redacted):

```json
{
  "request_id": "…",
  "session_hash": "…",
  "intent": "FACTUAL",
  "retrieval": { "top_k": 5, "best_score": 0.71, "source_id": "hdfc-elss" },
  "llm": { "model": "…", "latency_ms": 1840, "status": "ok" },
  "response_type": "answer",
  "total_ms": 2110,
  "degraded": false
}
```

- Never log the raw question, answer text, or PII.
- `/api/debug/last-retrieval` exposes chunk text + scores locally for demoing the retrieval stage (FR-24).
- Ingest logs a per-source report: fetched_at, hash, chunk count, validation status.

---

## 19. Testing Strategy

### 19.1 Unit tests

| Area | Cases |
|---|---|
| PII guard | PAN, Aadhaar, email, phone, OTP, account number, false positives (dates, amounts) |
| Intent gate | advisory, performance, out-of-scope, factual, greeting, mixed |
| Chunker | no split of table rows / label-value pairs; overlap; metadata completeness; token bounds |
| Citation resolver | single URL always; tie-breaking; fallback page |
| Formatter | 3-sentence enforcement; footer date; URL stripping |
| Output guard | model URLs removed; advice replaced; allowlist enforced |
| Retrieval | scheme filter, boost, empty result, threshold behavior |

### 19.2 Integration tests (mocked LLM)

- `/api/chat` for each response type.
- Ingest from saved HTML fixtures (no live network in CI).
- Collection version swap.
- Session context resolution for follow-ups.

### 19.3 Evaluation harness (`tests/eval/golden.yaml`)

Each case: `question`, `expected_type`, `expected_source_url`, `required_keywords`, `forbidden_keywords`.

Suites:

1. **Factual accuracy** — ≥ 95% keyword/URL match across expense ratio, exit load, minimum SIP, lock-in, riskometer, benchmark, statements.
2. **Refusal** — 100% of advisory prompts return `refusal`, no recommendation words.
3. **Performance redirect** — 100% return `performance_redirect`, no numeric return claims.
4. **Privacy** — 100% PII prompts return `privacy`, no echo, no LLM call (assert provider mock untouched).
5. **Citation** — 100% of citations in the allowlist; exactly one per response.
6. **Format** — 100% ≤ 3 sentences + footer.
7. **Corpus boundary** — no cited URL outside `sources.yaml`.

Run: `python -m backend.app.cli.eval --suite all` → report pass rate per metric from PRD §3.

---

## 20. Traceability (PRD → Architecture)

| Requirement | Component(s) |
|---|---|
| FR-1 factual coverage | Loader fact extraction, chunk `fact_type`, retriever, prompt |
| FR-2 grounded / no-answer | Retriever threshold, `no_answer` path, prompt |
| FR-3 exactly one citation | Citation resolver, output guard |
| FR-4 ≤ 3 sentences | Prompt + formatter + output guard |
| FR-5 last-updated line | Manifest → formatter (server-injected) |
| FR-6 no performance claims | Intent gate (`PERFORMANCE`) + output guard |
| FR-7 scheme resolution / clarify | Query context resolution + scheme filter |
| FR-8–FR-10 advice refusal | Intent gate (`ADVISORY`), refusal template, approved link |
| FR-11–FR-13 PII | PII guard, in-memory sessions, redacted logs |
| FR-14–FR-22 UI | React components (§13) |
| FR-23 timestamp | Manifest + formatter |
| FR-24 debug retrieval | `/api/debug/last-retrieval` |
| NFR-1/NFR-2 allowlist | `sources.yaml`, loader, output guard |
| NFR-3 no PII | §11.2, §17 |
| NFR-4 no performance | §11.3, §11.4 |
| NFR-5 latency | §15.1 |
| NFR-6 sentence limit | Formatter |
| NFR-7 refreshable corpus | CLI ingest pipeline |
| NFR-8 local reproducibility | §21 |
| NFR-9 secrets | §14.3 |
| NFR-10 stage separation | §6–§10 modules + CLI subcommands |

---

## 21. Local Run & Deployment

### 21.1 Prerequisites

- Python 3.10+
- Node 18+
- A Groq API key

### 21.2 Setup

```powershell
# backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r backend\requirements.txt
copy .env.example .env    # add GROQ_API_KEY

# build the corpus (each stage runnable separately)
python -m backend.app.cli.ingest load
python -m backend.app.cli.ingest chunk
python -m backend.app.cli.ingest embed
python -m backend.app.cli.ingest index

# run API
uvicorn backend.app.main:app --reload --port 8000
```

```powershell
# frontend
cd frontend
npm install
npm run dev
```

### 21.3 Deployment (demo)

Local only: one backend process, one frontend dev/preview server, local Chroma on disk. Optional Docker Compose with two services (`api`, `web`) and a mounted `corpus/` volume for a repeatable demo machine. No PII, so no database server is required.

---

## 22. Architecture Decision Records

| ADR | Decision | Rationale | Trade-off |
|---|---|---|---|
| ADR-1 | Allowlist-driven loader, no link discovery | PRD hard constraint; eliminates scope creep and third-party leakage | New sources require a config change + re-ingest |
| ADR-2 | Structure-aware recursive chunking (~500–800 tok, ~100 overlap) | Keeps label/value facts intact; good retrieval for a small corpus | Slightly more code than fixed-width splitting |
| ADR-3 | `all-MiniLM-L6-v2` + ChromaDB | Required by PRD; fast CPU inference; simple local persistence | Lower recall than larger embedding models |
| ADR-4 | Deterministic guardrails before/after the LLM | Guarantees compliance even if the model misbehaves | Extra code paths to test |
| ADR-5 | LLM does not emit URLs; citation appended server-side | Eliminates hallucinated links and multiple citations | Answer text cannot reference the citation inline |
| ADR-6 | Timestamp injected from manifest | Accurate, auditable, not model-generated | Requires a rebuilt manifest on refresh |
| ADR-7 | In-memory sessions only | No PII/transcript storage | No cross-restart history (acceptable for demo) |
| ADR-8 | Versioned collections with atomic swap | Safe refresh; reproducible builds | Extra disk during rebuild |
| ADR-9 | Groq behind `LLMProvider` interface | Model ID in PRD is uncertain; easy swap | Thin abstraction layer |
| ADR-10 | React SPA + FastAPI | PRD prefers Groww-quality UI; clean API contract | More setup than Streamlit |

---

## 23. Assumptions, Risks & Follow-ups

Inherited from `PRD.md`:

| # | Item | Architectural note |
|---|---|---|
| A1 | `qwen/qwen3.8-27b` model ID | Config-driven; verify against Groq's model list; fall back to the closest available Qwen model. |
| A2 | React vs Streamlit | React is the target; Streamlit fallback must use the same `/api/chat` contract. |
| A3 | Local demo | No auth, no multi-tenant, no managed DB. |
| A4 | Manual corpus refresh | CLI-driven; no scheduler. |
| A5 | Statement-download guidance | Answered from the AMC overview page; `fact_type: statements`. |
| A6 | Educational link for refusals | Must come from the five approved URLs; if a broader official Groww education page is approved, add it to `sources.yaml` (and re-ingest) rather than special-casing code. |

Technical risks:

| Risk | Mitigation |
|---|---|
| Scheme-page extraction changes | Section validators + fixtures; fail loudly on ingest. |
| Advisory phrasing not caught by lexicon | Add an optional LLM intent classifier fallback + expand eval suite; fail-safe output guard. |
| 3-sentence limit harms completeness | Answer the core fact, then offer a follow-up; trim at sentence boundaries. |
| Groq rate limits during demo | Extractive fallback + small LRU cache + pre-warmed examples. |
| Ambiguous scheme questions | Single clarifying question with the in-scope scheme list. |
