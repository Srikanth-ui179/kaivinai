# KAIVINAI — PHASE 10: API CONTRACTS & SERVICE BOUNDARIES ARCHITECTURE
## Authoritative Architecture Specification (PHASE 10: API CONTRACTS & SERVICE BOUNDARIES — LOCKED)

---

## Executive Summary & Central Architectural Principle

The central architectural mandate of Phase 10 is:

> **"API contracts define stable boundaries between responsibilities. Internal implementations may evolve without forcing unrelated subsystems to change."**

Throughout Phases 1–9, Kaivinai has defined its foundational principles:
- **Presentation Layer**: Next.js + React + TypeScript (untrusted client environment).
- **Authoritative Orchestration Core**: FastAPI + Python (sole system gatekeeper and policy enforcement boundary).
- **System of Record**: PostgreSQL + pgvector + PostgreSQL Full-Text Search (relational and vector persistence).
- **Canonical Evidence Vault**: S3-compatible object storage (immutable master artisan media).
- **Asynchronous Task Queue**: Redis + Celery (background extraction, transcription, and indexing).
- **AI Capabilities**: Provider-agnostic capability interfaces, decoupled provenance, independent validation paths, and empirical evaluation gates.
- **Craft Knowledge Authority**: Original artisan media is canonical evidence; `KnowledgeClaim` is the atomic unit of documented knowledge; artisan authority governs canonical craft knowledge; AI models possess zero independent authority; multi-artisan variations must not be silently merged.

Phase 10 connects these subsystems. Rather than generating an exhaustive, sprawling catalog of 150 generic CRUD endpoints, this specification defines the **ownership models, trust boundaries, message schemas, and operational protocols** governing how clients, services, background workers, and AI capabilities interact.

```
┌──────────────────────────────────────────────────────────────────────────────────┐
│                               NEXT.JS FRONTEND                                   │
│            (Presentation, User Input, Playback Controls, Review UI)              │
└────────────────────────────────────────┬─────────────────────────────────────────┘
                                         │  HTTP / JSON (Explicit Typed Schemas)
                                         ▼
┌──────────────────────────────────────────────────────────────────────────────────┐
│                       FASTAPI AUTHORITATIVE GATEWAY                              │
│       (Authentication, Authorization, Rate Limiting, Request Validation)         │
├──────────────────────────────────────────────────────────────────────────────────┤
│                         MODULAR SERVICE BOUNDARIES                               │
│  ┌───────────────────────┬──────────────────────────┬─────────────────────────┐  │
│  │   Identity & Access   │    Craft & Tradition     │  Artisan & Contributor  │  │
│  ├───────────────────────┼──────────────────────────┼─────────────────────────┤  │
│  │    Media Vault API    │  Ingestion Orchestrator  │  Knowledge & Lifecycle  │  │
│  ├───────────────────────┼──────────────────────────┼─────────────────────────┤  │
│  │   Review & Govern     │    Phase 5 Retrieval     │   Phase 6 Generation    │  │
│  ├───────────────────────┼──────────────────────────┼─────────────────────────┤  │
│  │  Multilingual Engine  │    Evaluation Harness    │     Model Operations    │  │
│  └───────────────────────┴──────────────────────────┴─────────────────────────┘  │
└────────────┬─────────────────────────┬─────────────────────────────┬─────────────┘
             │                         │                             │
             ▼                         ▼                             ▼
   ┌───────────────────┐     ┌───────────────────┐         ┌───────────────────┐
   │    POSTGRESQL     │     │ S3 OBJECT STORAGE │         │   REDIS / CELERY  │
   │  System of Record │     │  Immutable Media  │         │   Async Pipeline  │
   └───────────────────┘     └───────────────────┘         └─────────┬─────────┘
                                                                     │
                                                                     ▼
                                                           ┌───────────────────┐
                                                           │  AI CAPABILITIES  │
                                                           │ (Phase 9 Adapters)│
                                                           └───────────────────┘
```

---

## Section 1 — Core API Architectural Principles

### 1.1 FastAPI as the Authoritative Backend Boundary
FastAPI serves as the sole authoritative ingress gatekeeper for all external requests. No client (web, mobile, or external integration) may circumvent FastAPI to read from or write to PostgreSQL, Redis, S3, or internal AI model providers. FastAPI is responsible for enforcing all authentication, authorization, consent validation, rate limiting, request validation, and provenance recording before dispatching operations to internal domains.

### 1.2 Frontend / Backend Separation
The Next.js application is strictly a presentation and interaction layer. It runs in an untrusted client context. It is explicitly prohibited from:
1. Directly querying PostgreSQL or pgvector.
2. Interacting directly with Redis queues or Celery workers.
3. Invoking AI foundation model APIs directly.
4. Making autonomous authorization or entitlement decisions.
5. Determining whether an unapproved claim should be promoted to canonical status.
6. Fabricating or asserting authoritative provenance metadata.

### 1.3 Principle of Least Authority
Every API boundary operates on the principle of least privilege. An endpoint exposes only the minimum fields required for the authorized client role. Sensitive metadata (e.g., restricted artisan contact details, internal vector embeddings, raw extraction signals, unredacted model prompts, private research tags) must never leak across boundary interfaces.

### 1.4 Explicit Contracts and Strict Schema Validation
All requests and responses crossing the FastAPI boundary are defined by explicit, statically typed schemas. No untyped dictionaries, raw JSON blobs, or dynamic payload pass-throughs are permitted. Ingress requests failing schema validation are rejected at the gateway before triggering database transactions or downstream compute.

### 1.5 Provenance Preservation
Every operation that reads, transforms, generates, or reviews craft knowledge must capture and preserve applicable provenance dimensions. The API layer ensures that:
- Human inputs capture actor identity, craft context, and timestamps.
- AI operations capture model, pipeline, configuration, prompt, media, and retrieval identities (where applicable).
- Dimensions that are not applicable (e.g., evaluation dataset ID during production learner queries) must **not** be fabricated.
- Sufficient metadata exists to reproduce or audit results decades into the future.

### 1.6 Authorization Before Sensitive Operations
Authentication ("Who are you?") is strictly separated from Authorization ("What are you permitted to see?") and Consent/Usage Rights ("What is the system permitted to do with this artisan's knowledge?"). Authorization checks occur server-side before executing database queries or dispatching downstream jobs. Client-provided identifiers are never trusted blindly.

### 1.7 Synchronous vs. Asynchronous Separation
Synchronous operations are bounded request/response interactions where the client expects an immediate result. Long-running or resource-intensive operations use asynchronous job semantics. Latency targets remain configuration and empirical evaluation concerns rather than architectural invariants.

### 1.8 Semantic Idempotency and Retry Safety
Any operation that alters system state (media uploads, ingestion dispatches, claim reviews, canonical promotions) must support semantic idempotency. Retrying an identical request (due to network drops, client timeouts, or gateway retries) must produce identical outcomes without duplicating records, spawning redundant ingestion runs, or recording duplicate governance decisions.

### 1.9 Domain Error Semantics vs. Technical Failures
A fundamental distinction is drawn between a **technical failure** (e.g., database connection failure, malformed payload, rate limit exhaustion) and a **valid domain outcome** (e.g., grounding abstention due to lack of verified evidence, authorization denial, consent scope boundary). Abstention is represented as a valid domain result and is not treated as an infrastructure failure. The mapping to specific HTTP status codes (such as HTTP 200 with `answer_status = 'ABSTAINED'`) is an API contract representation convention rather than a deep architectural invariant.

### 1.10 API Versioning Decoupled from Internal Subsystem Versions
The API contract version (`/v1`) represents the external wire contract between client and gateway. It is strictly decoupled from internal schema versions, pipeline versions, model checkpoint tags, prompt template versions, or benchmark dataset IDs.

### 1.11 Boundary Responsibilities Summary

| Domain | Responsible For | Strictly Prohibited From |
|---|---|---|
| **API Layer** | Session authentication, authorization enforcement, schema validation, rate limiting, orchestration dispatch, response shaping, HTTP error mapping, request telemetry correlation. | Inventing craft knowledge, bypassing artisan review, deciding model truth, promoting claims autonomously, executing raw database CRUD on internal tables. |
| **Frontend** | Rendering UI components, managing local presentation state, client-side input validation, streaming display, handling media playback and seeking. | Bypassing FastAPI, storing database connection strings, calling AI providers directly, deciding access rights, mutating canonical data. |
| **Worker Subsystem** | Media transcoding, signal extraction, transcription, embedding generation, candidate proposition mining, offline evaluation benchmarking. | Directly exposing endpoints to clients, promoting candidate claims to canonical status without human governance, bypassing consent scopes. |

---

## Section 2 — Logical Service & Subsystem Boundaries

To prevent architectural degradation into an unmanageable distributed microservice architecture, Kaivinai defines **logical service boundaries** within a modular FastAPI monolithic architecture. Internal subsystems communicate via structured, in-process Python capability interfaces, while background tasks communicate via typed Celery message payloads.

```
┌──────────────────────────────────────────────────────────────────────────────────┐
│                   LOGICAL SUBSYSTEM DECOMPOSITION MATRIX                         │
├────┬──────────────────────────┬─────────────────────────────────────────────────┤
│ ID │ Subsystem Domain         │ Core Responsibility & Persistence Authority     │
├────┼──────────────────────────┼─────────────────────────────────────────────────┤
│ A  │ Identity & Access        │ User sessions, API keys, role enforcement.      │
│ B  │ Craft & Tradition        │ Craft traditions, lineages, community metadata. │
│ C  │ Artisan & Contributor    │ Master profiles, consent grants, revocations.   │
│ D  │ Media Vault              │ Master asset registration, pre-signed tokens.   │
│ E  │ Ingestion Pipeline       │ Multimodal signal extraction, candidate mining. │
│ F  │ Knowledge Subsystem      │ KnowledgeClaim lifecycle, versioning, graph.    │
│ G  │ Review & Governance      │ Artisan approvals, corrections, rejections.     │
│ H  │ Retrieval Engine         │ Hybrid search, candidate pruning, evidence ref. │
│ I  │ Grounded Generation      │ Synthesis, proposition grounding, abstention.   │
│ J  │ Multilingual Engine      │ Vernacular Tamil, transliteration, terminology. │
│ K  │ Evaluation Harness       │ Offline benchmark runs, regression suites.      │
│ L  │ Model Operations         │ Capability adapters, telemetry, fallbacks.      │
│ M  │ Health & Observability   │ Gateway metrics, structured traces, health.     │
└────┴──────────────────────────┴─────────────────────────────────────────────────┘
```

### Detailed Subsystem Specifications

