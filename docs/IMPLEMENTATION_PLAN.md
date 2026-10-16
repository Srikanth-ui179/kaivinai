# KAIVINAI — PHASE 14: IMPLEMENTATION & INTEGRATION PLAN
## Authoritative Implementation Specification (LOCKED)

---

## Executive Summary & Purpose

Phase 14 converts the complete, locked architectural specifications of Kaivinai (Phases 1–13) into an actionable, dependency-ordered, and test-driven implementation plan. 

**Phases 1–13 are architecturally LOCKED.** Phase 14 does not redesign, reopen, or reinterpret any architectural decision. Instead, it establishes:
1. The **Implementation Constitution** governing all subsequent engineering.
2. The **Document Authority Hierarchy** and pre-implementation read protocols.
3. The **Dependency-Ordered Build Sequence** across 29 distinct implementation stages.
4. The **Architecture Compliance Verification Framework** to prevent architectural regression, schema drift, or boundary violations during active coding.
5. The **First Build Milestone** establishing the foundational development baseline.

> **Core Implementation Rule**: The repository is the single source of truth. Architectural planning ends with the approval of Phase 14; implementation executes strictly against the locked architecture documents and `docs/DECISIONS.md`. No experimental, configuration, or model-specific choice becomes permanent merely because it was implemented first.

---

## Section 1 — Implementation Constitution

All future implementation tasks performed by engineers or coding agents must adhere strictly to these twelve non-negotiable constitutional rules:

1. **Immutable Locked Architecture**: The locked architecture established in Phases 1–13 and recorded in `docs/DECISIONS.md` cannot be silently modified, circumvented, or reinterpreted during implementation.
2. **Recorded Implementation Choices**: Implementation-specific decisions (e.g., choice of CSS utilities, ORM session pattern, local test runners, UUIDv7 generation library) may be made when required, but every significant technical decision must be formally recorded in `docs/DECISIONS.md`.
3. **No Unilateral Architecture Modifications**: If an implementation task encounters an apparent architectural contradiction, the engineer/agent must stop, document the conflict, and follow the formal Architecture Change Protocol.
4. **Strict Subsystem Ownership Boundaries**: No subsystem may bypass another subsystem's boundary. Route handlers do not query database engines directly; generation does not retrieve evidence directly; presentation does not call model APIs.
5. **Untrusted Presentation Invariant**: The Next.js frontend has zero direct connection to PostgreSQL, Redis, S3 object storage, or external AI model providers, and possesses zero infrastructure credentials.
6. **FastAPI Authoritative Gateway**: The modular FastAPI backend is the sole authoritative gatekeeper for authentication, authorization, consent verification, search retrieval, evidence hydration, and AI orchestration.
7. **PostgreSQL as System of Record**: PostgreSQL 16 + pgvector is the sole system of record for all relational claims, variations, provenance links, vector embeddings, and governance audit trails. Redis and object storage are never systems of record.
8. **Evidence & Provenance Preservation**: Supporting evidence anchors, timestamps, keyframe coordinates, and artisan attribution can never be discarded, simplified away, or replaced with synthetic summaries for developer convenience.
9. **Universal Consent & Usage-Rights Enforcement**: Authorization must be verified server-side at every data and media access boundary. Restricted craft knowledge and revoked consent must never leak across public interfaces or AI model pipelines.
10. **Non-Authoritative AI Output & Ingestion/Review Boundary**: Candidate extraction $\neq$ Canonical knowledge. AI-generated text is never treated as authoritative craft knowledge. Unverified model outputs must never enter canonical knowledge representation or bypass Phase 6 grounding validation. Canonical promotion to `ARTISAN_APPROVED` requires the locked governance review workflow.
11. **Grounded Generation Firewall**: The GroundedGeneration subsystem receives only the authorized `RetrievedEvidenceBundle`. It possesses zero direct persistence, storage, or retrieval credentials/dependencies. Architecture compliance tests must prove this boundary.
12. **Evaluation Authority Over Experimental Choices**: Phase 8 is the sole authority for promoting experimental retrieval, fusion, model, and ranking strategies. No experimental choice becomes permanent merely because it was convenient to implement first.

---

## Section 2 — Document Authority Hierarchy

When resolving technical ambiguities or verifying behavior during implementation, the following authority hierarchy is binding:

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                              DOCUMENT AUTHORITY HIERARCHY                              │
├───────┬────────────────────────────────────────┬───────────────────────────────────────┤
│ Level │ Document / Asset                       │ Authority Role                        │
├───────┼────────────────────────────────────────┼───────────────────────────────────────┤
│ **1** │ `docs/DECISIONS.md`                    │ SUPREME ARCHITECTURAL SOURCE OF TRUTH │
│       │                                        │ Overrides all discussions and drafts. │
├───────┼────────────────────────────────────────┼───────────────────────────────────────┤
│ **2** │ Locked Architecture Specifications     │ AUTHORITATIVE SUBSYSTEM BLUEPRINTS    │
│       │ (e.g., `SECURITY_GOVERNANCE.md`,       │ Defines detailed subsystem invariants │
│       │  `INFRASTRUCTURE_ARCHITECTURE.md`)     │ and operational rules.                │
├───────┼────────────────────────────────────────┼───────────────────────────────────────┤
│ **3** │ `docs/API_CONTRACTS.md`                │ AUTHORITATIVE WIRE CONTRACTS          │
│       │                                        │ Governs all external endpoints.       │
├───────┼────────────────────────────────────────┼───────────────────────────────────────┤
│ **4** │ Database Architecture & Schema Spec    │ AUTHORITATIVE RELATIONAL MODEL        │
│       │ (`docs/DECISIONS.md#phase-3`,          │ Governs tables, columns, constraints. │
│       │  `docs/DATA_MODEL.md`)                 │                                       │
├───────┼────────────────────────────────────────┼───────────────────────────────────────┤
│ **5** │ `docs/PROJECT_SPEC.md`                 │ PRODUCT & TRADITION PRIMACY           │
│       │                                        │ Governs domain goals and lineage.     │
├───────┼────────────────────────────────────────┼───────────────────────────────────────┤
│ **6** │ `docs/IMPLEMENTATION_PLAN.md`          │ AUTHORITATIVE BUILD & EXECUTION PLAN  │
│       │                                        │ Governs sequence, tasks, and DoD.     │
├───────┼────────────────────────────────────────┼───────────────────────────────────────┤
│ **7** │ Implementation Technical Documentation │ SUBSYSTEM DESIGN NOTES                │
│       │ (Code comments, READMEs, runbooks)     │ Non-normative operational notes.      │
├───────┼────────────────────────────────────────┼───────────────────────────────────────┤
│ **8** │ Existing Code Base                     │ DERIVED ARTIFACT                      │
│       │                                        │ Must conform to Level 1–6 documents.  │
└───────┴────────────────────────────────────────┴───────────────────────────────────────┘
```

### Code vs. Architecture Conflict Rule
> **"If existing code conflicts with a locked architectural decision, NEVER silently adapt the architecture to match the code. Flag the discrepancy immediately. The code must be corrected to conform to the locked architecture unless an explicit architectural review formally amends `docs/DECISIONS.md`."**

---

## Section 3 — Pre-Implementation Document Read Protocol

Before authoring or modifying code for any task, an engineer or AI coding agent must execute the following ten-step protocol:

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                     PRE-IMPLEMENTATION DOCUMENT READ PROTOCOL                          │
├────────────────────────────────────────────────────────────────────────────────────────┤
│ Step A: Consult `docs/DECISIONS.md` to identify the locked rules for the subsystem.    │
│ Step B: Identify the specific architecture phase governing the task.                   │
│ Step C: Read the relevant locked architecture document for that phase.                 │
│ Step D: Inspect relevant API contracts in `docs/API_CONTRACTS.md` if touching endpoints│
│ Step E: Review relational constraints in Phase 3 schema docs if touching persistence.  │
│ Step F: Enumerate the explicit locked invariants that must remain invariant.           │
│ Step G: Identify whether the task touches EXPERIMENTAL, CONFIG, or IMPLEMENTATION areas│
│ Step H: Verify that prerequisite subsystems from prior build stages are operational.   │
│ Step I: Explicitly state the task's scope boundaries and out-of-scope constraints.     │
│ Step J: ONLY THEN proceed to authoring tests and implementing code.                    │
└────────────────────────────────────────────────────────────────────────────────────────┘
```

Engineers are not required to read every single architecture document for small, localized tasks. The task specification must define the **minimum necessary document set** required to guarantee architectural compliance.

---

## Section 4 — Standard Implementation Task Template

To prevent scope creep, context drift, or boundary violations, every implementation task must be framed using the following structured template:

```markdown
### Task ID: [e.g., TASK-04-02-EXTRACTION-RUNS]
- **Subsystem**: [e.g., Ingestion / Extraction Pipeline]
- **Objective**: [Precise 1–2 sentence statement of what this task constructs]
- **Prerequisites**: [IDs of prerequisite tasks that must be completed and tested]
- **Relevant Architecture Documents**: 
  - `docs/DECISIONS.md` (Section Phase X)
  - `docs/[SUBSYSTEM]_ARCHITECTURE.md`
- **Applicable Locked Invariants**: 
  - [Invariant 1, e.g., ExtractionRun records created before media processing begins]
  - [Invariant 2, e.g., Idempotent retries based on (media_id, pipeline_version)]
- **Files / Components to Create or Modify**:
  - `backend/app/domain/extraction.py`
  - `backend/app/services/ingestion_service.py`
  - `backend/tests/unit/test_extraction_service.py`
- **API Contracts Involved**: [e.g., POST /v1/ingest/video, or None (internal service)]
- **Database Impact**: [e.g., Inserts into extraction_runs table; ZERO schema changes]
- **Security & Governance Impact**: [e.g., Requires ARTISAN or CURATOR role check]
- **Required Tests**:
  - Unit: test_extraction_run_creation_idempotency
  - Integration: test_duplicate_upload_reuses_extraction_run
- **Architecture Invariants to Verify**:
  - Verify that candidate extraction does NOT directly promote claims to ARTISAN_APPROVED
  - Verify that no direct S3 path is exposed to caller
- **Explicitly Out-of-Scope**:
  - Video transcoding (handled in separate worker task)
  - UI upload forms (handled in Phase 11 presentation tasks)
- **Acceptance Criteria**: [Checklist of verifiable technical criteria]
```

