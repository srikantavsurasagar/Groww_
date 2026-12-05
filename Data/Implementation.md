# Implementation Plan — Groww Mutual Fund FAQ Assistant (RAG Demo)

**Product:** Facts-only FAQ assistant for HDFC Mutual Fund schemes
**Companion documents:** [`PRD.md`](PRD.md) · [`architecture.md`](architecture.md)
**Document type:** Phased Implementation Plan
**Status:** Ready for build
**Last updated:** 2026-12-05

---

## 1. How to use this plan

This plan turns the architecture into **eight build phases (0–7)**. Each phase:

- Produces a **runnable, demonstrable artifact** (no phase ends with untested code).
- Has **explicit tasks**, **files**, **tests**, and an **exit gate**.
- Maps back to the RAG stage it implements (Loading → Chunking → Embedding/Indexing → Retrieval → Generation → UI → QA).

**Working rules**

1. **One phase = one branch = one review/commit series.** Tag the repo at each gate (e.g., `phase-2-chunking`).
2. **Never skip a gate.** Later phases assume earlier artifacts exist and are validated.
3. **Every phase ships tests** for its own logic; the eval harness (Phase 7) measures the whole product.
4. **Compliance is built in, not deferred.** PII, advice, and citation guards are implemented in Phase 5 but their acceptance tests are written in parallel with the code.
5. **No scope drift from the corpus.** The only allowed URLs are the five in `config/sources.yaml`.
6. **Demo checkpoints are mandatory.** If you cannot run the phase's demo command, the phase is not done.

**Artifact flow**

```
Phase 0  scaffold + config + health API
   │
Phase 1  corpus/raw/*.json            (Loading)
   │
Phase 2  corpus/chunks.jsonl          (Chunking)
   │
Phase 3  corpus/embeddings.jsonl + corpus/chroma/ + manifest.active_collection  (Embedding/Indexing)
   │
Phase 4  retrieval result + primary citation                                    (Retrieval)
   │
Phase 5  /api/chat answer pipeline + guardrails                                 (Generation)
   │
Phase 6  React chat UI
   │
Phase 7  eval suite + acceptance + demo sign-off
```

---

## 2. Phase map

| Phase | RAG stage / focus | Primary output | Depends on | Est. | Gate demo |
|---|---|---|---|---|---|
| **0** | Setup & scaffold | Running FastAPI skeleton, config, allowlist, health | — | 0.5 d | `GET /api/health` returns 200 |
| **1** | **Loading** | `corpus/raw/<id>.json` for 5 sources + manifest | 0 | 1.0 d | `ingest load` builds 5 validated docs |
| **2** | **Chunking** | `corpus/chunks.jsonl` with fact-safe metadata | 1 | 0.5 d | `ingest chunk` produces inspectable chunks |
| **3** | **Embedding + Indexing** | `corpus/embeddings.jsonl`, Chroma collection, active collection in manifest | 2 | 0.5 d | Vector query returns the right chunk |
| **4** | **Retrieval** | Top-k chunks, scheme-aware ranking, single citation, no-context path | 3 | 1.0 d | `retrieve` CLI answers 5 test questions with correct page |
| **5** | **Generation + Guardrails** | `/api/chat` with PII/intent/formatter/output guards | 4 | 2.0 d | All 7 response types work end-to-end |
| **6** | **Chat UI** | React chat interface matching PRD §10 | 5 (contract), 0 | 1.5 d | Polished UI answers a live question |
| **7** | **QA & Demo** | Golden eval suite, acceptance report, demo script | 5, 6 | 1.0 d | PRD §13 checklist passes |

**Total:** ~8 working days for one developer; Phases 5 and 6 can overlap once the `/api/chat` contract is frozen.

---

## 3. Global setup and conventions

### 3.1 Prerequisites

- Windows 10/11 (PowerShell), Python 3.10+, Node 18+, Git.
- A Groq API key for Phase 5+ (`https://console.groq.com/keys`).
- Internet access for the one-time corpus fetch and the embedding-model download.

### 3.2 One-time repository scaffolding (do in Phase 0)

Create the structure below exactly as specified in `architecture.md` §4:

```
GrowApp/
├─ Data/                     # docs only
├─ config/
│  ├─ sources.yaml
│  └─ settings.yaml
├─ corpus/                   # runtime artifacts (git-ignored except .gitkeep)
├─ backend/
│  ├─ app/
│  │  ├─ main.py
│  │  ├─ api/ core/ models/ services/ cli/
│  │  └─ __init__.py (and in every package)
│  ├─ tests/{unit,integration,eval}/
│  └─ requirements.txt
├─ frontend/
├─ scripts/
├─ .env.example
├─ .gitignore
└─ README.md
```

Every Python package directory needs `__init__.py` so `python -m backend.app.cli...` works from the repo root.

### 3.3 Dependencies (pin versions after first install)

`backend/requirements.txt`:

```
fastapi
uvicorn[standard]
pydantic
pydantic-settings
httpx
beautifulsoup4
lxml
sentence-transformers
chromadb
groq
python-dotenv
pytest
pytest-asyncio
respx
```

Add `playwright` **only if** the static fetch in Phase 1 cannot extract the five pages (see Phase 1 fallback). Record exact pins (`pip freeze`) once the environment is stable.

### 3.4 Configuration defaults

`config/settings.yaml` (values from `architecture.md` §14):

```yaml
app:
  env: local
  max_message_chars: 500
  session_ttl_minutes: 30
  rate_limit_per_minute: 20

ingest:
  timeout_seconds: 20
  min_content_chars: 1500
  user_agent: "GrowAppRAGDemo/0.1 (local demo)"

chunking:
  max_chunk_tokens: 800
  min_chunk_tokens: 80
  overlap_tokens: 100
  keep_tables_intact: true

embedding:
  model: all-MiniLM-L6-v2
  batch_size: 64

retrieval:
  top_k_query: 8
  top_k_context: 5
  min_score: 0.25
  scheme_boost: 0.15
  fact_type_boost: 0.10
  lexical_boost: 0.05

generation:
  model: qwen/qwen3.8-27b   # verify actual Groq model ID (Phase 5)
  temperature: 0.1
  max_tokens: 220
  timeout_seconds: 12
```