#### A. Identity & Access Domain
- **Ownership**: Authentication tokens, session context, role assignment (`LEARNER`, `ARTISAN`, `CURATOR`, `ADMIN`, `SERVICE`).
- **Inputs**: User credentials, session tokens, authorization headers.
- **Outputs**: Verified `SecurityContext` containing user ID, role, and authorized scopes.
- **Persistence Authority**: User records, session states, API token hashes.
- **Dependencies**: PostgreSQL.
- **Administrative Role Boundary**: Administrative privileges (`ADMIN`) pertain strictly to platform infrastructure operations, user account lifecycle management, and system configuration. Administrative privileges do not grant:
  1. Epistemic authority over canonical craft knowledge.
  2. The ability to override artisan approvals, corrections, or rejections.
  3. The ability to bypass artisan consent scopes.
  4. Access to restricted craft knowledge without explicit authorization.
  5. The ability to authorize prohibited model processing paths.
  Detailed administrative permissions beyond basic platform operations are classified as implementation-specific/deferred.
- **Forbidden**: Granting permissions without database verification; evaluating craft authority; overriding artisan decisions via administrative role.

#### B. Craft & Tradition Domain
- **Ownership**: Taxonomic definitions of craft practices (e.g., Sikalnayakanpet Kalamkari, Thanjavur Painting), material taxonomies, and geographic lineage.
- **Inputs**: Tradition queries, community profile requests.
- **Outputs**: Tradition hierarchy, authorized practice descriptors, regional metadata.
- **Persistence Authority**: `traditions`, `craft_categories`, `materials`.
- **Dependencies**: PostgreSQL.
- **Forbidden**: Merging distinct craft variations into artificial generic definitions.

#### C. Artisan & Contributor Domain
- **Ownership**: Artisan master identities, workshop associations, biographical records, and explicit consent deeds.
- **Inputs**: Artisan registration, workshop updates, consent grant/revocation commands.
- **Outputs**: Artisan public profiles, consent status verification records.
- **Persistence Authority**: `artisans`, `consent_records`.
- **Dependencies**: PostgreSQL.
- **Forbidden**: Allowing public access to private artisan contact data; modifying consent scopes without artisan signature/action.

#### D. Media Vault Domain
- **Ownership**: Registration, physical integrity verification, access authorization, and delivery URL tokenization for master audio, video, and photograph assets.
- **Inputs**: Upload initialization requests, asset completion notifications, evidence resolution requests.
- **Outputs**: Pre-signed upload parameters, time-limited secure playback/streaming URLs, opaque `evidence_ref` resolutions.
- **Persistence Authority**: `media_assets`, `media_segments`.
- **Dependencies**: PostgreSQL, S3-compatible Object Storage.
- **Forbidden**: Exposing internal S3 bucket names, storage keys, or raw filesystem paths to external clients; mutating media binary content (master media is immutable).

#### E. Ingestion Pipeline Domain
- **Ownership**: Coordinating asynchronous decomposition of master media: audio transcription, visual frame extraction, multimodal alignment, and candidate knowledge extraction.
- **Inputs**: Ingestion dispatch requests referencing registered `media_asset_id` and applicable consent scopes.
- **Outputs**: `IngestionRun` records, candidate claims, extraction confidence metrics, raw signal artifacts.
- **Persistence Authority**: `ingestion_runs`, `candidate_claims`, `extraction_signals`.
- **Dependencies**: Redis, Celery, Media Vault, Model Operations.
- **Forbidden**: Direct promotion of candidate claims to canonical status; executing extraction on media lacking explicit AI processing consent.

#### F. Knowledge Subsystem Domain
- **Ownership**: The atomic unit of documented knowledge (`KnowledgeClaim`), claim versions, relational edges (`VARIES_FROM`, `CORROBORATES`, `CONTRADICTS`), and evidence anchor bindings.
- **Inputs**: Canonical claim queries, candidate promotion payloads from Governance, version change requests.
- **Outputs**: Approved `KnowledgeClaim` records, claim dependency graphs, full claim version histories.
- **Persistence Authority**: `knowledge_claims`, `claim_versions`, `claim_evidence_anchors`, `claim_relationships`.
- **Dependencies**: PostgreSQL.
- **Forbidden**: Direct mutation of approved claims outside governance review; deleting historical claim versions; merging conflicting claims into an artificial synthesis.

#### G. Review & Governance Domain
- **Ownership**: Adjudication workflows for candidate claims, community corrections, disputed claims, and canonical promotion.
- **Inputs**: Review actions (`APPROVE`, `REJECT`, `CORRECT`, `FLAG`), artisan voice notes, review commentary.
- **Outputs**: Review audit log, promotion events, rejection records.
- **Persistence Authority**: `claim_reviews`, `governance_audit_log`.
- **Dependencies**: Knowledge Subsystem, Identity & Access.
- **Forbidden**: Allowing curator votes to override artisan decisions; deleting rejected candidates without verifying authorized data retention scopes.

#### H. Retrieval Engine Domain (Phase 5)
- **Ownership**: Lexical, semantic, and relational search over approved knowledge claims; candidate pruning; early eligibility gating; late evidence validation; assembly of `RetrievedEvidenceBundle`.
- **Inputs**: Normalized query, language, craft scope, user authorized scopes.
- **Outputs**: Authorized, hydrated `RetrievedEvidenceBundle`, opaque evidence references, retrieval trace ID.
- **Persistence Authority**: Read-only access to `knowledge_claims`, `pgvector` indices, FTS indices; writes to `retrieval_traces`.
- **Dependencies**: PostgreSQL, pgvector, Model Operations (Embedding & Reranker providers).
- **Forbidden**: Generating natural language answers; returning unapproved or unconsented claims; exposing raw vector distances as "truth scores".

#### I. Grounded Generation Domain (Phase 6)
- **Ownership**: Evidence-bound natural language synthesis; proposition-level decomposition; multi-layer grounding validation; graceful abstention.
- **Inputs**: `RetrievedEvidenceBundle`, normalized query, requested language.
- **Outputs**: Grounded answer prose, proposition citation bindings, grounding verdict (`FULLY_GROUNDED`, `PARTIALLY_GROUNDED`, `ABSTAINED`), validation report.
- **Persistence Authority**: Writes to `generation_traces`.
- **Dependencies**: Retrieval Engine (ingress only), Model Operations (Generation & Validation providers).
- **Forbidden**: Direct connection to PostgreSQL/pgvector; retrieving evidence independently; inventing craft facts from pretrained world knowledge; answering when evidence is insufficient.

#### J. Multilingual Engine Domain (Phase 7)
- **Ownership**: Vernacular Tamil preservation, transliteration representations, validated aliases, Tanglish normalization, cross-lingual equivalence verification.
- **Inputs**: Raw query string, audio transcription tokens, answer text, source/target language codes.
- **Outputs**: Normalized text, transliterated representations, verified terminology glossary bindings.
- **Persistence Authority**: `craft_glossary`, `transliteration_maps`.
- **Dependencies**: PostgreSQL, Model Operations (Translation & Transliteration providers).
- **Forbidden**: Replacing native Tamil terminology with generic English approximations; altering semantic claim propositions during translation.

#### K. Evaluation Harness Domain (Phase 8)
- **Ownership**: Execution of offline, non-live benchmark evaluation suites; regression detection; generation metrics calculation (Faithfulness, Terminology Accuracy, Abstention Precision).
- **Inputs**: Benchmark dataset identifier, candidate pipeline/model configuration, evaluation run triggers.
- **Outputs**: Comprehensive evaluation reports, regression alerts, metric distributions.
- **Persistence Authority**: `evaluation_datasets`, `evaluation_runs`, `evaluation_results`.
- **Dependencies**: Model Operations, Retrieval Engine, Grounded Generation.
- **Forbidden**: Live learner traffic interference; dynamic runtime model switching; treating model-based evaluators as epistemic craft authorities.

#### L. Model Operations Domain (Phase 9)
- **Ownership**: Typed capability adapter boundaries covering the exact eight Phase 9 capability interfaces (`SpeechToTextProvider`, `EmbeddingProvider`, `RerankerProvider`, `ExtractionProvider`, `GroundedGenerationProvider`, `GroundingValidatorProvider`, `TranslationProvider`, `TransliterationProvider`), provider fallbacks, decoupled provenance recording, rate/quota limiting.
- **Inputs**: Standardized capability invocation requests from internal services.
- **Outputs**: Typed model outputs, complete execution telemetry metadata.
- **Persistence Authority**: Writes to `model_execution_logs`.
- **Dependencies**: External model APIs, local model runtimes.
- **Subsystem vs. Capability Adapter Boundary**: Logical domain boundaries—such as Retrieval (Phase 5), Ingestion (Phase 4), Review/Governance, and Evaluation (Phase 8)—are architectural orchestration and subsystem boundaries, not model provider capability adapters. They may invoke model capabilities through the adapters, but are not themselves model provider adapters.
- **Forbidden**: Hardcoding vendor-specific logic in domain services; bypassing grounding or consent during fallback; fabricating missing provenance dimensions.

#### M. Health & Observability Domain
- **Ownership**: System liveness/readiness probes, distributed trace correlation, gateway metrics, infrastructure telemetry.
- **Inputs**: HTTP probe pings, internal subsystem telemetry events.
- **Outputs**: Health status reports, Prometheus-compatible metrics, distributed trace context.
- **Persistence Authority**: Ephemeral metrics buffers, OpenTelemetry forwarders.
- **Dependencies**: Redis, PostgreSQL, External Storage probes.
- **Forbidden**: Emitting sensitive craft knowledge, artisan personal data, or restricted media content in telemetry logs.

---

## Section 3 — Frontend → FastAPI Boundary

The interaction between the Next.js client and the FastAPI backend is mediated strictly by HTTP/REST contracts with JSON payloads (supplemented by Server-Sent Events for progressive streaming).

```
   NEXT.JS CLIENT                            FASTAPI GATEWAY
┌─────────────────────┐                   ┌─────────────────────┐
│ 1. User Action      │                   │                     │
│    (Ask Question)   │ ── POST /query ─► │ 2. Validate Session │
│                     │                   │ 3. Check Scope      │
│                     │                   │ 4. Run Retrieval    │
│                     │                   │ 5. Synthesize & Val │
│ 7. Render Answer &  │ ◄── 200 OK ────── │ 6. Shape Response   │
│    Evidence Cards   │   (JSON / SSE)    │                     │
└─────────────────────┘                   └─────────────────────┘
```

### 3.1 Strict Ingress Boundary Rules
1. **No Direct Database Querying**: The Next.js client has zero network access or credentials to PostgreSQL or pgvector. All database interactions occur through FastAPI service handlers.
2. **No Direct Storage Access**: Next.js cannot read or write directly to S3 buckets. Uploads and downloads are mediated via pre-signed, short-lived URLs issued exclusively by FastAPI.
3. **No Direct AI Invocation**: Next.js has zero API keys or routes to OpenAI, Anthropic, Google, Hugging Face, or local model endpoints.
4. **No Client-Asserted Authority**: The client cannot assert its own authorization levels. Roles, permissions, and scopes are resolved by FastAPI from cryptographically signed session tokens and database-backed records.
5. **No Client-Side Provenance Creation**: The client cannot authoritatively assert that a claim is tied to an evidence anchor; provenance links are verified and persisted exclusively by FastAPI.

