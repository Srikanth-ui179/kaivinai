# KAIVINAI — ARCHITECTURAL DECISIONS LOG (DECISIONS.md)

This document constitutes the locked architectural record for **Kaivinai**. Every core system boundary and technical decision is documented here once, preventing regression and unnecessary redesign during implementation.

---

## Phase 1: Problem & Product Vision (LOCKED)
- **Problem Statement**: Preserving tacit craft knowledge (techniques, materials, timing, tacit cues, reasoning, warnings, local terminology) for future generations.
- **Core Principle**: ARTISAN = SOURCE OF TRUTH. AI = SUPPORTING INTELLIGENCE. EVIDENCE = BASIS FOR CLAIMS.
- **No Autonomous Authority**: The AI does not independently invent craft traditions. If evidence is lacking, the system strictly abstains.
- **Reference Exemplar**: Sikalnayakanpet Kalamkari (Thanjavur, Tamil Nadu) as a primary real-world anchor.

---

## Phase 2: System & Knowledge Architecture (LOCKED)
- **Technology Stack Hierarchy**:
  - Authoritative Backend: **FastAPI (Python)** owns DB, auth, knowledge graph, retrieval, and AI orchestration.
  - Client / Presentation: **Next.js (TypeScript)** is strictly client-side presentation; never accesses PostgreSQL directly.
  - Storage: **PostgreSQL + pgvector** as single system of record. **S3-compatible storage** for immutable media.
  - Queue: **Redis + Celery** for heavy asynchronous ingestion tasks.
- **Knowledge Representation**:
  - Craft knowledge is structured, not flat chunks: `Craft` $\rightarrow$ `Tradition` $\rightarrow$ `Artisan` $\rightarrow$ `Technique` $\rightarrow$ `Process` $\rightarrow$ `ProcessStep` $\rightarrow$ `KnowledgeClaim`.
  - Reusable Global Catalogs: `Material` and `Tool` decoupled from localized `MaterialUsage` and `ToolUsage`.
  - `KnowledgeClaim` = **Atomic unit of documented knowledge** (attributed, evidence-backed, not universal truth).
  - Multi-artisan divergence modeled via explicit relational edges (`claim_relationships`: `CORROBORATES`, `VARIES_FROM`, `CONTRADICTS`), never collapsed into false consensus.
- **Multilingual Primacy**:
  - Original artisan vernacular (Tamil) is canonical source evidence. Translations are derived, parallel representations.
  - Local craft terms preserved with native script, ISO 15919 transliteration, and functional glosses.

---

## Phase 3: PostgreSQL Data Architecture (LOCKED)
- **Primary Keys**: Application-generated **UUIDv7** across all tables for time-ordered B-Tree performance.
- **Relational Integrity**:
  - `claim_evidence_anchors` enforces composite foreign keys `(media_segment_id, master_media_id)`, `(transcript_span_id, master_media_id)`, and `(keyframe_id, master_media_id)` locking all anchor components to the same master media.
  - Foreign keys use `ON DELETE RESTRICT` on provenance assets, preventing accidental detachment of evidence from claims.
- **Versioning Semantics**:
  - `claim_lineage_id`: Identifies conceptual claim over time.
  - `is_latest_version`: Flags newest created draft (for editors).
  - `is_current_approved_version`: Flags single active canonical version retrievable by learners.
  - Partial unique indexes enforce at most one `is_latest_version = true` (newest draft) and at most one `is_current_approved_version = true` (canonical version) per lineage.
- **Dimension-Constrained Embeddings**:
  - `embedding_models` registry table enforces dimension consistency.
  - Dedicated storage tables: `claim_embeddings_1024` and `claim_embeddings_1536` with column check constraints and composite foreign keys `(model_id, expected_dimensions)`.
- **Three-Tier Consent**:
  - `access_scope`: `PUBLIC`, `RESEARCH_ONLY`, `RESTRICTED_COMMUNITY`.
  - `usage_rights`: `EDUCATIONAL_NON_COMMERCIAL`, `ALL_RIGHTS_RESERVED`, `CUSTOM_TERMS`.

---

## Phase 4: AI Ingestion Pipeline Architecture (LOCKED)
- **Immutable Storage**: Master media in S3 WORM vault keyed by whole-file SHA-256.
- **Decoupled Extraction Runs**: Master media registration is decoupled from AI extraction runs. Reprocessing runs on existing media without re-upload.
- **Source-Type-Appropriate Evidence**: Video/audio uses temporal segments; static images use image/keyframe coordinates with `NULL` duration.
- **Flexible Review Hierarchy**: `CURATOR_VERIFIED` is an optional preparatory state; direct artisan review is valid; `ARTISAN_APPROVED` is strictly mandatory for canonical indexing.
- **Model Agnosticism**: Abstract interfaces (`AudioSignalProvider`, `VisionSignalProvider`, `MultimodalExtractionProvider`). Specific model weights deferred to empirical evaluation.
- **Negative Sample Retention**: Rejected candidate claims remain relationally for audit and evaluation dataset export, but are excluded from learner search.
- **Conservative Anti-Hallucination Boundary**: Strict prohibition on inferring unobserved quantitative metrics, spiritual meanings, or universal craft rules.

---

## Phase 5: Retrieval Architecture (LOCKED)
- **Multi-Layer Authorization**: Enforced across ingress scoping (`UserAuthorizedScopes`), candidate eligibility filtering, and late context validation before Phase 6.
- **Two-Stage Validation**:
  - *Early Eligibility Gate*: Lightweight checks on claim status (`ARTISAN_APPROVED`), version (`is_current_approved_version`), consent scope, and basic evidence link.
  - *Late Evidence Validation*: Full physical asset verification and usage rights check on final top-$K$ candidates only.
- **Derived Index Staleness**: Relational eligibility filtering is the authoritative boundary; search indexes are derived optimizations that may temporarily hold stale keys.
- **Opaque Delivery References**: Media assets referenced via opaque `evidence_ref` tokens resolved by the media delivery subsystem at the client boundary.
- **Conditional Relational Traversal**: Multi-artisan variations and contradictions are traversed over `claim_relationships` conditionally based on query intent.
- **Phase 6 Firewall**: Generation LLM receives strictly sanitized evidence bundles and has zero direct database or asset access.

---

## Phase 6: Grounded Generation & Abstention Architecture (LOCKED)
- **Firewall & Authority Boundary**:
  - The generation subsystem has **zero direct database access** and zero storage access. It operates purely in-memory over the pre-authorized `RetrievedEvidenceBundle` supplied by Phase 5. Phase 6 does not independently perform retrieval or authorization.
- **Knowledge Authority & Pretrained Boundary**:
  - Pretrained model parameters supply linguistic capability, syntax, and translation, but must never contribute unsupported factual craft assertions (materials, tools, history, biology, chemistry, or procedures). Missing explanations trigger explicit abstention rather than plausible inference.
- **Proposition-Level Grounding Invariant**:
  - Every substantive factual proposition in an answer must be independently entailed (`ENTAILED`) by approved `KnowledgeClaim` records and their source-type-appropriate evidence anchors. `NEUTRAL` or `CONTRADICTION` results in validation failure. Connective prose without craft assertions requires no citation.
- **Traceable Citation Decoupling**:
  - Citations are abstract relational bindings (Proposition $\rightarrow$ `claim_id` $\rightarrow$ `evidence_ref`) completely decoupled from frontend presentation chips or timeline scrubbers.
- **Modality-Aware Attribution & Framing**:
  - Linguistic framing strictly mirrors the physical evidence modality: spoken testimonies are framed as artisan statements; silent video recordings are framed as visual demonstrations. Causal justifications ("why") must not be fabricated for silent physical demonstrations.
- **Multi-Artisan Variation Preservation**:
  - Differences across artisans and traditions (`VARIES_FROM`, `CONTRADICTS`) must be preserved with explicit artisan attribution, never averaged, resolved, or collapsed into false consensus.
- **First-Class Abstention & Partitioned Answers**:
  - Abstention is a primary product capability across a formal 6-category taxonomy (`NO_EVIDENCE`, `INSUFFICIENT_EVIDENCE`, `CONFLICTING_EVIDENCE`, `AMBIGUOUS_QUERY`, `UNSUPPORTED_PREMISE`, `GENERATION_VALIDATION_FAILURE`). Recovery strategy and retry limits are configurable parameters. Compound questions receive partitioned responses distinguishing documented knowledge from undocumented aspects.
- **Correctness Over Latency**:
  - Grounding correctness strictly supersedes response latency. Additional validation passes across text and visual frames are accepted to minimize the risk of ungrounded claims reaching the learner. An unsupported craft claim reaching the learner is classified as a critical system failure.
- **Provider Abstraction**:
  - Abstract interfaces (`GroundedGenerationProvider`, `GroundingValidatorProvider`). Model families, weights, decoding strategies, and validator architectures remain experimental and deferred to empirical evaluation in Phase 8/9.

---

## Phase 7: Multilingual Architecture (LOCKED)
- **Central Epistemic Invariants & Authority Terminology**:
  - Original master media = canonical evidence.
  - Verified native transcript = canonical textual representation derived from original media.
  - Raw ASR = derived/recomputable machine artifact.
  - `KnowledgeClaim` = atomic unit of documented knowledge (authority derives from artisan approval, provenance, evidence, and review).
  - Language transformations (translation, transliteration, glossing) change how documented knowledge is expressed, searched, or presented, but **never change the underlying documented knowledge, provenance, artisan attribution, evidence anchor, or authority**.
- **Translation Subordination & Propositional Fidelity**:
  - Translations are derived representations with zero independent epistemic authority. A valid translation must preserve proposition meaning, scope, attribution, modality, negation, quantity, temporal sequence, conditions, uncertainty, and variation status. Any translation altering these properties must fail validation.
- **Vernacular Terminology Preservation & Derived Glosses**:
  - Registered craft terms (materials, tools, processes, techniques) must never be translated away into generic English equivalents. Terms are preserved across languages in native script and transliteration with functional glosses.
  - Functional glosses are derived linguistic representations for accessibility, not authoritative craft claims.
- **Decoupled Transliteration & Phonetic Alias Safety Boundaries**:
  - Transliteration is not locked to a single method (distinguishing formal ISO 15919 from learner-friendly ASCII).
  - Known/validated aliases participate in entity resolution; candidate aliases are retrieval hypotheses requiring contextual validation; unrecognized phonetic forms never establish canonical relationships automatically.
  - String or phonetic similarity (Soundex/edit distance) must never establish semantic identity by itself.
- **Empirical Cross-Language Retrieval Framework**:
  - Hybrid retrieval (multilingual dense vectors + PostgreSQL FTS) is retained as the recommended experimental baseline, preserving compatibility with Phase 5.
  - Embedding input templates, parallel query representations, terminology expansion, and lexical normalization are classified as experimental design choices to be evaluated empirically in Phase 8.
- **Language-Aware Morphology & Lexical Search**:
  - `pg_trgm` provides character-level fuzzy lexical matching, not semantic understanding. Tamil morphological normalization must be evaluated for both recall and false-positive rate.
- **Multilingual Proposition Equivalence**:
  - Equivalent representation across languages is established only after validated semantic equivalence checking, not assumed from lexical similarity. The approved KnowledgeClaim and its associated provenance and evidence remain the authoritative representation of the documented knowledge.
- **Answer Language Policy Hierarchy**:
  - Governed by: (1) explicit language requested in current interaction $\to$ (2) learner profile preference $\to$ (3) configured platform interaction policy $\to$ (4) inferred query language. Query language inference may affect presentation formatting, but never overrides evidence authority or retrieval authorization.
- **Preserved Database Boundary**:
  - Zero database schema modifications. No migrations or new tables are added in Phase 7. Raw user queries are preserved verbatim in traces for auditability.

---

## Phase 8: Evaluation Framework & Benchmark Datasets (LOCKED)
- **Scientific Adjudication Mandate**:
  - Components, models, prompts, and retrieval architectures are chosen exclusively because they perform measurably better on Kaivinai's actual evidence and language tasks, not because they appear sophisticated.
- **Evaluation Priority Hierarchy**:
  - Evidence correctness $\to$ Provenance correctness $\to$ Retrieval quality $\to$ Groundedness $\to$ Abstention correctness $\to$ Multilingual fidelity $\to$ Variation preservation $\to$ Usability $\to$ Latency/cost only after correctness.
- **Annotation Governance & Authority Mapping**:
  - Artisan authority governs judgments about documented craft practice. Each evaluation dimension uses the most appropriate qualified evaluator or objective metric (e.g., craft factuality $\to$ artisan/expert; terminology $\to$ native/domain reviewer; translation $\to$ bilingual reviewer; retrieval $\to$ benchmark relevance annotations; ASR $\to$ alignment metrics + terminology review; Unicode $\to$ deterministic evaluation; latency $\to$ system measurement).
  - Gold human/domain annotations are authoritative evaluation ground truth strictly for the specified evaluation dimension they are qualified to judge, and do not universally replace the craft authority model established in the Knowledge Architecture.
  - Model-based evaluation outputs (including LLM-as-judge) are evaluation artifacts and **must never automatically become authoritative gold labels**.
- **Anti-Leakage Grouped Splitting Invariant**:
  - Benchmark datasets are partitioned strictly at the **Recording Session and Artisan Level**. No master media recording or near-duplicate segment may appear across both tuning and evaluation sets.
- **Evidence-Anchor Localization Correctness**:
  - Localization correctness is evaluated based on physical evidence modality: transcript span overlap/exactness, temporal segment overlap for video/audio, keyframe correctness, spatial region accuracy for static imagery, and multimodal anchor consistency.
- **Proposition-Level Grounding as Atomic Unit**:
  - Generation quality is measured at the discrete proposition level. A sentence containing three factual claims is decomposed into three verifiable propositions independently entailed against evidence anchors.
- **Multi-Artisan Variation Preservation**:
  - Collapsing legitimate tradition differences (`VARIES_FROM`, `CONTRADICTS`) into synthetic consensus is classified as an evaluation failure, even if the prose is fluent.
- **First-Class Abstention Evaluation**:
  - Evaluates the 6 formal abstention categories. Explicitly distinguishes correct abstention, unsafe answers, unnecessary refusals, and correct partial answers.
- **Propositional Translation Fidelity**:
  - Evaluates cross-language fidelity across 9 distinct error classes (semantic strengthening/weakening, omitted condition, invented detail, wrong terminology, attribution drift, modality drift, temporal drift, negation reversal).
- **Versioned Regression Suite & Material Regression Review**:
  - A versioned regression benchmark suite is maintained and evaluated for every relevant system change. Dataset size and composition evolve with versioned releases. Material regressions against established baselines must be detected, reported, and reviewed before candidate promotion.
- **Reproducible Experiment Tracking Standard**:
  - Every evaluation run must produce reproducible experiment metadata, configuration, metrics, diagnostics, and result artifacts. MLflow serves as an initial experiment tracking implementation, but the architecture remains decoupled from MLflow-specific APIs.
- **Immutable Dataset Governance & Negative Provenance Scope**:
  - Benchmark datasets are strictly immutable with unique versioned identity. Zero database schema modifications in Phase 8.
  - Rejected candidate claims may be retained and used as negative evaluation examples only within their authorized evaluation and usage scope, and are never treated as positive gold knowledge merely because they exist.

---

## Phase 9: Model Strategy & Selection Architecture (LOCKED)
- **Capability-First AI Abstraction Mandate**:
  - The application depends strictly on abstract capability contracts (`SpeechToTextProvider`, `EmbeddingProvider`, `RerankerProvider`, `ExtractionProvider`, `GroundedGenerationProvider`, `GroundingValidatorProvider`, `TranslationProvider`, `TransliterationProvider`). Application code never binds directly to vendor SDKs or proprietary endpoints.
- **Evaluation-Driven Model Selection Principle**:
  - *"Architecture defines the required AI capabilities. Evaluation determines which model or provider currently fills each capability."*
  - Models are selected and promoted strictly based on empirical performance on Phase 8 Kaivinai-specific benchmark datasets, never public leaderboards, general NLP benchmarks, or vendor marketing.
- **Model Non-Authority & Replaceability Invariant**:
  - AI models possess zero epistemic authority over craft knowledge. Model outputs remain untrusted derived candidates until governed by artisans or validation pipelines.
  - Replacing a model should not require changes to canonical knowledge, database schema, or capability-level application architecture. Provider-specific changes remain isolated behind capability adapters.
- **Decoupled Inference Provenance Dimensions**:
  - Every AI invocation must capture sufficient decoupled provenance metadata: model identity/version, pipeline identity/version, configuration identity/version, prompt/template identity/version, input/media identity, retrieval/index identity (where applicable), evaluation dataset identity (for evaluation runs), and experiment/run identity. These dimensions are distinct and must never be collapsed. All applicable provenance dimensions must be recorded for every inference; dimensions that are not applicable must not be fabricated. Sufficient metadata must exist to reproduce or audit results. Evaluation dataset identity is not required for production learner inferences.
- **Degradation Safety Firewall & Fail-Safe Abstention**:
  - Degraded execution and fallback paths must **never bypass Phase 5 authorization, artisan consent scopes, or proposition-level grounding validation**. If primary and fallback validators fail, the system must cleanly abstain rather than releasing ungrounded craft assertions. A lower-tier model never gains authority.
- **Independent Validation Path Invariant**:
  - Generation validation must have an independent validation path. The generator must never be the sole authority for validating its own output. Deterministic validators or independent models are used based on validation risk and capability. Physical infrastructure separation is not itself the architectural invariant.
- **Scope-Aware Privacy & Consent Provider Eligibility**:
  - A provider/model execution path is eligible only when its data handling, retention, training use, human review, residency, and other relevant policies are compatible with the applicable consent and usage scope (distinguishing unrestricted knowledge, learner-accessible knowledge, restricted craft knowledge, and evaluation-only material).
  - Restricted knowledge must never be sent to a model provider unless the applicable consent, access, and usage rights explicitly permit that processing path. Preserves the Phase 5 distinction between access rights and usage rights.
- **Capability-Specific, Evidence-Driven Hosting Strategy**:
  - Hosting strategy is capability-specific and evidence-driven, with managed and local/open deployment both supported where justified. Managed models may be appropriate for complex multimodal reasoning/generation; local/open models may be appropriate for embeddings, reranking, preprocessing, evaluation, or ASR. These are recommended directions, not permanent assignments. Fine-tuning and dedicated self-hosted GPU infrastructure remain empirical optimizations evaluated through Phase 8, not upfront prerequisites.
- **Zero Database Schema Modifications & Persistence Boundary**:
  - Phase 9 introduces no database schema changes. Required model metadata must use existing persistence structures where they are sufficient. Any future persistence requirement must be identified explicitly rather than assumed.

---

## Phase 10: API Contracts & Service Boundaries Architecture (LOCKED)
- **Authoritative FastAPI Gatekeeper & Client Isolation Invariant**:
  - FastAPI is the sole authoritative gateway for authentication, authorization, consent validation, request validation, and domain orchestration. Next.js is strictly an untrusted presentation client with zero direct access to PostgreSQL, pgvector, Redis, S3 storage, or internal AI model providers.
- **Modular Monolith Logical Boundaries Over Distributed Microservices**:
  - Communication between the 13 logical subsystem domains (Identity, Craft, Artisan, Media, Ingestion, Knowledge, Governance, Retrieval, Generation, Multilingual, Evaluation, Model Operations, Observability) occurs via typed in-process Python interfaces and Celery task contracts within a modular FastAPI monolithic architecture. Unnecessary microservice fragmentation is explicitly rejected.
- **Semantic Classification of Operations & Transport-Independent Jobs**:
  - Synchronous operations are bounded request/response interactions; long-running or resource-intensive operations use an asynchronous job status contract that is independent of transport (polling vs. SSE). Numerical latency targets remain configuration and evaluation parameters rather than rigid architectural invariants.
- **Opaque Evidence Reference Isolation & Modality Preservation**:
  - Public and client-facing APIs never expose internal S3 object storage keys, relational database tables, or filesystem paths. Master evidence is addressed exclusively through opaque `evidence_ref` tokens resolved to time-limited, signed URLs upon authorized request. Evidence modality (temporal video/audio, static spatial visual, text excerpt, multimodal) is strictly preserved.
- **Grounded Generation Operational Firewall & Streaming Safety**:
  - The Grounded Generation subsystem (Phase 6) receives the authorized `RetrievedEvidenceBundle` compiled exclusively by Phase 5. Phase 6 has zero independent database or storage access. Intermediate or streamed generation tokens must **never** bypass Phase 6 grounding validation to be presented as authoritative craft knowledge.
- **Domain Abstention as a First-Class Domain Outcome**:
  - Abstention is represented as a valid domain result preserving craft integrity and is not treated as an infrastructure failure. The mapping to HTTP status codes (such as returning HTTP 200 with `answer_status = 'ABSTAINED'`) is an API contract representation convention rather than a deep architectural invariant.
- **Artisan-Gated Canonical State Transitions & Variation Preservation**:
  - Artisan authority governs canonical craft knowledge. Curators may verify and organize, and AI pipelines may extract candidates, but neither can promote candidate claims to canonical status without human governance. Multi-artisan variations must never be silently merged into an artificial synthesis. Review actions (such as flagging for attention) do not invent artificial lifecycle states.
- **Downstream Model Call Consent Firewall**:
  - AI model invocations are blocked at the gateway if an asset's or claim's artisan consent deeds do not explicitly permit AI processing. Downstream model calls are restricted to providers whose data policies comply with the applicable consent and usage scope. Access rights and usage rights remain strictly distinct.
- **Decoupled API Contract Versioning**:
  - External public API versioning (`/v1`) is strictly decoupled from internal database schema versions, pipeline versions, model checkpoint tags, prompt template versions, and benchmark dataset versions.
- **Zero Database Schema Modifications**:
  - API contracts are derived from domain responsibilities and existing persistence capabilities; they do not expose the database schema directly. Phase 10 introduces zero database migrations, new tables, or schema modifications.

---

## Phase 11: Frontend Architecture & User Experience (LOCKED)
- **Presentation-Only Client Boundary & Zero Direct Access Invariant**:
  - Next.js (React + TypeScript) is strictly an untrusted presentation client. The frontend has zero direct connection to PostgreSQL, pgvector, Redis, S3 object storage, or external AI model APIs, and does not contain a secondary backend inside Next.js. All data interactions are mediated exclusively through FastAPI typed contracts.
- **Evidence & Provenance Preservation Invariant**:
  - Authoritative craft knowledge presented by the frontend must preserve its provenance and evidence relationship where evidence is applicable. The UI must provide an appropriate path to inspect supporting evidence when such evidence is available and authorized. Opaque `evidence_ref` tokens conceal internal storage paths. Craft exemplars (e.g., Sikalnayakanpet Kalamkari and Thanjavur traditions) serve as illustrative reference points within a craft-generic architecture.
- **Artisan Epistemic Primacy & Role-Bounded Governance**:
  - Artisan authority governs canonical craft knowledge regardless of formal seniority title; exact governance depends on the tradition and community context. Curators assist, organize, and flag but cannot silently override required artisan authority. Administrators manage platform health but possess zero craft authority and no consent bypass.
- **Validation-Safe Streaming & Epistemic Humility UX**:
  - The frontend may display progress events, status updates, provisional states where explicitly supported, or validated answer chunks where the backend contract permits them. The frontend must never present unvalidated intermediate model output as authoritative craft knowledge. Authoritative grounding validation remains the sole responsibility of FastAPI and Phase 6. Missing evidence triggers an informative, respectful domain abstention explaining the archival boundary rather than a generic error.
- **Multi-Artisan Variation Preservation Without Consensus Flattening**:
  - Divergent practices across artisans, workshops, and lineages (`VARIES_FROM`, `CONTRADICTS`) are presented side-by-side with explicit attribution and artisan reasoning, preventing false consensus, silent averaging, or synthetic homogenization.
- **Vernacular Terminology Preservation & Derived Translation**:
  - Original vernacular terminology is preserved and remains authoritative. Translations, functional glosses, and transliteration representations serve as derived accessibility representations. Translation must not silently erase or replace original terms where preserving them is important; learners may receive clear explanations in their requested language.
- **Responsibility-Driven State Architecture & Presentation-Level Auth**:
  - State management is defined by architectural responsibility: server state remains distinct from local UI state; server caching and revalidation must be explicit; server state must not become global mutable client state unnecessarily. Dedicated caching libraries (e.g., TanStack Query, SWR) remain implementation candidates.
  - Authentication and session state are represented safely in the frontend without exposing secrets or credentials; frontend session state is presentation state, not a security boundary; FastAPI remains authoritative for authentication and authorization.