`.env.example`:

```
GROQ_API_KEY=
LLM_MODEL=qwen/qwen3.8-27b
CHROMA_PATH=./corpus/chroma
APP_ENV=local
```

`.gitignore` must include: `.env`, `.venv/`, `__pycache__/`, `corpus/raw/`, `corpus/chroma/`, `corpus/*.jsonl`, `corpus/manifest.json`, `corpus/embeddings.*`, `node_modules/`, `frontend/dist/`.

### 3.5 Common commands

| Action | Command |
|---|---|
| Activate venv | `.\.venv\Scripts\Activate.ps1` |
| Run API | `uvicorn backend.app.main:app --reload --port 8000` |
| Unit tests | `pytest backend/tests/unit -q` |
| All tests | `pytest -q` |
| Ingest stage | `python -m backend.app.cli.ingest <load\|chunk\|embed\|index>` |
| Retrieval demo | `python -m backend.app.cli.retrieve --question "..."` |
| Eval | `python -m backend.app.cli.eval --suite all` |
| Frontend | `cd frontend; npm run dev` |

---

## 4. Phase 0 — Setup, Configuration & API Skeleton

**Goal:** A running backend with validated configuration, the five-source allowlist, and a health endpoint. No RAG yet.

**Depends on:** nothing.

### 4.1 Tasks

- [ ] **P0-1 — Repo scaffold.** Create all folders and `__init__.py` files from §3.2. Add `.gitignore`, `.env.example`, `README.md` stub.
- [ ] **P0-2 — Dependencies.** Create `backend/requirements.txt` (§3.3), create `.venv`, install, and freeze versions.
- [ ] **P0-3 — Source allowlist.** Create `config/sources.yaml` with exactly the five approved HDFC/Groww URLs and metadata (`id`, `category`, `scheme_name`, `title`, `url`). Copy the canonical values from `architecture.md` §5.1.
- [ ] **P0-4 — Settings loader.** `backend/app/core/config.py`: load `.env` → `config/settings.yaml` → defaults using `pydantic-settings`. Expose a cached `get_settings()`.
- [ ] **P0-5 — Source registry.** `backend/app/services/ingestion/sources.py`: load and validate `sources.yaml`; implement `assert_allowed_url(url)` (exact match against the five URLs; reject everything else) and `get_source(id)`.
- [ ] **P0-6 — Error model.** `backend/app/core/errors.py`: typed application errors (`ConfigError`, `CorpusMissing`, `LLMUnavailable`, `RateLimited`) with stable codes.
- [ ] **P0-7 — Redacting logger.** `backend/app/core/logging.py`: JSON logs with `request_id`, level, event, timings. Redact `Authorization`, `GROQ_API_KEY`, key-shaped strings (`gsk_...`), and never accept raw question text in log calls.
- [ ] **P0-8 — FastAPI skeleton.** `backend/app/main.py`: create app, CORS for `http://localhost:5173` only, mount routers, exception handlers.
- [ ] **P0-9 — Health endpoint.** `GET /api/health` returns `{status, corpus_ready, corpus_version, active_collection, model}`. Before Phase 3, `corpus_ready=false` (HTTP 200 with an explicit status).
- [ ] **P0-10 — Scripts.** `scripts/dev.ps1` starts the API; `scripts/refresh_corpus.ps1` runs load → chunk → embed → index.
- [ ] **P0-11 — Tests.** `tests/unit/test_config.py`, `test_sources.py`: settings precedence, exactly 5 sources, allowlist rejects a sixth URL, duplicate IDs rejected.

### 4.2 Files touched

```
config/sources.yaml, config/settings.yaml
backend/app/main.py
backend/app/core/{config,logging,errors}.py
backend/app/services/ingestion/sources.py
backend/app/api/{chat,catalog,admin}.py   # stubs
backend/tests/unit/test_config.py
backend/tests/unit/test_sources.py
.env.example, .gitignore, README.md, scripts/dev.ps1
```

### 4.3 Verification

```powershell
.\.venv\Scripts\Activate.ps1
uvicorn backend.app.main:app --port 8000
# in another terminal
Invoke-RestMethod http://localhost:8000/api/health
pytest backend/tests/unit -q
```

Expected: health JSON with `corpus_ready: false`; tests green.

### 4.4 Exit gate (Phase 0)

- [ ] API starts with one command.
- [ ] `/api/health` responds 200.
- [ ] Exactly five sources load; a sixth is rejected before any network call.
- [ ] No secrets in the repo; `.env` ignored.
- [ ] Unit tests pass.

---

## 5. Phase 1 — RAG Stage 1: Loading

**Goal:** Produce one normalized, validated JSON document per approved URL, with metadata and fetch timestamps, without ever following a link.

**Depends on:** Phase 0.

### 5.1 Tasks

- [ ] **P1-1 — Data models.** In `backend/app/models/schemas.py` (or `ingestion/models.py`), define `SourceConfig`, `RawDocument`, `Section` per `architecture.md` §5.2.
- [ ] **P1-2 — Fetcher.** `services/ingestion/loader.py`:
  - Iterate **only** `sources.yaml`.
  - `httpx.Client(timeout=20, follow_redirects=False)`; reject any redirect to a non-identical URL.
  - Send the configured user agent.
  - Cache raw HTML under `corpus/raw/_html/<id>.html`.
  - One request per source per refresh; no pagination, query variants, or link enqueueing.
- [ ] **P1-3 — Extractor.** `services/ingestion/extractor.py`:
  - Parse with BeautifulSoup (`lxml`).
  - Remove `script`, `style`, `nav`, `footer`, `header`, comment nodes.
  - Prefer `main`/`article` content; otherwise the densest content container.
  - Convert tables to **label/value lines** (never raw `<td>` soup).
  - Split into `sections[]` at `h1`–`h4` boundaries.
  - Strip anchors: keep anchor text, drop `href`s entirely.
  - Normalize whitespace and currency/percent symbols consistently.
- [ ] **P1-4 — Validators.** Per source:
  - Page must contain the expected scheme name (case-insensitive).
  - `min_content_chars` (default 1500) after normalization.
  - Scheme pages must contain at least 3 recognizable fact sections from: expense ratio, exit load, minimum SIP/investment, lock-in, riskometer, benchmark.
  - AMC overview must contain "HDFC" and statement/download guidance.
  - On failure: do **not** overwrite the previous raw file; record the failure in the ingest report.