### 3.2 Conceptual Request/Response Lifecycle
1. **Ingress Handshake**: Next.js submits an HTTP request with an `Authorization: Bearer <token>` header and a unique `X-Request-ID`.
2. **Gateway Resolution**: FastAPI validates the token, attaches a `SecurityContext` (user ID, tenant, role, authorized scopes), and initializes an OpenTelemetry trace context (`X-Correlation-ID`).
3. **Domain Routing**: FastAPI routes the typed request to the appropriate logical service boundary (e.g., Retrieval, Knowledge, Media).
4. **Policy & Consent Check**: The domain service verifies that the requested action complies with applicable artisan consent records and data access scopes.
5. **Execution**: The domain executes business logic, interacting with persistence or asynchronous workers.
6. **Egress Shaping**: FastAPI maps domain entities into client-safe response schemas, stripping internal identifiers, storage paths, and vector arrays.

---

## Section 4 — API Resource Model & Visibility Tiers

To prevent the API from collapsing into a direct relational database CRUD wrapper, resources are abstracted according to domain semantics and user roles.

```
┌──────────────────────────────────────────────────────────────────────────────────┐
│                           API RESOURCE VISIBILITY MATRIX                         │
├───────────────────────┬────────────┬─────────────┬─────────────┬─────────────────┤
│ Resource Name         │ Learner    │ Artisan     │ Curator     │ Internal / Oper │
├───────────────────────┼────────────┼─────────────┼─────────────┼─────────────────┤
│ Craft & Tradition     │ Read-Only  │ Read-Only   │ Read/Write  │ Full Access     │
│ Artisan Profile       │ Read Public│ Read/Write  │ Read/Verify │ Full Access     │
│ Consent Setting       │ Hidden     │ Read/Write  │ Read-Only   │ Enforce Policy  │
│ Media Asset           │ Stream Only│ Upload/View │ Audit/View  │ Full Access     │
│ Evidence Reference    │ Hydrate    │ Hydrate     │ Hydrate     │ Resolve Opaque  │
│ Knowledge Claim       │ Approved   │ Own + Cand  │ All States  │ Full Access     │
│ Claim Version         │ Current    │ History     │ Full History│ Full Access     │
│ Candidate Claim       │ Hidden     │ Review Own  │ Review All  │ Create / Mine   │
│ Claim Review          │ Hidden     │ Submit Vote │ Submit Vote │ Audit Trail     │
│ Grounded Query        │ Submit/View│ Submit/View │ Submit/View │ Trace / Audit   │
│ Async Job             │ Own Status │ Own Status  │ All Status  │ Dispatch/Cancel │
│ Ingestion Run         │ Hidden     │ View Own    │ View All    │ Execute / Pipe  │
│ Evaluation Run        │ Hidden     │ Hidden      │ Read-Only   │ Full Execution  │
│ Model Execution Trace │ Hidden     │ Hidden      │ Hidden      │ Telemetry Only  │
└───────────────────────┴────────────┴─────────────┴─────────────┴─────────────────┘
```

### 4.1 Visibility Tier Definitions
1. **Public / Learner-Facing Tier**: Contains approved, unrevoked, canonical craft knowledge, public artisan biographies, interactive grounded QA, and opaque evidence references for media playback. Unapproved candidates, rejected claims, and internal system scores are strictly invisible.
2. **Artisan-Facing Tier**: Allows master craftspeople to inspect raw recordings, upload master media, view AI-extracted candidate claims, grant or revoke consent scopes, and approve, correct, or reject claims.
3. **Curator-Facing Tier**: Allows cultural stewards and ethnographers to organize tradition categories, verify metadata, flag potential contradictions, and assist artisans in reviewing candidate extraction queues.
4. **Internal / Worker Tier**: Used exclusively by Celery workers and pipeline orchestration. Encompasses signal decomposition, proposition generation, embedding indexing, and vector synchronization.
5. **Evaluation / Operational Tier**: Isolated from production traffic. Encompasses Phase 8 benchmark evaluations, regression reports, and Phase 9 model adapter telemetry.

---

## Section 5 — Read vs. Write Boundaries & Semantic Mutations

Mutations in Kaivinai carry cultural and epistemic weight. Writes are strictly classified into four semantic categories:

```
┌──────────────────────────────────────────────────────────────────────────────────┐
│                             SEMANTIC WRITE CATEGORIES                            │
├──────────────────────────┬───────────────────────────────────────────────────────┤
│ Category                 │ Characteristics & Governance Requirements             │
├──────────────────────────┼───────────────────────────────────────────────────────┤
│ 1. Metadata Updates      │ Low-risk administrative writes (e.g., user profile    │
│    (Non-Canonical)       │ update, bookmarking a claim, UI preference change).   │
│                          │ Authorized via standard RBAC; no craft review needed. │
├──────────────────────────┼───────────────────────────────────────────────────────┤
│ 2. Derived Artifacts     │ System-generated, recomputable artifacts (e.g., raw   │
│    (Recomputable)        │ ASR transcripts, video keyframes, vector embeddings). │
│                          │ Written by internal workers; marked as DERIVED.       │
├──────────────────────────┼───────────────────────────────────────────────────────┤
│ 3. Governance Decisions  │ Human audit actions (e.g., artisan cast vote, curator │
│    (Audit Events)        │ flag, correction note). Immutable once committed;     │
│                          │ forms historical provenance trail.                    │
├──────────────────────────┼───────────────────────────────────────────────────────┤
│ 4. Canonical Transitions │ State changes promoting a candidate to CANONICAL      │
│    (Epistemic Shifts)    │ KnowledgeClaim or superseding an existing version.    │
│                          │ Strictly gated by artisan authority; irreversible     │
│                          │ historical version archiving.                         │
└──────────────────────────┴───────────────────────────────────────────────────────┘
```

### 5.1 Read / Write Permissions Matrix by Actor
- **Learners**:
  - *Reads*: Query approved knowledge, fetch streamable evidence tokens, inspect public tradition metadata.
  - *Writes*: Submit questions, log interaction feedback, manage personal learner profile. Zero craft write access.
- **Artisans**:
  - *Reads*: Full access to own master recordings, candidate claims, and active consent scopes.
  - *Writes*: Upload master media, define consent grants/revocations, execute Category 3 Governance Decisions, trigger Category 4 Canonical Promotions.
- **Curators**:
  - *Reads*: Full access to craft repositories, candidate queues, and historical reviews.
  - *Writes*: Submit review recommendations (Category 3), edit descriptive craft metadata (Category 1). **Cannot execute Category 4 Canonical Promotions independently.**
- **Internal Workers**:
  - *Reads*: Authorized master media for processing, approved claims for indexing.
  - *Writes*: Category 2 Derived Artifacts (candidate claims, transcripts, embeddings). **Cannot execute Category 4 Canonical Promotions autonomously.**

---

## Section 6 — Knowledge Subsystem Contract

The Knowledge Subsystem is the guardian of the atomic unit of documented knowledge: the `KnowledgeClaim`.

```
                  KNOWLEDGE CLAIM LIFECYCLE CONTRACT
                  
 ┌─────────────────┐       Artisan / Curator Review
 │ CANDIDATE CLAIM │ ────────────────────────────────────┐
 │  (AI Ingestion) │                                     │
 └─────────────────┘                                     │
          │                                              ▼
          │ (Reject)                             ┌───────────────┐
          ▼                                      │   CORRECTED   │
 ┌─────────────────┐                             │   CANDIDATE   │
 │ REJECTED CLAIM  │                             └───────────────┘
 │(Authorized Scope│                                     │
 │  Negative Eval) │                                     ▼ (Artisan Approves)
 └─────────────────┘                             ┌───────────────┐
                                                 │   CANONICAL   │
                                                 │   APPROVED    │
                                                 │ (Version 1.0) │
                                                 └───────────────┘
                                                         │
                                                         ▼ (New Evidence / Variation)
                                                 ┌───────────────┐
                                                 │  SUPERSEDED   │
                                                 │  (Archived)   │
                                                 └───────────────┘
```

### 6.1 Core Knowledge Operations

#### Operation: `GetApprovedClaims`
- **Caller**: Next.js (Learner Browse / Search), Retrieval Subsystem.
- **Owner**: Knowledge Subsystem.
- **Accepts**: `tradition_id`, `craft_category`, `language`, pagination parameters.
- **Returns**: Array of `KnowledgeClaimResponse` where `lifecycle_status = 'ARTISAN_APPROVED'` and `is_current_approved_version = true`.
- **Mode**: Synchronous.
- **Authorization**: Public or Learner session.
- **Consent / Usage**: Enforces `consent_records.access_scope = 'PUBLIC'` or matches user session scope.
- **Provenance**: Preserves `artisan_id`, `tradition_id`, `version`, and attached `evidence_ref` tokens.
- **Idempotency**: Read-only (strictly idempotent).

#### Operation: `GetClaimHistory`
- **Caller**: Next.js (Artisan / Curator / Researcher UI).
- **Owner**: Knowledge Subsystem.
- **Accepts**: `claim_id`.
- **Returns**: Chronological list of `ClaimVersionResponse` showing all historical iterations, previous assertions, and associated review timestamps.
- **Mode**: Synchronous.
- **Authorization**: Requires authenticated user with `ARTISAN`, `CURATOR`, or `RESEARCHER` role.
- **Consent / Usage**: Verified against artisan consent scope for historical inspection.
- **Forbidden**: Silently merging or deleting superseded versions.

#### Operation: `GetClaimRelationships`
- **Caller**: Retrieval Subsystem (Phase 5 Conditional Variation Traversal), Next.js (Variation Explorer).
- **Owner**: Knowledge Subsystem.
- **Accepts**: `claim_id`, `relationship_types` (`VARIES_FROM`, `CORROBORATES`, `CONTRADICTS`).
- **Returns**: Directed graph edges connecting the target claim to related claims across artisans, preserving attribution for each node.
- **Mode**: Synchronous.
- **Forbidden**: Synthesizing contradictory claims into an artificial compromise assertion.

### 6.2 Key Invariants of the Knowledge Contract
1. **Candidate vs. Approved**: An unapproved candidate claim must never be returned in learner-facing queries.
2. **Current vs. Superseded**: When an approved claim is corrected or updated, a new immutable version is created. The prior version is marked `is_current_approved_version = false` and preserved permanently.
3. **Derived vs. Canonical**: Transcripts and translations are derived representations. The approved `KnowledgeClaim` and its master evidence anchors remain the authoritative craft record.
4. **Artisan Authority**: An AI model can generate candidate claims; only an authorized human artisan can promote a claim to `ARTISAN_APPROVED`.

---

## Section 7 — Media Subsystem Contract

The Media Subsystem manages physical evidence assets without ever exposing internal storage infrastructure to external actors.

