# KAIVINAI — PHASE 9: MODEL STRATEGY & SELECTION ARCHITECTURE
## Authoritative Architecture Specification (Locked)

---

## Executive Summary & Architectural Mandate

The central architectural principle of Phase 9 is:
> **"Architecture defines the required AI capabilities. Evaluation determines which model or provider currently fills each capability."**

Kaivinai is designed to preserve and transmit endangered, tacit traditional craft knowledge—grounded in real-world craft traditions such as Sikalnayakanpet Kalamkari. In this domain, superficial fluency without evidence is classified as a critical system failure. 

A model cannot be selected merely because it is currently popular, boasts state-of-the-art scores on generic public NLP benchmarks (such as MMLU, GSM8K, or standard BLEU), or claims universal reasoning capabilities. Generalist models pre-trained on generic web corpora routinely exhibit severe failure modes in specialized cultural domains: they hallucinate plausible-sounding techniques, collapse dialectal and vernacular variations into generic summaries, mistranslate native craft terminology into generic industrial equivalents, and fabricate steps not present in the master evidence.

Phase 9 establishes the architectural framework that governs how Kaivinai **defines capability contracts, abstracts providers, evaluates candidates through Phase 8 benchmarks, promotes models to production, operates them reliably, observes their behavior, handles failures gracefully, and replaces them over time without destabilizing the system**.

```
  ┌────────────────────────────────────────────────────────────────────────┐
  │                   KAIVINAI APPLICATION CORE                            │
  │  (Next.js Presentation ── FastAPI Orchestration ── PostgreSQL System)  │
  └──────────────────────────────────┬─────────────────────────────────────┘
                                     │
                                     ▼
  ┌────────────────────────────────────────────────────────────────────────┐
  │                 ABSTRACT CAPABILITY INTERFACES                         │
  │  (SpeechToText, Embeddings, Reranking, VLM, Extraction, Generation,    │
  │   Translation, Transliteration, Grounding Validation, Routing)         │
  └──────────────────┬───────────────────────────────┬─────────────────────┘
                     │                               │
                     ▼                               ▼
  ┌────────────────────────────────────┐ ┌─────────────────────────────────┐
  │       PROVIDER ADAPTER LAYER       │ │    PHASE 8 EVALUATION GATE      │
  │  • Managed Foundation Model APIs   │ │  • Gold Human/Domain Datasets   │
  │  • Self-Hosted / Local Open Models │ │  • Empirical Metric Suites      │
  │  • Hybrid Fallback & Redundancy    │ │  • Regression Review Firewall   │
  └────────────────────────────────────┘ └─────────────────────────────────┘
                     │                               │
                     └───────────────┬───────────────┘
                                     ▼
  ┌────────────────────────────────────────────────────────────────────────┐
  │                   MODEL LIFECYCLE & GOVERNANCE                         │
  │  • Decoupled Multi-Dimensional Provenance Recording                    │
  │  • Scope-Aware Privacy & Artisan Consent Enforcement                   │
  │  • Non-Destructive Model Replacement & Instant Rollback                │
  └────────────────────────────────────────────────────────────────────────┘
```

The system ensures that **models are swappable components behind durable interfaces**. Replacing a model should not require changes to canonical knowledge, database schema, or capability-level application architecture. Provider-specific changes remain isolated behind capability adapters.

---

## Section 1 — Model Strategy Principles

### 1.1 Core Architectural Principles
Kaivinai enforces seventeen non-negotiable principles governing AI model strategy:

1. **Capability-First Decoupling**: The application code depends exclusively on abstract capability contracts (`SpeechToTextProvider`, `EmbeddingProvider`, `GroundedGenerationProvider`, `GroundingValidatorProvider`). It never binds directly to vendor SDKs, proprietary client libraries, or model-specific endpoints.
2. **Evaluation-Driven Selection**: No model is promoted to production based on vendor claims, public leaderboards, or developer intuition. Selection is adjudicated strictly by empirical performance on Phase 8 Kaivinai-specific benchmark datasets.
3. **Provider Agnosticism**: The architecture treats all model providers (managed cloud APIs, hosted open-source endpoints, self-hosted local weights) as interchangeable execution backends behind normalized adapters.
4. **Frictionless Model Replaceability**: Swapping any model (e.g., replacing an ASR engine or upgrading a generation model) is an operational configuration change accompanied by a Phase 8 evaluation record. It must never require modifying application routing or database schemas.
5. **Evidence and Provenance Invariance**: A model cannot alter or detach the provenance of canonical evidence. Ingested claims, search hits, and generated responses must preserve unalterable links to original master media and artisan attribution.
6. **Reproducibility & Provenance Guarantee**: Every model inference must be fully auditable through decoupled provenance dimensions: model identity/version, pipeline identity/version, configuration identity/version, prompt/template identity/version, input/media identity, retrieval/index identity (where applicable), evaluation dataset identity (for evaluation runs), and experiment/run identity. These dimensions are distinct and must never be collapsed. Sufficient metadata must always exist to reproduce or audit an AI result.
7. **Multilingual Primacy**: Models must handle Tamil, English, and code-mixed Tanglish as first-class citizens. Models that erase native vernacular terminology (`கருங்காலி`, `கலம்`, `சாயம்`) or force English homogenization are disqualified.
8. **Multimodal Grounding**: Models operating on craft processes must respect cross-modal physical realities—correlating spoken artisan instruction with spatial and temporal visual actions in the master video.
9. **Scope-Aware Privacy and Consent Eligibility**: A provider/model execution path is eligible only when its data handling, retention, training use, human review, residency, and other relevant policies are compatible with the applicable consent and usage scope. A provider is disqualified for a particular execution path when its policies conflict with the applicable rights. Provider eligibility is not universally identical for every data class, preserving the Phase 5 distinction between access rights and usage rights.
10. **Cost and Latency Awareness Without Compromising Correctness**: Latency and operational cost are critical engineering factors, but they are evaluated strictly *after* evidence correctness and grounding requirements are satisfied.
11. **Permissive and Unencumbered Licensing**: All production models (open weights or commercial APIs) must have unambiguous commercial usage rights without toxic copyleft or restrictive behavioral riders that threaten platform independence.
12. **Graceful Degradation with Fail-Safe Abstention**: If a model fails or degrades, the system must fall back to a safe secondary path, return a partial answer, or abstain cleanly. A degraded model must never gain authority to produce unverified claims.
13. **Strict Separation of Experimental and Production Environments**: Experimental models run exclusively in isolated Phase 8 benchmarking harnesses and offline evaluation pipelines. They never touch live learner traffic without formal governance promotion.
14. **No Autonomous Authoritative Knowledge**: Model outputs are strictly derived artifacts (`CandidateClaim`, `DraftResponse`). They possess zero epistemic authority until validated and approved by human artisans and domain reviewers.
15. **Variation Preservation Over Artificial Consensus**: Models must never synthesize a false compromise when artisans differ (`VARIES_FROM`). Multi-artisan differences must be explicitly preserved.
16. **No Arbitrary Universal Thresholds**: No universal numerical score (e.g., "all models must achieve 95%") is locked into the architecture. Thresholds are empirical baselines established within Phase 8 benchmark suites.
17. **No Premature Model Lock-In**: No specific model weights or API versions are declared permanent. The platform anticipates continuous evolution of foundation models.

### 1.2 Four-Tier Decision Taxonomy
To prevent category errors during engineering discussions, Kaivinai strictly enforces four distinct tiers of decisions:

```
┌──────────────────────────────────────────────────────────────────────────────────┐
│ 1. ARCHITECTURE DECISION (Invariant)                                             │
│    "What capability does the system require?"                                    │
│    Includes: capability contracts, provider abstraction, provenance requirements,│
│    evaluation-driven promotion, governance boundaries, fallback safety,          │
│    authorization/consent enforcement, and model replaceability.                  │
├──────────────────────────────────────────────────────────────────────────────────┤
│ 2. MODEL SELECTION DECISION (Empirical / Evaluated via Phase 8)                  │
│    "Which candidate model currently performs best for that capability?"          │
│    Includes: specific model candidates, routing, cascades, specialist vs.       │
│    generalist allocation, model combinations, embedding representation, ASR      │
│    selection, VLM selection, generation model selection, and validator          │
│    implementation.                                                               │
├──────────────────────────────────────────────────────────────────────────────────┤
│ 3. CONFIGURATION DECISION (Operational / Environment)                            │
│    "How is the selected candidate operated?"                                     │
│    Includes: decoding parameters (temperature, top-p), concurrency, timeout,     │
│    retry, candidate pool sizes, and operational limits.                          │
├──────────────────────────────────────────────────────────────────────────────────┤
│ 4. PROVIDER-SPECIFIC IMPLEMENTATION DETAIL (Adapter Internal)                    │
│    "How does a particular provider expose the capability?"                       │
│    Includes: provider SDK details, tokenizer requirements, API-specific          │
│    multimodal formatting, model-specific structured output mechanisms, and       │
│    model-specific safety controls.                                               │
└──────────────────────────────────────────────────────────────────────────────────┘
```

---

## Section 2 — AI Capability Inventory

Kaivinai organizes its AI requirements into an exhaustive inventory of eleven distinct functional capabilities.

```
                  ┌─────────────────────────────────────────────────────────┐
                  │                 AI CAPABILITY INVENTORY                 │
                  └────────────────────────────┬────────────────────────────┘
                                               │
         ┌─────────────────────────┬───────────┴───────────┬─────────────────────────┐
         ▼                         ▼                       ▼                         ▼
   [ INGESTION ]            [ RETRIEVAL ]            [ GENERATION ]            [ VALIDATION ]
   • ASR (Tamil/Mixed)      • Embeddings (Text/MM)   • Grounded Generation     • Proposition Extraction
   • Language ID            • Cross-Lingual Search   • Multilingual Synthesis  • Entailment Checking
   • Multimodal Extraction  • Late Reranking         • Procedural Explanation  • Contradiction Detection
   • Keyframe / Action VLM                           • Guided Abstention       • Policy / Safety Check
```

### Capability A: Speech Recognition (ASR)
- **Primary Tasks**: Transcribe spoken artisan speech into time-aligned native text.
- **Specific Requirements**:
  - High-fidelity Tamil speech recognition across rural dialects (e.g., Thanjavur / Sikalnayakanpet spoken vernacular).
  - Robust recognition of English and code-mixed speech (Tanglish / Indian English).
  - Accurate millisecond-level word and segment timestamps to anchor textual claims directly to master audio.
  - Robustness to physical craft environments (ambient background noise: wood carving taps, boiling dye vats, fabric washing).
  - Exact preservation of specialized vernacular craft terminology without phonetic flattening.

### Capability B: Language Identification (LID)
- **Primary Tasks**: Detect language and script composition of incoming text, spoken audio, and learner queries.
- **Specific Requirements**:
  - Classify inputs into native Tamil script, English, Romanized Tamil (Tanglish), or mixed-script utterances.
  - Identify code-switching boundaries within multi-sentence utterances.
  - Provide an extensible framework for future Indian languages (Telugu, Kannada, Hindi) without architectural changes.

### Capability C: Semantic Embeddings
- **Primary Tasks**: Project text passages, queries, and multimodal evidence into dense vector spaces for approximate nearest neighbor search via `pgvector`.
- **Specific Requirements**:
  - KnowledgeClaim representation: Project atomic craft propositions into dense vectors.
  - Evidence/Context representation: Project contextual transcript chunks and claim descriptions into dense vectors.
  - Query representation: Map learner queries (Tamil, English, Tanglish) into the shared retrieval space.
  - Cross-lingual retrieval: Support cross-language query-to-evidence matching (e.g., English query finding Tamil-origin claims).
  - Terminology sensitivity: Preserve geometric separation between distinct craft materials and techniques.

### Capability D: Reranking
- **Primary Tasks**: Re-score and re-order candidate evidence bundles returned by initial hybrid retrieval (dense vector + PostgreSQL FTS).
- **Specific Requirements**:
  - Fine-grained cross-attention between learner query and hydrated claim/evidence text.
  - Multilingual and cross-lingual relevance scoring.
  - Contextual sensitivity to negative constraints, conditions, and warnings (e.g., "do not boil before washing").
  - High precision at top ranks ($K=3$ to $K=5$) within low latency budgets.