- [ ] **P1-5 — Content hash & timestamps.** Normalize text → `sha256`; set `fetched_at` (UTC ISO-8601). Hash is used later for incremental refresh.
- [ ] **P1-6 — Manifest (partial).** `corpus/manifest.json`: `corpus_version`, `built_at`, `oldest_fetched_at`, `sources[]` with `source_id`, `url`, `fetched_at`, `content_hash`, and `chunk_count: 0`. Write via temp file + `os.replace` (atomic).
- [ ] **P1-7 — CLI.** `backend/app/cli/ingest.py` with `load` subcommand: loads, extracts, validates, writes `corpus/raw/<id>.json`, prints a per-source report table.
- [ ] **P1-8 — Fixtures.** Save one accepted HTML file per source under `backend/tests/fixtures/html/` for offline tests. Do not commit anything scraped from other pages.
- [ ] **P1-9 — Tests.** `tests/unit/test_loader.py`, `test_extractor.py`:
  - Allowlist rejection happens before fetch.
  - Redirect to another host/path rejected.
  - Tables survive as label/value text.
  - Sections split on headings.
  - Validation fails on a thin page.
  - Content hash is stable across whitespace changes.
  - No anchor hrefs in extracted text.
- [ ] **P1-10 — Integration test.** `tests/integration/test_ingest_load.py` runs `load` against fixtures (mock HTTP with `respx`) and asserts five raw files + manifest entries.

### 5.2 Extraction fallback (only if needed)

If the static fetch returns a shell without scheme content:

1. Confirm once manually that the URL renders content in a browser.
2. Add a **render-only** fallback using Playwright that opens **exactly the five configured URLs**, waits for content, and saves the HTML. It must not click, scroll to load extra content, or navigate to links.
3. Keep `FETCH_MODE=http|browser` in config; default `http`.
4. Document the fallback in the README. This is still the same public page, not a new source.

### 5.3 Expected output

```
corpus/raw/amc-overview.json
corpus/raw/hdfc-large-cap.json
corpus/raw/hdfc-flexi-cap.json
corpus/raw/hdfc-elss.json
corpus/raw/hdfc-mid-cap.json
corpus/manifest.json
```

Inspect one document and confirm: scheme name, category, `fetched_at`, `content_hash`, `sections[]`, no URLs inside the text.

### 5.4 Verification

```powershell
python -m backend.app.cli.ingest load
Get-Content .\corpus\raw\hdfc-elss.json | ConvertFrom-Json | Select-Object source_id,url,fetched_at,content_hash
Get-Content .\corpus\manifest.json | ConvertFrom-Json
pytest backend/tests/unit/test_loader.py backend/tests/unit/test_extractor.py -q
```

### 5.5 Exit gate (Phase 1)

- [ ] All five sources extracted and validated (or a documented, deliberate exception).
- [ ] No page beyond the five was requested.
- [ ] No links are stored or followed.
- [ ] Manifest is atomic and complete for this stage.
- [ ] Offline fixture tests pass.

---

## 6. Phase 2 — RAG Stage 2: Chunking

**Goal:** Fact-preserving chunks that never split a label/value pair or table row, with complete citation metadata.

**Depends on:** Phase 1.

### 6.1 Tasks

- [ ] **P2-1 — Models.** Add `Chunk` and `ChunkMetadata` per `architecture.md` §5.3. Required metadata: `source_id`, `source_url`, `page_title`, `scheme_name`, `category`, `section_heading`, `fact_type`, `chunk_index`, `fetched_at`, `corpus_version`.
- [ ] **P2-2 — Tokenizer.** Use the `all-MiniLM-L6-v2` tokenizer (`AutoTokenizer` / `SentenceTransformer.tokenizer`) to count tokens. Load once; cache in the chunker instance.
- [ ] **P2-3 — Block builder.** Within each section, produce atomic blocks:
  - paragraph;
  - heading + paragraph when the paragraph depends on the heading;
  - one table row per block;
  - one "label: value" pair per block.
  - Never split a block across chunks.
- [ ] **P2-4 — Packer.** `services/ingestion/chunker.py`:
  - Pack blocks into a chunk until `max_chunk_tokens` (800).
  - If a single block exceeds the limit, split at sentence boundaries (never inside a table row/label pair).
  - Apply `overlap_tokens` (100) using trailing sentences from the previous chunk within the same section.
  - Merge a trailing chunk shorter than `min_chunk_tokens` (80) into the previous chunk in the same section.
- [ ] **P2-5 — Context prefix.** For context-dependent chunks, prepend `"{scheme_name} — {section_heading}: "` so the chunk is self-contained for embedding and citation.
- [ ] **P2-6 — `fact_type` mapping.** Deterministic regex over heading + first lines:
  - `expense ratio` → `expense_ratio`
  - `exit load` → `exit_load`
  - `minimum sip` / `min sip` → `minimum_sip`
  - `minimum investment` / `min investment` → `minimum_investment`
  - `lock-in` / `lock in` → `lock_in`
  - `riskometer` → `riskometer`
  - `benchmark` → `benchmark`
  - `statement` / `capital gain` → `statements`
  - AMC page fallback → `amc_overview`
  - otherwise → `other`
- [ ] **P2-7 — Deterministic IDs.** `chunk_id = f"{source_id}:{chunk_index:04d}"`. Stable across re-runs of the same input.
- [ ] **P2-8 — Writer.** Write UTF-8 JSONL to `corpus/chunks.jsonl`; update `manifest.chunk_count`, `manifest.corpus_version`, and per-source counts.
- [ ] **P2-9 — CLI.** Add `chunk` subcommand reading `corpus/raw/*.json`.
- [ ] **P2-10 — Tests.** `tests/unit/test_chunker.py`:
  - No chunk exceeds `max_chunk_tokens` (except a single unavoidable block; assert it is split at sentence boundaries).
  - No chunk below `min_chunk_tokens` unless it is the only chunk in a section.
  - Table rows and label/value pairs remain intact.
  - Overlap exists between adjacent chunks in a section.
  - Every chunk has the full metadata set.
  - `fact_type` mapping for all eight categories.
  - Chunk IDs stable across runs.

