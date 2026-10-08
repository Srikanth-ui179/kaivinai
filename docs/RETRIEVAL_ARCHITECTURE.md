# KAIVINAI — PHASE 5: RETRIEVAL ARCHITECTURE SPECIFICATION
## Authoritative Architecture Baseline (Locked)

---

## 1. System Boundary & Pipeline Topology

The retrieval subsystem is an authoritative, evidence-bound compiler that transforms a learner's query into an authorized, provenance-backed `RetrievedEvidenceBundle`. It does not perform natural-language synthesis or answer generation.

```
 [ INCOMING LEARNER QUERY ]
              │
              ▼
 ┌────────────────────────────────────────────────────────────────────────┐
 │ LAYER 1: INGRESS AUTHENTICATION & CONTEXT RESOLUTION                   │
 │ - Authenticate user session.                                           │
 │ - Resolve `UserAuthorizedScopes` (e.g., {'PUBLIC'}, or                 │
 │   {'PUBLIC', 'RESEARCH_ONLY'} for accredited researchers).             │
 │ - Normalize query string; extract craft entity mentions.               │
 └──────────────────────────────────┬─────────────────────────────────────┘
                                    │
                                    ▼
 ┌────────────────────────────────────────────────────────────────────────┐
 │ LAYER 2: CANDIDATE DISCOVERY & EARLY ELIGIBILITY GATE                  │
 │ - Candidate Generation: Dual lexical FTS + pgvector semantic search.   │
 │ - Early Eligibility Gate: Lightweight relational checks on:            │
 │   * Claim lifecycle status = 'ARTISAN_APPROVED'                        │
 │   * is_current_approved_version = true                                 │
 │   * consent_records.access_scope IN UserAuthorizedScopes               │
 │   * consent_records.revoked_at IS NULL                                 │
 │   * Basic evidence-anchor existence in relational schema.              │
 │ - Early Pruning: Unapproved drafts, superseded versions, and unconsented│
 │   candidates dropped before ranking.                                   │
 └──────────────────────────────────┬─────────────────────────────────────┘
                                    │
                                    ▼
 ┌────────────────────────────────────────────────────────────────────────┐
 │ LAYER 3: FUSION, CONDITIONAL EXPANSION & RERANKING                     │
 │ - Score Normalization & Fusion (RRF or Convex Combination).            │
 │ - Conditional Variation Expansion: Traverse `claim_relationships`      │
 │   relational edges only when query intent demands comparative depth.   │
 │ - Contextual Reranking: Re-score top-N lightweight candidate records.  │
 └──────────────────────────────────┬─────────────────────────────────────┘
                                    │
                                    ▼
 ┌────────────────────────────────────────────────────────────────────────┐
 │ LAYER 4: LATE EVIDENCE VALIDATION & CONTEXT ASSEMBLY                   │
 │ - Late Evidence Validation (Top-K Candidates Only):                    │
 │   * Full verification that selected evidence anchors resolve to        │
 │     accessible, valid, source-type-appropriate assets.                 │
 │   * Verify consent_records.usage_rights permit educational/non-        │
 │     commercial AI synthesis before admitting into generation context.  │
 │ - Attach `evidence_ref` (opaque identifier resolved at delivery).      │
 │ - Attach learner delivery/reuse rights metadata (enforced at boundary).│
 │ - Assemble sanitized `RetrievedEvidenceBundle` ──► Dispatch to Phase 6.│
 └────────────────────────────────────────────────────────────────────────┘
```

---

## 2. Retrieval Eligibility Contract & Staged Validation

### 2.1 The Two-Stage Validation Invariant
To prevent unnecessary storage and I/O overhead on broad candidate pools while preserving strict governance, validation is staged:

1. **Early Eligibility Gate** (Evaluated in database/memory during initial candidate filtering):
   - `knowledge_claims.lifecycle_status = 'ARTISAN_APPROVED'`
   - `knowledge_claims.is_current_approved_version = true`
   - `consent_records.access_scope IN UserAuthorizedScopes`
   - `consent_records.revoked_at IS NULL`
   - Basic relational link exists in `claim_evidence_anchors`.
2. **Late Evidence Validation** (Evaluated strictly on the final top-$K$ selected candidates):
   - Full physical verification that the underlying asset exists in the media vault, is uncorrupted, and matches the required media type.
   - Verifies that `consent_records.usage_rights` explicitly permit AI-grounded educational synthesis *before* admitting evidence into the Phase 6 context.
   - Hydrates specific temporal millisecond bounds ($[start\_ms, end\_ms]$), verified transcript tokens, or spatial keyframe coordinates.

---

## 3. Source-Type-Appropriate Evidence & Abstract Delivery

### 3.1 Evidence Anchor Typing
Every learner-retrievable claim must possess at least one resolvable, authorized, source-type-appropriate evidence anchor:
- **Temporal Media (Video/Audio)**: Bounded by millisecond offsets $[start\_ms, end\_ms]$ on master media.
- **Static Visual Media (Photographs)**: Bounded by image asset reference with optional normalized spatial coordinates ($[x, y, w, h]$); temporal bounds are `NULL`.
- **Textual Transcripts**: Bounded by word-level token offsets on canonical verified native transcripts.
- **Multimodal Anchors**: Jointly bounded by visual keyframes and concurrent transcript spans.