```
                  MEDIA UPLOAD & ACCESS FLOW
                  
 CLIENT (Next.js)              FASTAPI GATEWAY               S3 STORAGE VAULT
        │                             │                              │
        │ 1. POST /media/upload/init  │                              │
        │ ──────────────────────────► │                              │
        │                             │ 2. Validate Artisan & Consent│
        │                             │ 3. Generate Pre-signed URL   │
        │ 4. Return Pre-signed Upload │                              │
        │ ◄────────────────────────── │                              │
        │                             │                              │
        │ 5. Direct Binary Upload (PUT with SHA-256)                 │
        │ ─────────────────────────────────────────────────────────► │
        │                             │                              │
        │ 6. POST /media/upload/verify│                              │
        │ ──────────────────────────► │                              │
        │                             │ 7. Verify S3 ETag & Length   │
        │                             │ 8. Register MediaAsset in DB │
        │ 9. Return MediaAssetResponse│                              │
        │ ◄────────────────────────── │                              │
```

### 7.1 Media Upload Contract

#### Operation: `InitiateMediaUpload`
- **Caller**: Next.js (Artisan / Curator Studio).
- **Owner**: Media Vault Subsystem.
- **Accepts**: `MediaUploadRequest` (filename, MIME type, file size in bytes, SHA-256 checksum, `artisan_id`, `consent_scope_id`).
- **Returns**: `MediaUploadInitiateResponse` (`upload_id`, pre-signed S3 PUT URL, expiration seconds, required headers).
- **Mode**: Synchronous.
- **Authorization**: Authenticated user with `ARTISAN` (for self) or `CURATOR` (with artisan authorization) role.
- **Consent / Usage**: Verifies that a valid, unrevoked consent deed exists before issuing an upload ticket.
- **Idempotency**: Idempotent based on file SHA-256 and `artisan_id`.

#### Operation: `VerifyMediaUpload`
- **Caller**: Next.js (Client upload completion handler).
- **Owner**: Media Vault Subsystem.
- **Accepts**: `upload_id`, content checksum confirmation.
- **Returns**: `MediaAssetResponse` (`media_asset_id`, status = `REGISTERED`, metadata).
- **Mode**: Synchronous gateway check; enqueues asynchronous media integrity validation.
- **Error Handling**: Returns HTTP 400 if S3 object does not exist, byte count mismatches, or checksum fails.

### 7.2 Media Delivery & Evidence Resolution Contract

#### Operation: `ResolveEvidenceStream`
- **Caller**: Next.js (Evidence Card / Player Component).
- **Owner**: Media Vault Subsystem.
- **Accepts**: `evidence_ref`, requested quality/resolution, learner session token.
- **Returns**: `EvidenceStreamResponse` (time-limited pre-signed streaming URL, millisecond start/end bounds $[start\_ms, end\_ms]$, spatial bounding box, delivery rights).
- **Mode**: Synchronous bounded request/response.
- **Authorization**: Verifies learner session scope against the asset's access scope.
- **Delivery Rights**: Attaches client directives: `allow_download = false`, `allow_transcoding = false`, `watermark_required = true`.
- **Opaque Reference Invariant**: S3 keys (`s3://kaivinai-vault/artisans/art_01/raw_video.mp4`) are strictly internal. Clients only receive the opaque token `ev_ref_9x8f72a1`.

---

## Section 8 — AI Ingestion Pipeline Contract

The Ingestion Pipeline transforms raw media recordings into candidate knowledge claims through an auditable, multi-stage asynchronous workflow.

```
                    INGESTION PIPELINE CONTRACT
                    
 FASTAPI GATEWAY             REDIS / CELERY WORKERS          POSTGRESQL / AI
        │                              │                           │
        │ 1. POST /ingestion/dispatch  │                           │
        │ ───────────────────────────► │                           │
        │                              │ 2. Enqueue Job Payload    │
        │ 3. Return IngestionJobResponse                           │
        │ ◄─────────────────────────── │                           │
        │                              │                           │
        │                              │ ──► Phase 1: Transcode & Verify
        │                              │ ──► Phase 2: ASR (Tamil/Vernacular)
        │                              │ ──► Phase 3: Visual Decomposition
        │                              │ ──► Phase 4: Knowledge Compilation
        │                              │                           │
        │                              │ 4. Persist CandidateClaims │
        │                              │ ────────────────────────► │
        │                              │                           │
        │                              │ 5. Update IngestionRun:   │
        │                              │    COMPLETED_PENDING_REV  │
        │                              │ ────────────────────────► │
```

### 8.1 Ingestion Contract Details

#### Operation: `DispatchIngestion`
- **Caller**: FastAPI (triggered by verified upload or curator request).
- **Owner**: Ingestion Subsystem.
- **Accepts**: `IngestionRequest` (`media_asset_id`, `pipeline_version`, optional `focus_craft_category`).
- **Returns**: `IngestionJobResponse` (`job_id`, `ingestion_run_id`, status = `ENQUEUED`, estimated duration).
- **Mode**: Asynchronous.
- **Authorization**: `ARTISAN` (owner of media) or `CURATOR`.
- **Consent / Usage Check**: Checks `consent_records.usage_rights`. If `ALLOW_AI_EXTRACTION = false`, the request is rejected immediately with HTTP 403 Forbidden (`CONSENT_USAGE_RESTRICTION`).
- **Provenance**: Records `pipeline_version`, `model_config_hash`, and dispatch timestamp.
- **Idempotency**: Submitting identical `media_asset_id` and `pipeline_version` returns the existing active `job_id` rather than spawning a duplicate run.

#### Operation: `GetIngestionProgress`
- **Caller**: Next.js (Studio Progress Dashboard).
- **Owner**: Ingestion Subsystem.
- **Accepts**: `job_id`.
- **Returns**: `AsyncJobResponse` (status: `IN_PROGRESS`, current_stage: `SIGNAL_DECOMPOSITION`, completed_units: 3, total_units: 5, candidates_extracted_so_far: 12).
- **Transport**: Polling or Server-Sent Events.

---

## Section 9 — Asynchronous Job Contract

To handle operations that exceed interactive HTTP timeouts, Kaivinai defines a standardized Asynchronous Job Contract across all long-running domains.

### 9.1 Standard Asynchronous Operations
1. `MEDIA_INGESTION`: Video transcoding, transcription, keyframe extraction, candidate claim mining.
2. `EMBEDDING_REINDEX`: Bulk recalculation of vector embeddings following index schema evolution.
3. `EVALUATION_BENCHMARK_RUN`: Phase 8 offline evaluation suites.
4. `CONSENT_REVOCATION_CASCADE`: Identifying and un-indexing claims affected by artisan consent revocation.

### 9.2 The Generic Job Model (`AsyncJobResponse`)
Every asynchronous operation exposes a uniform contract:
```json
{
  "job_id": "job_99a8b7c6-d5e4-4f3a-8b2c-1d0e9f8a7b6c",
  "job_type": "MEDIA_INGESTION",
  "status": "IN_PROGRESS",
  "created_at": "2026-10-07T18:00:00Z",
  "started_at": "2026-10-07T18:00:02Z",
  "completed_at": null,
  "progress": {
    "current_stage": "ASR_TRANSCRIPTION",
    "completed_units": 3,
    "total_units": 5,
    "stage_message": "Transcribing audio segment 3 of 5 (Tamil vernacular)"
  },
  "result_reference": null,
  "error_detail": null,
  "correlation_id": "corr_1234567890"
}
```

### 9.3 Transport Strategy: Job Contract Independent of Transport
Async jobs expose a stable job-status contract (`AsyncJobResponse`) that is completely independent of the underlying transport mechanism.
- **Transport Independence**: The job state machine, lifecycle statuses (`PENDING`, `IN_PROGRESS`, `COMPLETED`, `FAILED`, `CANCELLED`), progress representation, and failure semantics remain identical whether accessed via polling or event streams.
- **Transport Implementations**:
  - *HTTP Polling* (`GET /jobs/{job_id}`): The baseline stateless interaction model, robust against network drops and cacheable at the gateway layer.
  - *Server-Sent Events (SSE)* (`GET /jobs/{job_id}/events`): Evaluated as an interactive candidate transport where active frontend views require progressive status updates (e.g., active upload ingestion progress).
  - *WebSockets*: Not required for unidirectional job status updates, avoiding unnecessary connection state and complexity.
- **Idempotency and Retry Safety**: Retrying a job status check or re-submitting a duplicate job dispatch with an identical idempotency key or content identity returns the existing active job rather than spawning duplicate compute.
- **Cancellation Semantics**: Cancellation is supported for pending or queued operations. For mid-flight pipelines, cancellation is handled as a cooperative, best-effort abort that terminates subsequent pipeline stages without leaving partial, unvalidated candidate claims in an ambiguous state.

---

## Section 10 — Retrieval API Contract (Phase 5 Boundary)

The Retrieval Subsystem acts as an authoritative, evidence-bound compiler that converts a query into an authorized, provenance-backed `RetrievedEvidenceBundle`.

```
                  PHASE 5 RETRIEVAL CONTRACT BOUNDARY
                  
 LEARNER QUERY ──► FASTAPI ──► [ LAYER 1: Ingress Authentication & Scopes ]
                                            │
                                            ▼
                               [ LAYER 2: Candidate Discovery (FTS + Dense) ]
                               [          Early Eligibility Gating          ]
                                            │
                                            ▼
                               [ LAYER 3: RRF Fusion & Variation Traversal  ]
                                            │
                                            ▼
                               [ LAYER 4: Late Evidence Validation          ]
                                            │
                                            ▼
                               RetrievedEvidenceBundle (Dispatched to Phase 6)
```

### 10.1 Retrieval Contract Details

#### Operation: `ExecuteRetrieval`
- **Caller**: FastAPI Orchestration Gateway (for QA pipeline) or Internal Research Tooling.
- **Owner**: Retrieval Subsystem (Phase 5).
- **Accepts**: `RetrievalRequest`:
  - `query_text`: Learner's natural-language inquiry.
  - `query_language`: Detected or specified language (`tam`, `eng`, `tanglish`).
  - `craft_scope`: Optional restriction to specific craft traditions (`sikalnayakanpet_kalamkari`).
  - `max_candidates`: Upper bound on returned claims (default 5, max 20).
  - `include_variations`: Boolean indicating whether comparative edges should be traversed.
- **Returns**: `RetrievalResponse`:
  - `retrieval_trace_id`: Unique identifier for auditability and evaluation logging.
  - `evidence_bundle`: Fully validated `RetrievedEvidenceBundle` containing:
    - `claims`: Array of approved claims (`claim_id`, `assertion`, `artisan_id`, `version`).
    - `evidence_anchors`: Bound media metadata (`evidence_ref`, `media_type`, `temporal_bounds`, `spatial_bounds`, `transcript_tokens`).
    - `relationships`: Traversed relational edges (`VARIES_FROM`, `CORROBORATES`, `CONTRADICTS`).
    - `usage_rights`: Explicit confirmation that consent permits educational AI synthesis.
