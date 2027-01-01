# Kaivinai — MVP Status, Test Coverage Audit & Local Runbook

> **Document Scope & Honesty Notice**
> - Reflects repository state inspected locally on top of commit `35ff555` (`feat(storage): implement Supabase Storage adapter and enforce 50MB upload limit`) plus working-tree changes prepared for release.
> - **Status taxonomy used throughout:**
>   - **Fully Implemented** — Committed code present and wired into the application.
>   - **Partially Implemented** — Core path exists, but important production pieces, real adapters, or route guards are incomplete.
>   - **Mocked** — Only deterministic/mock adapter exists in `backend/app/adapters/` (or defaults to mock).
>   - **Uncommitted / WIP** — Exists only as modified/untracked files in the working tree (not yet committed to Git).
>   - **Planned** — Architectural intent documented in `docs/` with no production adapter/implementation yet.
> - **Test Execution Status:** Read-only file & AST inventory was performed directly on disk. **No pytest or frontend test runs were executed by this documentation audit**, so all pass/fail results are marked **Pending coordinator final run** (except historical runs explicitly cited from existing docs with their dates and caveats).

---

## 1. Reproducible End-to-End Local MVP Demo Scenarios

### 1.1 Prerequisites & Service Matrix

Start backing services first:

```powershell
# From repository root
Copy-Item .env.example .env
# Edit .env locally (never commit .env). Minimum for offline/mock demo:
#   GENERATION_PROVIDER=mock
#   EMBEDDING_PROVIDER=mock
#   VALIDATION_PROVIDER=deterministic
#   STORAGE_BACKEND=s3

docker compose -f deploy/local/docker-compose.yml up -d
alembic upgrade head
```

Run backend & frontend in separate terminals:

```powershell
# Terminal 1 — FastAPI backend (port 8000)
cd backend
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

# Terminal 2 — Next.js frontend (port 3000)
cd frontend
npm install
npm run dev
```

Verify backing services are connected:

```bash
curl -s http://localhost:8000/health/live
# Expected: {"status":"alive"}

curl -s http://localhost:8000/health/ready
# Expected (200): {"status":"ready","database":"connected","redis":"connected"}
```

| Scenario Step | PostgreSQL + pgvector | Redis | MinIO or Supabase Storage | Gemini API Key (`GEMINI_API_KEY`) | Celery Worker |
| :--- | :---: | :---: | :---: | :---: | :---: |
| Health probes (`/health/*`) | Required (`/ready`) | Required (`/ready`) | No | No | No |
| Register / Login / Logout / Me | Required | Required (token revocation & session state) | No | No | No |
| Artisan media upload (`/v1/ingest/*`) | Required | Required (idempotency cache) | Required (`503 STORAGE_NOT_CONFIGURED` otherwise) | No | Optional (needed only for async transcode/extract dispatch) |
| Review queue & Artisan approval (`/v1/review/*`) | Required | Required (idempotency cache) | No | No | No |
| Learner discovery (`/v1/claims`, `/explore`) | Required | Optional | No | Only if `EMBEDDING_PROVIDER=gemini` | No |
| Grounded Claim Q&A (`/v1/qa/query`, `/qa`) | Required | Optional | No | Only if `GENERATION_PROVIDER=gemini` or `EMBEDDING_PROVIDER=gemini` | No |
| Lesson creation, PDF manual ingestion & Lesson Q&A (`/v1/lessons/*`) | Required (needs uncommitted migration `f2c4b8a1d0e9`) | Optional | Required (PDF bytes) | Only if `GENERATION_PROVIDER=gemini` / `EMBEDDING_PROVIDER=gemini` | No (runs inline in request) |
| Revoked consent negative test | Required | Required | Optional | No | No |

---

### 1.2 Scenario A — Register & Login (Artisan / Learner)

> **Security Note:** Public self-registration (`POST /v1/auth/register`) **unconditionally assigns `role = "LEARNER"`**, ignoring any client-supplied role (`backend/app/api/v1/auth.py`). To exercise `ARTISAN` or `CURATOR` steps locally, promote a test account and attach an `artisan_profiles` row and active `consent_deeds` row directly in your **local** dev PostgreSQL database (never in production).

```bash
# 1. Register a learner account
curl -s -X POST http://localhost:8000/v1/auth/register \
  -H "Content-Type: application/json" \
  -d '{
    "email": "learner.demo@example.com",
    "username": "learner_demo",
    "password": "StrongDemoPassword123!"
  }'

# 2. Login and capture access token (Bash / jq example)
LEARNER_TOKEN=$(curl -s -X POST http://localhost:8000/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{
    "username_or_email": "learner.demo@example.com",
    "password": "StrongDemoPassword123!"
  }' | jq -r '.access_token')

# 3. Verify identity
curl -s http://localhost:8000/v1/auth/me \
  -H "Authorization: Bearer $LEARNER_TOKEN"
```