### Capability E: Multimodal / Vision (VLM / CV)
- **Primary Tasks**: Interpret visual evidence from master video recordings and static images.
- **Specific Requirements**:
  - Craft action understanding: Identify physical motor movements (e.g., drawing with a *kalam*, dipping cloth in milk solution).
  - Tool and material identification: Recognize specific craft instruments (*kalam*, bamboo pen, goat hair brush) and raw materials (*myrobalan* nut, iron mordant, alum).
  - Process-step state verification: Detect visual transformations in work-in-progress materials (e.g., cloth color shifting from pale yellow to deep black after mordant application).
  - Static image evidence analysis: Understand high-resolution macro photographs of fabric weave, dye saturation, and line sharpness.
  - Cross-modal temporal correlation: Correlate spoken artisan narration with concurrent physical actions.

### Capability F: Multimodal Knowledge Extraction
- **Primary Tasks**: Assist human reviewers during Phase 4 ingestion by parsing master audiovisual streams into candidate atomic `KnowledgeClaim` structures.
- **Specific Requirements**:
  - Propose atomic candidate claims bounded by exact video/audio timestamp anchors.
  - Identify and extract explicit attributes: materials, tools, steps, environmental conditions, causal reasons, explicit warnings, and artisan-specific variations.
  - Retain verbatim artisan quotes and preserve artisan attribution.
  - Produce strictly structured, schema-compliant JSON outputs.

### Capability G: Translation
- **Primary Tasks**: Translate learner queries, craft summaries, and interface representations between Tamil and English.
- **Specific Requirements**:
  - Bi-directional fidelity: Tamil $\leftrightarrow$ English.
  - Strict preservation of the 9 core proposition dimensions established in Phase 7: scope, modality, attribution, negation, quantity, temporal sequence, conditions, uncertainty, and variation.
  - Terminology non-translation: Retain registered vernacular craft terms in native script/transliteration; never replace with generic English words.

### Capability H: Transliteration
- **Primary Tasks**: Generate and normalize phonetic representations of Tamil craft terminology.
- **Specific Requirements**:
  - Produce formal scholarly transliteration (ISO 15919) for archival documentation.
  - Produce learner-friendly phonetic transliteration for intuitive search and reading.
  - Resolve candidate phonetic query aliases into canonical vernacular entity terms.

### Capability I: Grounded Generation
- **Primary Tasks**: Synthesize natural-language, pedagogically sound answers to learner queries, strictly bounded by authorized, retrieved evidence.
- **Specific Requirements**:
  - Proposition-level grounding: Every substantive sentence must cite an authorized `RetrievedEvidenceBundle`.
  - Multi-artisan variation awareness: Explicitly highlight differences when multiple traditions or artisans diverge.
  - First-class abstention: Cleanly refuse to answer or provide an explicit partial answer when evidence is absent, insufficient, or ambiguous.
  - Vernacular preservation: Seamlessly integrate native terminology with contextual glosses.

### Capability J: Grounding Validation
- **Primary Tasks**: Provide an independent verification gate before any generated response reaches a learner.
- **Specific Requirements**:
  - Proposition decomposition: Deconstruct candidate responses into discrete, testable propositions.
  - Entailment classification: Classify each proposition as `ENTAILED`, `CONTRADICTED`, or `UNSUPPORTED` against provided evidence text and visual anchors.
  - Citation precision check: Verify that attached citations physically support the claims made.
  - Policy enforcement: Ensure complete adherence to safety, cultural sensitivity, and authorization boundaries.

### Capability K: Optional Future Capabilities (Architectural Boundary)
- **Visual Attempt Analysis**: Automated comparison of learner-submitted photographs of craft attempts against master reference images.
- **Physical Gesture / Posture Feedback**: Real-time video analysis of learner tool grip (*kalam* holding technique).
- **Pronunciation Assistance**: Audio evaluation of learner attempts to pronounce native craft terms.
- *Architectural Status*: Explicitly deferred. No infrastructure, model commitments, or database changes are introduced for Capability K.

### 2.1 Model Consolidation vs. Separation Analysis
Kaivinai evaluates where single multi-task models are advantageous versus where strict physical model separation is architecturally mandatory:

```
┌──────────────────────────────────────┬─────────────────────────────────────────────────────────┐
│ CAPABILITY COUPLING                  │ ARCHITECTURAL DETERMINATION                             │
├──────────────────────────────────────┼─────────────────────────────────────────────────────────┤
│ Generation + Validation              │ INDEPENDENT VALIDATION PATH (MANDATORY). The            │
│                                      │ generator must never be the sole authority for          │
│                                      │ validating its own output. Deterministic validators     │
│                                      │ or independent models are used based on risk.           │
│                                      │ Physical infrastructure separation is not required.     │
├──────────────────────────────────────┼─────────────────────────────────────────────────────────┤
│ Ingestion VLM + Extraction           │ CONSOLIDATION PERMISSIBLE. A high-parameter multimodal   │
│                                      │ model can simultaneously analyze frames, transcribe     │
│                                      │ speech, and propose atomic KnowledgeClaim candidates.   │
├──────────────────────────────────────┼─────────────────────────────────────────────────────────┤
│ Dense Embeddings vs. Generation      │ SEPARATE (MANDATORY). Embeddings require dedicated,     │
│                                      │ fixed-dimension projection models optimized for         │
│                                      │ pgvector indexing and low-latency ANN search.           │
├──────────────────────────────────────┼─────────────────────────────────────────────────────────┤
│ Translation vs. Generation           │ MODULAR SEPARATION PREFERRED. Generation synthesizes    │
│                                      │ grounded answers; translation can be handled via        │
│                                      │ specialized bilingual models or validated generators.   │
├──────────────────────────────────────┼─────────────────────────────────────────────────────────┤
│ Reranking vs. Initial Retrieval      │ SEPARATE (MANDATORY). Two-stage retrieval decouples     │
│                                      │ fast candidate recall from deep cross-attention.        │
└──────────────────────────────────────┴─────────────────────────────────────────────────────────┘
```

---

## Section 3 — Capability Interfaces

To ensure complete model independence, Kaivinai defines formal conceptual contracts for every capability. The application depends solely on these contracts.

```
       ┌────────────────────────────────────────────────────────┐
       │             TYPED CAPABILITY CONTRACT                  │
       │                                                        │
       │  • Input Contract (Payload, Modality, Language, Scope) │
       │  • Output Contract (Structured Data, Provenance, Spans)│
       │  • Decoupled Provenance Dimensions Metadata            │
       │  • Error & Failure Semantics (Timeouts, Fallbacks)     │
       └───────────────────────────┬────────────────────────────┘
                                   │
                                   ▼
       ┌────────────────────────────────────────────────────────┐
       │             PROVIDER ADAPTER BOUNDARY                  │
       │                                                        │
       │  • Translates contract to provider-specific schema     │
       │  • Executes API call or local model forward pass       │
       │  • Normalizes raw response into Output Contract        │
       │  • Captures provider latency and token telemetry       │
       └────────────────────────────────────────────────────────┘
```

### 3.1 Common Execution Trace Metadata
Every capability invocation returns standardized provenance metadata across decoupled dimensions:
```python
# Conceptual Execution Metadata Contract (Language-Agnostic Interface)
ExecutionTraceMetadata = {
    "trace_id": str,                  # Globally unique execution UUID
    "capability": str,                # e.g., "GROUNDED_GENERATION", "SPEECH_TO_TEXT"
    "provider_id": str,              # Provider identifier (adapter name)
    "model_id": str,                 # Model identifier
    "model_version": str,            # Exact immutable model checkpoint or API version
    "pipeline_version": str,         # Software commit/release version of Kaivinai
    "config_version": str,           # Identifier of operational hyperparameter set
    "prompt_template_version": str,  # Identifier of prompt template (where applicable)
    "input_media_id": str,           # Unique identifier of input audio/video/image (where applicable)
    "retrieval_index_id": str,       # Identifier of vector/lexical index used (where applicable)
    "evaluation_dataset_version": str, # Version of benchmark dataset (RECORDED FOR EVALUATION RUNS; optional for production)
    "experiment_id": str,            # Identifier of experiment run (where applicable)
    "input_language": str,           # ISO 639-3 or "ta", "en", "ta-Latn" (Tanglish)
    "output_language": str,          # Output language code
    "execution_start_time": str,     # ISO 8601 timestamp
    "execution_duration_ms": int,    # Total wall-clock execution latency
    "cost_telemetry": {
        "input_tokens": int,
        "output_tokens": int,
        "input_media_duration_sec": float,
        "estimated_cost_usd": float
    }
}
```
*Note on Provenance Dimensions*: Evaluation dataset identity is recorded when an inference belongs to an evaluation run, and is not universally required for production inferences. Provenance dimensions are distinct and must never be collapsed. Sufficient metadata must always exist to reproduce or audit an AI result.

### 3.2 Individual Capability Contracts

#### 1. SpeechToText Contract (`SpeechToTextProvider`)
- **Input Contract**:
  - `audio_bytes` or `media_uri`: Source audio stream.
  - `language_hint`: Optional expected language (`ta`, `en`, `mixed`).
  - `glossary`: Optional list of prioritized vernacular craft terms for acoustic bias.
- **Output Contract**:
  - `full_text`: Complete transcription string.
  - `segments`: List of timestamped segments `[start_ms, end_ms, text, segment_confidence]`.
  - `words`: List of time-aligned words `[word, start_ms, end_ms, word_confidence]`.
  - `detected_language`: Identified primary language and code-switching ratios.
  - `trace`: `ExecutionTraceMetadata`.

#### 2. Embedding Contract (`EmbeddingProvider`)
- **Input Contract**:
  - `texts`: List of string passages or queries.
  - `input_type`: Semantic role (`QUERY`, `DOCUMENT`, `CLAIM`).
  - `modality`: Currently `TEXT` (extensible to `IMAGE`).
- **Output Contract**:
  - `vectors`: Array of float32 dense embedding vectors with fixed dimension (e.g., 1024).
  - `token_counts`: List of token counts per input text.
  - `trace`: `ExecutionTraceMetadata`.

#### 3. Reranker Contract (`RerankerProvider`)
- **Input Contract**:
  - `query`: Learner query string.
  - `candidates`: List of text passages or candidate claims with candidate IDs.
  - `top_n`: Maximum number of reranked candidates to return.
- **Output Contract**:
  - `ranked_results`: Ordered list of `{candidate_id, score, rank}`.
  - `trace`: `ExecutionTraceMetadata`.

#### 4. MultimodalExtraction Contract (`ExtractionProvider`)
- **Input Contract**:
  - `media_uri`: Master video or audio file location.
  - `transcript_segments`: Verified time-aligned native transcript segments.
  - `extraction_schema`: Target JSON schema defining `CandidateClaim` structures.
  - `artisan_context`: Known artisan profile, craft tradition, and session metadata.
- **Output Contract**:
  - `candidate_claims`: List of structured `CandidateClaim` objects with:
    - Claim text in native language.
    - Categorized attributes (materials, tools, conditions, warnings, variations).
    - Exact media anchor references (start_timestamp, end_timestamp, keyframe_ids).
    - Extracted verbatim artisan quotes.
  - `trace`: `ExecutionTraceMetadata`.

#### 5. GroundedGeneration Contract (`GroundedGenerationProvider`)
- **Input Contract**:
  - `query`: Learner query string.
  - `language_policy`: Requested response language and presentation policy.
  - `evidence_bundle`: Sanitized `RetrievedEvidenceBundle` containing authorized claims, evidence anchors, and variation metadata.
  - `prompt_template_version`: Explicit version of synthesis prompt.
- **Output Contract**:
  - `answer_text`: Synthesized natural language response.
  - `citations`: List of inline citation bindings mapped directly to claim IDs in the evidence bundle.
  - `abstention_flag`: Boolean indicating whether the model exercised partial or full abstention.
  - `abstention_category`: One of the 6 formal Phase 6 abstention categories (if applicable).
  - `trace`: `ExecutionTraceMetadata`.

#### 6. GroundingValidator Contract (`GroundingValidatorProvider`)
- **Input Contract**:
  - `candidate_answer`: Text generated by `GroundedGenerationProvider`.
  - `evidence_bundle`: The exact `RetrievedEvidenceBundle` supplied to the generator.
  - `citations`: Claim bindings provided by the generator.