### 6.2 Verification

```powershell
python -m backend.app.cli.ingest chunk
Get-Content .\corpus\chunks.jsonl | Select-Object -First 3
# Spot-check the ELSS lock-in fact is one intact chunk:
Select-String -Path .\corpus\chunks.jsonl -Pattern 'lock-in'
pytest backend/tests/unit/test_chunker.py -q
```

### 6.3 Exit gate (Phase 2)

- [ ] `corpus/chunks.jsonl` contains chunks for all five sources.
- [ ] Every required fact type appears at least once.
- [ ] ELSS lock-in, expense ratio, exit load, minimum SIP, riskometer, benchmark, and statements are each retrievable as intact chunks.
- [ ] Manifest counts match the file.
- [ ] Chunker tests pass.

---

## 7. Phase 3 — RAG Stage 3: Embedding & Indexing

**Goal:** A reproducible, versioned ChromaDB index built with `all-MiniLM-L6-v2`, swapped in atomically.

**Depends on:** Phase 2.

### 7.1 Tasks

- [ ] **P3-1 — Embedder.** `services/ingestion/embedder.py`:
  - `SentenceTransformer("all-MiniLM-L6-v2")`, loaded once.
  - `normalize_embeddings=True`, batch size 64, CPU.
  - Warm-up encode at startup with a dummy string.
  - Expose `encode(texts) -> list[list[float]]` and `encode_one(text)`.
- [ ] **P3-2 — Embedding artifact.** `embed` subcommand writes `corpus/embeddings.jsonl`:
  ```json
  {"chunk_id": "hdfc-elss:0042", "embedding": [0.0123, ...]}
  ```
  384 floats per chunk. Validate: one embedding per chunk, IDs unique, finite values, L2 norm ≈ 1.
- [ ] **P3-3 — Indexer.** `services/ingestion/indexer.py`:
  - `chromadb.PersistentClient(path=settings.chroma_path)`.
  - Collection name `hdfc_mf_corpus_v<corpus_version>`; metadata `{"hnsw:space": "cosine"}`.
  - Add `ids=chunk_id`, `documents=chunk.text`, `metadatas` (flat str/int/float/bool only), `embeddings`.
  - Validate `collection.count() == manifest.chunk_count` before activation.
- [ ] **P3-4 — Atomic swap.** Write the manifest to a temp file with `active_collection` set, then `os.replace`. The API reads `active_collection` at startup. Never point to a partial collection. Optionally delete older collections only after a successful swap.
- [ ] **P3-5 — Versioning.** `corpus_version = UTC date + "." + revision` (e.g., `2026-12-05.1`), bumping the suffix when a manifest already exists for that date.
- [ ] **P3-6 — CLI.** Add `embed` and `index` subcommands; `refresh_corpus.ps1` chains all four.
- [ ] **P3-7 — Tests.** `tests/unit/test_embedder.py`, `test_indexer.py`:
  - Dimension is 384; vectors are normalized.
  - Embedding count equals chunk count.
  - Index count equals chunk count.
  - Cosine search for "ELSS lock-in" returns an ELSS lock-in chunk in the top 3.
  - Re-running `index` with the same version is rejected or creates a bumped version (no silent overwrite).
  - Metadata values are Chroma-safe.

### 7.2 Verification

```powershell
python -m backend.app.cli.ingest embed
python -m backend.app.cli.ingest index
Get-Content .\corpus\manifest.json | ConvertFrom-Json | Select-Object corpus_version,embedding_model,embedding_dim,chunk_count,active_collection
pytest backend/tests/unit/test_embedder.py backend/tests/unit/test_indexer.py -q
```

Sanity check in a Python REPL:

```python
import chromadb
from sentence_transformers import SentenceTransformer
m = SentenceTransformer("all-MiniLM-L6-v2")
c = chromadb.PersistentClient(path="./corpus/chroma")
col = c.get_collection("hdfc_mf_corpus_v2026-12-05.1")
q = m.encode(["ELSS lock-in"], normalize_embeddings=True).tolist()
print(col.query(query_embeddings=q, n_results=3)["metadatas"])
```

### 7.3 Exit gate (Phase 3)

- [ ] Embeddings file complete; vectors normalized.
- [ ] Chroma collection count equals chunk count.
- [ ] Manifest points to the validated collection.
- [ ] A smoke query returns a relevant chunk.
- [ ] Rebuild is idempotent/handled safely.

---

## 8. Phase 4 — RAG Stage 4: Retrieval

**Goal:** Given a question and session context, return the top-5 chunks, one primary citation, and a no-context fallback — with no LLM involved.

**Depends on:** Phase 3.

### 8.1 Tasks

- [ ] **P4-1 — Query normalization.** `services/rag/query.py`: lowercase, trim, collapse whitespace, strip punctuation noise; cap at 500 chars.
- [ ] **P4-2 — Scheme resolution.**
  - Alias map derived from the source registry:
    - "large cap" → `hdfc-large-cap`
    - "flexi" / "flexi cap" → `hdfc-flexi-cap`
    - "elss" / "tax saver" → `hdfc-elss`
    - "mid cap" → `hdfc-mid-cap`
    - "amc" / "hdfc mutual fund" (without a scheme) → `amc-overview`
  - If no scheme is named and the session has `active_scheme_id`, use it for follow-ups.
  - If multiple schemes are named, return `ambiguous_schemes` (Phase 5 turns this into a clarifying question).
- [ ] **P4-3 — Retrieval.** `services/rag/retrieval.py`:
  - Embed the (context-augmented) query with the shared embedder.
  - Chroma query `top_k_query=8`.
  - Compute `final_score = cosine + scheme_boost + fact_type_boost + lexical_boost` using the architecture's formula.
  - If a scheme is explicit, apply a soft preference (or hard `source_id` filter first, then fall back to unfiltered).
  - Filter `final_score >= min_score`; sort; keep `top_k_context=5`.
  - Detect `no_context` when nothing clears the threshold.