---

## Section 5 — Global System Dependency Graph

The implementation sequence is strictly dictated by foundational dependencies:

```mermaid
flowchart TD
    subgraph FOUNDATION ["1. Foundation & Platform"]
        T01["Repo & Tooling"] --> T02["Config & Environment"]
        T01 --> T03["Early CI Quality Foundation"]
        T02 --> T04["Local Docker Backing Services"]
        T04 --> T05["PostgreSQL 16 + pgvector Setup"]
        T05 --> T06["Alembic Migrations (Phase 3 Schema)"]
        T06 --> T07["Domain Entities, Repos & ORM Separation"]
        T07 --> T08["FastAPI Monolith App Shell & Health"]
    end

    subgraph CORE_DATA ["2. Core Persistence & Security"]
        T08 --> T09["AuthN & Session Capabilities"]
        T09 --> T10["Contextual Authorization Model"]
        T10 --> T11["Object Storage Abstraction (S3/MinIO)"]
        T11 --> T12["Redis Broker & Celery Infrastructure"]
    end

    subgraph AI_AND_INGEST ["3. AI Adapters & Ingestion Pipeline"]
        T08 --> T13["8 Phase 9 Capability Adapters & Mocks"]
        T12 --> T14["Media Ingestion & SHA-256 Validation"]
        T13 --> T14
        T14 --> T15["Media Transcoding & Keyframe Extraction"]
        T15 --> T16["Candidate Claim Extraction & Anchoring"]
        T16 --> T17["Epistemic Review & Canonical Promotion"]
    end

    subgraph EVAL_AND_RETRIEVAL ["4. Evaluation & Retrieval Subsystems"]
        T07 --> T18["Early Minimal Evaluation Foundation"]
        T17 --> T18
        T18 --> T19["Vector Embedding & Index Sync (Promoted Index)"]
        T19 --> T20["Hybrid Retrieval Engine (Promoted Fusion)"]
        T20 --> T21["RetrievedEvidenceBundle Assembly & Bounding"]
        T21 --> T22["Grounded Generation Firewall & Abstention"]
        T10 --> T23["Multilingual Engine & Vernacular Glossary"]
        T22 --> T24["Full Evaluation Harness & System Benchmarks"]
    end

    subgraph CLIENT_OBS ["5. Presentation, Operations & Delivery"]
        T08 -.-> T25["Incremental /v1 API Endpoints"]
        T22 --> T25
        T24 --> T25["Phase 10 API Contract Audit & Hardening"]
        T25 --> T26["Next.js App Shell & Typed API Client Boundary"]
        T26 --> T27["Learner & Artisan Presentation Experiences"]
        T08 --> T28["Dual-Stream Observability & Telemetry"]
        T27 --> T29["Vertical Slice Verification & Staging CI Hardening"]
    end
```

---

## Section 6 — Master Dependency-Ordered Build Sequence

The 29 implementation stages execute in strict dependency order, incorporating an early minimal CI foundation, an early evaluation foundation, incremental API endpoint delivery, and index-independent retrieval:

```
STAGE 01: Repository Foundation, Tooling & Dependency Baseline [COMPLETE/LOCKED]
STAGE 02: Typed Configuration Engine & Fail-Fast Boot [COMPLETE/LOCKED]
STAGE 03: Early Minimal CI Quality Foundation (Linting, Formatting, Typing, Unit Tests) [COMPLETE/LOCKED]
STAGE 04: Local Development Backing Services (Docker Compose Baseline) [COMPLETE/LOCKED]
STAGE 05: Database Connection Pool & pgvector Extension Verification [COMPLETE/LOCKED]
STAGE 06: Phase 3 Schema Implementation & Alembic Migration Baseline [COMPLETE/LOCKED]
STAGE 07: Domain Entities, Repositories & Base ORM Separation (UUIDv7 Semantics) [COMPLETE/LOCKED]
STAGE 08: FastAPI Monolith Application Shell & Health Probes (/health/*) [COMPLETE/LOCKED]
STAGE 09: Authentication & Session Token Management (Implementation-Specific Library/Format) [COMPLETE/LOCKED]
STAGE 10: Contextual Authorization Model & Consent Enforcement (Identity → Role → Resource → Consent → Rights → Policy) [COMPLETE/LOCKED]
STAGE 11: S3-Compatible Object Storage Abstraction & Presigned URLs [COMPLETE/LOCKED]
STAGE 12: Redis Broker & Celery Asynchronous Worker Sandbox [COMPLETE/LOCKED]
STAGE 13: Phase 9 Capability Adapters (All Eight Interfaces & Deterministic Mock Adapters) [COMPLETE/LOCKED]
STAGE 14: Media Ingestion API & Whole-File SHA-256 Integrity Verification (Incremental API) [COMPLETE/LOCKED]
STAGE 15: Media Transcoding, Audio Splitting & Keyframe Extraction Workers [COMPLETE/LOCKED]
STAGE 16: Candidate Knowledge Extraction & Evidence Anchor Binding (Candidate != Canonical) [COMPLETE/LOCKED]
STAGE 17: Epistemic Review Workflows & Canonical Claim Promotion (Incremental API) [COMPLETE/LOCKED]
STAGE 18: Minimal Evaluation Foundation (Reproducible Config, Benchmark Loading, Metric Execution) [COMPLETE/LOCKED]
STAGE 19: Vector Embedding & Retrieval Index Synchronization (Promoted Vector Index Strategy) [COMPLETE/LOCKED]
STAGE 20: Phase 5 Hybrid Retrieval Engine (Lexical + Vector with Promoted Fusion/Ranking Strategy) [COMPLETE/LOCKED]
STAGE 21: RetrievedEvidenceBundle Assembly & Candidate Bounding Firewall [COMPLETE/LOCKED]
STAGE 22: Phase 6 Grounded Generation Firewall & Modality Entailment Validator (Incremental API) [COMPLETE/LOCKED]
STAGE 23: Phase 7 Multilingual Engine & Vernacular Glossary Primary Store (Language-Neutral Transliteration) [COMPLETE/LOCKED]
STAGE 24: Phase 8 Full Evaluation Harness, System Benchmark Runners & Promotion Gating [COMPLETE/LOCKED]
STAGE 25: Phase 10 External Typed API Finalization, Consistency Audit & Contract Tests (/v1/*) [COMPLETE/LOCKED]
STAGE 26: Next.js Presentation Application Shell & Typed API Client Boundary (Untrusted Client) [COMPLETE/LOCKED]
STAGE 27: Learner & Artisan Presentation Experiences (Search, Player, Grounded Q&A, Studio UI, Accessibility) [COMPLETE/LOCKED]
STAGE 28: Dual-Stream Observability, Correlation IDs & Audit Log Streaming [COMPLETE/LOCKED]
STAGE 29: End-to-End Vertical Slice Verification & Full CI Pipeline Hardening
```

---

## Section 7 — Repository Directory & Implementation Layout

The Kaivinai repository enforces strict physical separation between presentation, authoritative backend, background workers, evaluation benchmarks, and documentation:

```
kaivinai/
├── docs/                               # Authoritative Architecture & Decisions
│   ├── DECISIONS.md                   # Supreme architectural source of truth
│   ├── PROJECT_SPEC.md                # Product & heritage domain context
│   ├── API_CONTRACTS.md               # Typed external wire contracts
│   ├── SECURITY_GOVERNANCE.md         # Security, privacy & consent architecture
│   ├── INFRASTRUCTURE_ARCHITECTURE.md # Operational topology & deployment
│   ├── IMPLEMENTATION_PLAN.md         # This document
│   └── ...                            # Subsystem architecture specifications
├── backend/                            # FastAPI Authoritative Backend Monolith
│   ├── pyproject.toml                 # Poetry/Pip dependency configuration
│   ├── alembic/                       # Alembic migration scripts
│   │   ├── env.py
│   │   └── versions/                  # Faithfully realizing Phase 3 DDL scripts
│   ├── app/
│   │   ├── __init__.py
│   │   ├── main.py                    # ASGI boot, middleware, lifespan hooks
│   │   ├── core/                      # Core runtime primitives
│   │   │   ├── config.py              # Typed settings, fail-fast validation
│   │   │   ├── logging.py             # Structured JSON logger & correlation ID
│   │   │   └── errors.py              # Domain error taxonomy & exception handlers
│   │   ├── db/                        # Persistence infrastructure (ORM Mappings)
│   │   │   ├── session.py             # Async SQLAlchemy 2.0 engine & pool
│   │   │   ├── base.py                # Base ORM declarative registry
│   │   │   └── models/                # Persistence models (distinct from Domain)
│   │   ├── domain/                    # Pure Domain Entities (No DB/HTTP logic)
│   │   │   ├── claims.py              # KnowledgeClaim, ClaimVersion, Lineage
│   │   │   ├── relationships.py       # ClaimRelationship (VARIES_FROM, etc.)
│   │   │   ├── evidence.py            # EvidenceAnchor, MediaSegment, Keyframe
│   │   │   ├── consent.py             # ConsentDeed, AccessScope, UsageRights
│   │   │   └── multilingual.py        # VernacularTerm, Transliteration, Alias
│   │   ├── repositories/              # Pure Data Access Layer
│   │   │   ├── claim_repo.py
│   │   │   ├── evidence_repo.py
│   │   │   ├── consent_repo.py
│   │   │   └── audit_repo.py
│   │   ├── services/                  # Business Logic & Orchestration
│   │   │   ├── auth_service.py        # Secure authentication & session management
│   │   │   ├── policy_service.py      # Contextual authorization model
│   │   │   ├── ingestion_service.py
│   │   │   ├── review_service.py      # Canonical promotion & review workflow
│   │   │   ├── retrieval_service.py   # Hybrid lexical + vector search (promoted fusion)
│   │   │   └── grounded_qa_service.py # Entailment validation & generation firewall
│   │   ├── adapters/                  # Phase 9 Capability Adapters (All 8 Interfaces)
│   │   │   ├── interfaces.py          # Pure abstract protocols for all 8 capabilities
│   │   │   ├── storage/               # S3/MinIO storage client
│   │   │   ├── stt/                   # SpeechToTextProvider (mock & concrete)
│   │   │   ├── embeddings/            # EmbeddingProvider (mock & concrete)
│   │   │   ├── reranker/              # RerankerProvider (mock & concrete)
│   │   │   ├── extraction/            # ExtractionProvider (mock & concrete)
│   │   │   ├── generation/            # GroundedGenerationProvider (mock & concrete)
│   │   │   ├── validation/            # GroundingValidatorProvider (mock & concrete)
│   │   │   ├── translation/           # TranslationProvider (mock & concrete)
│   │   │   └── transliteration/       # TransliterationProvider (mock & concrete)
│   │   ├── workers/                   # Celery Task Definitions
│   │   │   ├── celery_app.py          # Celery broker & result configuration
│   │   │   ├── transcode_tasks.py     # FFmpeg media processing workers
│   │   │   └── extraction_tasks.py    # Candidate extraction workers
│   │   └── api/                       # HTTP API Layer (Incremental Routers)
│   │       ├── deps.py                # FastAPI dependency injection (auth, db)
│   │       └── v1/                    # Phase 10 Contract Endpoints
│   │           ├── router.py          # Master /v1 router
│   │           ├── auth.py            # Authentication & session routes
│   │           ├── claims.py          # Knowledge claim read routes
│   │           ├── qa.py              # Grounded Q&A routes
│   │           ├── ingestion.py       # Media ingestion routes
│   │           ├── review.py          # Artisan review & promotion routes
│   │           └── terms.py           # Vernacular glossary routes
│   └── tests/                         # Backend Test Suite
│       ├── unit/                      # Fast unit tests (domain, logic)
│       ├── integration/               # Database & service integration tests
│       ├── contracts/                 # Phase 10 API wire contract validation
│       └── compliance/                # Architecture invariant violation tests
├── frontend/                           # Next.js Presentation Client (Untrusted)
│   ├── package.json
│   ├── tsconfig.json
│   ├── next.config.mjs
│   ├── src/
│   │   ├── app/                       # Next.js App Router (Pages & Layouts)
│   │   │   ├── layout.tsx             # Root layout with accessibility providers
│   │   │   ├── page.tsx               # Home landing & tradition overview
│   │   │   ├── explore/page.tsx       # Craft explorer & technique viewer
│   │   │   ├── qa/page.tsx            # Grounded Q&A conversation interface
│   │   │   ├── studio/page.tsx        # Artisan upload & candidate review
│   │   │   └── review/page.tsx        # Curator adjudication workspace
│   │   ├── components/                # Reusable UI Components
│   │   │   ├── ui/                    # Base design system primitives
│   │   │   ├── media/                 # Multimedia player & keyframe viewer
│   │   │   ├── evidence/              # Evidence inspector & citation cards
│   │   │   └── vernacular/            # Script display & vernacular gloss tooltips
│   │   └── lib/                       # Frontend Utilities
│   │       ├── api.ts                 # Strongly typed backend API client
│   │       ├── auth.ts                # Presentation session state (Tokens)
│   │       └── types/                 # TypeScript types mirroring API schemas
│   └── tests/                         # Frontend Component & Accessibility Tests
├── evaluation/                         # Phase 8 Offline Evaluation Subsystems
│   ├── config/                        # Reproducible experiment configurations
│   ├── benchmarks/                    # Golden benchmark datasets (JSONL fixtures)
│   ├── runners/                       # Metric runners (retrieval, grounding, transliteration)
│   └── reports/                       # Generated evaluation run artifacts & comparisons
└── deploy/                             # Infrastructure Declarations (Non-Code)
    └── local/                         # Local development Docker Compose manifests
```

---

## Section 8 — Database Implementation Sequence (Phase 3 Translation)

The database implementation translates the locked Phase 3 schema into Alembic migrations without modifying table structures, column definitions, or relational constraints:

### Migration Grouping Discipline
- **Migration Count Is an Implementation Detail**: The architecture does not mandate an arbitrary fixed number of migration files. The invariant is the faithful realization of the locked Phase 3 schema and its relational integrity rules. Migrations may be structured logically into ordered scripts that execute cleanly.
- **pgvector & Extension Verification**: The PostgreSQL database initializes with `uuid-ossp`, `pgcrypto`, and `vector` extensions.
- **Relational Tables Realized (22 Tables)**:
  - `users`
  - `craft_traditions`, `artisan_profiles`, `tools`, `tool_usages`, `materials`, `material_usages`
  - `master_media_assets`, `media_segments`, `transcripts`, `keyframes`
  - `claim_lineages`, `knowledge_claims`, `claim_versions`
  - `claim_evidence_anchors` (composite foreign keys locking anchors to master media), `claim_relationships`
  - `embedding_models` registry, `claim_embeddings_1024`, `claim_embeddings_1536`
  - `consent_deeds`, `governance_audit_log`, `review_events`
- **Vector Index Strategy Selection**: The database requires vector retrieval capability. However, the exact vector index type (e.g., HNSW, IVFFlat, or flat at small scale), index build parameters ($m$, $ef\_construction$), distance/similarity metric and related tuning remain subject to Phase 8 workload benchmarking and empirical evaluation. The migration plan allows the promoted vector-index strategy to be selected and updated during implementation without modifying the locked schema.
- **UUIDv7 Primary Key Semantics**: Primary keys use time-ordered UUIDv7 generated in the application domain layer. The exact Python generation library or utility is an implementation-specific choice; the invariant is preserving the approved time-ordered identifier semantics and relational integrity from Phase 3.
- **Zero Schema Mod Drift Protocol**: If an implementation detail suggests modifying a column type, table name, or constraint, coding stops immediately. The schema cannot be silently changed.

---

## Section 9 — Backend Implementation Sequence & Layer Boundaries

The FastAPI monolith executes strict layering, ensuring that ORM models do not automatically become domain models, and external contracts do not leak database representations:

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                        FASTAPI ARCHITECTURAL LAYERING & BOUNDARIES                     │
├────────────────────┬───────────────────────────────────────────────────────────────────┤
│ Layer              │ Responsibilities & Boundary Rules                                 │
├────────────────────┼───────────────────────────────────────────────────────────────────┤
│ **1. Config**      │ `core/config.py`: Strongly typed Pydantic Settings. Fails fast at │
│                    │ boot if `DATABASE_URL`, `REDIS_URL`, or `S3_*` are missing.       │
├────────────────────┼───────────────────────────────────────────────────────────────────┤
│ **2. Database**    │ `db/session.py`, `db/models/*`: Async SQLAlchemy 2.0 ORM models   │
│                    │ and connection pool. Mappings represent persistence only.         │
├────────────────────┼───────────────────────────────────────────────────────────────────┤
│ **3. Domain**      │ `domain/*`: Pure Python dataclasses / Pydantic models. Encapsulate│
│                    │ business invariants, validation rules, and lifecycle transitions. │
│                    │ Decoupled from SQLAlchemy ORM entities and database tables.       │
├────────────────────┼───────────────────────────────────────────────────────────────────┤
│ **4. Repositories**│ `repositories/*`: Explicit CRUD queries. Maps ORM models to domain│
│                    │ entities. Zero HTTP or controller logic.                          │
├────────────────────┼───────────────────────────────────────────────────────────────────┤
│ **5. Services**    │ `services/*`: Business orchestration. Enforces consent, review    │
│                    │ rules, hybrid search fusion, and evidence bundle assembly.        │
├────────────────────┼───────────────────────────────────────────────────────────────────┤
│ **6. Adapters**    │ `adapters/*`: Isolated clients for S3, STT, Embeddings, LLMs, etc.│
│                    │ Pluggable behind Phase 9 abstract capability interfaces.          │
├────────────────────┼───────────────────────────────────────────────────────────────────┤
│ **7. API Routers** │ `api/v1/*`: Thin HTTP controllers. Parses requests, verifies auth,│
│                    │ calls services, and maps domain responses to Phase 10 schemas.    │
│                    │ Implemented incrementally as underlying services become ready.    │
└────────────────────┴───────────────────────────────────────────────────────────────────┘
```

---

## Section 10 — Security & Governance Implementation

Security is realized through authentication and a contextual authorization model implemented as server-side dependencies:

### Authentication & Session Capabilities
- **Implementation-Specific Choice**: The implementation must establish secure authentication and session capabilities without prematurely locking a specific external identity provider, token format, session architecture, or auth library.
- **Separation of Concerns**: Authentication (verifying who the caller is) is strictly separated from authorization (verifying what the caller is permitted to do).

### Contextual Authorization Model
Rather than a rigid multi-stage pipeline, authorization follows a semantic contextual evaluation model:

```
Contextual Authorization Model:
Identity 
  ──▶ Role 
        ──▶ Resource Relationship 
              ──▶ Consent 
                    ──▶ Usage Rights 
                          ──▶ Policy Decision (ALLOW / DENY)