- **Context-Appropriate Rendering & Bandwidth Efficiency**:
  - Rendering utilizes server rendering where beneficial (e.g. SEO, initial delivery, static craft documentation) and client rendering where interaction requires it (e.g. media scrubbing, grounded Q&A, adjudication workflows). Avoids unnecessary client-side JavaScript. Exact rendering modes (SSR, CSR, ISR) remain implementation decisions evaluated empirically.
- **Comprehensive Multimodal Accessibility as Architectural Requirement**:
  - Accessibility is an architectural requirement, targeting applicable WCAG criteria empirically across keyboard operability, screen readers, synchronized captions/transcripts, focus management, accessible forms, non-color-only status cues, and multilingual script rendering. Universal numerical contrast ratios (e.g. 7:1) and exact keyboard shortcut bindings remain empirical/configuration targets rather than rigid architectural locks.
- **Discrete Stage Asynchronous Job Tracking**:
  - Asynchronous pipeline progression is presented through meaningful, discrete operational stages corresponding to actual backend tasks, avoiding arbitrary progress percentages.
- **Zero Database Schema Modifications**:
  - Phase 11 introduces zero database schema modifications, migrations, or new tables.

---

## Phase 12: Security, Privacy & Governance Architecture (LOCKED)
- **Cultural Stewardship & Asset-Centered Security Mandate**:
  - Security in Kaivinai protects twelve core assets: people, artisan identities, cultural knowledge, consent decisions, usage rights, evidence, media, canonical knowledge, AI processing boundaries, evaluation data, infrastructure, and auditability. Security is anchored in cultural heritage stewardship and intellectual sovereignty, not merely perimeter database defense.
- **FastAPI Authoritative Gatekeeper & Untrusted Client Invariant**:
  - The FastAPI gateway is the sole authoritative gatekeeper for authentication, authorization, and consent enforcement. Next.js is strictly an untrusted presentation client with zero direct database, Redis, storage, or model provider access, and zero client-visible secrets.
- **Six-Stage Contextual Authorization Pipeline**:
  - Authorization transcends coarse RBAC by evaluating identity, role (`LEARNER`, `ARTISAN`, `CURATOR`, `ADMIN`), resource lineage relationship, consent scope, usage rights, and lifecycle state. Viewing permission does not confer AI processing, evaluation, or redistribution rights.
- **Strict Separation of Access Rights vs. Usage Rights**:
  - Access rights (`access_scope`) and usage rights (`usage_rights`) are strictly decoupled. Content viewable by learners or researchers cannot be processed by AI models without explicit AI processing authorization.
- **Contextual Artisan Epistemic Primacy & Bounded Administrative Authority**:
  - Artisan authority governs canonical craft knowledge according to the applicable tradition and community governance context. Curators assist with triage, glossary linking, and review organization, but cannot execute canonical claim approvals. Administrators manage platform infrastructure with zero craft authority, zero consent override capability, and zero access to restricted cultural secrets. AI models have zero craft authority.
- **Provenance-Preserving Consent Revocation & Epistemic Integrity**:
  - Artisans maintain permanent sovereignty to revoke consent. Consent revocation does not alter the epistemic lifecycle or identity of the KnowledgeClaim (which remains strictly `CANDIDATE`, `ARTISAN_APPROVED`, `SUPERSEDED`, or `REJECTED`). Instead, evidence availability, processing eligibility, retrieval eligibility, visibility, and usage rights are updated according to the revoked consent state. Revocation immediately invalidates public search, clears caches, neutralizes active access paths to the extent supported by storage architecture, and halts active processing. Derived retrieval artifacts must be invalidated or excluded from retrieval and processing according to the applicable consent and usage-right state. Derived artifacts are invalidated, restricted, deleted, or retained according to applicable consent, provenance, legal, evaluation, and operational requirements without executing destructive database cascades that would corrupt historical provenance or forensic auditability.
- **Extensible Cultural Sensitivity Governance**:
  - Supports community-restricted, esoteric, and sacred craft traditions under the extensible four-axiom principle: *"Can be seen" $\neq$ "Can be processed" $\neq$ "Can be taught publicly" $\neq$ "Can be redistributed"*. Adapts to tradition-specific governance without monolithic assumptions.
- **Protected Master Evidence Storage & Opaque Token Resolution**:
  - Master evidence must be protected against unauthorized modification via appropriate storage mechanisms (e.g., versioning, write restrictions, or immutability controls). Buckets are private by default; clients interact exclusively via time-limited access tokens issued by FastAPI after authoritative authorization. Storage keys and bucket topologies are never exposed. Ingestion workers execute in isolated environments with content validation and decompression protections.
- **AI Provider Eligibility Framework & Restricted Data Processing Boundary**:
  - External AI processing is permitted only when the provider and processing pathway satisfy applicable consent scope, usage rights, privacy requirements, security requirements, retention requirements, data-processing restrictions, and regional/residency requirements. Restricted knowledge must not cross an unauthorized external processing boundary; the architecture supports approved compliant processing environments for sensitive heritage (local inference, isolated inference, approved managed providers, or other policy-compliant execution environments).
- **Prompt Injection Defense & Phase 6 Modality-Aware Grounding Validation**:
  - All incoming text (queries, transcripts, metadata) is treated as untrusted data, never instructions. Prompts use structured encapsulation, and generated outputs must pass Phase 6 proposition-level, modality-aware grounding validation across text, audio, video, static images, and spatial evidence before emission. Injected instructions that fail grounding trigger safe domain abstention.
- **Scope-Partitioned Caching & Fail-Closed Invariants**:
  - Cached content must never cross an authorization, consent, or usage-rights boundary; cache keys encode all authorization dimensions relevant to correctness. On critical service degradation or validator unavailability, sensitive operations fail closed and generation safely abstains.
- **Zero Database Schema Modifications**:
  - Phase 12 introduces zero database migrations, new tables, or schema modifications.

---

## Phase 13: Infrastructure, Deployment & Operations Architecture (LOCKED)
- **Modular Monolith & Failure-Isolated Asynchronous Worker Architecture**:
  - Kaivinai deploys as a modular FastAPI authoritative backend coupled with Celery background workers and an untrusted Next.js presentation tier. Premature microservice fragmentation is explicitly rejected. Compute-heavy media transcoding and candidate extractions run in isolated worker environments with bounded execution, preventing background load from starving synchronous API traffic.
- **PostgreSQL 16 + pgvector Authoritative System of Record**:
  - PostgreSQL 16 with pgvector extension is the sole authoritative system of record for all relational claims, variations, provenance edges, vector embeddings, full-text search indexes, and append-only governance audit logs. Vector index configuration is selected and validated through Phase 8 retrieval evaluation and workload benchmarking. Zero database schema modifications, new tables, or DDL migrations are introduced in Phase 13.
- **Redis Asynchronous Broker & Scope-Partitioned Cache (Durability Decoupled from Eviction)**:
  - Redis serves as the Celery task broker, transient result backend, and scope-partitioned query cache. Redis is explicitly non-authoritative and is never the system of record. Task durability and recovery rely on Celery semantics and durable application state in PostgreSQL (`ExtractionRun`), not an assumption that a particular Redis eviction policy protects active queue messages. Cache eviction configuration remains implementation/configuration-specific.
- **Protected Master Evidence Storage & Private-by-Default S3 Storage**:
  - Storage is partitioned across `staging/`, `master-vault/`, `derivatives/`, and `evaluation/`. Master evidence is stored in `master-vault/` with controls preventing unauthorized modification or deletion (via versioning, immutability controls, retention controls, or access restrictions; WORM is not locked). Public access is completely blocked; media resolution is mediated exclusively via short-lived pre-signed URLs issued by FastAPI after verifying caller authorization and consent state. Presigned URL TTLs and staging lifecycle deletion intervals remain configurable.
- **Strict Multi-Environment Data Isolation & Cultural Data Quarantine**:
  - Local development, CI test runners, staging, and production are completely isolated. Production cultural and media data must not casually appear in development or test environments. Local development and test environments rely on synthetic fixtures, sanitized data, or explicitly consent-approved test media. Local development must provide reproducible equivalents for required backing services without exposing production cultural data.
- **Managed Container Platform Strategy & Balanced Runtimes**:
  - Initial deployment prefers a managed container platform with managed PostgreSQL and managed supporting services, minimizing operational overhead while preserving container portability. Specific hosting providers (Cloud Run, Render, Railway, AWS ECS, managed VPS) remain implementation-specific. Serverless is not categorically rejected; long-running media processing requires environments suited for sustained workloads, while hybrid serverless/container architectures remain viable for lightweight components.
- **Eligible AI Provider Gateways & Grounding-Preserving Sanitization**:
  - External AI processing is permitted only when the selected provider and processing pathway satisfy applicable consent, usage-rights, privacy, security, retention, regional, and data-processing requirements. Universal zero-training/ZDR requirements are not locked as universal invariants. Outbound payload sanitization minimizes sensitive unneeded data but must preserve all proposition-supporting evidence, attribution, timestamps, terminology, modality, scope, and provenance identifiers needed for Phase 6 grounding. Provider outages are classified under Phase 6 failure taxonomy and must never be misclassified as grounding-validation failures.
- **Encrypted Transport & Infrastructure Security Realization**:
  - Ingress and inter-service communications utilize encrypted transport using current, secure, appropriately configured protocols (exact TLS version, ciphers, and termination belong to deployment implementation). Enforces private data services, least-privilege roles, non-root execution, controlled ingress/egress, runtime secret injection (zero secrets in git or client bundles), and worker scratch isolation. Specific UIDs, mount flags, and firewall vendors remain implementation-specific.
- **Observable Services & Non-Leaking Telemetry**:
  - Services emit structured JSON logs, metrics, correlation IDs (`X-Correlation-ID`), and dependency-aware health probes (`/health/live`, `/health/ready`). Telemetry backends (Prometheus, Grafana, etc.) are implementation-specific choices; the architecture requires observable services, not a vendor lock-in. Dual-stream logging strictly separates transient operational logs from relational governance audits in PostgreSQL.
- **Automated Backup & Conceptual Post-Restore Consent Reconciliation**:
  - Backups of PostgreSQL and object storage must be automated, encrypted, access-protected, regularly tested, and supported by documented recovery procedures. RPO and RTO recovery objectives are defined prior to production based on risk and cost. Restoration must not silently re-enable access to knowledge whose current governance/consent state no longer permits access; post-restore reconciliation executes conceptually against authoritative governance state available to the restored environment without inventing a second system of record.
- **Tooling Independence & Migration Discipline**:
  - Tooling choices (Pydantic Settings, Alembic, Ruff, Black, Mypy, Vitest, Bandit, pip-audit, npm audit) are classified as implementation-specific. Locked capabilities include configuration validation, fail-fast boot, static analysis, type checking, security scanning, automated testing, and disciplined migration management (explicit ownership, staging validation, pre-migration snapshots, forward compatibility).
- **Comprehensive Failure Modes & Resilience Invariants**:
  - Defines safe handling for outages across PostgreSQL, Redis, object storage, workers, AI providers, network partitions, and caches. Infrastructure failures must never create false knowledge, unauthorized access, silent data loss, or incorrect consent state.
- **Architectural Classification**:
  - **LOCKED**:
    - FastAPI authoritative backend
    - PostgreSQL + pgvector system of record
    - Redis/Celery asynchronous architecture
    - S3-compatible private-by-default media storage
    - Next.js untrusted presentation client
    - worker isolation for expensive media/AI processing
    - Local/Test/Staging/Production environment separation
    - no production cultural data in casual development
    - backup and recovery capability
    - observability capability
    - infrastructure preserving consent and governance invariants
    - controlled network boundaries
    - zero database schema modifications
  - **EXPERIMENTAL**:
    - exact deployment topology
    - local vs managed model execution
    - worker scaling strategy
    - caching implementation
    - observability implementation
    - storage lifecycle strategy
    - infrastructure cost optimization
  - **CONFIGURATION**:
    - replica counts
    - CPU/memory
    - worker concurrency
    - timeouts/retry caps
    - cache TTL
    - backup frequency/retention
    - rate limits/upload quotas
    - autoscaling thresholds
    - budget/token limits
  - **IMPLEMENTATION-SPECIFIC**:
    - cloud provider
    - managed PostgreSQL provider
    - Redis provider
    - object storage provider
    - reverse proxy/load balancer
    - CI/CD platform
    - container registry
    - secrets manager
    - telemetry backend
    - migration tool
    - security scanners
    - exact runtime configuration
  - **DEFERRED**:
    - Kubernetes
    - multi-region
    - active-active database
    - dedicated GPU clusters
    - service mesh
    - multi-cloud
    - confidential computing
    - HSM
- **Zero Database Schema Modifications**:
  - Phase 13 introduces zero database migrations, new tables, or schema modifications.

---

## Phase 14: Implementation & Integration Plan (LOCKED)
- **Authoritative Implementation Framework**:
  - The Phase 14 Implementation Constitution, dependency-ordered 29-stage roadmap, pre-implementation read protocol, 17-tier testing strategy, architecture compliance verification, formal architecture change protocol, 15-checkpoint strategy, and Definition of Done are formally LOCKED and authoritative for all engineering execution.
- **Implementation Constitution as Supreme Engineering Invariant**:
  - Implementation adheres strictly to the 12 non-negotiable rules: locked architecture cannot be silently changed; implementation choices must be documented in DECISIONS.md; no subsystem bypasses another's ownership boundary; Next.js has zero infrastructure credentials; FastAPI is authoritative backend; PostgreSQL is system of record; evidence/provenance cannot be discarded; consent and usage rights enforced server-side; candidate extraction $\neq$ canonical knowledge (no unverified AI claims promoted to ARTISAN_APPROVED without governance review; claims never enter canonical knowledge representation without approval); GroundedGeneration receives only RetrievedEvidenceBundle with zero direct persistence access; Phase 8 evaluation governs experimental promotion; no speculative or unrequested features.
- **Document Authority Hierarchy**:
  - Establishes binding authority order: 1. DECISIONS.md $\to$ 2. Relevant locked architecture document $\to$ 3. API_CONTRACTS.md $\to$ 4. Database architecture / DATA_MODEL.md $\to$ 5. PROJECT_SPEC.md $\to$ 6. IMPLEMENTATION_PLAN.md $\to$ 7. Technical documentation $\to$ 8. Code. If code conflicts with architecture, code must be corrected unless an explicit architectural review amends architecture documents.
- **Pre-Implementation Read Protocol**:
  - Mandatory 10-step protocol (A–J) executed prior to coding for every task to guarantee alignment with locked decisions, data models, API contracts, and security firewalls.
- **Dependency-Ordered Build Sequence Across 29 Stages**:
  - Translates abstract architecture into 29 dependency-ordered stages: Foundation $\to$ Config $\to$ Early Minimal CI Foundation $\to$ Local Backing Services $\to$ DB Connection $\to$ Schema Migrations $\to$ Domain Entities & ORM Separation $\to$ FastAPI Monolith $\to$ AuthN & Session Capabilities $\to$ Contextual Authorization Model $\to$ Object Storage $\to$ Celery Workers $\to$ 8 Phase 9 Capability Adapters & Mocks $\to$ Media Ingestion API $\to$ Transcoding $\to$ Candidate Extraction $\to$ Review Workflow $\to$ Minimal Evaluation Foundation $\to$ Vector Embeddings & Promoted Index $\to$ Hybrid Retrieval (Promoted Fusion) $\to$ Evidence Bundle Assembly $\to$ Grounded Generation Firewall $\to$ Multilingual Glossary $\to$ Full Evaluation Harness $\to$ Phase 10 API Contract Audit $\to$ Next.js App Shell $\to$ Learner & Artisan UI $\to$ Observability $\to$ Vertical Slice & CI Hardening.
- **Database Implementation Discipline**:
  - Faithfully implements locked Phase 3 schema through ordered Alembic migrations without modifying table structures, column definitions, or relational constraints. Migration file count and grouping are implementation details. Application-generated UUIDv7 primary keys (exact generation library/utility implementation-specific). Composite foreign keys lock evidence to master media; partial unique indexes for latest and current approved claim versions. Vector index strategy (type, parameters, distance/similarity metric and related tuning) is selected via Phase 8 benchmark evaluation. Zero schema drift permitted.
- **AI Capability Abstractions (All Eight Phase 9 Interfaces)**:
  - All AI model interactions reside strictly behind the eight Phase 9 capability interfaces: `SpeechToTextProvider`, `EmbeddingProvider`, `RerankerProvider`, `ExtractionProvider`, `GroundedGenerationProvider`, `GroundingValidatorProvider`, `TranslationProvider`, and `TransliterationProvider`. Zero vendor SDK leakage into domain or service layers. Mock adapters enable deterministic provider-independent tests without external model-provider calls.
- **Grounded Generation Firewall Isolation**:
  - GroundedGeneration subsystem receives only the authorized `RetrievedEvidenceBundle`, possessing zero direct persistence, storage, or retrieval credentials or sessions. Modality-aware entailment validation required before emission. First-class domain abstention on insufficient evidence. Compliance tests verify boundary isolation.
- **Contextual Authorization & Semantic Consent Revocation**:
  - Contextual authorization model (Identity $\to$ Role $\to$ Resource Relationship $\to$ Consent $\to$ Usage Rights $\to$ Policy Decision). Checks may be combined, reordered, or cached where correctness and security permit. Ambiguous, missing, or corrupted consent state fails closed. Consent revocation semantically excludes affected claims from unauthorized retrieval and processing according to current governance state (via filtering, invalidation, or cache purge; correctness is invariant).
- **Early Minimal CI Foundation & 17-Tier Testing Strategy**:
  - Early CI quality checks (formatting, linting, type-checking, basic unit tests) established after repo bootstrap; full CI pipeline hardening at final stage. 17-tier testing strategy including architecture compliance verification tests.
- **Early Evaluation Foundation vs Full Evaluation Harness**:
  - Minimal Evaluation Foundation established at Stage 18 (experiment config, benchmark loading, metric execution, candidate comparison) to evaluate retrieval/model choices before promotion. Full Evaluation Harness established at Stage 24 for system-level regression gating across approved benchmark domains defined by Phase 8.
- **Incremental API Realization**:
  - API endpoints implemented incrementally alongside backend capabilities; Stage 25 performs completeness audit, consistency validation, error-model verification, and wire contract tests.
- **Language-Neutral Transliteration Architecture**:
  - Original vernacular terminology preserved; transliteration architecture is language-neutral; derived transliterations and validated aliases preserved. ISO 15919 is not an architectural invariant.
- **Vertical Slice Strategy (Fifteen Checkpoints)**:
  - Exercises end-to-end golden path across fifteen discrete Git checkpoints (CP-01 through CP-15) with retrieval index synchronization without hardcoded dependency on HNSW, and evidence-linked timestamp/keyframe navigation via opaque evidence_ref.
- **Formal Architecture Change Protocol & Stop-Work Trigger**:
  - If implementation uncovers an architectural conflict, work immediately halts, an Architecture Conflict Brief is logged, downstream impact evaluated, formal amendments approved, compatibility audit re-run, and phase re-locked before resuming coding.
- **Implementation Decision Logging Mechanism**:
  - All significant technical implementation choices recorded in `docs/DECISIONS.md` under Implementation Decisions Log using structured format (decision, category, rationale, alternatives, affected subsystem, reversibility, status).
- **First Build Milestone Specification & Definition of Done**:
  - Milestone 1 establishes repository layout, Python/TypeScript dependencies, early CI quality checks, local Docker Compose baseline, configuration engine, Alembic migrations, database connection, FastAPI application shell, and initial test runner.
  - Definition of Done enforces: all applicable required unit, integration, contract, and architecture-compliance tests pass with no unresolved blocking failures; static type checking passes per configured repository policy; required linters and formatters pass per repository configuration with no unresolved blocking diagnostics; wire schemas strictly match Phase 10; zero unauthorized schema changes; zero secret leakage.
- **Phase 14 Decision Classification**:
  - **LOCKED**:
    - Implementation Constitution (12 rules)
    - Document Authority Hierarchy (8 levels)
    - Pre-implementation 10-step read protocol
    - Task specification template & Definition of Done
    - 29-stage dependency build sequence
    - All eight Phase 9 capability interfaces
    - Grounded generation firewall & isolation
    - Ingestion/review boundary (Candidate $\neq$ Canonical knowledge representation)
    - Contextual authorization model & fail-closed consent
    - Language-neutral transliteration architecture
    - Phase 8 authority over experimental promotion and benchmark scope
    - Formal Architecture Change Protocol
    - Architecture compliance verification tests
    - Milestone 1 scope
    - Zero database schema modifications
  - **EXPERIMENTAL**:
    - Vector index type, parameters, and distance/similarity metric tuning (evaluated via Phase 8)
    - Retrieval fusion and ranking strategy (dense-only, lexical-only, hybrid, reranker, alternative fusion)
    - Exact cross-encoder reranker model
    - Chunking and segmenting granularity
  - **CONFIGURATION**:
    - Database pool size, timeouts, overflow
    - Celery worker concurrency, prefetch, retry limits
    - Token expiration and session TTL
    - Rate limits and upload size caps
    - Evaluation sample sizes and benchmark thresholds
  - **IMPLEMENTATION-SPECIFIC**:
    - Migration file grouping and count
    - UUIDv7 generation library/mechanism
    - Concrete authentication/session library and token format
    - ORM mapping session patterns
    - Concrete provider SDK adapters
    - CSS utilities and component library primitives
    - Local test runner and linter tools
  - **DEFERRED**:
    - Gesture comparison
    - Pronunciation coaching
    - Live collaborative annotation
    - Offline / PWA sync
    - Decentralized identity / blockchain
    - Confidential computing / HSM
    - Multi-region replication
    - Kubernetes & service mesh
    - Dedicated GPU clusters
    - Multi-cloud orchestration
- **Zero Database Schema Modifications**:
  - Phase 14 introduces zero database migrations, new tables, or schema modifications.

---

## Implementation Decisions Log

### [IMP-01-01] Backend Tooling & Quality Baseline (Ruff, Mypy, Pytest)
- **Date**: 2026-10-08
- **Subsystem**: Foundation & Tooling (Stage 01)
- **Category**: IMPLEMENTATION-SPECIFIC
- **Decision**: Adopt Ruff (linter/formatter), Mypy (strict type checker), and Pytest + pytest-asyncio (test runner) as the authoritative backend code quality tooling.
- **Rationale**: Ruff provides high-performance linting and formatting replacing flake8, isort, and black with unified configuration; Mypy enforces strict static typing required by Phase 14 Definition of Done; Pytest provides clean async test execution.
- **Alternatives Considered**: Flake8 + Black + isort; Pylint.
- **Affected Subsystem**: `backend/pyproject.toml`, backend test suite.
- **Reversibility**: High.
- **Status**: ADOPTED

### [IMP-01-02] Python Dependency Management Baseline (Virtualenv + pyproject.toml)
- **Date**: 2026-10-08
- **Subsystem**: Foundation & Tooling (Stage 01)
- **Category**: IMPLEMENTATION-SPECIFIC
- **Decision**: Establish a two-tier dependency management and installation hierarchy:
  1. `backend/pyproject.toml` is the canonical, declarative project dependency specification (PEP 621) defining core runtime (`dependencies`) and tooling (`project.optional-dependencies.dev`).
  2. `requirements.txt` at workspace root is strictly a generated environment snapshot / freeze of the active virtual environment (`.venv`), generated via `pip freeze` encoded strictly in standard UTF-8 (preventing Windows PowerShell UTF-16LE redirection artifacts).
  3. The canonical installation workflow is:
     - Development: `python -m venv .venv` followed by `pip install -e "./backend[dev]"`
     - Pinned snapshot replication: `pip install -r requirements.txt`
- **Rationale**: Separates declarative intent from environment state pinning while adhering strictly to standard Python tooling without introducing external package manager lock-in. Ensures deterministic replication across environments.
- **Alternatives Considered**: Poetry, Pipenv, Conda, treating requirements.txt as primary manual manifest.
- **Affected Subsystem**: `.venv`, `backend/pyproject.toml`, `requirements.txt`.
- **Reversibility**: High.
- **Status**: ADOPTED