- [ ] **P4-4 — Citation resolver.** `services/rag/citation.py`:
  - Group candidates by `source_url`.
  - Page score = sum of its top-2 chunk scores.
  - Pick the highest page (tie-break: best single score, then `sources.yaml` order).
  - Return `{title, url, scheme, category}` from metadata/config.
  - Fallback to AMC overview when `no_context`.
- [ ] **P4-5 — Context selection.** Prefer chunks from the primary page; add cross-page chunks only if needed. Never return more than one citation.
- [ ] **P4-6 — Debug store.** Keep the last retrieval result per session in memory (chunks, scores, primary citation) for `/api/debug/last-retrieval` in Phase 5.
- [ ] **P4-7 — CLI.** `backend/app/cli/retrieve.py`: `--question`, optional `--scheme`, prints JSON with top chunks, scores, and citation.
- [ ] **P4-8 — Tests.** `tests/unit/test_retrieval.py`, `test_citation.py`, `test_query.py`:
  - Each factual test question returns the correct `source_id` in the top 3.
  - Scheme boost changes ranking when two schemes have similar chunks.
  - Follow-up ("What about its exit load?") inherits the active scheme.
  - Ambiguous "HDFC fund" returns a clarification signal.
  - Citation is always exactly one approved URL; ties break deterministically.
  - Below-threshold query returns `no_context` and the AMC overview citation.
  - No URL outside `sources.yaml` can be produced.

### 8.2 Reference questions for this phase

| Question | Expected primary source |
|---|---|
| What is the expense ratio of HDFC Large Cap Fund? | `hdfc-large-cap` |
| What is the lock-in period for HDFC ELSS Tax Saver Fund? | `hdfc-elss` |
| What is the minimum SIP for HDFC Mid Cap Fund? | `hdfc-mid-cap` |
| What is the exit load for HDFC Flexi Cap Fund? | `hdfc-flexi-cap` |
| How do I download a capital-gains statement? | `amc-overview` |

### 8.3 Verification

```powershell
python -m backend.app.cli.retrieve --question "What is the lock-in period for HDFC ELSS Tax Saver Fund?"
python -m backend.app.cli.retrieve --question "What is the expense ratio?" --scheme hdfc-flexi-cap
pytest backend/tests/unit/test_retrieval.py backend/tests/unit/test_citation.py -q
```

### 8.4 Exit gate (Phase 4)

- [ ] All five reference questions retrieve the correct page and chunk.
- [ ] Exactly one citation is produced, always from the allowlist.
- [ ] Follow-up context works.
- [ ] No-context path returns a valid fallback citation.
- [ ] Retrieval is demonstrable without any LLM call.

---

## 9. Phase 5 — RAG Stage 5: Generation, Guardrails & API

**Goal:** A complete `/api/chat` pipeline: PII → intent → retrieval → generation → formatting → output guard, with every response type and failure fallback.

**Depends on:** Phase 4.

### 9.1 Tasks

- [ ] **P5-0 — Model verification (do first).** List Groq's available models and confirm the exact ID for the specified Qwen model. Record the chosen ID in `.env` / `config/settings.yaml` and the README. If unavailable, pick the closest Qwen instruct model and document the change (PRD A1).
- [ ] **P5-1 — PII guard.** `services/rag/pii.py`:
  - Regexes for PAN, Aadhaar, email, Indian phone (with optional +91), OTP near "otp"/"code", account number near "account"/"a/c".
  - Word boundaries and context to avoid false positives (dates, amounts, expense ratios).
  - `scan(text) -> PIIResult(has_pii, classes, redacted_text)`.
  - On hit: return a `privacy` response; **never** call the LLM; never log the raw value; do not persist the turn (optionally store `[redacted]`).
  - Second defensive pass over the model draft.
- [ ] **P5-2 — Intent gate.** `services/rag/intent.py`, evaluated in this order:
  1. `PII` (handled by P5-1 before this).
  2. `OUT_OF_SCOPE`: other AMCs, non-mutual-fund, account-specific requests.
  3. `ADVISORY`: "should i", "buy", "sell", "invest in", "recommend", "best fund", "good investment", "worth it", "hold or exit", "suggest".
  4. `PERFORMANCE`: "returns", "cagr", "xirr", "profit", "performance", "beat", "compare returns", "how much will i make".
  5. `GREETING`: short greetings / "what can you do".
  6. `FACTUAL`: in-scope scheme/AMC + fact keyword; otherwise fall through to `OUT_OF_SCOPE`.
  - Mixed advisory + factual → `ADVISORY` (refuse the advice).
  - Optional LLM classifier fallback only when rules are inconclusive; never for PII.
- [ ] **P5-3 — Response templates.** `services/rag/templates.py` (or constants):
  - Refusal: polite facts-only message + approved educational link (AMC overview) + "Facts-only. No investment advice."
  - Performance redirect: no numbers, approved page link.
  - Out-of-scope: scope message + AMC overview link.
  - Privacy: no PII echo, no citation required.
  - No-answer: "I couldn't find this in the approved HDFC Mutual Fund pages." + AMC link.
  - Clarification: list the five in-scope schemes.
- [ ] **P5-4 — Prompt builder.** `services/rag/prompt.py`: constant system policy (architecture §10.2) + user prompt with `[S1]…[S5]` context blocks, last two redacted turns, question. Enforce a context character budget (~6000) and truncate whole chunks only.
- [ ] **P5-5 — Provider.** `services/rag/generator.py`:
  - `LLMProvider` protocol + `GroqProvider` (Groq SDK or OpenAI-compatible HTTP).
  - Config-driven model, temperature 0.1, max_tokens 220, timeout 12 s.
  - One retry on 429/5xx only; no retry on 4xx auth errors.
  - Typed errors mapped to `LLMUnavailable`/`LLMTimeout`.
- [ ] **P5-6 — Formatter.** `services/rag/formatter.py`:
  - Sentence split with abbreviation handling; max 3 sentences in the body.
  - Strip all URLs from the body.
  - Append the single citation (from the resolver) and `Last updated from sources: <date>`.
  - Timestamp source: primary source `fetched_at`, fallback `manifest.oldest_fetched_at` (server-side only).
  - Build the typed `ChatResponse`.
