# Kaivinai Production Deployment & Operations Guide

This guide specifies the authoritative configuration and deployment architecture for **Kaivinai**, bridging the deployed Next.js frontend at `https://kaivinai.vercel.app` with the managed backend infrastructure:
- **Web Service**: Render (Docker Runtime)
- **Database**: Supabase PostgreSQL 16 + `pgvector`
- **Cache & Locks**: Upstash Redis (TLS `rediss://`)
- **Object Storage**: Cloudflare R2 (S3-Compatible Private Vault)

---

## 1. System Architecture & Topology

In accordance with `docs/INFRASTRUCTURE_ARCHITECTURE.md`:
- **Untrusted Presentation Tier**: Next.js 14 App Router, hosted statically on Vercel's edge network. The frontend possesses zero database credentials, zero storage access keys, and zero administrative authority.
- **Authoritative Backend Gateway**: FastAPI monolith with asyncpg connection pooling, Pydantic v2 domain schemas, JWT authentication, and correlation ID propagation.
- **Persistence Tier**: PostgreSQL 16 with `pgvector` extension (22 authoritative tables, locked baseline migration `e72f51cfd2db_phase_3_schema_baseline.py`).
- **Asynchronous Task Queue**: Redis broker driving Celery workers for media transcoding, candidate extraction, and offline benchmarks.
- **Media Vault**: Private S3-compatible storage with separate bucket prefixes (`master-vault/`, `staging/`, `derivatives/`, `evaluation/`). Egress occurs strictly through cryptographically signed, short-lived presigned URLs.

---

## 2. API Routing Strategies

The platform supports two deployment routing models:

### Strategy A: Direct Cross-Origin API Requests
- **Mechanism**: The client browser communicates directly with the FastAPI backend across origins via HTTPS.
- **Frontend Configuration (Vercel)**:
  ```env
  NEXT_PUBLIC_API_URL=https://api.yourdomain.onrender.com
  ```
- **Backend Configuration**:
  ```env
  CORS_ORIGINS=https://kaivinai.vercel.app,http://localhost:3000
  ```
- **Benefits**: Simplest topology, direct streaming of video and evidence payloads.

### Strategy B: Same-Origin Next.js Edge Rewrites (Reverse Proxy — Recommended)
- **Mechanism**: The client browser communicates strictly with `https://kaivinai.vercel.app/v1/*` and `/health/*`. Next.js edge rewrites securely reverse-proxy requests to the Render backend.
- **Frontend Configuration (Vercel)**:
  ```env
  BACKEND_API_URL=https://api.yourdomain.onrender.com
  ```
  *(Do NOT set `NEXT_PUBLIC_API_URL` when using this strategy; the client bundle will automatically use relative root `""` on HTTPS).*
- **Benefits**: Zero browser CORS preflights; conceals backend origin.

---

## 3. Managed Services Specifications

### A. Render (Web Service Container)
- **Environment**: Docker
- **Root Directory**: `backend` (or build context `backend/Dockerfile`)
- **Instance Type**: Free (for prototype / initial verification) or Starter ($7/mo for paid workloads)
- **Port Binding**: Render injects `$PORT` (typically 10000). The container's `CMD` binds dynamically:
  ```sh
  exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1
  ```
- **Health Check Path**: `/health/live`
- **Pre-Deploy Command / Deliberate Migration**:
  `alembic upgrade head` (Configure as Render Pre-Deploy Command or run via Render Shell / local CLI against the database).
  > [!IMPORTANT]
  > Migrations must NEVER run automatically in the container startup script (`CMD`). Running migrations on container start causes race conditions during rolling deploys or horizontal autoscaling.

- **Glossary Storage & Free-Tier Prototype Semantics**:
  - **Ephemeral Storage on Free Tier**: The initial free-tier prototype runs on Render's ephemeral container filesystem. The file-backed vernacular glossary store writes to `/app/app/data/glossary/craft_glossary.json`. On container restart, idle spin-down (standard 15-minute inactivity sleep on the Free tier), or redeployment, the ephemeral disk resets. Any new craft terms or edits created by artisans during runtime testing will be lost.
  - **Automatic Baseline Re-Seeding**: Upon every fresh container startup or restart, `VernacularGlossaryPrimaryStore` automatically detects the absence of the file and re-seeds the 9 canonical baseline Kalamkari terms (`கலம்`, `காசிம்`, `கடுக்காய்`, `கருவேப்பிலை`, `அலரி`, `மஞ்சள்`, `பளிங்கு`, `தாரை`, `சாயம்`). Read-only exploration on `/explore` and Grounded Q&A work immediately without manual setup.
  - **Persistent Disk Cost & Paid Plan Requirement**: Render Persistent Disks are **not supported on the Free tier**. Attaching a persistent disk mounted at `/app/app/data/glossary` requires upgrading to a paid **Starter** service plan ($7.00/month) plus the disk charge ($0.25/GB/month, minimum 1GB), incurring a mandatory recurring cost of at least **$7.25/month**. The persistent disk is **not** part of the zero-cost prototype setup.
  - **Future Durable Storage**: In a future authorized architecture update, primary glossary persistence can be moved to Supabase PostgreSQL (via an Alembic migration) or Cloudflare R2 (`master-vault/glossary/`), providing full durability across deployments on the zero-cost tier without requiring a paid Render disk.