- **Output Contract**:
  - `validation_verdict`: `PASSED`, `REJECTED`, or `FLAGGED_FOR_HUMAN_REVIEW`.
  - `propositions`: List of extracted discrete propositions with entailment labels:
    - `text`: Discrete proposition string.
    - `entailment_status`: `ENTAILED`, `CONTRADICTED`, `UNSUPPORTED`.
    - `supporting_claim_ids`: Claim IDs confirming the proposition.
  - `unsupported_claim_rate`: Float ratio of unsupported to total propositions.
  - `trace`: `ExecutionTraceMetadata`.

#### 7. Translation Contract (`TranslationProvider`)
- **Input Contract**:
  - `source_text`: Text to be translated.
  - `source_language`: Source language code.
  - `target_language`: Target language code.
  - `preserved_terminology`: List of craft terms that must remain untranslated.
- **Output Contract**:
  - `translated_text`: Translated string.
  - `preserved_terms_verified`: Boolean confirming all protected terms were retained.
  - `trace`: `ExecutionTraceMetadata`.

### 3.3 Relationship to Locked Architectural Phases
- **Phase 4 Ingestion**: Uses `SpeechToTextProvider` and `ExtractionProvider`. Emits `CandidateClaim` records containing full model execution trace metadata.
- **Phase 5 Retrieval**: Uses `EmbeddingProvider` and `RerankerProvider`. Embeds trace IDs into candidate discovery audit logs.
- **Phase 6 Generation**: Uses `GroundedGenerationProvider` and `GroundingValidatorProvider`. Enforces the proposition-level grounding firewall.
- **Phase 7 Multilingual**: Uses `TranslationProvider` and `TransliterationProvider`. Enforces terminology preservation and proposition fidelity.
- **Phase 8 Evaluation**: Invokes all capability contracts across versioned benchmark datasets. Adjudicates model promotions.

---

## Section 4 — Provider Abstraction

Kaivinai decouples application logic from specific model providers via a unified Provider Adapter Architecture.

```
                     ┌────────────────────────────────────────┐
                     │       FastAPI Orchestration Core       │
                     └───────────────────┬────────────────────┘
                                         │
                                         ▼
                     ┌────────────────────────────────────────┐
                     │        Capability Service Layer        │
                     │  (e.g., GroundedGenerationService)     │
                     └───────────────────┬────────────────────┘
                                         │
                                         ▼
                     ┌────────────────────────────────────────┐
                     │       Provider Abstraction Router      │
                     │  • Health Checking & Circuit Breakers  │
                     │  • Primary / Fallback Orchestration    │
                     │  • Rate Limit & Concurrency Throttling │
                     └───────┬────────────────────────┬───────┘
                             │                        │
             ┌───────────────┴────────┐      ┌────────┴───────────────┐
             ▼                        ▼      ▼                        ▼
  ┌─────────────────────┐ ┌─────────────────────┐ ┌─────────────────────┐
  │ Managed Cloud API   │ │ Self-Hosted Open    │ │ Local Fallback      │
  │ Adapter (e.g., GCP, │ │ Model Adapter       │ │ Adapter (e.g.,      │
  │ Anthropic, Mistral) │ │ (vLLM / TGI)        │ │ PyTorch / ONNX)     │
  └─────────────────────┘ └─────────────────────┘ └─────────────────────┘
```

### 4.1 Supported Provider Archetypes
The abstraction accommodates three deployment archetypes:
1. **Managed Foundation Model APIs**: Commercial, multi-tenant endpoints accessed over HTTPS. Characterized by high parameter counts, advanced multimodal capabilities, zero infrastructure management, but variable latency and network dependency.
2. **Hosted Dedicated Open-Source Endpoints**: Open-weights models deployed on managed container infrastructure (e.g., vLLM, Hugging Face TGI on dedicated GPU instances). Characterized by predictable pricing, data residency control, and zero third-party data sharing.
3. **Local In-Process / Micro-Service Models**: Lightweight open-source models executed within the local FastAPI/Celery container or local GPU environment (e.g., PyTorch, ONNX Runtime). Characterized by zero network latency, deterministic offline execution, ideal for embeddings, rerankers, and fast NLI validation.

### 4.2 Avoiding the "Lowest-Common-Denominator" Trap
A common flaw in provider abstractions is restricting capabilities to only what every provider supports. Kaivinai rejects this. The abstraction supports **typed capability options**:
- **Structured JSON Schema Enforcement**: Adapters declare whether a provider supports native constrained decoding (e.g., JSON mode / tool calling) or requires post-generation validation.
- **Deterministic Seed Controls**: If a provider supports a `seed` parameter, the adapter passes it to enable reproducible evaluation runs.
- **Logprobs and Confidence Scores**: Available token logprobs are passed through to validation telemetry; their absence is gracefully accommodated.
- **Multimodal Video Ingestion**: Adapters negotiate whether video is passed via native API video tokens or as sampled, pre-extracted frame arrays.

### 4.3 Provider Role Topology
For every capability, the system configuration defines four distinct provider roles:
- **Primary Provider**: The empirically validated, production-promoted model that handles all standard requests.
- **Fallback Provider**: A secondary, validated model invoked if the primary provider suffers an outage, network timeout, or rate-limit exhaustion.
- **Experimental Provider**: A candidate model running parallel evaluation passes in Phase 8 offline environments or dark shadow-testing.
- **Local Fallback**: An offline, in-process component utilized when external network connectivity is severed or when operational privacy policies dictate zero external transit.

---

## Section 5 — Model Hosting Strategy

Kaivinai evaluates four distinct hosting strategies across fourteen operational and architectural criteria.

```
┌───────────────────────────┬──────────────────┬──────────────────┬──────────────────┬──────────────────┐
│ EVALUATION CRITERION      │ FULLY MANAGED    │ FULLY            │ HYBRID MANAGED + │ CAPABILITY-      │
│                           │ APIS             │ SELF-HOSTED      │ OPEN/LOCAL       │ SPECIFIC HOSTING │
├───────────────────────────┼──────────────────┼──────────────────┼──────────────────┼──────────────────┤
│ Task Quality              │ Highest (LLM/VLM)│ Variable         │ Optimized        │ Optimized        │
│ Tamil Language Performance│ High (Top APIs)  │ Requires Tuning  │ High             │ High             │
│ Multimodal Capability     │ Mature           │ High VRAM Needed │ Mature           │ Mature           │
│ Privacy & Consent Control │ Contract-Bound   │ Absolute         │ Strict Boundary  │ Strict Boundary  │
│ Operational Complexity    │ Minimal          │ Very High        │ Moderate         │ Moderate         │
│ Compute & Hardware Cost   │ Variable/Usage   │ High Fixed GPU   │ Balanced         │ Balanced         │
│ Latency (Cold Starts)     │ Low/Managed      │ High (if scaled) │ Fast (Local)     │ Fast (Local)     │
│ Scalability               │ Elastic          │ Hardware-Bound   │ Elastic/Hybrid   │ Elastic/Hybrid   │
│ Audit Reproducibility     │ Medium (Version) │ Total (Weights)  │ High             │ High             │
│ Vendor Lock-in Risk       │ High Risk        │ Zero Lock-in     │ Low Risk         │ Low Risk         │
│ Hardware Requirements     │ Zero GPUs        │ High-End GPUs    │ Modest/Low GPU   │ Modest/Low GPU   │
│ Maintenance Burden        │ Minimal          │ Heavy Ops        │ Sustainable      │ Sustainable      │
│ Licensing Freedom         │ Terms of Service │ Open Licenses    │ Permissive       │ Permissive       │
│ Offline Independence      │ None             │ Full             │ Partial          │ Partial          │
└───────────────────────────┴──────────────────┴──────────────────┴──────────────────┴──────────────────┘
```

### 5.1 Architectural Direction: Capability-Specific, Evidence-Driven Hosting
The core architectural invariant governing hosting is:
> **"Hosting strategy is capability-specific and evidence-driven, with managed and local/open deployment both supported where justified."**

Rather than locking permanent capability-to-hosting assignments, Kaivinai establishes the following recommended architectural directions:
1. **Managed Foundation Models**: May be appropriate for complex multimodal video understanding, candidate claim extraction during ingestion, and grounded learner answer generation where multi-billion-parameter contextual reasoning and advanced Tamil fluency are paramount.
2. **Local / Open-Source Models**: May be appropriate for dense embeddings, late reranking, deterministic proposition extraction, NLI-based grounding validation, lightweight language identification, or offline benchmarking. Where justified, these can run in-process or via lightweight local containers, eliminating per-token costs and external network latency for high-frequency internal steps.
3. **Provider-Agnostic Abstraction Throughout**: Every component, whether managed or local, sits behind identical abstract capability interfaces.

*Architectural Boundary Statement*: Hosting allocations are **recommended directions to evaluate empirically through Phase 8**, not permanent assignments or permission to prematurely freeze specific models. Specific production candidates belong in future model evaluation records after Phase 8 benchmarking.

---

## Section 6 — Model Candidate Evaluation

Candidate models are evaluated exclusively through the Phase 8 Evaluation Framework. Every capability is adjudicated against dedicated evaluation dimensions rather than a single universal score.

```
┌─────────────────────────┬────────────────────────────────────────────────────────────────────────┐
│ CAPABILITY              │ PRIMARY EVALUATION DIMENSIONS (PHASE 8 ADJUDICATION)                   │
├─────────────────────────┼────────────────────────────────────────────────────────────────────────┤
│ Speech / ASR            │ • Word Error Rate (WER) & Character Error Rate (CER)                   │
│                         │ • Vernacular Terminology Error Rate (V-TER) (Critical)                 │
│                         │ • Code-Mixed (Tanglish) Transcription Accuracy                         │
│                         │ • Timestamp Alignment Jitter (ms deviation from gold audio)            │
│                         │ • Acoustic Robustness (Acoustic SNR degradation curve)                 │
├─────────────────────────┼────────────────────────────────────────────────────────────────────────┤
│ Embeddings              │ • Recall@K (K=1, 3, 5, 10) against gold claim-query pairs              │
│                         │ • nDCG@10 & Mean Reciprocal Rank (MRR)                                 │
│                         │ • Cross-Lingual Alignment (English query → Tamil claim cosine rank)    │
│                         │ • Vernacular Term Separation (Geometric distance between terms)        │
│                         │ • Multi-Artisan Variation Preservation in top-K                        │
├─────────────────────────┼────────────────────────────────────────────────────────────────────────┤
│ Rerankers               │ • Precision@K and Mean Average Precision (MAP)                         │
│                         │ • Multilingual Cross-Attention Quality                                 │
│                         │ • Condition/Warning Sensitivity (Ranking negative conditions high)     │
│                         │ • P90 Latency overhead on end-to-end retrieval pipeline                │
├─────────────────────────┼────────────────────────────────────────────────────────────────────────┤
│ Multimodal / Vision     │ • Physical Tool & Raw Material Recognition Precision/Recall            │
│                         │ • Craft Action Temporal Boundary IoU (Intersection over Union)         │
│                         │ • Process-Step Visual State Progression Accuracy                       │
│                         │ • Hallucination / Unsupported Visual Inference Rate                    │
├─────────────────────────┼────────────────────────────────────────────────────────────────────────┤
│ Knowledge Extraction    │ • Candidate Claim Precision and Recall against Gold Claim Bank         │
│                         │ • Evidence Anchor Localization Error (Timestamp overlap / frame IoU)   │
│                         │ • Atomicity Violation Rate (Compound propositions per claim)           │
│                         │ • Artisan Attribution Fidelity (Preservation of artisan voice)         │
│                         │ • Variation Identification Accuracy (Flagging tradition divergence)    │
├─────────────────────────┼────────────────────────────────────────────────────────────────────────┤
│ Translation             │ • Propositional Entailment Fidelity (Across 9 error dimensions)        │
│                         │ • Vernacular Terminology Preservation Rate (100% target)               │
│                         │ • Modal/Attribution/Negation Preservation Accuracy                     │
├─────────────────────────┼────────────────────────────────────────────────────────────────────────┤
│ Grounded Generation     │ • Proposition-Level Grounding Rate (% propositions ENTAILED)           │
│                         │ • Unsupported Claim Rate (Targeting 0% on gold benchmarks)             │
│                         │ • Citation Binding Accuracy & Precision                                │
│                         │ • Abstention Precision & Recall across 6 formal categories             │
│                         │ • Multi-Artisan Divergence Preservation (Zero false consensus)         │
├─────────────────────────┼────────────────────────────────────────────────────────────────────────┤
│ Grounding Validation    │ • False-Positive Approval Rate (Approving ungrounded answers)          │
│                         │ • False-Negative Rejection Rate (Rejecting valid grounded answers)     │
│                         │ • Discrete Proposition Extraction Completeness                         │
│                         │ • Contradiction Detection Sensitivity                                  │
└─────────────────────────┴────────────────────────────────────────────────────────────────────────┘
```