- [ ] **P5-7 — Output guard.** `services/rag/guard.py`:
  - Citation allowlist re-check.
  - Advice/performance lexicon scan → replace with refusal template.
  - PII echo scan → privacy fallback.
  - Sentence limit enforcement.
  - Never allow more than one URL.
- [ ] **P5-8 — Extractive fallback.** On timeout/empty/5xx: take the top chunk, extract 2–3 sentences, attach the citation, set `degraded: true`.
- [ ] **P5-9 — Orchestrator.** `services/rag/pipeline.py`: run PII → intent → retrieval (or static route) → prompt → LLM → format → guard. Owns timing, `request_id`, and error mapping. One place decides the response type.
- [ ] **P5-10 — Session store.** `services/session.py`: in-memory dict, TTL 30 min, max 12 turns, `active_scheme_id`, reset; thread-safe; never writes to disk; stores redacted text only.
- [ ] **P5-11 — API.** `api/chat.py`: `POST /api/chat` (1–500 chars validation), `POST /api/session/reset`; `api/catalog.py`: `/api/sources`, `/api/examples`; `api/admin.py`: local-only ingest/debug endpoints; `/api/health` updated with corpus/model status.
- [ ] **P5-12 — Rate limiting & errors.** In-memory token bucket (20/min per session/IP); `429` and `503` per architecture §12.3. No stack traces or prompts in responses.
- [ ] **P5-13 — Tests.** Unit: PII (all classes + false positives), intent (all classes + mixed), prompt (no raw PII, context cap), formatter (3 sentences, URL strip, timestamp), guard (advice replacement, single citation), session (TTL, reset). Integration with a mocked provider: all seven response types; PII path makes zero provider calls; timeout triggers extractive fallback; every citation is allowlisted.
- [ ] **P5-14 — Manual end-to-end run.** Start the API and exercise all routes (see §9.2).

### 9.2 Verification (end-to-end API)

```powershell
$body = @{ session_id = $null; message = "What is the lock-in period for HDFC ELSS Tax Saver Fund?" } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri http://localhost:8000/api/chat -Body $body -ContentType 'application/json'

# Repeat for:
#  "Should I buy HDFC Flexi Cap Fund?"                  -> refusal
#  "Which fund gave the highest returns last year?"     -> performance_redirect
#  "My PAN is ABCDE1234F, what is the exit load?"       -> privacy (no LLM)
#  "What is the expense ratio of SBI Bluechip Fund?"    -> out_of_scope
#  "How do I download a capital-gains statement?"       -> answer (amc-overview)
```

Assert each response has the correct `type`, exactly one allowlisted `citation` (where required), `last_updated`, and a body of ≤ 3 sentences.

Unit/integration tests:

```powershell
pytest backend/tests/unit -q
pytest backend/tests/integration -q
```

### 9.3 Exit gate (Phase 5)

- [ ] All seven response types work.
- [ ] PII input never reaches the LLM and is never logged/persisted.
- [ ] Advisory/performance questions never return a recommendation or a numeric return.
- [ ] Every answer has exactly one approved citation, ≤ 3 sentences, and the timestamp footer.
- [ ] Groq timeout/5xx produces an extractive answer with `degraded: true`.
- [ ] No secret appears in the browser bundle or logs.
- [ ] Integration tests pass with a mocked provider.

---

## 10. Phase 6 — Chat UI

**Goal:** A polished, Claude/ChatGPT-style interface that consumes `/api/chat` and matches PRD §10.

**Depends on:** Phase 5 contract (can start with mocked responses after P5-11 is frozen), Phase 0 scaffolding.

### 10.1 Tasks

- [ ] **P6-1 — Scaffold.** Vite + React + TypeScript in `frontend/`. Add `VITE_API_BASE_URL=http://localhost:8000`. Choose Tailwind or CSS modules and define design tokens (color, spacing, radius, type scale).
- [ ] **P6-2 — API client & types.** `src/api/client.ts`, `src/types.ts` mirroring the `ChatResponse` schema (type, answer, citation, last_updated, degraded). Handle non-200 errors and timeouts.
- [ ] **P6-3 — State hook.** `src/hooks/useChat.ts`: messages, pending state, session id (`sessionStorage`, not localStorage), send, retry, reset. Keep messages in memory for the tab; no transcript persistence.
- [ ] **P6-4 — Layout.** `ChatWindow`: header with product name and persistent disclaimer; scrollable message area; composer pinned at the bottom; responsive max-width for desktop.
- [ ] **P6-5 — Empty state.** `EmptyState`: welcome line, three clickable example questions, and the note **"Facts-only. No investment advice."** Use `/api/examples` with a static fallback.
- [ ] **P6-6 — Messages.** `MessageList` / `MessageBubble`: distinct visual variants for `answer`, `refusal`, `privacy`, `performance_redirect`, `out_of_scope`, `no_answer`, `error`. Plain-text rendering only; no `dangerouslySetInnerHTML`.
- [ ] **P6-7 — Citation card.** `CitationCard`: page title + URL, opens in a new tab with `rel="noopener noreferrer"`. Only from the API response, never parsed from model text.
- [ ] **P6-8 — Composer.** Autosize textarea, Enter sends, Shift+Enter newline, disabled while pending, 500-char guard, accessible label.
- [ ] **P6-9 — Status & feedback.** `TypingIndicator` during requests; error message with retry; `aria-live="polite"` announcements; loading skeleton for example questions.
- [ ] **P6-10 — Disclaimer.** Persistent under the composer **and** in the header (or a sticky footer), exact copy: "Facts-only. No investment advice."
- [ ] **P6-11 — New chat.** `NewChatButton` calls `/api/session/reset` and clears the message list/session id.
- [ ] **P6-12 — Responsive & accessibility.** Desktop-first; mobile breakpoint; WCAG AA contrast; visible focus rings; keyboard navigation.
- [ ] **P6-13 — Tests.** Vitest + React Testing Library: empty state renders 3 examples; sending a message shows typing then answer; citation link has correct rel/target; disclaimer always present; error state retries; new chat clears.
- [ ] **P6-14 — Build check.** `npm run build` succeeds with no type errors.

### 10.2 Verification

```powershell
cd frontend
npm install
npm run dev
# open http://localhost:5173 with the API running
```