UI equivalent: navigate to `http://localhost:3000`, open Sign In / Google OAuth (requires `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, and `GOOGLE_REDIRECT_URI=http://localhost:3000/auth/callback`).

*After seeding/promoting a local `ARTISAN` user with an `artisan_profiles` record and active `consent_deeds` record, log in to obtain `$ARTISAN_TOKEN` and note `$ARTISAN_ID` and `$TRADITION_ID`.*

---

### 1.3 Scenario B — Artisan Media Submission & Verification

Requires **PostgreSQL + Redis + MinIO (or Supabase Storage)**.

```bash
# Compute payload checksum & size (example using a small synthetic local file)
FILE_PATH="sample_demo.mp4"
SHA256=$(sha256sum "$FILE_PATH" | awk '{print $1}')
SIZE=$(wc -c < "$FILE_PATH")

# 1. Initiate upload session (returns presigned PUT URL and opaque upload_id)
INIT_JSON=$(curl -s -X POST http://localhost:8000/v1/ingest/init \
  -H "Authorization: Bearer $ARTISAN_TOKEN" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: demo-init-001" \
  -d "{
    \"filename\": \"sample_demo.mp4\",
    \"mime_type\": \"video/mp4\",
    \"file_size_bytes\": $SIZE,
    \"sha256_checksum\": \"$SHA256\",
    \"artisan_id\": \"$ARTISAN_ID\",
    \"tradition_id\": \"$TRADITION_ID\"
  }")
echo "$INIT_JSON"

UPLOAD_ID=$(echo "$INIT_JSON" | jq -r '.upload_id')
PRESIGNED_URL=$(echo "$INIT_JSON" | jq -r '.presigned_url')

# 2. Upload bytes directly to staging using the presigned URL
curl -s -X PUT "$PRESIGNED_URL" \
  -H "Content-Type: video/mp4" \
  --upload-file "$FILE_PATH"

# 3. Verify SHA-256 checksum & promote staging -> immutable master-vault/
curl -s -X POST http://localhost:8000/v1/ingest/verify \
  -H "Authorization: Bearer $ARTISAN_TOKEN" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: demo-verify-001" \
  -d "{
    \"upload_id\": \"$UPLOAD_ID\",
    \"sha256_checksum\": \"$SHA256\",
    \"artisan_id\": \"$ARTISAN_ID\",
    \"tradition_id\": \"$TRADITION_ID\"
  }"
```

Alternative single-step multipart upload (for small local files up to 50 MB): `POST /v1/ingest/direct`.
UI equivalent: `http://localhost:3000/studio` (`MediaUploader`).

> **Note on Extraction:** `POST /v1/ingest/dispatch` enqueues Celery tasks (requires a running Celery worker and Redis). Note that `SpeechToTextProvider` and `ExtractionProvider` currently have **mock-only adapters**, and `backend/Dockerfile` does not install `ffmpeg`/`ffprobe` (needed by `transcode_tasks.py`).

---

### 1.4 Scenario C — Candidate Listing, Curator Triage & Artisan Approval

Requires **PostgreSQL + Redis**.

```bash
# 1. List candidate claims pending review
curl -s "http://localhost:8000/v1/review/candidates?limit=20&offset=0" \
  -H "Authorization: Bearer $ARTISAN_TOKEN"

# 2. Optional curator triage (does NOT promote to canonical knowledge)
curl -s -X POST "http://localhost:8000/v1/review/claims/$CLAIM_ID" \
  -H "Authorization: Bearer $CURATOR_TOKEN" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: demo-curator-verify-001" \
  -d '{
    "action": "VERIFY",
    "commentary": "Metadata and media anchor checked."
  }'

# 3. Owning artisan approval (promotes claim to ARTISAN_APPROVED, canonical version)
curl -s -X POST "http://localhost:8000/v1/review/claims/$CLAIM_ID" \
  -H "Authorization: Bearer $ARTISAN_TOKEN" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: demo-artisan-approve-001" \
  -d '{
    "action": "APPROVE",
    "commentary": "Confirmed accurate craft technique."
  }'

# 4. Inspect version lineage & immutable review audit events
curl -s "http://localhost:8000/v1/review/claims/$CLAIM_ID" \
  -H "Authorization: Bearer $ARTISAN_TOKEN"
curl -s "http://localhost:8000/v1/review/claims/$CLAIM_ID/history" \
  -H "Authorization: Bearer $ARTISAN_TOKEN"
```

UI equivalent: `http://localhost:3000/studio` (`CandidateReviewQueue`).

*Alternative actions:* `CORRECT` (supply `corrected_assertion` to mint a new canonical version) or `REJECT` (demotes/rejects while preserving negative-sample audit history).

---

### 1.5 Scenario D — Learner Discovery

Requires **PostgreSQL + pgvector** (`EMBEDDING_PROVIDER=gemini` + `GEMINI_API_KEY` for real neural vectors; mock vectors work offline).

```bash
# 1. Browse canonical approved claims (public endpoint)
curl -s "http://localhost:8000/v1/claims?limit=20&offset=0"

# 2. Hybrid lexical + vector search (alias: /v1/claims/retrieve)
curl -s -X POST http://localhost:8000/v1/claims/search \
  -H "Content-Type: application/json" \
  -d '{
    "query_text": "myrobalan mordant preparation",
    "query_language": "eng",
    "max_candidates": 5
  }'

# 3. Claim detail & relationships
curl -s "http://localhost:8000/v1/claims/$CLAIM_ID"
curl -s "http://localhost:8000/v1/claims/$CLAIM_ID/relationships"
```

UI equivalent: `http://localhost:3000/explore` (and `http://localhost:3000/player` for evidence playback via opaque `evidence_ref` tokens).

---

### 1.6 Scenario E — Evidence-Grounded Q&A & First-Class Abstention

Requires **PostgreSQL + pgvector**. Set `GENERATION_PROVIDER=gemini`, `EMBEDDING_PROVIDER=gemini`, and `GEMINI_API_KEY` for live Gemini synthesis; otherwise mock providers run deterministically offline. `VALIDATION_PROVIDER=deterministic` is enabled by default.

```bash
# 1. Grounded query against approved claims
curl -s -X POST http://localhost:8000/v1/qa/query \
  -H "Authorization: Bearer $LEARNER_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "raw_query": "How is myrobalan mordant prepared in Sikalnayakanpet Kalamkari?",
    "target_language": "eng"
  }'

# 2. Abstention test (out-of-scope / unapproved-only topic)
curl -s -X POST http://localhost:8000/v1/qa/query \
  -H "Authorization: Bearer $LEARNER_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "raw_query": "What is the industrial chemical formula for synthetic neon polyester dye?",
    "target_language": "eng"
  }'
# Expected: HTTP 200 with "answer_status": "ABSTAINED", empty/null answer_text,
#           and non-null "abstention_detail" (e.g., INSUFFICIENT_EVIDENCE).
```

UI equivalent: `http://localhost:3000/qa` (`GroundedAnswerView`).

---

### 1.7 Scenario F — Revoked Consent Negative Test

Requires **PostgreSQL + Redis** (and storage configured for ingestion verify).

1. Revoke the artisan's active `consent_deeds` row in the **local** dev database (set `revoked_at` / inactive status per `consent_deeds` schema).
2. Attempt `POST /v1/ingest/init` or `POST /v1/ingest/verify` with `$ARTISAN_TOKEN` — expected to fail closed with HTTP `403` (authorization/consent denied).
3. Attempt `POST /v1/qa/query` targeting claims owned by that artisan — claims governed by revoked consent must be excluded from the retrieval/evidence bundle, producing `ABSTAINED` when no other consenting approved evidence matches.
4. Attempt `POST /v1/media/evidence/resolve` with a previously issued `evidence_ref` tied to revoked media — expected to fail closed (HTTP `403`).

---

### 1.8 Scenario G — Lesson & PDF Manual RAG Flow *(Uncommitted / WIP Feature)*

Requires **uncommitted migration `f2c4b8a1d0e9_lesson_manual_rag_schema.py`**, **PostgreSQL + pgvector**, **object storage**, and optionally **`GEMINI_API_KEY`**.

```bash
# 1. Create draft lesson (ARTISAN/ADMIN)
curl -s -X POST http://localhost:8000/v1/lessons \
  -H "Authorization: Bearer $ARTISAN_TOKEN" \
  -H "Content-Type: application/json" \
  -d "{
    \"title\": \"Natural Dye Basics\",
    \"description\": \"Introductory lesson\",
    \"tradition_id\": \"$TRADITION_ID\",
    \"difficulty_level\": \"BEGINNER\",
    \"video_external_url\": \"https://www.youtube.com/watch?v=dQw4w9WgXcQ\"
  }"

# 2. Ingest PDF manual (using an uploaded PDF media_asset_id)
curl -s -X POST "http://localhost:8000/v1/lessons/$LESSON_ID/manuals" \
  -H "Authorization: Bearer $ARTISAN_TOKEN" \
  -H "Content-Type: application/json" \
  -d "{\"media_asset_id\": \"$PDF_MEDIA_ASSET_ID\"}"

# 3. Publish lesson (ARTISAN/ADMIN)
curl -s -X POST "http://localhost:8000/v1/lessons/$LESSON_ID/publish" \
  -H "Authorization: Bearer $ARTISAN_TOKEN"

# 4. Fetch active manual presigned viewing URL
#    NOTE: Endpoint is /manuals/active/document (NOT /manuals/active/download)
curl -s "http://localhost:8000/v1/lessons/$LESSON_ID/manuals/active/document"

# 5. Ask lesson-scoped Q&A (LEARNER/ARTISAN/ADMIN)
curl -s -X POST "http://localhost:8000/v1/lessons/$LESSON_ID/qa" \
  -H "Authorization: Bearer $LEARNER_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"question": "What mordant ratio is listed in the manual?", "top_k": 5}'
```

UI equivalent: `http://localhost:3000/studio` (`ArtisanLessonManager`), `http://localhost:3000/lessons`, `http://localhost:3000/lessons/[id]`.

---

## 2. Implemented vs. Mocked vs. Uncommitted/WIP vs. Planned Matrix

### 2.1 Backend Subsystems

| Subsystem | Files / Routes | Status | Notes |
| :--- | :--- | :--- | :--- |
| App Shell & Health Probes | `app/main.py`, `app/api/health.py` (`/health/live`, `/health/ready`) | **Fully Implemented** | Correlation ID, CORS, non-leaking exception handlers, DB & Redis readiness checks. |
| Auth & Session Management | `app/api/v1/auth.py`, `app/services/auth_service.py` | **Fully Implemented** *(with WIP edits)* | Register (forced `LEARNER`), login, refresh rotation, logout with Redis revocation (`allow_in_memory_fallback=False`), `/me`, Google OAuth (`/google/url`, `/google`). |
| Authorization & Policy Engine | `app/services/policy_service.py` | **Fully Implemented** | Contextual RBAC, artisan epistemic sovereignty, consent deed checks. |
| Media Ingestion & Vault Promotion | `app/api/v1/ingest.py`, `app/services/ingestion_service.py` | **Fully Implemented** *(with WIP edits)* | `/v1/ingest/init`, `/verify`, `/direct`, `/assets/{asset_id}`, `/dispatch`, `/v1/media/evidence/resolve`. 50 MB limit, SHA-256 check, staging→`master-vault/` promotion, 24h Redis idempotency. |
| Object Storage — S3 / MinIO | `app/adapters/storage/s3.py` | **Fully Implemented** | Local MinIO & S3-compatible storage; vault immutability enforced. |
| Object Storage — Supabase | `app/adapters/storage/supabase.py` | **Partially Implemented** *(WIP edits active)* | Direct Storage v1 REST client committed in `35ff555`. `generate_presigned_put_url` and `generate_presigned_get_url` used synchronous `httpx.Client` (blocking event loop risk); file is currently modified in working tree by remediation work. |
| Async Workers (Celery) | `app/workers/*.py` (`transcode_tasks`, `extraction_tasks`, `embedding_tasks`, `eval_tasks`) | **Partially Implemented** | Worker topology exists; `extraction_tasks` relies on mock STT/extraction adapters; `backend/Dockerfile` is missing `ffmpeg`/`ffprobe` required by `transcode_tasks.py`. |
| Epistemic Review & Promotion | `app/api/v1/review.py`, `app/services/review_service.py` | **Fully Implemented** | `/v1/review/candidates`, `/claims/{id}`, `/claims/{id}/history`. Curator `VERIFY` ≠ canonical; Artisan `APPROVE`/`CORRECT` promotes canonical version + audit log. |
| Claims Discovery & Hybrid Retrieval | `app/api/v1/claims.py`, `app/services/retrieval_service.py` | **Fully Implemented** *(with WIP embedding edits)* | `/v1/claims`, `/v1/claims/{id}`, `/history`, `/relationships`, `/search` (`/retrieve`). RRF fusion of lexical FTS + pgvector cosine distance. |
| Late Evidence Assembly | `app/services/evidence_service.py` | **Fully Implemented** | Re-validates consent/status before generation; emits opaque `evidence_ref` tokens only. |
| Grounded Q&A Firewall | `app/api/v1/qa.py`, `app/services/grounded_qa_service.py` | **Fully Implemented** *(with WIP edits)* | `POST /v1/qa/query`, proposition-level validation, retry bounds, first-class `ABSTAINED` responses. |
| Vernacular Glossary & Multilingual | `app/api/v1/terms.py`, `app/services/terms_service.py` | **Partially Implemented** | `/v1/terms`, `/validate`, `/tanglish`. Glossary is backed by a **local JSON file** (`backend/app/data/glossary/craft_glossary.json`, untracked) rather than PostgreSQL; translation/transliteration adapters are mock-only. |
| Job Progress API | `app/api/v1/jobs.py` | **Fully Implemented** | `GET /v1/jobs/{job_id}`. |
| Lessons & PDF Manual RAG | `app/api/v1/lessons.py`, `app/services/pdf_service.py`, `app/repositories/lesson_repo.py`, `app/domain/lessons.py`, `app/db/models/lesson.py` | **Uncommitted / WIP** | All 11 endpoints under `/v1/lessons/*` are untracked/WIP. Contains N+1 `get_active_manual` query in `list_my_lessons` and `list_lessons`, and exposes `/manuals/active/document` (no `/manuals/active/download` endpoint). |
| Evaluation Harness | `evaluation/` | **Fully Implemented** *(offline/local)* | Benchmark loaders, synthetic fixtures (Kalamkari & Thanjavur), runners, metrics, comparison script. |

### 2.2 All 8 AI Capability Adapters (`backend/app/adapters/interfaces.py`)

| # | Provider Protocol | Available Implementations | Default (`config.py` / `.env.example`) | Status |
| :---: | :--- | :--- | :--- | :--- |
| 1 | `SpeechToTextProvider` | `stt/mock.py` | Mock only | **Mocked** (real STT **Planned**) |
| 2 | `ExtractionProvider` | `extraction/mock.py` | Mock only | **Mocked** (real extraction **Planned**) |
| 3 | `EmbeddingProvider` | `embeddings/mock.py`, `embeddings/gemini.py` *(untracked)* | `EMBEDDING_PROVIDER=mock` (`gemini-embedding-001`, 1024 dims) | **Uncommitted / WIP** (real Gemini adapter written; missing timeout/retry backoff per `docs/phase-4-verification-report.md`) |
| 4 | `RerankerProvider` | `reranker/mock.py` | Mock only | **Mocked** (real reranker **Planned**) |
| 5 | `GroundedGenerationProvider` | `generation/mock.py`, `generation/gemini.py` *(untracked)* | `GENERATION_PROVIDER=mock` (`gemini-3.8-flash`) | **Uncommitted / WIP** (real Gemini adapter written with timeout & typed error handling; model name differs from `gemini-3.5-flash-lite` cited in `docs/phase-4-verification-report.md`) |
| 6 | `GroundingValidatorProvider` | `validation/mock.py`, `validation/deterministic.py` *(untracked)* | `VALIDATION_PROVIDER=deterministic` | **Uncommitted / WIP** (heuristic token/n-gram/regex firewall, **not** semantic NLI) |
| 7 | `TranslationProvider` | `translation/mock.py` | Mock only | **Mocked** (real translation **Planned**) |
| 8 | `TransliterationProvider` | `transliteration/mock.py` | Mock only | **Mocked** (real transliteration **Planned**) |

### 2.3 Database Migrations & Schema

| Migration File | Revision / Revises | Tables Created | Status |
| :--- | :--- | :--- | :--- |
| `backend/alembic/versions/e72f51cfd2db_phase_3_schema_baseline.py` | `e72f51cfd2db` (root) | **22 tables**: `craft_traditions`, `embedding_models`, `users`, `artisan_profiles`, `governance_audit_log`, `materials`, `tools`, `claim_lineages`, `master_media_assets`, `material_usages`, `tool_usages`, `knowledge_claims`, `media_segments`, `claim_embeddings_1024`, `claim_embeddings_1536`, `claim_relationships`, `claim_versions`, `consent_deeds`, `keyframes`, `review_events`, `transcripts`, `claim_evidence_anchors` | **Fully Implemented** (canonical committed baseline) |
| `backend/alembic/versions/f2c4b8a1d0e9_lesson_manual_rag_schema.py` | `f2c4b8a1d0e9` → `e72f51cfd2db` | **3 tables**: `lessons`, `lesson_manuals`, `lesson_manual_chunks` (with HNSW cosine index & RLS SQL) | **Uncommitted / WIP** (breaks original `len(migration_files) == 1` compliance invariant) |
| `deploy/supabase/0002_remediate_rls.sql` & `0002_rollback_rls.sql` | Standalone SQL (not Alembic) | Enables/disables RLS & revokes/grants `anon`/`authenticated` | **Uncommitted / WIP** |

### 2.4 Frontend Routes (`frontend/src/app/`)

| Route | Purpose | Status |
| :--- | :--- | :--- |
| `/` | Landing / role-aware entry page | **Fully Implemented** *(modified in WIP)* |
| `/auth/callback` | Google OAuth callback handler | **Fully Implemented** |
| `/explore` | Learner canonical claim discovery & search | **Fully Implemented** *(modified in WIP)* |
| `/player` | Evidence-anchored media playback | **Fully Implemented** |
| `/qa` | Evidence-grounded Q&A & abstention view | **Fully Implemented** |
| `/artisan` | Artisan portal entry | **Fully Implemented** *(modified in WIP)* |
| `/studio` | Artisan upload (`MediaUploader`), review (`CandidateReviewQueue`), & `ArtisanLessonManager` | **Partially Implemented** (`ArtisanLessonManager` is **Uncommitted / WIP**) |
| `/lessons` | Published craft lessons catalog | **Uncommitted / WIP** |
| `/lessons/[id]` | Lesson viewer (video, PDF manual viewer, lesson-scoped AI tutor) | **Uncommitted / WIP** |

### 2.5 Security Controls

| Control | Status | Details |
| :--- | :--- | :--- |
| Public self-registration forced to `LEARNER` | **Fully Implemented** | `backend/app/api/v1/auth.py` ignores client-supplied role. |
| Server-side JWT revocation on logout (Redis) | **Fully Implemented** | `allow_in_memory_fallback=False` in `backend/app/api/deps.py`. |
| Production fail-fast config validation | **Fully Implemented** | `app/core/config.py` rejects `DEBUG=true`, weak `SECRET_KEY`, `minioadmin`, and `postgres:postgres` in `staging`/`production`. |
| Opaque `evidence_ref` tokens (no raw vault keys) | **Fully Implemented** | Raw `master-vault/` and S3 paths excluded from client responses. |
| 50 MB upload cap & SHA-256 vault promotion | **Fully Implemented** | Committed in `35ff555`. |
| Supabase RLS & PostgREST revocation scripts | **Uncommitted / WIP** | `deploy/supabase/0002_remediate_rls.sql`; not yet applied via Alembic. |
| Frontend token storage (`localStorage`) | **Partially Implemented** *(WIP edits active)* | `frontend/src/lib/auth.ts` stores `kaivinai_access_token` / `kaivinai_refresh_token` / `kaivinai_user_profile` in `localStorage` (XSS exposure compared to `HttpOnly` cookies). |
| Security MVP fix test suite | **Uncommitted / WIP** | `backend/tests/unit/test_security_mvp_fixes.py` appeared in working tree during audit (active agent work). |

---

## 3. Test Coverage Audit & Gaps

### 3.1 Verified On-Disk Inventory (Read-Only AST / Regex Count)

> **Execution status:** **Pending coordinator final run.** Counts below are exact file & non-fixture `test_*` counts read directly from disk during this audit.

| Suite | Files | Test Functions / Blocks | Notes |
| :--- | :---: | :---: | :--- |
| `backend/tests/unit/` | 45 | 630 | Excludes 2 fixtures named `test_*` (`test_app_shell.py:test_app`, `test_client`). Includes untracked `test_security_mvp_fixes.py`, `test_security_remediation_sql.py`, lesson tests, and Gemini/validator unit tests. |
| `backend/tests/contracts/` | 6 | 58 | Excludes 2 fixtures named `test_*` (`test_ingest_api.py:test_client`, `test_review_api.py:test_client`). Covers `claims`, `evidence_and_jobs`, `ingest`, `qa`, `review`, `terms`. **No `test_lessons_api.py`.** |
| `backend/tests/compliance/` | 25 | 194 | Stages 08–29 + CI, local compose, repository boundaries. **15 files have uncommitted relaxed migration assertions (see Section 3.3).** |
| `backend/tests/integration/` | 17 | 70 | Require live PostgreSQL (+ pgvector) / Redis / MinIO; skip cleanly when backing services are offline. |
| `backend/tests/e2e/` | 2 | 9 | `test_golden_path.py` (1) & `test_vertical_slice.py` (8) — **ALL core services mocked via `dependency_overrides`** (see Section 3.2). |
| **Backend Total** | **95** | **961** | **Execution: Pending coordinator final run** |
| `frontend/tests/` | 4 | 89 | `api-client.test.ts` (11), `artisan-portal.test.ts` (19), `lesson-experience.test.ts` (22), `stage27-experiences.test.ts` (37). **Execution: Pending coordinator final run** |

*(Historical reference only — NOT re-run in this audit: `docs/phase-4-verification-report.md` recorded 130 passed unit tests across 9 modules plus a synthetic savepoint-isolated live E2E run on 2026-10-21; `docs/security-audit.md` recorded 192 passed / 2 skipped compliance, 58 passed contracts, and 59 passed frontend tests prior to the newest WIP files.)*

### 3.2 MVP Workflow Stage Coverage Mapping

| Target MVP Stage | Unit Tests | Contract Tests | Integration Tests (Live DB/Services) | E2E Tests | Key Coverage Gap |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **1. Artisan submission** (auth + upload/consent + ingestion) | `test_auth_service.py`, `test_ingestion_service.py`, `test_storage_adapter.py`, `test_supabase_storage.py`, `test_transcode_tasks.py`, `test_extraction_tasks.py` | `test_ingest_api.py` (13), `test_evidence_and_jobs_api.py` (11) | `test_auth_api_live.py` (1), `test_ingest_live.py` (2), `test_storage_adapter_live.py` (5), `test_celery_live.py` (3), `test_transcode_live.py` (9), `test_extraction_live.py` (3) | `test_golden_path.py` (mocked), `test_vertical_slice.py` Slice A (mocked) | No live end-to-end test chaining real auth → real upload → real STT/extraction (adapters are mocked). No live Supabase Storage integration test. |
| **2. Review** (candidate listing + curator triage) | `test_review_service.py` (20) | `test_review_api.py` (11) | `test_review_live.py` (4) | `test_vertical_slice.py` Slice B (mocked) | Only `test_review_live.py` exercises real DB review logic; no unmocked HTTP-layer `/v1/review/*` integration test. |
| **3. Artisan approval** (canonical promotion + version lineage + audit) | `test_review_service.py`, `test_policy_service.py` (11), `test_embedding_service.py` (14) | `test_review_api.py` | `test_review_live.py` (4), `test_policy_service_live.py` (1) | `test_golden_path.py` (mocked), `test_vertical_slice.py` Slice B (mocked) | No live test verifying the full approval → automatic embedding sync → retrieval visibility chain on a real DB claim. |
| **4. Learner discovery** (`/v1/claims`, `/v1/claims/search`, `/explore`) | `test_retrieval_domain.py` (8), `test_retrieval_service.py` (18), `test_embedding_domain.py` (7) | `test_claims_api.py` (10) | `test_vector_retrieval_integration.py` (1, controlled unit vectors) | Frontend: `stage27-experiences.test.ts` | No browser/Playwright E2E test for `/explore`. No live HTTP test for `/v1/claims/search` with real neural embeddings. |
| **5. Evidence-grounded Q&A** (`/v1/qa/query`, `/qa`, abstention) | `test_grounded_qa_service.py` (26), `test_grounded_generation.py` (8), `test_gemini_generation_adapter.py` (25), `test_gemini_embedding_adapter.py` (3), `test_deterministic_grounding_validator.py` (13) | `test_qa_api.py` (4) | `test_grounded_qa_database.py` (1, mock gen/val), `test_lesson_qa_live.py` (9) | `test_golden_path.py` (mocked), `test_vertical_slice.py` Slice C (mocked) | No live Q&A test against a genuinely approved archival claim with real Gemini API + deterministic validator. `test_golden_path.py` and `test_vertical_slice.py` mock all 5 core services. |
| *(WIP) Lessons & PDF Manual RAG* | `test_lesson_schema.py` (27), `test_lesson_ingestion.py` (27), `test_lesson_qa.py` (11), `test_pdf_service.py` (28), `test_artisan_lesson_portal.py` (14) | **MISSING** (`test_lessons_api.py` does not exist) | `test_artisan_portal_live.py` (1), `test_lesson_ingestion_live.py` (10), `test_lesson_qa_live.py` (9) | Frontend: `lesson-experience.test.ts` (22) | Missing API contract suite in `backend/tests/contracts/test_lessons_api.py`. |

### 3.3 Uncommitted Compliance Boundary Test Relaxation (15 Files)

In the current working tree (`git diff -- backend/tests/compliance/`), **15 Stage boundary compliance test files** were modified to accommodate the untracked second Alembic migration (`f2c4b8a1d0e9_lesson_manual_rag_schema.py`):

- **14 files** (`test_stage_15_boundaries.py` through `test_stage_28_boundaries.py`):
  - Changed `assert len(migration_files) == 1` → `assert len(migration_files) >= 1` plus `assert any("e72f51cfd2db" in f.name for f in migration_files)`.
  - **Misleading function name retained:** all 14 still carry the name `test_schema_remains_strictly_twenty_two_tables()` even though the assertion no longer checks table count or single-migration immutability, and the actual metadata now defines **25 tables** (22 baseline + 3 lesson tables).
- **1 file** (`test_stage_29_boundaries.py`):
  - Function name: `test_schema_invariants_strictly_preserved()`.
  - Changed `assert len(migration_files) == 1` → checks `len(baseline_files) == 1` and `len(migration_files) >= 1`.

**Recommendation for Coordinator:** Decide explicitly whether Stage 30+ (lesson RAG schema) is approved for commit. If approved, rename/supersede those compliance assertions clearly (e.g., verify baseline revision exists and migration graph has a single linear head) rather than weakening assertions under a misleading 22-table name. Note also that `docs/security-audit.md` Section 5.2 reflects the pre-relaxation state (`len == 1`).

### 3.4 Additional Identified Test Gaps

1. **No unmocked HTTP E2E test:** Both files in `backend/tests/e2e/` replace ingestion, review, retrieval, evidence, and Q&A services with `MagicMock`/`AsyncMock` overrides — they validate FastAPI wiring and response contracts, not real persistence, pgvector search, consent enforcement, or Gemini integration.
2. **No automated browser E2E suite** (e.g., Playwright/Cypress) exercising `/studio`, `/explore`, `/qa`, `/lessons`, and `/auth/callback`.
3. **No `backend/tests/contracts/test_lessons_api.py`** covering all 11 `/v1/lessons/*` routes (especially unpublished-lesson 404s, role checks, error envelopes, and active manual document URL resolution).
4. **No automated tests for Tamil/Tanglish dialectal evaluation against live Gemini** (flagged in `docs/phase-4-verification-report.md`).
5. **No dedicated `test_supabase_storage_live.py`** (only unit-mocked `test_supabase_storage.py`).
6. **Note on `backend/pyproject.toml`:** `norecursedirs` isolates `scratch/` and `frontend/`, which prevents accidental collection of scratch scripts.

---

## 4. Known Security Fixes Being Applied & Remaining Hardening Backlog

### 4.1 Active / In-Progress Fixes (Uncommitted WIP — Verify in Coordinator Final Run)

During this audit, working-tree modifications were observed on `backend/app/adapters/storage/supabase.py`, `backend/app/services/auth_service.py`, `frontend/src/lib/auth.ts`, `frontend/src/app/artisan/page.tsx`, `frontend/src/app/explore/page.tsx`, and a newly created `backend/tests/unit/test_security_mvp_fixes.py`. Exact verification of these in-flight fixes is **pending coordinator review & final test run**.

### 4.2 Remaining Hardening & Technical Debt Backlog

| Priority | Item | Location | Impact / Recommended Action |
| :---: | :--- | :--- | :--- |
| **High** | **JWTs stored in `localStorage`** | `frontend/src/lib/auth.ts` | Any XSS vulnerability exposes access & refresh tokens (`kaivinai_access_token`, `kaivinai_refresh_token`). Migrate to `HttpOnly; Secure; SameSite` cookies with CSRF protection. |
| **High** | **Blocking sync HTTP in Supabase presigned URL helpers** | `backend/app/adapters/storage/supabase.py` (`generate_presigned_put_url`, `generate_presigned_get_url`) | Uses synchronous `httpx.Client` (other methods use `httpx.AsyncClient`). Can block FastAPI's event loop under load. Convert to async or offload cleanly *(active WIP edit observed on this file)*. |
| **High** | **Missing `ffmpeg` / `ffprobe` in backend container** | `backend/Dockerfile` vs. `backend/app/workers/transcode_tasks.py` | Runtime stage installs only `curl`. Any containerized Celery worker running `transcode_tasks` will fail with executable-not-found. Add `ffmpeg` package to worker image (or split API vs. worker Dockerfiles). |
| **Medium** | **File-backed JSON vernacular glossary** | `backend/app/services/terms_service.py`, `backend/app/data/glossary/craft_glossary.json` | Single-node JSON persistence does not scale horizontally, loses state on ephemeral container restarts, and bypasses PostgreSQL transactions/backups. Move to a versioned PostgreSQL table in a future migration. |
| **Medium** | **N+1 database queries on lesson listing** | `backend/app/api/v1/lessons.py` (`list_my_lessons` L450, `list_lessons` L482) | Calls `await lesson_repo.get_active_manual(lesson_item.id)` once per returned lesson (up to 100 extra queries). Replace with a single batched `LEFT JOIN` or `IN (...)` query. |
| **Medium** | **Missing `/v1/lessons/{id}/manuals/active/download` endpoint** | `backend/app/api/v1/lessons.py` | Only `GET /v1/lessons/{lesson_id}/manuals/active/document` exists (and frontend `frontend/src/lib/api.ts:642` calls `/document`). No `/download` endpoint exists if attachment download (`Content-Disposition: attachment`) is required. |
| **Medium** | **Unauthenticated/mock-only AI pipeline stages** | `backend/app/adapters/{stt,extraction,reranker,translation,transliteration}/mock.py` | 5 of 8 AI capability providers have mock-only implementations. Automated ingestion cannot extract real claims from artisan audio/video yet. |
| **Medium** | **Heuristic-only grounding validation** | `backend/app/adapters/validation/deterministic.py` | Token overlap/n-gram/regex checks are fast and deterministic, not semantic NLI. Can reject valid paraphrases or miss subtle semantic drift. |
| **Medium** | **Missing timeout/backoff on Gemini adapters** | `backend/app/adapters/embeddings/gemini.py`, `backend/app/services/grounded_qa_service.py` | Per `docs/phase-4-verification-report.md`, `GeminiEmbeddingAdapter` lacks timeout/retry wrappers and `GroundedQAService` retries immediately without jittered exponential backoff. |
| **Low** | **Config model default drift** | `backend/app/core/config.py`, `.env.example`, `docs/phase-4-verification-report.md` | Default `GEMINI_MODEL` in config/`.env.example` is `gemini-3.8-flash`, while the 2026-10-21 verification report recorded `gemini-3.5-flash-lite`. Align and verify against active Gemini API model availability. |
| **Low** | **RLS remediation outside Alembic** | `deploy/supabase/0002_remediate_rls.sql` | Standalone SQL works for Supabase, but is not yet tracked in Alembic revision history (`e72f51cfd2db` → `f2c4b8a1d0e9` includes RLS only for the 3 new lesson tables). |
