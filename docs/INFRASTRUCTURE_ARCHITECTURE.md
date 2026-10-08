# KAIVINAI — PHASE 13: INFRASTRUCTURE, DEPLOYMENT & OPERATIONS ARCHITECTURE
## Authoritative Architecture Specification — PHASE 13: INFRASTRUCTURE, DEPLOYMENT & OPERATIONS ARCHITECTURE — LOCKED

---

## Executive Summary & Core Infrastructure Principle

Phase 13 translates the abstract architectural invariants established across Phases 1–12 into an executable, cost-aware, and reproducible infrastructure and operational topology.

Kaivinai is an AI-first traditional craft knowledge preservation platform anchored in Sikalnayakanpet Kalamkari and Thanjavur art traditions. While engineered to production standards, it is a focused, student-engineered initiative. The core infrastructure mandate is:

> **"Infrastructure must maximize operational simplicity, developer ergonomics, reproducibility, and failure isolation while minimizing operational complexity, maintenance overhead, and hosting costs. The architecture strictly enforces Phase 12 security, consent, and governance invariants at every network, container, and persistence boundary without introducing enterprise-grade microservice or orchestration bloat. Concrete implementation choices, capacity targets, and tooling selections must remain decoupled from architectural invariants."**

### Core Infrastructure Ground Rules
1. **Zero Database Schema Modifications**: Phase 13 introduces zero schema changes, zero table additions, and zero DDL migrations. The PostgreSQL 16 + pgvector persistence model established in Phase 3 remains the locked system of record.
2. **Modular Architecture Preservation**: The backend remains a modular FastAPI monolith accompanied by asynchronous background workers. It is **not** broken down into microservices.
3. **Untrusted Presentation Boundary**: Next.js is deployed strictly as an untrusted presentation client with zero direct access to PostgreSQL, Redis, object storage, or external AI model providers.
4. **Architectural Specification Only**: This phase defines the infrastructure architecture and design decisions. It does **not** generate Dockerfiles, Docker Compose manifests, Terraform scripts, Kubernetes manifests, or CI/CD pipelines (which belong to implementation sequencing).

---

## Section 1 — Locked System Topology & Logical Architecture