Manual checks:

- [ ] Welcome line, 3 example questions, disclaimer visible before any message.
- [ ] Input pinned to the bottom; answers scroll above.
- [ ] Click an example → typed response with a source card.
- [ ] Refusal looks distinct and includes an approved link.
- [ ] New chat clears the conversation.
- [ ] Mobile width (~390 px) remains usable.
- [ ] Keyboard-only flow works.

### 10.3 Exit gate (Phase 6)

- [ ] PRD §10 layout implemented.
- [ ] All response types render correctly.
- [ ] Citation card is clickable and safe.
- [ ] Disclaimer persists at all times.
- [ ] Responsive and accessible.
- [ ] Build passes; UI tests pass.

---

## 11. Phase 7 — QA, Evaluation & Demo

**Goal:** Prove the product meets every PRD acceptance criterion and success metric, then package the demo.

**Depends on:** Phases 5 and 6.

### 11.1 Tasks

- [ ] **P7-1 — Golden dataset.** `backend/tests/eval/golden.yaml`, 25–30 cases covering:
  - all five sources;
  - expense ratio, exit load, minimum SIP, lock-in, riskometer, benchmark, statements;
  - every scheme × at least one fact;
  - advisory refusal, performance redirect, out-of-scope, PII;
  - follow-up/context questions;
  - ambiguous scheme clarification.
  Each case: `question`, `expected_type`, `expected_source_url`, `required_keywords`, `forbidden_keywords`.
- [ ] **P7-2 — Eval runner.** `backend/app/cli/eval.py`:
  - `--suite all|factual|refusal|performance|privacy|citation|format|boundary`
  - `--mock` for CI (no live LLM), default live for final sign-off.
  - Metrics: accuracy, refusal rate, citation validity, sentence compliance, footer presence, forbidden-word violations, latency.
  - Non-zero exit code when a suite is below threshold.
- [ ] **P7-3 — Run the suites.** Targets from PRD §3:
  - factual accuracy ≥ 95%;
  - refusals 100%;
  - performance redirects 100%;
  - privacy 100% (and no provider call);
  - citation 100% allowlisted, exactly one;
  - format 100% ≤ 3 sentences + footer;
  - corpus boundary 100%.
- [ ] **P7-4 — Latency.** Time 10 questions (warm process); record median and p95. Target median ≤ 5 s. If slower, check model warm-up, top-k, context size, and network.
- [ ] **P7-5 — Security/privacy sweep.**
  - `git grep` for keys, `.env`, PAN/email/phone samples.
  - Confirm logs contain no raw questions or answers.
  - Confirm debug endpoints only work with `APP_ENV=local`.
  - Confirm CORS is restricted to the frontend origin.
- [ ] **P7-6 — Corpus boundary audit.** Assert every citation URL in every eval case is in `sources.yaml`. Assert no extra files under `corpus/raw/`.
- [ ] **P7-7 — Manual acceptance.** Walk PRD §13 items 1–12 and check each one in the live UI/API.
- [ ] **P7-8 — Documentation.** Update `README.md` with:
  - prerequisites, install, `.env`, corpus build, run commands;
  - the RAG stage commands (for demoing each stage);
  - model ID note;
  - limitations (demo, local, no history).
- [ ] **P7-9 — Demo script.** 5–7 minute walkthrough (below).
- [ ] **P7-10 — Final tag.** `git tag demo-v1`.

### 11.2 Demo script

1. **Empty state** — welcome line, 3 example questions, disclaimer. *(10 s)*
2. **Factual answer** — click "What is the lock-in period for HDFC ELSS Tax Saver Fund?" → answer, citation card, timestamp. *(20 s)*
3. **Scheme-specific follow-up** — ask "And its exit load?" → context carries ELSS. *(15 s)*
4. **Another fact type** — minimum SIP for Mid Cap; expense ratio for Large Cap. *(30 s)*
5. **Refusal** — "Should I buy HDFC Flexi Cap Fund?" → polite refusal + approved link. *(20 s)*
6. **Performance redirect** — "Which fund gave the best returns?" → no numbers, factsheet/approved link. *(20 s)*
7. **Privacy** — paste a PAN/email → privacy notice, no echo. *(20 s)*
8. **Out of scope** — "What is SBI Bluechip's expense ratio?" → scope message. *(15 s)*
9. **Stage demo** — run `ingest load`, `chunk`, `embed`, `index`, then `retrieve` to show each RAG stage explicitly. *(90 s)*
10. **Close** — recap facts-only policy, single citation, no PII. *(15 s)*

### 11.3 Exit gate (Phase 7 / final)

- [ ] All PRD §13 acceptance criteria pass.
- [ ] All eval suites meet their thresholds.
- [ ] Median latency ≤ 5 s.
- [ ] No PII or secrets in repo/logs/store.
- [ ] README is reproducible on a clean machine.
- [ ] Demo runs start-to-finish without manual data fixes.

---

## 12. Cross-cutting workstreams

| Workstream | Introduced | Maintained in |
|---|---|---|
| **Corpus allowlist** | P0 (config), P1 (loader), P4 (citation), P5 (guard) | Every phase; audit in P7 |
| **No PII** | P0 (log redaction), P5 (guard/session) | P5 tests + P7 sweep |
| **Single citation** | P2 (metadata), P4 (resolver), P5 (formatter/guard) | P4/P5 tests + P7 eval |
| **≤ 3 sentences + timestamp** | P5 (prompt/formatter/guard) | P5 tests + P7 eval |
| **No advice / no performance** | P5 (intent + guard) | P5 tests + P7 eval |
| **Observability** | P0 (structured logs), P5 (request timing), P4 (debug store) | Every phase |
| **Config & secrets** | P0 | Every phase |
| **Docs** | P0 (README stub), P7 (final) | Each phase updates its section |
| **Model portability** | P5 (`LLMProvider`) | P5.0 verification |

---

## 13. Test & evaluation matrix

