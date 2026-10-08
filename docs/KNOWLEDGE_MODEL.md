# KAIVINAI — PHASE 2: KNOWLEDGE ARCHITECTURE (KNOWLEDGE_MODEL.md)
## Authoritative Epistemic & Knowledge Representation Specification

---

## Executive Summary & Core Epistemic Philosophy

This document defines the authoritative knowledge representation and epistemic architecture for **Kaivinai** as locked in Phase 2.

### Core Invariants
1. **ARTISAN = SOURCE OF TRUTH**: Craftspeople are the sole primary authority on craft techniques, tacit cues, timings, warnings, and local terminology.
2. **AI = SUPPORTING INTELLIGENCE**: AI extraction, indexing, and assistance models possess zero autonomous authority to invent, generalize, or alter craft traditions.
3. **EVIDENCE = BASIS FOR CLAIMS**: Every canonical knowledge assertion must ground directly in verifiable primary media evidence (temporal video/audio segments, keyframe bounding boxes, or verified vernacular transcripts).
4. **NO ARTIFICIAL CONSENSUS COLLAPSE**: Divergences in practice between different master artisans or regional lineages are preserved via explicit relational edges (`VARIES_FROM`, `CONTRADICTS`), never averaged or flattened into synthetic universal guidelines.

---

## Knowledge Hierarchy & Structural Representation

Craft knowledge is represented as a structured hierarchy rather than flat, unstructured text chunks:

```
Craft
  └── Tradition (e.g., Sikalnayakanpet Kalamkari)
        └── Artisan (Knowledge Holder & Provenance Anchor)
              └── Technique (e.g., Kalam Line Drawing, Mordanting)
                    └── Process (Sequential stages from raw cotton to finished fabric)
                          └── ProcessStep (Individual procedural operations)
                                └── KnowledgeClaim (Atomic attributed unit of knowledge)
```

---

## Global Catalogs vs. Localized Contextual Usages

To enable cross-tradition research while faithfully preserving localized craft practices, the architecture strictly decouples reusable catalogs from contextual usage:

### 1. Reusable Global Catalogs
- **`Tool` (`tools`)**: Represents the physical instrument concept (e.g., Kalam bamboo pen, wooden printing block, copper dye vessel). Identified by vernacular name, normalized English term, and general description.
- **`Material` (`materials`)**: Represents the raw material concept (e.g., Myrobalan nuts, alum mordant, fermented iron jaggery dye, unbleached cotton). Categorized by material type and vernacular terminology.

### 2. Contextual Usages
- **`ToolUsage` (`tool_usages`)**: Captures how a specific tool is handled, held, angled, or applied within a specific craft tradition, step, or material pairing (e.g., *"Holding bamboo pen at 45-degree angle while squeezing wool reservoir onto milk-treated cotton"*).
- **`MaterialUsage` (`material_usages`)**: Captures specific recipes, proportions, boiling times, fermentation durations, and preparation baths within a specific craft tradition (e.g., *"Crushed powdered myrobalan nuts boiled with buffalo milk in 3:1 ratio to prevent bleeding"*).

---

## Knowledge Claims & Versioning Semantics

### Atomic Unit of Knowledge: `KnowledgeClaim` (`knowledge_claims`)
- A `KnowledgeClaim` is not a universal truth assertion; it is a **specific, attributed statement of technique, cue, timing, or warning** made by an identified artisan or curator.
- Types: `TECHNIQUE`, `MATERIAL_PREP`, `TACIT_CUE`, `TIMING`, `WARNING`, `SPIRITUAL_CONTEXT`.
- Review Status: `CANDIDATE` $\rightarrow$ `CURATOR_VERIFIED` (optional) $\rightarrow$ `ARTISAN_APPROVED` (canonical) or `REJECTED`.

### Lineage & Version Integrity
Claims evolve over time through editing, refinement, and review. To maintain epistemic continuity:
- **`ClaimLineage` (`claim_lineages`)**: Persistent conceptual identity for a claim topic across versions and edits.
- **`ClaimVersion` (`claim_versions`)**: Snapshot of claim assertions and changes.
  - `is_latest_version`: Flags the newest draft version created by an editor or contributor. Enforced at the database level by partial unique index `uq_claim_lineage_latest_version` on `(lineage_id)` WHERE `is_latest_version = TRUE`.
  - `is_current_approved_version`: Flags the single active canonical approved version accessible to learners. Enforced at the database level by partial unique index `uq_claim_lineage_current_approved` on `(lineage_id)` WHERE `is_current_approved_version = TRUE`.

---

## Claim Relationships & Relational Structure

Multi-artisan perspectives and technique variations are modeled relationally through `ClaimRelationship` (`claim_relationships`):
- **Relationship Types**:
  - `CORROBORATES`: Multiple artisans or traditions attest to the identical technique or cue.
  - `VARIES_FROM`: Legitimate variations in timing, ingredients, or handling across artisans or regions.
  - `CONTRADICTS`: Direct contradictions between claims, preserved for epistemic transparency.
- **Relational Integrity Invariants**:
  - **Self-Edge Constraint**: Enforced by check constraint `chk_no_self_relationship` (`source_claim_id != target_claim_id`), prohibiting direct self-referential edges.
  - **Relational PostgreSQL Foundation**: Realized purely through relational foreign keys in PostgreSQL 16; no graph-database infrastructure required.

---

## Evidence Grounding & Anchoring

Canonical claims require primary evidence anchors via `ClaimEvidenceAnchor` (`claim_evidence_anchors`):
- **Master Media Anchor**: Linked to immutable master assets in `master_media_assets`.
- **Composite Foreign Keys**: Anchors enforce composite foreign keys ensuring `media_segment_id`, `transcript_id`, and `keyframe_id` strictly belong to the matching `master_media_id`.
- **Target Completeness**: Check constraint ensures at least one concrete target (segment, transcript span, or keyframe bounding box) is present.

---

## Multilingual Primacy

Original artisan vernacular (Tamil, Telugu, etc.) is the canonical source evidence:
- Primary vernacular terms and assertions are stored in native script.
- ISO 15919 transliteration and normalized English functional glosses provide parallel access without displacing the source idiom.

---

## Relational Schema Realization (22 Tables)

The epistemic and knowledge model specified in this document maps directly to the 22-table Phase 3 relational schema defined in [docs/DATA_MODEL.md](file:///c:/Users/KIIT/Downloads/Kaivinai/docs/DATA_MODEL.md) and codified in [docs/DECISIONS.md](file:///c:/Users/KIIT/Downloads/Kaivinai/docs/DECISIONS.md).