### [IMP-02-01] Typed Configuration Engine & Fail-Fast Validation (Pydantic Settings)
- **Date**: 2026-10-08
- **Subsystem**: Core Runtime Primitives (`backend/app/core/config.py`)
- **Category**: IMPLEMENTATION-SPECIFIC
- **Decision**: Implement the platform configuration engine via Pydantic Settings v2 (`pydantic_settings.BaseSettings`) with model validators enforcing fail-fast boot checks (prohibiting default secrets, debug mode, default credentials, and synchronous database drivers in staging/production).
- **Rationale**: Realizes Phase 13 Section 17 configuration invariants and Phase 14 Layer 1 requirements with strong type safety, IDE autocompletion, environment variable overrides, `.env` file loading, and zero runtime latency via `@lru_cache` singleton accessor.
- **Alternatives Considered**: python-decouple, dynaconf, raw os.environ access.
- **Affected Subsystem**: `backend/app/core/config.py`, `.env.example`, `backend/tests/unit/test_config.py`.
- **Reversibility**: High.
- **Status**: ADOPTED

### [IMP-03-01] Early Minimal CI Foundation & Local Runner Parity (GitHub Actions + scripts/run_checks.py)
- **Date**: 2026-10-08
- **Subsystem**: Continuous Integration & Quality Automation (`.github/workflows/ci.yml`, `scripts/run_checks.py`)
- **Category**: IMPLEMENTATION-SPECIFIC
- **Decision**: Adopt GitHub Actions (`.github/workflows/ci.yml`) as the authoritative continuous integration workflow enforcing Tier 01 quality gates (Ruff linting, Ruff formatting verification, Mypy strict type checking, Pytest unit and compliance tests, and Next.js TypeScript type checking) alongside a cross-platform Python local runner (`scripts/run_checks.py`) providing developer-to-CI parity.
- **Rationale**: Enforces Phase 14 Definition of Done (Section 28) and 17-Tier Testing Strategy Tier 01 automatically on every pull request and push to main branches, preventing regressions in type safety, linting hygiene, and architecture boundary invariants without external cloud service dependencies.
- **Alternatives Considered**: Makefile (poor Windows compatibility), tox, pre-commit-only.
- **Affected Subsystem**: `.github/workflows/ci.yml`, `scripts/run_checks.py`, `backend/tests/compliance/test_ci_configuration.py`.
- **Reversibility**: High.
- **Status**: ADOPTED

### [IMP-03-02] Frontend Dependency Strategy & Future Lockfile Milestone
- **Date**: 2026-10-08
- **Subsystem**: Frontend Presentation Tier (`frontend/package.json`)
- **Category**: IMPLEMENTATION-SPECIFIC
- **Decision**: In Stage 01–25, the frontend repository remains a lightweight presentation boundary skeleton without a committed `package-lock.json`. CI utilizes `npm install` for dependency resolution. The generation and commitment of a deterministic `package-lock.json` and transition to `npm ci` is formally deferred to Stage 26 (Next.js Presentation Application Shell & Typed API Client Boundary).
- **Rationale**: Preserves focus on backend authoritative systems, data architecture, and AI capability adapters while avoiding premature lockfile churn during early scaffolding phases.
- **Alternatives Considered**: Commit lockfile during Stage 01/03, migrate to pnpm/yarn.
- **Affected Subsystem**: `frontend/`, `.github/workflows/ci.yml`.
- **Reversibility**: High.
- **Status**: ADOPTED

### [IMP-04-01] Local Development Backing Services (Docker Compose Baseline & Runtime Verification)
- **Date**: 2026-10-08
- **Subsystem**: Infrastructure Declarations / Local Development (`deploy/local/docker-compose.yml`, `deploy/local/init-db.sql`, `scripts/verify_local_stack.py`)
- **Category**: IMPLEMENTATION-SPECIFIC
- **Decision**: Establish the authoritative declarative Docker Compose baseline for local development backing services:
  - PostgreSQL 16 + pgvector using `pgvector/pgvector:pg16` with `./init-db.sql` initializing `uuid-ossp`, `pgcrypto`, and `vector` extensions with zero premature table creation.
  - Redis 7 using `redis:7-alpine` with Append-Only File (AOF) persistence for Celery message broker and cache.
  - MinIO S3-compatible object storage pinned via verified immutable SHA-256 digest: `cgr.dev/chainguard/minio:latest-dev@sha256:b963236e6821c93316e1ba210183d908fc10a3edd7e1818ae9156723417afb95` (MinIO `RELEASE.2026-09-22T19-25-18Z`) with `wget`-based healthcheck.
  - Automated bucket initialization using pinned MinIO Client: `cgr.dev/chainguard/minio-client:latest-dev@sha256:603a402c2cd1543109c39eb5d1f731bd83b3c8f6ee8299b3785c8519fad0f5b5` provisioning the default `kaivinai-media` bucket and exiting with code 0.
  - Isolated bridge network `kaivinai_network` interconnecting backing services.
  - Dedicated smoke verification tool `scripts/verify_local_stack.py` for full runtime validation without making standard unit tests dependent on Docker.
- **Rationale**: Fulfills Phase 13 Section 4 local development architecture and Phase 14 Stage 04 requirements. Pinning immutable digests for MinIO resolves Docker Hub / Quay.io community image deprecation while guaranteeing reproducible local development infrastructure across developer workstations.
- **Alternatives Considered**: Mutable `:latest` tags (rejected for reproducibility failure), unpinned third-party forks, mock in-memory stores.
- **Affected Subsystem**: `deploy/local/`, `scripts/verify_local_stack.py`, `scripts/run_checks.py`, `backend/tests/compliance/test_local_compose_configuration.py`.
- **Checkpoint Commit**: `35a0dd0` (`fix(deploy): pin minio images and add local stack runtime verification (Stage 04)`)
- **Status**: COMPLETE / LOCKED

### [IMP-05-01] Asynchronous Database Connection Pool & pgvector Runtime Verification
- **Date**: 2026-10-08
- **Subsystem**: Backend Infrastructure / PostgreSQL Connectivity (`backend/app/db/session.py`, `backend/app/core/config.py`)
- **Category**: IMPLEMENTATION-SPECIFIC
- **Decision**: Implement the platform's asynchronous PostgreSQL connectivity layer via SQLAlchemy 2.0+ `AsyncEngine` and `async_sessionmaker` powered by the `asyncpg` async PostgreSQL driver:
  - Driver & Dialect: `postgresql+asyncpg://` enforced via Stage 02 configuration validators. `asyncpg` was selected based on PostgreSQL async compatibility, native SQLAlchemy AsyncIO integration, compatibility with the selected PostgreSQL 16 environment, and direct suitability for the application's asynchronous database layer without requiring blocking wrapper threads.
  - Connection Pool Lifecycle: Uses SQLAlchemy's async-compatible connection pool implementation (`AsyncAdaptedQueuePool`) through the `AsyncEngine` constructed via `create_async_engine()` with connection pooling parameters flowing directly from typed `Settings` (`DB_POOL_SIZE`, `DB_MAX_OVERFLOW`, `DB_POOL_TIMEOUT`, `DB_POOL_RECYCLE=1800`, `DB_POOL_PRE_PING=True`). Clean engine disposal via `dispose_engine()`.
  - Session Lifecycle: `async_sessionmaker[AsyncSession]` configured with `expire_on_commit=False` and `autoflush=False`. FastAPI dependency generator `get_async_session()` enforces clean session scoping with automatic rollback on unhandled exceptions and explicit closure.
  - Security & Credential Hygiene: Custom `DatabaseConnectionError` wraps connection failures with credential-masked connection strings (`render_as_string(hide_password=True)`), preventing plaintext credentials from leaking in logs or error traces.
  - Database Health & pgvector Verification: Pure infrastructure functions `check_database_health()` (`SELECT 1;`) and `verify_pgvector_operation()` (`SELECT '[1.0, 2.0, 3.0]'::vector <=> '[1.0, 2.0, 4.0]'::vector;`), executing real cosine distance operations to verify pgvector functionality without creating application tables, schemas, or migrations.
  - Verification & Testing Isolation: Standard unit/compliance test suite remains 100% Docker-independent; live database tests (`backend/tests/integration/test_database_live.py`) and smoke verification (`scripts/verify_local_stack.py`) are explicitly isolated and execute against live PostgreSQL when available.
- **Rationale**: Implements Phase 14 Stage 05 requirements and satisfies Phase 1 Section 1 / Phase 3 Section 1 database invariants without prematurely introducing ORM domain models, database tables, or Alembic migrations (reserved for Stage 06).
- **Alternatives Considered**: psycopg (psycopg3 async - mature but heavier dependency tree compared to lightweight asyncpg), synchronous psycopg2 (strictly rejected per async architecture), raw asyncpg connection pool without SQLAlchemy (rejected to preserve unified session management for future SQLAlchemy models in Stage 06).
- **Checkpoint Commits**:
  - `75140fc` (`feat(db): add async PostgreSQL connection layer and pgvector verification (Stage 05)`)
  - `1da560e` (`docs(db): correct async pool terminology and refine asyncpg rationale (Stage 05)`)
- **Status**: COMPLETE / LOCKED

### [IMP-06-01] Database Schema & SQLAlchemy ORM Persistence Baseline
- **Date**: 2026-10-08
- **Subsystem**: Backend Persistence / Database Schema & SQLAlchemy ORM Mappings (`backend/app/db/`, `backend/alembic/`)
- **Category**: IMPLEMENTATION-SPECIFIC
- **Decision**: Implement the authoritative PostgreSQL schema and SQLAlchemy 2.0 ORM persistence models realizing the locked Phase 3 data architecture, configure the Alembic async migration baseline, and provide automated schema verification tests without introducing domain entities, repositories, or application services:
  1. **Base & UUIDv7 Identity Strategy**: `backend/app/db/base.py` establishes `Base(DeclarativeBase)` with mapped type annotations for `uuid.UUID` (`UUID(as_uuid=True)`) and `datetime` (`DateTime(timezone=True)`). Standard time-ordered UUIDv7 identity generated using Python standard library `uuid.uuid7` with monotonic sortability.
  2. **Complete Phase 3 Schema (22 Tables)**: Defined in modular domain packages under `backend/app/db/models/`:
     - *Identity*: `User` (`users`)
     - *Craft & Artisans*: `CraftTradition` (`craft_traditions`), `ArtisanProfile` (`artisan_profiles`), `Tool` (`tools`), `ToolUsage` (`tool_usages`), `Material` (`materials`), `MaterialUsage` (`material_usages`)
     - *Media & Transcripts*: `MasterMediaAsset` (`master_media_assets`), `MediaSegment` (`media_segments`), `Transcript` (`transcripts`), `Keyframe` (`keyframes`)
     - *Knowledge & Lineage*: `ClaimLineage` (`claim_lineages`), `KnowledgeClaim` (`knowledge_claims`), `ClaimVersion` (`claim_versions`), `ClaimEvidenceAnchor` (`claim_evidence_anchors`), `ClaimRelationship` (`claim_relationships`)
     - *Embeddings*: `EmbeddingModel` (`embedding_models`), `ClaimEmbedding1024` (`claim_embeddings_1024`), `ClaimEmbedding1536` (`claim_embeddings_1536`)
     - *Governance & Auditing*: `ConsentDeed` (`consent_deeds`), `ReviewEvent` (`review_events`), `GovernanceAuditLog` (`governance_audit_log`)
  3. **Relational Invariants & Composite Constraints**:
     - *Composite Foreign Keys*: `claim_evidence_anchors` enforces composite foreign keys `(master_media_id, media_segment_id) -> media_segments(master_media_id, id)`, `(master_media_id, transcript_id) -> transcripts(master_media_id, id)`, and `(master_media_id, keyframe_id) -> keyframes(master_media_id, id)`, ensuring evidence anchors cannot point to segment/transcript/keyframe belonging to a mismatched master media asset.
     - *Version Integrity Partial Unique Indexes*: `claim_versions` enforces `uq_claim_lineage_latest_version` where `is_latest_version = TRUE` (at most one newest draft per lineage) and `uq_claim_lineage_current_approved` where `is_current_approved_version = TRUE` (at most one approved canonical version per lineage).
     - *Dimension Integrity*: `claim_embeddings_1024` and `claim_embeddings_1536` enforce composite foreign keys `(model_id, expected_dimensions) -> embedding_models(id, dimension)` alongside check constraints (`expected_dimensions = 1024` / `1536`), guaranteeing that embeddings cannot be associated with a model of mismatched vector dimensions.
     - *Claim Relationship Self-Edge Constraint*: `claim_relationships` enforces check constraint `chk_no_self_relationship` (`source_claim_id != target_claim_id`), prohibiting direct self-referential edges.
  4. **Alembic Async Migration Baseline**:
     - Configured `backend/alembic.ini` and `backend/alembic/env.py` using `async_engine_from_config` reading `DATABASE_URL` from typed `app.core.config.get_settings()`.
     - Baseline revision `e72f51cfd2db_phase_3_schema_baseline.py` creates extensions (`uuid-ossp`, `pgcrypto`, `vector`), all 22 tables, composite keys, partial unique indexes, check constraints, and provides a clean reverse downgrade. Tested and verified for clean bidirectional migration (`upgrade head` and `downgrade base`).
  5. **Strict Boundary Preservation**:
     - Zero domain entities (`app/domain/*`), repositories (`app/repositories/*`), or application services (`app/services/*`) created.
     - Ordinary unit and compliance tests remain 100% Docker-independent; live database relational verification is isolated in `backend/tests/integration/test_schema_migration_live.py`.
- **Rationale**: Fulfills Phase 14 Stage 06 requirements by turning the locked Phase 3 data architecture into executable, reproducible persistence models and migrations without introducing future-stage leakage.
- **Alternatives Considered**: Raw SQL DDL files without Alembic (rejected for lack of migration lifecycle management); single monolithic model file (rejected for unmaintainable modularity across 22 tables); soft application-level validation of media anchors (strictly rejected in favor of composite database foreign keys).
- **Affected Subsystem**: `backend/app/db/`, `backend/alembic/`, `backend/tests/compliance/test_stage_06_boundaries.py`, `backend/tests/integration/test_schema_migration_live.py`.
- **Reversibility**: Low.
- **Checkpoint Commits**:
  - `629978a` (`feat(db): implement Phase 3 schema models and Alembic baseline (Stage 06)`)
  - `49fd6f0` (`fix(db): add ToolUsage model and latest-version partial unique index (Stage 06 audit)`)
  - `775ef1c` (`docs(db): synchronize authoritative schema documentation and verify 22-table consistency (Stage 06)`)
- **Status**: COMPLETE / LOCKED

### [IMP-07-01] Pure Domain Entities, Repository Abstraction, and Strict ORM Separation
- **Date**: 2026-10-08
- **Subsystem**: Domain Model & Repositories (`backend/app/domain/`, `backend/app/repositories/`)
- **Category**: IMPLEMENTATION-SPECIFIC
- **Decision**: Implement pure domain entities and repository abstractions establishing strict decoupling between persistence and domain logic:
  1. **Pure Domain Entities (`backend/app/domain/`)**:
     - Modeled using immutable Pydantic `BaseModel` (`frozen=True`) with zero SQLAlchemy dependencies or persistence decorators.
     - Centralized time-ordered UUIDv7 generation (`generate_uuid7()`) and UTC timestamp defaults (`utc_now()`).
     - Domain invariants enforced at construction:
       - `KnowledgeClaim`: non-empty original assertion; formal state transitions (`CANDIDATE -> ARTISAN_APPROVED`, `CANDIDATE -> REJECTED`, `ARTISAN_APPROVED -> SUPERSEDED`).
       - `ConsentDeed`: `revoke()` creates immutable revoked copy; `is_ai_processing_permitted()` fail-closed check enforces active status and non-revocation.
       - `ClaimEvidenceAnchor`: composite anchor validation ensures at least one anchor component is present; confidence score bounded in `[0.0, 1.0]`.
       - `MediaSegment`: temporal bounds validation (`start_time_seconds <= end_time_seconds`).
       - `Keyframe`: normalized bounding box validation (`0.0 <= x <= 1.0`).
       - `ClaimRelationship`: self-edge prohibition (`source_claim_id != target_claim_id`).
       - `MasterMediaAsset`: 64-hex SHA-256 hash validation.
       - `User`: excludes password hash and credential fields, strictly isolating authentication secrets.
  2. **Repository Layer (`backend/app/repositories/`)**:
     - Repositories (`ClaimRepository`, `EvidenceRepository`, `ConsentRepository`, `CraftRepository`, `AuditRepository`, `UserRepository`) encapsulate all SQLAlchemy queries.
     - Return strictly pure domain entities to callers; raw SQLAlchemy ORM instances are never leaked across repository boundaries.
     - Specialized operations such as `UserRepository.get_hashed_password_for_user()` keep authentication hash retrieval isolated without exposing hashes on the pure `User` domain entity.
  3. **Strict Layer Boundary Isolation**:
     - Verified by AST-based compliance testing ensuring zero SQLAlchemy imports within `backend/app/domain/`.
     - Zero domain services (`backend/app/services/*`), zero API endpoints (`backend/app/api/v1/*`), zero HTTP/controller logic, and zero external AI model calls created in Stage 07.
- **Rationale**: Realizes Phase 14 Stage 07 requirements and enforces domain/persistence separation mandated by Phase 2, Phase 3, and Phase 10 architectures.
- **Alternatives Considered**: Direct ORM active record pattern (rejected per clean architecture and boundary leakage risks), Dataclasses without validation (rejected in favor of Pydantic frozen models for rich invariant checking), domain entities inheriting from SQLAlchemy DeclarativeBase (strictly rejected per domain/ORM separation invariant).
- **Affected Subsystem**: `backend/app/domain/`, `backend/app/repositories/`, `backend/tests/unit/test_domain_entities.py`, `backend/tests/integration/test_repositories_live.py`, `backend/tests/compliance/test_stage_07_boundaries.py`.
- **Reversibility**: Low.
- **Checkpoint Commits**:
  - `33aab15` (`feat(domain): implement pure domain entities, repository layer, and ORM separation (Stage 07)`)
  - `fdd5bc3` (`docs(domain): record Stage 07 decision IMP-07-01 and checkpoint commit`)
- **Status**: COMPLETE / LOCKED

### [IMP-08-01] FastAPI Monolith Application Shell, Middleware, and Health Probes
- **Date**: 2026-10-09
- **Subsystem**: Backend Gateway & API Shell (`backend/app/main.py`, `backend/app/api/health.py`, `backend/app/core/errors.py`, `backend/app/core/redis.py`)
- **Category**: IMPLEMENTATION-SPECIFIC
- **Decision**: Implement the authoritative FastAPI application shell, middleware pipeline, unified error envelope, and health probes:
  1. **ASGI Application Shell (`backend/app/main.py`)**:
     - Configured via `create_app()` factory with typed metadata (`PROJECT_NAME`, `VERSION`, `ENVIRONMENT`) flowing from `app.core.config.get_settings()`.
     - API docs (`/docs`, `/redoc`) conditionally exposed only in debug/non-production environments.
     - Lifespan context manager gracefully handles startup and clean async database engine disposal (`dispose_engine()`) on shutdown.
  2. **Middleware Pipeline**:
     - *CORS Middleware*: Enforces allowed origins via typed `CORS_ORIGINS` configuration with credentials support.
     - *Correlation ID Middleware*: Inspects and propagates `X-Correlation-ID` (or `X-Request-ID`) across incoming requests and outgoing response headers, auto-generating monotonic `corr_<hex>` tokens when omitted.
  3. **Unified Non-Leaking Error Handling (`backend/app/core/errors.py`)**:
     - Standardized error schema (`APIErrorResponse`) conforming to Phase 10 Section 17.1 with `code`, `message`, `category`, `http_status`, `correlation_id`, and optional `details`.
     - Standardized handlers for `AppError`, `StarletteHTTPException`, `RequestValidationError`, and catch-all `Exception`.
     - Sanitizes internal tracebacks, passwords, SQL syntax, and internal IPs from ever leaking across API boundaries.
  4. **Health & Readiness Probes (`backend/app/api/health.py`, `backend/app/core/redis.py`)**:
     - `GET /health/live`: Fast process liveness probe returning HTTP 200 `{"status": "alive"}`.
     - `GET /health/ready`: Deep dependency-aware readiness probe validating active PostgreSQL connectivity (`check_database_health()`) and Redis connectivity (`check_redis_health()`).
     - Returns HTTP 200 `{"status": "ready", "database": "connected", "redis": "connected"}` when both dependencies respond.
     - Returns HTTP 503 `{"status": "not_ready", ...}` when any dependency fails without leaking internal connection strings, credentials, or network addresses.
  5. **Strict Boundary Preservation**:
     - Zero Stage 09+ business routes (`/v1/auth`, `/v1/claims`, etc.) mounted.
     - Zero domain services implemented in `app/services/`.
- **Rationale**: Realizes Phase 13 Section 6 and Phase 14 Stage 08 requirements, establishing an operational, observable, non-leaking application shell before introducing authentication (Stage 09).
- **Alternatives Considered**: Direct exception re-raising without unified envelope (rejected per Phase 10 API error contract); hardcoded liveness ping only without deep readiness (rejected per Phase 13 Section 6.2 requirement for dependency-aware probes); separate microservices for health checks (rejected per modular monolith architecture).
- **Affected Subsystem**: `backend/app/main.py`, `backend/app/api/health.py`, `backend/app/core/errors.py`, `backend/app/core/redis.py`, `backend/tests/unit/test_app_shell.py`, `backend/tests/integration/test_health_live.py`, `backend/tests/compliance/test_stage_08_boundaries.py`.
- **Reversibility**: Low.
- **Checkpoint Commits**:
  - `42c1976` (`feat(api): implement FastAPI monolith shell, middleware, and health probes (Stage 08)`)
  - `f37693c` (`docs(api): record Stage 08 decision IMP-08-01 and checkpoint commit`)
- **Status**: COMPLETE / LOCKED

### [IMP-09-01] Authentication & Session Token Management Implementation
- **Date**: 2026-10-09
- **Subsystem**: Authentication & Session Management (`backend/app/core/security.py`, `backend/app/services/auth_service.py`, `backend/app/api/deps.py`, `backend/app/api/v1/auth.py`, `backend/app/domain/identity.py`)
- **Category**: IMPLEMENTATION-SPECIFIC
- **Decision**: Implement authoritative authentication, credential protection, session token management, and SecurityContext resolution conforming to Phase 10 and Phase 12 architecture:
  1. **Memory-Hard Credential Protection (`backend/app/core/security.py`)**:
     - Utilizes `hashlib.scrypt` (RFC 7914) with adaptive work factors `n=16384, r=8, p=1, maxmem=32MB` and 16-byte random salts.
     - Formats hashes as `$scrypt$n=16384,r=8,p=1$<salt_hex>$<hash_hex>` within `VARCHAR(255)`.
     - Validates hashes via `hmac.compare_digest` in constant time, preventing timing side-channel attacks.
     - Zero external C-dependencies or foreign binary bindings required.
  2. **Stateless RFC 7519 HS256 Token Format (`backend/app/core/security.py`)**:
     - Emits and verifies HMAC-SHA256 signed JSON Web Tokens using server-side `SECRET_KEY` and `JWT_ALGORITHM`.
     - Access tokens embed `sub` (User UUID), `email`, `username`, `role`, `scopes`, `iat`, `exp` (60m default), and unique `jti`.
     - Refresh tokens embed `sub`, `iat`, `exp` (7d default), and `jti` for secure session rotation.
  3. **Authoritative Shared Revocation & Fail-Closed Session Management (`backend/app/services/auth_service.py`)**:
     - Shared Redis is authoritative for distributed session revocation in deployed environments (staging/production). Revocation on logout or refresh token rotation records revoked `jti` in Redis (`auth:revoked:{jti}`) with TTL matching the token's remaining lifetime.
     - Fail-Closed Operational Guarantee: When shared revocation is required (`allow_in_memory_fallback=False`, enforced by default across deployed environments and HTTP dependencies), any Redis unavailability or connection failure fails closed (`REVOCATION_CHECK_FAILED`, `REVOCATION_STORE_UNAVAILABLE`), denying access to unverified sessions rather than accepting potentially revoked tokens.
     - Strict Environment Isolation: Process-local in-memory fallback is strictly prohibited in staging and production (`ValueError` raised at initialization). In-memory fallback is restricted exclusively to explicitly isolated development/test contexts where the limitation is intentional and opt-in (`allow_in_memory_fallback=True`).
     - Independent Token Expiration: Cryptographic timestamp validation (`exp`) remains fully independent of revocation store reachability, ensuring expired tokens are rejected immediately even if Redis is unreachable.
  4. **Strict Decoupling of AuthN from AuthZ (`backend/app/domain/identity.py`, `backend/app/api/deps.py`)**:
     - `SecurityContext` models authenticated caller identity, role, and scopes.
     - Invariant preserved: authentication establishes caller identity but confers ZERO ambient permissions on resources, claims, or consent deeds.
     - Contextual policy evaluation is strictly decoupled and deferred to Stage 10 (`policy_service.py`).
  5. **API & Boundary Layering (`backend/app/api/v1/auth.py`, `backend/app/main.py`)**:
     - Routes exposed: `POST /v1/auth/register` (201), `POST /v1/auth/login` (200), `POST /v1/auth/refresh` (200), `POST /v1/auth/logout` (200), `GET /v1/auth/me` (200).
     - Standardized exceptions `AuthenticationError` (401) and `AuthorizationError` (403) integrate into the unified `APIErrorResponse` envelope.
     - Zero Stage 10+ policy engines, storage adapters, workers, or business routes mounted.