### B. Supabase (PostgreSQL 16 + `pgvector`)
- **Required Extensions**:
  In Supabase SQL Editor, verify extensions are enabled:
  ```sql
  CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
  CREATE EXTENSION IF NOT EXISTS "pgcrypto";
  CREATE EXTENSION IF NOT EXISTS "vector";
  ```
- **Connection Mode & Driver Compatibility**:
  - **Direct Connection (Port 5432)**:
    `postgresql+asyncpg://postgres:[YOUR-PASSWORD]@db.[PROJECT-REF].supabase.co:5432/postgres`
    *Recommended for Render.* Full support for `asyncpg` prepared statement caching and session transactions.
  - **Connection Pooler (Session Mode on Port 5432)**:
    `postgresql+asyncpg://postgres.[PROJECT-REF]:[YOUR-PASSWORD]@aws-0-[REGION].pooler.supabase.com:5432/postgres`
    Fully compatible with `asyncpg`.
  - **Connection Pooler (Transaction Mode on Port 6543)**:
    *Caution*: Transaction poolers break `asyncpg` prepared statements unless `statement_cache_size=0` is set. If port 6543 must be used, append query parameter or configure connect args accordingly.
- **Fail-Fast Invariant**:
  Backend `Settings` explicitly rejects `postgres:postgres` in production. A strong unique password is required.

### C. Upstash Redis (Cache & Distributed Locks)
- **Endpoint Protocol**: `rediss://` (Redis over TLS)
- **URL Format**:
  `rediss://default:[UPSTASH_PASSWORD]@[UPSTASH_ENDPOINT].upstash.io:6379`
- **Command Compatibility**:
  - `check_redis_health()` executes `PING`.
  - Distributed locks execute `SET NX EX`, `GET`, and Lua scripts (`EVAL`) for atomic lock release and heartbeats.
  - All commands are natively supported by Upstash Redis over TLS.
- **Driver**: `redis.asyncio` automatically enables TLS when the URL scheme is `rediss://`.

### D. Cloudflare R2 (S3-Compatible Media Vault)
- **Endpoint URL**:
  `https://[CLOUDFLARE_ACCOUNT_ID].r2.cloudflarestorage.com`
- **Bucket Creation**:
  Create an R2 bucket (e.g., `kaivinai-vault-production`).
- **Required Bucket Prefixes** (managed by backend):
  - `master-vault/`: Immutable, write-once artisan master media assets.
  - `staging/`: Short-lived temporary chunk uploads.
  - `derivatives/`: Transcoded streaming segments and thumbnails.
  - `evaluation/`: Benchmark and evaluation artifacts.
- **Settings Values**:
  - `S3_ENDPOINT_URL`: `https://[CLOUDFLARE_ACCOUNT_ID].r2.cloudflarestorage.com`
  - `S3_BUCKET_NAME`: `kaivinai-vault-production`
  - `S3_ACCESS_KEY_ID`: `[R2_API_TOKEN_ACCESS_KEY_ID]`
  - `S3_SECRET_ACCESS_KEY`: `[R2_API_TOKEN_SECRET_ACCESS_KEY]`
  - `S3_REGION`: `auto`
  - `S3_USE_SSL`: `True`

---

## 4. Complete Environment Variables Matrix

### Backend (Render Service Settings)

