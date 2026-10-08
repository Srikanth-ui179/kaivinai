# KAIVINAI — PHASE 3: RELATIONAL DATA MODEL (DATA_MODEL.md)
## Authoritative Relational Schema Specification (22 Tables)

---

## Executive Summary & System of Record

This document defines the authoritative relational data architecture for **Kaivinai** as locked in Phase 3. 

- **Single System of Record**: PostgreSQL 16 + pgvector is the sole authoritative store for all relational claims, artisan profiles, media metadata, evidence anchors, vector embeddings, and governance audit trails.
- **Identity Strategy**: Application-generated monotonic **UUIDv7** primary keys (`id`) across all tables.
- **Relational Integrity**: Strict foreign key constraints with `ON DELETE RESTRICT` on provenance assets.
- **Total Authoritative Table Count**: Exactly **22 tables**, organized into six modular persistence domains.

---

## Complete Table Catalog (22 Tables)

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                              PHASE 3 RELATIONAL SCHEMA (22 TABLES)                     │
├────────────────────┬────────────────────────────┬──────────────────────────────────────┤
│ Subsystem Domain   │ Table Name                 │ Core Responsibility                  │
├────────────────────┼────────────────────────────┼──────────────────────────────────────┤
│ **Identity**       │ `users`                    │ User accounts, credentials, roles    │
├────────────────────┼────────────────────────────┼──────────────────────────────────────┤
│ **Craft &**        │ `craft_traditions`         │ Cultural craft traditions & regions  │
│ **Artisans**       │ `artisan_profiles`         │ Artisan profiles & heritage bio      │
│                    │ `tools`                    │ Reusable global tool catalog         │
│                    │ `tool_usages`              │ Contextual tool handling & technique │
│                    │ `materials`                │ Reusable global material catalog     │
│                    │ `material_usages`          │ Contextual material preparation      │
├────────────────────┼────────────────────────────┼──────────────────────────────────────┤
│ **Media &**        │ `master_media_assets`      │ Immutable media metadata & SHA-256   │
│ **Transcripts**    │ `media_segments`           │ Temporal time-sliced media spans     │
│                    │ `transcripts`              │ Vernacular and translated text       │
│                    │ `keyframes`                │ Extracted frames with bounding boxes │
├────────────────────┼────────────────────────────┼──────────────────────────────────────┤
│ **Knowledge &**    │ `claim_lineages`           │ Conceptual claim lineage over time   │
│ **Lineage**        │ `knowledge_claims`         │ Atomic attributed craft assertions   │
│                    │ `claim_versions`           │ Version history & draft tracking     │
│                    │ `claim_evidence_anchors`   │ Grounding links to media evidence    │
│                    │ `claim_relationships`      │ Multi-artisan relational edges       │
├────────────────────┼────────────────────────────┼──────────────────────────────────────┤
│ **Embeddings**     │ `embedding_models`         │ Embedding model metadata & dimension │
│                    │ `claim_embeddings_1024`    │ 1024-dim dense pgvector embeddings   │
│                    │ `claim_embeddings_1536`    │ 1536-dim dense pgvector embeddings   │
├────────────────────┼────────────────────────────┼──────────────────────────────────────┤
│ **Governance &**   │ `consent_deeds`            │ Artisan consent & usage scope deeds  │
│ **Auditing**       │ `review_events`            │ Epistemic review workflow log        │
│                    │ `governance_audit_log`     │ Append-only compliance audit trail   │
└────────────────────┴────────────────────────────┴──────────────────────────────────────┘
```

---

## Subsystem Domain Specifications

### 1. Identity Domain
- **`users`**:
  - `id`: UUID (Primary Key, UUIDv7)
  - `email`: VARCHAR(255), Unique, Not Null
  - `username`: VARCHAR(100), Unique, Not Null
  - `hashed_password`: VARCHAR(255), Not Null
  - `role`: VARCHAR(50), Not Null (`ARTISAN`, `CURATOR`, `RESEARCHER`, `LEARNER`, `ADMIN`)
  - `is_active`: BOOLEAN, Default True
  - `created_at`, `updated_at`: TIMESTAMPTZ

### 2. Craft & Artisans Domain
- **`craft_traditions`**:
  - `id`: UUID (Primary Key, UUIDv7)
  - `name`: VARCHAR(255), Not Null
  - `code`: VARCHAR(50), Unique, Not Null
  - `origin_region`: VARCHAR(255), Nullable
  - `description`: TEXT, Nullable
  - `created_at`, `updated_at`: TIMESTAMPTZ
- **`artisan_profiles`**:
  - `id`: UUID (Primary Key, UUIDv7)
  - `tradition_id`: UUID, FK -> `craft_traditions(id)`, Not Null
  - `user_id`: UUID, FK -> `users(id)`, Unique, Nullable
  - `full_name`: VARCHAR(255), Not Null
  - `bio`: TEXT, Nullable
  - `years_of_experience`: INTEGER, Nullable
  - `created_at`, `updated_at`: TIMESTAMPTZ
- **`tools`**: Reusable global tool catalog decoupled from contextual use.
  - `id`: UUID (Primary Key, UUIDv7)
  - `tradition_id`: UUID, FK -> `craft_traditions(id)`, Not Null
  - `name_original`: VARCHAR(255), Not Null (Original vernacular name)
  - `name_normalized_en`: VARCHAR(255), Nullable
  - `description`: TEXT, Nullable
  - `created_at`, `updated_at`: TIMESTAMPTZ
- **`tool_usages`**: Contextual usage of tools within craft techniques.
  - `id`: UUID (Primary Key, UUIDv7)
  - `tool_id`: UUID, FK -> `tools(id)`, Not Null
  - `material_id`: UUID, FK -> `materials(id)`, Nullable
  - `context_description`: TEXT, Not Null
  - `technique_or_handling`: TEXT, Nullable
  - `created_at`, `updated_at`: TIMESTAMPTZ
- **`materials`**: Reusable global material catalog decoupled from contextual use.
  - `id`: UUID (Primary Key, UUIDv7)
  - `tradition_id`: UUID, FK -> `craft_traditions(id)`, Not Null
  - `name_original`: VARCHAR(255), Not Null
  - `name_normalized_en`: VARCHAR(255), Nullable
  - `material_type`: VARCHAR(100), Not Null (`NATURAL_DYE`, `BINDER`, `FABRIC`, `MORDANT`, `MINERAL`, etc.)
  - `description`: TEXT, Nullable
  - `created_at`, `updated_at`: TIMESTAMPTZ
- **`material_usages`**: Contextual usage, preparation, and proportions of materials.
  - `id`: UUID (Primary Key, UUIDv7)
  - `material_id`: UUID, FK -> `materials(id)`, Not Null
  - `tool_id`: UUID, FK -> `tools(id)`, Nullable
  - `context_description`: TEXT, Not Null
  - `proportions_or_preparation`: TEXT, Nullable
  - `created_at`, `updated_at`: TIMESTAMPTZ

### 3. Media & Transcripts Domain
- **`master_media_assets`**: Immutable master media stored in S3/MinIO WORM vault.
  - `id`: UUID (Primary Key, UUIDv7)
  - `artisan_id`: UUID, FK -> `artisan_profiles(id)`, Not Null
  - `tradition_id`: UUID, FK -> `craft_traditions(id)`, Not Null
  - `s3_key`: VARCHAR(1024), Unique, Not Null
  - `sha256_hash`: VARCHAR(64), Unique, Not Null
  - `media_type`: VARCHAR(50), Not Null (`VIDEO`, `AUDIO`, `IMAGE`)
  - `duration_ms`: INTEGER, Nullable (Null for static images)
  - `width`: INTEGER, Nullable
  - `height`: INTEGER, Nullable
  - `created_at`, `updated_at`: TIMESTAMPTZ
- **`media_segments`**: Temporal segments of master media.
  - `id`: UUID (Primary Key, UUIDv7)
  - `master_media_id`: UUID, FK -> `master_media_assets(id)`, Not Null
  - `start_ms`: INTEGER, Not Null, Check `start_ms >= 0`
  - `end_ms`: INTEGER, Not Null, Check `end_ms >= start_ms`
  - `segment_label`: VARCHAR(255), Nullable
  - `created_at`, `updated_at`: TIMESTAMPTZ
  - Composite Unique: `uq_media_segments_id_master_media` on `(id, master_media_id)`
- **`transcripts`**: Timestamped vernacular and English translations.
  - `id`: UUID (Primary Key, UUIDv7)
  - `master_media_id`: UUID, FK -> `master_media_assets(id)`, Not Null
  - `media_segment_id`: UUID, FK -> `media_segments(id)`, Nullable
  - `start_ms`: INTEGER, Nullable
  - `end_ms`: INTEGER, Nullable
  - `text_vernacular`: TEXT, Not Null
  - `text_english`: TEXT, Nullable
  - `language_code`: VARCHAR(10), Not Null (`ta`, `te`, etc.)
  - `is_verified`: BOOLEAN, Default False
  - `created_at`, `updated_at`: TIMESTAMPTZ
  - Composite Unique: `uq_transcripts_id_master_media` on `(id, master_media_id)`
- **`keyframes`**: Visual frames and spatial bounding boxes.
  - `id`: UUID (Primary Key, UUIDv7)
  - `master_media_id`: UUID, FK -> `master_media_assets(id)`, Not Null
  - `media_segment_id`: UUID, FK -> `media_segments(id)`, Nullable
  - `timestamp_ms`: INTEGER, Nullable
  - `s3_key`: VARCHAR(1024), Not Null
  - `box_x`, `box_y`, `box_w`, `box_h`: FLOAT, Nullable
  - `created_at`, `updated_at`: TIMESTAMPTZ
  - Composite Unique: `uq_keyframes_id_master_media` on `(id, master_media_id)`

### 4. Knowledge & Lineage Domain
- **`claim_lineages`**: Stable identifier for conceptual craft assertions over time.
  - `id`: UUID (Primary Key, UUIDv7)
  - `tradition_id`: UUID, FK -> `craft_traditions(id)`, Not Null
  - `created_by_artisan_id`: UUID, FK -> `artisan_profiles(id)`, Not Null
  - `topic_code`: VARCHAR(100), Not Null
  - `created_at`, `updated_at`: TIMESTAMPTZ
- **`knowledge_claims`**: Atomic units of documented tacit craft knowledge.
  - `id`: UUID (Primary Key, UUIDv7)
  - `lineage_id`: UUID, FK -> `claim_lineages(id)`, Not Null
  - `artisan_id`: UUID, FK -> `artisan_profiles(id)`, Not Null
  - `tradition_id`: UUID, FK -> `craft_traditions(id)`, Not Null
  - `claim_type`: VARCHAR(50), Not Null (`TECHNIQUE`, `MATERIAL_PREP`, `TACIT_CUE`, `TIMING`, `WARNING`, `SPIRITUAL_CONTEXT`)
  - `assertion_original`: TEXT, Not Null (Original vernacular)
  - `assertion_normalized_en`: TEXT, Nullable
  - `status`: VARCHAR(50), Not Null (`CANDIDATE`, `CURATOR_VERIFIED`, `ARTISAN_APPROVED`, `REJECTED`)
  - `created_at`, `updated_at`: TIMESTAMPTZ
- **`claim_versions`**: Version history and draft tracking.
  - `id`: UUID (Primary Key, UUIDv7)
  - `claim_id`: UUID, FK -> `knowledge_claims(id)`, Not Null
  - `lineage_id`: UUID, FK -> `claim_lineages(id)`, Not Null
  - `version_number`: INTEGER, Not Null
  - `is_latest_version`: BOOLEAN, Not Null
  - `is_current_approved_version`: BOOLEAN, Not Null
  - `assertion_snapshot`: TEXT, Not Null
  - `change_summary`: TEXT, Nullable
  - `created_at`, `updated_at`: TIMESTAMPTZ
  - Unique Constraint: `(claim_id, version_number)`
  - Partial Unique Index 1: `uq_claim_lineage_latest_version` on `(lineage_id)` WHERE `is_latest_version = TRUE`
  - Partial Unique Index 2: `uq_claim_lineage_current_approved` on `(lineage_id)` WHERE `is_current_approved_version = TRUE`
- **`claim_evidence_anchors`**: Concrete grounding links to media evidence.
  - `id`: UUID (Primary Key, UUIDv7)
  - `claim_id`: UUID, FK -> `knowledge_claims(id)`, Not Null
  - `master_media_id`: UUID, FK -> `master_media_assets(id)`, Not Null
  - `media_segment_id`: UUID, Nullable
  - `transcript_id`: UUID, Nullable
  - `keyframe_id`: UUID, Nullable
  - `confidence_score`: FLOAT, Nullable
  - `created_at`, `updated_at`: TIMESTAMPTZ
  - Composite FK 1: `(media_segment_id, master_media_id) -> media_segments(id, master_media_id)`
  - Composite FK 2: `(transcript_id, master_media_id) -> transcripts(id, master_media_id)`
  - Composite FK 3: `(keyframe_id, master_media_id) -> keyframes(id, master_media_id)`
  - Check Constraint: `media_segment_id IS NOT NULL OR transcript_id IS NOT NULL OR keyframe_id IS NOT NULL`
- **`claim_relationships`**: Relational edges representing multi-artisan divergence/corroboration.
  - `id`: UUID (Primary Key, UUIDv7)
  - `source_claim_id`: UUID, FK -> `knowledge_claims(id)`, Not Null
  - `target_claim_id`: UUID, FK -> `knowledge_claims(id)`, Not Null
  - `relationship_type`: VARCHAR(50), Not Null (`CORROBORATES`, `VARIES_FROM`, `CONTRADICTS`)
  - `description`: TEXT, Nullable
  - `created_at`, `updated_at`: TIMESTAMPTZ
  - Relational Self-Edge Check: `chk_no_self_relationship` (`source_claim_id != target_claim_id`)
  - Unique Constraint: `(source_claim_id, target_claim_id, relationship_type)`

### 5. Embeddings Domain
- **`embedding_models`**: Registry enforcing model-dimension integrity.
  - `id`: UUID (Primary Key, UUIDv7)
  - `model_name`: VARCHAR(255), Unique, Not Null
  - `provider`: VARCHAR(100), Not Null
  - `dimension`: INTEGER, Not Null
  - `created_at`: TIMESTAMPTZ
  - Composite Unique: `uq_embedding_models_id_dimension` on `(id, dimension)`
- **`claim_embeddings_1024`**: 1024-dimensional dense vectors.
  - `id`: UUID (Primary Key, UUIDv7)
  - `claim_id`: UUID, FK -> `knowledge_claims(id)`, Not Null
  - `model_id`: UUID, Not Null
  - `expected_dimensions`: INTEGER, Not Null, Check `expected_dimensions = 1024`
  - `embedding`: `vector(1024)`, Not Null
  - `created_at`: TIMESTAMPTZ
  - Composite FK: `(model_id, expected_dimensions) -> embedding_models(id, dimension)`
  - Unique Constraint: `(claim_id, model_id)`
- **`claim_embeddings_1536`**: 1536-dimensional dense vectors.
  - `id`: UUID (Primary Key, UUIDv7)
  - `claim_id`: UUID, FK -> `knowledge_claims(id)`, Not Null
  - `model_id`: UUID, Not Null
  - `expected_dimensions`: INTEGER, Not Null, Check `expected_dimensions = 1536`
  - `embedding`: `vector(1536)`, Not Null
  - `created_at`: TIMESTAMPTZ
  - Composite FK: `(model_id, expected_dimensions) -> embedding_models(id, dimension)`
  - Unique Constraint: `(claim_id, model_id)`

### 6. Governance & Auditing Domain
- **`consent_deeds`**: Artisan consent deeds governing access and processing rights.
  - `id`: UUID (Primary Key, UUIDv7)
  - `artisan_id`: UUID, FK -> `artisan_profiles(id)`, Not Null
  - `media_asset_id`: UUID, FK -> `master_media_assets(id)`, Nullable
  - `claim_id`: UUID, FK -> `knowledge_claims(id)`, Nullable
  - `access_scope`: VARCHAR(50), Not Null (`PUBLIC`, `RESEARCH_ONLY`, `RESTRICTED_COMMUNITY`)
  - `usage_rights`: VARCHAR(50), Not Null (`EDUCATIONAL_NON_COMMERCIAL`, `ALL_RIGHTS_RESERVED`, `CUSTOM_TERMS`)
  - `allows_ai_processing`: BOOLEAN, Not Null
  - `allows_evaluation_use`: BOOLEAN, Not Null
  - `terms_text`: TEXT, Nullable
  - `is_revoked`: BOOLEAN, Default False
  - `revoked_at`: TIMESTAMPTZ, Nullable
  - `created_at`, `updated_at`: TIMESTAMPTZ
- **`review_events`**: Epistemic review workflow log.
  - `id`: UUID (Primary Key, UUIDv7)
  - `claim_id`: UUID, FK -> `knowledge_claims(id)`, Not Null
  - `reviewer_id`: UUID, FK -> `users(id)`, Not Null
  - `reviewer_role`: VARCHAR(50), Not Null (`ARTISAN`, `CURATOR`, `ADMIN`)
  - `action`: VARCHAR(50), Not Null (`APPROVE`, `REJECT`, `REQUEST_CHANGES`, `VERIFY`)
  - `commentary`: TEXT, Nullable
  - `previous_status`: VARCHAR(50), Not Null
  - `new_status`: VARCHAR(50), Not Null
  - `created_at`: TIMESTAMPTZ
- **`governance_audit_log`**: Append-only immutable compliance audit trail.
  - `id`: UUID (Primary Key, UUIDv7)
  - `actor_id`: UUID, FK -> `users(id)`, Nullable
  - `action_type`: VARCHAR(100), Not Null
  - `resource_type`: VARCHAR(100), Not Null
  - `resource_id`: UUID, Nullable
  - `details`: TEXT, Nullable
  - `created_at`: TIMESTAMPTZ

---

## Migration & ORM Parity Verification

The schema defined above matches 1:1 with:
1. **Alembic Baseline Migration**: `backend/alembic/versions/e72f51cfd2db_phase_3_schema_baseline.py`
2. **SQLAlchemy 2.0 ORM Registry**: `backend/app/db/models/` (`Base.metadata.tables.keys()`, count: 22)
3. **Live PostgreSQL Verification**: Verified across 22 tables in public schema with pgvector and extension tests.