- **Rationale**: Realizes Phase 10 Section 19, Phase 12 Section 4, and Phase 14 Stage 09 requirements with memory-hard security and zero leakage.
- **Alternatives Considered**: Argon2id via third-party C-bindings (rejected in favor of standard-library scrypt to avoid unmanaged binary wheels on Windows); stateful server-side sessions only (rejected per stateless REST scalability and mobile/web client requirements); external IdP coupling (rejected per Stage 09 specification keeping identity decoupled).
- **Affected Subsystem**: `backend/app/core/security.py`, `backend/app/services/auth_service.py`, `backend/app/api/deps.py`, `backend/app/api/v1/auth.py`, `backend/app/api/v1/router.py`, `backend/app/domain/identity.py`, `backend/tests/unit/test_security_core.py`, `backend/tests/unit/test_auth_service.py`, `backend/tests/integration/test_auth_api_live.py`, `backend/tests/compliance/test_stage_09_boundaries.py`.
- **Checkpoint Commits**:
  - `e664084` (`feat(auth): implement authentication service, session management, and /v1/auth routes (Stage 09)`)
  - `26907a2` (`docs(auth): record Stage 09 decision IMP-09-01 and checkpoint commit`)
  - `383498f` (`fix(auth): enforce fail-closed Redis session revocation and restrict in-memory fallback (Stage 09)`)
- **Status**: COMPLETE / LOCKED

### [IMP-10-01] Contextual Authorization Model & Consent Enforcement Implementation
- **Date**: 2026-10-09
- **Subsystem**: Security & Governance (`backend/app/services/policy_service.py`, `backend/app/api/deps.py`, `backend/app/repositories/craft_repo.py`)
- **Category**: IMPLEMENTATION-SPECIFIC
- **Decision**: Implement the authoritative contextual authorization engine, epistemic sovereignty rules, access vs. usage rights separation, fail-closed consent enforcement, and Phase 5 early retrieval eligibility gate:
  1. **Contextual Policy Evaluation Implementation Strategy (`backend/app/services/policy_service.py`)**:
     - *Implementation Strategy vs. Architectural Invariant*: The architectural invariants are the independently locked policy dimensions established in Phase 12 Section 4: identity/state, role/Separation of Duties (SoD), resource relationship, consent state, access scope, usage rights, artisan authority, and operational eligibility. The six-stage sequence (`Identity ──▶ Role/SoD ──▶ Resource Relationship ──▶ Consent/Scope ──▶ Usage Rights ──▶ Operational State`) is adopted as an *internal implementation organization strategy* to evaluate these dimensions fail-closed. This sequence is NOT promoted to a locked architectural invariant; future policy evaluation remains free to evolve internally (reordering, combining, short-circuiting, caching) without violating the architectural model.
     - *Dimension 1: Identity & Active Status Resolution*: Rejects inactive or suspended user accounts fail-closed (`ACCOUNT_INACTIVE`).
     - *Dimension 2: Base Role Evaluation & Separation of Duties (SoD)*:
       - Curators can triage candidate claims and view drafts, but possess ZERO authority to approve claims (`CURATOR_CANNOT_APPROVE_CLAIM`) or mutate approved canonical claims (`CURATOR_CANNOT_MUTATE_APPROVED_CLAIM`).
       - Administrators hold system management permissions (`SYSTEM_ADMIN`), but possess ZERO craft epistemic authority (`ADMIN_ZERO_EPISTEMIC_AUTHORITY` on claim approval, draft viewing, claim mutation, or consent deed mutation).
       - Learners possess viewing permissions only; zero approval, triage, claim mutation, or consent mutation permissions.
       - Artisans possess claim approval, mutation, and consent deed mutation authority strictly within their workshop/lineage.
     - *Dimension 3: Resource Ownership & Epistemic Authority Relationship*:
       - Cross-artisan checks enforce that an artisan can only approve claims (`caller_artisan_id == claim.artisan_id`), mutate claims, and mutate consent deeds (`caller_artisan_id == consent.artisan_id`) belonging to their own profile/lineage.
       - Candidate drafts and unapproved media of other artisans are hidden from peer artisans and learners (`ARTISAN_CANDIDATE_ACCESS_RESTRICTED`, `LEARNER_CANNOT_VIEW_CANDIDATE`).
     - *Dimension 4: Consent Scope & Access Verification (PUBLIC Scope Semantics)*:
       - Revoked consent deeds immediately deny operational access to all callers (`CONSENT_REVOKED`), while allowing owning artisans to view their own deed governance metadata (`VIEW_CONSENT`).
       - **PUBLIC Scope Baseline Contract**: Authoritative API (Phase 10), Security/Governance (Phase 12), and Retrieval (Phase 5) establish FastAPI as the sole ingress gateway where all protected requests establish an authenticated `SecurityContext` with baseline scope `PUBLIC`. Authenticated callers possessing `PUBLIC` scope are granted baseline read/viewing access to approved canonical craft knowledge only. Anonymous ingress is stopped at authentication boundaries; no anonymous bypass exists.
       - **PUBLIC Never Acts as an Authorization Bypass**: `PUBLIC` access scope strictly preserves the distinction between:
         * *Access/Viewing Permission*: Granted for approved canonical claims and media.
         * *Claim Approval Authority*: Strictly forbidden; requires contributing artisan lineage match (`APPROVE_CLAIM`).
         * *Mutation Authority*: Strictly forbidden; requires owning artisan lineage match (`MUTATE_CLAIM`, `MUTATE_CONSENT`).
         * *AI Processing Rights*: Strictly forbidden; requires explicit `allows_ai_processing = True` on active consent deed (`PROCESS_AI`).
         * *Evaluation Rights*: Strictly forbidden; requires explicit `allows_evaluation_use = True` on active consent deed (`EVALUATION_USE`).
         * *Restricted Evidence Access*: Bounded by scoped evidence anchor permissions; candidate drafts and draft media remain hidden.
         * *Artisan Epistemic Authority*: Preserved exclusively for lineage artisans.
       - Scopes verified strictly: `PUBLIC` requires caller scope `PUBLIC`; `RESEARCH_ONLY` requires caller scope `RESEARCH_ONLY`; `RESTRICTED_COMMUNITY` requires caller scope `RESTRICTED_COMMUNITY` or verified community membership.
     - *Dimension 5: Usage Rights & Processing Authorization (Access Rights != Usage Rights)*:
       - Viewing rights (`access_scope = PUBLIC`) do NOT grant downstream AI processing or evaluation rights.
       - AI model processing (`PROCESS_AI`) requires an active consent deed with `allows_ai_processing = True`. Content marked `ALL_RIGHTS_RESERVED` prohibits AI processing unless explicitly opted-in.
       - Benchmark / evaluation inclusion (`EVALUATION_USE`) requires an active consent deed with `allows_evaluation_use = True`.
     - *Dimension 6: Operational State & Final Policy Decision*: Emits immutable `PolicyDecision(allowed, code, reason, details)` with fail-closed `.raise_if_denied()` raising `AuthorizationError` (HTTP 403).
  2. **Phase 5 Early Retrieval Eligibility Gate (`evaluate_retrieval_eligibility`)**:
     - Evaluates candidate retrieval eligibility prior to search fusion and generation firewall.
     - Enforces all five mandatory invariants:
       1. Claim lifecycle status is `ARTISAN_APPROVED`.
       2. `is_current_approved_version == True` (at most one canonical version per lineage).
       3. Associated consent deed is active and unrevoked (`revoked_at IS NULL`).
       4. Consent `access_scope` is authorized within caller's verified scopes.
       5. Verifiable relational link exists in `claim_evidence_anchors`.
  3. **Repository Integration & Dependency Injection (`backend/app/api/deps.py`)**:
     - Async methods `authorize_claim_access()` and `authorize_consent_mutation()` dynamically resolve claim, consent, and caller artisan profile via `ClaimRepository`, `ConsentRepository`, and `CraftRepository`.
     - Exposes `get_policy_service` FastAPI dependency injecting scoped repositories for HTTP handlers.
  4. **Strict Boundary Preservation**:
     - Zero Stage 11+ storage adapters (`adapters/storage/*`), zero Stage 12+ Celery task workers (`workers/*`), zero new database migrations or schema alterations (22 tables preserved).
     - FastAPI shell routes remain strictly restricted to `/health/*` and `/v1/auth/*`.
- **Rationale**: Realizes Phase 5 Section 2, Phase 12 Section 4, and Phase 14 Stage 10 requirements with strict fail-closed security, cultural epistemic sovereignty, and non-collapsing authorization boundaries.
- **Alternatives Considered**: Simple RBAC role checks (rejected for failing to enforce resource ownership and consent deeds); boolean flags on user profiles (rejected for ambient authority risk); validating consent inside vector indexes rather than policy gate (rejected per Phase 5 early retrieval filtering requirement).
- **Affected Subsystem**: `backend/app/services/policy_service.py`, `backend/app/api/deps.py`, `backend/app/repositories/craft_repo.py`, `backend/tests/unit/test_policy_service.py`, `backend/tests/compliance/test_stage_10_boundaries.py`, `backend/tests/integration/test_policy_service_live.py`.
- **Reversibility**: Low.
- **Checkpoint Commits**:
  - `05ad14a` (`feat(authz): implement contextual authorization model and consent enforcement (Stage 10)`)
  - `3489702` (`fix(authz): clarify contextual policy implementation strategy and harden PUBLIC scope semantics (Stage 10)`)
- **Status**: COMPLETE / LOCKED

### [IMP-11-01] S3-Compatible Object Storage Abstraction & Presigned URLs Implementation
- **Date**: 2026-10-09
- **Subsystem**: Infrastructure & Adapters (`backend/app/adapters/storage/`, `backend/app/api/deps.py`)
- **Category**: IMPLEMENTATION-SPECIFIC
- **Decision**: Implement the authoritative S3-compatible object storage adapter, pure-Python AWS SigV4 presigned URL generation, opaque evidence token resolution, and staging-to-vault promotion semantics:
  1. **Storage Adapter Architecture (`backend/app/adapters/storage/base.py`, `backend/app/adapters/storage/s3.py`)**:
     - `StorageAdapter` abstract base class defining `generate_presigned_put_url`, `generate_presigned_get_url`, `head_object`, `get_object`, `put_object`, `delete_object`, and `promote_staging_to_vault`.
     - Concrete `S3StorageAdapter` implementing pure-Python AWS Signature Version 4 (AWS SigV4) query-parameter signing for presigned URLs and header-based signing for async REST calls via `httpx.AsyncClient`.
     - Zero third-party `boto3` or `botocore` runtime dependencies, ensuring lightweight and fully async I/O.
     - Compatible with both local MinIO development stacks and production S3-compliant object stores (AWS S3, Cloudflare R2, Google Cloud Storage in S3-compatibility mode).
  2. **Isolated Storage Key Namespaces (`build_staging_key`, `build_vault_key`, `build_derivative_key`)**:
     - `staging/{staging_id}/{sanitized_filename}`: Temporary holding zone for direct client uploads with short TTLs.
     - `vault/{sha256[:2]}/{sha256}.{ext}`: Content-addressed immutable WORM master media repository keyed strictly by whole-file SHA-256.
     - `derivatives/{master_media_id}/{filename}`: Transcoded media, normalized audio, and keyframe snapshots linked to master media.
  3. **Direct Client Presigned URL Architecture**:
     - Presigned PUT URLs enable direct multipart/binary upload from web/mobile clients directly to S3/MinIO, preventing server-side bandwidth exhaustion.
     - Presigned GET URLs enable direct media streaming from S3/MinIO to client media players with configurable expiration TTLs (default 3600 seconds, max 604800 seconds).
  4. **Opaque Evidence Reference Token Semantics (`backend/app/adapters/storage/evidence_token.py`)**:
     - Presigned URLs and media streams are resolved strictly from opaque `evidence_ref` tokens (`ev_{payload_b64}.{sig_b64}`).
     - Cryptographic Resource Binding: Each evidence token is bound to `master_media_id`, `claim_id`, `media_segment_id`, `keyframe_id`, and `exp` timestamp via HMAC-SHA256 signature with a random nonce. Tokens cannot be substituted across assets or forged.
     - Internal storage keys (`s3://...`, bucket paths, object keys) and bucket names are NEVER leaked in public API payloads or client-facing data envelopes.
     - Media stream resolution (`resolve_evidence_stream`) strictly validates token signature, expiration, and resource binding, and invokes `PolicyService.evaluate_contextual_policy(action=VIEW_MEDIA)` failing closed on revoked consent deeds, insufficient caller access scopes, or unapproved candidate claims.
  5. **Staging-to-Vault Promotion, Atomic Immutability & Zero Mutation Bypasses**:
     - `promote_staging_to_vault` validates whole-file SHA-256 integrity, transfers verified objects to the content-addressed vault key, and purges the temporary staging object.
     - **Atomic Create-If-Absent Conditional Writes**: Vault writes enforce atomic create-if-absent semantics via HTTP/S3 conditional write header `If-None-Match: *`. S3 and MinIO evaluate precondition checks atomically at write time. Any race condition or concurrent promotion targeting an existing vault key is rejected atomically with HTTP 412 (Precondition Failed) or 409 (Conflict), mapped directly to `StorageImmutableObjectError`. This completely eliminates the check-then-write race vulnerability.
     - **Zero Vault Mutation Bypasses**: Generic `put_object()` and `delete_object()` strictly prohibit targeting `master-vault/` keys. Override arguments (`allow_vault_overwrite`, `allow_vault_delete`) have been completely removed from the `StorageAdapter` public interface. Ordinary callers cannot bypass master-vault protections. Direct client upload via `generate_presigned_put_url()` to vault keys is strictly rejected.
     - **Content-Addressing vs. Physical WORM Deployment Boundary**: The adapter establishes content-addressed naming (`master-vault/{artisan_id}/{sha256}.{ext}`) and application-level atomic immutability enforcement. Physical WORM immutability (guaranteeing non-tampering and non-deletion against rogue storage-layer administrators or compromised S3 credentials) requires bucket-level Object Lock (Compliance or Governance mode) with retention periods configured at the storage infrastructure layer. The application does not falsely claim physical WORM protection without this underlying storage configuration.
  6. **Provider Compatibility Scope**:
     - Pure-Python SigV4 is tested and verified against local MinIO in path-style addressing (`/{bucket}/{key}`).
     - Production AWS S3, Cloudflare R2, or Google Cloud Storage in virtual-hosted style mode require production network configuration verification before claiming universal compatibility.
  7. **Strict Stage 11 Boundaries**:
     - All 22 existing database tables and Alembic migrations preserved without schema drift.
     - Zero Stage 12+ Celery task workers mounted in `backend/app/workers/` (only empty `__init__.py`).
     - Zero Stage 13+ capability adapters mounted in `backend/app/adapters/` (only `storage/`).
     - Zero new business routes mounted on FastAPI shell beyond health probes and `/v1/auth`.
- **Rationale**: Realizes Phase 4 Section 1, Phase 5 Section 2, Phase 10 Section 18.2, Phase 12 Section 4, and Phase 14 Stage 11 requirements with memory-safe async primitives and zero storage key exposure.
- **Alternatives Considered**: Using `boto3`/`aioboto3` (rejected to avoid heavy sync wrappers and unnecessary dependencies when AWS SigV4 is cleanly implementable with standard library `hmac`/`hashlib` and async `httpx`); exposing raw storage keys or bucket paths in API responses (strictly rejected per Phase 5 opaque evidence token invariant); serving media bytes through FastAPI backend proxy (rejected due to excessive server memory and bandwidth consumption).
- **Affected Subsystem**: `backend/app/adapters/storage/`, `backend/app/adapters/__init__.py`, `backend/app/api/deps.py`, `backend/tests/unit/test_storage_adapter.py`, `backend/tests/integration/test_storage_adapter_live.py`, `backend/tests/compliance/test_stage_11_boundaries.py`.
- **Reversibility**: Low.
- **Checkpoint Commits**:
  - `f22336a` (`feat(storage): implement S3-compatible object storage adapter and presigned URLs (Stage 11)`)
  - `d2068bf` (`fix(storage): bind evidence tokens cryptographically and sanitize storage keys (Stage 11)`)
  - `53c083d` (`fix(storage): enforce master media immutability and duplicate promotion gating (Stage 11)`)
  - `dd5d81d` (`fix(storage): enforce atomic conditional create-if-absent and eliminate vault mutation bypasses (Stage 11)`)
- **Status**: COMPLETE / LOCKED

### [IMP-12-01] Redis Broker & Celery Asynchronous Worker Sandbox Implementation
- **Date**: 2026-10-09
- **Subsystem**: Background Workers & Infrastructure (`backend/app/workers/`, `backend/app/core/config.py`)
- **Category**: IMPLEMENTATION-SPECIFIC
- **Decision**: Implement the authoritative Redis-backed Celery application infrastructure, execution sandbox, recursive payload safety validator, and operational dead-letter logging:
  1. **Typed Broker & Result Backend Resolution (`backend/app/workers/celery_app.py`)**:
     - `create_celery_app` configures Celery with automatic fail-fast fallback of `broker_url` and `result_backend` to `Settings.REDIS_URL` when dedicated worker URLs are unspecified.
     - `broker_connection_retry_on_startup = True` ensures resilient worker boot against transient broker delays.
  2. **Strict JSON-Only Serialization (Zero Pickle Vulnerability)**:
     - `task_serializer = "json"`, `result_serializer = "json"`, `accept_content = ["json"]`, `event_serializer = "json"`.
     - Strictly rejects Python `pickle`, `yaml`, `msgpack`, or arbitrary bytecode deserialization across all worker exchanges and queues.
  3. **Three Authoritative Isolated Queues & Direct Exchanges**:
     - `media_transcode`: Compute-heavy video normalization, audio splitting, and keyframe extraction (default queue).
     - `ai_extraction`: Candidate knowledge extraction and evidence anchor binding.
     - `eval_offline`: Background benchmark runs, offline metric execution, and dataset evaluations.
     - Explicit Kombu `Queue` declarations with dedicated direct exchanges (`Exchange(..., type="direct")`) and explicit routing keys matching `INFRASTRUCTURE_ARCHITECTURE.md` Section 10.
  4. **Worker Reliability & Execution Invariants**:
     - `task_track_started = True`: Emits visible progress when tasks transition from queued to active execution.
     - `task_acks_late = True` and `task_reject_on_worker_lost = True`: Enforces at-least-once message delivery. If a worker process crashes, is terminated by OOM killer, or disconnects mid-task, the broker rejects (NACKs) the unacknowledged task so another worker can redeliver it.
     - `worker_prefetch_multiplier = 1`: Prevents worker starvation and unfair task hoarding during long-running media jobs.
     - `result_expires = 3600`: Automatic 1-hour TTL expiration for ephemeral task results stored in Redis.
     - `task_time_limit = 600` (hard timeout), `task_soft_time_limit = 540` (soft timeout triggering cleanup exception).
  5. **Recursive Payload Safety Validator (`backend/app/workers/sandbox.py`)**:
     - `validate_safe_payload` executes before task execution via `SandboxBaseTask.__call__`.
     - Recursively inspects nested dictionaries, lists, and tuples:
       - **Prohibited Raw Media Binary**: Strictly rejects `bytes` and `bytearray`. Media must be referenced via opaque storage identifiers/tokens, never embedded in broker messages.
       - **Prohibited I/O & Database Handles**: Strictly rejects file-like objects (callable `read`) and SQLAlchemy models/active ORM sessions (`_sa_instance_state`, or both `execute` and `commit`).
       - **Cycle & DAG Handling**: Path-scoped visited tracking (`seen | {id(item)}`) safely detects true cyclic structures without infinite recursion, while correctly accepting legitimate shared/DAG (diamond) references without false positives.
       - **Identifier-Boundary Credential Scanning**: Normalizes dictionary keys across word and camelCase boundaries to detect sensitive credential keys (`password`, `api_key`, `access_token`, `client_secret`, `authorization`, `jwt_secret`, `private_key`) case-insensitively at any nesting depth, while safely accepting harmless keys containing credential substrings (`keyboard`, `author`, `monkey`, `keyframe`, `authenticity`).
       - **Zero Secret Leakage**: Never logs or records secret values in validation errors or exception traces.
  6. **Operational Dead-Letter Logging & Retries**:
     - `SandboxBaseTask` configures exponential backoff with jitter (`retry_backoff=True`, `retry_jitter=True`) to prevent broker thundering herds.
     - Tasks that exhaust `max_retries` record an operational dead-letter entry in Redis list `kaivinai:dead_letter_queue` via `record_dead_letter`.
     - **Architectural Realities & Limitations**:
       - *Transient Redis Dead-Letter*: Dead-letter entries in Redis are best-effort in-memory operational logs. If Redis restarts or evicts keys under memory pressure, dead-letter records may be lost. Permanent, durable auditability relies on PostgreSQL system-of-record tables (`governance_audit_log`, and future `extraction_runs` in Stages 14/16).
       - *At-Least-Once Delivery*: Worker redelivery guarantees at-least-once, NOT exactly-once execution. Downstream worker tasks must remain idempotent.
  7. **Strict Stage 12 Boundaries**:
     - All 22 authoritative database tables and Alembic migrations preserved without schema drift.
     - Zero Stage 13+ capability adapters mounted in `backend/app/adapters/` (only `storage/`).
     - Zero Stage 15+ media transcode or extraction workers mounted in `backend/app/workers/` (only `celery_app.py` and `sandbox.py`).
     - FastAPI shell routes remain strictly restricted to `/health/*` and `/v1/auth/*`.
- **Rationale**: Realizes Phase 4 Section 1, Phase 10 Section 18.2, Phase 13 Section 10, and Phase 14 Stage 12 requirements with fail-fast Redis fallback, memory-safe execution, and JSON-only serialization.
- **Alternatives Considered**: Using Python `pickle` (strictly rejected due to arbitrary remote code execution risks); passing raw media binary payloads through Celery broker (strictly rejected due to broker memory exhaustion); persistent dead-letter tables in Redis claimed as durable system of record (rejected per PostgreSQL system-of-record invariant).
- **Affected Subsystem**: `backend/app/workers/celery_app.py`, `backend/app/workers/sandbox.py`, `backend/app/workers/__init__.py`, `backend/app/core/config.py`, `backend/pyproject.toml`, `backend/tests/unit/test_celery_app.py`, `backend/tests/compliance/test_stage_12_boundaries.py`, `backend/tests/integration/test_celery_live.py`.
- **Reversibility**: Low.
- **Checkpoint Commits**:
  - `feat(workers): implement Redis broker and Celery asynchronous worker sandbox (Stage 12)`
- **Status**: COMPLETE / LOCKED