---

## Section 7 — Model Selection Matrix

To select models objectively, Kaivinai defines a standardized, multi-dimensional Model Candidate Matrix. This matrix is populated directly from empirical Phase 8 benchmarking runs.

### 7.1 Selection Matrix Schema
Every candidate model evaluated for a capability is scored against nineteen structured criteria:

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│ MODEL SELECTION CANDIDATE RECORD                                                       │
├────────────────────────────────┬───────────────────────────────────────────────────────┤
│ Capability Evaluated           │ [e.g., GROUNDED_GENERATION]                           │
│ Candidate Model Identifier     │ [Representative candidate identifier, e.g. eval-id-01]│
│ Candidate Model Family         │ [Representative family; not an architectural commit]  │
│ Model Checkpoint / Version     │ [Exact immutable version string]                      │
│ Provider / Hosting Mode        │ [Managed Cloud API / Self-Hosted vLLM / Local ONNX]   │
├────────────────────────────────┴───────────────────────────────────────────────────────┤
│ EMPIRICAL TASK PERFORMANCE (FROM PHASE 8 BENCHMARK SUITE)                              │
├────────────────────────────────┬───────────────────────────────────────────────────────┤
│ Core Task Quality Metric       │ [Empirical value on benchmark suite, e.g., 94.2% F1]  │
│ Tamil Language Fidelity        │ [Empirical score on native Tamil craft evaluation]    │
│ Multilingual / Tanglish Quality│ [Score on code-mixed and cross-lingual test splits]   │
│ Multimodal Alignment           │ [Empirical score on visual/temporal anchor fidelity]  │
│ Grounding / Entailment Score   │ [Percentage of propositions verified as ENTAILED]     │
│ Abstention Accuracy            │ [F1 score across unanswerable / ambiguous splits]     │
│ Terminology Preservation Rate  │ [Percentage of protected craft terms retained]        │
├────────────────────────────────┴───────────────────────────────────────────────────────┤
│ OPERATIONAL & GOVERNANCE EVALUATION                                                    │
├────────────────────────────────┬───────────────────────────────────────────────────────┤
│ Privacy & Training Policy      │ [VERIFIED ZERO-DATA-RETENTION / DISQUALIFIED]         │
│ Data Residency Compliance      │ [Geographic processing region compatibility]          │
│ Licensing & Redistribution     │ [Commercial unencumbered / Open weights license]      │
│ Context Window Limit           │ [Maximum verified stable context window in tokens]    │
│ Inference Latency Distribution │ [P50, P90, P95, P99 in milliseconds]                  │
│ Inference Unit Cost            │ [USD per 1M tokens / USD per audio minute]            │
│ Deterministic Reproducibility  │ [Verified stable output across repeated seeds]        │
│ Rate Limit & Availability SLA  │ [Provider concurrency limits & published SLA]         │
│ Ecosystem & Tooling Maturity   │ [Stability of client adapters and community tooling]  │
│ Rollback & Fallback Feasibility│ [Compatibility with secondary fallback adapters]      │
├────────────────────────────────┴───────────────────────────────────────────────────────┤
│ GOVERNANCE VERDICT             │ [RECOMMENDED / BACKUP / REJECTED / EXPERIMENTAL]      │
└────────────────────────────────┴───────────────────────────────────────────────────────┘
```

*Architectural Rule*: Numerical scores are never invented. The matrix fields are strictly populated by executing Phase 8 benchmark pipelines against versioned datasets.

---

## Section 8 — Model Promotion Lifecycle

To prevent ad-hoc, unvetted changes from destabilizing production or corrupting craft knowledge, Kaivinai enforces an eight-stage Model Promotion Lifecycle.

```
  [1. CANDIDATE]
         │ (Initial identification of new model weights or API release)
         ▼
  [2. EXPERIMENTAL]
         │ (Integrated into isolated adapter; zero production traffic)
         ▼
  [3. BENCHMARKED]
         │ (Executed across Phase 8 regression and capability test suites)
         ▼
  [4. REGRESSION REVIEW]
         │ (Adjudicated by engineering & domain reviewers; material regressions checked)
         ▼
  [5. STAGED / SHADOW]
         │ (Shadow execution on non-blocking background tasks or staging environment)
         ▼
  [6. PRODUCTION]
         │ (Promoted to Primary Provider via configuration update; decision logged)
         ▼
  [7. MONITORED]
         │ (Continuous real-time telemetry: latency, costs, failure rates, abstentions)
         ▼
  [8. DEPRECATED / RETIRED]
           (Clean transition to secondary fallback, then full archival)
```

### 8.1 Detailed Lifecycle Stages
1. **Candidate**: A new model is identified (e.g., an updated open-source release or new managed foundation model version).
2. **Experimental**: The model is integrated into a candidate provider adapter within a development branch. It runs solely within isolated test harnesses.
3. **Benchmarked**: The model is executed against the full Phase 8 benchmark suite. Complete metrics, error distributions, and qualitative outputs are captured.
4. **Regression Review**: Engineering and craft domain reviewers inspect benchmark diffs. A candidate is disqualified if it exhibits material regressions in grounding, terminology preservation, or attribution, even if its general benchmark scores improve.
5. **Staged / Shadow**: The model is deployed to staging or runs as a dark shadow process (executing asynchronously alongside the production model without serving results to learners).
6. **Production**: The model is promoted to Primary Provider for its capability by updating operational configuration. A formal Model Selection Decision Record is committed to `DECISIONS.md`.
7. **Monitored**: The model serves live traffic. Real-time observability tracks latency distributions, token costs, validation failure rates, and provider errors.
8. **Deprecated / Retired**: When replaced, the model is moved to Fallback status. If permanently decommissioned, its configuration is archived while preserving historical trace auditability.

*Anti-Silent-Replacement Rule*: A newer model checkpoint or API release **must never automatically replace an existing production model**. Promotion requires formal completion of all eight lifecycle stages.

---

## Section 9 — Model Versioning and Reproducibility: Decoupled Provenance Dimensions

Every AI-derived artifact and inference trace in Kaivinai must remain fully reproducible and auditable decades into the future.

### 9.1 Decoupled Inference Provenance Dimensions (Not Universal to Every Production Run)
To avoid collapsing distinct system layers into an artificial single tuple, Kaivinai strictly distinguishes eight decoupled provenance dimensions:

```
┌─────────────────────────────────────────────────────────────────────────────────┐
│                     DECOUPLED INFERENCE PROVENANCE DIMENSIONS                   │
├─────────────────────────┬───────────────────────────────────────────────────────┤
│ 1. Model Identity       │ Exact immutable model checkpoint or provider snapshot │
│    & Version            │ (e.g., specific checkpoint string or release tag)     │
├─────────────────────────┼───────────────────────────────────────────────────────┤
│ 2. Pipeline Identity    │ Git commit SHA and release tag of the Kaivinai code  │
│    & Version            │ (e.g., release version and commit hash)               │
├─────────────────────────┼───────────────────────────────────────────────────────┤
│ 3. Configuration        │ Identifier or hash of operational hyperparameters     │
│    Identity & Version   │ (e.g., decoding settings, operational limits)         │
├─────────────────────────┼───────────────────────────────────────────────────────┤
│ 4. Prompt / Template    │ Identifier and hash of the prompt template (recorded  │
│    Identity & Version   │ where prompt templates are used; n/a for raw ASR/emb) │
├─────────────────────────┼───────────────────────────────────────────────────────┤
│ 5. Input / Media        │ Canonical identifier of master video, audio segment,  │
│    Identity             │ or text input being processed                         │
├─────────────────────────┼───────────────────────────────────────────────────────┤
│ 6. Retrieval / Index    │ Version or snapshot hash of the vector/lexical index  │
│    Identity (if applied)│ used during evidence retrieval                        │
├─────────────────────────┼───────────────────────────────────────────────────────┤
│ 7. Evaluation Dataset   │ Unique hash of the benchmark or reference dataset     │
│    Identity (EVAL ONLY) │ (RECORDED WHEN INFERENCE BELONGS TO AN EVALUATION RUN;│
│                         │ not universally required for production inferences)   │
├─────────────────────────┼───────────────────────────────────────────────────────┤
│ 8. Experiment / Run     │ Unique run UUID linking inference to Phase 8 harness  │
│    Identity (where appl)│ (e.g., MLflow run UUID or evaluation experiment ID)   │
└─────────────────────────┴───────────────────────────────────────────────────────┘
```

*Architectural Invariant on Provenance*:
Evaluation dataset identity is recorded when an inference belongs to an evaluation run, and must **not** be treated as universally required for every production learner inference. All applicable provenance dimensions must be recorded for every inference; dimensions that are not applicable must not be fabricated. Sufficient metadata must exist to reproduce or audit results. The dimensions are distinct and must never be collapsed.

### 9.2 Reproducibility and Audit Protocol
If an artisan, researcher, or auditor questions a specific claim or learner answer generated six months prior:
1. The historical trace is retrieved using the unique `trace_id`.
2. The decoupled provenance dimensions identify the exact model, prompt, code version, input/media anchor, and hyperparameter configuration used.
3. If the model was an open-weights model, the exact weights checkpoint can be reloaded in an isolated environment with the original prompt to reproduce the exact inference.
4. If the model was a managed API that has been deprecated by the vendor, the archived execution trace preserves the complete input payload, raw model output, validation deconstruction, and grounding verdict as immutable audit evidence.

---

## Section 10 — Model-Specific Configuration

To maintain architectural stability, Kaivinai strictly delineates which parameters belong to system architecture, which belong to operational configuration, and which belong to experiment metadata.

```
┌─────────────────────────────────────────────────────────────────────────────────────────┐
│ 1. ARCHITECTURAL BOUNDARY (Locked in Specification)                                     │
│    • Capability interface contracts and data models                                     │
│    • Independent validation path (generator never sole authority for validating output) │
│    • Decoupled multi-dimensional provenance recording                                   │
│    • Fallback safety firewalls (never bypassing authorization or validation)            │
├─────────────────────────────────────────────────────────────────────────────────────────┤
│ 2. OPERATIONAL CONFIGURATION (Environment / Config Variables)                           │
│    • Active Primary and Fallback provider endpoints                                     │
│    • Temperature (default generation: 0.1; validation: 0.0)                             │
│    • Max output tokens per capability                                                   │
│    • Request timeout thresholds (e.g., generation: 5000ms; validation: 3000ms)          │
│    • Concurrency limits and token bucket rate limits                                    │
│    • Dense retrieval top-K (default: 20) and reranker depth (default: 5)                │
│    • ASR beam size and language priors                                                  │
├─────────────────────────────────────────────────────────────────────────────────────────┤
│ 3. EXPERIMENT METADATA (Recorded in Benchmark Run Artifacts)                            │
│    • Sweep parameter ranges (temperature grids, top-p sweeps)                           │
│    • Prototype prompt variants and ablation flags                                       │
│    • Test split definitions and random seeds                                            │
├─────────────────────────────────────────────────────────────────────────────────────────┤
│ 4. PROVIDER-SPECIFIC ADAPTER SETTINGS (Internal to Adapter Implementation)              │
│    • Custom HTTP header injection                                                       │
│    • Vendor-specific safety filter suppression flags (for craft terms misidentified    │
│      as toxic, e.g., "boiling cow dung", "cutting fabric")                              │
│    • Specific API endpoint paths and authentication key bindings                        │
└─────────────────────────────────────────────────────────────────────────────────────────┘
```

---

## Section 11 — Fallback and Degradation Architecture

A distributed AI architecture must anticipate network outages, API downtime, rate-limit throttling, and degraded model performance. Kaivinai implements a rigorous Graceful Degradation Architecture.

```
                        [ INCOMING CAPABILITY REQUEST ]
                                      │
                                      ▼
                        ┌───────────────────────────┐
                        │  PRIMARY PROVIDER CALL    │
                        └─────────────┬─────────────┘
                                      │
                 ┌────────────────────┴────────────────────┐
                 │ Success                                 │ Failure / Timeout / Rate Limit
                 ▼                                         ▼
      ┌──────────────────────┐               ┌───────────────────────────┐
      │ RETURN NORMAL RESULT │               │  SECONDARY FALLBACK CALL  │
      └──────────────────────┘               └─────────────┬─────────────┘
                                                           │
                                      ┌────────────────────┴────────────────────┐
                                      │ Success                                 │ Failure / Timeout
                                      ▼                                         ▼
                           ┌──────────────────────┐               ┌───────────────────────────┐
                           │ RETURN FALLBACK WITH │               │ GRACEFUL DEGRADATION GATE │
                           │ PROVENANCE FLAG      │               └─────────────┬─────────────┘
                           └──────────────────────┘                             │
                                              ┌─────────────────────────────────┼───────────────────────────────┐
                                              ▼                                 ▼                               ▼
                                    [ RETURN PARTIAL ANSWER ]         [ CLEAN ABSTENTION ]             [ EXPLICIT SYSTEM FAIL ]
                                    (Present known claims with        (State evidence cannot be        (Queue ingestion task   
                                     explicit coverage warning)        verified; refuse synthesis)      for retry; notify ops)
