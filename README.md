# Groww Mutual Fund FAQ Assistant (RAG Demo)

A **facts-only** FAQ assistant for HDFC Mutual Fund schemes. It answers from
exactly **five approved Groww pages**, always with **one citation**, and never
gives investment advice or performance claims.

> **Facts-only. No investment advice.**

Project docs live in [`Data/`](Data/): [`PRD.md`](Data/PRD.md),
[`architecture.md`](Data/architecture.md), [`Implementation.md`](Data/Implementation.md).

---

## Status

| Phase | Focus | Status |
|---|---|---|
| 0 | Setup & API skeleton | ✅ |
| 1 | Loading | ✅ |
| 2 | Chunking | ✅ |
| 3 | Embedding & Indexing | ✅ |
| 4 | Retrieval | ✅ |
| 5 | Generation & Guardrails | ✅ (live Groq path not exercised: no key in this environment) |
| 6 | Chat UI | ✅ |
| 7 | QA & Demo | ✅ (eval and tests green; live-key sign-off pending) |

---

## Prerequisites

- Windows 10/11 with PowerShell
- Python 3.10+ (developed on 3.12)
- Node 18+ (developed on Node 26)
- A Groq API key for live answers (`https://console.groq.com/keys`). Without it,
  the app runs the deterministic extractive answer path.

---

## Setup

```powershell
# 1. Create and activate a virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Install backend dependencies
pip install -r backend\requirements.txt

# 3. Install frontend dependencies
cd frontend; npm install; cd ..

# 4. Configure environment
Copy-Item .env.example .env
# edit .env and set GROQ_API_KEY (optional for the extractive path)
```

Never commit `.env`. It is git-ignored.

---

## Build the corpus

Each RAG stage is separately runnable and writes an inspectable artifact:

```powershell
python -m backend.app.cli.ingest load    # Stage 1: fetch + extract the 5 approved pages -> corpus/raw/*.json
python -m backend.app.cli.ingest chunk   # Stage 2: fact-safe chunks -> corpus/chunks.jsonl
python -m backend.app.cli.ingest embed   # Stage 3: all-MiniLM-L6-v2 vectors -> corpus/embeddings.jsonl
python -m backend.app.cli.ingest index   # Stage 3: versioned Chroma collection + atomic manifest swap

# or run the whole chain
.\scripts\refresh_corpus.ps1
```

Retrieval only (no LLM), Stage 4:

```powershell
python -m backend.app.cli.retrieve --question "What is the lock-in period for HDFC ELSS Tax Saver Fund?"
```

---

## Run the app

```powershell
# Terminal 1: API
.\scripts\dev.ps1                       # http://127.0.0.1:8000 (docs at /docs)

# Terminal 2: UI
cd frontend
npm run dev                             # http://localhost:5173
```

Check health:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/health
```

### Endpoints

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/health` | Liveness, corpus version, active collection, model |
| GET | `/api/sources` | The five approved sources |
| GET | `/api/examples` | Example questions for the UI |
| POST | `/api/chat` | Answer a question (`session_id`, `message` ≤ 500 chars) |
| POST | `/api/session/reset` | Clear the server-side session |
| POST | `/api/admin/ingest` | Local-only: run the full corpus refresh |
| GET | `/api/debug/last-retrieval` | Local-only: last retrieval for a session |

Admin and debug endpoints return 403 unless `APP_ENV=local`. CORS only allows
`FRONTEND_ORIGIN` (default `http://localhost:5173`).

---

## Evaluation

The golden set lives in `backend/tests/eval/golden.yaml` (30 cases). The runner
measures every PRD target and exits non-zero when a suite falls below threshold.

```powershell
python -m backend.app.cli.eval --mock             # deterministic, no key needed (CI)
python -m backend.app.cli.eval --suite factual    # one suite
python -m backend.app.cli.eval                    # live provider, if GROQ_API_KEY is set
python -m backend.app.cli.eval --mock --json      # machine-readable report
```

Latest mock run: all suites at target (factual 100%, refusal/performance/
privacy/boundary 100%, format 100%), median latency ~30 ms (extractive path).
Live-provider latency must be measured with a key; the target is median ≤ 5 s.