```

- **Evaluation Rules**: The implementation may combine, reorder, or cache individual checks where correctness and security permit, provided the semantic boundary and fail-closed integrity are preserved.
- **Fail-Closed Execution**: Ambiguous, missing, or corrupted consent state fails closed.
- **Consent Revocation Semantics**: When consent is revoked, unauthorized retrieval and processing must no longer be permitted according to the current governance state. 
  - The implementation may use eligibility filtering, index invalidation, derived artifact invalidation, cache invalidation, or other mechanisms.
  - Correctness of the governance state is the invariant; instant physical deletion from every index is not required as long as retrieval and processing respect the revoked consent.

---

## Section 11 — AI Provider Capability Adapters (Phase 9 Implementation)

All external AI and local model integrations reside strictly behind the **eight Phase 9 capability interfaces**:

```python
# Conceptual Interface Architecture in backend/app/adapters/interfaces.py

class SpeechToTextProvider(Protocol):
    """Phase 9 Capability: Audio-to-text transcription with timestamped segments."""
    async def transcribe(self, audio_bytes: bytes, language: str) -> TranscriptResult: ...

class EmbeddingProvider(Protocol):
    """Phase 9 Capability: Text-to-dense-vector embedding generation."""
    async def embed_texts(self, texts: list[str]) -> list[list[float]]: ...

class RerankerProvider(Protocol):
    """Phase 9 Capability: Cross-encoder candidate reranking over retrieved evidence."""
    async def rerank(self, query: str, candidate_texts: list[str]) -> list[float]: ...

class ExtractionProvider(Protocol):
    """Phase 9 Capability: Multimodal candidate claim extraction from transcripts/keyframes."""
    async def extract_candidate_claims(
        self, transcript: str, keyframes: list[KeyframeData]
    ) -> list[CandidateClaimDraft]: ...

class GroundedGenerationProvider(Protocol):
    """Phase 9 Capability: Synthesis of natural language answer strictly from evidence."""
    async def generate_grounded_answer(
        self, prompt: str, evidence_bundle: RetrievedEvidenceBundle
    ) -> GenerationDraft: ...

class GroundingValidatorProvider(Protocol):
    """Phase 9 Capability: Modality-aware entailment and citation verification."""
    async def validate_entailment(
        self, candidate_propositions: list[str], evidence_bundle: RetrievedEvidenceBundle
    ) -> ValidationReport: ...

class TranslationProvider(Protocol):
    """Phase 9 Capability: Non-destructive cross-lingual text translation."""
    async def translate(self, text: str, source_lang: str, target_lang: str) -> str: ...

class TransliterationProvider(Protocol):
    """Phase 9 Capability: Language-neutral transliteration and phonetic glossing."""
    async def transliterate(self, text: str, source_script: str, target_scheme: str) -> str: ...
```

- **Zero Vendor SDK Leakage**: Vendor-specific client libraries (e.g., OpenAI, Google GenAI, Anthropic, HuggingFace, Whisper, IndicTrans) are isolated strictly inside concrete adapter implementations.
- **Deterministic Mock Adapters**: Mock adapters enable deterministic provider-independent tests without external model-provider calls. Integration tests with external model providers may exist where needed, but developer and CI unit test suites rely on deterministic mock adapters.

---

## Section 12 — Ingestion & Extraction Implementation (Phase 4 Sequence)

Media ingestion executes as an asynchronous pipeline with strict idempotency and boundary guarantees:

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                        INGESTION PIPELINE EXECUTION SEQUENCE                           │
├────────────────────────────────────────────────────────────────────────────────────────┤
│ 1. Upload Target Generation │ Client requests presigned PUT URL for staging/ prefix.   │
│ 2. Integrity Verification   │ Celery worker computes whole-file SHA-256 and magic-byte │
│                             │ verification; validates against master_media_assets.     │
│ 3. Extraction Run Logging   │ Inserts ExtractionRun record (status: PROCESSING).       │
│ 4. Media Decomposition      │ FFmpeg normalizes audio (16kHz WAV) and extracts keyframe │
│                             │ JPEGs into isolated scratch space.                       │
│ 5. Signal Generation        │ SpeechToTextProvider generates synchronized transcripts. │
│ 6. Candidate Extraction     │ ExtractionProvider drafts candidate claims.              │
│ 7. Evidence Anchoring       │ Creates claim_evidence_anchors with media timestamps.    │
│ 8. Candidate Storage        │ Candidates stored with status = CANDIDATE.               │
│ 9. Scratch Purge            │ Finally block purges local temporary media files.        │
└────────────────────────────────────────────────────────────────────────────────────────┘
```

- **Candidate $\neq$ Canonical Knowledge Invariant**: Candidate generation must never automatically create `ARTISAN_APPROVED` knowledge. Canonical promotion requires the locked review workflow.
- **Idempotency**: If a video with an identical SHA-256 is uploaded, the ingestion service reuses existing master assets and checks existing `ExtractionRun` records rather than duplicating files.
- **Evidence Anchoring & Provenance**: Evidence anchors preserve exact video timestamps, keyframe offsets, and source transcript offsets.
- **Negative Sample Retention**: Unapproved or rejected candidate claims are preserved with status `REJECTED` for evaluation benchmarking and auditability; they are never deleted destructively.

---

## Section 13 — Knowledge & Provenance Implementation

The knowledge and provenance subsystem models artisanal knowledge with full epistemic integrity:

- **Entity Separation**: Strict separation between:
  - `KnowledgeClaim`: Conceptual statement of craft practice.
  - `ClaimVersion`: Specific historical wording and evidence anchors.
  - `ClaimLineage`: Persistent identity tracking a claim across edits.
- **Relational Lineage Edges**: Multi-artisan variations and disagreements are modeled relationally via `claim_relationships`:
  - `CORROBORATES`: Multiple artisans or recordings validate the same technique.
  - `VARIES_FROM`: Distinct workshops utilize different proportions, timing, or materials.
  - `CONTRADICTS`: Direct conflict in artisanal rules (preserved with full attribution).
- **Separation of Concerns**: Claim lifecycle (`CANDIDATE`, `ARTISAN_APPROVED`, `SUPERSEDED`, `REJECTED`) is strictly decoupled from consent status, retrieval eligibility, and evidence availability.

---

## Section 14 — Minimal Evaluation Foundation (Early Evaluation Subsystem)

To ensure that experimental retrieval, fusion, model, and ranking choices are evaluated empirically from the beginning, a **Minimal Evaluation Foundation** is established early in the implementation sequence (Stage 18), prior to locking any retrieval or model strategy:

- **Reproducible Experiment Configuration**: Declarative configuration schemas defining retrieval candidates, model parameters, and ranking weights.
- **Benchmark Dataset Loading**: Ingestion of golden benchmark fixtures (JSONL format) with ground-truth craft queries, approved claims, and evidence references.
- **Deterministic Metric Execution**: Automated execution of core retrieval and grounding metrics (Precision@K, Recall@K, MRR, faithfulness ratio).
- **Result Persistence & Artifact Handling**: Structured evaluation run logs and metric output artifacts persisted in `evaluation/reports/`.
- **Candidate Comparison**: Automated comparison scripts evaluating candidate configurations against baseline thresholds.

> **Evaluation Authority**: Phase 8 is the authority for experimental promotion. No experimental retrieval or model strategy becomes a permanent implementation decision merely because it was convenient to implement first.

---

## Section 15 — Retrieval Subsystem Implementation (Phase 5 Pipeline)

The hybrid retrieval engine implements lexical and vector retrieval with the currently promoted fusion/ranking strategy:

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                        HYBRID RETRIEVAL EXECUTION PIPELINE                             │
├────────────────────────────────────────────────────────────────────────────────────────┤
│ 1. Query Analysis           │ Parse query text; detect Tamil/English; extract terms.   │
│ 2. Eligibility Gating       │ Pre-filter claims: is_current_approved_version = TRUE,   │
│                             │ valid consent_deeds, matching caller access_scope.       │
│ 3. Lexical Retrieval (FTS)  │ PostgreSQL tsvector scan with ts_rank_cd on vernacular.  │
│ 4. Vector Retrieval         │ pgvector similarity scan using the promoted index.       │
│ 5. Promoted Fusion Strategy │ Merge ranked lists using the promoted fusion strategy.   │
│ 6. Optional Reranking       │ Apply RerankerProvider if configured and eligible.       │
│ 7. Candidate Bounding       │ Truncate candidates to top-K (bounded context size).     │
│ 8. Evidence Hydration       │ Hydrate evidence anchors into opaque evidence_ref tokens.│
│ 9. Bundle Assembly          │ Construct immutable RetrievedEvidenceBundle.             │
└────────────────────────────────────────────────────────────────────────────────────────┘
```

- **Experimental Fusion Strategy**: Fusion strategy remains experimentally evaluated by Phase 8. The engine must support experimentation across:
  - dense retrieval only
  - lexical retrieval only
  - hybrid retrieval
  - hybrid retrieval + cross-encoder reranker
  - alternative fusion strategies (e.g., RRF, linear score combination, distribution-based fusion).
- **No Hardcoded RRF Invariant**: RRF is an experimental fusion candidate, not a locked architectural invariant.
- **Vector Index Tuning**: Index parameters ($m$, $ef\_construction$) and query parameters ($ef\_search$) are tuned via Stage 18/24 evaluation benchmarks.

---

## Section 16 — Grounded Generation Firewall & Entailment Adjudication (Phase 6)

The Phase 6 Grounded Generation Firewall enforces that unverified model output never reaches learners:

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                        GROUNDED GENERATION FIREWALL ARCHITECTURE                       │
├────────────────────────────────────────────────────────────────────────────────────────┤
│                                                                                        │
│   FastAPI Orchestrator                                                                 │
│            │ Passes RetrievedEvidenceBundle ONLY                                       │
│            ▼                                                                           │
│   ┌────────────────────────────────────────────────────────────────────────────────┐   │
│   │ GroundedGenerationProvider                                                     │   │
│   │ • Generates candidate response strictly conditioned on evidence text           │   │
│   │ • Generates atomic proposition breakdown                                       │   │
│   └───────────────────────────────────────┬────────────────────────────────────────┘   │
│                                           │ Draft Propositions + Citations             │
│                                           ▼                                            │
│   ┌────────────────────────────────────────────────────────────────────────────────┐   │
│   │ GroundingValidatorProvider (Modality-Aware)                                    │   │
│   │ • Checks proposition entailment against supporting evidence anchors            │   │
│   │ • Validates temporal intervals, keyframe coordinates, and terminology          │   │
│   └───────────────────────────────────────┬────────────────────────────────────────┘   │
│                                           │ Validation Report                          │
│                                           ▼                                            │
│   ┌────────────────────────────────────────────────────────────────────────────────┐   │
│   │ FIREWALL ADJUDICATION                                                          │   │
│   │ • Entailed Propositions  ──▶ Emitted to Learner with verified citations        │   │
│   │ • Unentailed Propositions ──▶ Stripped or trigger Domain Abstention            │   │
│   │ • Insufficient Evidence   ──▶ Emits first-class Domain Abstention              │   │
│   └────────────────────────────────────────────────────────────────────────────────┘   │
└────────────────────────────────────────────────────────────────────────────────────────┘
```