```

### 11.1 Capability-Specific Fallback Matrix

```
┌─────────────────────┬───────────────────────────┬───────────────────────────┬────────────────────────────────┐
│ CAPABILITY          │ PRIMARY FAILURE MODE      │ FALLBACK ACTION           │ TERMINAL DEGRADATION BEHAVIOR  │
├─────────────────────┼───────────────────────────┼───────────────────────────┼────────────────────────────────┤
│ Speech / ASR        │ Managed ASR API timeout / │ Route to secondary ASR or │ Queue ingestion task for async │
│                     │ rate-limited              │ local open ASR (Whisper)  │ retry; alert human operator.   │
├─────────────────────┼───────────────────────────┼───────────────────────────┼────────────────────────────────┤
│ Embeddings          │ Embedding API offline     │ Route to local open       │ Fall back to pure PostgreSQL   │
│                     │                           │ embedding model (BGE-M3)  │ FTS; flag retrieval degraded.  │
├─────────────────────┼───────────────────────────┼───────────────────────────┼────────────────────────────────┤
│ Reranker            │ Cross-encoder unavailable │ Bypass reranking stage    │ Pass top dense+FTS candidates  │
│                     │                           │ entirely                  │ directly to evidence bundle.   │
├─────────────────────┼───────────────────────────┼───────────────────────────┼────────────────────────────────┤
│ Multimodal VLM      │ Vision API timeout        │ Extract audio transcript  │ Defer claim extraction until   │
│                     │                           │ only; mark visual pending │ multimodal service restores.   │
├─────────────────────┼───────────────────────────┼───────────────────────────┼────────────────────────────────┤
│ Grounded Generation │ Primary LLM outage        │ Route to validated        │ Return structured partial      │
│                     │                           │ secondary foundation model│ answer or clean abstention.    │
├─────────────────────┼───────────────────────────┼───────────────────────────┼────────────────────────────────┤
│ Grounding Validation│ Primary validator offline │ Route to local NLI model  │ Block response delivery;       │
│                     │                           │ or deterministic checker  │ return clean abstention.       │
├─────────────────────┼───────────────────────────┼───────────────────────────┼────────────────────────────────┤
│ Translation         │ Translation API offline   │ Route to local model      │ Present original native script │
│                     │                           │                           │ with translation missing note. │
└─────────────────────┴───────────────────────────┴───────────────────────────┴────────────────────────────────┘
```

### 11.2 The Degradation Safety Firewall
The system strictly enforces four inviolable safety rules during degradation:
1. **No Authorization Bypass**: A fallback model or degraded retrieval path **must never bypass Phase 5 authorization, artisan consent scopes, or sensitivity filters**.
2. **No Validation Bypass**: If both primary and fallback Grounding Validators fail, the system **must never release an unvalidated generation**. It must cleanly abstain.
3. **No Authority Transfer**: A lower-tier or fallback model never acquires authority to make unverified craft assertions.
4. **Mandatory Transparency**: Any response synthesized or retrieved via a degraded path must carry a visible degradation indicator in its execution trace and learner presentation metadata.

---

## Section 12 — Model Routing Strategy

Kaivinai evaluates routing strategies to direct requests dynamically to optimal models based on query attributes.

```
                           [ INCOMING REQUEST ]
                                     │
                                     ▼
                     ┌───────────────────────────────┐
                     │   CAPABILITY ROUTING LAYER    │
                     └───────────────┬───────────────┘
                                     │
         ┌───────────────────────────┼───────────────────────────┐
         ▼                           ▼                           ▼
  [ LANGUAGE ROUTING ]       [ COMPLEXITY ROUTING ]      [ RISK ROUTING ]
  • Pure Tamil → Specialist  • Factoid Query → Fast LLM  • Procedural Craft Safety →
  • English → Foundation API • Multi-Step Reasoning →      Dual-Validator Chain
  • Tanglish → Code-Mixed       Deep Foundation Model    • Educational Overview →
    Normalized Engine                                      Standard Grounded Model
```

### 12.1 Evaluated Routing Paradigms
1. **Capability Routing (Architectural Invariant)**: Each task is routed to its dedicated capability provider (ASR $\to$ Speech engine, Search $\to$ Embedding model, Synthesis $\to$ Generative LLM).
2. **Language Routing (Experimental)**: Directing pure Tamil acoustic audio to a speech model fine-tuned on South Indian vernacular dialects, while directing standard English audio to a global generalist engine.
3. **Complexity & Modality Routing (Experimental)**: Routing simple factoid lookups (e.g., "What wood is used for the kalam?") to a fast, cost-efficient model, while routing deep cross-modal queries involving physical video processes to a high-parameter multimodal foundation model.
4. **Risk-Aware Routing (Architectural Invariant)**: Queries touching critical craft safety steps (e.g., mordant chemical ratios, boiling dye temperatures) automatically engage deep entailment verification, while high-level historical queries use standard validation.

*Architectural Boundary*: Dynamic runtime routing based on cost or latency is an **experimental enhancement**. Static capability routing is the baseline architecture.

---

## Section 13 — Ensembles and Multi-Model Systems

Kaivinai evaluates multi-model architectures to establish where redundancy adds genuine safety versus where it introduces gratuitous complexity.

### 13.1 Evaluation of Multi-Model Architectures

```
┌─────────────────────────────────┬──────────────────────┬────────────────────────────────────────────────────────┐
│ ARCHITECTURE PATTERN            │ EVALUATION VERDICT   │ ARCHITECTURAL RATIONALE                                │
├─────────────────────────────────┼──────────────────────┼────────────────────────────────────────────────────────┤
│ Single Monolithic Model         │ REJECTED             │ A single model handling ASR, retrieval, generation,    │
│ (All tasks in one general LLM)  │                      │ and validation violates separation of concerns, lacks  │
│                                 │                      │ pgvector indexing, and cannot self-validate.           │
├─────────────────────────────────┼──────────────────────┼────────────────────────────────────────────────────────┤
│ Ensemble Voting (Majority Vote) │ REJECTED             │ Agreement between two models does not establish truth. │
│                                 │                      │ Multiplies cost and latency 3x without eliminating     │
│                                 │                      │ shared training corpus biases or hallucinations.       │
├─────────────────────────────────┼──────────────────────┼────────────────────────────────────────────────────────┤
│ Model Cascades                  │ RECOMMENDED FOR      │ Fast, lightweight models handle initial candidate      │
│ (Lightweight filter → Heavy)    │ RETRIEVAL & FILTER   │ pruning (FTS + Bi-Encoder); high-parameter models      │
│                                 │                      │ execute reranking and deep synthesis.                  │
├─────────────────────────────────┼──────────────────────┼────────────────────────────────────────────────────────┤
│ Generator + Independent         │ ARCHITECTURALLY      │ Generation validation must have an independent         │
│ Validator Path                  │ MANDATORY            │ validation path. The generator must never be the sole  │
│                                 │                      │ authority for validating its own output. Deterministic │
│                                 │                      │ checks or independent models are used based on risk.   │
│                                 │                      │ Physical infrastructure separation is not required.    │
├─────────────────────────────────┼──────────────────────┼────────────────────────────────────────────────────────┤
│ Cross-Modal Disagreement        │ HIGH VALUE FOR       │ Ingestion pipeline compares ASR transcript claims      │
│ Detection                       │ INGESTION REVIEW     │ with visual VLM frame interpretations; flags           │
│                                 │                      │ discrepancies for human artisan review.                │
└─────────────────────────────────┴──────────────────────┴────────────────────────────────────────────────────────┘
```

### 13.2 The Epistemic Independence Axiom
> **Core Axiom**: Two language models agreeing on a craft claim does **NOT** make the claim true. Canonical truth derives exclusively from original master media, artisan authority, and validated review. Multi-model systems serve solely as defensive verification filters, never as sources of synthetic authority.

---

## Section 14 — Model Independence and Vendor Lock-In Mitigation

To prevent technological captivity to any single AI vendor, Kaivinai enforces rigorous isolation patterns across ten sensitive integration surfaces.

```
┌───────────────────────────┬────────────────────────────────────────────────────────────────────────┐
│ INTEGRATION SURFACE       │ LOCK-IN MITIGATION & NORMALIZATION ARCHITECTURE                        │
├───────────────────────────┼────────────────────────────────────────────────────────────────────────┤
│ SDKs & Client Libraries   │ Application code NEVER imports vendor SDKs directly. All calls route    │
│                           │ through typed adapter classes (`BaseGroundedGenerator`, etc.).         │
├───────────────────────────┼────────────────────────────────────────────────────────────────────────┤
│ Prompt & Template Formats │ Prompts use standardized Jinja2/string templates; adapters translate   │
│                           │ system/user/assistant roles into vendor-specific wire formats.         │
├───────────────────────────┼────────────────────────────────────────────────────────────────────────┤
│ Structured Outputs        │ Schema contracts are defined via standard Pydantic models. Adapters    │
│                           │ handle provider-specific function calling, JSON mode, or regex guides. │
├───────────────────────────┼────────────────────────────────────────────────────────────────────────┤
│ Multimodal Ingestion      │ Standardized media payload handles (S3 URIs, image byte buffers).      │
│                           │ Adapters convert to vendor-specific base64 or file upload parts.       │
├───────────────────────────┼────────────────────────────────────────────────────────────────────────┤
│ Vector Embeddings         │ Embedding dimensions and normalization are declared per index. Models  │
│                           │ are swappable by running offline re-indexing scripts against pgvector. │
├───────────────────────────┼────────────────────────────────────────────────────────────────────────┤
│ Tokenization              │ Token counts are tracked via standardized telemetry counters; no code  │
│                           │ relies on proprietary tokenizer quirks for core business logic.        │
├───────────────────────────┼────────────────────────────────────────────────────────────────────────┤
│ Tool & Function Calling   │ Tools are defined in neutral JSON Schema; adapters map them to         │
│                           │ provider-specific tool schemas at runtime.                             │
├───────────────────────────┼────────────────────────────────────────────────────────────────────────┤
│ Streaming Protocols       │ Adapters normalize vendor SSE/chunk events into a standardized         │
│                           │ async iterator yielding typed `GenerationChunk` objects.               │
├───────────────────────────┼────────────────────────────────────────────────────────────────────────┤
│ Safety Classifiers        │ Vendor safety blocks are trapped and translated into normalized        │
│                           │ `ProviderSafetyException` records to prevent unhandled crashes.        │
├───────────────────────────┼────────────────────────────────────────────────────────────────────────┤
│ Cost & Usage Metadata     │ Raw vendor usage objects are mapped to normalized `CostTelemetry`       │
│                           │ dictionaries recording tokens, durations, and estimated costs.         │
└───────────────────────────┴────────────────────────────────────────────────────────────────────────┘
```

---

## Section 15 — Privacy, Consent, and Model Usage

For Kaivinai, privacy and artisan consent are not compliance checkboxes—they are foundational ethical constraints. Traditional craft techniques often constitute sensitive communal heritage, sacred ritual practices, or protected artisan intellectual property.

```
                 [ ARTISAN CONSENT & KNOWLEDGE RECORD ]
                                   │
                                   ▼
                 ┌───────────────────────────────────┐
                 │    CONSENT & USAGE FIREWALL       │
                 │  (Phase 5 Authorization Engine)   │
                 └─────────────────┬─────────────────┘
                                   │
         ┌─────────────────────────┴─────────────────────────┐
         ▼                                                   ▼
  [ RESTRICTED CRAFT KNOWLEDGE ]                     [ PUBLIC / ACCESSIBLE KNOWLEDGE ]
  • Sacred dye formulations                          • Public educational overviews
  • Secret mordant curing times                      • General tool descriptions
  • Explicit consent: "Internal Only"                • Explicit consent: "Public Learning"
         │                                                   │
         ▼                                                   ▼
  ┌───────────────────────────────┐                  ┌───────────────────────────────┐
  │ AUTHORIZED PROCESSING ONLY    │                  │ STANDARD VALIDATED APIS       │
  │ • Scope-compatible processing │                  │ • Scope-compatible processing │
  │ • Zero unauthorized retention │                  │ • Contract-bound privacy      │
  │ • Local or permitted endpoint │                  │ • Validated enterprise terms  │
  └───────────────────────────────┘                  └───────────────────────────────┘