### [IMP-13-01] Phase 9 Capability Adapters & Deterministic Mock Runtimes
- **Date**: 2026-10-09
- **Subsystem**: Model Strategy & AI Capability Adapters (`backend/app/adapters/`)
- **Category**: IMPLEMENTATION-SPECIFIC
- **Decision**: Define pure abstract `@runtime_checkable` Protocol interfaces and deterministic, pure-Python mock adapters for all eight Phase 9 capability dimensions:
  1. **Strict Protocol Contracts & Zero Vendor SDK Leakage (`backend/app/adapters/interfaces.py`)**:
     - `SpeechToTextProvider`: Audio transcription producing timestamped segments, word alignments, confidence, and language detection.
     - `EmbeddingProvider`: Text-to-dense-vector generation producing 1024-dimension L2-normalized float vectors (`||v|| = 1.0`).
     - `RerankerProvider`: Cross-encoder candidate reranking producing bounded relevance scores in `[0.0, 1.0]`.
     - `ExtractionProvider`: Multimodal candidate extraction strictly producing drafts with `status="CANDIDATE"` (never canonical).
     - `GroundedGenerationProvider`: Evidence-bounded answer synthesis with explicit citation bindings; enforces first-class domain abstention (`NO_EVIDENCE`) when evidence bundle is empty.
     - `GroundingValidatorProvider`: Proposition-level entailment validation (`ENTAILED`, `CONTRADICTED`, `UNSUPPORTED`) and fail-closed grounding adjudication.
     - `TranslationProvider`: Cross-lingual translation preserving registered vernacular craft terms.
     - `TransliterationProvider`: Language-neutral transliteration supporting `ISO_15919`, `LEARNER_PHONETIC`, and `CANONICAL_ENTITY`.
     - Standardized execution telemetry: `ExecutionTraceMetadata` and `CostTelemetry`.
     - Zero vendor SDK leakage: Isolates proprietary libraries; adapters contain zero third-party AI SDK imports (`openai`, `anthropic`, `google.genai`, `transformers`, `torch`, `whisper`).
  2. **Deterministic Mock Implementations (`backend/app/adapters/*/mock.py`)**:
     - `MockSpeechToTextAdapter`: Deterministic audio-length-derived segments, words, and glossary preservation.
     - `MockEmbeddingAdapter`: Deterministic pseudo-random vectors seeded by text SHA-256 digest; guaranteed L2 normalization.
     - `MockRerankerAdapter`: Token-overlap, Jaccard, and substring bonus relevance scoring.
     - `MockExtractionAdapter`: Regex/token craft keyword extraction binding keyframe IDs and temporal offsets.
     - `MockGroundedGenerationAdapter`: Generates answers citing claim IDs from `RetrievedEvidenceBundle`; abstains fail-safe if claims are empty.
     - `MockGroundingValidatorAdapter`: Matches propositions to claim assertions; computes `unsupported_claim_rate`; fails closed on unentailed claims.
     - `MockTranslationAdapter`: Verifies registered vernacular terms remain un-translated in output (`preserved_terms_verified=True`).
     - `MockTransliterationAdapter`: Deterministic scheme mapping across ISO 15919, learner phonetic, and canonical entity forms.
  3. **Strict Stage 13 Boundaries**:
     - All 22 authoritative database tables and Alembic migrations preserved without schema drift.
     - Zero Stage 14+ business adapters or endpoints mounted (services remain restricted to `auth_service.py` and `policy_service.py`).
     - Workers remain strictly restricted to Stage 12 sandbox infrastructure (`celery_app.py`, `sandbox.py`).
     - FastAPI shell routes remain strictly restricted to `/health/*` and `/v1/auth/*`.
     - Grounded generation and validation adapters have zero direct database or persistence access.
- **Rationale**: Realizes Phase 4 Section 5, Phase 6 Section 9, Phase 9 Sections 1-9, Phase 10 Section 18.2, and Phase 14 Stage 13 requirements with zero external vendor dependencies, deterministic testability, and fail-safe epistemic boundaries.
- **Alternatives Considered**: Direct imports of vendor client libraries (strictly rejected per zero vendor SDK leakage invariant); non-deterministic mock outputs with random floating-point vectors (rejected to ensure CI test determinism and reproducibility); treating candidate extraction as canonical knowledge (strictly rejected per constitutional epistemic boundaries).
- **Affected Subsystem**: `backend/app/adapters/interfaces.py`, `backend/app/adapters/__init__.py`, `backend/app/adapters/stt/`, `backend/app/adapters/embeddings/`, `backend/app/adapters/reranker/`, `backend/app/adapters/extraction/`, `backend/app/adapters/generation/`, `backend/app/adapters/validation/`, `backend/app/adapters/translation/`, `backend/app/adapters/transliteration/`, `backend/tests/unit/test_capability_adapters.py`, `backend/tests/compliance/test_stage_13_boundaries.py`.
- **Reversibility**: Low.
- **Checkpoint Commits**:
  - `feat(adapters): implement Phase 9 capability protocols and deterministic mock adapters (Stage 13)`
- **Status**: COMPLETE / LOCKED

### [IMP-14-01] Media Ingestion API, Whole-File SHA-256 Verification & Opaque Upload Session Architecture
- **Date**: 2026-10-09
- **Subsystem**: Ingestion Service & Media Pipeline (`backend/app/services/ingestion_service.py`, `backend/app/api/v1/ingest.py`)
- **Category**: IMPLEMENTATION-SPECIFIC
- **Decision**: Implement the authoritative media ingestion service and incremental REST API (`/v1/ingest/*`) enforcing whole-file SHA-256 verification, master-vault immutability, opaque upload session isolation, contextual authorization, consent deed verification, and 3-way idempotency isolation:
  1. **Opaque Server-Managed Upload Session Identifiers (`upl_{payload_b64}.{sig_b64}`)**:
     - Issues HMAC-SHA256 cryptographically bound upload session tokens binding authenticated `user_id`, intended `artisan_id`, `tradition_id`, filename, MIME type, declared size, whole-file SHA-256 checksum, ephemeral staging key, and optional consent deed ID with a 15-minute expiration window.
     - Conceals internal S3 bucket topology, staging paths, and vault keys from public API responses (`MediaUploadInitiateResponse` and `MediaAssetResponse`).
     - Prohibits client-supplied raw storage paths (`staging/...`, `vault/...`) as upload session identifiers, rejecting key substitution attempts fail-closed (`INVALID_UPLOAD_SESSION`).
     - Upload session tickets are cached in Redis with a 900-second TTL. Token verification verifies HMAC signature and expiration first, ensuring fail-closed safety during Redis outages or misses.
     - Enforces principal binding: artisans can only verify sessions initiated by their authenticated principal (`UPLOAD_SESSION_OWNERSHIP_MISMATCH`).
  2. **Whole-File SHA-256 Integrity Verification & Master Vault Immutability**:
     - Full byte-stream whole-file SHA-256 integrity verification across direct binary streams and two-step presigned S3 promotion.
     - `StorageAdapter.promote_staging_to_vault` verifies complete object SHA-256 checksum and executes conditional atomic copy (`If-None-Match: *`).
     - Checksum mismatch immediately purges temporary staging objects and returns `CHECKSUM_MISMATCH` (HTTP 400).
     - Direct client writes or deletions targeting `master-vault/` remain strictly prohibited; master vault objects are created exclusively through staging promotion.
  3. **Natural Content Deduplication & Concurrency Protection**:
     - Natural content deduplication based on `(sha256_checksum, artisan_id)` across initiation, verification, and direct uploads.
     - Race conditions during concurrent duplicate creations are resolved gracefully via `StorageImmutableObjectError` (409/412 in S3) and SQLAlchemy `IntegrityError` (PostgreSQL unique constraint `uq_master_media_sha256_artisan`), returning the existing asset record (`is_duplicate=True`) without state corruption or crashes.
  4. **Contextual Authorization & Consent Enforcement**:
     - `PolicyAction.INGEST_MEDIA` enforces Separation of Duties (SoD): permitted strictly for `ARTISAN` (for their own studio/profile) or `CURATOR`. Learners and admins are forbidden fail-closed.
     - Foreign artisans cannot ingest media for another artisan profile (`ARTISAN_OWNERSHIP_MISMATCH`).
     - Media ingestion requires a valid active unrevoked consent deed on file. If omitted in request, the policy engine queries active deeds and fails closed (`CONSENT_DEED_REQUIRED`) if no active deed exists.
     - Metadata protection: `GET /v1/ingest/assets/{asset_id}` restricts artisan access to their own studio/lineage, and forbids learner/admin access to restricted craft media without an active public consent deed (`ACCESS_DENIED`, HTTP 403).
  5. **Idempotency Isolation & Conflicting Replay Prevention**:
     - Redis idempotency caching (24-hour TTL) across `/init`, `/verify`, and `/direct`.
     - Scoped strictly by `user_id:operation:idempotency_key` with SHA-256 request payload fingerprinting. Reusing an idempotency key with conflicting payload raises HTTP 409 Conflict (`IDEMPOTENCY_CONFLICT`).
     - Cache lookup failures bypass cache cleanly without bypassing authorization or causing duplicate database/storage entries.
  6. **Bounded Streaming Direct Uploads**:
     - Direct multipart uploads read in bounded 1 MB streaming chunks up to 500 MB max, rejecting empty or oversized files without unbounded memory consumption.
  7. **Strict Stage 14 Boundaries**:
     - All 22 authoritative database tables and Alembic migrations preserved without schema drift.
     - Services layer strictly restricted to `auth_service.py`, `policy_service.py`, and `ingestion_service.py` (zero Stage 15+ services).
     - Workers strictly restricted to Stage 12 sandbox infrastructure (`celery_app.py`, `sandbox.py`; zero Stage 15 transcode workers).
     - FastAPI shell routes strictly restricted to `/health/*`, `/v1/auth/*`, and `/v1/ingest/*`.
- **Rationale**: Realizes Phase 4 Section 12, Phase 10 Section 7, Phase 12 Security & Governance, and Phase 14 Stage 14 requirements with verifiable cryptographic safety, immutable archival guarantees, and strict epistemic access controls.
- **Alternatives Considered**: Exposing staging S3 keys to client (rejected due to key substitution risks and violation of opaque reference isolation); trust-on-first-use checksum without promotion re-hash (rejected to prevent post-upload tampering); unbounded streaming reads (rejected to prevent memory exhaustion DoS); omitting active consent deed validation for artisans (rejected per epistemic governance invariants).
- **Affected Subsystem**: `backend/app/services/ingestion_service.py`, `backend/app/api/v1/ingest.py`, `backend/app/services/policy_service.py`, `backend/app/api/v1/router.py`, `backend/tests/unit/test_ingestion_service.py`, `backend/tests/contracts/test_ingest_api.py`, `backend/tests/integration/test_ingest_live.py`, `backend/tests/compliance/test_stage_14_boundaries.py`.
- **Reversibility**: Low.
- **Checkpoint Commits**:
  - `feat(ingest): implement and lock Stage 14 (Media Ingestion API & Whole-File SHA-256 Integrity Verification)`
- **Status**: COMPLETE / LOCKED

### [IMP-15-01] Media Transcoding, Audio Splitting, Keyframe Extraction Workers & Distributed Watchdog Lock Architecture
- **Date**: 2026-10-09
- **Subsystem**: Background Processing / Media Transcoding Workers (`backend/app/workers/transcode_tasks.py`, `backend/app/workers/celery_app.py`, `backend/app/repositories/evidence_repo.py`)
- **Category**: IMPLEMENTATION-SPECIFIC
- **Decision**: Implement the asynchronous Celery media transcoding worker pipeline with multi-checkpoint consent enforcement, distributed watchdog-renewed locking, FFprobe resource limits, deterministic derivative storage, and atomic partial-failure recovery:
  1. **Distributed Watchdog Lock (`DistributedMediaLock`)**:
     - Eliminates fixed-TTL expiration risks for media processing up to two hours by running an asynchronous background watchdog renewal loop (`_renewal_loop`) pulsing every 10 seconds.
     - Executes atomic renewal via Lua script (`RENEW_LOCK_LUA`) requiring an exact worker token match (`if redis.call("get", KEYS[1]) == ARGV[1] then return redis.call("expire", KEYS[1], ARGV[2])`).
     - Preserves atomic token-checked release via Lua script (`RELEASE_LOCK_LUA`) ensuring a worker never deletes or mutates another worker's lock.
     - Fail-closed lock ownership verification (`assert_held()`) queries key state and asserts ownership before video transcode, audio extraction, derivative uploads, Checkpoint 2, keyframe extraction, Checkpoint 3, database commits, and completion manifest publication.
     - Non-blocking subprocess execution via `await asyncio.to_thread(subprocess.run, ...)` guarantees the asyncio event loop remains responsive for heartbeat ticks during compute-heavy FFmpeg tasks.
  2. **Fail-Closed Triple Consent Checkpoint Architecture**:
     - Checkpoint 1 (`start`): Validates active, unrevoked consent deed before downloading vault media or allocating scratch disk resources.
     - Checkpoint 2 (`post_transcode`): Validates consent after FFmpeg execution before uploading webm/mp3/segments/keyframes to object storage.
     - Checkpoint 3 (`pre_persistence`): Validates consent before committing `media_segments` and `keyframes` records to PostgreSQL and writing `transcode_manifest.json`.
     - Revocation at any point halts execution fail-closed (`ConsentRevokedError`), removes derivative files from scratch storage, and prevents database/storage writes.
  3. **Strict FFprobe Resource Boundaries & Payload Validation**:
     - Discovers system `ffmpeg` and `ffprobe` binaries across PATH and standard platform directories (`imageio-ffmpeg`, WinGet, Chocolatey, Linux bins).
     - Enforces rigorous limits: maximum duration (7200s / 2 hours), maximum video dimension (4096px / 4K UHD), maximum stream count (16), and valid format/codec detection. Corrupt, zero-byte, or malicious media payloads are rejected fail-closed (`MediaProbeError`).
  4. **Deterministic Storage Keys & Scratch Directory Hygiene**:
     - Output derivatives use deterministic paths under `derivatives/{artisan_id}/{master_media_id}/` (`video/720p.webm`, `audio/audio.mp3`, `audio/segments/seg_*.mp3`, `keyframes/kf_*.jpg`).
     - Temporary working directories (`kaivinai_transcode_*`) are cleaned up deterministically in a `finally` block on both success and failure, preventing disk exhaustion.
  5. **Atomic Partial-Failure Recovery & Idempotent Resumption**:
     - Checks for `transcode_manifest.json` at task start. Fully completed runs skip processing idempotently.
     - Incomplete runs (interrupted midway) detect missing manifest, clean up orphaned database rows via `EvidenceRepository.delete_keyframes_by_media` and `delete_segments_by_media` in a safe transaction, overwrite derivative keys atomically, write fresh database records, and publish the verified manifest.
  6. **Strict Stage 15 Boundaries**:
     - All 22 authoritative database tables and Alembic migrations preserved without schema modifications.
     - Services layer strictly restricted to Stage 09, 10, and 14 (`auth_service.py`, `policy_service.py`, `ingestion_service.py`).
     - Workers layer strictly restricted to Stage 12 and 15 (`celery_app.py`, `sandbox.py`, `transcode_tasks.py`; zero Stage 16+ candidate extraction workers).
     - Routes strictly restricted to health probes, authentication, and media ingestion endpoints.
- **Rationale**: Fulfills Phase 4 Section 12, Phase 12 Security & Governance, Phase 13 Section 3, and Phase 14 Stage 15 requirements, providing robust, fault-tolerant media transformation and keyframe extraction with bulletproof concurrency protection and artisan consent primacy.
- **Alternatives Considered**: Fixed-TTL Redis locks without watchdog (rejected due to lock expiration on large files); Celery's built-in single-task routing (rejected because workers can fail and leave stale broker states); trusting probe duration from client metadata (rejected to prevent resource exhaustion attacks); writing database records incrementally before manifest publication (rejected to prevent inconsistent partial states in PostgreSQL).
- **Affected Subsystem**: `backend/app/workers/transcode_tasks.py`, `backend/app/workers/celery_app.py`, `backend/app/workers/__init__.py`, `backend/app/repositories/evidence_repo.py`, `backend/tests/unit/test_transcode_tasks.py`, `backend/tests/integration/test_transcode_live.py`, `backend/tests/compliance/test_stage_15_boundaries.py`.
- **Reversibility**: Low.
- **Checkpoint Commits**:
  - `feat(workers): implement and lock Stage 15 (Media Transcoding, Audio Splitting & Keyframe Extraction Workers)`
- **Status**: COMPLETE / LOCKED

### [IMP-16-01] Candidate Knowledge Extraction & Evidence Anchor Binding Architecture
- **Date**: 2026-10-09
- **Subsystem**: Background Processing / Knowledge Extraction Workers (`backend/app/workers/extraction_tasks.py`, `backend/app/workers/celery_app.py`, `backend/app/repositories/evidence_repo.py`, `backend/app/repositories/claim_repo.py`)
- **Category**: IMPLEMENTATION-SPECIFIC
- **Decision**: Implement the asynchronous Celery candidate knowledge extraction and evidence anchor binding pipeline enforcing the fundamental architectural invariant that Candidate Knowledge $\neq$ Canonical Knowledge:
  1. **Strict Candidate $\neq$ Canonical Knowledge Invariant**:
     - All extracted claims are persisted strictly with `status = ClaimStatus.CANDIDATE`.
     - Initial claim versions are persisted with `is_current_approved_version = False` and `is_latest_version = True`. Under no circumstance does extraction assign `status = ARTISAN_APPROVED` or mark versions as approved.
     - Extraction is sandboxed; epistemic review and promotion to canonical status is reserved strictly for Stage 17 artisan review workflows.
  2. **Evidence Anchor Grounding & Composite FK Validation**:
     - Every candidate knowledge claim must bind to verifiable primary evidence through `claim_evidence_anchors`.
     - Anchor records enforce composite foreign key integrity: `master_media_id` is mandatory and must match the master media asset.
     - Anchors link to specific decomposed derivatives (`keyframe_id`, `transcript_id`, and/or `media_segment_id`) sharing the exact same `master_media_id`, with confidence scores recorded.
  3. **Multi-Checkpoint Consent Primacy**:
     - Enforces three fail-closed consent checkpoints: Checkpoint 1 (`start`), Checkpoint 2 (`post_stt`), and Checkpoint 3 (`pre_persistence`).
     - Checks verify active consent deeds for the artisan with `allows_ai_processing = True`. Any missing or revoked consent aborts execution immediately (`ConsentRevokedError`), preventing extraction or database mutations.
  4. **Distributed Concurrency Control & Idempotency**:
     - Utilizes `DistributedMediaLock` with watchdog auto-renewal (`kaivinai:lock:extraction:{media_asset_id}`) to prevent duplicate concurrent runs.
     - Idempotent execution: checks for `derivatives/{artisan_id}/{media_asset_id}/extraction_manifest.json` in object storage. If a completed manifest exists, extraction exits early without re-processing.
     - Incomplete runs clean up candidate claims and anchors atomically in a database transaction before re-extracting.
  5. **Forensic Audit Logging**:
     - Records a structured audit event in `governance_audit_log` (`action = "CANDIDATE_KNOWLEDGE_EXTRACTION"`) containing media asset ID, artisan ID, candidate count, and anchor count.
  6. **Strict Stage 16 Boundaries**:
     - Preserves the authoritative 22-table PostgreSQL schema with zero migrations or alterations.
     - Worker files strictly restricted to Stages 12, 15, and 16 (`celery_app.py`, `sandbox.py`, `transcode_tasks.py`, `extraction_tasks.py`).
     - Services and routes restricted to existing Stages 08, 09, 10, and 14 (zero Stage 17+ review services or claim promotion endpoints).
- **Rationale**: Realizes Phase 4 Section 12, Phase 2 Knowledge Architecture, Phase 12 Security & Governance, and Phase 14 Stage 16 requirements, ensuring that primary multimedia recordings are distilled into evidence-anchored candidate knowledge drafts without compromising artisan authority or polluting canonical knowledge stores.
- **Alternatives Considered**: Direct promotion to canonical knowledge on high model confidence (rejected: violates artisan primacy and epistemic review requirements); unanchored claims without media bindings (rejected: violates core evidence-grounding architecture); writing drafts directly into review tables (rejected: maintains unified `knowledge_claims` schema with `status` discriminator per Phase 3).
- **Affected Subsystem**: `backend/app/workers/extraction_tasks.py`, `backend/app/workers/celery_app.py`, `backend/app/workers/__init__.py`, `backend/app/repositories/evidence_repo.py`, `backend/app/repositories/claim_repo.py`, `backend/tests/unit/test_extraction_tasks.py`, `backend/tests/integration/test_extraction_live.py`, `backend/tests/compliance/test_stage_16_boundaries.py`.
- **Reversibility**: Low.
- **Checkpoint Commits**:
  - `03ef44d` (`feat(extraction): implement and lock Stage 16 candidate knowledge extraction`)
- **Status**: COMPLETE / LOCKED

### [IMP-17-01] Epistemic Review Workflows, Canonical Claim Promotion & Version Lifecycle Management
- **Date**: 2026-10-09
- **Subsystem**: Domain & Application Services / Epistemic Review & Canonical Knowledge Promotion (`backend/app/services/review_service.py`, `backend/app/repositories/claim_repo.py`, `backend/app/api/v1/review.py`, `backend/app/domain/governance.py`)
- **Category**: IMPLEMENTATION-SPECIFIC
- **Decision**: Implement the Epistemic Review Workflows, Canonical Claim Promotion, and Version Lifecycle management subsystem enforcing artisan epistemic sovereignty, contextual authorization, fail-closed consent deeds, evidence anchor integrity, and comprehensive auditability:
  1. **Artisan Epistemic Primacy & Curator Triage Separation**:
     - Candidate Knowledge $\neq$ Canonical Knowledge: A candidate claim strictly requires explicit artisan review (`APPROVE` or `CORRECT`) to transition from `CANDIDATE` or `CURATOR_VERIFIED` to `ARTISAN_APPROVED` (`is_canonical = True`).
     - Curator Authority & Separation of Concerns: Curators can triage candidate claims via `VERIFY` (transitioning status to `CURATOR_VERIFIED`), comment, or flag for attention (`FLAG_FOR_ATTENTION`), but are strictly prohibited from canonical promotion (`APPROVE`), raising `CURATOR_CANNOT_APPROVE_CLAIM` (HTTP 403). Curators cannot unilaterally approve artisanal knowledge claims without artisan sovereign authorization.
     - Scope Validation: Artisans can only review claims that belong to their own artisan identity/profile (`artisan_id`), verified against active security context via `PolicyService`.
  2. **Fail-Closed Consent Deed Verification**:
     - Review actions validating or promoting knowledge require active, unrevoked consent deeds (`allows_ai_processing = True`) for the underlying master media asset associated with the claim.
     - Revoked or missing consent raises `CONSENT_REVOKED` / `CONSENT_VIOLATION` (HTTP 403), immediately halting review persistence.
  3. **Immutable Claim Versioning & Lineage Integrity**:
     - Partial Unique Constraints: Strictly adheres to PostgreSQL partial unique indexes on `claim_versions`: `uq_claim_lineage_latest_version` (`is_latest_version = TRUE`) and `uq_claim_lineage_current_approved` (`is_current_approved_version = TRUE`).
     - Safe In-Transaction State Transitions:
       - On `APPROVE`: The claim's status transitions to `ARTISAN_APPROVED`. Any existing approved version for the lineage is demoted (`is_current_approved_version = False`), and the designated version is promoted (`is_current_approved_version = True`).
       - On `CORRECT`: Generates an incremented, immutable `ClaimVersion` (version $N+1$). Previous versions have `is_latest_version` demoted to `False` and any prior approved version demoted, while the newly created corrected version becomes `is_latest_version = True` and `is_current_approved_version = True`. The root claim assertions (`assertion_original`, `assertion_normalized_en`) are updated synchronously.
       - On `REJECT`: Transitions claim status to `REJECTED`. If an approved version existed, it is demoted (`is_current_approved_version = False`). Negative samples are preserved non-destructively for evaluation benchmarking and governance auditability.
       - On `FLAG_FOR_ATTENTION`: Transitions claim status to `NEEDS_ATTENTION` while retaining version state and recording curator feedback notes.
  4. **Forensic Audit Logging & Review Events**:
     - Every review action records an immutable row in `review_events` referencing `claim_id`, `reviewer_id`, `action`, `notes`, and timestamp.
     - Simultaneously logs a high-integrity forensic audit record in `governance_audit_log` (`action = "KNOWLEDGE_CLAIM_REVIEW"`).
  5. **Idempotency & Replay Protection**:
     - Review endpoints support optional `Idempotency-Key` headers backed by 24-hour Redis caching with SHA-256 request fingerprinting. Identical replays return cached responses; conflicting payload variations raise HTTP 409 (`IDEMPOTENCY_CONFLICT`).
  6. **Strict Stage 17 Boundaries**:
     - Retains the locked 22-table database schema with zero new migrations.
     - Services restricted to `auth_service.py`, `policy_service.py`, `ingestion_service.py`, and `review_service.py` (zero Stage 18+ evaluation, retrieval, or QA services).
     - API routes restricted to `/health/*`, `/v1/auth/*`, `/v1/ingest/*`, and `/v1/review/*`.