- **Mode**: Synchronous bounded request/response.
- **Authorization & Gating (Layer 2 & 4)**:
  - *Early Gate*: Discards unapproved drafts, superseded versions, and unconsented candidates in the relational layer.
  - *Late Validation*: Verifies asset integrity and checks that `consent_records.usage_rights` permit AI educational synthesis.
- **Forbidden**: Exposing raw cosine similarity or BM25 scores as "truth metrics" to the client; returning claims without validated evidence anchors.

---

## Section 11 — Grounded Generation Contract (Phase 6 Boundary)

The Grounded Generation Subsystem synthesizes answers derived strictly from the pre-authorized `RetrievedEvidenceBundle` supplied by Phase 5.

```
                  PHASE 6 GENERATION CONTRACT BOUNDARY
                  
 RetrievedEvidenceBundle ──► [ Ingress Validation & Delimitation ]
 (From Phase 5 Only)                    │
                                        ▼
                             [ Grounded Synthesis & Citation Binding ]
                                        │
                                        ▼
                             [ Multi-Signal Abstention Check ]
                                        │
                                        ▼
                             [ Independent Validation Path ]
                             (Deterministic + Independent Model)
                                        │
                                        ▼
                             Validated GroundedAnswerResponse
```

### 11.1 Generation Contract Details

#### Operation: `SynthesizeGroundedAnswer`
- **Caller**: FastAPI Orchestration Gateway.
- **Owner**: Grounded Generation Subsystem (Phase 6).
- **Accepts**: `GroundedGenerationRequest`:
  - `raw_query`: The original learner question.
  - `target_language`: Requested answer language (`tam`, `eng`).
  - `evidence_bundle`: The authorized `RetrievedEvidenceBundle` from Phase 5.
- **Returns**: `GroundedAnswerResponse`:
  - `answer_text`: Natural-language answer prose in the target language.
  - `answer_status`: Status (`FULLY_GROUNDED`, `PARTIALLY_GROUNDED`, `ABSTAINED`).
  - `propositions`: Decomposed factual statements extracted from the answer.
  - `citation_bindings`: Relational mappings binding each proposition to `claim_id` and `evidence_ref`.
  - `variation_summary`: Attributed breakdown of multi-artisan differences when variations exist.
  - `validation_report`: Layered audit results detailing verification decisions.
- **Mode**: Synchronous bounded response or Server-Sent Events (SSE) progressive delivery (governed by the streaming safety invariant below).
- **Firewall Invariant**: Phase 6 has **zero database access**, zero connection to PostgreSQL/pgvector, and zero direct access to raw storage vaults. It can reason *only* over the supplied `RetrievedEvidenceBundle`.
- **Pretrained Knowledge Policy**: Pretrained model parameters cannot introduce unsupported factual craft steps, chemical explanations, or historical chronologies not present in the evidence.

### 11.2 Grounded Generation Delivery & Streaming Safety Invariant
The Grounded Generation API must strictly preserve the Phase 6 invariant: **unsupported craft assertions are never presented as authoritative craft knowledge.**

The contract explicitly distinguishes two delivery paradigms:
1. **Buffered Generation (Authoritative Baseline)**:
   - Pipeline:
     $$\text{Learner Query} \xrightarrow{\quad} \text{Phase 5 Retrieval} \xrightarrow{\quad} \text{RetrievedEvidenceBundle} \xrightarrow{\quad} \text{Generation Engine} \xrightarrow{\quad} \text{Phase 6 Validation} \xrightarrow{\quad} \text{Validated Response}$$
   - The generation subsystem buffers the complete synthesis internally, extracts all substantive factual propositions, executes the independent validation path, and delivers the validated `GroundedAnswerResponse` only after validation succeeds.
   - If validation fails, the answer is partitioned into a partial answer or converted cleanly into an authoritative abstention.

2. **Streaming Generation (Experimental Delivery Mode)**:
   - If a streaming transport (e.g., SSE) is evaluated for interactive responsiveness, intermediate generation tokens must **never** bypass the Phase 6 grounding boundary to be presented as authoritative craft knowledge.
   - Streaming must adhere to one of the following validation-safe patterns:
     a. *Progress/Status Streaming*: Emitting progressive status events (e.g., retrieval completed, synthesizing, validating propositions) while text synthesis and grounding verification occur within an internal buffer, delivering the authoritative text and citations as a complete payload upon validation pass completion.
     b. *Proposition-Validated Progressive Emission*: Emitting text only in discrete proposition chunks after each individual proposition has been deconstructed and validated against cited claims.
     c. *Provisional Streaming with Terminal Grounding Gating*: Displaying streamed tokens in the client presentation layer as provisional, non-authoritative text, which is confirmed and committed only when the terminal validation event delivers the grounding report and citation bindings.
   - If grounding validation rejects propositions mid-stream or at terminal verification, the stream must emit an invalidation event and transition the final response into an authoritative abstention or validated partial answer. Unsupported craft assertions are never committed to the user as authoritative craft knowledge.

---

## Section 12 — Answer / Citation Presentation Contract

To bridge the gap between internal proposition entailment graphs and a clear, learner-friendly interface, Kaivinai enforces an asymmetric citation contract.

```
┌──────────────────────────────────────────────────────────────────────────────────┐
│                   INTERNAL GROUNDING VS. PRESENTATION CONTRACT                   │
├────────────────────────────────────────┬─────────────────────────────────────────┤
│ Internal Entailment Representation     │ Learner Presentation Representation     │
├────────────────────────────────────────┼─────────────────────────────────────────┤
│ - Discrete proposition $P_k$           │ - Interactive inline citation marker    │
│ - Exact claim UUID `claim_id`          │   `[1]`, `[2]` placed after sentence.   │
│ - Entailment state: `ENTAILED`         │ - Clickable Evidence Card rendering:    │
│ - Evidence anchor offset $[ms_{start}, │   * Artisan Name & Tradition            │
│   ms_{end}]$                           │   * Opaque stream URL seeking to $ms$   │
│ - Source modality: `SPOKEN` / `VISUAL` │   * Verified native transcript quote    │
│ - Attribution: Master Artisan ID       │   * Spatial keyframe crop (if visual)   │
└────────────────────────────────────────┴─────────────────────────────────────────┘
```

### 12.1 Multi-Proposition & Variation Presentation Rules
1. **Multi-Proposition Sentence**: A single sentence with multiple propositions (*"Cloth is soaked in myrobalan [1] and dried in shade [2]"*) binds distinct citations directly to the respective clauses or aggregates them at the sentence terminus with multi-card resolution.
2. **Multi-Artisan Variations**: When multiple artisans differ on a technique, the answer explicitly structures the presentation by artisan attribution:
   - *"Master A (Sikalnayakanpet) uses buffalo milk to prevent dye bleeding [1]."*
   - *"Master B (Thanjavur) achieves this using a myrobalan pre-wash [2]."*
   The API provides a structured `variation_summary` field so the frontend can render comparative tabs or split cards.
3. **Partial Answers**: When only part of a user's question can be evidenced, the supported component is delivered with citations, accompanied by an explicit, transparent abstention statement on the unsupported aspect (*"The master recordings document the dyeing process, but do not specify the historical origin of the wooden block stamps."*).

---

## Section 13 — Review & Governance API Contract

The Review Subsystem provides the authoritative human governance gateway that controls canonical knowledge promotion.

```
                      REVIEW ADJUDICATION CONTRACT
                      
 ARTISAN / CURATOR                  FASTAPI GATEWAY            KNOWLEDGE STORE
        │                                  │                          │
        │ 1. POST /governance/reviews      │                          │
        │ ───────────────────────────────► │                          │
        │                                  │ 2. Verify Reviewer Role  │
        │                                  │ 3. Check Artisan Scope   │
        │                                  │ 4. Persist Review Record │
        │                                  │ ───────────────────────► │
        │                                  │                          │
        │                                  │ 5. If Action = APPROVE:  │
        │                                  │    Promote to CANONICAL  │
        │                                  │ ───────────────────────► │
        │ 6. Return ClaimReviewResponse    │                          │
        │ ◄─────────────────────────────── │                          │
```

### 13.1 Governance Operations

#### Operation: `SubmitClaimReview`
- **Caller**: Next.js (Artisan Review Dashboard / Curator Verification Workspace).
- **Owner**: Governance Subsystem.
- **Accepts**: `ClaimReviewRequest`:
  - `candidate_id`: Identifier of candidate claim under review.
  - `action`: Review action (`APPROVE`, `REJECT`, `CORRECT`, `FLAG_FOR_ATTENTION`).
  - `correction_payload`: Corrected assertion text and normalized terminology (required if `action = CORRECT`).
  - `voice_note_media_id`: Optional voice note from artisan explaining decision.
  - `rationale`: Human-readable explanation.
- **Returns**: `ClaimReviewResponse` (`review_id`, `new_lifecycle_status`, `promoted_claim_id` if approved, audit timestamp).
- **Mode**: Synchronous.
- **Review Actions vs. Lifecycle States Invariant**:
  - `FLAG_FOR_ATTENTION` (and review notes/clarifications) is a **triage and review annotation action only**, persisted in `claim_reviews`. It does **not** alter the candidate's lifecycle state or create any new `KnowledgeClaim` lifecycle states.
  - The only canonical `KnowledgeClaim` lifecycle states remain the locked states: `CANDIDATE`, `ARTISAN_APPROVED`, `SUPERSEDED`, and `REJECTED`. Review notes, corrections in progress, and attention flags do not invent artificial lifecycle states.
- **Epistemic Authority Invariant**:
  - Artisan authority governs canonical craft knowledge.
  - If the reviewer is the **Artisan who provided the evidence**, an `APPROVE` vote executes a Category 4 Canonical Transition, promoting the candidate to `ARTISAN_APPROVED` status.
  - If the reviewer is a **Curator**, an `APPROVE` or `FLAG_FOR_ATTENTION` action records a curator recommendation in the audit trail, but does **not** promote a candidate to canonical status without artisan approval. Curators can never silently override artisan authority.

---

## Section 14 — Consent / Authorization API Boundary

To protect indigenous intellectual property, Kaivinai enforces an explicit boundary separating authentication, authorization, usage rights, and consent.

```
┌──────────────────────────────────────────────────────────────────────────────────┐
│                   AUTHENTICATION VS. AUTHORIZATION VS. CONSENT                   │
├─────────────────────┬────────────────────────────────────────────────────────────┤
│ Dimension           │ Semantic Meaning & Scope                                   │
├─────────────────────┼────────────────────────────────────────────────────────────┤
│ 1. Authentication   │ "Who is this actor?" Verified via signed session token.    │
├─────────────────────┼────────────────────────────────────────────────────────────┤
│ 2. Authorization    │ "What may this actor access?" Evaluated against user role  │
│                     │ (`LEARNER`, `ARTISAN`, `CURATOR`) and access policies.     │
├─────────────────────┼────────────────────────────────────────────────────────────┤
│ 3. Usage Rights     │ "What may the platform do with this knowledge?"            │
│                     │ Governs AI extraction, public synthesis, research display. │
├─────────────────────┼────────────────────────────────────────────────────────────┤
│ 4. Consent Deeds    │ "What specific permissions did the artisan grant?"         │
│                     │ Binds media assets and derived claims to explicit deeds.   │
└─────────────────────┴────────────────────────────────────────────────────────────┘
```