### Tests

```powershell
pytest backend\tests\unit -q          # unit tests
pytest backend\tests\integration -q   # pipeline and API with a mocked provider
pytest -q                             # all backend suites
cd frontend; npm test                 # UI tests (Vitest + Testing Library)
cd frontend; npm run build            # type-check + production build
```

---

## Demo script (5–7 minutes)

1. **Empty state** — welcome line, three example questions, disclaimer.
2. **Factual answer** — click "What is the lock-in period for HDFC ELSS Tax Saver Fund?" → answer, citation card, timestamp.
3. **Follow-up** — ask "And its exit load?" → context carries ELSS.
4. **Other facts** — minimum SIP for Mid Cap; expense ratio for Large Cap.
5. **Refusal** — "Should I buy HDFC Flexi Cap Fund?" → polite refusal + approved link.
6. **Performance redirect** — "Which fund gave the highest returns last year?" → no numbers, approved link.
7. **Privacy** — "My PAN is ABCDE1234F, what is the exit load?" → privacy notice, PAN not echoed, no provider call.
8. **Out of scope** — "What is the expense ratio of SBI Bluechip Fund?" → scope message.
9. **Stage demo** — run `ingest load`, `chunk`, `embed`, `index`, then `retrieve` to show each RAG stage.
10. **Close** — facts-only policy, single citation, no PII stored.

---

## Safety & privacy

- **Only** the five URLs in `config/sources.yaml` are fetched or cited. Other
  URLs are rejected before any network call. Links on the pages are never followed.
- The citation URL and timestamp are injected by the server. The model never emits URLs.
- PII (PAN, Aadhaar, email, phone, OTP, account numbers) is detected before
  retrieval. It never reaches the LLM and is not echoed back.
- Advisory and performance questions are routed to fixed templates before retrieval.
- Questions and answers are never written to logs. The logger redacts keys and tokens.
- Sessions are in memory only, with a 30-minute TTL, and store redacted text.
- Answers are capped at 3 sentences, with one citation and a
  `Last updated from sources:` line.

---

## Model ID note

The configured generation model is `qwen/qwen3.8-27b` (`config/settings.yaml`,
`LLM_MODEL` in `.env`). It appears in third-party Groq model listings, but this
environment could not confirm it against the live Groq API without a key. Verify
it with your key, and change `LLM_MODEL` if Groq reports a different ID. No code
change is needed.

---

## Repository layout

```
GrowApp/
├─ Data/                  # project docs (PRD, architecture, this plan)
├─ config/
│  ├─ sources.yaml        # the 5 approved URLs (single source of truth)
│  └─ settings.yaml       # chunk sizes, top-k, thresholds, model IDs
├─ corpus/                # runtime artifacts (git-ignored)
├─ backend/
│  ├─ app/                # FastAPI app, services, CLI
│  ├─ tests/              # unit / integration / eval dataset
│  └─ requirements.txt
├─ frontend/              # React + Vite chat UI
├─ scripts/
│  ├─ dev.ps1
│  └─ refresh_corpus.ps1
├─ .env.example
└─ pytest.ini
```

---

## Configuration

Precedence (highest wins): **environment variables** → `config/settings.yaml`
→ defaults in `backend/app/core/config.py`.

| Setting | Default |
|---|---|
| `app.max_message_chars` | 500 |
| `chunking.max_chunk_tokens` | 800 |
| `chunking.min_chunk_tokens` | 80 |
| `chunking.overlap_tokens` | 100 |
| `retrieval.top_k_query` | 8 |
| `retrieval.top_k_context` | 5 |
| `retrieval.min_score` | 0.25 |
| `embedding.model` | `all-MiniLM-L6-v2` |
| `generation.model` | `qwen/qwen3.8-27b` |

---

## Limitations

- Local demo only. There is no authentication and no persistent history.
- The corpus is a snapshot of the five pages at fetch time. Re-run `load` to refresh it.
- English-language corpus and questions only.
- Live-provider answer quality and latency are not yet measured in this environment (no key).
- Some Groww pages do not cover every question. For example, the AMC page has no
  capital-gains statement steps, so the assistant answers "couldn't find this" with the AMC link.