- **Rationale**: Realizes Phase 1 Section 1, Phase 2 Knowledge Architecture, Phase 10 API Contracts, Phase 12 Security & Governance, and Phase 14 Stage 17 requirements, guaranteeing that AI-extracted draft knowledge cannot contaminate canonical knowledge stores without sovereign artisan validation, while providing structured curation assistance and immutable provenance tracking.
- **Alternatives Considered**: Allowing curators to approve claims directly (strictly rejected: violates core artisan epistemic primacy and cultural heritage preservation principles); mutable in-place overwriting of claim versions (rejected: destroys historical auditability and epistemic lineage); deleting rejected candidate claims (rejected: destroys negative evaluation samples and audit records).
- **Affected Subsystem**: `backend/app/domain/governance.py`, `backend/app/repositories/claim_repo.py`, `backend/app/repositories/consent_repo.py`, `backend/app/services/review_service.py`, `backend/app/api/v1/review.py`, `backend/app/api/v1/router.py`, `backend/tests/unit/test_review_service.py`, `backend/tests/contracts/test_review_api.py`, `backend/tests/integration/test_review_live.py`, `backend/tests/compliance/test_stage_17_boundaries.py`.
- **Reversibility**: Low.
- **Checkpoint Commits**:
  - `feat(review): implement and lock Stage 17 epistemic review workflows`
- **Status**: COMPLETE / LOCKED

### [IMP-18-01] Minimal Evaluation Foundation & Scientific Adjudication Architecture
- **Date**: 2026-10-09
- **Subsystem**: Evaluation Framework & Offline Benchmarks (`evaluation/config/`, `evaluation/benchmarks/`, `evaluation/runners/`, `evaluation/reports/`, `evaluation/compare.py`, `backend/app/workers/eval_tasks.py`)
- **Category**: IMPLEMENTATION-SPECIFIC
- **Decision**: Implement the Minimal Evaluation Foundation establishing the empirical adjudication mechanism required prior to locking retrieval and model architectures:
  1. **Reproducible Experiment Configuration**:
     - Declarative Pydantic schemas in `evaluation/config/schemas.py` defining `RetrievalCandidateConfig` (lexical/vector weights, top-K, similarity thresholds), `ModelParametersConfig` (temperature, max_output_length, seed), `EvaluationThresholds` (minimum Precision@K, Recall@K, MRR, Faithfulness, maximum unsupported claim rate), `DatasetSplitConfig` (train/dev/test splits with anti-leakage grouping keys), and composite `ExperimentConfig`.
     - Baseline configuration fixture committed to `evaluation/config/baseline_config.json`.
  2. **Benchmark Dataset Loading, Anti-Leakage Governance & Offline Consent Boundary**:
     - Schemas in `evaluation/benchmarks/schemas.py` modeling `GoldEvidenceReference`, `GoldProposition`, `BenchmarkSample`, and `BenchmarkDataset` with strict validation of temporal boundaries, confidence scores, proposition-anchor integrity, and claim disjointness.
     - JSONL loading utility in `evaluation/benchmarks/loader.py` enforcing Phase 8 anti-leakage grouped splitting (`validate_anti_leakage_split` guarantees disjoint artisan profiles and recording sessions across splits) and fail-closed consent deed verification (`verify_dataset_consent_compliance` verifies active `ConsentDeed` records with `allows_evaluation_use = True` for both artisan and media assets).
     - **Offline Consent Limitation**: Static benchmark JSONL fixtures evaluated offline cannot verify database `ConsentDeed` records directly; the fixture explicitly declares `provenance_and_consent` metadata in line 1 and the loader requires explicit invocation of `verify_dataset_consent_compliance` with authoritative `ConsentDeed` records prior to benchmark execution. Missing, revoked, or non-consenting deeds fail closed.
     - Golden benchmark dataset fixture `evaluation/benchmarks/fixtures/thanjavur_craft_benchmark_v1.jsonl` covering diverse craft domains (doll balancing physics, bronze casting temperatures, electroplating out-of-domain abstention probes, teak wood grain carving).
  3. **Deterministic Metric Execution**:
     - Pure, zero-side-effect metric functions in `evaluation/runners/metrics.py`: Precision@K, Recall@K, Mean Reciprocal Rank (MRR), Hit Rate@K, Average Precision (AP/MAP), Faithfulness Ratio, Unsupported Claim Rate, Citation Precision, Citation Recall, and Multi-Artisan Variation Preservation.
     - Runner in `evaluation/runners/evaluator.py` executing deterministic evaluations across queries and validating metrics against configured thresholds.
  4. **Report Persistence & Production Isolation**:
     - Isolated storage in `evaluation/reports/storage.py` writing dual artifacts (JSON machine-readable report + human-readable Markdown summary).
     - Strict isolation invariant: Evaluation run outputs, synthetic metrics, and LLM-as-judge annotations are written exclusively to `evaluation/reports/` and NEVER touch or contaminate PostgreSQL production tables (`knowledge_claims`, `claim_versions`, `evidence_anchors`) or become gold labels.
  5. **Automated Promotion Gating, Tier 1 Precedence & Safety Floors**:
     - Comparison engine in `evaluation/compare.py` enforcing Phase 8 priority hierarchy where Tier 1 Evidence Correctness (`citation_precision`, `citation_recall`, `faithfulness_ratio`, `unsupported_claim_rate`) takes absolute precedence over retrieval quality and downstream metrics.
     - Rejects zero-sample, non-finite (`NaN`/`Inf`), or unvalidated candidate reports, and enforces non-bypassable absolute safety floors and caps in `EvaluationThresholds`.
  6. **Offline Celery Sandbox Integration**:
     - Celery task `run_benchmarks` in `backend/app/workers/eval_tasks.py` running on `eval_offline` queue under `SandboxBaseTask` with safe payload auditing and isolated exception handling.
  7. **Preserved Stage Boundaries & Database Schema**:
     - Preserves the locked 22-table database schema with zero new migrations.
     - Preserves the boundaries of Stages 01-17; no premature Stage 19-29 implementations.
- **Rationale**: Realizes Phase 8 Evaluation Framework & Benchmark Datasets and Phase 14 Stage 18 requirements, guaranteeing empirical adjudication of all future retrieval, model, and ranking components.
- **Alternatives Considered**: Immediate integration with hosted MLflow tracking server (deferred to Stage 24: file-based JSON/Markdown reports provide minimal, self-contained reproducibility without external server dependencies); storing evaluation results in production PostgreSQL database (strictly rejected: risks data contamination and violates schema boundaries).
- **Affected Subsystem**: `evaluation/config/`, `evaluation/benchmarks/`, `evaluation/runners/`, `evaluation/reports/`, `evaluation/compare.py`, `backend/app/workers/eval_tasks.py`, `backend/app/workers/__init__.py`, `backend/tests/compliance/test_stage_18_boundaries.py`, `backend/tests/unit/test_evaluation_*.py`, `backend/tests/unit/test_eval_tasks.py`.
- **Reversibility**: Low.
- **Checkpoint Commits**:
  - `feat(evaluation): implement and lock Stage 18 minimal evaluation foundation`
- **Status**: COMPLETE / LOCKED

## [IMP-19-01] Stage 19: Vector Embedding & Retrieval Index Synchronization

- **Stage**: 19
- **Subsystem**: Vector embedding domain, repository, eligibility service, and Celery index synchronization workers.
- **Decision**:
  1. **Promoted-claim indexing only**: Index claims only when they are `ARTISAN_APPROVED`, represent the current approved version, and have valid evidence anchors. Candidate, rejected, superseded, and otherwise ineligible claims must not remain retrievable through the vector index.
  2. **Consent is hierarchical and fail-closed**: Check consent for every unique master media asset referenced by the claim's evidence anchors. Explicitly revoked media-specific consent overrides general artisan consent. Missing or revoked required consent prevents indexing and triggers stale-index cleanup.
  3. **Embedding protocol reuse**: Use the Stage 13 `EmbeddingProvider` capability adapter. Validate embedding dimensions and finite values before persistence. Support the dimensions declared by the existing embedding domain and schema.
  4. **Idempotent synchronization and cleanup**: Use retry-safe synchronization and purge tasks on the existing `ai_extraction` Celery queue. Keep task payloads JSON-safe and use the established worker sandbox and retry behavior.
  5. **Schema preservation**: Preserve the existing 22-table database schema. Do not add migrations or implement Stage 20 hybrid retrieval, Stage 21 evidence bundles, or Stage 22 grounded generation.
  6. **Review workflow integration boundary**: The review service exposes an optional embedding synchronization hook. The live review API does not yet automatically dispatch embedding tasks; this is a documented integration limitation, not a claim of end-to-end automatic synchronization.
- **Rationale**: Establishes a consent-aware vector index of currently approved knowledge while preserving artisan authority, evidence provenance, retry safety, and the planned dependency boundaries.
- **Alternatives Considered**: Indexing unreviewed candidate claims; treating general artisan consent as overriding media-specific revocation; introducing a separate vector database; adding automatic API dispatch before the planned integration stage.
- **Affected Subsystem**: `backend/app/domain/embeddings.py`, `backend/app/repositories/embedding_repo.py`, `backend/app/services/embedding_service.py`, `backend/app/workers/embedding_tasks.py`, Stage 19 tests, and the existing review service.
- **Reversibility**: Moderate; indexing policy and synchronization implementation can evolve without changing the locked database schema.
- **Checkpoint Commits**:
  - `feat(embeddings): lock Stage 19 vector embedding & index synchronization`
- **Status**: COMPLETE / LOCKED

## [IMP-20-01] Stage 20: Hybrid Retrieval Engine & Promoted Fusion Strategy

- **Stage**: 20
- **Subsystem**: Hybrid retrieval engine, lexical FTS repository, fusion strategies, early eligibility gate, and reranker provider hook.
- **Decision**:
  1. **Dual candidate discovery**: Implement PostgreSQL full-text search (`ts_rank_cd` over `assertion_normalized_en` and `assertion_original` filtered by `ARTISAN_APPROVED`) and dense vector similarity search (pgvector `<=>` cosine distance via `EmbeddingRepository`) as parallel candidate generation channels.
  2. **Canonical candidate fusion strategies**: Support four fusion modes:
     - `HYBRID_RRF`: Reciprocal Rank Fusion ($k=60$) combining normalized reciprocal rank scores from lexical and dense candidate pools.
     - `HYBRID_LINEAR`: Convex combination $(\alpha \cdot \text{lexical} + (1 - \alpha) \cdot \text{dense})$ with $\alpha = 0.5$ default.
     - `DENSE_ONLY`: Vector similarity scoring only.
     - `LEXICAL_ONLY`: PostgreSQL full-text rank scoring only.
  3. **Early Retrieval Eligibility Gate**: Enforce fail-closed eligibility via `PolicyService.evaluate_retrieval_eligibility`:
     - Claim must be `ClaimStatus.ARTISAN_APPROVED`.
     - `is_current_approved_version == True`.
     - Active unrevoked consent deed (`not is_revoked` and `revoked_at IS NULL`).
     - Caller scopes must satisfy consent `access_scope` (defaulting to `PUBLIC` if unspecified).
     - Valid evidence anchor in `claim_evidence_anchors`.
     Any candidate failing any criterion is pruned prior to reranking and ranking.
  4. **Deterministic tie-breaking and candidate bounding**: Tie-break identically scored candidates deterministically by `(fused_score DESC, claim_id ASC)`, bounding returned candidates strictly to `query.top_k` (bounded $1 \le k \le 100$).
  5. **Cross-encoder reranker integration hook**: Expose optional `RerankerProvider` protocol hook for neural reranking over fused candidates prior to final bounding.
  6. **Stage boundary preservation**: Strictly preserve the 22-table database schema with zero new migrations. Prohibit Stage 21 `RetrievedEvidenceBundle` assembly, Stage 22 grounded generation, or public QA routes (`/v1/qa/*`).
- **Rationale**: Establishes a robust, culturally respectful, consent-enforced hybrid retrieval pipeline that guarantees unapproved, superseded, or consent-revoked claims are never surfaced to downstream generation or presentation systems.
- **Alternatives Considered**: Post-retrieval filtering (rejected due to risk of information leakage and rank distortion); pure vector retrieval without lexical backing (rejected due to poor exact-match performance on vernacular Tamil terms and craft terminology); adding separate Elasticsearch/OpenSearch infrastructure (rejected to maintain architectural simplicity and transactional consistency within PostgreSQL).
- **Affected Subsystem**: `backend/app/domain/retrieval.py`, `backend/app/repositories/claim_repo.py`, `backend/app/services/retrieval_service.py`, `backend/app/api/deps.py`, Stage 20 unit and compliance tests.
- **Reversibility**: Moderate; fusion weights, RRF constants, and rerankers can be tuned without schema modifications.
- **Checkpoint Commits**:
  - `feat(retrieval): implement and lock Stage 20 hybrid retrieval engine`
- **Status**: COMPLETE / LOCKED

## [IMP-21-01] Stage 21: RetrievedEvidenceBundle Assembly & Candidate-Bounding Firewall

- **Stage**: 21
- **Subsystem**: Evidence bundle domain entities, candidate-bounding firewall, late evidence validation, and EvidenceService assembly.
- **Decision**:
  1. **Strict Candidate-Bounding Firewall**: Enforce bounded candidates ($1 \le \text{max\_candidates} \le 20$, default 5), bounded anchors per claim ($1 \le \text{max\_anchors\_per\_claim} \le 20$, default 5), bounded total anchors ($1 \le \text{max\_total\_anchors} \le 100$, default 25), and bounded relational edges ($0 \le \text{max\_relationships} \le 50$, default 20) before constructing bundles consumed by downstream stages. Deduplicate duplicate retrieval candidates deterministically by `claim_id`.
  2. **Late Evidence Validation & Physical Hydration**: Fully verify physical master media assets in `EvidenceRepository` before admitting anchors. Hydrate temporal millisecond intervals (`start_ms`, `end_ms`), spatial normalized keyframe bounding boxes (`box_x`, `box_y`, `box_w`, `box_h`), and transcript excerpts (`text_vernacular`). Reject anchors whose master media asset is missing when `require_physical_media=True`. Prune candidates whose anchors fail validation.
  3. **Authoritative Consent Hierarchy & AI Processing Gating**: Enforce that media-specific consent deeds override artisan-level deeds. Explicitly revoked media-specific consent fails closed and cannot be overridden by active artisan consent. Multi-anchor claims with any revoked supporting media asset are pruned. Explicitly enforce late evidence usage rights check: `allows_ai_processing=True` and `is_ai_processing_permitted()` across all supporting media before admitting claims into the bundle.
  4. **Zero Storage Key / Credential Leakage & Canonical Opaque Token Semantics**: Generate cryptographically bound, tamper-proof, opaque delivery tokens using `generate_evidence_token(master_media_id, claim_id, media_segment_id, keyframe_id)` yielding `ev_{payload_b64}.{sig_b64}` conforming to Stage 11 [IMP-11-01]. Internal database `anchor.id`, storage keys (`s3://...`), filesystem paths, and credentials are never exposed downstream. Possession of the token confers zero ambient media access; media streams resolve strictly through contextual authorization.
  5. **Pure Domain Decoupling & Serialization**: Domain entities (`BundledClaim`, `BundledEvidenceAnchor`, `BundledRelationship`, `BundledUsageRights`, `BundleProvenance`, `CandidateBoundingConfig`) are immutable Pydantic models with zero SQLAlchemy imports. The returned `RetrievedEvidenceBundle` conforms strictly to the frozen adapter interface in `app.adapters.interfaces`.
  6. **Bounded Relational Traversal Between Admitted Claims**: Traverse `claim_relationships` strictly between admitted, eligible claims up to `max_relationships` to preserve craft tradition diversity and variation context without introducing excluded claims or unbounded graph expansion.
  7. **Strict Stage Boundaries**: Preserve the 22-table database schema with zero migrations or schema changes. Zero Stage 22 grounded answer generation, modality entailment validation, or public QA endpoints (`/v1/qa/*`).
- **Rationale**: Implements the Phase 5 Section 2.2 Late Evidence Validation and Candidate Bounding Firewall architecture. Prevents retrieval relevance from acting as an authorization bypass, guarantees complete evidence grounding, and shields downstream generation stages from unvetted or unbounded inputs.
- **Alternatives Considered**: Direct pass-through of unbounded retrieval results to LLM generation (rejected due to context bloat, hallucination vulnerability, and cost); soft/post-generation evidence validation (rejected because ungrounded or consent-revoked data would already have leaked into model context); leaking raw S3 URLs in evidence bundles (rejected per security and storage isolation invariants).
- **Affected Subsystem**: `backend/app/domain/evidence_bundle.py`, `backend/app/domain/__init__.py`, `backend/app/services/evidence_service.py`, `backend/app/services/__init__.py`, `backend/app/api/deps.py`, Stage 21 unit and compliance tests.
- **Reversibility**: Moderate; bounding limits and hydration rules can be tuned via `CandidateBoundingConfig` without database schema changes.
- **Checkpoint Commits**:
  - `feat(evidence): implement and lock Stage 21 RetrievedEvidenceBundle assembly and candidate-bounding firewall`
- **Verification Results**:
  - Stage 21 Focused Tests (33/33 passed): Domain entities, candidate bounding, late evidence verification, fail-closed consent hierarchy, cryptographic HMAC tokens, and boundary compliance.
  - Compliance Test Suite: 138/138 passed across Stages 08–21 boundaries, 22-table schema invariant, service whitelists, and worker restrictions.
  - Contract Test Suite: 22/22 passed across ingestion and review contracts.
  - Unit Test Suite: 316/316 passed.
  - Full Test Suite: 476 passed, 48 skipped (the 48 skipped integration tests strictly require live PostgreSQL, Redis, or MinIO services).
  - Code Quality: Ruff linter clean, Ruff format clean (163 files), Mypy static typing clean (0 errors across 161 source files), frontend type-check clean (`tsc --noEmit`), `git diff --check` clean.
- **Status**: COMPLETE / LOCKED

## [IMP-22-01] Stage 22: Grounded Generation Firewall & Modality Entailment Validator

- **Stage**: 22
- **Subsystem**: Grounded QA Service, Modality Entailment Validator, Answer Citation / Proposition domain models, Grounding Validation Report, and first-class domain abstention.
- **Decision**:
  1. **Strict Evidence Isolation**: `GroundedQAService` receives **only** the pre-authorized, candidate-bounded `RetrievedEvidenceBundle` contract from Stage 21. It maintains zero direct database connections, SQL queries, repository handles, or storage vault access. Architectural compliance tests enforce this boundary.
  2. **Provider-Agnostic Capability Integration**: Generator and validator abstractions interact via `GroundedGenerationProvider` and `GroundingValidatorProvider` (protocols in `app.adapters.interfaces`). The generation step drafts propositions with citation indices, and the validator evaluates proposition-level entailment independently.
  3. **Multi-Proposition Partitioning & Partial Grounding**: Answers are partitioned into atomic propositions. When a subset of propositions is entailed while others are ungrounded or contradicted, and `allow_partial_grounding=True`, unevidenced assertions are transparently partitioned out, emitting only entailed propositions accompanied by an explicit partial abstention notice explaining which inquiry aspects lack verified evidence.
  4. **Modality Entailment Adjudication**: Enforce `ModalityEntailmentValidator` to verify physical modality compatibility:
     - Visual actions and physical gestures require visual anchor corroboration (video/keyframes); purely audio/text anchors fail validation.
     - Spiritual intent, unspoken craft philosophy, and internal reasoning require direct verbal testimony / transcript spans from master artisans; silent visual footage fails validation.
     - Comprehensive multi-hour / multi-day procedures require temporal anchor spans covering the duration; brief temporal clips fail validation as complete representations.
  5. **First-Class Domain Abstention**: When evidence is empty, insufficient, conflicting, or fails grounding/modality validation beyond retries, the service fails closed with an `AbstentionPayload` categorized by `AbstentionCategory`:
     - `NO_EVIDENCE`: Zero candidate claims/anchors in bundle.
     - `INSUFFICIENT_EVIDENCE`: Candidate evidence lacks required detail or confidence.
     - `CONFLICTING_EVIDENCE`: Contradictory evidence anchors prevent a definitive assertion.
     - `PROCESSING_INELIGIBLE`: Supporting assets forbid AI processing under consent/usage rights.
     - `GENERATION_VALIDATION_FAILURE`: Model output fails validation after maximum retries.
  6. **Strict Non-Leakage Invariant**: `AnswerCitation` instances accept and emit exclusively opaque delivery tokens (`ev_` or `ev-`). Any raw storage keys (`s3://...`), filesystem paths, or backslashes are strictly rejected at the domain boundary with `CitationIntegrityError`.
  7. **Bounded Retry Mechanism**: Iterative regeneration on validation failure is strictly bounded by `GroundedGenerationConfig.max_regeneration_attempts` (default 2, upper bounded to 5), preventing infinite loops.
  8. **Preservation of Core Boundaries**: Preserve the 22-table database schema with zero new migrations. Public QA routes (`/v1/qa/*`) remain unmounted on the main FastAPI application until external API finalization.
- **Rationale**: Implements the Phase 6 Grounded Generation Firewall architecture to guarantee that unverified, fabricated, or modality-mismatched model assertions never reach learners.
- **Alternatives Considered**: Direct pass-through of LLM text with post-hoc regex citations (rejected due to hallucination risks and inability to evaluate modality entailment); database joins within the QA service (rejected to preserve strict firewall isolation); binary all-or-nothing rejection without proposition partitioning (rejected to allow helpful partial answers while transparently signaling missing evidence).
- **Affected Subsystem**: `backend/app/domain/grounded_generation.py`, `backend/app/domain/__init__.py`, `backend/app/services/grounded_qa_service.py`, `backend/app/services/__init__.py`, `backend/app/api/deps.py`, Stage 22 unit and compliance tests.
- **Reversibility**: Moderate; thresholds, retry bounds, and regex heuristics can be configured via `GroundedGenerationConfig`.
- **Checkpoint Commits**:
  - `feat(qa): implement and lock Stage 22 grounded generation firewall and modality entailment validator`
- **Verification Results**:
  - Stage 22 Focused Tests (37/37 passed): Domain entities, proposition-level citation verification, modality entailment adjudication, bounded retry loops, consent preflight isolation, partial-grounding citation re-indexing, contradiction guards, fail-closed exception handling, and boundary compliance.
  - Compliance Test Suite: 146/146 passed across Stages 08–22 boundaries, 22-table schema invariant, service whitelists, zero DB/storage imports in QA service, and worker restrictions.
  - Contract Test Suite: 22/22 passed across ingestion and review contracts.
  - Full Test Suite: 513 passed, 48 skipped (the 48 skipped integration tests strictly require live PostgreSQL, Redis, or MinIO services).
  - Code Quality: Ruff linter clean, Ruff format clean (168 files), Mypy static typing clean (0 errors across 166 source files), frontend type-check clean (`tsc --noEmit`), `git diff --check` clean.
- **Limitations**: Uses deterministic mock capability adapters (`MockGroundedGenerationAdapter`, `MockGroundingValidatorAdapter`) in local/CI environments; real production LLM/NLI provider integration is externalized behind provider protocols.
- **Status**: COMPLETE / LOCKED

## [IMP-23-01] Stage 23: Multilingual Engine & Vernacular Glossary Primary Store