### 3.2 Opaque Delivery References
The retrieval contract does not expose direct storage bucket paths or internal URI schemes:
- Evidence assets are identified via an **`evidence_ref`**: an opaque identifier resolved strictly by the authorized media-delivery subsystem at the client boundary.
- **Delivery and Reuse Rights**: Legal and cultural policies governing client actions (e.g., in-browser streaming vs. download restrictions) are attached to the evidence bundle as delivery metadata.

---

## 4. Multi-Artisan Diversity & Relational Traversal

1. **No Artificial Consensus**: Independent artisan claims are never merged into a single synthetic entity. Each claim retains distinct attribution, tradition context, and evidence anchors.
2. **Conditional Relational Traversal**:
   - Direct procedural queries retrieve the most relevant matching claims for the targeted craft/tradition without pulling all variations.
   - Comparative, historical, or variation-oriented queries trigger relational traversal over `claim_relationships` (`VARIES_FROM`, `CONTRADICTS`, `CORROBORATES`), surfacing multi-artisan perspectives into the evidence bundle.
3. **Contradiction Preservation**: Opposing practices under identical conditions are delivered as distinct attributed claims, forcing Phase 6 to explain the divergence rather than selecting an arbitrary winner.

---

## 5. Architectural Classifications

### 5.1 LOCKED ARCHITECTURAL INVARIANTS
- **Multi-Layer Authorization**: Enforced across ingress scoping, candidate eligibility filtering, and late context validation.
- **Eligibility Invariant**: Only `ARTISAN_APPROVED` claims with `is_current_approved_version = true` and active unrevoked consent matching `UserAuthorizedScopes` can enter candidate ranking.
- **Source-Type-Appropriate Evidence**: Every retrievable claim must resolve to an authorized, source-type-appropriate evidence anchor.
- **Derived Index Staleness**: Relational eligibility checks are authoritative; search indexes are derived optimizations that may temporarily hold stale candidate keys.
- **Staged Evidence Hydration**: Early lightweight eligibility checks on all candidates; late physical evidence hydration and usage-rights validation on final top-$K$ candidates only.
- **Opaque Delivery References**: Media assets are referenced via opaque `evidence_ref` tokens resolved by the media delivery subsystem.
- **Variation Preservation**: Multi-artisan differences are preserved via relational edges (`claim_relationships`) and never collapsed into synthetic consensus.
- **Three-Tier Rights Framework**: Clean separation between Access Rights (querying), Usage Rights (AI processing), and Delivery/Reuse Rights (client distribution).
- **Phase 6 Firewall**: Generation LLM receives strictly sanitized evidence bundles and has zero direct database or asset access.

### 5.2 EXPERIMENTALLY DETERMINED DECISIONS (Phase 8 Evaluation)
- **Embedding Input Template**: Evaluating Bare Claim vs. Taxonomy-Enriched vs. Process-Enriched vs. Bilingual concatenated string formats.
- **Candidate Fusion Algorithm**: Comparing Reciprocal Rank Fusion (RRF) vs. Convex Linear Combination on craft queries.
- **Reranker Architecture & Value**: Evaluating Cross-Encoder vs. Bi-Encoder vs. No Reranker based on MRR, nDCG, and latency tradeoffs.
- **Tamil Lexical Stemming & Morphology**: Benchmarking PostgreSQL `'simple'` dictionary vs. Trigram fuzzy matching (`pg_trgm`) vs. specialized Indic stemmers.
- **Abstention Decision Policy**: Calibrating score distributions, rank margins, and candidate density thresholds for reliable abstention.

### 5.3 CONFIGURATION PARAMETERS (Deployment / Runtime)
- **Top-K Limits**: Number of candidates retrieved per engine ($K_{\text{dense}}$, $K_{\text{lexical}}$, $K_{\text{final}}$).
- **Worker Prefetch & Timeout Settings**: Execution timeouts on database vector searches.
- **Cache TTL Policies**: Redis/memory cache expiration windows, invalidated by state-change events.
- **Trace Retention Windows**: Operational trace log retention duration (e.g., 7–14 days).

### 5.4 MODEL-SPECIFIC DECISIONS (Phase 9 Model Strategy)
- **Dense Embedding Model Selection**: Specific model weights (e.g., `bge-m3` at 1024-dim vs. `text-embedding-3-large` at 1536-dim).
- **Reranker Model Weights**: Specific cross-encoder model family and quantization settings.
- **Query Intent Classifier**: Choice of lightweight intent classification model or regex rule engine.

### 5.5 DEFERRED DECISIONS (Downstream Phases)
- **Phase 6 (Grounded Generation)**: Prompt constraints, citation syntax, and user-facing abstention phrasing.
- **Phase 8 (Evaluation)**: Benchmark query curation across the 10 retrieval failure classes.
- **Phase 10 (API Contracts)**: Typed FastAPI Pydantic schemas for `/search` and `/query`.
- **Phase 11 (Frontend/UX)**: Interactive timecode scrubbing, keyframe zoom, and bilingual subtitle display.