The end-to-end topology maps client interaction through the authoritative backend gateway to internal persistence and asynchronous workers:

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                              LOCKED SYSTEM TOPOLOGY                                    │
├────────────────────────────────────────────────────────────────────────────────────────┤
│                                                                                        │
│   UNTRUSTED CLIENT                                                                     │
│   ┌────────────────────────────────────────────────────────────────────────────────┐   │
│   │ Web Browser (Learners, Artisans, Curators, Administrators)                     │   │
│   └───────────────────────────────────────┬────────────────────────────────────────┘   │
│                                           │ Encrypted Transport (TLS Termination)      │
│                                           ▼                                            │
│   PRESENTATION TIER (UNTRUSTED)                                                        │
│   ┌────────────────────────────────────────────────────────────────────────────────┐   │
│   │ Next.js Presentation Server (React / TypeScript / Node.js Runtime)             │   │
│   │ • Renders Virtual DOM, manages UI state, serves static frontend assets        │   │
│   │ • Zero infrastructure credentials; zero direct database / storage access       │   │
│   └───────────────────────────────────────┬────────────────────────────────────────┘   │
│                                           │ Internal HTTP / REST API (Typed Contracts) │
│                                           ▼                                            │
│   AUTHORITATIVE BACKEND & ORCHESTRATION GATEWAY                                        │
│   ┌────────────────────────────────────────────────────────────────────────────────┐   │
│   │ FastAPI Modular Application (Python ASGI Gateway)                              │   │
│   │ ┌────────────────────────────────────────────────────────────────────────────┐ │   │
│   │ │ AuthN / AuthZ / Contextual Policy Engine                                   │ │   │
│   │ │ Ingestion API & Content Validation Interceptors                            │ │   │
│   │ │ Retrieval Subsystem (Hybrid FTS + pgvector Vector Search)                  │ │   │
│   │ │ Grounded Generation Firewall (Modality-Aware Entailment Validation)        │ │   │
│   │ │ Multilingual Engine & Vernacular Glossary Manager                          │ │   │
│   │ │ Epistemic Governance & Review Workflows                                    │ │   │
│   │ │ Evaluation Harness & Telemetry Interceptors                                │ │   │
│   │ └────────────────────────────────────────────────────────────────────────────┘ │   │
│   └───────────────┬───────────────────────────────┬────────────────────────┬───────┘   │
│                   │                               │                        │           │
│         SQL / RPC │                     Async Job │              Presigned │ Egress    │
│         (Private) │                     Dispatch  │             URL Tokens │ (Encrypted│
│                   ▼                               ▼                        ▼           ▼
│   ┌───────────────────────────────┐ ┌───────────────────────┐ ┌───────────────┐ ┌─────┐│
│   │ PostgreSQL 16 + pgvector      │ │ Redis Broker & Store  │ │ S3-Compatible │ │Ext. ││
│   │ • System of Record            │ │ • Celery Queue Broker │ │ Object Storage│ │AI   ││
│   │ • Relational Knowledge Claims │ │ • Transient Result    │ │ • master-     │ │Prov.││
│   │ • Vector Embeddings (HNSW)    │ │   Backend             │ │   vault/      │ │(Eli-││
│   │ • Consent Deeds & Audits      │ │ • Scope Cache (Redis) │ │ • derivatives/│ │gible││
│   │ (Zero Schema Modifications)   │ │ (Non-Authoritative)   │ │ • staging/    │ │Only)││
│   └───────────────────────────────┘ └───────────┬───────────┘ └───────────────┘ └─────┘│
│                                                 │                                      │
│                                                 ▼                                      │
│                                     ┌───────────────────────┐                          │
│                                     │ Celery Worker Sandbox │                          │
│                                     │ • Transcoding (FFmpeg)│                          │
│                                     │ • Audio/ASR Pipeline  │                          │
│                                     │ • Candidate Extraction│                          │
│                                     │ • Offline Evaluation  │                          │
│                                     └───────────────────────┘                          │
└────────────────────────────────────────────────────────────────────────────────────────┘
```

---

## Section 2 — Foundational Infrastructure Principles

1. **Reproducibility**: Any environment (local dev, test, staging, production) must be spin-up-ready from version-controlled declarative configurations with deterministic dependencies.
2. **Environment Data Isolation**: Production cultural and media data must not casually appear in development or test environments. Local development and test environments must rely on synthetic fixtures, sanitized data, or explicitly consent-approved test media. Consent boundaries are strictly preserved across all environments.
3. **Principle of Least Privilege**: Containers, database users, background workers, and API keys possess only the minimum necessary system permissions for their explicit functional duties.
4. **Secure by Default**: All network services listen exclusively on private network interfaces by default. Storage buckets are private by default. Production runs with zero debug flags.
5. **Encrypted Transport**: Ingress and inter-service communications where appropriate utilize encrypted transport using current, secure, appropriately configured protocols. Exact protocol versions, ciphers, and termination implementations belong to deployment implementation.
6. **Observable Services**: Every service emits structured JSON logs, metrics, health signals, and distributed trace correlation IDs (`X-Correlation-ID`). The architecture requires observable services rather than locking in a specific telemetry backend.
7. **Replaceability**: Application processes are stateless. Any FastAPI worker or Next.js container can be terminated and replaced without data loss or downtime.
8. **Failure Isolation**: A crash or memory spike in an asynchronous media processing task (e.g., FFmpeg transcoding) must not impact the responsiveness of the FastAPI API or search retrieval.
9. **Operational Simplicity**: Prioritize robust, well-understood operational patterns over complex, high-overhead orchestration platforms (e.g., Kubernetes).
10. **Cost & Resource Awareness**: The architecture bounds AI usage, limits expensive operations, bounds context size, establishes quotas, and enforces bounded execution for asynchronous background tasks.

---

## Section 3 — Environment Strategy & Data Isolation

Kaivinai defines four strictly decoupled environments:

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                                ENVIRONMENT TOPOLOGY                                    │
├───────────────┬───────────────────────────────┬────────────────────────────────────────┤
│ Environment   │ Infrastructure Profile        │ Data & Cultural Heritage Policy        │
├───────────────┼───────────────────────────────┼────────────────────────────────────────┤
│ **Local Dev** │ Local container composition   │ • Synthetic fixtures & mock media      │
│               │ (Postgres, Redis, Storage)    │ • Mock AI provider adapters            │
│               │ Hot-reload Next.js & FastAPI  │ • ZERO real artisan media              │
├───────────────┼───────────────────────────────┼────────────────────────────────────────┤
│ **Test / CI** │ Ephemeral CI runner containers│ • Deterministic test datasets          │
│               │ Ephemeral Postgres & Redis    │ • Phase 8 golden benchmark sets        │
│               │ Automated teardown on exit    │ • Strict offline / mock AI mode        │
├───────────────┼───────────────────────────────┼────────────────────────────────────────┤
│ **Staging**   │ Managed container environment │ • Sanitized staging dataset            │
│               │ Managed DB & object storage   │ • Consent-approved testing media       │
│               │ Production-mirror topology    │ • Gated external AI test keys          │
├───────────────┼───────────────────────────────┼────────────────────────────────────────┤
│ **Production**│ Hardened managed containers   │ • AUTHORITATIVE SYSTEM OF RECORD       │
│               │ Dedicated PostgreSQL+pgvector │ • Master craft recordings & vault      │
│               │ Protected S3-compatible store │ • Live artisan consent deeds           │
│               │ Strict network boundaries     │ • Full Phase 12 security enforcement   │
└───────────────┴───────────────────────────────┴────────────────────────────────────────┘
```

### Data Isolation & Cultural Protection Invariant
- **Strict Quarantine of Cultural Assets**: Real artisan field recordings, unapproved candidate claims, and sensitive community workshop practices must **never** appear casually in local developer workstations or public CI pipelines.
- **Synthetic Fixture Engine**: Developers utilize synthetically generated craft videos, mock transcripts, and synthetic `KnowledgeClaim` records created for development and automated testing.
- **Preserved Consent Boundaries**: Consent deeds apply universally. If test media is used in staging, it must carry explicit consent documentation authorizing test staging usage.

---

## Section 4 — Local Developer Environment Architecture

### Architectural Invariant
> **"Local development must provide reproducible equivalents for required infrastructure dependencies without exposing production cultural data."**

### Recommended Implementation Approach
Docker Compose, MinIO, hot-reload volumes, and a dedicated seed CLI represent the recommended local development implementation approach:

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                        LOCAL DEVELOPMENT CONTAINER TOPOLOGY                            │
├────────────────────────────────────────────────────────────────────────────────────────┤
│                                                                                        │
│   HOST WORKSTATION                                                                     │
│   ┌────────────────────────────────────────────────────────────────────────────────┐   │
│   │ Developer IDE / Workstation Shell                                              │   │
│   └──────────────────────┬──────────────────────────────────┬──────────────────────┘   │
│                          │ Local Port (Web)                 │ Local Port (API)         │
│                          ▼                                  ▼                          │
│   ┌──────────────────────────────┐        ┌────────────────────────────────────────┐   │
│   │ container: kaivinai-frontend │        │ container: kaivinai-backend            │   │
│   │ Next.js Development Server   │───────▶│ FastAPI Development Server             │   │
│   │ Hot-reload volume mount      │        │ Hot-reload volume mount / ASGI Server  │   │
│   └──────────────────────────────┘        └────┬──────────────┬───────────────┬────┘   │
│                                                │              │               │        │
│                    ┌───────────────────────────┘              │               │        │
│                    ▼                                          ▼               ▼        │
│   ┌──────────────────────────────┐        ┌───────────────────────┐ ┌──────────────┐   │
│   │ container: kaivinai-worker   │        │ container: postgres   │ │container:    │   │
│   │ Celery Background Worker     │───────▶│ PostgreSQL 16+pgvector│ │redis         │   │
│   │ Local media processing       │        │ Standard Port         │ │Redis Broker  │   │
│   └──────────────┬───────────────┘        └───────────────────────┘ └──────────────┘   │
│                  │                                                                     │
│                  ▼                                                                     │
│   ┌──────────────────────────────┐                                                     │
│   │ container: local-storage     │                                                     │
│   │ S3-compatible local store    │                                                     │
│   │ (e.g., MinIO emulation)      │                                                     │
│   └──────────────────────────────┘                                                     │
└────────────────────────────────────────────────────────────────────────────────────────┘
```

1. **One-Command Boot**: All backing services boot via a single declarative composition.
2. **Local Storage Emulation**: An S3-compatible local emulator provides private and staging buckets, eliminating external cloud accounts during local development.
3. **Deterministic Seeding & Reset**: A CLI utility seeds the database with synthetic Kalamkari and Thanjavur craft claims, glossaries, and mock media for immediate local testing.
4. **Mock AI Adapters**: In development mode, Phase 9 capability adapters default to local heuristic or mock responses, preventing accidental cloud API billing while debugging UI flows.

---

## Section 5 — Container Architecture & Service Boundaries

Kaivinai adopts a **disciplined containerization strategy**. Rather than deploying dozens of microservices, the system uses distinct containers strictly where process isolation, scaling characteristics, or system dependencies require it:

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                             CONTAINER ROSTER & RESPONSIBILITIES                        │
├────────────────────┬───────────────────────┬───────────────────────────────────────────┤
│ Service Role       │ Conceptual Base Image │ Primary Runtime Responsibilities          │
├────────────────────┼───────────────────────┼───────────────────────────────────────────┤
│ `kaivinai-web`     │ Node.js Runtime       │ Next.js presentation server. Static asset │
│                    │ (untrusted client)    │ delivery, SSR, client-side hydration.     │
├────────────────────┼───────────────────────┼───────────────────────────────────────────┤
│ `kaivinai-api`     │ Python ASGI Runtime   │ FastAPI authoritative backend gateway.    │
│                    │                       │ Authentication, authorization, retrieval, │
│                    │                       │ grounding firewall, domain endpoints.     │
├────────────────────┼───────────────────────┼───────────────────────────────────────────┤
│ `kaivinai-worker`  │ Python Runtime +      │ Celery asynchronous worker. Media parsing,│
│                    │ media tooling         │ transcoding, speech-to-text, candidate    │
│                    │                       │ proposition extraction, batch evaluation. │
├────────────────────┼───────────────────────┼───────────────────────────────────────────┤
│ `kaivinai-db`      │ PostgreSQL 16 +       │ System of record, relational claims, FTS, │
│                    │ pgvector extension    │ dense vector embeddings, audit trail.     │
├────────────────────┼───────────────────────┼───────────────────────────────────────────┤
│ `kaivinai-redis`   │ In-Memory Key-Value   │ Message broker for Celery; transient      │
│                    │ Engine                │ caching store. (Non-authoritative).       │
├────────────────────┼───────────────────────┼───────────────────────────────────────────┤
│ `kaivinai-storage` │ S3-Compatible Object  │ Master evidence storage, derivatives,     │
│                    │ Store                 │ staging uploads. Private by default.      │
└────────────────────┴───────────────────────┴───────────────────────────────────────────┘
```

### Rationale for Worker / API Separation
- **Failure Containment**: Video transcoding or model extraction spikes can cause memory exhaustion or CPU saturation. Running Celery workers in a distinct execution environment prevents media processing from starving the synchronous FastAPI HTTP gateway.
- **Packaging Isolation**: The worker container requires media binaries (`ffmpeg`, audio codecs) that are completely unnecessary and undesirable in the lightweight HTTP API container.

---

## Section 6 — FastAPI Backend Process & Deployment Architecture

### 6.1 Process Model & Execution
- **ASGI Server**: Production executes FastAPI via an ASGI server with workers managed by an async process supervisor (or multiple container replicas behind a reverse proxy).
- **Worker Concurrency**: Workers scale horizontally based on deployment configuration. Each worker runs an asynchronous event loop, efficiently handling concurrent I/O-bound requests (database queries, Redis checks, external model calls).
- **Graceful Shutdown**: On `SIGTERM`, FastAPI completes in-flight requests within a configurable grace period, terminates database connection pools cleanly, and closes active HTTP client sessions.

### 6.2 Health & Readiness Probes
FastAPI implements standardized, non-leaking health endpoints:
- `GET /health/live`: Basic liveness probe. Verifies process responsiveness; returns `{"status": "alive"}`.
- `GET /health/ready`: Deep readiness probe. Verifies active connectivity to PostgreSQL and Redis. If database connections fail, returns HTTP 503 `{"status": "not_ready"}` without exposing internal database connection strings, versions, or IP addresses.

### 6.3 Connection Management
- **Database Connection Pool**: Bounded connection pool with connection recycling to prevent stale socket leaks. Exact pool size, overflow limits, and timeouts remain deployment configuration.
- **Asynchronous HTTP Client Pool**: An application-wide HTTP client session pool manages external AI provider connections with keep-alive, connection pooling, and strict timeout thresholds.

---

## Section 7 — Next.js Presentation Deployment Architecture

### 7.1 Build & Runtime Strategy
- **Standalone Output**: The Next.js build produces a self-contained runtime bundle, eliminating developer dependencies from the production image and minimizing container size.
- **No Direct Persistence Access**: Next.js has **zero direct connection** to PostgreSQL, Redis, or S3. All data interactions flow exclusively through typed API calls to the FastAPI gateway.
- **Static Asset Delivery**: Static assets and public media icons are served with immutable cache-control headers, routed through a CDN or reverse proxy.

### 7.2 Configuration Injection
- **Public Client Variables**: Only variables explicitly prefixed for client visibility (e.g., `NEXT_PUBLIC_API_URL`) are bundled into client JavaScript.
- **Server Runtime Variables**: Server-side rendering configuration (e.g., internal FastAPI gateway URL) is injected via container environment variables at runtime, never compiled into client bundles.

---

## Section 8 — PostgreSQL + pgvector Operational Architecture

PostgreSQL 16 with the `pgvector` extension is the authoritative **System of Record** for Kaivinai.

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                        POSTGRESQL OPERATIONAL ARCHITECTURE                             │
├────────────────────────────────────────────────────────────────────────────────────────┤
│                                                                                        │
│   APPLICATION CONNECTION POOL                                                          │
│   FastAPI Gateway (Least-privilege role - SELECT, INSERT, UPDATE, soft-DELETE)         │
│                                │                                                       │
│                                ▼                                                       │
│   POSTGRESQL 16 ENGINE (SYSTEM OF RECORD)                                              │
│   ┌────────────────────────────────────────────────────────────────────────────────┐   │
│   │ RELATIONAL SCHEMA (Locked Phase 3 Structures - Zero Schema Modifications)      │   │
│   │ • users, craft_traditions, media_assets, evidence_anchors                      │   │
│   │ • knowledge_claims, consent_records, claim_relationships                       │   │
│   ├────────────────────────────────────────────────────────────────────────────────┤   │
│   │ VECTOR INDEXES (pgvector - HNSW Strategy)                                      │   │
│   │ • Vector index configuration selected and validated through Phase 8 retrieval │   │
│   │   evaluation and workload benchmarking                                         │   │
│   ├────────────────────────────────────────────────────────────────────────────────┤   │
│   │ FULL-TEXT SEARCH INDEXES                                                       │   │
│   │ • GIN indexes on vernacular Tamil & English tsvector columns                   │   │
│   ├────────────────────────────────────────────────────────────────────────────────┤   │
│   │ GOVERNANCE & AUDIT REPOSITORY                                                  │   │
│   │ • governance_audit_log (Append-only immutable record)                          │   │
│   └────────────────────────────────────────────────────────────────────────────────┘   │
│                                │                                                       │
│                                ▼                                                       │
│   AUTOMATED BACKUP & MAINTENANCE ENGINE                                                │
│   • Automated encrypted snapshots and point-in-time recovery capabilities              │
│   • Autovacuum maintenance for claim updates and vector indexing                       │
└────────────────────────────────────────────────────────────────────────────────────────┘
```

### 8.1 Vector & Full-Text Search Indexing Operations
- **Vector Index Configuration**: **Vector index configuration is selected and validated through Phase 8 retrieval evaluation and workload benchmarking.** The infrastructure architecture identifies HNSW as a supported index strategy without fixing its parameters (such as `m`, `ef_construction`, or distance metrics) in Phase 13.
- **Autovacuum Optimization**: Vector tables and high-frequency audit logs receive tuned autovacuum settings to prevent table bloat and maintain fast index scans. Exact tuning parameters remain configuration decisions.
- **Zero Schema Modifications**: Phase 13 introduces zero migrations, new tables, or DDL modifications. Phase 3 remains the sole schema authority.

---

## Section 9 — Redis Infrastructure & In-Memory Operations

Redis operates in a dedicated, private-network container fulfilling three distinct roles:
1. **Celery Task Broker**: Message transport for asynchronous background jobs.
2. **Celery Result Backend**: Transient storage for asynchronous job statuses (`TaskResult`) with automatic TTL expiration.
3. **Scope-Partitioned Transient Cache**: Caching frequent, computationally expensive public retrieval queries and vernacular glossary lookups, strictly partitioned by authorization scope as mandated in Phase 12.

### Redis Operational Invariants & Durability
- **Non-Authoritative Role**: Redis is strictly a cache and transient broker. It is **never the system of record** for craft knowledge, consent deeds, or claims.
- **Separation of Task Durability vs. Cache Eviction**:
  - Celery task durability and message reliability rely on Celery task delivery semantics (e.g., task acknowledgment, persistent task state, durable application status tracking in PostgreSQL) and durable application state—**not** an assumption that a particular Redis eviction policy (such as `volatile-lru`) protects active messages.
  - Redis cache eviction configuration remains an implementation/configuration-specific decision.
  - If Redis failure or eviction occurs, task recovery must rely on Celery/task semantics and durable application state (`ExtractionRun` in PostgreSQL), not transient Redis state.

---

## Section 10 — Celery Asynchronous Worker Architecture

Celery background workers handle all high-latency, compute-heavy, and asynchronous operations:

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                        CELERY WORKER QUEUE TOPOLOGY                                    │
├────────────────────┬───────────────────────┬───────────────────────────────────────────┤
│ Queue Name         │ Workload Profile      │ Concurrency & Resource Strategy           │
├────────────────────┼───────────────────────┼───────────────────────────────────────────┤
│ `media_transcode`  │ CPU / Disk Intensive  │ Bounded concurrency. Handles video        │
│                    │ (FFmpeg, audio split) │ normalization and keyframes in /tmp.      │
├────────────────────┼───────────────────────┼───────────────────────────────────────────┤
│ `ai_extraction`    │ I/O / Network Bound   │ Bounded concurrency. Handles ASR,         │
│                    │ (API calls, chunking) │ proposition extraction, and embeddings.   │
├────────────────────┼───────────────────────┼───────────────────────────────────────────┤
│ `eval_offline`     │ Batch Compute         │ Isolated concurrency. Handles Phase 8     │
│                    │ (Benchmark runs)      │ evaluation runs without live queue impact.│
└────────────────────┴───────────────────────┴───────────────────────────────────────────┘
```

### Worker Invariants & Failure Handling
- **Idempotency**: All background tasks (e.g., `process_media_upload`, `extract_candidate_claims`) are idempotent. If a worker terminates mid-task and the message is redelivered, the task checks existing relational state (`ExtractionRun`) before re-executing.
- **Cooperative Cancellation**: Workers periodically check task cancellation flags (e.g., if an artisan revokes consent while media is processing) to abort execution immediately.
- **Exponential Backoff**: Transient network errors to external model APIs use exponential backoff with jitter and a configurable retry cap. Tasks that exhaust retries transition to `FAILED` status and log to the dead-letter queue.
- **Resource Bounds**: Worker concurrency, CPU/memory limits, and task timeouts are configuration parameters derived from benchmarking and infrastructure testing.

---

## Section 11 — Object Storage Architecture

Kaivinai utilizes **S3-compatible object storage** (local emulation in dev; managed object storage in staging/production).

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                              OBJECT STORAGE NAMESPACES                                 │
├───────────────────────┬────────────────────────────────────────────────────────────────┤
│ Bucket / Prefix       │ Content & Security Profile                                     │
├───────────────────────┼────────────────────────────────────────────────────────────────┤
│ `staging/`            │ Ephemeral upload staging. Direct upload target via pre-signed  │
│                       │ PUT URLs. Configurable lifecycle management deletion rules.    │
├───────────────────────┼────────────────────────────────────────────────────────────────┤
│ `master-vault/`       │ Protected master evidence storage with controls preventing     │
│                       │ unauthorized modification or deletion. Access strictly         │
│                       │ mediated via time-limited pre-signed GET URLs.                 │
├───────────────────────┼────────────────────────────────────────────────────────────────┤
│ `derivatives/`        │ Normalized MP4 videos, HLS segments, extracted audio WAVs,     │
│                       │ and keyframe images. Private by default.                       │
├───────────────────────┼────────────────────────────────────────────────────────────────┤
│ `evaluation/`         │ Immutable Phase 8 golden evaluation datasets, benchmark runs,   │
│                       │ and offline test fixtures. Accessible only to eval harness.    │
└───────────────────────┴────────────────────────────────────────────────────────────────┘
```

### Storage Protection & Access Controls
- **Protected Master Evidence Storage**: The `master-vault/` prefix houses canonical master recordings with controls preventing unauthorized modification or deletion. The architecture may use object versioning, immutability controls, retention controls, access restrictions, or other appropriate storage mechanisms. **WORM is not locked as an architectural requirement.**
- **Zero Public Access**: Public read access is blocked at the bucket and account level.
- **Opaque Token Resolution**: The frontend never receives direct storage paths. It receives opaque evidence tokens (`evidence_ref`), which FastAPI resolves to short-lived pre-signed URLs only after validating caller authorization and consent state.
- **Presigned URL TTL**: Time-to-live for pre-signed URLs is a configuration parameter. Example values (e.g., 60 seconds for streaming, 15 minutes for upload) are non-normative configuration choices, not recommended production defaults.
- **Lifecycle Management**: Storage lifecycle management is an architectural requirement. Exact deletion intervals for staging remain configurable based on consent, upload verification, operational needs, storage cost, and security policy.

---

## Section 12 — Media Processing Pipeline & Worker Isolation

Because media processing involves parsing untrusted video and audio binaries, processing is strictly quarantined:
1. **Isolated Ephemeral Scratch Space**: Each transcoding worker writes to an isolated ephemeral scratch volume.
2. **Parser Sandboxing**: Media extraction tools execute with non-root user privileges, bounded CPU execution limits, memory caps, and bounded timeouts. Exact resource caps and timeout thresholds are configuration values derived from benchmarking and infrastructure testing.
3. **Deterministic Cleanup**: On task completion (whether successful or failed), a `finally` block purges all local temporary media files immediately to prevent disk exhaustion.
4. **Deferred GPU Requirement**: Video normalization and frame extraction run efficiently on multi-core CPUs. GPU acceleration is deferred until production workloads and model requirements justify the operational expense.

---

## Section 13 — AI Provider Connectivity & Egress Architecture

FastAPI communicates with external AI model providers through the Phase 9 capability abstraction layer:

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                        AI PROVIDER EGRESS ARCHITECTURE                                 │
├────────────────────────────────────────────────────────────────────────────────────────┤
│                                                                                        │
│   FASTAPI APPLICATION WORKER                                                           │
│   ┌────────────────────────────────────────────────────────────────────────────────┐   │
│   │ 1. Phase 12 Security Gate: Verify Consent Scope + Usage Rights                 │   │
│   │ 2. Phase 12 Provider Eligibility Verification                                  │   │
│   │ 3. Phase 9 Model Capability Adapter (Decoupled Wire Format)                    │   │
│   └───────────────────────────────────────┬────────────────────────────────────────┘   │
│                                           │ Encrypted Egress Transport                 │
│                                           ▼                                            │
│   ┌────────────────────────────────────────────────────────────────────────────────┐   │
│   │ EGRESS BOUNDARY & PAYLOAD SANITIZATION                                         │   │
│   │ • Outbound traffic restricted to verified AI provider endpoints               │   │
│   │ • Payload minimization: redact sensitive data unneeded for the model task      │   │
│   │ • CRITICAL: Preserve all evidence necessary for Phase 6 grounding validation   │   │
│   └───────────────────────────────────────┬────────────────────────────────────────┘   │
│                                           │                                            │
│                                           ▼                                            │
│   ┌────────────────────────────────────────────────────────────────────────────────┐   │
│   │ ELIGIBLE AI PROVIDER (Managed LLM / ASR / Embeddings)                          │   │
│   │ • Satisfies consent, privacy, security, retention, and regional criteria       │   │
│   └────────────────────────────────────────────────────────────────────────────────┘   │
└────────────────────────────────────────────────────────────────────────────────────────┘
```

### 13.1 Provider Eligibility Principle
> **"External AI processing is permitted only when the selected provider and processing pathway satisfy the applicable consent, usage-rights, privacy, security, retention, regional, and data-processing requirements for that workload."**

Zero data retention (ZDR) and zero-training restrictions are not universal architectural invariants; provider-specific restrictions remain policy and configuration decisions.

### 13.2 Outbound AI Payload Sanitization
Security filtering must **not** remove information necessary for Phase 6 grounding. The outbound processing boundary must preserve, where applicable:
- proposition-supporting evidence excerpts
- source attribution
- timestamps and segment intervals
- vernacular terminology
- modality markers
- scope attributes
- provenance identifiers needed for downstream validation.

Sensitive information that is not required for the authorized model operation (e.g., contributor personal contact details, unrelated administrative metadata) should be minimized or redacted. Security sanitization must never silently weaken grounding.

### 13.3 Provider Failure Classification
> **"External provider failures must be classified according to the Phase 6 failure taxonomy. The system must fail safely and may produce a domain abstention where appropriate, but provider unavailability must not be misclassified as a grounding-validation failure."**

Technical outages, rate limits, network partitions, and timeouts are technical provider failures, completely distinct from domain validation failures (`GENERATION_VALIDATION_FAILURE`) and domain abstentions.

---

## Section 14 — Model Artifact Management (Local / Open-Weight Models)

Where local open-weight models (e.g., Whisper, BGE, or local embedding models) are utilized:
1. **Immutable Checkpoint Storage**: Model weights are stored in a dedicated read-only model cache volume.
2. **Integrity Verification**: Checkpoints are verified against published SHA-256 cryptographic checksums before loading into memory.
3. **Safe Serialization Formats**: Only safe model serialization formats (e.g., `safetensors`) are permitted. Arbitrary code execution formats (such as unvalidated Python pickles) are strictly forbidden.
4. **Read-Only Model Mounts**: Production model cache volumes are mounted with read-only permissions into worker containers.

---

## Section 15 — Network Architecture & Boundary Security

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                              LOGICAL NETWORK ZONES                                     │
├────────────────────────────────────────────────────────────────────────────────────────┤
│                                                                                        │
│   PUBLIC INGRESS ZONE                                                                  │
│   • Reverse Proxy / Load Balancer with Encrypted Transport                             │
│   • DDoS Mitigation, Rate Limiting, Host Routing                                       │
│   • Routes presentation traffic to Next.js; routes `/api/*` and `/v1/*` to FastAPI     │
│                                                                                        │
│   ═════════════════════════ APPLICATION ZONE (PRIVATE) ═══════════════════════════════ │
│                                                                                        │
│   APPLICATION SERVICES                                                                 │
│   • Next.js Container (`kaivinai-web`)                                                 │
│   • FastAPI Container (`kaivinai-api`)                                                 │
│   • Background Worker Containers (`kaivinai-worker`)                                   │
│                                                                                        │
│   ═════════════════════════ DATA ZONE (PRIVATE SUBNET) ═══════════════════════════════ │
│                                                                                        │
│   PERSISTENCE & STORAGE (NO PUBLIC INGRESS)                                            │
│   • PostgreSQL Engine (accessible ONLY from backend and workers)                       │
│   • Redis Message Broker (accessible ONLY from backend and workers)                    │
│   • S3 Object Storage (accessible ONLY via presigned URLs / backend)                   │
│                                                                                        │
│   ═════════════════════════ EGRESS SECURITY GATEWAY ══════════════════════════════════ │
│                                                                                        │
│   OUTBOUND EGRESS (ENCRYPTED ONLY)                                                     │
│   • Controlled outbound traffic to approved, eligible AI provider endpoints            │
│                                                                                        │
└────────────────────────────────────────────────────────────────────────────────────────┘
```

- **Zero Public Persistence Exposure**: PostgreSQL and Redis have **no public IP addresses** and expose zero ports to the public internet.
- **Encrypted Transport**: Ingress and internal transit utilize encrypted transport using current, secure, appropriately configured protocols.

---

## Section 16 — Secrets Management Strategy

### 16.1 Evaluation of Secrets Management Approaches
- **Plain Text in Git / Code**: *Strictly Prohibited.*
- **Local Development Environment Files**: *Acceptable for Local Development.* Excluded from git via `.gitignore`; template provided via `.env.example`.
- **Environment Variable Injection via Deployment Platform**: *Recommended for Initial Deployment.* Managed platforms inject encrypted secrets directly into the container process environment at runtime.
- **Dedicated Enterprise Secrets Manager (e.g., Vault, Cloud KMS)**: *Deferred.* Evaluated for future scale; introduces operational complexity for initial deployment.

### 16.2 Production Secrets Policy
- Production secrets (`POSTGRES_PASSWORD`, `REDIS_PASSWORD`, `JWT_SECRET_KEY`, `AI_PROVIDER_API_KEYS`, `S3_SECRET_KEY`) are managed via the deployment platform's encrypted secret store and injected as runtime environment variables.
- Secret rotation is supported through parallel key validation (e.g., supporting current and previous JWT signing keys during rotation).

---

## Section 17 — Configuration Management Strategy

Kaivinai separates **configuration** (non-sensitive operational flags) from **secrets** (cryptographic credentials):
- **Locked Capabilities**:
  - Strongly typed configuration validation at boot.
  - Fail-fast configuration validation (missing or malformed required variables abort startup immediately).
  - Explicit configuration hierarchy (code defaults $\to$ environment overrides $\to$ runtime container variables).
- **Tooling Classification**: Specific libraries (such as Pydantic Settings) are **implementation-specific** choices that fulfill the locked configuration validation capability.

---

## Section 18 — Observability Architecture

Observability implements the requirements of Phase 10 and Phase 12 without invasive surveillance:

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                             OBSERVABILITY PILLARS                                      │
├────────────────────┬───────────────────────────────────────────────────────────────────┤
│ Pillar             │ Architectural Requirement                                         │
├────────────────────┼───────────────────────────────────────────────────────────────────┤
│ **Structured Logs**│ JSON-formatted stdout logs emitted by FastAPI and Celery.         │
│                    │ Every log line includes `timestamp`, `level`, `service`,          │
│                    │ `correlation_id`, and event context without sensitive data.       │
├────────────────────┼───────────────────────────────────────────────────────────────────┤
│ **Metrics**        │ Observable metrics tracking HTTP request rates, latency           │
│                    │ histograms, Celery queue depth, database pool utilization, and    │
│                    │ grounding failure rates.                                          │
├────────────────────┼───────────────────────────────────────────────────────────────────┤
│ **Correlation IDs**│ Propagated `X-Correlation-ID` header injected at gateway ingress,  │
│                    │ carried across Celery task metadata and database query traces.    │
├────────────────────┼───────────────────────────────────────────────────────────────────┤
│ **Audit Streams**  │ Relational, append-only `governance_audit_log` in PostgreSQL,      │
│                    │ separated from transient operational logs.                        │
└────────────────────┴───────────────────────────────────────────────────────────────────┘
```

- **Tooling Independence**: The architecture requires **observable services**, not a specific vendor or telemetry tool (such as Prometheus, Grafana, or Datadog). Specific telemetry backends are implementation-specific.
- **Prohibited Log Contents Invariant**: Logs must **never** record passwords, master storage credentials, raw restricted cultural formulas, or contributor personal contact details.

---

## Section 19 — Operational Logging Architecture

Operational logs use a structured JSON schema:

```json
{
  "timestamp": "2026-10-08T01:15:00.123Z",
  "level": "INFO",
  "service": "kaivinai-api",
  "correlation_id": "corr_8f9a2b1c-3d4e-5f6a",
  "actor_role": "LEARNER",
  "endpoint": "/v1/qa/grounded",
  "status_code": 200,
  "duration_ms": 342,
  "grounding_status": "ENTAILED",
  "message": "Grounded Q&A request successfully validated and emitted"
}
```

- **Dual-Stream Separation**: Operational telemetry (performance, errors, debug traces) is directed to standard stdout/stderr and collected by log aggregators. Governance audit events (consent deed mutations, canonical claim promotions) are written relationally to PostgreSQL.

---

## Section 20 — Monitoring, Telemetry & Actionable Alerting

The platform defines focused, actionable operational alerts:

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                              ACTIONABLE OPERATIONAL ALERTS                             │
├────────────────────┬─────────────────────────────┬─────────────────────────────────────┤
│ Alert Condition    │ Conceptual Detection Metric │ Operational Meaning & Action        │
├────────────────────┼─────────────────────────────┼─────────────────────────────────────┤
│ **API Outage**     │ Elevated HTTP 5xx rate      │ Application error or crash.         │
│                    │                             │ Inspect logs, check database health.│
├────────────────────┼─────────────────────────────┼─────────────────────────────────────┤
│ **DB Exhaustion**  │ Connection pool saturation  │ Potential connection leak or spike. │
│                    │                             │ Scale pool, inspect queries.        │
├────────────────────┼─────────────────────────────┼─────────────────────────────────────┤
│ **Worker Backlog** │ Sustained queue depth       │ Media workers failing or overloaded.│
│                    │                             │ Scale workers, inspect worker logs. │
├────────────────────┼─────────────────────────────┼─────────────────────────────────────┤
│ **Grounding Spike**│ Elevated validation failure │ Prompt injection anomaly or model   │
│                    │ rate                        │ hallucination drift.                │
├────────────────────┼─────────────────────────────┼─────────────────────────────────────┤
│ **Storage Error**  │ Elevated S3 error rate      │ Object storage unreachable or full. │
│                    │                             │ Check credentials & quota.          │
└────────────────────┴─────────────────────────────┴─────────────────────────────────────┘
```

---

## Section 21 — Backup Architecture

### Locked Backup Requirements
1. **Automated Backups**: Backups of PostgreSQL relational data and object storage must execute automatically without manual operator intervention.
2. **Protected Backup Access**: Backup storage credentials must be isolated from application runtime credentials; application containers cannot delete their own historical backups.
3. **Encrypted Backups**: Backups must be encrypted in transit and at rest with independently managed encryption keys.
4. **Restore Testing**: Regular, automated or documented restore testing must validate snapshot integrity.
5. **Documented Recovery Procedures**: Recovery runbooks must be documented and maintained.
6. **Recovery Objectives Defined Prior to Production**: Concrete recovery objectives (RPO and RTO) must be formally defined prior to production deployment based on actual risk, workload, and cost.

Exact backup frequency, retention periods, snapshot intervals, RPO targets, and RTO targets remain configuration and deployment decisions informed by risk and cost.

---

## Section 22 — Disaster Recovery & Consent-Reconciling Restoration

### 22.1 Restoration Order
To maintain relational and operational integrity, recovery proceeds in strict sequential order:
1. **Infrastructure & Network Baseline**: Deploy clean container environments and private networking.
2. **Object Storage Restoration**: Restore master media buckets from storage snapshots.
3. **PostgreSQL Database Restoration**: Restore database schema and data from the latest validated backup snapshot.
4. **Post-Restore Consent Reconciliation**: Execute reconciliation against authoritative governance state.
5. **Broker & Worker Boot**: Start Redis, launch Celery workers, verify queue readiness.
6. **Backend Gateway Boot**: Start FastAPI API instances; verify `/health/ready`.
7. **Frontend Presentation Boot**: Start Next.js; re-enable public traffic routing.

### 22.2 Post-Restore Consent Reconciliation Invariant
> **"Restoration must not silently re-enable access to knowledge whose current governance/consent state no longer permits access."**

- **Conceptual Reconciliation**: Following restoration from a historical backup snapshot, the system must reconcile state against the authoritative governance state available to the restored environment, re-applying any consent revocations, deletions, or scope restrictions that occurred after the snapshot timestamp.
- **No Secondary System of Record**: The architecture does not invent a second system of record or assume a detached immutable audit store unless explicitly designed. If an external durable audit or governance source is required to achieve post-restore reconciliation, that is classified as an infrastructure design decision to be evaluated.

---

## Section 23 — Deployment Strategy Evaluation & Tradeoff Analysis

```
┌──────────────────────────────────────────────────────────────────────────────────────────┐
│                         DEPLOYMENT STRATEGY TRADEOFF MATRIX                              │
├──────────────────────┬─────────────┬─────────────┬──────────────┬─────────────┬──────────┤
│ Deployment Strategy  │ Engineering │ Monthly     │ Reliability  │ Student Team│ Scal-    │
│                      │ Complexity  │ Cost        │ & Uptime     │ Viability   │ ability  │
├──────────────────────┼─────────────┼─────────────┼──────────────┼─────────────┼──────────┤
│ **1. Kubernetes      │ High        │ High        │ Very High    │ Low         │ Very High│
│    (EKS / GKE)**     │ (Overhead)  │ (Cluster)   │ (Enterprise) │ (Complex)   │          │
├──────────────────────┼─────────────┼─────────────┼──────────────┼─────────────┼──────────┤
│ **2. Managed         │ Low-Medium  │ Moderate    │ Very High    │ High        │ High     │
│    Container Platform│ (Minimal    │ (Pay-for-   │ (Managed     │ (Recommended│ (Auto-   │
│    + Managed DB**    │ ops)        │ use)        │ platform)    │ path)       │ scales)  │
├──────────────────────┼─────────────┼─────────────┼──────────────┼─────────────┼──────────┤
│ **3. VM / Container  │ Low         │ Low         │ Moderate     │ High        │ Moderate │
│    Deployment**      │ (Familiar)  │ (Predict-   │ (Single/few  │ (Viable for │ (Vertical│
│                      │             │ able VPS)   │ nodes)       │ staging)    │ / manual)│
├──────────────────────┼─────────────┼─────────────┼──────────────┼─────────────┼──────────┤
│ **4. Hybrid /        │ Medium      │ Variable    │ High         │ Moderate    │ High     │
│    Serverless /      │ (Mixed      │ (Execution  │ (Platform-   │ (Viable for │ (Compo-  │
│    Container**       │ runtimes)   │ based)      │ managed)     │ lightweight)│ nents)   │
└──────────────────────┴─────────────┴─────────────┴──────────────┴─────────────┴──────────┘
```

### 23.1 Evaluation of Alternatives
- **Kubernetes**: Deferred. Introduces substantial operational overhead (manifests, ingress, CNI, storage classes, cert-managers) without commensurate benefit for a modular monolith.
- **Serverless Evaluation**: Serverless is not categorically rejected. The actual requirement is that **long-running, resource-intensive media processing requires an execution environment appropriate for sustained workloads and configurable resource limits.** A hybrid architecture may utilize serverless or container platforms for suitable lightweight components while dedicated worker environments handle expensive media processing.
- **Architectural Decision**:
  > **"Initial deployment should prefer a managed container platform with managed PostgreSQL and managed supporting services, minimizing operational overhead while preserving container portability."**
  Specific hosting provider selection (e.g., Cloud Run, Render, Railway, AWS ECS, or a managed VPS) remains **implementation-specific**.

---

## Section 24 — Continuous Integration & Continuous Delivery (CI/CD)

The delivery pipeline enforces automated quality and security gates before release:

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                                  CI/CD PIPELINE STAGES                                 │
├────────────────────────────────────────────────────────────────────────────────────────┤
│                                                                                        │
│   STAGE 1: STATIC ANALYSIS & TYPE CHECKING                                             │
│   • Python static analysis & strict type checking                                      │
│   • TypeScript linting, formatting & strict type checking                              │
│                                           │                                            │
│                                           ▼                                            │
│   STAGE 2: AUTOMATED TESTING                                                           │
│   • Backend unit, integration & contract tests                                         │
│   • Frontend component & presentation tests                                            │
│   • API contract verification against Phase 10 schemas                                 │
│                                           │                                            │
│                                           ▼                                            │
│   STAGE 3: SECURITY & DEPENDENCY SCANNING                                              │
│   • Automated vulnerability and dependency scanning                                    │
│   • Static application security testing (SAST)                                         │
│   • Phase 12 governance regression verification (artisan non-override, etc.)           │
│                                           │                                            │
│                                           ▼                                            │
│   STAGE 4: CONTAINER BUILD & IMAGE ATTESTATION                                         │
│   • Build lightweight standalone frontend and backend container images                 │
│   • Verify zero secret leakage into container layers                                   │
│                                           │                                            │
│                                           ▼                                            │
│   STAGE 5: MIGRATION VALIDATION                                                        │
│   • Migration dry-run against ephemeral database container                             │
│   • Verify zero unexpected DDL changes (Enforces Locked Phase 3 Schema)                │
│                                           │                                            │
│                                           ▼                                            │
│   STAGE 6: DEPLOYMENT & HEALTH VERIFICATION                                            │
│   • Rolling restart of container services                                              │
│   • Automated readiness check (`GET /health/ready`) before routing live traffic        │
│                                                                                        │
└────────────────────────────────────────────────────────────────────────────────────────┘
```

- **Tooling Classification**: Specific tools (Ruff, Black, Mypy, Vitest, Bandit, pip-audit, npm audit) are **implementation-specific** choices that fulfill the locked capabilities of static analysis, type checking, security scanning, and automated testing.

---

## Section 25 — Database Migration Operational Strategy

Although the Phase 3 schema is locked and Phase 13 introduces **zero schema changes**, operational migration discipline requires:
1. **Explicit Migration Ownership**: Migration scripts live in version control under backend repository ownership.
2. **Review & Approvals**: Migrations cannot execute ad-hoc on container startup in production. Migrations require explicit review, testing in staging, and controlled execution as a dedicated pre-deployment step.
3. **Forward-Compatible Migrations**: Schema updates must be additive and forward-compatible where appropriate, allowing old and new container versions to operate concurrently during rolling updates.
4. **Pre-Migration Snapshot**: Staging and production databases must complete a validated snapshot immediately prior to applying schema migrations.
5. **Tooling Classification**: Migration management tools (such as Alembic) are **implementation-specific** selections that satisfy the locked migration operational capabilities.

---

## Section 26 — Release Management & Independent Versioning

Aligning with Phase 9 and Phase 10, Kaivinai maintains **independent release versioning boundaries**:
- **API Version**: Locked to external contract versioning (`/v1`). Decoupled from internal code refactors.
- **Backend Application Release**: Semantic versioning reflecting FastAPI domain logic and retrieval updates.
- **Frontend Release**: Semantic versioning reflecting UI, presentation, and localization enhancements.
- **Model / Capability Adapters**: Checkpoint tags and prompt template identifiers tracked independently in evaluation telemetry.

---

## Section 27 — Infrastructure Failure Modes & Operational Resilience

The infrastructure must fail safely without compromising data integrity, cultural sovereignty, or epistemic truth:

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                              INFRASTRUCTURE FAILURE MATRIX                             │
├──────────────────────┬─────────────────────────────────────────────────────────────────┤
│ Failure Mode         │ System Response & Invariants                                    │
├──────────────────────┼─────────────────────────────────────────────────────────────────┤
│ **PostgreSQL         │ System fails closed for all stateful and authenticated flows.   │
│   Unavailable**      │ Readiness probe returns 503 `not_ready`. No false claims or     │
│                      │ ungrounded answers are generated. Zero data loss.               │
├──────────────────────┼─────────────────────────────────────────────────────────────────┤
│ **Redis              │ Celery workers pause message consumption gracefully. Transient   │
│   Unavailable**      │ caches are bypassed directly to PostgreSQL. Active tasks resume │
│                      │ from durable relational state upon Redis recovery.              │
├──────────────────────┼─────────────────────────────────────────────────────────────────┤
│ **Object Storage     │ Media uploads and hydration pause gracefully. Requests for      │
│   Unavailable**      │ presigned URLs return bounded 503 errors. Metadata in PostgreSQL│
│                      │ remains consistent.                                             │
├──────────────────────┼─────────────────────────────────────────────────────────────────┤
│ **Celery Worker      │ FastAPI gateway remains completely responsive. Pending jobs     │
│   Crash / Outage**   │ remain durable in the broker queue. Tasks re-dispatch           │
│                      │ idempotently based on `ExtractionRun` tracking upon recovery.   │
├──────────────────────┼─────────────────────────────────────────────────────────────────┤
│ **External AI        │ Handled via Phase 6 failure taxonomy. Circuit breakers trip;   │
│   Provider Outage**  │ Grounded Q&A produces safe domain abstention. Outage is NEVER   │
│                      │ misclassified as a grounding validation failure.                │
├──────────────────────┼─────────────────────────────────────────────────────────────────┤
│ **Network            │ Network-partitioned services fail closed. No split-brain writes │
│   Partition**        │ are permitted. Requests timeout cleanly with correlation IDs.   │
├──────────────────────┼─────────────────────────────────────────────────────────────────┤
│ **Cache              │ Cache is non-authoritative; stale entries are purged or         │
│   Inconsistency**    │ bypassed to PostgreSQL system of record. Zero unauthorized      │
│                      │ disclosure across consent boundaries.                           │
└──────────────────────┴─────────────────────────────────────────────────────────────────┘
```

> **Core Resilience Invariant**: Infrastructure failure must **never** create false knowledge, unauthorized access, silent data loss, or incorrect consent state.

---

## Section 28 — Performance, Concurrency & Scaling Strategy

### 28.1 Resource Allocation & Scaling Capabilities
- **Empirical Resource Allocation**:
  > **"Initial resource allocation and replica counts are determined from Phase 8 benchmarks, expected workload, deployment constraints, and cost."**
  The architecture does not establish rigid, unmeasured capacity guarantees (such as predetermined replica counts, vCPUs, or memory sizes).
- **Horizontal Scaling Capability**: The FastAPI gateway and Celery worker pools possess the architectural capability to scale horizontally behind a load balancer or across queue partitions.
- **Vertical Scaling Capability**: The PostgreSQL system of record, Redis broker, and worker runtimes support vertical scaling as workload demands increase.

---

## Section 29 — Cost Controls & Resource Abuse Bounds

To guarantee sustainable operations for a student-built cultural heritage project, the platform enforces architectural cost principles:
1. **Bounded AI Usage**: External AI model interactions must be bounded by budgets, quotas, and circuit breakers.
2. **Bounded Expensive Operations**: Media ingestion, video transcoding, and candidate extraction must be rate-limited and concurrency-bounded.
3. **Bounded Context Size**: Grounded Q&A input query lengths and retrieval candidate counts are bounded to control external token costs. (Phase 5 retrieval candidate semantics remain preserved).
4. **Bounded Asynchronous Execution**: Asynchronous processing tasks must enforce resource limits and execution timeouts.
5. **Storage Lifecycle Management**: Ephemeral upload staging enforces automated lifecycle deletion to avoid unbounded storage accumulation.

Exact numeric limits (such as character caps, candidate counts, timeout seconds, and daily spend limits) are **configuration and evaluation decisions**, not rigid architectural invariants.

---

## Section 30 — Data Lifecycle Operations & Governance Mapping

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                        DATA LIFECYCLE INFRASTRUCTURE MAPPING                           │
├────────────────────┬───────────────────────────────────────────────────────────────────┤
│ Lifecycle Stage    │ Infrastructure Realization                                        │
├────────────────────┼───────────────────────────────────────────────────────────────────┤
│ **1. Ingestion**   │ Upload to `staging/` $\to$ Worker validation $\to$ Promote to     │
│                    │ protected `master-vault/`.                                        │
├────────────────────┼───────────────────────────────────────────────────────────────────┤
│ **2. Derivation**  │ Transcripts, keyframes, propositions, and dense vector embeddings │
│                    │ generated $\to$ stored in PostgreSQL & `derivatives/` prefix.     │
├────────────────────┼───────────────────────────────────────────────────────────────────┤
│ **3. Serving**     │ Grounded Q&A via FastAPI $\to$ Presigned URLs generated for media. │
├────────────────────┼───────────────────────────────────────────────────────────────────┤
│ **4. Caching**     │ Scope-partitioned query caching in Redis with TTL expiration.     │
├────────────────────┼───────────────────────────────────────────────────────────────────┤
│ **5. Revocation**  │ Consent deed updated in DB $\to$ Redis cache purged $\to$         │
│                    │ Retrieval eligibility revoked $\to$ Presigned URLs neutralized.   │
├────────────────────┼───────────────────────────────────────────────────────────────────┤
│ **6. Archival**    │ Historical audit records retained permanently in PostgreSQL.      │
└────────────────────┴───────────────────────────────────────────────────────────────────┘
```

---

## Section 31 — Infrastructure Realization of Phase 12 Security

### 31.1 Locked Security Capabilities
- **Private Data Services**: Database, broker, and storage services isolated on non-routable private networks.
- **Principle of Least Privilege**: Containers, database roles, and background workers operate with minimal necessary privileges.
- **Non-Root Container Execution**: Application and worker containers execute as unprivileged, non-root users.
- **Controlled Ingress and Egress**: Ingress is restricted to reverse proxies; outbound egress is restricted to approved, eligible external endpoints.
- **Secrets Isolation**: Secrets are injected at runtime via platform secret stores; zero secrets in source code or frontend client bundles.
- **Encrypted Transport**: Ingress and inter-service communications utilize encrypted transport using current, secure, appropriately configured protocols.
- **Protected Storage**: Master evidence is protected against unauthorized modification or deletion.
- **Worker Isolation**: Media parsing executes in isolated scratch volumes with bounded execution limits.

### 31.2 Implementation-Specific Parameters
Exact system user IDs (UIDs), filesystem mount flags, network implementation products, firewall vendors, and container runtime engines are implementation-specific details.

---

## Section 32 — Multi-Environment Data & Testing Policy

- **Production Data Quarantine**: Real artisan videos, sacred community formulas, and private contact details are quarantined exclusively to the production environment.
- **Staging Data**: Staging utilizes synthetic data or explicitly authorized, consent-approved demonstration media.
- **Local Development Data**: Exclusively synthetic fixtures generated via deterministic seed scripts. Real personal media is strictly forbidden on developer workstations.

---

## Section 33 — Test Infrastructure & Evaluation Isolation

- **Ephemeral Test Runtimes**: CI pipelines execute tests against ephemeral containerized PostgreSQL and Redis instances that are destroyed upon test completion.
- **Phase 8 Evaluation Isolation**: Offline evaluation benchmark datasets are stored in a dedicated `evaluation/` storage namespace and executed in an isolated worker queue (`eval_offline`), preventing benchmark test runs from contaminating production retrieval metrics.

---

## Section 34 — Health, Readiness & Liveness Architecture

- **Liveness Probes**: Fast HTTP ping (`GET /health/live`) verifying process responsiveness. Failing liveness triggers container recreation.
- **Readiness Probes**: Dependency-aware check (`GET /health/ready`) validating active connections to PostgreSQL and Redis. Failing readiness removes the container from the load balancer rotation without killing the process.
- **No Information Leakage**: Health endpoints return generic JSON payloads; internal database version numbers, hostnames, and IP addresses are strictly suppressed.

---

## Section 35 — Infrastructure Alternatives & Final Recommendation

### Evaluation Summary
- **Model A: Kubernetes**: Deferred. Excessive operational complexity for a modular monolith.
- **Model B: Microservices**: Rejected. Unnecessary network latency, operational overhead, and distributed transaction complexity.
- **Model C: Pure Serverless**: Incompatible with long-running video transcoding and persistent connection pools, though viable for lightweight tasks.
- **Model D: Managed Container Platform + Managed PostgreSQL**: **Recommended.** Delivers container portability, automated TLS termination, managed database operations, horizontal API scaling, failure-isolated Celery workers, and minimal operational maintenance.

---

## Section 36 — Infrastructure Anti-Patterns Catalog

The following anti-patterns are **strictly prohibited** across the Kaivinai infrastructure:

1. **Kubernetes Without Need**: Introducing Kubernetes or complex service meshes for a modular system.
2. **Microservice Proliferation**: Splitting FastAPI logical domains into separate microservices.
3. **Publicly Exposed PostgreSQL or Redis**: Exposing database or broker ports to the public internet.
4. **Public Object Storage for Master Media**: Permitting direct public read access to media buckets.
5. **Secrets Committed to Version Control**: Hardcoding passwords, keys, or tokens in git repositories.
6. **Frontend Access to Infrastructure**: Granting Next.js direct credentials to databases, Redis, or S3.
7. **Unbounded Background Retries**: Permitting Celery tasks to retry infinitely on unrecoverable errors.
8. **Unbounded Media Processing**: Running video transcoding without timeouts or memory quotas.
9. **Production Data on Developer Laptops**: Downloading real artisan recordings into local dev setups.
10. **Undocumented Infrastructure Changes**: Mutating production servers manually without versioned configuration.
11. **Infrastructure as Second Source of Truth**: Attempting to store canonical craft knowledge in storage tags or file systems rather than PostgreSQL.
12. **Model Provider Keys in Frontend**: Exposing external AI provider API tokens in client bundles.
13. **Deploying Without Health Verification**: Routing traffic to newly deployed containers before readiness passes.
14. **Destructive Migrations Without Snapshot**: Running database migrations without an immediate pre-migration snapshot.
15. **Conflating Operational Logs with Governance Audits**: Treating temporary log files as the authoritative audit trail.
16. **Assuming Cache Protects Queue Messages**: Relying on Redis cache eviction policies to ensure task durability.
17. **Sanitization Weakening Grounding**: Removing evidence, timestamps, or terminology required for Phase 6 validation during outbound payload filtering.

---

## Section 37 — Implementation Boundary & Sequence

Phase 13 establishes the **architectural blueprint and operational decisions**. In strict compliance with architectural constraints:
- **Zero code has been created.**
- **Zero Dockerfiles, Docker Compose manifests, or Kubernetes templates have been created.**
- **Zero Terraform, Pulumi, or IaC files have been generated.**
- **Zero CI/CD pipeline scripts have been authored.**
- **Zero database migrations or schema modifications have been introduced.**

Actual infrastructure implementation files belong to Phase 14 implementation sequencing and subsequent operational phases.

---

## Section 38 — Architectural Classification

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                        PHASE 13 ARCHITECTURAL CLASSIFICATION                           │
├────────────────────────────────────────────────────────────────────────────────────────┤
│ LOCKED                                                                                 │
│ - FastAPI authoritative backend monolith                                               │
│ - PostgreSQL 16 + pgvector authoritative system of record                              │
│ - Redis/Celery asynchronous architecture for high-latency workloads                    │
│ - S3-compatible private-by-default media storage                                       │
│ - Next.js has zero infrastructure credentials (untrusted presentation client)          │
│ - Worker isolation for expensive media and AI processing                               │
│ - Environment separation (Local Dev, Test/CI, Staging, Production)                      │
│ - No production cultural data in casual development                                    │
│ - Backup and recovery capability (automated, encrypted, access-protected)              │
│ - Observability capability (structured logs, metrics, correlation IDs, health probes)  │
│ - Infrastructure must preserve consent and governance invariants                       │
│ - Controlled network boundaries (private data services, controlled ingress/egress)     │
│ - Zero database schema modifications                                                   │
├────────────────────────────────────────────────────────────────────────────────────────┤
│ EXPERIMENTAL                                                                           │
│ - Exact deployment topology                                                            │
│ - Local vs. managed model execution trade-offs                                         │
│ - Worker scaling strategy and queue balancing                                          │
│ - Caching implementation and invalidation dynamics                                     │
│ - Observability implementation and telemetry pipeline                                  │
│ - Storage lifecycle strategy and archival tiering                                      │
│ - Infrastructure cost optimization techniques                                          │
├────────────────────────────────────────────────────────────────────────────────────────┤
│ CONFIGURATION                                                                          │
│ - Replica counts                                                                       │
│ - CPU and memory allocations                                                           │
│ - Worker concurrency limits                                                            │
│ - Timeouts and retry caps                                                              │
│ - Cache TTL values                                                                     │
│ - Backup frequency and retention schedules                                             │
│ - Rate limits and upload quotas                                                        │
│ - Autoscaling thresholds                                                               │
│ - Budget and token limits                                                              │
├────────────────────────────────────────────────────────────────────────────────────────┤
│ IMPLEMENTATION-SPECIFIC                                                                │
│ - Specific cloud hosting provider                                                      │
│ - Specific managed PostgreSQL provider                                                 │
│ - Specific Redis provider                                                              │
│ - Specific object storage provider                                                     │
│ - Specific reverse proxy / load balancer                                               │
│ - Specific CI/CD runner platform                                                       │
│ - Specific container registry service                                                  │
│ - Specific secrets manager product                                                     │
│ - Specific telemetry backend and monitoring tools                                      │
│ - Specific migration management tool (e.g., Alembic)                                   │
│ - Specific security and dependency scanners                                            │
│ - Exact container runtime configuration (UIDs, mount flags)                            │
├────────────────────────────────────────────────────────────────────────────────────────┤
│ DEFERRED                                                                               │
│ - Kubernetes (EKS / GKE) orchestration                                                 │
│ - Multi-region deployment                                                              │
│ - Active-active database replication                                                   │
│ - Dedicated GPU worker clusters                                                        │
│ - Service mesh infrastructure                                                          │
│ - Multi-cloud deployment                                                               │
│ - Confidential computing enclaves                                                      │
│ - Hardware security modules (HSM)                                                      │
└────────────────────────────────────────────────────────────────────────────────────────┘
```

---

## Section 39 — Phase 1–12 Full Compatibility Audit

| Phase | Subsystem Dimension | Compatibility Verification |
|---|---|---|
| **Phase 1** | Problem & Product Vision | **COMPATIBLE.** Infrastructure prioritizes long-term cultural preservation, artisanal attribution, and reliable uptime. |
| **Phase 2** | Knowledge Architecture | **COMPATIBLE.** System of record in PostgreSQL preserves atomic `KnowledgeClaim` records, variations, and relational lineage. |
| **Phase 3** | PostgreSQL Data Architecture | **COMPATIBLE. Zero schema changes, zero migrations, zero table additions.** PostgreSQL 16 + pgvector remains authoritative system of record. |
| **Phase 4** | Ingestion & Extraction | **COMPATIBLE.** Celery background workers isolate compute-heavy FFmpeg transcoding and AI candidate extractions; `ExtractionRun` tracking and idempotency preserved. |
| **Phase 5** | Retrieval Subsystem | **COMPATIBLE.** Vector index configuration is evaluation-driven via Phase 8; retrieval eligibility enforced; private S3 presigned URLs hydrate evidence without modifying retrieval K semantics. |
| **Phase 6** | Grounded Generation Firewall | **COMPATIBLE.** FastAPI gateway isolates generation execution and modality-aware grounding validation; technical provider failures separated from validation failures and domain abstention; sanitization preserves grounding evidence. |
| **Phase 7** | Multilingual Architecture | **COMPATIBLE.** Vernacular Tamil terminology preserved; UTF-8 collation in PostgreSQL; multilingual model adapters supported. |
| **Phase 8** | Evaluation Framework | **COMPATIBLE.** Benchmark datasets isolated in `evaluation/` storage; batch evaluation executes on dedicated Celery queue without production contention; HNSW parameters remain evaluation-driven. |
| **Phase 9** | Model Strategy & Selection | **COMPATIBLE.** Capability adapters decouple vendor wire formats; local model cache supports verified Safetensors; eligible external processing pathways enforced without universal ZDR locks. |
| **Phase 10** | API Contracts & Boundaries | **COMPATIBLE.** FastAPI process model implements typed contracts, asynchronous job polling, and standardized error schemas. |
| **Phase 11** | Frontend Architecture | **COMPATIBLE.** Next.js deployed as untrusted presentation client; standalone bundle; zero direct access to backend persistence or infrastructure credentials. |
| **Phase 12** | Security, Privacy & Governance | **COMPATIBLE.** Private networking, least-privilege roles, runtime secrets, protected master evidence storage, conceptual post-restore consent reconciliation, and audit streams strictly enforced. |

**Explicit Database Confirmation**: **NO DATABASE SCHEMA CHANGES.** Phase 13 introduces zero migrations, zero DDL updates, and zero table additions.

---

## Section 40 — Final Status Statement

### Audit Verification
1. Modular FastAPI backend monolith preserved: **VERIFIED.**
2. PostgreSQL 16 + pgvector confirmed as authoritative system of record: **VERIFIED.**
3. Redis and Celery architecture isolated for compute-heavy async tasks: **VERIFIED.**
4. S3-compatible storage configured private by default with presigned access: **VERIFIED.**
5. Next.js deployed strictly as untrusted presentation client: **VERIFIED.**
6. Zero direct frontend access to PostgreSQL, Redis, storage, or AI providers: **VERIFIED.**
7. Multi-environment data isolation strictly enforced (No real media in dev): **VERIFIED.**
8. Local development invariant established with reproducible backing services: **VERIFIED.**
9. Secrets management enforces runtime injection with zero secrets in Git: **VERIFIED.**
10. Dual-stream logging separates operational metrics from governance audits: **VERIFIED.**
11. Disaster recovery includes post-restore consent reconciliation without second system of record: **VERIFIED.**
12. Kubernetes and premature enterprise bloat deferred/rejected: **VERIFIED.**
13. No infrastructure implementation code or configuration files created: **VERIFIED.**
14. No database schema changes, migrations, or DDL modifications introduced: **VERIFIED.**
15. Phases 1–12 architectural decisions remain completely unchanged: **VERIFIED.**

### Status Statement
**PHASE 13: INFRASTRUCTURE, DEPLOYMENT & OPERATIONS ARCHITECTURE — LOCKED**

---
*End of Phase 13 Authoritative Specification Document.*