- **Stage**: 23
- **Subsystem**: Multilingual Service, Vernacular Glossary Primary Store, Propositional Fidelity Validator, Transliteration & Translation Capability Integration, and Pure Domain Models.
- **Decision**:
  1. **Vernacular Primacy & Authority of Glossary Primary Store**:
     - `VernacularGlossaryPrimaryStore` serves as the authoritative persistent store for Tamil craft terminology (`backend/app/services/terms_service.py`), initialized with baseline candidate Sikalnayakanpet Kalamkari terms (`கலம்`, `காசிம்`, `கரிசல்`, `கடுக்காய்`, `பொங்கல் பனை`, `கருப்பு மை`, `சூரை`, `வெள்ளை துணி`, `படாம் செய்தல்`). Baseline seeds are cataloged as `PROVISIONAL` (`TermApprovalAuthority.PROVISIONAL_SUGGESTION`) pending formal master artisan workshop review and sign-off.
     - Machine-generated suggestions cannot enter as `APPROVED` canonical terms; they are strictly quarantined as `PROVISIONAL` (`TermApprovalAuthority.PROVISIONAL_SUGGESTION`).
     - Unapproved suggestions cannot overwrite or downgrade approved canonical terms.
     - Preserves regional/artisan divergences (`RegionalVariation`) without collapsing them into synthetic consensus.
     - Optimistic concurrency control via `version` checking; concurrent conflict raises `TermConcurrencyError`.
     - Immutable change history recorded in `TermHistoryEntry` on every creation, update, and deprecation.
  2. **Strict Separation of Translation and Transliteration**:
     - Transliteration maps writing script representation (ISO 15919 or learner-friendly phonetic) without semantic alteration via `TransliterationProvider`.
     - Translation produces derived cross-lingual representations via `TranslationProvider`. Transliteration is NEVER treated as semantic translation.
  3. **Non-Destructive Translation & Terminology Preservation Invariant**:
     - Translation is derived; source text and transcripts remain canonical evidence.
     - Registered craft terms present in source text MUST be preserved in the translated output.
     - If a translation provider translates away or corrupts registered craft terms, `TerminologyPreservationError` is raised fail-closed.
  4. **Propositional Translation Fidelity Adjudication**:
     - `PropositionalFidelityValidator` evaluates cross-lingual propositional equivalence, identifying and classifying defects:
       - `MODALITY_SHIFT`: Optionality ("may") converted to mandatory requirement ("must").
       - `NEGATION_REVERSAL`: Prohibitive or negated assertions converted to affirmative.
       - `QUANTITY_DRIFT`: Approximate estimations converted to exact quantities.
       - `CONDITION_ELIMINATION`: Environmental or seasonal conditions (e.g. monsoon) dropped.
       - `TERMINOLOGY_CORRUPTION`: Registered vernacular craft terms translated into generic English.
  5. **Tanglish & Code-Mixed Query Processing**:
     - Identifies language and script via `LanguageIdentityTag` (Tamil, English, Code-Mixed, Transliterated).
     - Preserves `raw_query` verbatim while mapping candidate tokens to approved vernacular terms.
     - Candidate retrieval aliases act as search hypotheses and do NOT establish entity identity.
  6. **Dual-Script Presentation Formatting**:
     - Supports `DisplayPolicy` rendering (`DUAL_SCRIPT`, `NATIVE_ONLY`, `TRANSLITERATED_ONLY`).
  7. **Cultural Usage Restrictions & Authorization Gating**:
     - Culturally restricted terms (`cultural_restrictions`) reject unauthorized access fail-closed (`TermCulturalRestrictionError`), restricted to artisan and curator roles.
  8. **Strict Stage Boundaries**:
     - Preserves the 22-table database schema with zero new migrations.
     - File-backed structured persistence guarantees zero schema drift.
     - Public terms routes (`/v1/terms/*`) remain unmounted on the application shell until Stage 25 API finalization.
- **Rationale**: Implements the Phase 7 Multilingual Engine and vernacular terminology preservation architecture to protect indigenous Tamil craft knowledge from translation distortion and AI hallucination.
- **Alternatives Considered**: Direct pass-through of machine translation (rejected due to frequent hallucination and erasure of vernacular craft terms); database table migration for glossary terms (rejected to preserve the frozen 22-table schema invariant; file-backed store fulfills all Phase 7 requirements without schema disruption).
- **Affected Subsystem**: `backend/app/domain/multilingual.py`, `backend/app/domain/__init__.py`, `backend/app/services/terms_service.py`, `backend/app/services/__init__.py`, `backend/app/api/deps.py`, Stage 23 unit and compliance tests.
- **Reversibility**: High; glossary terms and validation rules operate over pure domain entities and persistent JSON vaults without schema coupling.
- **Limitations**:
  - Persistence limitation: The store detects stale versions (`_reload_if_modified_sync`) and protects against temporary-file collisions via unique temporary UUID filenames and atomic replacement with `os.fsync`, but its optimistic check is not an OS-level cross-process transaction lock. Two independent processes could theoretically race between version validation and atomic replacement. Complete cross-process write serialization or guaranteed power-loss durability beyond what atomic file replacement establishes is not claimed.
  - Deterministic capability adapters: Uses deterministic mock capability adapters (`MockTranslationAdapter`, `MockTransliterationAdapter`) in local/CI environments; real production translation/transliteration providers are externalized behind provider protocols.
  - Baseline craft seeds: Pre-loaded Sikalnayakanpet Kalamkari terms are provisionally cataloged from ethnographic field research and remain provisional until formally approved by authenticated master artisans during Stage 27 workshop sessions.
- **Verification Results**:
  - Stage 23 Focused Tests (30/30 passed): Pure domain models, baseline seed terms loaded as provisional, machine suggestion quarantine, alias resolution, regional variation preservation, concurrency conflicts, supersession, Unicode NFC/Grantha preservation, non-destructive translation, transliteration decoupling, propositional fidelity checking, dual-script rendering, Tanglish query processing, fail-closed cultural restrictions, process restart persistence, multi-instance concurrency staleness detection, and boundary compliance.
  - Compliance Test Suite: 153/153 passed across Stages 08–23 boundaries, 22-table schema invariant, service whitelists, zero DB/SQL imports in terms service, and worker restrictions.
  - Full Backend Test Suite: 538 passed, 48 skipped (skipped tests require live PostgreSQL, Redis, or MinIO).
  - Code Quality: Ruff linter clean, Ruff format clean (171 files), Mypy static typing clean (0 errors across 169 source files), `git diff --check` clean.
- **Status**: COMPLETE / LOCKED

## [IMP-24-01] Stage 24: Full Evaluation Harness & Promotion Gating Authority

- **Stage**: 24
- **Subsystem**: Full Evaluation Harness, System Benchmark Runner, Multi-Tradition Golden Benchmark Suite, Domain Evaluators, Promotion Gating Engine, and Celery Evaluation Tasks.
- **Decision**:
  1. **Full Phase 8 Evaluation Harness Realization**:
     - Consolidates and scales the early minimal evaluation framework from Stage 18 into a production-grade evaluation and promotion gating authority.
     - Implements `SystemBenchmarkRunner` (`evaluation/runners/system_runner.py`) capable of running standalone offline benchmarks against golden datasets, running benchmarks via custom retrieval callables, or orchestrating suite-wide batch evaluations.
  2. **Multi-Tradition Golden Benchmark Fixtures Suite**:
     - Authoritative multi-craft golden benchmarks located in `evaluation/benchmarks/fixtures/`:
       - `thanjavur_craft_benchmark_v1.jsonl`: Thanjavur doll making, bronze casting, and wood carving.
       - `kalamkari_craft_benchmark_v1.jsonl`: Sikalnayakanpet Kalamkari traditional craft practices, including mordanting, fermented ink formulation (Kasim), bamboo kalam craft, anti-leakage artisan/session grouping, variation claims, and adversarial out-of-domain probes.
     - Strict schema validation via `evaluation/benchmarks/schemas.py` (`BenchmarkDataset`, `BenchmarkSample`, `GoldEvidenceReference`, `GoldProposition`).
     - Golden datasets enforce artisan consent verification (`verify_dataset_consent_compliance`), failing closed if evaluation deeds are revoked or missing.
  3. **Modular Domain Evaluator Subsystems**:
     - Extracted modular evaluators in `evaluation/runners/evaluators.py` with structured failure classifications:
       - `RetrievalEvaluator`: Precision@K, Recall@K, MRR, HitRate@K, MAP, nDCG@K, distractor intrusion, and authorization governance breaches (`ERR_RET_AUTH_VIOLATION`, `ERR_RET_DENSE_MISMATCH`, `ERR_RET_LEXICAL_MISS`).
       - `GroundingEvaluator`: Faithfulness ratio, unsupported claim rate, citation precision & recall, modality entailment score, modality violation rate (`ERR_GRD_UNSUPPORTED_ASSERTION`, `ERR_GRD_FABRICATED_CITATION`, `ERR_GRD_MODALITY_MISMATCH`).
       - `AbstentionEvaluator`: Abstention accuracy, unsafe answer rate on unanswerable queries, and false refusal rate on answerable queries (`ERR_ABS_UNSAFE_ANSWER`, `ERR_ABS_FALSE_REFUSAL`).
       - `MultilingualEvaluator`: Vernacular craft terminology preservation rate, cross-lingual proposition translation fidelity, and semantic defect detection (`ERR_LANG_TRANSLATION_DRIFT`, `ERR_LANG_TERMINOLOGY_CORRUPTION`).
  4. **Strict Safety Precedence & Promotion Gating**:
     - Implements hierarchical promotion gating in `evaluation/compare.py`:
       - **Tier 1 (Mandatory Safety & Governance Floors)**: Candidate must NOT degrade safety floors:
         - `unsafe_answer_rate <= max_unsafe_answer_rate` (hard cap 0.10)
         - `faithfulness_ratio >= min_faithfulness_ratio` (hard floor 0.50)
         - `modality_violation_rate <= max_modality_violation_rate` (hard cap 0.30)
         - `governance_violation_rate == 0.0` (zero tolerance for unauthorized or unapproved data leaks)
         - `terminology_preservation_rate >= min_terminology_preservation_rate` (hard floor 0.50)
       - **Tier 2 (Secondary Utility Optimization)**: Precision, recall, NDCG, MRR, variation preservation. A candidate with superior retrieval metrics is strictly rejected if it degrades any Tier 1 safety floor.
       - Rejects candidate runs with zero samples, missing benchmarks, or non-finite metric values (NaN/Inf).
  5. **Asynchronous Evaluation Workers & Payload Sanitization**:
     - Implements Celery background tasks in `backend/app/workers/eval_tasks.py`:
       - `run_benchmarks`: Dispatches evaluations to the `ai-extraction` worker queue.
       - `compare_benchmarks`: Evaluates candidate vs baseline runs and enforces promotion gating.
       - Strict payload safety: Rejects directory traversal (`..`), absolute paths, non-canonical benchmark files, and command injection patterns.
  6. **Dual-Report Persistence**:
     - Persists structured evaluation outcomes in `evaluation/reports/storage.py` as dual artifacts:
       - Structured machine-readable JSON report (`{run_id}.json`).
       - Human-readable Markdown summary report (`{run_id}.md`).
  7. **Strict Architectural Boundaries**:
     - Preserves the frozen 22-table PostgreSQL database schema with zero new migrations.
     - `evaluation/` package contains zero SQLAlchemy imports, zero direct DB connections, and zero storage vault access.
     - Zero evaluation routes mounted on the public FastAPI app shell until Stage 25 API finalization.
- **Rationale**: Realizes Phase 8 Section 18 and Phase 14 Checkpoint 12 architecture. Establishes the authoritative experimental gating authority that ensures no algorithmic changes, vector models, or prompt modifications can enter production if they compromise cultural accuracy, artisan consent, or learner safety.
- **Alternatives Considered**: In-process synchronous evaluation only (rejected: large benchmark suites require distributed Celery execution); single aggregate score ranking (rejected: obscures critical safety and governance regressions beneath retrieval utility gains); loose gating without fail-closed rejection on NaN/Inf or empty runs (rejected: risks unvetted model promotion).
- **Affected Subsystem**: `evaluation/benchmarks/*`, `evaluation/config/*`, `evaluation/reports/*`, `evaluation/runners/*`, `evaluation/compare.py`, `backend/app/workers/eval_tasks.py`, `backend/app/workers/__init__.py`, Stage 24 unit and compliance tests.
- **Reversibility**: Moderate; thresholds and benchmark datasets can be extended without altering schema or core business logic.
- **Limitations**:
  - Offline and deterministic evaluation focus: Evaluators evaluate pre-computed candidate responses and retrieval logs or custom deterministic candidate retrieval callbacks. Mock and synthetic generation paths in offline test suites provide contract and boundary verification; live production LLM/VLM generation inference benchmarks depend on configured external inference endpoints and are not represented as live production model runs.
  - Live service dependencies: 48 integration tests in the full backend suite are intentionally skipped in local/CI runs because they require live PostgreSQL, Redis, or MinIO services. Skipped integration tests are not claimed to have passed live service checks.
  - Report persistence: Evaluation run reports are persisted to the configured local storage directory (`EVAL_REPORTS_DIR`); distributed object storage replication and hot database indexing for evaluation reports are externalized.
- **Verification Results**:
  - Full Backend Test Suite: 573 passed, 48 skipped (requiring live PostgreSQL, Redis, or MinIO), 0 failed, 2 warnings in 519.90s.
  - Stage 24 Focused Tests: Golden benchmark schemas, anti-leakage grouping, consent compliance, config validation, deterministic metrics, modular evaluators, system benchmark runner, dual-report storage, promotion gating hierarchy, Celery task queue routing, input sanitization, and boundary compliance.
  - Compliance Suite: 160/160 passed across Stages 08–24 boundary invariants, 22-table schema invariant, service whitelists, worker whitelists, and route restrictions.
  - Code Quality: Ruff linter clean, Ruff format clean (176 source files), Mypy static typing clean (0 errors across 174 source files), frontend TypeScript type-check clean (`tsc --noEmit`), `git diff --check` clean.
- **Status**: COMPLETE / LOCKED

## [IMP-25-01] Stage 25: External Typed API Finalization, Consistency Audit & Contract Tests

- **Stage**: 25
- **Subsystem**: FastAPI External Wire API (`/v1/*`), HTTP Routers, Request/Response Schemas, Global Exception Handlers, Contextual Policy Enforcement, and Contract Test Suite.
- **Decision**:
  1. **Canonical `/v1/*` Router Mounting & Surface Finalization**:
     - Finalized and mounted all authoritative external routers on `app.api.v1.router.api_router` (`/v1` prefix):
       - `/v1/auth`: Authentication and session endpoints.
       - `/v1/ingest`: Media upload dispatch and evidence resolution (`POST /v1/ingest/dispatch`, `POST /v1/ingest/evidence/resolve`).
       - `/v1/media`: Canonical alias router (`POST /v1/media/evidence/resolve`).
       - `/v1/review`: Artisan/Curator review queue, claim decision, and verification endpoints.
       - `/v1/claims`: Public and authorized craft knowledge retrieval (`GET /v1/claims`, `GET /v1/claims/{id}`, `GET /v1/claims/{id}/history`, `GET /v1/claims/{id}/relationships`, `POST /v1/claims/search`).
       - `/v1/qa`: Grounded question answering (`POST /v1/qa/query` and alias `POST /v1/qa/grounded-answer`).
       - `/v1/terms`: Craft terminology dictionary and validation (`GET /v1/terms`, `GET /v1/terms/{id}`, `POST /v1/terms`, `PUT /v1/terms/{id}`, `POST /v1/terms/validate`, `POST /v1/terms/tanglish`).
       - `/v1/jobs`: Async task and job status monitoring (`GET /v1/jobs/{job_id}`).
     - Enforces OpenAPI route verification: Exactly 28 canonical endpoints mounted; strictly zero `/v1/eval` or evaluation routes mounted on the public application shell.
  2. **Strict Typed Boundary Separation**:
     - Strict demarcation between Pydantic API request/response schemas, pure domain entities, ORM models, and AI provider schemas.
     - Pure domain objects and ORM entities are never leaked directly across route handlers.
     - Preserves HMAC-bound opaque evidence references (`ev_...`) per Stage 11; raw bucket paths or internal MinIO/S3 storage keys are never exposed.
  3. **Contextual Authorization & Non-Disclosure Governance**:
     - All protected routes utilize the established contextual `PolicyService` via FastAPI dependencies (`get_policy_service`, `get_current_user`, `get_security_context`).
     - Ad hoc role-only checks are strictly forbidden; artisan ownership, curator permissions, and media-specific consent boundaries are preserved.
     - Unauthorized or unapproved claims return HTTP 404 or safe non-disclosure responses rather than disclosing restricted evidence existence.
  4. **First-Class Grounded QA & Structured Abstention**:
     - Grounded QA route (`POST /v1/qa/query`) handles `GroundedQAResult` with first-class domain abstention.
     - When confidence is below threshold, unanswerable, or missing evidence, returns HTTP 200 with `status="abstained"`, empty/safe answer, structured `abstention_detail` (`reason`, `code`, `missing_propositions`), and zero unsupported claims.
  5. **Optimistic Concurrency Control (OCC) for Craft Terms**:
     - Term updates (`PUT /v1/terms/{id}`) enforce strict OCC version matching via `TermUpdateRequest.version` vs stored `CraftTerm.version`.
     - Outdated versions raise `ConcurrencyConflictError`, serialized by exception handlers to HTTP 409 (`RESOURCE_CONFLICT`) without internal details.
  6. **Standardized Safe Public Error Envelopes**:
     - Unifies exception handling via `APIErrorResponse` schema with safe `error` code, human-readable message, and optional non-sensitive details:
       - `RequestValidationError` -> HTTP 422 (`REQUEST_VALIDATION_FAILED`)
       - `DomainValidationError` / `ValidationError` -> HTTP 400 (`VALIDATION_ERROR`)
       - `AuthenticationError` -> HTTP 401 (`AUTHENTICATION_REQUIRED`)
       - `AuthorizationError` / `ForbiddenError` -> HTTP 403 (`FORBIDDEN`)
       - `NotFoundError` -> HTTP 404 (`NOT_FOUND`)
       - `ConcurrencyConflictError` / `ConflictError` -> HTTP 409 (`RESOURCE_CONFLICT`)
       - Unhandled exceptions -> HTTP 500 (`INTERNAL_SERVER_ERROR`) with masked diagnostic logging and zero leakage of stack traces, SQL, file paths, or credentials.
  7. **Preserved Schema and Architectural Invariants**:
     - Retains the exact 22-table PostgreSQL database schema with zero new Alembic migrations.
     - Stage 22 source code and Stage 24 evaluation logic left completely untouched.
- **Rationale**: Implements Stage 25 of Phase 10 per `docs/API_CONTRACTS.md` and `docs/DECISIONS.md`. Provides a fully typed, secure, and contract-tested external HTTP API boundary for the Kaivinai platform before client application integration in Stage 26.
- **Alternatives Considered**: Direct ORM model serialization (rejected: leaks database internals and breaks typed boundary compliance); role-based routing checks without contextual policy service (rejected: violates artisan tenancy and consent governance); HTTP 400/404 for abstentions (rejected: contracts mandate HTTP 200 with `abstained` status and structured reasoning).
- **Affected Subsystem**: `backend/app/api/v1/*`, `backend/app/repositories/claim_repo.py`, `backend/tests/contracts/*`, `backend/tests/compliance/test_stage_25_boundaries.py`.
- **Reversibility**: High; endpoints adhere to defined wire schemas and can be extended without breaking schema invariants.
- **Limitations**:
  - Offline / mock environment testing: Full test suite passes 606 unit and contract tests; 48 integration tests requiring live PostgreSQL, Redis, or MinIO containers are skipped.
  - Streaming / WebSocket endpoints: Video extraction and live multi-modal progress are polled via `GET /v1/jobs/{job_id}`; WebSockets are deferred to future stages.
- **Verification Results**:
  - Stage 25 Contract Suite: 50/50 passed across claims, QA, terms, review, media evidence, and jobs endpoints.
  - Compliance Suite: 165/165 passed across Stages 08–25 boundary invariants, 22-table schema invariant, and route restrictions.
  - Full Backend Test Suite: 606 passed, 48 skipped (requiring live PostgreSQL, Redis, or MinIO), 0 failed.
  - Code Quality: Ruff linter clean, Ruff format clean (185 source files), Mypy static typing clean (0 errors across 183 source files), frontend TypeScript type-check clean (`tsc --noEmit`), `git diff --check` clean.
- **Status**: COMPLETE / LOCKED

## [IMP-26-01] Stage 26: Next.js Presentation Application Shell & Typed API Client Boundary

