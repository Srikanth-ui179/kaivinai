# Kaivinai Production Deployment & Operations Guide

This guide specifies the authoritative configuration and deployment architecture for **Kaivinai**, bridging the deployed Next.js frontend at `https://kaivinai.vercel.app` with the containerized FastAPI backend, PostgreSQL 16 + `pgvector`, Redis 7, and private object storage.

---

## 1. System Architecture & Topology

In accordance with `docs/INFRASTRUCTURE_ARCHITECTURE.md`:
- **Untrusted Presentation Tier**: Next.js 14 App Router, hosted statically on Vercel's edge network. The frontend possesses zero database credentials and zero access keys.
- **Authoritative Backend Gateway**: FastAPI monolith with asyncpg connection pooling, Pydantic v2 domain schemas, JWT authentication, and correlation ID propagation.
- **Persistence Tier**: PostgreSQL 16 with `pgvector` extension (22 authoritative tables, locked baseline migration `0001_baseline_schema.py`).
- **Asynchronous Task Queue**: Redis 7 broker driving Celery workers for media transcoding, candidate extraction, and offline benchmarks.
- **Media Vault**: Private S3-compatible storage with separate buckets/prefixes for staging, master vault, and derivatives. Egress occurs strictly through cryptographically signed, short-lived presigned URLs.

---

## 2. API Routing Strategies

The platform supports two deployment routing models:

### Strategy A: Direct Cross-Origin API Requests (Recommended Default)
- **Mechanism**: The client browser communicates directly with the FastAPI backend across origins via HTTPS.
- **Frontend Configuration (Vercel)**:
  ```env
  NEXT_PUBLIC_API_URL=https://api.yourdomain.com
  ```
- **Backend Configuration**:
  ```env
  CORS_ORIGINS=https://kaivinai.vercel.app,http://localhost:3000
  ```
- **Benefits**: Simplest topology, optimal caching, direct streaming of video and evidence payloads.

### Strategy B: Same-Origin Next.js Edge Rewrites (Reverse Proxy)
- **Mechanism**: The client browser communicates strictly with `https://kaivinai.vercel.app/v1/*` and `/health/*`. Next.js edge rewrites securely reverse-proxy requests to the internal backend.
- **Frontend Configuration (Vercel)**:
  ```env
  BACKEND_API_URL=https://internal-api.yourdomain.com
  ```
  *(Do NOT set `NEXT_PUBLIC_API_URL` when using this strategy; the client bundle will automatically use relative root `""` on HTTPS).*
- **Benefits**: Zero CORS configuration needed in the browser; conceals the backend domain.

---

## 3. Required Environment Variables

### Frontend Environment Variables (Vercel Project Settings)

| Variable | Mode | Purpose | Example |
| :--- | :--- | :--- | :--- |
| `NEXT_PUBLIC_API_URL` | Strategy A | Public backend gateway URL statically inlined into client bundle. | `https://api.yourdomain.com` |
| `BACKEND_API_URL` | Strategy B | Private server-side backend destination for Next.js edge rewrites. | `https://internal-api.yourdomain.com` |

> [!IMPORTANT]
> If neither variable is configured in production, the client bundle resolves to relative root `""` and fails closed safely (`Archive Offline`), without attempting requests to `http://localhost:8000`.

### Backend Environment Variables (Production Container Host)

| Variable | Required | Description | Example / Constraint |
| :--- | :--- | :--- | :--- |
| `ENVIRONMENT` | Yes | Application environment tier. | `production` |
| `SECRET_KEY` | Yes | Minimum 32-character high-entropy secret for JWT and security tokens. | *(Generate via `openssl rand -hex 32`)* |
| `CORS_ORIGINS` | Yes | Comma-separated list or JSON array of allowed web origins. | `https://kaivinai.vercel.app,http://localhost:3000` |
| `DATABASE_URL` | Yes | Asyncpg connection string to PostgreSQL 16. | `postgresql+asyncpg://app_user:strong_password@db.internal:5432/kaivinai_prod` |
| `REDIS_URL` | Yes | Connection string to Redis 7 instance. | `redis://redis.internal:6379/0` |
| `S3_ENDPOINT_URL` | Yes | Endpoint for S3-compatible storage. | `https://s3.ap-south-1.amazonaws.com` |
| `S3_ACCESS_KEY_ID` | Yes | IAM / storage access key ID. | *(Production credential)* |
| `S3_SECRET_ACCESS_KEY` | Yes | IAM / storage secret key. | *(Production credential)* |
| `S3_BUCKET_NAME` | Yes | Target object storage bucket. | `kaivinai-vault-prod` |
| `DEBUG` | Yes | Must be `False` in production. | `False` |

---

## 4. Database Setup & Migrations

1. **PostgreSQL 16 Extensions**:
   Ensure PostgreSQL has `pgvector` installed. On database creation, run:
   ```sql
   CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
   CREATE EXTENSION IF NOT EXISTS "pgcrypto";
   CREATE EXTENSION IF NOT EXISTS "vector";
   ```
2. **Apply Authoritative Alembic Migrations**:
   Run the migration tool from the `backend/` directory:
   ```bash
   alembic upgrade head
   ```
   This executes `backend/alembic/versions/0001_baseline_schema.py`, creating all 22 authoritative tables with composite foreign keys, partial indexes, and vector dimension constraints.

3. **Initial Data Seeding**:
   - **Glossary Terms**: The vernacular glossary primary store (`backend/app/services/terms_service.py`) automatically initializes and seeds 9 canonical baseline Kalamkari candidate terms (`கலம்`, `காசிம்`, `கரிசல்`, etc.) into `craft_glossary.json` upon first startup.
   - **Craft Traditions**: Insert initial craft tradition records (e.g., Sikalnayakanpet Kalamkari) through legitimate migration seeds or administrative scripts.
   - **Master Recordings**: In keeping with Phase 12 Security & Governance, zero synthetic craft records are fabricated in production. Master recordings are uploaded and approved through the Artisan Studio intake workflow.

---

## 5. Health Check & Connectivity Verification

Once the backend is deployed, verify operational readiness using the standard probes:

1. **Process Liveness**:
   ```bash
   curl -i https://api.yourdomain.com/health/live
   ```
   *Expected response*: HTTP 200 `{"status":"alive","timestamp":"...","service":"kaivinai-backend"}`

2. **Subsystem Readiness (Validates DB & Redis Connectivity)**:
   ```bash
   curl -i https://api.yourdomain.com/health/ready
   ```
   *Expected response*: HTTP 200 `{"status":"ready","database":"connected","redis":"connected","timestamp":"...","service":"kaivinai-backend"}`
   *(If PostgreSQL or Redis is disconnected, returns HTTP 503 with component status).*

3. **Frontend Status Indicator**:
   Visit `https://kaivinai.vercel.app`. The header status pill should transition from `Checking archive...` to `Archive Online` (forest green dot).

---

## 6. Remaining Manual Deployment Steps

To complete end-to-end production connectivity:

1. **Provision Infrastructure**: Provision managed PostgreSQL 16 with `pgvector`, Redis 7, and an S3 bucket (or deploy via container host on AWS ECS, Fly.io, Render, Railway, or GCP Cloud Run).
2. **Configure Secrets**: Set production environment variables on the backend service.
3. **Run Migrations**: Execute `alembic upgrade head` against the production database.
4. **Configure Vercel**: Set `NEXT_PUBLIC_API_URL` (Strategy A) or `BACKEND_API_URL` (Strategy B) in Vercel project environment variables.
5. **Redeploy Frontend**: Trigger a redeployment in Vercel to rebuild and inline the configuration.
