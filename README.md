# Kaivinai

Traditional craft knowledge is often undocumented, fragmented across workshops, or lost when practitioners stop working. Kaivinai (Tamil: கைவினை) is a full-stack web application designed to store, organise, and query that knowledge while keeping control with the artisans who hold it.

The core rule behind the system is simple: an artisan is the source of truth, AI only drafts or searches over approved records, and every answer has to cite stored evidence or abstain.

## Why I started building it

Most Q&A wrappers around language models pull facts from pretrained weights and present guesses as answers. That breaks down quickly for regional crafts like Sikalnayakanpet Kalamkari or Swamimalai bronze casting, where steps, mordant ratios, local Tamil terms, and safety warnings vary by workshop and are poorly covered online.

I wanted to see how far I could take the opposite approach as an engineering project: treat craft knowledge like governed master data instead of a pile of text chunks. That meant modelling consent deeds, version lineage, segregation of duties between reviewers and approvers, and explicit abstention paths before worrying about model tuning.

## What the application does

- **Authentication and roles:** Email/password auth (`scrypt` + HS256 JWT with Redis-backed token revocation) and Google OAuth. Public sign-up and new Google accounts always start as `LEARNER`.
- **Explicit consent deeds:** Artisans register consent records under `/v1/consent/deeds` before uploading anything. Audience scope, usage rights, AI processing permission, evaluation use, and informed confirmation are all explicit fields with no silent defaults. Revoking a deed writes an audit entry and blocks future uploads and retrieval immediately.
- **Media intake:** Direct uploads (`POST /v1/ingest/direct`) and presigned upload sessions (`init`/`verify`) check whole-file SHA-256 hashes, enforce a 50 MB limit on direct intake, and store master files separately from derivatives.
- **Review and approval:** Curators can inspect `CANDIDATE` claims and mark them `VERIFY`, flag them, or reject them, but only the owning `ARTISAN` can promote a claim to `ARTISAN_APPROVED`. Every transition records an immutable `review_events` row and a `governance_audit_log` entry.
- **Learner discovery and glossary:** Guests and learners can browse and search only `ARTISAN_APPROVED`, unrevoked claims on `/explore` and inspect Tamil/English craft terminology.
- **Grounded Q&A:** `POST /v1/qa/query` retrieves approved claims scoped strictly to the requested craft tradition, checks late evidence and consent rules, runs synthesis plus validation, and returns `ABSTAINED` (`NO_EVIDENCE` or related category) when supporting evidence is missing. Response headers (`X-AI-Generation-Provider`, `X-AI-Embedding-Provider`, `X-AI-Validation-Provider`, `X-AI-Generation-Model`) report which adapter actually ran.
- **Craft lessons and PDF manuals (WIP / experimental):** Early scaffolding exists under `/v1/lessons/*` and `/lessons` for lesson creation, PDF chunking into `pgvector`, and page-cited Q&A, plus the `f2c4b8a1d0e9` migration. It is not yet complete or part of the verified core MVP flow.

## How the system works

```text
Registration / Login
  -> Artisan creates explicit Consent Deed (/studio, /v1/consent/deeds)
  -> Media submission with SHA-256 + consent check (/v1/ingest/direct)
  -> Candidate claim linked to media segment & transcript (status: CANDIDATE)
  -> Curator triage (VERIFY allowed; APPROVE returns 403)
  -> Artisan approval (status: ARTISAN_APPROVED, version marked current)
  -> Embedding sync into pgvector (1024 dims)
  -> Learner discovery (/explore, /v1/claims, /v1/claims/search)
  -> Grounded Q&A (/qa, /v1/qa/query) with citations or explicit abstention
```

Unapproved candidate claims never appear on `/v1/claims`, `/v1/claims/search`, or `/v1/qa/query`. Hybrid retrieval combines PostgreSQL full-text search and `pgvector` cosine similarity using Reciprocal Rank Fusion (RRF), then filters candidates by `tradition_id`, approval status, canonical version, evidence anchor presence, and live consent status.

## Architecture