```

### 15.1 Scope-Aware Provider Eligibility Principle
A provider/model execution path is eligible only when its data handling, retention, training use, human review, residency, and other relevant policies are compatible with the applicable consent and usage scope.

Kaivinai explicitly distinguishes distinct knowledge and data usage scopes:
1. **Unrestricted Knowledge**: Broad historical overviews, general material taxonomies, and public craft concepts whose dissemination is unconstrained.
2. **Learner-Accessible Knowledge**: Documented craft techniques consented for authenticated educational learners on Kaivinai, where third-party training remains prohibited.
3. **Restricted Craft Knowledge**: Sacred formulations, sensitive family or guild techniques, or internal community heritage where usage is tightly constrained.
4. **Evaluation-Only Material**: Benchmark and evaluation splits designated strictly for internal assessment, which must never be leaked or ingested into training corpora.
5. **Future Usage Scopes**: Extensible categories governed by community and institutional agreements.

A provider is disqualified for a particular execution path when its policies conflict with the applicable rights. Provider eligibility is not universally identical for every data class, preserving the Phase 5 distinction between access rights and usage rights.

### 15.2 Interaction with Phase 5 Authorization and Phase 6 Generation
- When Phase 5 retrieves an evidence bundle, it attaches the strict **Artisan Consent Policy** and usage rights to each record.
- **Restricted knowledge must never be sent to a model provider unless the applicable consent, access, and usage rights explicitly permit that processing path.**
- If consent, access, and usage rights do not explicitly permit transmission to an external model endpoint, the system routes the request exclusively to an authorized local execution path or executes a clean abstention. Under no circumstances may restricted knowledge bypass its processing and usage restrictions.

---

## Section 16 — Licensing and Deployment Governance

Model selection must prevent legal contamination of the Kaivinai platform through unvetted licenses, copyleft encumbrances, or restrictive terms of service.

```
┌─────────────────────────────────┬────────────────────────────────────────────────────────────────────────┐
│ MODEL CATEGORY                  │ GOVERNANCE REQUIREMENTS & VERIFICATION CHECKS                          │
├─────────────────────────────────┼────────────────────────────────────────────────────────────────────────┤
│ Commercial Cloud APIs           │ • Verify enterprise terms of service explicitly grant Kaivinai full   │
│ (e.g., Anthropic, Google Cloud, │   ownership and commercial exploitation rights to generated outputs.   │
│ OpenAI, Mistral)                │ • Verify explicit non-training clause in enterprise agreement.         │
│                                 │ • Verify no restrictive output-competition clauses that hinder         │
│                                 │   developing internal domain evaluation models.                        │
├─────────────────────────────────┼────────────────────────────────────────────────────────────────────────┤
│ Open Weights Models             │ • Permissive licenses (Apache 2.0, MIT, BSD) are pre-approved.         │
│ (e.g., Mistral, BGE, Whisper)   │ • OpenRAIL / Llama Community licenses: Must verify usage tier does     │
│                                 │   not exceed monthly active user thresholds and acceptable use clauses │
│                                 │   do not restrict cultural or educational documentation.               │
│                                 │ • Verify no copyleft viral provisions require open-sourcing the        │
│                                 │   entire platform database or core orchestration backend.              │
├─────────────────────────────────┼────────────────────────────────────────────────────────────────────────┤
│ Embedding Models & Indices      │ • Verify embedding model license permits permanent storage and        │
│                                 │   commercial querying of generated vector embeddings.                  │
│                                 │ • Verify no license revocation clauses apply to derived index vectors. │
├─────────────────────────────────┼────────────────────────────────────────────────────────────────────────┤
│ Benchmark & Training Datasets   │ • Verify datasets created for Phase 8 have clear artisan consent      │
│                                 │   for benchmarking and non-derivative evaluation use.                  │
│                                 │ • Prohibit ingesting scraped web benchmarks with uncertain licensing.  │
└─────────────────────────────────┴────────────────────────────────────────────────────────────────────────┘
```

---

## Section 17 — Cost and Latency Architecture

Kaivinai manages operating expenses and response times systematically without prematurely locking arbitrary performance targets.

### 17.1 The Correctness-First Tradeoff Principle
> **Engineering Axiom**: Correctness and evidence grounding take unconditional precedence over raw latency and per-token cost. If an answer requires an additional 2500ms validation pass to eliminate an ungrounded craft assertion, that latency is accepted. An ungrounded, hallucinated response delivered in 200ms is a critical system failure.

### 17.2 Latency and Cost Distribution Tracking
Rather than enforcing artificial universal thresholds, Kaivinai tracks empirical distributions across the execution lifecycle:

```
┌─────────────────────────┬──────────────────────────┬─────────────────────────────────────────────────────┐
│ EXECUTION STAGE         │ LATENCY METRICS TRACKED  │ COST DIMENSIONS MEASURED                            │
├─────────────────────────┼──────────────────────────┼─────────────────────────────────────────────────────┤
│ Audio Transcription     │ P50, P90, P99 audio      │ Cost per minute of audio processed;                 │
│ (ASR Ingestion)         │ processing latency       │ batch vs streaming cost differentials               │
├─────────────────────────┼──────────────────────────┼─────────────────────────────────────────────────────┤
│ Dense & Lexical Search  │ P50, P90, P95 retrieval  │ pgvector index compute cost;                        │
│ (Phase 5)               │ duration in milliseconds │ vector embedding generation cost per 1M characters  │
├─────────────────────────┼──────────────────────────┼─────────────────────────────────────────────────────┤
│ Late Reranking          │ P50, P90 reranking       │ Local GPU compute share or reranker API cost        │
│                         │ duration                 │ per candidate bundle evaluated                      │
├─────────────────────────┼──────────────────────────┼─────────────────────────────────────────────────────┤
│ Grounded Generation     │ Time-to-first-token      │ Input token cost (prompt + hydrated evidence);      │
│ (Phase 6)               │ (TTFT); total latency    │ output token cost; total cost per learner query     │
├─────────────────────────┼──────────────────────────┼─────────────────────────────────────────────────────┤
│ Grounding Validation    │ P50, P90, P95 validation │ Proposition extraction token cost; entailment       │
│                         │ duration                 │ classifier compute cost per proposition             │
├─────────────────────────┼──────────────────────────┼─────────────────────────────────────────────────────┤
│ End-to-End Learner Loop │ Full pipeline duration   │ Aggregate cost per verified, delivered answer       │
└─────────────────────────┴──────────────────────────┴─────────────────────────────────────────────────────┘
```

---

## Section 18 — Model Failure Taxonomy

To convert operational errors into systematic improvements, Kaivinai defines an exhaustive Model Failure Taxonomy. Every failure is classified, logged, and routed into Phase 8 regression suites.

```
┌─────────────────────────────────┬────────────────────────────────────────────────────────────────────────┐
│ FAILURE CATEGORY                │ SYSTEM DEFINITION & MANIFESTATION                                      │
├─────────────────────────────────┼────────────────────────────────────────────────────────────────────────┤
│ Hallucination                   │ Asserting a factual craft claim not present in master evidence.        │
├─────────────────────────────────┼────────────────────────────────────────────────────────────────────────┤
│ Unsupported Extraction          │ Ingestion candidate claim proposing steps absent in master video.      │
├─────────────────────────────────┼────────────────────────────────────────────────────────────────────────┤
│ Missed Evidence (False Negative)│ Failing to extract an essential craft condition, warning, or step.     │
├─────────────────────────────────┼────────────────────────────────────────────────────────────────────────┤
│ Attribution Corruption          │ Attributing Tradition A's practice to Artisan B, or misquoting artisan.│
├─────────────────────────────────┼────────────────────────────────────────────────────────────────────────┤
│ Language Drift                  │ Responding in English when Tamil was requested, or vice versa.         │
├─────────────────────────────────┼────────────────────────────────────────────────────────────────────────┤
│ Terminology Corruption          │ Translating native terms (e.g., rendering "கருங்காலி" as "black wood"  │
│                                 │ instead of preserving "Karungali" with botanical gloss).               │
├─────────────────────────────────┼────────────────────────────────────────────────────────────────────────┤
│ Visual Misinterpretation        │ Confusing raw materials (e.g., mistaking alum mordant for rice starch) │
│                                 │ or misidentifying motor action in master video frames.                 │
├─────────────────────────────────┼────────────────────────────────────────────────────────────────────────┤
│ Temporal Inversion              │ Inverting process sequence (e.g., stating to dye cloth before boiling). │
├─────────────────────────────────┼────────────────────────────────────────────────────────────────────────┤
│ Variation Collapse              │ Forcing artificial consensus across diverging artisan traditions.      │
├─────────────────────────────────┼────────────────────────────────────────────────────────────────────────┤
│ Contradiction Generation        │ Generating mutually contradictory assertions within a single answer.   │
├─────────────────────────────────┼────────────────────────────────────────────────────────────────────────┤
│ Unsafe Confidence               │ Expressing absolute certainty on ambiguous, untested craft steps.      │
├─────────────────────────────────┼────────────────────────────────────────────────────────────────────────┤
│ Structured Output Malformation  │ Emitting invalid JSON or failing to follow Pydantic extraction schema. │
├─────────────────────────────────┼────────────────────────────────────────────────────────────────────────┤
│ Provider Timeout / 5xx Outage   │ Network or provider infrastructure failure.                            │
├─────────────────────────────────┼────────────────────────────────────────────────────────────────────────┤
│ Rate-Limit / Quota Exhaustion   │ HTTP 429 or concurrent request limit reached on provider endpoint.     │
└─────────────────────────────────┴────────────────────────────────────────────────────────────────────────┘
```

### 18.1 Feedback Loop to Phase 8
Every verified occurrence of an AI failure during staging, human review, or monitored production triggers an automated workflow:
1. The execution trace, input payload, and failed output are packaged into an anonymized failure bundle.
2. A domain reviewer annotates the failure and generates a gold-corrected reference.
3. The bundle is converted into a regression test case and integrated into the next versioned release of the Phase 8 Benchmark Suite.

---

## Section 19 — Model Observability

Every AI model invocation generates structured telemetry captured by the backend orchestration layer.

### 19.1 Observability Telemetry Schema
```python
# Model Observability Log Record (Conceptual Contract)
ModelInvocationLog = {
    "trace_id": str,               # Correlation UUID
    "request_id": str,             # End-to-end learner query or ingestion job ID
    "capability": str,             # Capability invoked
    "provider_id": str,           # Provider adapter utilized
    "model_id": str,              # Model identifier
    "model_version": str,         # Immutable model checkpoint version
    "pipeline_version": str,      # Software release tag
    "config_version": str,        # Runtime configuration hash
    "input_modality": str,        # "TEXT", "AUDIO", "MULTIMODAL"
    "input_token_count": int,     # Billed or estimated input tokens
    "output_token_count": int,    # Billed or estimated output tokens
    "total_duration_ms": int,     # Latency in milliseconds
    "ttft_ms": int,               # Time to first token (for streaming)
    "validation_verdict": str,    # "PASSED", "REJECTED", "ABSTAINED", "BYPASSED"
    "fallback_invoked": bool,     # True if secondary fallback was triggered
    "fallback_reason": str,       # Reason for fallback (if applicable)
    "error_category": str,        # Null if success; failure category if failed
    "cost_usd": float             # Computed cost of invocation
}
```

### 19.2 Privacy-Safe Logging Boundaries
To respect artisan consent and learner privacy, Kaivinai strictly enforces:
- **Zero Logging of Sensitive Master Media in Plaintext**: Raw video frames and full master audio streams are never dumped into application log stores.
- **Payload Redaction**: Queries marked as private or restricted by artisan consent have their raw text redacted from centralized logging, recording only structural metadata, token counts, and validation verdicts.

---

## Section 20 — Model Security Architecture

Kaivinai treats AI models as probabilistic, untrusted execution components that must be defended against adversarial attack and accidental compromise.

```
       [ ADVERSARIAL INPUT / PROMPT INJECTION / POISONED MEDIA ]
                                   │
                                   ▼
       ┌────────────────────────────────────────────────────────┐
       │             INPUT SANITIZATION FIREWALL                │
       │  • Structural prompt isolation (Strict Jinja2 Escaping)│
       │  • Adversarial token pattern scanning                  │
       │  • Metadata stripping on uploaded media                │
       └───────────────────────────┬────────────────────────────┘
                                   │
                                   ▼
       ┌────────────────────────────────────────────────────────┐
       │             ISOLATED MODEL EXECUTION                   │
       │  • Zero tool-calling permissions to database or S3     │
       │  • Epistemic isolation (Model sees ONLY input bundle)  │
       └───────────────────────────┬────────────────────────────┘
                                   │
                                   ▼
       ┌────────────────────────────────────────────────────────┐
       │             OUTPUT GOVERNANCE GATEWAY                  │
       │  • Proposition decomposition & entailment verification │
       │  • Pydantic schema validation                          │
       │  • Secret / API key leakage scanning                   │
       │  • Model output remains UNTRUSTED DERIVED ARTIFACT     │
       └────────────────────────────────────────────────────────┘