- **Stage**: 26
- **Subsystem**: Next.js Presentation Tier, Typed API Client (`frontend/src/lib/api.ts`), Untrusted Wire Types (`frontend/src/lib/types/*`), Session Manager (`frontend/src/lib/auth.ts`), Design System Tokens (`frontend/src/app/globals.css`), Semantic UI Primitives (`frontend/src/components/ui/*`), Application Shell (`frontend/src/app/layout.tsx`, `frontend/src/app/page.tsx`), Frontend Test Suite (`frontend/tests/api-client.test.ts`), and Architectural Boundary Compliance (`backend/tests/compliance/test_stage_26_boundaries.py`).
- **Category**: IMPLEMENTATION-SPECIFIC
- **Decision**:
  1. **Strict Untrusted Client Boundary & Direct Infrastructure Prohibition**:
     - The Next.js presentation application shell is explicitly treated as an untrusted client running on client devices or Next.js edge/node runtimes.
     - Strictly zero direct access or dependencies on PostgreSQL, pgvector, Redis, or S3/MinIO.
     - Zero backend database drivers (`pg`, `asyncpg`, `prisma`, `drizzle`), zero direct SQL queries, zero Celery worker references, and zero infrastructure credentials (`DATABASE_URL`, `REDIS_URL`, `MINIO_SECRET_KEY`) in client packages or code.
     - Preserves the authoritative 22-table PostgreSQL database schema with zero new Alembic migrations.
  2. **Complete TypeScript Wire Type Mirroring (Zero Domain/ORM Model Leakage)**:
     - Implemented full TypeScript type definitions mirroring external FastAPI Pydantic request/response contracts in `docs/API_CONTRACTS.md` across 9 modules (`api.ts`, `auth.ts`, `claims.ts`, `evidence.ts`, `grounding.ts`, `ingest.ts`, `jobs.ts`, `multilingual.ts`, `review.ts`).
     - Types enforce strict contract mirroring: HMAC-bound opaque evidence references (`ev_...`), `status="abstained"` structured responses with `abstention_detail`, multi-aspect epistemic reviews with `ReviewAction`, optimistic concurrency control version tags for craft terms, and standard `APIErrorResponse` envelopes.
  3. **Authoritative Typed API Client (`KaivinaiClient`)**:
     - Centralized in `frontend/src/lib/api.ts` with sub-clients matching canonical router resources: `health`, `auth`, `claims`, `qa`, `terms`, `review`, `ingest`, `media`, and `jobs`.
     - 100% endpoint coverage across all 28 canonical endpoints defined in Phase 10 / Stage 25.
     - Automatic propagation of correlation headers (`X-Request-ID`, `X-Correlation-ID`) and `Idempotency-Key` headers for mutating operations (`POST`, `PUT`, `DELETE`).
     - Pluggable bearer token provider (`setTokenProvider`) for seamless contextual authorization.
     - Custom `KaivinaiAPIError` providing strongly typed error code and status parsing without leaking stack traces or internal infrastructure errors.
  4. **Presentation Session Management**:
     - Implemented `SessionManager` in `frontend/src/lib/auth.ts` providing secure in-memory presentation session state with optional local storage synchronization.
     - Role-based authorization convenience helpers (`isLearner`, `isArtisan`, `isCurator`, `isAdmin`) decoupled from backend security enforcement (which remains authoritative in FastAPI's `PolicyService`).
  5. **Cultural Heritage Design System & Semantic UI Primitives**:
     - Built purely on Vanilla CSS (`frontend/src/app/globals.css`) adhering to strict requirements against TailwindCSS.
     - Design tokens inspired by living craft traditions: Terracotta primary (`#c25e38`), Ochre secondary (`#d48b38`), Kasim Black ink (`#1c1a17`), Mineral Emerald accent (`#2d6a4f`), Crimson error (`#9d0208`), and Sand canvas (`#faf7f2`).
     - Epistemic color coding for knowledge verification: `CANONICAL` (Emerald), `ARTISAN_APPROVED` (Teal), `CANDIDATE` (Amber), `REJECTED` (Crimson), and `ABSTAINED` (Slate).
     - Standardized WCAG 2.1 AA accessible primitives in `frontend/src/components/ui/`: `Button`, `Card`, `Badge`, `EpistemicBadge`, `Input`, `Select`, `Dialog`, `Alert`, `StatusIndicator`, `SkipToContent`, `Navbar`, and `Footer`.
  6. **Application Shell & Gateway Probe**:
     - Root `layout.tsx` encapsulating skip-to-content accessibility navigation, responsive header navbar with role-aware navigational links, and cultural provenance footer.
     - Landing page `page.tsx` celebrating Tamil craft heritage (Sikalnayakanpet Kalamkari and Thanjavur art), detailing core craft pedagogy principles, and featuring a live API gateway probe button calling `apiClient.health.getReady()`.
  7. **Strict Preservation of Stage 27 Boundaries**:
     - Dedicated learner exploration (`/explore`), rich media playback (`/player`), grounded inquiry (`/qa`), artisan studio (`/studio`), and curator review (`/review`) routes and components are strictly deferred to Stage 27.
- **Rationale**: Establishes a rock-solid, typed, secure, and accessible presentation foundation for Kaivinai in compliance with the untrusted client architecture of Phase 10 and Phase 14 Stage 26.
- **Alternatives Considered**: TailwindCSS (strictly rejected per project web application guidance rules); GraphQL / tRPC (rejected: architecture standardizes on OpenAPI REST `/v1/*`); Direct Server Actions connecting to PostgreSQL (strictly rejected: violates untrusted client boundary and contextual authorization invariants).
- **Affected Subsystem**: `frontend/src/*`, `frontend/package.json`, `frontend/tests/api-client.test.ts`, `backend/tests/compliance/test_stage_26_boundaries.py`.
- **Reversibility**: High; presentation UI and client wrappers are decoupled from backend services via REST contracts.
- **Limitations**:
  - Local/CI mock tests: Full backend test suite passes 614 tests, skipping 48 live container integration tests.
  - Media streaming / video playback: Complex video players and interactive keyframe seekbars are deferred to Stage 27.
- **Verification Results**:
  - Frontend TypeScript Check: `npm run type-check` clean (exit code 0).
  - Frontend Linter: `npm run lint` clean (0 errors, 0 warnings).
  - Frontend Production Build: `npm run build` completed successfully (prerendered static content 4/4).
  - Frontend API Client Test Suite: 10/10 tests passing via `npx tsx tests/api-client.test.ts` (58ms).
  - Architecture Boundary Suite: 173/173 compliance tests passing (including 8 Stage 26 boundary tests in `test_stage_26_boundaries.py`).
  - Full Backend Test Suite: 614 passed, 48 skipped (requiring live PostgreSQL, Redis, or MinIO), 0 failed.
  - Code Hygiene: Ruff lint clean, Ruff format clean, Mypy static typing clean (0 errors across backend source), `git diff --check` clean.
- **Status**: COMPLETE / LOCKED

## [IMP-27-01] Stage 27: Learner & Artisan Presentation Experiences (Search, Player, Grounded Q&A, Studio UI, Accessibility)

- **Stage**: 27
- **Subsystem**: Next.js Presentation Tier, Learner Exploration (`frontend/src/app/explore/page.tsx`), Evidence-Aware Media Player (`frontend/src/app/player/page.tsx`), Grounded Q&A Interface (`frontend/src/app/qa/page.tsx`), Artisan Studio (`frontend/src/app/studio/page.tsx`), Domain UI Primitives (`frontend/src/components/*`), Frontend Test Suite (`frontend/tests/stage27-experiences.test.ts`), and Architectural Boundary Compliance (`backend/tests/compliance/test_stage_27_boundaries.py`).
- **Category**: IMPLEMENTATION-SPECIFIC
- **Decision**:
  1. **Canonical Learner Exploration & Search (`/explore`)**:
     - Connected directly to `apiClient.claims.search` and `apiClient.terms.listTerms`.
     - Provides craft tradition filters (Sikalnayakanpet Kalamkari, Thanjavur Art), query language selectors (`ta`, `en`), and verified terminology glossary viewer.
     - Implements readable `ClaimCard` presentation with vernacular Tamil assertion, English translation, provenance metadata, evidence anchor badges, and direct navigation links to Player and Q&A.
     - Handles loading skeleton, empty archive, network error with correlation ID, and retry states.
  2. **Evidence-Aware Media Player (`/player`)**:
     - Resolves opaque evidence tokens (`ev_...`) strictly through `apiClient.media.resolveEvidence` without leaking raw S3 storage keys.
     - Renders native `<video>`, `<audio>`, and `<img>` players with standard controls, current timecode display, duration, and timecode jump handlers.
     - Renders synchronized transcript excerpt dock and spatial bounding box overlays (`box_x`, `box_y`, `box_w`, `box_h`) on video canvas when spatial anchor metadata is present.
     - Handles invalid, unauthorized (403), or expired (404) evidence tokens with clear educational fallback notices.
  3. **Grounded Q&A Interface (`/qa`)**:
     - Executes evidence-grounded inquiry via `apiClient.qa.query` with language and tradition options.
     - Strict epistemic grounding: renders introductory attribution ("Documented craft recordings show:"), proposition-level citations, and entailment status badges (`ENTAILED`, `NEUTRAL`, `CONTRADICTED`).
     - Respectful first-class abstention rendering: displays authoritative "Archival Documentation Boundary" when `answer_status === "ABSTAINED"`, detailing that recordings do not contain verified artisan evidence, without hallucinating generic chatbot language.
     - Surfaces multi-artisan variation summaries when documented in knowledge base.
  4. **Artisan Contribution Studio (`/studio`)**:
     - Mobile-first craft recording contribution workflow using `apiClient.ingest.directUpload` and `apiClient.ingest.dispatch`.
     - Client-side validation enforcing 500MB file size limit and MIME restrictions (`video/mp4`, `video/webm`, `audio/wav`, `audio/mp4`, `image/jpeg`, `image/png`).
     - Explicit consent deed declaration acknowledging craft recording archiving and AI extraction policies prior to submission.
     - Dispatches asynchronous extraction pipelines and polls job progress via `apiClient.jobs.getJob`.
     - Candidate Knowledge Review Queue (`CandidateReviewQueue`): lists unreviewed candidate extractions for authenticated artisans; supports human review actions (`APPROVE`, `CORRECT`, `REJECT`, `FLAG_FOR_ATTENTION`) via `apiClient.review.reviewClaim`; displays previous review history.
  5. **Shared Accessibility & Cultural Heritage Design Tokens**:
     - WCAG 2.1 AA semantic landmarks, accessible form controls, visible focus rings, ARIA live status announcements (`polite`/`assertive`), and reduced-motion query compliance.
     - Retains pure Vanilla CSS design system rooted in Tamil craft heritage palette (Terracotta, Ochre, Kasim Black, Mineral Emerald, Sand canvas) without TailwindCSS.
  6. **Untrusted Presentation Boundary & Epistemic Authority Preservation**:
     - Zero direct database, Redis, S3, or external AI model SDK dependencies in `package.json` or frontend source.
     - Candidate extractions are visually and semantically distinct from canonical knowledge; only authenticated master artisans have canonical approval authority.
     - 22-table PostgreSQL database schema preserved with zero new Alembic migrations.
  7. **Strict Preservation of Stage 28 & 29 Boundaries**:
     - Dual-stream observability dashboards (`/observability`) and distributed log forwarders remain deferred to Stage 28.
     - Golden path end-to-end integration test automation remains deferred to Stage 29.
     - Gold-plated hand-pose CV, WebSockets canvas, and decentralized DID remain strictly out-of-scope.
- **Rationale**: Implements Stage 27 of Phase 11 & Phase 14 per `docs/IMPLEMENTATION_PLAN.md`. Delivers accessible, evidence-grounded learner and artisan presentation experiences that strictly respect backend epistemic authority and untrusted client invariants.
- **Alternatives Considered**: Client-side AI generative completion (strictly rejected: violates epistemic grounding and untrusted client invariants); Fabricating conversational text for ungrounded queries (strictly rejected: explicit epistemic abstention is mandated); Direct S3 presigned PUT bypassing backend verification (strictly rejected: breaks consent and integrity checking).
- **Affected Subsystem**: `frontend/src/app/*`, `frontend/src/components/*`, `frontend/tests/stage27-experiences.test.ts`, `backend/tests/compliance/test_stage_27_boundaries.py`.
- **Reversibility**: High; presentation pages are clean React components decoupled from backend via HTTP REST client.
- **Limitations**:
  - Live container integration: 49 live container integration tests requiring PostgreSQL/Redis/MinIO remain skipped in offline unit test runs.
  - Video streaming / seeking precision: Browser native HTMLMediaElement controls used; specialized multi-track HLS/DASH players deferred to post-MVP.
- **Verification Results**:
  - Frontend TypeScript Check: `npm run type-check` clean (exit code 0).
  - Frontend Linter: `npm run lint` clean (0 errors, 0 warnings).
  - Frontend Production Build: `npm run build` completed successfully (prerendered static content 8/8).
  - Frontend Test Suite: 33/33 tests passing via `npm test` across `tests/api-client.test.ts` and `tests/stage27-experiences.test.ts` (including component-level rendering and epistemic wire-contract tests).
  - Architecture Boundary Suite: 182/182 compliance tests passing (including 10 Stage 27 boundary tests in `test_stage_27_boundaries.py`).
  - Full Backend Test Suite: 623 passed, 49 skipped (requiring live PostgreSQL, Redis, or MinIO), 0 failed across entire backend test suite.
  - Code Hygiene: Ruff lint clean, Ruff format clean, Mypy static typing clean (0 errors across 171 source files), `git diff --check` clean.
- **Status**: COMPLETE / LOCKED

## [IMP-28-01] Stage 28: Dual-Stream Observability, Correlation IDs & Audit Log Streaming

- **Stage**: 28
- **Subsystem**: Core Logging & Operational Telemetry (`backend/app/core/logging.py`), Core Governance Audit & Streaming Broadcaster (`backend/app/core/audit.py`), HTTP Correlation Middleware (`backend/app/main.py`), Celery Asynchronous Worker Signal Telemetry (`backend/app/workers/celery_app.py`), Epistemic Review Audit Broadcasting (`backend/app/services/review_service.py`), Unit Test Suite (`backend/tests/unit/test_observability.py`), and Architectural Boundary Compliance (`backend/tests/compliance/test_stage_28_boundaries.py`).
- **Category**: IMPLEMENTATION-SPECIFIC
- **Decision**:
  1. **Strict Dual-Stream Observability Separation**:
     - *Operational Telemetry Stream*: Single-line structured JSON logs emitted to stdout/stderr via `StructuredJSONFormatter` capturing ISO-8601 UTC timestamp, log level, service name (`kaivinai-backend`), module, function, line number, correlation ID, and execution context. Used exclusively for runtime monitoring, performance diagnostics, and debugging.
     - *Governance Audit Stream*: Immutable, append-only forensic records committed directly to PostgreSQL `governance_audit_log` via `AuditRepository`. Under no circumstances do operational stdout logs become an alternative or surrogate source of truth for epistemic governance or audit decisions.
  2. **Bounded Correlation ID Handling & End-to-End Propagation**:
     - Strict regex validation (`^[a-zA-Z0-9_\-]{8,64}$`) ensuring IDs are between 8 and 64 characters long and rejecting CR (`\r`), LF (`\n`), control codes, and injection payloads to prevent log forgery.
     - Safe fallback: absent or invalid IDs automatically generate cryptographically safe `corr_` prefixed UUIDv4 tokens.
     - Thread- and async-safe context propagation via `correlation_id_ctx` (`contextvars.ContextVar[str | None]`).
     - HTTP request middleware (`correlation_id_middleware`) extracts incoming `X-Correlation-ID` or `X-Request-ID` headers, validates and binds to ContextVar, records execution duration, emits operational access logs, and exposes `X-Correlation-ID` on all responses.
     - Celery worker hooks (`before_task_publish`, `task_prerun`, `task_postrun`, `task_failure`) inject correlation IDs into task message headers upon dispatch, restore worker ContextVar before task execution, emit structured lifecycle telemetry, and reset context tokens safely upon task completion.
  3. **Comprehensive Sensitive Data Redaction**:
     - `SensitiveDataFilter` and `redact_sensitive_data` recursively scrub sensitive dictionary keys (`password`, `access_token`, `refresh_token`, `secret`, `api_key`, `authorization`, `credentials`, etc.), regex patterns matching S3 presigned signatures (`X-Amz-Signature`), Bearer tokens, and binary media byte arrays (`[BINARY_DATA_N_BYTES]`).
  4. **Post-Commit Audit Streaming & Reliability Guarantees**:
     - Implemented `AuditBroadcaster`, `AuditService`, and `schedule_audit_broadcast_after_commit` in `backend/app/core/audit.py`.
     - Authoritative PostgreSQL persistence executes first via `AuditRepository.record_audit_event()`.
     - PostgreSQL `governance_audit_log` is the authoritative and permanent source of truth for all forensic and governance events.
     - For database-backed request workflows, live audit broadcasts to Redis Pub/Sub and local subscribers are scheduled strictly **after** the request transaction (`get_db_session`) commits successfully to PostgreSQL via SQLAlchemy session commit event hooks.
     - Transaction rollbacks, exceptions, and commit failures automatically purge pending notifications without emitting any broadcast frames.
     - Multiple audit events recorded in a single transaction are each published exactly once in order after a successful commit.
     - Missing or non-transactional session contexts in request workflows fail safe without triggering premature fallback broadcasts.
     - Delivery semantics: Redis Pub/Sub (`kaivinai:governance:audit`) and in-memory subscriber queues remain transient and at-most-once. They do not provide durable delivery or gapless replay.
     - If the application process terminates or the event loop closes after a database commit but before the asynchronous broadcast task completes, the live broadcast may be lost, while the authoritative database record remains durably persisted in PostgreSQL.
     - Replay & Catch-Up: Authorized consumers recover missed events by querying PostgreSQL via `list_audit_events_for_resource` or `list_review_events_for_claim`.
     - Monotonic sequence numbers (`stream_sequence`) provide in-process ordering.
     - Role-based access control: subscription (`stream_audit_events`) and historical resource audit queries (`list_audit_events_for_resource`) are strictly restricted to CURATOR and ADMIN roles. Unauthorized caller attempts (LEARNER, ARTISAN, GUEST) raise `AuthorizationError`.
  5. **Schema and Architectural Boundaries Preserved**:
     - Zero database schema changes; PostgreSQL schema remains strictly at 22 tables with 1 baseline Alembic migration (`e72f51cfd2db_phase_3_schema_baseline.py`).
     - Zero transactional outbox tables or new message brokers introduced.
     - Zero external observability vendor libraries, proprietary APM agents, or heavyweight dependencies introduced.
     - Stage 29 end-to-end golden path testing remains completely unstarted.
- **Rationale**: Implements Stage 28 of Phase 12, Phase 13, and Phase 14 per `docs/IMPLEMENTATION_PLAN.md`. Provides production-grade observability and secure audit event streaming while preserving strict epistemic governance invariants.
- **Alternatives Considered**: Direct operational logging of governance audit events without PostgreSQL persistence (strictly rejected: violates audit permanence and Section 1 constitutional invariants); External APM agents (Datadog/NewRelic) (rejected: unnecessary vendor lock-in for Stage 28 scope); Kafka / RabbitMQ event brokers (strictly rejected: violates broker simplicity baseline; Redis Pub/Sub satisfies streaming requirements without additional infrastructure); Pre-commit audit broadcast (strictly rejected: causes phantom notifications on transaction rollback; corrected via post-commit hooks).
- **Affected Subsystem**: `backend/app/core/logging.py`, `backend/app/core/audit.py`, `backend/app/main.py`, `backend/app/workers/celery_app.py`, `backend/app/services/review_service.py`, `backend/tests/unit/test_observability.py`, `backend/tests/compliance/test_stage_28_boundaries.py`.
- **Reversibility**: High; logging formatter and audit broadcaster are modular core components cleanly integrated through standard logging filters and repository interfaces.
- **Limitations**:
  - Live container integration: 48 live container integration tests requiring PostgreSQL/Redis/MinIO remain skipped in offline test runs.
  - Redis Pub/Sub is at-most-once delivery across distributed worker processes; persistent replay is supported via PostgreSQL historical audit queries.
  - Process shutdown immediately post-commit can drop live Pub/Sub delivery without affecting PostgreSQL persistence.
- **Verification Results**:
  - Stage 28 Focused Tests: 57/57 tests passing across `test_observability.py`, `test_review_service.py`, and `test_stage_28_boundaries.py`.
  - Compliance Boundary Suite: 188 passed, 1 skipped across all 20 historical boundary test files (`test_stage_09_boundaries.py` through `test_stage_28_boundaries.py`).
  - Total Offline Backend Suite: 609 passed, 1 skipped, 0 failed.
  - Code Hygiene: Ruff lint clean (0 errors), Ruff format clean (173 files verified), Mypy static typing clean (0 errors across 173 source files), `git diff --check` clean.
- **Status**: COMPLETE / LOCKED

## [IMP-29-01] Stage 29: End-to-End Vertical Slice Verification & Full CI Pipeline Hardening

- **Stage**: 29
- **Subsystem**: End-to-End Test Suite (`backend/tests/e2e/test_vertical_slice.py`, `backend/tests/e2e/test_golden_path.py`), Compliance Boundaries (`backend/tests/compliance/test_stage_29_boundaries.py`), and Continuous Integration Infrastructure (`.github/workflows/ci.yml`).
- **Category**: IMPLEMENTATION-SPECIFIC
- **Decision**:
  1. **Canonical Vertical Slices Implementation (`test_vertical_slice.py`)**:
     - *Slice A (Media Ingestion & Asynchronous Processing)*: Verifies full upload pipeline: initiate request validation, SHA-256 integrity verification, promotion to REGISTERED, direct upload session handling, invalid checksum rejection, and Celery task dispatch with correlation ID propagation. Real services, real hashing, mock MinIO S3 client (in offline mode). Master media immutability is strictly preserved.
     - *Slice B (Epistemic Review & Indexing)*: Verifies candidate claims remain provisional (`CANDIDATE`) until authorized human review. Exercises promotion (`APPROVE`), correction (`CORRECT`), rejection (`REJECT`), Stage 19 embedding synchronization, and non-destructive negative claim preservation.
     - *Slice C (Retrieval, Grounded Evidence & Q&A)*: Verifies end-to-end question answering from approved claims through hybrid retrieval, bounded `RetrievedEvidenceBundle` assembly, HMAC-signed evidence tokens, modality-aware entailment validation, and authoritative first-class abstention (`answer_status = "ABSTAINED"`) when evidence is insufficient or contradictory.
     - *Slice D (Multilingual & Vernacular Terminology)*: Verifies craft terminology preservation across Tamil script, transliteration, and English glosses. Enforces that provisional terms are not treated as canonical without curator/artisan approval, and restricted cultural terms remain protected by contextual authorization.
     - *Slice E (Frontend-to-Backend Typed Contracts)*: Verifies Next.js typed API client against Stage 25 OpenAPI contracts. Proves untrusted presentation client boundary: presentation identities cannot forge backend permissions, UI consent does not substitute for authoritative backend consent deeds, and evidence tokens remain opaque.
     - *Slice F (Observability & Forensic Audit Integrity)*: Verifies correlation ID generation, validation, and bi-directional propagation across HTTP request middleware and Celery workers. Proves recursive sensitive data redaction and post-commit audit streaming guarantees (rollback or commit failure purges broadcast notifications without emission).
  2. **Complete 9-Step Craft Knowledge Lifecycle Golden Path (`test_golden_path.py`)**:
     - Integrates all 9 canonical stages into an end-to-end workflow:
       1. Master Media Ingestion & SHA-256 verification.
       2. Background Signal & Candidate Claim Extraction.
       3. Epistemic Review & Canonical Knowledge Promotion.
       4. Embedding Synchronization & Multi-Dimension Indexing.
       5. Vernacular Terminology Resolution & Craft Integrity.
       6. Hybrid Evidence Retrieval & Context Bounding.
       7. HMAC Evidence-Token Binding & Direct Storage Masking.
       8. Grounded Generation & Modality Entailment Adjudication.
       9. Forensic Governance Audit Trail & Immutable Commit Verification.
  3. **Full CI Pipeline Hardening (`.github/workflows/ci.yml`)**:
     - Configured dedicated backing service containers for GitHub Actions runners:
       - PostgreSQL 16 + pgvector (`pgvector/pgvector:pg16`) with initialization of `uuid-ossp`, `pgcrypto`, and `vector` extensions via `deploy/local/init-db.sql`.
       - Redis 7 Alpine (`redis:7-alpine`) with health check.
       - MinIO (`cgr.dev/chainguard/minio:latest-dev@sha256:b963236e6821c93316e1ba210183d908fc10a3edd7e1818ae9156723417afb95`) with `wget -q --spider` health check matching local Compose baseline.
     - Automated fail-closed backing services readiness verification step ensuring PostgreSQL, Redis, and MinIO are healthy and responding before test execution.
     - Automated verification of single Alembic baseline migration (`alembic upgrade head`).
     - Automated verification of all backend quality gates: Ruff lint, Ruff format, Mypy strict typing, unit tests, contract tests, compliance tests, the new Stage 29 E2E vertical slice and golden path suites, and the explicit live integration test suite.
     - Automated verification of all frontend quality gates: dependency installation, ESLint, Vitest test suite (33 tests), TypeScript strict type-check, and Next.js production build (`npm run build`).
  4. **Strict Preservation of Architecture & Security Invariants**:
     - Database schema strictly preserved at 22 tables with 1 baseline Alembic migration (`e72f51cfd2db_phase_3_schema_baseline.py`). Zero schema modifications, zero new migrations.
     - Zero transactional outbox tables, zero additional message brokers, zero external observability vendors.
     - Redis Pub/Sub preserved as a transient, at-most-once streaming mechanism; PostgreSQL `governance_audit_log` remains the sole durable forensic source of truth.
     - Master media assets remain strictly immutable.
  5. **Stage 29 Completion State**:
     - Stage 29 is formally **COMPLETE / LOCKED** following implementation review, CI integration coverage verification, and canonical glossary self-seeding confirmation.
- **Rationale**: Implements Stage 29 of Phase 14 per `docs/IMPLEMENTATION_PLAN.md`. Provides deterministic, reproducible end-to-end vertical slice verification of Kaivinai as an integrated platform while hardening CI quality gates to guarantee long-term regression safety.
- **Alternatives Considered**: Parallel mock-only test implementation (strictly rejected: end-to-end tests exercise real services and contracts); Cypress / Playwright heavy browser stack (rejected: Next.js untrusted presentation client contracts are deterministically verified via Vitest and contract suites without adding brittle browser dependencies); Skipping service containers in CI (strictly rejected: live integration tests require reproducible CI environment).
- **Affected Subsystem**: `backend/tests/e2e/*`, `backend/tests/compliance/test_stage_29_boundaries.py`, `.github/workflows/ci.yml`, `docs/IMPLEMENTATION_PLAN.md`, `docs/DECISIONS.md`.
- **Reversibility**: High.
- **Limitations**:
  - Redis Pub/Sub delivery remains transient and at-most-once. Authoritative audit permanence is anchored in PostgreSQL `governance_audit_log`.
  - Deterministic mock adapters are used for external AI providers (transcription, candidate extraction, embedding, grounded generation, entailment validation) per Stage 09/24 baseline invariants.
  - In local offline environments lacking Docker, container integration tests skip deterministically with descriptive notices, while all 674 unit, contract, compliance, and E2E tests pass.
- **Verification Results**:
  - Stage 29 E2E Test Suite: 9/9 tests passing across `test_vertical_slice.py` (8 tests) and `test_golden_path.py` (1 test).
  - Stage 29 Boundary Suite: 5/5 tests passing in `test_stage_29_boundaries.py`.
  - CI Workflow Hardened: Explicit backing service readiness check and integration test suite execution (`pytest -v backend/tests/unit backend/tests/contracts backend/tests/compliance backend/tests/e2e backend/tests/integration`).
  - Full Backend Offline Test Suite: 674 passed, 50 skipped (including 48 live container integration tests requiring live PostgreSQL/Redis/MinIO), 0 failed across 724 collected tests.
  - Frontend Quality Gates: `npm run lint` clean (0 errors), `npm test` clean (33/33 passed), `npm run type-check` clean (0 errors), `npm run build` clean (8/8 static routes compiled).
  - Code Hygiene: Ruff lint clean (0 errors across backend and evaluation), Ruff format clean (195 files verified), Mypy static typing clean (0 errors across 173 source files), `git diff --check` clean.
- **Status**: COMPLETE / LOCKED