```mermaid
flowchart LR
    Web["Next.js 14 Frontend (untrusted client)"]
    API["FastAPI Modular Monolith (/v1/*, /health/*)"]
    DB["PostgreSQL 16 + pgvector (25 tables)"]
    Redis["Redis 7 (revocation, idempotency, broker)"]
    Store["Object Storage (MinIO local / Supabase prod)"]
    Worker["Celery Workers (transcode, extract, embed, eval)"]
    AI["Capability Adapters (mock default + Gemini)"]

    Web -->|"HTTPS + Bearer JWT"| API
    API -->|"SQLAlchemy asyncpg"| DB
    API -->|"JTI revocation & locks"| Redis
    API -->|"Presigned URLs & uploads"| Store
    API -->|"Task dispatch"| Redis
    Redis --> Worker
    Worker --> DB
    Worker --> Store
    API --> AI
    Worker --> AI
```

The Next.js client holds no database or storage credentials and talks only to FastAPI through a typed client (`frontend/src/lib/api.ts`). Inside `backend/app/`, pure Pydantic domain models (`domain/`) stay decoupled from SQLAlchemy ORM classes (`db/models/`), and AI providers sit behind abstract protocols (`adapters/interfaces.py`) so mock and live adapters can be swapped through environment variables.

## Technology stack

| Layer | Tools |
| --- | --- |
| Backend | Python 3.11+, FastAPI, Pydantic v2, Uvicorn |
| Database | PostgreSQL 16, `pgvector`, SQLAlchemy 2 (asyncpg), Alembic |
| Queue & cache | Redis 7, Celery 5 |
| Object storage | MinIO (local S3-compatible), S3 adapter, Supabase Storage REST adapter |
| Frontend | Next.js 14 (App Router), React 18, TypeScript 5 |
| AI adapters | `google-genai` SDK (generation and embeddings), deterministic rule validator, mock adapters |
| Checks | `pytest`, `ruff`, `mypy`, Node `tsx --test`, ESLint, `tsc`, GitHub Actions |

## Data model and governance

Alembic has two linear migrations: baseline `e72f51cfd2db` (22 core tables) and `f2c4b8a1d0e9` (3 lesson/PDF RAG tables: `lessons`, `lesson_manuals`, `lesson_manual_chunks`), totalling 25 application tables.

A few schema choices worth calling out:

- All primary keys are application-generated UUIDv7 values.
- `claim_evidence_anchors` uses composite foreign keys locking segment, transcript, and keyframe references to the same `master_media_assets` row, with `ON DELETE RESTRICT` so evidence cannot be silently orphaned.
- Partial unique indexes on `claim_versions` allow at most one `is_latest_version` and one `is_current_approved_version` per claim lineage.
- Embedding tables are split by vector width (`claim_embeddings_1024`, `claim_embeddings_1536`) with composite foreign keys to `embedding_models(id, dimension)` to prevent mixed-dimension queries.
- `consent_deeds` supports scoping by artisan, media asset, or claim. A revoked media- or claim-level deed overrides an active artisan-level deed so lookups fail closed.
- The vernacular glossary is not yet in PostgreSQL; it currently persists to a local JSON file (`backend/app/data/glossary/craft_glossary.json`, auto-seeded on startup and gitignored).

## Local setup

1. Copy `.env.example` to `.env`. The defaults use local Docker services and mock AI providers, so no paid API keys are needed.

```bash
cp .env.example .env
docker compose -f deploy/local/docker-compose.yml up -d
```

2. Create a database (or use `kaivinai_dev` started by Compose), enable extensions, and run migrations:

```bash
alembic upgrade head
```

