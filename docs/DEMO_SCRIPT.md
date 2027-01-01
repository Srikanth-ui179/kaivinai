# Kaivinai — Reproducible Local MVP Demonstration Script

This walkthrough demonstrates the complete **Kaivinai** governance and grounded-Q&A workflow locally. Every real vs. mocked boundary is explicitly called out so presenters never misrepresent capabilities.

---

## Component Status Legend

| Component | Local Demo Mode | Notes |
| :--- | :--- | :--- |
| PostgreSQL 16 + `pgvector` | **REAL** | Docker service on `localhost:5432`, 25 application tables |
| Redis 7 | **REAL** | Token revocation, idempotency cache, distributed locks (`localhost:6379`) |
| MinIO (S3-compatible) | **REAL** | Local bucket `kaivinai-media` on `localhost:9000` (check shell proxy rules if port 9000 is blocked) |
| Auth (`scrypt` + HS256 JWT + RBAC) | **REAL** | Public signup & Google OAuth default to `LEARNER` |
| Consent Deed API & Audit Log | **REAL** | Explicit permissions only; zero auto-consent |
| Curator SoD & Artisan Approval | **REAL** | Immutable `review_events` + `governance_audit_log` |
| Hybrid Retrieval (FTS + `pgvector` RRF) | **REAL** (DB/SQL) | Strict `tradition_id` isolation across lexical & vector channels |
| Grounded Generation | **MOCK** *(default)* | Real Gemini adapter exists but requires `GEMINI_API_KEY` |
| Embeddings | **MOCK** *(default)* | Real Gemini embedding adapter exists but requires `GEMINI_API_KEY` |
| Grounding Validation | **HEURISTIC** | `DeterministicGroundingValidatorAdapter` (not semantic NLI) |
| STT / Claim Extraction / Reranker / Translation / Transliteration | **MOCK ONLY** | Real provider implementations are planned |

Every `POST /v1/qa/query` response emits `X-AI-Generation-Provider`, `X-AI-Embedding-Provider`, `X-AI-Validation-Provider`, and `X-AI-Generation-Model` headers so real vs. mock mode is always transparent.

---

## Prerequisites & Startup

```bash
# 1. Start backing services (preserves existing volumes)
cp .env.example .env   # skip if .env already exists
docker compose -f deploy/local/docker-compose.yml up -d

# 2. Run migrations (use a dedicated sandbox DB to keep kaivinai_dev untouched)
# PowerShell:
docker exec kaivinai-postgres psql -U postgres -c "CREATE DATABASE kaivinai_demo;"
Get-Content deploy/local/init-db.sql | docker exec -i kaivinai-postgres psql -U postgres -d kaivinai_demo
$env:DATABASE_URL="postgresql+asyncpg://postgres:postgres@localhost:5432/kaivinai_demo"
alembic upgrade head

# 3. Optional: preview & load clearly labelled [SAMPLE] CANDIDATE data
#    (Derived strictly from repo constants; zero fabricated artisan identities or approvals)
.venv/Scripts/python.exe scripts/seed_demo_data.py --dry-run
.venv/Scripts/python.exe scripts/seed_demo_data.py

# 4. Start FastAPI backend
cd backend
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000

# 5. Start Next.js frontend (in a second terminal)
cd frontend
npm run dev
```

Open `http://localhost:3000`. Verify `GET http://localhost:8000/health/ready` returns `200 {"status":"ready","database":"connected","redis":"connected"}`.

---

## Step-by-Step Demo Flow

### Step 1 — Registration & Role Safety (`REAL`)
1. Register three accounts via `POST /v1/auth/register` (`artisan`, `curator`, `learner`), even supplying `"role": "ADMIN"` in the JSON payload.
2. **Highlight:** Every account is unconditionally created as `LEARNER`. Public self-registration cannot escalate privileges.
3. Promote the demo artisan and curator accounts locally in your sandbox DB (`UPDATE users SET role = 'ARTISAN' ...` / `'CURATOR'`).