| Variable | Type | Value / Format | Purpose |
| :--- | :--- | :--- | :--- |
| `ENVIRONMENT` | String | `production` | Enables production security constraints. |
| `DEBUG` | Boolean | `False` | Disables debug tracebacks and docs. |
| `PROJECT_NAME` | String | `Kaivinai` | Service identification. |
| `VERSION` | String | `0.1.0` | Semantic version. |
| `SECRET_KEY` | Secret | High-entropy string (≥ 32 chars) | Signs JWT session tokens. |
| `CORS_ORIGINS` | String | `https://kaivinai.vercel.app,http://localhost:3000` | Allowed origins. |
| `DATABASE_URL` | Secret | `postgresql+asyncpg://...:5432/postgres` | Supabase connection string. |
| `DB_POOL_SIZE` | Integer | `10` | Asyncpg pool size. |
| `DB_MAX_OVERFLOW` | Integer | `20` | Max pool overflow. |
| `REDIS_URL` | Secret | `rediss://default:...@...upstash.io:6379` | Upstash TLS Redis connection. |
| `S3_ENDPOINT_URL` | URL | `https://[ACCOUNT-ID].r2.cloudflarestorage.com` | Cloudflare R2 endpoint. |
| `S3_BUCKET_NAME` | String | `kaivinai-vault-production` | Target R2 bucket name. |
| `S3_ACCESS_KEY_ID` | Secret | `[R2-ACCESS-KEY-ID]` | Cloudflare R2 credentials. |
| `S3_SECRET_ACCESS_KEY`| Secret | `[R2-SECRET-ACCESS-KEY]` | Cloudflare R2 credentials. |
| `S3_REGION` | String | `auto` | Cloudflare R2 region. |
| `S3_USE_SSL` | Boolean | `True` | HTTPS encryption for SigV4. |
| `LOG_LEVEL` | String | `INFO` | Structured JSON log level. |
| `LOG_FORMAT` | String | `json` | Operational telemetry format. |

### Frontend (Vercel Project Settings)

| Variable | Mode | Value |
| :--- | :--- | :--- |
| `BACKEND_API_URL` | Strategy B (Recommended) | `https://your-service.onrender.com` |
| *or* `NEXT_PUBLIC_API_URL` | Strategy A | `https://your-service.onrender.com` |

---

## 5. Deliberate Alembic Migration Procedure

The database schema consists of strictly 22 tables governed by the locked baseline migration:
- **Migration File**: [backend/alembic/versions/e72f51cfd2db_phase_3_schema_baseline.py](file:///c:/Users/KIIT/Downloads/Kaivinai/backend/alembic/versions/e72f51cfd2db_phase_3_schema_baseline.py)
- **Revision ID**: `e72f51cfd2db`

### Step-by-Step Execution:
1. **From local workstation or CI runner**:
   Set `DATABASE_URL` pointing to the Supabase database:
   ```bash
   cd backend
   export DATABASE_URL="postgresql+asyncpg://postgres:[PASSWORD]@db.[PROJECT-REF].supabase.co:5432/postgres"
   alembic upgrade head
   ```
2. **Or via Render Pre-Deploy Command**:
   In Render settings, set Pre-Deploy Command:
   ```bash
   alembic upgrade head
   ```
3. **Database Readiness Verification**:
   Execute SQL verification query:
   ```sql
   -- Verify table count (must be exactly 22 tables + alembic_version = 23)
   SELECT count(*) FROM information_schema.tables WHERE table_schema = 'public';

   -- Verify migration version
   SELECT version_num FROM alembic_version;
   -- Must return: e72f51cfd2db
   ```

---

## 6. Celery / Media Processing: Staged Separation

- **Stage 1 (Initial API Deployment)**:
  Deploy only the FastAPI web service on Render. The web API handles all user authentication, Explore Crafts, Vernacular Glossary, Grounded Q&A, and candidate review queues. Celery is **not required** for basic API operation and will not block deployment.
- **Stage 2 (Media Transcoding Worker Setup)**:
  When master video uploads are ready for production processing, deploy a secondary Render Background Worker using the same container image with start command:
  ```bash
  celery -A app.workers.celery_app worker --loglevel=info --concurrency=2
  ```

---

## 7. Post-Deployment Verification Protocol

1. **Verify Liveness**:
   ```bash
   curl -i https://your-service.onrender.com/health/live
   ```
   *Expected*: `HTTP 200 {"status":"alive","timestamp":"...","service":"kaivinai-backend"}`
2. **Verify Readiness (Validates Supabase and Upstash)**:
   ```bash
   curl -i https://your-service.onrender.com/health/ready
   ```
   *Expected*: `HTTP 200 {"status":"ready","database":"connected","redis":"connected","timestamp":"...","service":"kaivinai-backend"}`
3. **Verify Vercel Status**:
   Visit `https://kaivinai.vercel.app`. Header status pill will display **Archive Online** (forest green dot).
4. **Verify Glossary Terms**:
   Visit `https://kaivinai.vercel.app/explore` and click **Traditional Glossary**. Verify the 9 baseline Kalamkari terms load correctly.
5. **Verify Epistemic Abstention**:
   Visit `https://kaivinai.vercel.app/qa` and submit a query. Verify clean epistemic abstention without synthetic hallucinations.