```

### 20.1 Core Security Defenses
1. **Prompt Injection Mitigation**: Learner inputs and raw transcript texts are strictly treated as data, never as system instructions. Prompts use structured XML delimiters and typed JSON schema boundaries to prevent instruction hijacking.
2. **Adversarial Media & Visual Poisoning**: Master media ingested into Phase 4 undergoes rigorous format normalization (FFmpeg re-encoding to standardized H.264/AAC containers), stripping dangerous EXIF/metadata payloads.
3. **Zero Database / System Access for Generative Models**: Generative models have **zero direct database connections, zero S3 bucket credentials, and zero execution tool rights**. They receive only an in-memory, read-only `RetrievedEvidenceBundle` and return pure text.
4. **Secret Leakage Prevention**: Egress filters inspect all generated outputs for inadvertent leakage of system environment variables, database connection strings, or provider API keys.
5. **Epistemic Untrusted Status**: Under no circumstances is a model output trusted merely because it was produced. It remains an untrusted derived candidate until validated by the Grounding Validator or human reviewers.

---

## Section 21 — Experiment Management

Model evaluation in Phase 8 requires reproducible experiment tracking decoupled from proprietary platforms.

### 21.1 Experiment Tracking Framework
Every evaluation experiment records a standardized, immutable run manifest:

```
┌─────────────────────────────────────────────────────────────────────────────────┐
│ EXPERIMENT RUN MANIFEST                                                         │
├──────────────────────────┬──────────────────────────────────────────────────────┤
│ Experiment Run UUID      │ exp-20261008-grounding-eval-004                      │
│ Capability Tested        │ GROUNDED_GENERATION                                  │
│ Benchmark Suite Version  │ bench-kalamkari-v1.2 (Hash: sha256:e3b0c442...)      │
│ Candidate Models Tested  │ [Candidate A, Candidate B, Candidate C]              │
│ Pipeline Git Commit      │ commit-7a8f9c2d...                                   │
│ Prompt Template Hash     │ prompt-synthesis-v3.1 (Hash: sha256:1234abcd...)     │
│ Hyperparameter Config    │ {"temperature": 0.1, "top_p": 0.95, "max_tokens": 1024}│
├──────────────────────────┼──────────────────────────────────────────────────────┤
│ MEASURED RESULTS         │                                                      │
│ • Grounding Rate (ENT)   │ Candidate A: 96.1% | Candidate B: 91.4% | C: 88.0%   │
│ • Abstention F1          │ Candidate A: 0.94  | Candidate B: 0.88  | C: 0.79    │
│ • Terminology Retained   │ Candidate A: 100%  | Candidate B: 93%   | C: 84%     │
│ • P90 Latency            │ Candidate A: 2100ms| Candidate B: 1450ms| C: 3200ms  │
├──────────────────────────┼──────────────────────────────────────────────────────┤
│ QUALITATIVE FINDINGS     │ Candidate B collapsed variation between Sikalnayakanpet│
│                          │ and Kalahasti traditions. Candidate A preserved.     │
├──────────────────────────┼──────────────────────────────────────────────────────┤
│ ADJUDICATION VERDICT     │ Candidate A promoted to STAGED. B and C rejected.    │
└──────────────────────────┴──────────────────────────────────────────────────────┘
```

### 21.2 Product Decoupling
While MLflow serves as the initial open-source experiment tracking implementation, the architecture defines a neutral abstract interface (`ExperimentTracker`). Switching to another tracking backend (e.g., Weights & Biases, local JSON logs) requires modifying only the experiment adapter, with zero impact on benchmark evaluation code.

---

## Section 22 — Model Selection Decision Records

Every production model selection or replacement is permanently documented in `docs/DECISIONS.md`.

### 22.1 Standardized Decision Record Template
```markdown
### Model Selection Decision: [CAPABILITY_NAME] — [DATE]
- **Capability**: [e.g., Grounded Generation]
- **Selected Model & Version**: [e.g., Provider X / Model Y @ checkpoint Z]
- **Replaced Model**: [e.g., Previous Provider A / Model B]
- **Benchmark Suite Used**: [e.g., Phase 8 Benchmark Suite v1.2]
- **Empirical Rationale**:
  - Grounding Rate: [X% vs previous Y%]
  - Vernacular Terminology Preservation: [X% vs previous Y%]
  - Abstention Accuracy: [X% vs previous Y%]
  - Material Regressions Checked: [None observed across core craft tasks]
- **Privacy & Consent Status**: [Verified enterprise zero-retention SLA]
- **Licensing Status**: [Verified unencumbered commercial terms]
- **Designated Fallback**: [Provider M / Model N]
- **Configuration Approved**: [temperature=X, max_tokens=Y, timeout=Z ms]
- **Rollback Protocol**: [Instant revert to Previous Model via ENV config toggle]
```

---

## Section 23 — Model Replacement Process

Replacing a production model follows a disciplined, zero-downtime, regression-tested procedure.

```
  [1. NEW CANDIDATE ANNOUNCED]
                 │
                 ▼
  [2. ADAPTER INTEGRATION IN DEV BRANCH]
                 │
                 ▼
  [3. EXECUTE PHASE 8 BENCHMARK SUITE]
                 │
                 ▼
  [4. REGRESSION DIFF ANALYSIS]
                 │ 
                 ├─► If regressions observed in Grounding/Terminology: REJECT CANDIDATE
                 │
                 ▼ (Passes all checks)
  [5. ARCHITECTURAL & DOMAIN REVIEW]
                 │
                 ▼
  [6. SHADOW DEPLOYMENT IN STAGING]
                 │
                 ▼
  [7. PRODUCTION TOGGLE (CANARY / BLUE-GREEN)]
                 │
                 ▼
  [8. LIVE MONITORING OF TELEMETRY & AUDIT TRAILS]
                 │
                 ├─► If live anomaly detected: IMMEDIATE ROLLBACK TO PREVIOUS MODEL
                 │
                 ▼ (Confirmed stable)
  [9. COMMIT DECISION RECORD TO DECISIONS.MD]
```

*Invariance Principle*: Replacing a model never deletes historical traces. The retiring model's metadata remains permanently preserved in the execution archive to ensure past inferences remain auditable.

---

## Section 24 — Model Strategy Alternatives Analysis

Kaivinai evaluates six strategic architectural alternatives:

```
┌─────────────────────────────────┬──────────────────────┬────────────────────────────────────────────────────────┐
│ STRATEGIC ARCHITECTURE          │ VERDICT              │ COMPREHENSIVE ARCHITECTURAL TRADE-OFF                  │
├─────────────────────────────────┼──────────────────────┼────────────────────────────────────────────────────────┤
│ A. Single General-Purpose LLM   │ REJECTED             │ Catastrophic single point of failure; massive per-token│
│    (One API for everything)     │                      │ cost; lacks pgvector search capability; unable to       │
│                                 │                      │ validate its own outputs independently.                │
├─────────────────────────────────┼──────────────────────┼────────────────────────────────────────────────────────┤
│ B. Specialist Models Only       │ DEFERRED /           │ Optimal task specificity, but requires heavy self-     │
│    (Custom fine-tuned per task) │ UNJUSTIFIED          │ hosting GPU infrastructure and fine-tuning before      │
│                                 │                      │ establishing empirical baselines.                      │
├─────────────────────────────────┼──────────────────────┼────────────────────────────────────────────────────────┤
│ C. Hybrid Managed + Open/Local  │ RECOMMENDED          │ Balances state-of-the-art multimodal reasoning with    │
│    (Foundation APIs + Local)    │ TARGET               │ fast, cost-free, private local embeddings/validators.  │
│                                 │                      │ Provider-agnostic adapters prevent lock-in.            │
├─────────────────────────────────┼──────────────────────┼────────────────────────────────────────────────────────┤
│ D. Dynamic Runtime Routing      │ EXPERIMENTAL         │ Directs queries based on language/complexity. Adds     │
│    (Multi-provider routing)     │                      │ routing latency and orchestration complexity; evaluated│
│                                 │                      │ strictly as an optimization in Phase 8.                │
├─────────────────────────────────┼──────────────────────┼────────────────────────────────────────────────────────┤
│ E. Multi-Stage Cascades         │ ARCHITECTURALLY      │ Two-stage retrieval (FTS/Dense → Rerank) and two-stage │
│    (Pruning → Heavy Model)      │ ADOPTED              │ synthesis (Draft → Validate) provide verified safety.  │
├─────────────────────────────────┼──────────────────────┼────────────────────────────────────────────────────────┤
│ F. Specialist + Verifier        │ ARCHITECTURALLY      │ Grounded generation paired with independent entailment │
│    Architecture                 │ LOCKED               │ verification is the fundamental safety backbone.       │
└─────────────────────────────────┴──────────────────────┴────────────────────────────────────────────────────────┘
```

---

## Section 25 — Anti-Patterns

Kaivinai explicitly identifies sixteen model strategy anti-patterns that must never be permitted:

1. **Popularity-Driven Selection**: Choosing a model because it is trending on social media or leaderboards rather than benchmarking it on Kaivinai tasks.
2. **Direct Vendor SDK Scattering**: Importing `google.generativeai`, `anthropic`, or `openai` directly across application services instead of using abstract adapters.
3. **Epistemic Authority Imputation**: Treating generative model text as authoritative craft knowledge without human artisan verification.
4. **Generic Benchmark Reliance**: Justifying model promotion based on MMLU, GSM8K, or HumanEval scores unrelated to craft evidence grounding.
5. **Cost Optimization Ahead of Groundedness**: Switching to a cheaper model that exhibits higher hallucination or terminology corruption.
6. **Silent Model Drift**: Allowing managed API providers to auto-update model versions without pinning exact immutable checkpoints and running Phase 8 tests.
7. **Model Confidence as Truth**: Relying on model-emitted logprobs or verbalized confidence as proof of factual craft accuracy.
8. **Consensus as Verification**: Believing that because two distinct models generate the same assertion, it must be true.
9. **Vernacular Term Erasure**: Allowing translation or generation models to replace native craft terms with generic English industrial equivalents.
10. **Fallback Safety Circumvention**: Permitting a fallback model to bypass authorization filtering, consent checks, or grounding validation.
11. **Privacy Policy Credulity**: Accepting marketing claims of privacy without contractual enterprise zero-data-retention agreements.
12. **Premature Fine-Tuning**: Investing in fine-tuning before establishing rigorous prompt-engineered and RAG-grounded Phase 8 baselines.
13. **Unnecessary Self-Hosted GPU Farms**: Purchasing or provisioning expensive dedicated GPU clusters when managed APIs or lightweight CPU models suffice.
14. **Ensemble Inflation**: Adding multiple parallel models solely for architectural vanity, multiplying latency and operational cost.
15. **Universal Threshold Dogmatism**: Locking arbitrary numerical pass/fail thresholds into code rather than maintaining evolvable benchmark distributions.
16. **Incomplete Provenance Capture**: Failing to record sufficient decoupled provenance dimensions, rendering historical inferences un-auditable.

---

## Section 26 — Fine-Tuning Strategy

Kaivinai does not assume fine-tuning is an upfront architectural necessity. Instead, fine-tuning is governed by a rigorous **Empirical Ladder of Optimization**.

```
  [ STEP 1: ZERO-SHOT + STRUCTURED PROMPTING ]
  (Establish Phase 8 baseline using foundation model with strict schema)
                      │
                      ▼ (Evaluate: Does it meet quality criteria?)
  [ STEP 2: IN-CONTEXT RETRIEVAL GROUNDING (RAG) ]
  (Hydrate context with precise artisan evidence chunks and terminology glosses)
                      │
                      ▼ (Evaluate: Does it meet quality criteria?)
  [ STEP 3: FEW-SHOT IN-CONTEXT EXEMPLARS ]
  (Provide verified gold examples of Tamil craft extractions in prompt context)
                      │
                      ▼ (Evaluate: Gaps remain in domain vocabulary or style?)
  [ STEP 4: PARAMETER-EFFICIENT ADAPTERS (LoRA / QLoRA) ]
  (Train lightweight adapters strictly for specialized tasks: e.g., Tamil ASR or Terminology NLI)
                      │
                      ▼ (Evaluate: Is full model fine-tuning strictly necessary?)
  [ STEP 5: FULL SUPERVISED FINE-TUNING (SFT) ]
  (Executed ONLY with extensive artisan-approved gold datasets and proven ROI over Step 4)