3. Optional: load clearly labelled synthetic sample records (`[SAMPLE] CANDIDATE` claims derived strictly from the repository's own tradition and glossary descriptions, with no fabricated artisan identities or approvals):

```bash
python scripts/seed_demo_data.py --dry-run
python scripts/seed_demo_data.py
```

4. Start the FastAPI backend:

```bash
cd backend
pip install -e ".[dev]"
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

5. Start the Next.js frontend in a second terminal:

```bash
cd frontend
npm install
npm run dev
```

Verify connectivity at `http://localhost:8000/health/ready` and open `http://localhost:3000`. A step-by-step walkthrough is in [`docs/DEMO_SCRIPT.md`](docs/DEMO_SCRIPT.md).

To test real Gemini generation and embeddings instead of mocks, set `GENERATION_PROVIDER=gemini`, `EMBEDDING_PROVIDER=gemini`, and `GEMINI_API_KEY` in your local `.env`.

## Running tests

From the repository root:

```bash
pytest backend/tests/unit backend/tests/contracts backend/tests/compliance backend/tests/e2e
ruff check backend evaluation
mypy --config-file backend/pyproject.toml backend evaluation
```

`backend/tests/integration` requires running PostgreSQL, Redis, and MinIO instances and skips cleanly when offline. From `frontend/`:

```bash
npm run lint
npm run type-check
npm test
npm run build
```

Note that `backend/tests/e2e` mocks service layers through FastAPI `dependency_overrides` for fast CI execution. Live Postgres + Redis end-to-end checks were run separately against a clean migrated database (`kaivinai_clean_verify`).

## Current limitations

- **Mocked AI components:** Speech-to-text (`stt/mock.py`), claim extraction (`extraction/mock.py`), reranking (`reranker/mock.py`), translation (`translation/mock.py`), and transliteration (`transliteration/mock.py`) have only mock implementations. Gemini generation and embedding adapters default to `mock` and have not been re-run live in this environment because no `GEMINI_API_KEY` is configured locally.
- **Heuristic grounding validator:** `DeterministicGroundingValidatorAdapter` uses token overlap, contradiction lists, and citation checks rather than a semantic NLI model. It is fast and deterministic, but it can reject valid paraphrases or miss subtle mismatches.
- **Glossary persistence:** The vernacular glossary writes to a local JSON file rather than PostgreSQL, which limits multi-worker and ephemeral container deployments (`backend/Dockerfile` runs Uvicorn with `--workers 1`).
- **Media worker packaging:** `backend/Dockerfile` does not install `ffmpeg`/`ffprobe`, which `transcode_tasks.py` expects. `dispatch_ingestion()` also swallows Celery dispatch errors in `IngestionService`.
- **Supabase storage client:** `generate_presigned_put_url` and `generate_presigned_get_url` in `SupabaseStorageAdapter` use synchronous `httpx.Client` inside the `StorageAdapter` sync interface.
- **Client token storage:** The frontend currently keeps JWT access and refresh tokens in `localStorage` rather than `HttpOnly` cookies.
- **Small evaluation fixtures:** `evaluation/benchmarks/fixtures/` contains 11 JSONL rows (6 Kalamkari, 5 Thanjavur).
- **Incomplete Lesson/PDF RAG feature:** The `/v1/lessons/*` and `/lessons` routes are work in progress. There are no API contract tests for them yet, unconfigured storage returns HTTP 503 (`STORAGE_NOT_CONFIGURED`) instead of a local download endpoint, and live PDF upload/tutoring has not been verified end to end against object storage in this environment.
- **API rough edges:** `GET /v1/claims` accepts `craft_category` without filtering on it; there is no `GET /v1/traditions` endpoint yet; `POST /v1/media/evidence/resolve` requires login even for `PUBLIC` clips; claim/lesson list handlers have N+1 queries; screenshots are not yet committed in the README.

## What's next

- Verify live Gemini generation and embeddings with an active API key and confirm the exact model name (`gemini-3.8-flash` vs. currently enabled models on the target account).
- Move the vernacular glossary store from JSON into PostgreSQL via a proper Alembic migration.
- Replace `localStorage` token storage with `HttpOnly; SameSite` cookies.
- Convert Supabase presigned URL calls to async and add retry backoff on Gemini rate limits.
- Expose a `GET /v1/traditions` endpoint and make `POST /v1/media/evidence/resolve` allow anonymous access strictly for `PUBLIC` unrevoked deeds.
- Add contract tests for `/v1/lessons/*` and capture desktop screenshots for the README.
- Add real STT and extraction adapters behind the existing Phase 9 interfaces once real, consented workshop recordings are available.
