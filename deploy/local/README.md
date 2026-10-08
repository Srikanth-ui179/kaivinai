# Local Development Deployment Baseline

This directory houses the authoritative declarative Docker Compose baseline for **Kaivinai** local backing services, as established in Phase 13 Section 4 and Phase 14 Stage 04.

## Services Declared

1. **PostgreSQL 16 + pgvector** (`kaivinai-postgres`)
   - Image: `pgvector/pgvector:pg16`
   - Port: `5432`
   - Database: `kaivinai_dev`
   - Credentials: `postgres:postgres`
   - Extensions enabled: `uuid-ossp`, `pgcrypto`, `vector` (via `./init-db.sql`)
   - System of Record for all relational claims, variations, provenance, and embeddings.

2. **Redis 7** (`kaivinai-redis`)
   - Image: `redis:7-alpine`
   - Port: `6379`
   - Persistence: Append-Only File (AOF) enabled
   - Non-authoritative message broker for Celery and transient scope-partitioned cache.

3. **MinIO Object Storage** (`kaivinai-minio` + `kaivinai-minio-init`)
   - Image: `minio/minio:latest`
   - S3 API Port: `9000`
   - Web Console Port: `9001`
   - Credentials: `minioadmin:minioadmin`
   - Automated Bucket Initialization: `kaivinai-media`
   - Local S3-compatible storage emulator; private by default.

## Usage

### Start Backing Services
```bash
docker compose -f deploy/local/docker-compose.yml up -d
```

### Check Service Health
```bash
docker compose -f deploy/local/docker-compose.yml ps
```

### View Logs
```bash
docker compose -f deploy/local/docker-compose.yml logs -f
```

### Stop Backing Services
```bash
docker compose -f deploy/local/docker-compose.yml down
```

### Reset Data Volumes (Clean State)
```bash
docker compose -f deploy/local/docker-compose.yml down -v
```

## Security & Data Quarantine

- **Zero Real Artisan Media**: Local development relies strictly on synthetic fixtures and mock media.
- **Port Matching**: Declared service ports strictly match `backend/app/core/config.py` development defaults.