### Step 2 — Explicit Consent Deed Creation (`REAL`)
1. Sign in as the **Artisan** and open `http://localhost:3000/studio` → click **1. Register Consent Deed**.
2. Notice all permission checkboxes start **unchecked**. Explicitly select:
   - Access Scope (`PUBLIC`), Usage Rights (`EDUCATIONAL_NON_COMMERCIAL`)
   - AI Processing & Evaluation Use permissions
   - Affirmative Informed Consent confirmation
3. Submit **Create Consent Deed**, copy the generated **Consent Deed ID**, and click **Use in Uploader →**.
4. **Highlight:** Calling `POST /v1/consent/deeds` as a `LEARNER` or `CURATOR` returns `403`. Every creation writes `CONSENT_DEED_CREATED` to `governance_audit_log`.

### Step 3 — Knowledge / Media Submission (`REAL` DB/API; MinIO S3 local)
1. On `/studio` → **2. Upload Recording**, upload a sample file with the selected Consent Deed UUID and check the consent acknowledgment box.
2. **Negative check:** Attempt upload with a missing or revoked deed UUID — backend fails closed with `403 CONSENT_DEED_REQUIRED` / `403 CONSENT_REVOKED`.
3. *(Mocked boundary:)* Because STT and claim extraction are currently mock-only, candidate claims are seeded in `CANDIDATE` status (e.g., via `scripts/seed_demo_data.py`).

### Step 4 — Curator Review & Segregation of Duties (`REAL`)
1. Verify on `http://localhost:3000/explore` (as a `LEARNER` or guest) that `CANDIDATE` claims are **completely hidden**.
2. Sign in as the **Curator** → `/studio` → **3. Review & Approve Techniques**.
3. Call `POST /v1/review/claims/{id}` with `{"action": "APPROVE"}` → **Highlight:** fails closed with `403` (Curators cannot canonically approve).
4. Call with `{"action": "VERIFY"}` → succeeds (`200`), logged to `review_events` and `governance_audit_log`.

### Step 5 — Artisan Canonical Approval (`REAL`)
1. Sign in as the owning **Artisan** and approve the verified claim (`{"action": "APPROVE"}`).
2. **Highlight:** Transitions to `ARTISAN_APPROVED`, sets `is_current_approved_version=true`, and logs an immutable audit entry.
3. Run `EmbeddingService.sync_claim_embedding` (uses `MockEmbeddingAdapter` unless `GEMINI_API_KEY` is configured) to index the approved claim into `claim_embeddings_1024`.

### Step 6 — Learner Discovery (`REAL`)
1. Open `http://localhost:3000/explore` as a guest or `LEARNER`.
2. Filter by craft tradition (`Sikalnayakanpet Kalamkari`, `Thanjavur Traditional Craft`, etc.) and switch to the **Traditional Glossary** tab.
3. **Highlight:** Only `ARTISAN_APPROVED`, consenting claims appear.

### Step 7 — Evidence-Grounded Q&A & Abstention (`MOCK` AI by default, `REAL` firewall & retrieval)
1. Open `http://localhost:3000/qa` and query a topic matching your approved claim → returns `FULLY_GROUNDED` with opaque `evidence_ref` citation token and `X-AI-Generation-Provider: mock` (or `gemini` when key is configured).
2. Query an unrelated topic OR filter to a different tradition (e.g., `Thanjavur` while only `Kalamkari` has an approved claim) → returns **`ABSTAINED` (`NO_EVIDENCE`)** — strict cross-tradition isolation verified.

### Step 8 — Instant Consent Revocation (`REAL`)
1. Revoke the deed via `/studio?tab=consent` (**Revoke** button) or `POST /v1/consent/deeds/{deed_id}/revoke`.
2. Re-attempt upload → `403 CONSENT_REVOKED`.
3. Re-run the exact same `/v1/qa/query` → immediately returns **`ABSTAINED`** because consent enforcement runs live at retrieval time.