### 14.1 The Downstream Model Call Firewall
Before any data is dispatched to an AI model provider (managed or local):
1. **Consent Verification**: FastAPI checks `consent_records.usage_rights` for all input claims and media.
2. **Provider Eligibility Check**: Phase 9 requires that a model provider's data retention, training use, and confidentiality policies comply with the asset's consent tier.
3. **Hard Firewall**: If an artisan has consented to educational archival but **not** AI model processing, the data is blocked at the gateway. Downstream model calls are strictly prohibited from receiving it.

### 14.2 Access Rights vs. Usage Rights Invariant
The API layer strictly enforces the Phase 5 distinction between **access rights** and **usage rights**:
- **Access Rights**: Govern who may inspect, view, or retrieve an asset or claim (e.g., public learners vs. registered community researchers).
- **Usage Rights**: Govern what operations the platform or automated subsystems may perform with that knowledge (e.g., indexing, cross-lingual translation, AI proposition extraction, grounded educational synthesis).
- **Non-Elevation Rule**: A client request can never elevate its own processing or access rights. Downstream model execution is permitted only when explicit usage rights in the artisan's active consent deed authorize that specific processing path.

---

## Section 15 — Multilingual API Contract

The Multilingual Subsystem ensures vernacular Tamil primacy and prevents dialectal flattening across all interactions.

### 15.1 Multilingual Envelope Structure
Every language-sensitive operation encapsulates a structured metadata envelope:
```json
{
  "multilingual_metadata": {
    "detected_query_language": "ta-IN",
    "script": "Tamil",
    "requested_response_language": "ta-IN",
    "transliteration_representation": "SCHOLARLY_LATIN",
    "tanglish_normalized": false,
    "vernacular_terms_preserved": [
      {
        "term_ta": "கருப்பு மை",
        "transliteration": "karuppu mai",
        "gloss_en": "fermented iron black outline dye",
        "tradition_anchor": "sikalnayakanpet_kalamkari"
      }
    ]
  }
}
```

### 15.2 Multilingual Invariants
1. **Terminology Preservation**: Native craft terms (e.g., *kalam*, *kasim*, *karuppu mai*, *surai*) must never be replaced by generic machine translations (*"black paint"*, *"bamboo stick"*).
2. **Derived Status of Translations**: An English translation of a Tamil craft assertion is a derived artifact. In any ambiguity or dispute, the verified native transcript and master audio remain authoritative.
3. **Tanglish Normalization**: Code-mixed input (Tamil in Latin script) is normalized for retrieval candidate matching, but the learner's original input string is preserved in telemetry.
4. **Transliteration Framework Consistency**: Transliteration representations, validated aliases, and candidate retrieval aliases are supported as derived accessibility representations. No specific transliteration standard (such as ISO 15919) is locked as an architectural requirement; Phase 10 preserves the flexible transliteration framework established in Phase 7.

---

## Section 16 — Evidence Reference Contract

To prevent storage infrastructure leaks and maintain loose coupling with physical object stores, evidence is referenced exclusively through opaque tokens.

### 16.1 Structure of `EvidenceReference`
```json
{
  "evidence_ref": "ev_ref_8f9a2b1c4d3e",
  "source_media_type": "VIDEO",
  "temporal_bounds": {
    "start_ms": 142500,
    "end_ms": 158200
  },
  "spatial_bounds": {
    "normalized_box": [0.12, 0.34, 0.55, 0.78]
  },
  "transcript_excerpt": {
    "text_native": "இந்த இரும்பு மையை துணியில் வரையும் போது...",
    "language": "ta-IN"
  },
  "artisan_attribution": {
    "artisan_id": "art_sikal_001",
    "tradition_id": "sikalnayakanpet_kalamkari"
  },
  "delivery_rights": {
    "in_browser_stream_only": true,
    "download_allowed": false
  }
}
```

### 16.2 Evidence Resolution Rules
- Clients receive `evidence_ref` in retrieval and generation responses.
- To access evidence, the client invokes `POST /media/evidence/resolve` with `evidence_ref`.
- **Modality-Aware Resolution**: An evidence reference resolves according to its source modality:
  - *Temporal Media*: Time-limited pre-signed streaming URL with millisecond bounds $[start\_ms, end\_ms]$.
  - *Static Visuals*: Secure image URL with normalized spatial bounding coordinates $(x, y, w, h)$.
  - *Textual Transcripts*: Canonical verified native transcript excerpt and word token offsets.
  - *Multimodal Joint Anchors*: Combined visual keyframe reference and concurrent verified transcript span.
  Not every evidence reference represents playable streaming video; static and textual anchors are first-class evidence.
- **Authorization Re-Verification**: The Media Vault strictly re-checks the client session scope against the asset's active consent deed at resolution time.
- **Configurable Expiration**: Expiration windows for pre-signed URLs are configurable operational parameters; durations such as short-lived minutes are illustrative examples rather than architectural invariants.

---

## Section 17 — Unified Error Model & Domain Abstention

Kaivinai enforces a strict distinction between infrastructure failures and valid domain outcomes.

### 17.1 Standardized Error Schema (`APIError`)
When a technical or client error occurs (HTTP 4xx / 5xx), the gateway returns a standard envelope:
```json
{
  "error": {
    "code": "CONSENT_USAGE_RESTRICTION",
    "message": "The requested asset does not permit educational AI synthesis.",
    "category": "AUTHORIZATION_ERROR",
    "http_status": 403,
    "correlation_id": "corr_9a8b7c6d5e",
    "details": {
      "asset_id": "med_12345",
      "required_scope": "AI_SYNTHESIS_PERMITTED"
    }
  }
}
```

### 17.2 Domain Abstention as a First-Class Domain Outcome
When the retrieval engine finds insufficient evidence or the grounding validator rejects unevidenced propositions, this is a **valid domain outcome**, not an infrastructure failure:
- **Domain Invariant**: Abstention is represented as a first-class domain result preserving craft integrity. It indicates that the system correctly refused to speculate beyond verified evidence.
- **API Status Mapping**: The mapping to an HTTP status code (such as HTTP 200 with `answer_status = 'ABSTAINED'`) is an API contract representation convention rather than a deep architectural invariant. Clients receive an authoritative explanation detailing the evidentiary gap:
```json
{
  "answer_text": null,
  "answer_status": "ABSTAINED",
  "abstention_detail": {
    "reason_code": "INSUFFICIENT_EVIDENCE",
    "explanation_en": "The master craft recordings do not contain verified evidence regarding the boiling temperature of the root dye mixture.",
    "explanation_ta": "வேர் சாயக் கலவையின் கொதிநிலை குறித்த சரிபார்க்கப்பட்ட சான்றுகள் மூலப் பதிவுகளில் இல்லை.",
    "candidate_gap": "BOILING_TEMPERATURE_UNMENTIONED",
    "suggested_topics": ["Cloth preparation with buffalo milk", "Application of iron black outline"]
  },
  "retrieval_trace_id": "ret_trace_7a8b9c"
}
```

---

## Section 18 — Idempotency and Retries

Network drops and timeouts must never corrupt craft data or create duplicate pipeline runs.

### 18.1 Semantic Idempotency Mechanics
1. **Idempotency Key Header**: State-mutating endpoints (`POST /media/upload/init`, `POST /ingestion/dispatch`, `POST /governance/reviews`) accept an optional `Idempotency-Key: <UUID>` header.
2. **Deduplication Window**: FastAPI caches the result of an idempotent operation in Redis for 24 hours. A re-transmitted request with the same key returns the cached response with an `X-Cache-Lookup: HIT` header without re-executing logic.
3. **Natural Content Idempotency**: Where headers are omitted, content identity serves as the idempotency anchor:
   - Media upload initiation deduplicates on file `SHA-256 + artisan_id`.
   - Ingestion runs deduplicate on `media_asset_id + pipeline_version`.
   - Candidate claim creation deduplicates on `source_segment_hash + assertion_hash`.

---

## Section 19 — Concurrency and Conflicts

Multiple artisans, curators, and background workers operate concurrently. Concurrency is managed deterministically without data loss.

### 19.1 Optimistic Concurrency Control (OCC)
1. **Claim Editing**: Any request to update or review a claim must supply the expected `version_id` or HTTP `If-Match: "<ETag>"`.
2. **Conflict Detection**: If a curator attempts to approve a candidate claim that was simultaneously corrected or rejected by an artisan, the gateway returns HTTP 409 Conflict (`STATE_STALE_CONFLICT`) along with the updated claim record.
3. **Artisan Precedence**: In concurrent review conflicts, the artisan's decision takes immediate precedence over curator submissions.

---

## Section 20 — API Versioning Strategy

Kaivinai adopts **URI Path Versioning** (`/v1/...`) as its baseline operational contract convention, while establishing strict decoupling from internal system versions.

### 20.1 Versioning Principles & Invariants
1. **Contract Invariant**: The external API contract evolves independently of internal subsystems. Modifying an internal database index, retraining an embedding model, or releasing a new ingestion pipeline must never force breaking changes on API consumers.
2. **Additive Changes**: Adding optional request fields, new response fields, or new read endpoints is non-breaking and does not bump the major API contract version.
3. **Breaking Changes**: Renaming fields, changing validation constraints, or removing endpoints requires a new major API version (`/v2/`), governed by an explicit deprecation and migration window.
4. **Decoupled System Versions**:
   - `API Contract Version`: External wire interface (`/v1`).
   - `Database Schema Version`: Relational persistence schema managed via Alembic migrations.
   - `Ingestion Pipeline Version`: Internal extraction orchestration release (e.g., `pipe_v2.1.0`).
   - `AI Model Checkpoint`: Underlying foundation model identifier (e.g., `whisper-v3-turbo`, `gemini-1.5-pro`).
   - `Benchmark Dataset Version`: Offline evaluation ground truth suite (e.g., `eval_ds_v1.0`).

---

## Section 21 — Synchronous, Asynchronous & Streaming Dynamics

The execution modality is matched semantically to operational requirements:

```
┌──────────────────────────────────────────────────────────────────────────────────┐
│                          EXECUTION MODALITY MATRIX                               │
├───────────────────────┬────────────┬─────────────────────────────────────────────┤
│ Domain Operation      │ Modality   │ Operational Semantic / Transport Protocol   │
├───────────────────────┼────────────┼─────────────────────────────────────────────┤
│ Session Auth / Verify │ Sync       │ Bounded request/response (HTTP JSON)        │
│ Knowledge Claim Read  │ Sync       │ Bounded request/response (HTTP JSON)        │
│ Evidence URL Resolve  │ Sync       │ Bounded request/response (HTTP JSON)        │
│ Retrieval (Phase 5)   │ Sync       │ Bounded request/response (HTTP JSON)        │
│ Grounded QA (Phase 6) │ Sync / SSE │ Bounded response (HTTP JSON) or provisional │
│                       │            │ SSE stream with terminal validation payload │
│ Media Upload Verify   │ Sync       │ Bounded request/response (HTTP JSON)        │
│ Media Ingestion Pipe  │ Async      │ Asynchronous job (Celery task / HTTP Poll)  │
│ Re-indexing Vectors   │ Async      │ Asynchronous job (Celery task)              │
│ Benchmark Evaluation  │ Async      │ Asynchronous job (Celery task / Report Link)│
└───────────────────────┴────────────┴─────────────────────────────────────────────┘
```

*Note on Latency*: Specific latency targets remain configuration parameters and empirical evaluation metrics (governed by Phase 8 and Phase 9) rather than rigid architectural invariants. Grounding correctness unconditionally supersedes response latency.

---

## Section 22 — Authentication, Session & Trust Boundaries

The system enforces four distinct trust boundaries across its topology:

```
[ UNTRUSTED ]                 [ AUTHORITATIVE GATEWAY ]              [ TRUSTED INTERNAL ]
  Next.js                     FastAPI / Security Context              PostgreSQL / Redis
  Browser Client ──► (HTTPS) ──► Ingress Handshake      ──► (Internal) ──► Celery / Adapters
```

### 22.1 Authentication & Boundary Enforcement
1. **Client Trust Level**: Completely untrusted. Client-provided user IDs, role assertions, or timestamps are disregarded.
2. **Gateway Verification**: FastAPI validates stateless JWT access tokens or secure session cookies signed with server-side secrets.
3. **Internal Subsystem Propagation**: Internal services accept a verified `SecurityContext` injected by FastAPI middleware.
4. **Service-to-Worker Authentication**: Celery tasks are signed and serialized with secure cryptographic tokens over Redis.

---

## Section 23 — Internal Service-to-Service Contracts

Within the modular monolith, subsystems communicate through typed Python interfaces using Pydantic dataclasses. Across the Celery boundary, workers communicate via versioned message contracts.

### 23.1 Celery Task Contract Schema
```json
{
  "task_name": "kaivinai.ingestion.tasks.process_media",
  "task_id": "cel_tsk_12345",
  "correlation_id": "corr_67890",
  "payload": {
    "media_asset_id": "med_98765",
    "pipeline_version": "pipe_v2.0",
    "consent_scope_id": "con_54321",
    "model_adapter_config": {
      "asr_capability": "SpeechToTextProvider",
      "extraction_capability": "ExtractionProvider"
    }
  }
}
```

---

## Section 24 — Observability & Traceability Contract

Every transaction flowing through Kaivinai is reconstructable through cross-cutting correlation headers:
- `X-Request-ID`: Client-initiated or gateway-assigned request UUID.
- `X-Correlation-ID`: Shared trace identifier spanning HTTP gateway, internal calls, Celery tasks, and model invocations.
- `X-Retrieval-Trace-ID`: Specific pointer to Phase 5 retrieval candidate compilation.
- `X-Generation-Trace-ID`: Specific pointer to Phase 6 proposition grounding validation.

*Privacy Invariant*: Structured log payloads record metadata, IDs, and latency, but **must never log raw restricted craft secrets, master video binaries, or artisan personal biometric data**.

---

## Section 25 — Security Boundaries & Defensive Controls

1. **Insecure Direct Object Reference (IDOR) Prevention**: A user submitting `GET /media/assets/{id}` cannot access an asset simply by knowing its UUID. The handler strictly verifies that the authenticated user owns the asset, possesses curator rights, or that the asset has an active `PUBLIC` consent deed.
2. **Prompt Injection Defense**: In Phase 6, user query text is strictly isolated in designated prompt delimiters and validated against system instruction leakage patterns.
3. **Malicious Media Ingestion**: Uploaded media binaries are quarantined until processed for file format integrity and size bounds before ingestion workers mount them.
4. **Credential Isolation**: AI provider API keys exist exclusively in environment secrets accessed by Phase 9 adapters; they are never exposed to gateway logs, database tables, or client payloads.

---

## Section 26 — Conceptual API Schemas

The following declarative Pydantic-style schemas define the core request and response contracts for Kaivinai.

### 26.1 `APIError`
```python
class ErrorDetail(BaseModel):
    code: str
    message: str
    category: Literal["VALIDATION", "AUTHENTICATION", "AUTHORIZATION", "NOT_FOUND", "CONFLICT", "RATE_LIMIT", "INTERNAL"]
    http_status: int
    correlation_id: str
    details: Optional[Dict[str, Any]] = None

class APIError(BaseModel):
    error: ErrorDetail
```

### 26.2 `MediaUploadRequest` & `MediaAssetResponse`
```python
class MediaUploadRequest(BaseModel):
    filename: str
    mime_type: str
    file_size_bytes: int
    sha256_checksum: str
    artisan_id: str
    consent_scope_id: str

class MediaAssetResponse(BaseModel):
    media_asset_id: str
    artisan_id: str
    mime_type: str
    file_size_bytes: int
    status: Literal["REGISTERED", "PROCESSING", "READY", "FAILED"]
    created_at: datetime
    evidence_ref: str
```

### 26.3 `IngestionRequest` & `IngestionJobResponse`
```python
class IngestionRequest(BaseModel):
    media_asset_id: str
    pipeline_version: str = "pipe_v2.0"
    priority: Literal["NORMAL", "HIGH"] = "NORMAL"

class IngestionJobResponse(BaseModel):
    job_id: str
    ingestion_run_id: str
    media_asset_id: str
    status: Literal["ENQUEUED", "PROCESSING", "COMPLETED", "FAILED"]
    created_at: datetime
```

### 26.4 `KnowledgeClaimResponse` & `ClaimReviewRequest`
```python
class EvidenceAnchorResponse(BaseModel):
    evidence_ref: str
    media_type: Literal["VIDEO", "AUDIO", "IMAGE", "TRANSCRIPT"]
    temporal_bounds: Optional[Tuple[int, int]]  # [start_ms, end_ms]
    spatial_bounds: Optional[List[float]]       # [x, y, w, h]
    transcript_excerpt: Optional[str]

class KnowledgeClaimResponse(BaseModel):
    claim_id: str
    version: str
    assertion_native: str
    assertion_normalized_en: Optional[str]
    language: str
    tradition_id: str
    artisan_id: str
    claim_type: Literal["PROCEDURAL", "MATERIAL", "CAUSAL", "TABOO", "HISTORICAL"]
    lifecycle_status: Literal["CANDIDATE", "ARTISAN_APPROVED", "SUPERSEDED", "REJECTED"]
    is_current_approved_version: bool
    evidence_anchors: List[EvidenceAnchorResponse]
    created_at: datetime

class ClaimReviewRequest(BaseModel):
    candidate_id: str
    action: Literal["APPROVE", "REJECT", "CORRECT", "FLAG_FOR_ATTENTION"]
    correction_payload: Optional[Dict[str, Any]] = None
    voice_note_media_id: Optional[str] = None
    rationale: Optional[str] = None
```

### 26.5 `RetrievalRequest` & `RetrievalResponse`
```python
class RetrievalRequest(BaseModel):
    query_text: str
    query_language: Literal["tam", "eng", "tanglish"] = "tam"
    craft_scope: Optional[str] = None
    max_candidates: int = Field(default=5, ge=1, le=20)
    include_variations: bool = True

class RetrievalResponse(BaseModel):
    retrieval_trace_id: str
    claims: List[KnowledgeClaimResponse]
    evidence_bundle_ref: str
    candidate_count: int
```

### 26.6 `GroundedGenerationRequest`, `GroundedAnswerResponse` & `AbstentionResponse`
```python
class GroundedGenerationRequest(BaseModel):
    raw_query: str
    target_language: Literal["tam", "eng"] = "tam"
    retrieval_trace_id: str

class PropositionBinding(BaseModel):
    proposition_text: str
    claim_id: str
    evidence_ref: str
    entailment_status: Literal["ENTAILED", "NEUTRAL", "CONTRADICTED"]

class GroundedAnswerResponse(BaseModel):
    answer_text: Optional[str]
    answer_status: Literal["FULLY_GROUNDED", "PARTIALLY_GROUNDED", "ABSTAINED"]
    propositions: List[PropositionBinding]
    variation_summary: Optional[str] = None
    abstention_detail: Optional[Dict[str, Any]] = None
    retrieval_trace_id: str
    generation_trace_id: str

class AbstentionResponse(BaseModel):
    answer_status: Literal["ABSTAINED"] = "ABSTAINED"
    reason_code: Literal["NO_EVIDENCE", "INSUFFICIENT_EVIDENCE", "CONFLICTING_UNRESOLVED", "POLICY_RESTRICTED"]
    explanation: Dict[str, str]  # {"en": "...", "ta": "..."}
    suggested_inquiries: List[str]
    retrieval_trace_id: str
```

### 26.7 `AsyncJobResponse` & `ModelExecutionMetadata`
```python
class AsyncJobResponse(BaseModel):
    job_id: str
    job_type: str
    status: Literal["PENDING", "IN_PROGRESS", "COMPLETED", "FAILED", "CANCELLED"]
    created_at: datetime
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    progress: Optional[Dict[str, Any]] = None
    result_reference: Optional[str] = None
    retry_state: Optional[Dict[str, Any]] = None
    error_detail: Optional[ErrorDetail] = None
    correlation_id: str

class ModelExecutionMetadata(BaseModel):
    execution_id: str
    model_checkpoint: str
    provider_name: str
    pipeline_version: str
    prompt_template_version: Optional[str] = None
    latency_ms: int
    token_usage: Dict[str, int]
```

---

## Section 27 — API Contract Boundaries for Phase 8 / 9

### 27.1 Evaluation API Isolation (Phase 8)
Evaluation APIs (`/v1/eval/...`) are physically isolated from live learner-facing traffic:
- Accessible strictly by authenticated `ADMIN` and `RESEARCHER` roles.
- Governs `CreateEvaluationRun`, `GetEvaluationReport`, and `ListBenchmarkDatasets`.
- Live learner queries cannot invoke evaluation harnesses or trigger benchmark passes.

### 27.2 Model Operations Governance (Phase 9)
Model promotion is strictly evaluation-governed:
- No public API allows switching production models dynamically via request parameters.
- Model adapters execute through Phase 9 capability boundaries.
- Retiring models remain archived in execution metadata; their replacement does not alter API schemas.

---

## Section 28 — API Extension Points for Future Capabilities