| Layer | Tool | Phase | Scope |
|---|---|---|---|
| Unit (config/sources) | pytest | 0 | allowlist, precedence |
| Unit (loading) | pytest + fixtures | 1 | extraction, validation, hashing |
| Unit (chunking) | pytest | 2 | token bounds, fact safety, metadata |
| Unit (embedding/index) | pytest + temp Chroma | 3 | dimensions, counts, smoke query |
| Unit (retrieval/citation) | pytest | 4 | ranking, context, single citation |
| Unit (guards/formatter) | pytest | 5 | PII, intent, sentences, URL allowlist |
| Integration (API) | pytest + mocked provider | 5 | all response types, fallbacks |
| UI | Vitest + RTL | 6 | empty state, send flow, citation, a11y |
| Eval | `cli.eval` | 7 | accuracy, refusal, privacy, citation, format |
| Manual | checklist | 7 | PRD §13 |

---

## 14. Schedule & dependencies

```mermaid
flowchart LR
    P0[Phase 0<br/>Setup] --> P1[Phase 1<br/>Loading]
    P1 --> P2[Phase 2<br/>Chunking]
    P2 --> P3[Phase 3<br/>Embed + Index]
    P3 --> P4[Phase 4<br/>Retrieval]
    P4 --> P5[Phase 5<br/>Generation + Guards]
    P0 --> P6[Phase 6<br/>UI scaffold]
    P5 --> P6
    P5 --> P7[Phase 7<br/>QA + Demo]
    P6 --> P7
```

| Phase | Estimate | Can run in parallel with |
|---|---|---|
| 0 | 0.5 d | — |
| 1 | 1.0 d | — |
| 2 | 0.5 d | UI scaffolding after P0 |
| 3 | 0.5 d | UI scaffolding |
| 4 | 1.0 d | UI empty state/components |
| 5 | 2.0 d | UI components against a mocked contract |
| 6 | 1.5 d | Phase 5 (once the contract is frozen) |
| 7 | 1.0 d | — |

**Compressed demo path:** P0 → P1 → P2 → P3 → P4 → P5 → minimal P6 → P7. Do not compress P5 guardrails or P7 privacy checks.

---

## 15. Phase gate checklist (use every phase)

Before marking a phase done:

- [ ] All tasks in the phase are complete.
- [ ] New/changed files match the architecture layout.
- [ ] Unit tests for the phase pass.
- [ ] The phase demo command runs from a clean terminal.
- [ ] Artifacts are reproducible (re-run produces the same result where applicable).
- [ ] No secrets, PII, or unapproved URLs were introduced.
- [ ] Manifest/config is updated if the phase adds corpus metadata.
- [ ] README/phase notes updated (commands, decisions, deviations).
- [ ] Commit/tag created (e.g., `phase-4-retrieval`).

---

## 16. Traceability (phase → requirement)

| Phase | Architecture section | PRD requirements covered |
|---|---|---|
| 0 | §4, §14 | NFR-8, NFR-9; enables all |
| 1 | §6 | Corpus rule, NFR-1, NFR-2, NFR-7 |
| 2 | §7 | FR-1 (fact coverage), NFR-10 |
| 3 | §8, §15 | NFR-5 (latency), NFR-10 |
| 4 | §9 | FR-2, FR-3, FR-7, NFR-1 |
| 5 | §10, §11, §12, §17, §18 | FR-1–FR-13, FR-23, NFR-3, NFR-4, NFR-6 |
| 6 | §13 | FR-14–FR-22 |
| 7 | §19 | All success metrics, PRD §13 |

---

## 17. Risks and rollback

| Risk | Phase | Mitigation | Rollback |
|---|---|---|---|
| Groww pages are JS-rendered / block requests | 1 | Verify manually; render-only Playwright fallback for the same five URLs | Keep previous raw docs; do not index partial content |
| Page structure changes | 1–2 | Validators, fixtures, fail-loud ingest | Restore previous raw/chunks from git or backup |
| Model ID `qwen/qwen3.8-27b` unavailable | 5 | Verify Groq model list first; config-driven provider | Change `LLM_MODEL` env; no code change |
| Poor retrieval for short queries | 4 | Scheme + fact-type boosts, alias map, threshold tuning | Adjust config; re-run Phase 4 tests |
| Model leaks advice/URLs | 5 | Output guard strips/replaces; prompt forbids URLs | Guard fails safe to refusal/extractive answer |
| PII reaches logs | 5 | Redacting logger, no raw text in logs, PII short-circuit | Rotate logs; fix logger; add regression test |
| Answer exceeds 3 sentences | 5 | Formatter trims at sentence boundaries | Regenerate once, then deterministic trim |
| Citation mismatch | 4–5 | Resolver picks one page; guard re-checks allowlist | Fall back to primary resolver citation |
| UI scope creep | 6 | Follow PRD §10 components only | Ship the required empty/send/answer/citation states |
| Groq rate limits during demo | 7 | Extractive fallback + LRU cache + pre-warmed examples | Pre-recorded demo path; retry |

---

## 18. Definition of done (global)

A phase is done when **all** of the following are true:

1. The artifact is produced by a single documented command.
2. Unit tests for the phase pass, and previous phase tests still pass.
3. The phase demo works in a clean terminal with no manual edits.
4. No new source outside `config/sources.yaml` is fetched or cited.
5. No PII is accepted, echoed, logged, or stored.
6. No advice/performance claims or extra citations leak into outputs.
7. Config changes are documented in `README.md` and `.env.example`.
8. The phase is committed and tagged.

---

## 19. Appendix — phase artifact reference

| Artifact | Produced in | Consumed by |
|---|---|---|
| `config/sources.yaml` | P0 | P1, P4, P5, P7 |
| `config/settings.yaml` | P0 | all |
| `corpus/raw/<id>.json` | P1 | P2 |
| `corpus/manifest.json` (partial) | P1 | P2–P5 |
| `corpus/chunks.jsonl` | P2 | P3 |
| `corpus/manifest.json` (chunks) | P2 | P3–P5 |
| `corpus/embeddings.jsonl` | P3 | P3 |
| `corpus/chroma/` | P3 | P4 |
| `corpus/manifest.json` (active collection) | P3 | P4–P5 |
| `RetrievalResult` (runtime) | P4 | P5 |
| `ChatResponse` | P5 | P6, P7 |
| `frontend/` build | P6 | P7 |
| `tests/eval/golden.yaml` + report | P7 | demo sign-off |