- **Strict Evidence Isolation**: The GroundedGeneration subsystem receives **only** the authorized `RetrievedEvidenceBundle`. It possesses zero direct persistence, storage, or retrieval credentials, sessions, or dependencies. Architecture compliance tests must verify this boundary.
- **First-Class Domain Abstention**: If the evidence bundle lacks conclusive backing for a question, the system emits an informative, respectful domain abstention explaining archival limits rather than fabricating an answer.
- **Stage 22 Implementation Realization**:
  - Pure domain entities in `backend/app/domain/grounded_generation.py`: `AnswerCitation`, `AnswerProposition`, `GroundingValidationReport`, `AbstentionPayload`, `GenerationProvenance`, `GroundedAnswer`, `GroundedGenerationConfig`.
  - Orchestration service in `backend/app/services/grounded_qa_service.py`: `GroundedQAService` orchestrates pre-flight consent verification, citation integrity checks, independent NLI entailment via `GroundingValidatorProvider`, modality entailment validation via `ModalityEntailmentValidator`, bounded retry loops, multi-proposition partitioning for partial grounding, and domain abstention synthesis.
  - Strict non-leakage: `AnswerCitation` enforces opaque delivery tokens (`ev_`, `ev-`), strictly rejecting raw storage keys and paths (`s3://`, `/`, `\`).
  - Strict stage boundaries: Preserves 22-table database schema with zero migrations; public QA routes (`/v1/qa/*`) remain unmounted until external API finalization.

---

## Section 17 — Multilingual & Vernacular Implementation (Phase 7)

- **Language-Neutral Transliteration Architecture**: Original vernacular terminology preservation, derived transliterations, and validated aliases remain preserved. Transliteration architecture is language-neutral; ISO 15919 is not a mandatory architectural or implementation requirement.
- **Vernacular Primacy**: Original Tamil artisanal craft terminology is stored as the canonical source representation with native Tamil script (`term_native_script`).
- **Validated Aliases & Glosses**: Terms support validated phonetic aliases, regional dialect variants, and descriptive English functional glosses.
- **Non-Destructive Translation**: Translations are treated as derived representations via `TranslationProvider`; translated text never replaces or overwrites source evidence.
- **UTF-8 Database Collation**: PostgreSQL and FastAPI handle all strings with strict UTF-8 encoding.
- **Stage 23 Implementation Realization [COMPLETE/LOCKED]**:
  - Pure domain models in `backend/app/domain/multilingual.py`: `VernacularTerm`, `RegionalVariation`, `TermHistoryEntry`, `LanguageIdentityTag`, `PropositionFidelityReport`, `MultilingualTracePayload`, with enums `TermStatus`, `TermApprovalAuthority`, `TermCategory`, `TranslationFidelityStatus`, `FidelityViolationType`, `DisplayPolicy`.
  - Authoritative Primary Store in `backend/app/services/terms_service.py`: `VernacularGlossaryPrimaryStore` provides persistent file-backed storage initialized with baseline candidate Sikalnayakanpet Kalamkari terms (`கலம்`, `காசிம்`, `கரிசல்`, `கடுக்காய்`, `பொங்கல் பனை`, `கருப்பு மை`, `சூரை`, `வெள்ளை துணி`, `படாம் செய்தல்`). Baseline seeds are honestly cataloged as `PROVISIONAL` with `PROVISIONAL_SUGGESTION` authority pending master artisan workshop review and sign-off. Machine suggestions cannot be created as `APPROVED`, unapproved suggestions cannot overwrite canonical terms, regional variations are preserved without synthetic flattening, and immutable audit history is recorded in `change_history`.
  - Persistence Architecture & Concurrency Contract: File-backed persistence strictly preserves the 22-table database schema invariant without new migrations. The store detects stale versions (`_reload_if_modified_sync`), uses unique temporary staging files (`.<uuid>.tmp`) to prevent write collisions, and writes atomically via `os.fsync` and filesystem inode replacement. Persistence limitation: The optimistic version check is not an OS-level cross-process transaction lock; two independent processes could theoretically race between version validation and atomic replacement. Does not claim complete cross-process write serialization or guaranteed power-loss durability beyond what the atomic file replacement establishes.
  - Multilingual Service in `backend/app/services/terms_service.py`: `MultilingualService` coordinates `TranslationProvider` and `TransliterationProvider`, verifies terminology preservation (`TerminologyPreservationError`), formats dual-script displays, and processes Tanglish queries while preserving `raw_query` verbatim.
  - Propositional Fidelity Evaluation: `PropositionalFidelityValidator` adjudicates translation equivalence, flagging `MODALITY_SHIFT`, `NEGATION_REVERSAL`, `QUANTITY_DRIFT`, `CONDITION_ELIMINATION`, and `TERMINOLOGY_CORRUPTION`.
  - Boundary Preservation: Preserves the 22-table database schema with zero migrations; public `/v1/terms/*` routes remain unmounted until Stage 25 API finalization.


---

## Section 18 — Full Evaluation Harness Implementation (Phase 8)

The complete Phase 8 evaluation harness builds upon the early evaluation foundation to provide comprehensive offline benchmarking:

- **Benchmark Datasets**: Comprehensive golden benchmark datasets stored in `evaluation/benchmarks/` (full golden benchmark suites across the currently approved benchmark domains and datasets defined by Phase 8).
- **Evaluator Modules**:
  - `RetrievalEvaluator`: Precision@K, Recall@K, Mean Reciprocal Rank (MRR), nDCG across lexical, vector, and hybrid configurations.
  - `GroundingEvaluator`: Faithfulness ratio, citation precision, unsupported assertion rate.
  - `AbstentionEvaluator`: Abstention accuracy on unanswerable/out-of-domain probe queries.
  - `MultilingualEvaluator`: Vernacular terminology preservation rate across translations and transliterations.
- **Promotion Gating**: Automated benchmark runner compares candidate retrieval/model configurations against baseline thresholds; experimental strategies must demonstrate empirical superiority before promotion.
- **Stage 24 Implementation Realization [COMPLETE/LOCKED]**:
  - Full Phase 8 evaluation harness realized in `evaluation/`:
    - `SystemBenchmarkRunner` in `evaluation/runners/system_runner.py`: orchestrates benchmark loading, anti-leakage split integrity verification, authoritative consent compliance preflight via `verify_dataset_consent_compliance`, offline golden evaluations, custom retrieval callback evaluation, and multi-dataset suite execution emitting dual reports.
    - Multi-tradition golden benchmark fixtures suite in `evaluation/benchmarks/fixtures/`: includes `thanjavur_craft_benchmark_v1.jsonl` (Thanjavur dolls, Swamimalai bronze, wood carving) and `kalamkari_craft_benchmark_v1.jsonl` (mordants, fermented Kasim ink, bamboo kalam, anti-leakage grouping, multi-artisan variation, adversarial out-of-domain probes, and required modalities).
    - Modular domain evaluators in `evaluation/runners/evaluators.py`: `RetrievalEvaluator` (precision@K, recall@K, MRR, hit rate, MAP, nDCG, governance violations), `GroundingEvaluator` (faithfulness ratio, unsupported claim rate, citation precision & recall, modality entailment score, modality violation rate), `AbstentionEvaluator` (abstention accuracy, unsafe answer rate, false refusal rate), and `MultilingualEvaluator` (vernacular craft terminology preservation, cross-lingual proposition translation fidelity).
    - Promotion gating engine in `evaluation/compare.py`: `compare_evaluation_runs` enforces strict Phase 8 hierarchy, fail-closed handling on zero/insufficient samples, non-finite values (NaN/Inf), dataset provenance mismatches, Tier 1 mandatory safety floors, zero tolerance for governance violations, and threshold gating.
    - Asynchronous Celery evaluation tasks in `backend/app/workers/eval_tasks.py`: `run_benchmarks` and `compare_benchmarks` routed strictly to `QUEUE_EVAL_OFFLINE` (`eval_offline`) with sandbox payload sanitization.
    - Dual report storage in `evaluation/reports/storage.py`: persists structured JSON and human-readable Markdown reports with query-level telemetry and provenance.
    - Architectural boundary preservation: preserves the 22-table database schema with zero new migrations; `evaluation/` contains zero SQLAlchemy imports; zero evaluation routes mounted on the public FastAPI app shell until Stage 25 API finalization.


---

## Section 19 — External API Implementation & Contract Audit (Phase 10)

API contracts are implemented incrementally as underlying backend capabilities become operational, rather than waiting for all AI subsystems to complete:

- **Incremental Implementation Sequence**:
  - Health & Ping routes (`/health/*`) implemented with FastAPI shell (Stage 08).
  - Authentication & Session routes (`/v1/auth/*`) implemented with AuthN service (Stage 09).
  - Media ingestion routes (`/v1/ingest/*`) implemented with Ingestion service (Stage 14).
  - Review & curation routes (`/v1/review/*`) implemented with Review service (Stage 17).
  - Knowledge retrieval & claim routes (`/v1/claims/*`) implemented with Retrieval service (Stage 20).
  - Grounded Q&A routes (`/v1/qa/*`) implemented with Grounded Generation service (Stage 22).
  - Vernacular glossary routes (`/v1/terms/*`) implemented with Multilingual service (Stage 23).
- **Stage 25 Finalization & Contract Audit**:
  - Completeness audit verifying every route in `docs/API_CONTRACTS.md` is fully realized.
  - Consistency validation across parameter naming, pagination, and headers.
  - Error-model audit verifying standard JSON error structures and non-leaking internal traces.
  - End-to-end wire contract tests validating request/response schemas.

---

## Section 20 — Frontend Implementation Sequence (Phase 11)

The Next.js presentation tier is implemented as an untrusted client consuming the authoritative backend:

1. **Application Shell & Design System**: Layout, navigation, responsive typography, WCAG accessibility primitives, theme variables.
2. **Typed API Client Boundary**: `src/lib/api.ts` wrapping Fetch API with strict TypeScript interfaces mirroring Phase 10 schemas.
3. **Session State Management**: Presentation-level token handling; distinct from server state caching; zero infrastructure credentials.
4. **Learner Experience**:
   - Craft tradition explorer & technique catalog.
   - Multimedia player with evidence-linked timestamp/keyframe navigation via opaque `evidence_ref`.
   - Grounded Q&A conversation interface with expandable evidence inspection drawer and first-class abstention UI.
5. **Artisan Studio & Review Workspace**:
   - Media upload uploader with progress tracking.
   - Candidate claim drafting, variation view, and explicit attribution display.
   - Curator review adjudication interface.
6. **Accessibility Verification**: Keyboard navigation, screen-reader landmark audit, caption synchronization, non-color-only status indicators.

---

## Section 21 — Comprehensive Testing Strategy

Kaivinai enforces a comprehensive 17-tier testing strategy, anchored by an early CI quality foundation:

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                                 17-TIER TESTING STRATEGY                               │
├────┬─────────────────────────────┬────────────────────────────────────────────────────┤
│ 01 │ **Early CI Quality Checks** │ Formatting, linting, type-checking, basic unit test│
│ 02 │ **Unit Tests**              │ Pure functions, mathematical helpers, text parsers.│
│ 03 │ **Domain Entity Tests**     │ KnowledgeClaim transitions, relationship logic.    │
│ 04 │ **Repository Tests**        │ Async SQLAlchemy queries against ephemeral Postgres│
│ 05 │ **API Contract Tests**      │ Request/response validation against Phase 10 spec. │
│ 06 │ **Authorization Tests**     │ Contextual policy model (LEARNER, ARTISAN, ADMIN). │
│ 07 │ **Consent Revocation Tests**│ Verified exclusion from retrieval & processing.    │
│ 08 │ **Async Worker Tests**      │ Celery task execution, retry caps, dead-lettering. │
│ 09 │ **Ingestion Pipeline Tests**│ End-to-end media upload to candidate claim draft.  │
│ 10 │ **Retrieval Engine Tests**  │ Lexical, vector, and hybrid fusion ranking tests.  │
│ 11 │ **Grounding Firewall Tests**│ Entailment validation, citation checking, abstention│
│ 12 │ **Multilingual Tests**      │ Terminology preservation, transliteration tests.   │
│ 13 │ **Frontend Component Tests**│ UI component rendering and interaction assertions. │
│ 14 │ **Frontend Accessibility**  │ Automated axe-core audits, keyboard focus flows.   │
│ 15 │ **Integration Tests**       │ Gateway-to-worker-to-database interaction tests.   │
│ 16 │ **Architecture Compliance** │ Boundary enforcement, credential isolation tests.  │
│ 17 │ **Regression Benchmarks**   │ Phase 8 golden benchmark offline evaluation runs.  │
└────┴─────────────────────────────┴────────────────────────────────────────────────────┘
```

---

## Section 22 — Architecture Compliance Verification Tests

Dedicated **Architecture Compliance Tests** verify that system boundaries are strictly respected:

```python
# Conceptual Compliance Tests in backend/tests/compliance/

def test_frontend_has_no_database_drivers():
    """Verify Next.js package.json contains zero PostgreSQL, pgvector, or Redis drivers."""
    ...

def test_grounding_firewall_cannot_access_persistence():
    """Verify GroundedGenerationProvider context contains no DB session or credentials."""
    ...

def test_revoked_consent_excludes_unauthorized_processing():
    """Verify claims with revoked consent are excluded from retrieval per governance state."""
    ...

def test_presigned_url_resolves_only_opaque_token():
    """Verify raw S3 bucket names and keys are never returned in public API."""
    ...

def test_no_unapproved_candidate_in_learner_search():
    """Verify claims with status=CANDIDATE are invisible to public search."""
    ...

def test_candidate_generation_does_not_promote_canonical():
    """Verify extraction workers never directly create ARTISAN_APPROVED claims."""
    ...
```

---

## Section 23 — Implementation-Specific Decision Recording Protocol

During implementation, concrete choices (e.g., ORM session management pattern, CSS utility structure, local test runner configurations, UUIDv7 generation library) will be made.

Every significant implementation-specific decision must be recorded in `docs/DECISIONS.md` under an **Implementation Decisions Log** section using this format:

```markdown
### [IMP-YY-NN] Decision Title
- **Date**: YYYY-MM-DD
- **Subsystem**: [Subsystem name]
- **Category**: [IMPLEMENTATION-SPECIFIC / CONFIGURATION]
- **Decision**: [Concise statement of the choice made]
- **Rationale**: [Why this choice was selected]
- **Alternatives Considered**: [Other options evaluated]
- **Affected Subsystem**: [Files or packages impacted]
- **Reversibility**: [High / Medium / Low]
- **Status**: [PROPOSED / ADOPTED / DEPRECATED]
```

Routine implementation details must not pollute locked architecture specifications.

---

## Section 24 — Formal Architecture Change Protocol

If implementation reveals a genuine architectural defect or an unresolvable constraint in the locked architecture, the following stop-and-review protocol is mandatory:

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                        FORMAL ARCHITECTURE CHANGE PROTOCOL                             │
├────────────────────────────────────────────────────────────────────────────────────────┤
│ 1. STOP WORK                │ Immediately halt implementation on the affected task.    │
│ 2. CLASSIFY PROBLEM         │ Determine if issue is implementation, config, docs, or   │
│                             │ a genuine architectural conflict.                        │
│ 3. FIX ROUTINE ISSUES       │ If implementation/config/doc bug, resolve and continue.  │
│ 4. DOCUMENT CONFLICT        │ If genuine architectural conflict, author Conflict Brief.│
│ 5. IMPACT ANALYSIS          │ Evaluate downstream impacts across Phases 1–13.          │
│ 6. FORMAL AMENDMENT         │ Propose exact edits to architecture doc & DECISIONS.md.  │
│ 7. COMPATIBILITY AUDIT      │ Re-run Phase 1–13 compatibility audit across all phases. │
│ 8. FORMAL RE-LOCK           │ Update decision status to LOCKED following approval.     │
│ 9. RESUME IMPLEMENTATION    │ Re-align implementation task and resume coding.          │
└────────────────────────────────────────────────────────────────────────────────────────┘
```

> **Strict Prohibition**: Coding sessions are strictly forbidden from silently amending architecture documents, schemas, or locked decisions.

---

## Section 25 — Scope Control & Anti-Gold-Plating Rules

To ensure timely delivery of a student-built cultural heritage preservation system:
1. **No Speculative Abstractions**: Do not build generic multi-tenant frameworks, dynamic plugin architectures, or abstract database drivers. Build exactly what the locked architecture specifies.
2. **No Unrequested Refactoring**: Do not refactor previously completed and passing modules while working on a new task unless an explicit dependency bug requires it.
3. **No Premature Optimization**: Do not implement distributed caching or custom memory managers until Phase 8 benchmarks prove a bottleneck.
4. **Out-of-Scope Register**: If a valuable idea is conceived during coding, log it in the Future Work Register rather than implementing it immediately.

---

## Section 26 — Git & Checkpoint Strategy

Implementation progresses through fifteen discrete Git checkpoints:

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                             GIT CHECKPOINT MILESTONES                                  │
├─────────┬───────────────────────────────┬──────────────────────────────────────────────┤
│ CP-01   │ `feat(core): foundation`      │ Repo setup, early CI checks, config baseline │
│ CP-02   │ `feat(db): schema-migrations` │ Alembic migrations, Phase 3 schema realized  │
│ CP-03   │ `feat(auth): contextual-auth` │ AuthN capabilities, contextual policy engine │
│ CP-04   │ `feat(storage): s3-celery`    │ Object store client, Celery async workers    │
│ CP-05   │ `feat(adapters): phase9-mocks`│ 8 Phase 9 capability interfaces & mock mocks │
│ CP-06   │ `feat(ingest): media-pipeline`│ Ingestion endpoint, FFmpeg parser, SHA-256   │
│ CP-07   │ `feat(knowledge): candidate`  │ Candidate extraction, review, promotion flow │
│ CP-08   │ `feat(eval): early-foundation`│ Minimal evaluation foundation & benchmark load│
│ CP-09   │ `feat(retrieval): hybrid-eval`│ Promoted vector index, hybrid search fusion  │
│ CP-10   │ `feat(ai): grounded-firewall` │ Grounded generation & entailment validator   │
│ CP-11   │ `feat(multilingual): terms`   │ Vernacular glossary, language-neutral trans. │
│ CP-12   │ `feat(eval): full-harness`    │ Full Phase 8 evaluation runner & gating      │
│ CP-13   │ `feat(api): v1-contracts`     │ Phase 10 API audit, completeness & contracts │
│ CP-14   │ `feat(frontend): client-app`  │ Next.js app shell, explorer, grounded Q&A UI │
│ CP-15   │ `test(e2e): vertical-slice`   │ End-to-end golden path & CI hardening        │
└─────────┴───────────────────────────────┴──────────────────────────────────────────────┘
```

---

## Section 27 — Vertical Slice Strategy (End-to-End Golden Path)

Rather than waiting until the entire system is built to verify integration, the team will validate the **First End-to-End Vertical Slice** at Checkpoint 15:

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                        FIRST VERTICAL SLICE EXECUTION PATH                             │
├────────────────────────────────────────────────────────────────────────────────────────┤
│ 1. Artisan Upload           │ Synthetic Kalamkari video uploaded via Next.js uploader. │
│ 2. Async Extraction         │ Celery worker normalizes audio, extracts candidates.     │
│ 3. Artisan Approval         │ Artisan approves candidate claim ("Chay root mordant").  │
│ 4. Index Synchronization    │ Embeddings generated; retrieval index synchronized.      │
│ 5. Learner Inquiry          │ Learner submits question: "What mordant fixes red dye?"  │
│ 6. Hybrid Retrieval         │ Hybrid search retrieves approved claim & evidence anchor.│
│ 7. Grounded Generation      │ Entailment validator confirms claim entailment.          │
│ 8. Verified UI Emission     │ Learner UI displays answer with timecode citation.       │
└────────────────────────────────────────────────────────────────────────────────────────┘
```

- **Index Independence**: Step 4 synchronizes retrieval indexes using the promoted vector-index strategy without depending on a hardcoded HNSW assumption.
- **Zero Simulation**: The vertical slice must execute real code across all boundaries. No simulated responses or hardcoded shortcuts are permitted.

---

## Section 28 — Definition of Done (DoD)

An implementation task is considered **DONE** only when all of the following criteria are satisfied:

- [ ] **Code Complete**: Implementation fulfills all requirements specified in the task card.
- [ ] **Tests Passing**: All applicable required unit, integration, contract, and architecture-compliance tests pass, with no unresolved blocking failures.
- [ ] **Type Checked**: Static type checking passes according to the repository's configured type-checking policy.
- [ ] **Code Quality Verified**: Required linters and formatters pass according to repository configuration, with no unresolved blocking diagnostics.
- [ ] **API Contract Compliant**: Wire schemas strictly match Phase 10 contracts in `docs/API_CONTRACTS.md`.
- [ ] **Architecture Invariants Verified**: Applicable architectural invariants confirmed via compliance tests.
- [ ] **Zero Unauthorized Schema Changes**: Zero unapproved DDL migrations or table alterations introduced.
- [ ] **Zero Secret Leakage**: Zero passwords, tokens, or private keys committed to Git or client bundles.
- [ ] **Documentation Synchronized**: `docs/DECISIONS.md` updated with implementation-specific decisions if applicable.
- [ ] **Scope Enforced**: Zero unrelated features or speculative code added.

---

## Section 29 — Deferred Features & Future-Work Register

The following capabilities are explicitly **DEFERRED** from the core build and must not be implemented:

1. **Computer Vision Gesture Comparison**: Frame-by-frame 3D artisan hand pose tracking.
2. **Real-Time Pronunciation Coaching**: Interactive audio pitch tracking for vernacular Tamil terms.
3. **Live Collaborative Video Annotation**: Multi-user real-time WebSockets canvas drawing.
4. **Offline / PWA Background Sync**: Complex offline service workers for write operations.
5. **Decentralized Identity & Blockchain Provenance**: On-chain smart contract attestation of craft claims.
6. **Hardware Security Modules (HSM) & Confidential Computing**: Dedicated cryptographic hardware modules.
7. **Multi-Region Active-Active Database Replication**: Complex distributed multi-cloud database topologies.
8. **Kubernetes Cluster Deployments & Service Mesh**: Helm charts, service meshes, or distributed ingress controllers.
9. **GPU Cluster Management**: Dedicated on-premise GPU clusters.
10. **Multi-Cloud Deployment**: Multi-cloud orchestration.

---

## Section 30 — Detailed Stage-by-Stage Roadmap

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                        DETAILED STAGE-BY-STAGE ROADMAP                                 │
├───────┬───────────────────────────────┬──────────────────────┬─────────────────────────┤
│ Stage │ Objective                     │ Key Artifacts        │ Exit Criteria           │
├───────┼───────────────────────────────┼──────────────────────┼─────────────────────────┤
│ **01**│ Project Scaffolding & Tooling │ `pyproject.toml`,    │ [COMPLETE/LOCKED]       │
│       │ Setup                         │ `package.json`       │ Initialized cleanly.    │
├───────┼───────────────────────────────┼──────────────────────┼─────────────────────────┤
│ **02**│ Typed Settings & Config       │ `core/config.py`     │ [COMPLETE/LOCKED]       │
│       │                               │                      │ Fail-fast boot verified.│
├───────┼───────────────────────────────┼──────────────────────┼─────────────────────────┤
│ **03**│ Early Minimal CI Foundation   │ `.github/workflows/` │ [COMPLETE/LOCKED]       │
│       │                               │ or local CI scripts  │ CI quality gates pass.  │
├───────┼───────────────────────────────┼──────────────────────┼─────────────────────────┤
│ **04**│ Local Development Backing Svc │ `deploy/local/`      │ [COMPLETE/LOCKED]       │
│       │                               │ compose manifest     │ Runtime stack verified. │
├───────┼───────────────────────────────┼──────────────────────┼─────────────────────────┤
│ **05**│ DB Connection & Extension Init│ `db/session.py`      │ [COMPLETE/LOCKED]       │
│       │                               │                      │ Async pool & pgvector   │
│       │                               │                      │ operations verified.    │
├───────┼───────────────────────────────┼──────────────────────┼─────────────────────────┤
│ **06**│ Phase 3 Schema Migrations     │ Alembic scripts,     │ [COMPLETE/LOCKED]       │
│       │ (22 Authoritative Tables)     │ ORM models,          │ 22 tables, constraints  │
│       │                               │ `docs/DATA_MODEL.md` │ & migrations verified.  │
├───────┼───────────────────────────────┼──────────────────────┼─────────────────────────┤
│ **07**│ Domain / ORM Separation       │ `domain/*`, `db/*`   │ [COMPLETE/LOCKED]       │
│       │ (UUIDv7 Semantics)            │                      │ Domain entities enforce │
│       │                               │                      │ invariants decoupled DB.│
├───────┼───────────────────────────────┼──────────────────────┼─────────────────────────┤
│ **08**│ FastAPI Monolith App Shell    │ `main.py`, health    │ [COMPLETE/LOCKED]       │
│       │                               │ probes               │ `/health/ready` returns │
│       │                               │                      │ 200 with DB/Redis check.│
├───────┼───────────────────────────────┼──────────────────────┼─────────────────────────┤
│ **09**│ AuthN & Session Capabilities  │ `services/auth_*.py` │ [COMPLETE/LOCKED]       │
│       │ (Implementation-Specific)     │                      │ Token issuance, auth, & │
│       │                               │                      │ fail-closed Redis shared│
│       │                               │                      │ revocation verified.    │
├───────┼───────────────────────────────┼──────────────────────┼─────────────────────────┤
│ **10**│ Contextual Authorization Model│ `policy_service.py`  │ [COMPLETE/LOCKED]       │
│       │ & Consent Enforcement         │                      │ Contextual policy tests │
│       │                               │                      │ pass; fail-closed check.│
├───────┼───────────────────────────────┼──────────────────────┼─────────────────────────┤
│ **11**│ S3 Storage & Presigned URLs   │ `adapters/storage/`  │ [COMPLETE/LOCKED]       │
│       │                               │                      │ Atomic immutability and │
│       │                               │                      │ opaque tokens verified. │
├───────┼───────────────────────────────┼──────────────────────┼─────────────────────────┤
│ **12**│ Celery Worker Sandbox         │ `workers/celery_*.py`│ [COMPLETE/LOCKED]       │
│       │                               │                      │ Tasks execute & report; │
│       │                               │                      │ payload safety verified.│
├───────┼───────────────────────────────┼──────────────────────┼─────────────────────────┤
│ **13**│ Phase 9 Capability Adapters   │ `adapters/*`         │ [COMPLETE/LOCKED]       │
│       │ (All 8 Interfaces & Mocks)    │                      │ All 8 interfaces and    │
│       │                               │                      │ mock adapters verified. │
├───────┼───────────────────────────────┼──────────────────────┼─────────────────────────┤
│ **14**│ Media Ingestion & Integrity   │ `ingestion_service`  │ [COMPLETE/LOCKED]       │
│       │ (Incremental /v1/ingest API)  │                      │ SHA-256 deduplication   │
│       │                               │                      │ and endpoint verified.  │
├───────┼───────────────────────────────┼──────────────────────┼─────────────────────────┤
│ **15**│ FFmpeg Media Transcoding      │ `transcode_tasks.py` │ [COMPLETE/LOCKED]       │
│       │                               │                      │ Video normalized, audio │
│       │                               │                      │ split, keyframes saved. │
├───────┼───────────────────────────────┼──────────────────────┼─────────────────────────┤
│ **16**│ Candidate Extraction Pipeline │ `extraction_tasks.py`│ [COMPLETE/LOCKED]       │
│       │ (Candidate != Canonical)      │                      │ Extraction run outputs  │
│       │                               │                      │ anchored CANDIDATES.    │
├───────┼───────────────────────────────┼──────────────────────┼─────────────────────────┤
│ **17**│ Epistemic Review & Promotion  │ `review_service.py`  │ [COMPLETE/LOCKED]       │
│       │ (Incremental /v1/review API)  │                      │ Artisan review promotes │
│       │                               │                      │ claim to canonical.     │
├───────┼───────────────────────────────┼──────────────────────┼─────────────────────────┤
│ **18**│ Minimal Evaluation Foundation │ `evaluation/config/`,│ [COMPLETE/LOCKED]       │
│       │                               │ `evaluation/runners/`│ Benchmark loader and    │
│       │                               │                      │ metric runners verify.  │
├───────┼───────────────────────────────┼──────────────────────┼─────────────────────────┤
│ **19**│ Embedding & Index Sync        │ `services/embed_*.py`│ Approved claims indexed │
│       │ (Promoted Vector Index)       │                      │ per promoted strategy.  │
├───────┼───────────────────────────────┼──────────────────────┼─────────────────────────┤
│ **20**│ Hybrid Retrieval Engine       │ `retrieval_service`  │ Lexical + vector fusion │
│       │ (Promoted Fusion Strategy)    │ (Incremental API)    │ returns ranked claims.  │
├───────┼───────────────────────────────┼──────────────────────┼─────────────────────────┤
│ **21**│ Evidence Bundle Assembly      │ `evidence_service`   │ [COMPLETE/LOCKED]       │
│       │                               │                      │ RetrievedEvidenceBundle │
│       │                               │                      │ assembled with bounds.  │
├───────┼───────────────────────────────┼──────────────────────┼─────────────────────────┤
│ **22**│ Grounded Generation Firewall  │ `grounded_qa_service`│ [COMPLETE/LOCKED]       │
│       │ (Incremental /v1/qa API)      │                      │ Entailment validator    │
│       │                               │                      │ passes grounded answers.│
├───────┼───────────────────────────────┼──────────────────────┼─────────────────────────┤
│ **23**│ Multilingual Engine & Glossary│ `services/terms_*.py`│ Tamil script, glosses,  │
│       │ (Language-Neutral Translit.)  │ (Incremental API)    │ and aliases preserved.  │
├───────┼───────────────────────────────┼──────────────────────┼─────────────────────────┤
│ **24**│ Full Evaluation Harness       │ `evaluation/`        │ [COMPLETE/LOCKED]       │
│       │ (Promotion Gating Authority)  │                      │ Benchmark suite runs and│
│       │                               │                      │ gates promotions.       │
├───────┼───────────────────────────────┼──────────────────────┼─────────────────────────┤
│ **25**│ Phase 10 API Finalization &   │ `api/v1/*` master    │ [COMPLETE/LOCKED]       │
│       │ Consistency Audit             │ audit suite          │ 50 contract tests pass. │
├───────┼───────────────────────────────┼──────────────────────┼─────────────────────────┤
│ **26**│ Next.js App Shell & API Client│ `frontend/src/*`     │ [COMPLETE/LOCKED]       │
│       │ (Untrusted Client Boundary)   │                      │ App boots; typed client │
│       │                               │                      │ calls backend.          │
├───────┼───────────────────────────────┼──────────────────────┼─────────────────────────┤
│ **27**│ Learner & Artisan UI          │ `frontend/src/app/`  │ [COMPLETE/LOCKED]       │
│       │                               │                      │ Search, media, studio,  │
│       │                               │                      │ a11y, 33 tests pass.    │
├───────┼───────────────────────────────┼──────────────────────┼─────────────────────────┤
│ **28**│ Dual-Stream Observability     │ `core/logging.py`,   │ [COMPLETE/LOCKED]       │
│       │                               │ `core/audit.py`      │ Structured JSON & post- │
│       │                               │                      │ commit audit streaming. │
├───────┼───────────────────────────────┼──────────────────────┼─────────────────────────┤
│ **29**│ Vertical Slice & CI Hardening │ `tests/e2e/`, CI     │ [COMPLETE/LOCKED]       │
│       │ (End-to-End & CI Pipeline)    │ workflows            │ Slices A–F and 9-step   │
│       │                               │                      │ golden path pass;       │
│       │                               │                      │ hardened CI services.   │
└───────┴───────────────────────────────┴──────────────────────┴─────────────────────────┘
```

---

## Section 31 — First Build Milestone (Milestone 1 Specification)

The first implementation milestone establishes the foundational development baseline without constructing user-facing UI features:

### Milestone 1 Objective
Establish a fully reproducible local development environment with passing test runners, early CI quality checks, strongly typed configuration, database connectivity, applied Phase 3 schema migrations, and a healthy FastAPI application shell.

### Milestone 1 Components
1. **Repository Layout**: Initial directory skeleton (`backend/`, `frontend/`, `docs/`, `evaluation/`, `deploy/`).
2. **Python Environment**: `pyproject.toml` with Poetry or Pip dependencies (FastAPI, Uvicorn, SQLAlchemy 2.0, Asyncpg, Pydantic v2, Celery, Redis, Pytest).
3. **TypeScript Environment**: `package.json` for Next.js 14+ with React 18+ and TypeScript strict configuration.
4. **Early CI Quality Checks**: Automated checks for formatting, linting, type-checking, and basic unit test execution.
5. **Local Compose Baseline**: `deploy/local/docker-compose.yml` declaring PostgreSQL 16 + pgvector, Redis 7, and MinIO.
6. **Configuration Primitives**: `backend/app/core/config.py` validating database, Redis, and storage environment variables.
7. **Alembic Migrations**: Initial migration sequence realizing Phase 3 tables, vector extensions, and constraints.
8. **FastAPI Application Shell**: `backend/app/main.py` initializing the ASGI app, CORS, error handlers, and `/health/*` probes.
9. **Test Runner Baseline**: Pytest running against ephemeral PostgreSQL and validating database connectivity.

---

## Section 32 — Phase 1–13 Readiness & Compatibility Audit

| Phase | Subsystem Dimension | Readiness & Compliance Audit |
|---|---|---|
| **Phase 1** | Product Vision & Artisan Primacy | **COMPATIBLE.** Implementation plan enforces artisan authority, evidence grounding, and craft-preservation priorities. |
| **Phase 2** | Knowledge Architecture | **COMPATIBLE.** Multi-artisan variations, atomic claims, and global catalogs mapped to explicit domain entities distinct from ORM mappings. |
| **Phase 3** | PostgreSQL Data Architecture | **COMPATIBLE. Zero schema changes.** Plan translates Phase 3 schema verbatim into Alembic migrations. Flexible migration grouping; UUIDv7 generation library implementation-specific. |
| **Phase 4** | Ingestion & Extraction | **COMPATIBLE.** Candidate extraction $\neq$ Canonical knowledge. Celery background workers isolate compute-heavy FFmpeg transcoding; ExtractionRun tracking preserved. |
| **Phase 5** | Retrieval Subsystem | **COMPATIBLE.** Hybrid retrieval engine realizes lexical + vector retrieval with promoted fusion/ranking strategy. RRF remains experimental; vector index strategy evaluated via Phase 8. |
| **Phase 6** | Grounded Generation Firewall | **COMPATIBLE.** GroundedGeneration receives only authorized RetrievedEvidenceBundle; zero direct DB/storage credentials. Modality-aware entailment validator and abstention preserved. |
| **Phase 7** | Multilingual Architecture | **COMPATIBLE.** Language-neutral transliteration architecture; original vernacular Tamil terminology preserved; derived transliterations and validated aliases preserved. |
| **Phase 8** | Evaluation Framework | **COMPATIBLE.** Early minimal evaluation foundation established at Stage 18; full evaluation harness and promotion gating at Stage 24. Evaluation governs experimental choices. |
| **Phase 9** | Model Strategy & Selection | **COMPATIBLE.** All eight Phase 9 capability interfaces preserved (`SpeechToTextProvider`, `EmbeddingProvider`, `RerankerProvider`, `ExtractionProvider`, `GroundedGenerationProvider`, `GroundingValidatorProvider`, `TranslationProvider`, `TransliterationProvider`). Deterministic mock adapters. |
| **Phase 10** | API Contracts & Boundaries | **COMPATIBLE.** Endpoints implemented incrementally alongside backend services; Stage 25 performs completeness, consistency, error-model audit, and wire contract tests. |
| **Phase 11** | Frontend Architecture | **COMPATIBLE.** Next.js deployed as untrusted presentation client; server cache distinct from UI state; zero direct database, Redis, or storage access. |
| **Phase 12** | Security & Governance | **COMPATIBLE.** Contextual authorization model (Identity → Role → Resource → Consent → Rights → Policy); authentication library implementation-specific; consent revocation semantic requirements preserved. |
| **Phase 13** | Infrastructure & Operations | **COMPATIBLE.** Managed container topology, local Compose baseline, dual-stream observability, and environment separation faithfully preserved. |

**Explicit Confirmation**:
- **NO ARCHITECTURE PHASES REOPENED.**
- **NO DATABASE SCHEMA MODIFIED.**
- **NO PRODUCTION IMPLEMENTATION CREATED.**

---

## Section 33 — Final Status Statement

### Audit Verification
1. Repository confirmed as sole source of truth: **VERIFIED.**
2. Phases 1–13 architectural specifications strictly respected: **VERIFIED.**
3. No locked architectural decisions reopened or modified: **VERIFIED.**
4. No database schema changes, migrations, or DDL modifications introduced: **VERIFIED.**
5. No infrastructure implementation code, Dockerfiles, or manifests generated: **VERIFIED.**
6. Master dependency sequence across all 29 stages fully articulated: **VERIFIED.**
7. First build milestone precisely defined: **VERIFIED.**

### Status Statement
**PHASE 14: IMPLEMENTATION & INTEGRATION PLAN — LOCKED**

---
*End of Phase 14 Implementation Specification Document.*