The API contract includes clean extension points without premature implementation:
1. **Learner Gesture & Craft Feedback (Capability K)**: Extends `RetrievalRequest` and `GroundedGenerationRequest` with an optional `learner_attempt_media_id`. The core proposition grounding contract remains unchanged.
2. **Audio Pronunciation Coaching**: Extends Multilingual endpoints with an optional `audio_sample_id`, leaving `KnowledgeClaim` schemas intact.
3. **Additional Craft Traditions**: Added strictly as data entities in the Craft & Tradition domain without API contract changes.

---

## Section 29 — API Architectural Alternatives & Tradeoff Analysis

```
┌──────────────────────────────────────────────────────────────────────────────────┐
│                           API PARADIGM TRADEOFF MATRIX                           │
├────────────────────┬───────────┬─────────────┬──────────────┬────────────────────┤
│ Dimension          │ REST/FastAPI (Recommended) │ GraphQL     │ gRPC / RPC   │ Event-Driven (Full)│
├────────────────────┼───────────┼─────────────┼──────────────┼────────────────────┤
│ Simplicity         │ HIGH      │ MEDIUM      │ LOW          │ LOW                │
│ Type Safety        │ HIGH (Pydantic) │ HIGH    │ HIGH (Proto) │ MEDIUM             │
│ Next.js Integration│ EXCELLENT │ GOOD        │ POOR (Web)   │ POOR (Web)         │
│ Authorization Fit  │ EXCELLENT │ COMPLEX     │ GOOD         │ DIFFICULT          │
│ Caching & CDN      │ EXCELLENT │ POOR        │ POOR         │ N/A                │
│ Streaming Fit      │ GOOD (SSE)│ GOOD (Subs) │ EXCELLENT    │ EXCELLENT          │
│ Maintenance Burden │ LOW       │ HIGH        │ HIGH         │ VERY HIGH          │
└────────────────────┴───────────┴─────────────┴──────────────┴────────────────────┘
```

### Architectural Recommendation
**REST-First Modular FastAPI with Server-Sent Events (SSE)**.
- Provides standard, inspectable HTTP endpoints easily integrated with Next.js client libraries.
- Avoids the authorization complexity and unbounded query risk of GraphQL in a domain with sensitive artisan consent boundaries.
- Avoids gRPC browser proxy complexity (grpc-web) while maintaining strict Pydantic typing across all endpoints.
- Avoids the operational overhead of a distributed message bus for synchronous user queries.

---

## Section 30 — API Anti-Patterns Catalog (Strictly Prohibited)

1. **Direct Frontend Database Access**: Next.js querying PostgreSQL or pgvector directly.
2. **Direct Frontend AI Calls**: Browser invoking OpenAI, Anthropic, or Hugging Face APIs directly.
3. **CRUD Table Exposition**: Mirroring all 25 database tables as 1:1 REST endpoints.
4. **Client-Asserted Permissions**: Trusting client headers for role or consent authority.
5. **Client-Fabricated Provenance**: Allowing client requests to authoritatively bind claims to evidence.
6. **Bypassing Review Workflows**: Endpoints permitting direct creation of approved canonical claims without artisan review.
7. **Storage Path Exposure**: Leaking raw S3 URIs (`s3://...`) instead of opaque `evidence_ref` tokens.
8. **Vector Score Truth Claims**: Exposing cosine distance or BM25 scores as factual confidence metrics.
9. **Independent Generation Retrieval**: Phase 6 querying the database or storage directly instead of consuming `RetrievedEvidenceBundle`.
10. **Fallback Safety Bypass**: Degradation fallbacks bypassing authorization, consent, or proposition grounding.
11. **Coupled System Versioning**: Bumping API versions when an internal model or database migration changes.
12. **HTTP Errors for Abstention**: Returning HTTP 404 or 500 when the system legitimately abstains due to lack of evidence.
13. **Raw Provider Error Leakage**: Returning raw vendor stack traces or API quota errors to learners.
14. **Synchronous Long Tasks**: Blocking HTTP connections on multi-minute video transcription or indexing.
15. **Premature Microservices**: Splitting Kaivinai into 12 microservice repositories instead of a clean modular monolith.
16. **Speculative Future Endpoints**: Creating dummy endpoints for unimplemented speculative features.
17. **Silent Dialect Flattening**: Stripping native Tamil terminology during machine translation pass-throughs.
18. **Unconstrained Querying**: Permitting unpaginated, unindexed queries on historical master media.
19. **Unconsented Negative Data Reuse**: Reusing rejected claims outside authorized evaluation scopes.
20. **Fabricating Missing Provenance**: Fabricating non-applicable metadata dimensions to satisfy rigid schemas.

---

## Section 31 — Phase 1–9 Compatibility Audit

| Phase | Subsystem | Compatibility Verification |
|---|---|---|
| **Phase 1** | System Foundations | **Compatible.** Next.js presentation, FastAPI orchestration, PostgreSQL persistence, and S3 storage boundaries are strictly respected. |
| **Phase 2** | Knowledge Architecture | **Compatible.** Master media remains canonical evidence; `KnowledgeClaim` remains atomic unit; artisan authority governs canonical craft knowledge; multi-artisan variations preserved. |
| **Phase 3** | PostgreSQL Architecture | **Compatible.** **Zero database schema modifications, zero migrations, zero new tables.** API contracts are derived from domain responsibilities and existing persistence capabilities; they do not expose the database schema directly. |
| **Phase 4** | AI Ingestion Pipeline | **Compatible.** Ingestion runs dispatch asynchronously; candidate claims require human review; negative evaluation data consent preserved. |
| **Phase 5** | Retrieval Subsystem | **Compatible.** Two-stage eligibility gating enforced; opaque `evidence_ref` tokens delivered; Phase 5 owns retrieval eligibility. |
| **Phase 6** | Grounded Generation | **Compatible.** Generation receives authorized `RetrievedEvidenceBundle`; proposition grounding and independent validation enforced; abstention is a first-class domain outcome; streaming cannot bypass grounding validation. |
| **Phase 7** | Multilingual Architecture | **Compatible.** Tamil vernacular preserved; transliteration framework supported without locking ISO 15919; translations treated as derived artifacts. |
| **Phase 8** | Evaluation Framework | **Compatible.** Benchmark datasets and evaluation runs are isolated from production learner traffic. |
| **Phase 9** | Model Strategy & Selection | **Compatible.** Provider abstraction intact; models sit behind capability adapters; decoupled provenance captured without fabricating non-applicable dimensions. |

---

## Section 32 — Final Architectural Classification

### 1. LOCKED (Architectural Invariants)
- **FastAPI Authoritative Boundary**: FastAPI is the sole authoritative gatekeeper for persistence, storage, and AI providers.
- **Frontend Isolation**: Next.js is strictly a presentation client; no direct database, Redis, or AI provider access.
- **Artisan Authority**: Artisan authority governs canonical craft knowledge; canonical knowledge mutations are strictly gated by artisan review; AI models possess zero independent authority; multi-artisan variations must not be silently merged.
- **Opaque Evidence References**: Public APIs never expose internal S3 object storage keys or filesystem paths; evidence modality is preserved.
- **Phase 5 Retrieval Eligibility Ownership**: Phase 5 owns candidate discovery, early gating, and late validation; Phase 6 cannot retrieve data independently.
- **Proposition Grounding & Abstention**: Generation must validate propositions against retrieved evidence; abstention is represented as a valid domain result and is not treated as an infrastructure failure (the exact HTTP mapping is API contract semantics). Learner-visible craft content must not bypass Phase 6 grounding validation.
- **Consent Firewall**: Model invocations must not occur if artisan consent deeds do not explicitly permit the processing path; access rights and usage rights remain distinct.
- **Zero Database Schema Changes**: Phase 10 introduces no database migrations, new tables, or schema modifications.

### 2. EXPERIMENTAL (Empirically Evaluated)
- **Streaming Transport**: Evaluation of SSE latency and progressive delivery vs. standard buffered JSON responses for grounded generation.
- **Transport Mechanisms for Async Jobs**: Evaluation of client polling vs. SSE event streams against the transport-independent job status contract.
- **Batch Retrieval Limits**: Empirical evaluation of optimal candidate retrieval depth ($K=5$ vs. $K=10$).
- **Client Cache TTLs**: Caching durations for public tradition and artisan metadata.

### 3. CONFIGURATION (Operational Parameters)
- Gateway request rate limits (requests per minute per IP / session).
- Maximum request payload size for media chunk uploads (e.g., 50 MB parts).
- Pre-signed URL expiration windows (configurable security parameters; durations such as minutes for streaming and longer windows for uploads are illustrative operational defaults).
- Celery task retry limits and queue concurrency settings.

### 4. IMPLEMENTATION-SPECIFIC (Internal Details)
- Detailed administrative role (`ADMIN`) permissions beyond platform infrastructure operations.
- Specific Pydantic validation error formatting.
- Specific HTTP client libraries used in Next.js (e.g., fetch vs. axios).
- Redis key naming schemes for idempotency caching.
- OpenTelemetry exporter configurations and log transport drivers.

### 5. DEFERRED (Scheduled for Future Capabilities)
- Learner real-time gesture feedback endpoints (Capability K).
- Audio pronunciation feedback endpoints.
- Webhook subscription endpoints for third-party museum or institutional integrations.

---

## Section 33 — Final Audit Checklist & Status Statement

### Audit Verification
1. FastAPI remains the authoritative backend boundary: **VERIFIED.**
2. Next.js remains presentation/client only: **VERIFIED.**
3. No client directly accesses PostgreSQL or Redis: **VERIFIED.**
4. No database schema changes introduced: **VERIFIED.**
5. No API exposes raw database structure as the architecture: **VERIFIED.**
6. Canonical knowledge cannot be mutated outside governance: **VERIFIED.**
7. Phase 5 owns retrieval eligibility: **VERIFIED.**
8. Phase 6 receives authorized evidence rather than independently retrieving it: **VERIFIED.**
9. Abstention is represented as a valid domain outcome: **VERIFIED.**
10. Evidence references remain opaque: **VERIFIED.**
11. Consent and usage rights remain distinct: **VERIFIED.**
12. Model/provider boundaries remain intact: **VERIFIED.**
13. API versioning is distinct from model/pipeline/dataset versions: **VERIFIED.**
14. Async processing is represented without exposing Celery details: **VERIFIED.**
15. Idempotency is defined for retry-sensitive operations: **VERIFIED.**
16. Provenance remains reconstructable: **VERIFIED.**
17. Tamil/multilingual information is preserved: **VERIFIED.**
18. Evaluation APIs remain isolated from learner-facing APIs: **VERIFIED.**
19. No speculative endpoints are created: **VERIFIED.**
20. No unnecessary microservice architecture is introduced: **VERIFIED.**
21. No implementation code is written: **VERIFIED.**
22. Phases 1–9 remain unchanged: **VERIFIED.**

### Status Statement
**PHASE 10: API CONTRACTS & SERVICE BOUNDARIES — LOCKED**

---
*End of Phase 10 Specification Document.*