```

### 26.1 Justification Gate for Fine-Tuning
Fine-tuning any model requires formal documented evidence:
- A completed Phase 8 benchmark run proving that Steps 1–3 failed to achieve acceptable terminology retention or entailment accuracy.
- A verified, artisan-approved training dataset partitioned strictly to prevent benchmark data leakage.
- Demonstrated compute budget and operational maintenance plan to host the fine-tuned checkpoint.

---

## Section 27 — Compatibility Audit with Phases 1–8

Phase 9 is rigorously audited against all previously locked architectural phases:

```
┌─────────────────────────┬────────────────────────────────────────────────────────────────────────┐
│ LOCKED PHASE            │ COMPATIBILITY AUDIT VERIFICATION                                       │
├─────────────────────────┼────────────────────────────────────────────────────────────────────────┤
│ Phase 1: Problem &      │ • Upholds artisan authority over traditional craft knowledge.          │
│ Product Foundations     │ • Preserves tacit physical craft skills without artificial distortion. │
│                         │ • Maintains learner pedagogical fidelity and transparency.             │
├─────────────────────────┼────────────────────────────────────────────────────────────────────────┤
│ Phase 2: System         │ • FastAPI remains the authoritative orchestration and security boundary│
│ Architecture            │ • Next.js remains presentation/client; zero direct model API access.   │
│                         │ • Provider abstraction strictly maintained behind adapter layer.       │
├─────────────────────────┼────────────────────────────────────────────────────────────────────────┤
│ Phase 3: PostgreSQL     │ • ZERO DATABASE SCHEMA CHANGES.                                        │
│ Data Architecture       │ • Required model metadata must use existing persistence structures     │
│                         │   where they are sufficient. Any future persistence requirement must   │
│                         │   be identified explicitly rather than assumed.                        │
├─────────────────────────┼────────────────────────────────────────────────────────────────────────┤
│ Phase 4: AI Ingestion   │ • SpeechToText and Extraction interfaces map directly to Phase 4.      │
│ Architecture            │ • Preserves immutable master media as canonical evidence.              │
│                         │ • Generates candidate claims; zero autonomous canonical promotion.     │
├─────────────────────────┼────────────────────────────────────────────────────────────────────────┤
│ Phase 5: Retrieval      │ • Embedding and Reranker interfaces map directly to Phase 5.           │
│ Architecture            │ • Fully compatible with pgvector dense vectors and PostgreSQL FTS.     │
│                         │ • Authorization firewalls cannot be bypassed by model fallbacks.       │
├─────────────────────────┼────────────────────────────────────────────────────────────────────────┤
│ Phase 6: Grounded       │ • GroundedGeneration and GroundingValidator contracts map to Phase 6.  │
│ Generation Architecture │ • Enforces proposition-level grounding firewall and 6 abstentions.     │
│                         │ • Generation validation has independent validation path; generator     │
│                         │   must never be sole authority for validating its own output.          │
├─────────────────────────┼────────────────────────────────────────────────────────────────────────┤
│ Phase 7: Multilingual   │ • Translation and Transliteration contracts map directly to Phase 7.   │
│ Architecture            │ • Native Tamil vernacular terminology preserved as protected strings.  │
│                         │ • Preserves all 9 proposition dimensions across translations.          │
├─────────────────────────┼────────────────────────────────────────────────────────────────────────┤
│ Phase 8: Evaluation     │ • Phase 8 benchmark suites serve as sole authority for model selection.│
│ Architecture            │ • Gold human/domain annotations remain authoritative ground truth.     │
│                         │ • Material regression reviews required prior to model promotion.       │
└─────────────────────────┴────────────────────────────────────────────────────────────────────────┘
```

---

## Section 28 — Final Architectural Classification

To ensure clarity across engineering, research, and governance teams, Phase 9 categorizes all decisions into five explicit categories:

### 1. LOCKED (Architectural Invariants)
- **Capability Contracts**: Application code depends exclusively on typed capability interfaces (`SpeechToTextProvider`, `EmbeddingProvider`, etc.).
- **Provider Abstraction**: All models sit behind normalized adapters, supporting managed, hosted open, and local backends.
- **Provenance Requirements**: All applicable provenance dimensions must be recorded for every inference; dimensions that are not applicable must not be fabricated. Sufficient metadata must exist to reproduce or audit results.
- **Evaluation-Driven Promotion**: Candidate promotion is adjudicated exclusively by Phase 8 Kaivinai-specific benchmark suites.
- **Governance Boundaries**: AI models possess zero epistemic authority over craft knowledge; outputs are derived artifacts until validated.
- **Fallback Safety**: Fallback paths must never bypass authorization, consent scopes, or grounding validation.
- **Authorization & Consent Enforcement**: Provider execution paths are eligible only when compatible with applicable consent/usage scopes; restricted knowledge cannot bypass processing restrictions.
- **Model Replaceability**: Replacing a model must not require changes to canonical knowledge, database schema, or capability-level application architecture.
- **Independent Validation Path**: Generation validation must have an independent validation path; generator is never the sole validation judge.
- **Zero Database Schema Changes**: No tables, migrations, or schema modifications are introduced.

### 2. EXPERIMENTAL (Empirically Evaluated via Phase 8)
- **Specific Model Candidates**: Which candidate model currently performs best for a capability (representative candidates evaluated in Phase 8; no commitments).
- **Routing**: Language routing, complexity routing, and risk-aware routing paradigms.
- **Cascades**: Two-stage retrieval pruning and multi-stage verification thresholds.
- **Specialist vs. Generalist Allocation**: Task division between generalist foundation models and specialized models.
- **Model Combinations**: Evaluating pairing of specific generator models with specific validator models.
- **Embedding Representation**: Dense vector models and text representation templates.
- **ASR Selection**: Speech recognition models for vernacular Tamil, code-mixed Tanglish, and craft acoustic environments.
- **VLM Selection**: Multimodal models for craft video and frame extraction.
- **Generation Model Selection**: Primary foundation models for grounded synthesis.
- **Validator Implementation**: Specific entailment models vs. deterministic proposition validators.

### 3. CONFIGURATION (Operational Parameters)
- **Decoding Parameters**: `temperature`, `top_p`, `max_output_tokens`, `seed`.
- **Concurrency & Limits**: Concurrency throttles, token bucket rate limits, request timeouts, and retry policies.
- **Candidate Pool Sizes**: Retrieval `top_k`, reranking depth, embedding batch size.
- **Operational Limits**: Frame sampling rates, beam search widths, audio chunk durations.

### 4. MODEL-SPECIFIC (Adapter Internal Details)
- **Provider SDK Details**: Vendor wire protocols, client library nuances, and HTTP headers.
- **Tokenizer Requirements**: Vendor-specific token counting algorithms and special tokens.
- **API-Specific Multimodal Formatting**: Base64 payloads vs. pre-signed S3 parts vs. provider file storage APIs.
- **Model-Specific Structured Output Mechanisms**: JSON schema constraints, tool/function calling formats, or guided regex grammar.
- **Model-Specific Safety Controls**: Suppressing vendor false-positive safety flags for craft processes (e.g., boiling dye mixtures).

### 5. DEFERRED (Intentionally Scheduled for Future Phases)
- **Fine-Tuning of Model Weights**: Parameter-efficient adapters (LoRA) or full SFT deferred pending Phase 8 baseline data.
- **Real-Time Learner Gesture Feedback**: Video analysis of learner tool manipulation and physical posture (Capability K).
- **Pronunciation Coaching**: Automated phonetic feedback for vernacular craft terminology.
- **Complex Multi-Model Consensus Algorithms**: Majority-voting ensembles deferred as two models agreeing does not establish craft truth.

---

## Section 29 — Final Consistency Audit & Status Statement

### 29.1 Consistency Checklist
1. **Zero Database Schema Changes**: Verified. No schema changes, migrations, or tables added.
2. **Zero Reopening of Phases 1–8**: Verified. All prior locked phases remain intact and respected.
3. **No Production Model Prematurely Selected**: Verified. Capabilities are defined; specific model assignments are strictly left to Phase 8 evaluation.
4. **Provider Abstraction Intact**: Verified. Complete adapter boundary designed.
5. **Model Provenance Remains Fully Traceable**: Verified. Decoupled provenance dimensions captured.
6. **Model, Pipeline, Config, Prompt, and Evaluation Versions Remain Distinct**: Verified. Dimensions are explicitly decoupled and never collapsed.
7. **Production Inference Not Incorrectly Required to Have Evaluation Dataset Identity**: Verified. Evaluation dataset identity is recorded for evaluation runs, not required for production inferences.
8. **Tamil & Multilingual Primacy**: Verified. Vernacular preservation and multi-script handling integrated throughout.
9. **Original Evidence Authoritative**: Verified. Master media remains the sole canonical evidence anchor.
10. **Model Output Remains Derived Until Governed**: Verified. Zero epistemic authority imputed to AI models.
11. **Fallback Cannot Bypass Authorization, Consent, or Grounding**: Verified. Safety firewall enforced across all degradation paths.
12. **Generator Cannot Be Sole Validator of Its Own Output**: Verified. Independent validation path invariant enforced.
13. **Provider Eligibility Remains Consent- and Usage-Scope Aware**: Verified. Scope-aware eligibility replaces universal disqualification.
14. **Restricted Knowledge Cannot Bypass Processing Restrictions**: Verified. Restricted knowledge processing bound strictly by explicit consent and usage rights.
15. **No Arbitrary Universal Numerical Thresholds**: Verified. Evaluation distributions replace rigid universal targets.
16. **No Zero-Hallucination or Absolute Correctness Guarantees**: Verified. Strict verification and graceful abstention replace impossible guarantees.
17. **Fine-Tuning Remains Deferred Pending Empirical Evidence**: Verified. Empirical ladder of optimization established.
18. **Self-Hosting Remains Optional and Evidence-Driven**: Verified. Hybrid hosting direction maintained without mandatory GPU infrastructure.
19. **Reproducibility Survives Model Replacement**: Verified. Historical trace auditability preserved.
20. **Historical Model Identity Remains Auditable**: Verified. Retiring models remain archived in execution metadata.
21. **Phase 8 Remains Empirical Authority for Model Comparison**: Verified. Model promotion gated solely by Phase 8 benchmark results.

### 29.2 Status Statement
**PHASE 9: MODEL STRATEGY & SELECTION ARCHITECTURE — LOCKED**

---
*End of Phase 9 Specification Document.*
