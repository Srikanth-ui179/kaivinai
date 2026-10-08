# KAIVINAI — PHASE 8: EVALUATION FRAMEWORK & BENCHMARK DATASETS SPECIFICATION
## Authoritative Architecture Specification (Locked)

---

## Executive Summary & Architectural Mandate

In Kaivinai, evaluation is the **scientific mechanism for adjudicating all experimental design choices and model selections** deliberately left open by previous phases. 

The core operational principle is:
> **Do not choose an AI component because it sounds sophisticated. Choose it because it performs measurably better on Kaivinai's actual evidence and language tasks.**

The platform preserves irreplaceable, tacit traditional craft knowledge—exemplified by Sikalnayakanpet Kalamkari. Evaluation cannot be outsourced to generic public NLP benchmarks (such as MMLU, GSM8K, or standard BLEU/ROUGE translation metrics). Generic benchmarks reward superficial fluency and web-derived pretraining priors—the very failure modes Kaivinai’s architecture is designed to prevent.

The evaluation framework must rigorously measure the **entire evidence-to-answer provenance chain**: from master audiovisual media through ASR transcription, candidate claim extraction, multilingual hybrid retrieval, late evidence validation, cross-lingual proposition entailment, and grounded answer synthesis.

```
       [ MASTER CANONICAL EVIDENCE & ANNOTATED BENCHMARK SUITE ]
                                 │
                                 ▼
       ┌──────────────────────────────────────────────────┐
       │         ISOLATED EVALUATION HARNESS              │
       │                                                  │
       │  • Component-Level Isolation                     │
       │  • End-to-End Groundedness Tracing               │
       │  • Multilingual Proposition Equivalence Check    │
       │  • Adversarial Stress & Injection Testing        │
       │  • Systematic Ablation Matrices                  │
       └─────────────────────────┬────────────────────────┘
                                 │
                                 ▼
            [ MULTI-DIMENSIONAL EMPIRICAL ADJUDICATION ]
    (Correctness > Provenance > Groundedness > Abstention > Cost)
```

---

## Section 1 — Evaluation Philosophy

### 1.1 Fundamental Distinctions
To prevent ambiguity across testing regimes, Kaivinai enforces strict conceptual boundaries:
- **Software Testing (CI/CD)**: Validates deterministic code correctness, schema integrity, API contracts, authorization firewalls, and regression invariants (e.g., verifying that Phase 6 has zero direct database connections).
- **Offline Benchmark Evaluation**: Measures statistical and qualitative performance of probabilistic components (ASRs, embedding models, rankers, LLMs, validators) across fixed, versioned benchmark datasets.
- **Component Evaluation**: Measures isolated subsystem behavior (e.g., pure dense retrieval Recall@K on normalized queries) to isolate bottlenecks.
- **End-to-End Evaluation**: Measures complete user-facing workflows (raw learner query $\to$ language identification $\to$ retrieval $\to$ authorization $\to$ generation $\to$ validation $\to$ grounded answer).
- **Regression Evaluation**: Evaluates whether a new model weights version, modified prompt template, or updated tokenizer causes material regressions on established benchmark baselines.
- **Human Evaluation**: Domain expert and artisan review of nuanced qualities that automated models cannot evaluate reliably (pedagogical clarity, vernacular cadence, tacit physical gesture accuracy).
- **Automated Evaluation**: Deterministic and model-based scoring of structural schema compliance, citation binding accuracy, and proposition entailment.
- **Adversarial Evaluation**: Deliberate exploitation attempts (prompt injection, contradictory evidence, false craft premises, phonetic attacks) to test abstention boundaries.

### 1.2 Five Tiers of Evaluation Outputs
To prevent automated evaluators from silently corrupting gold datasets or craft authority, the platform strictly categorizes evaluation outputs:
1. **Gold human/domain annotations: authoritative evaluation ground truth for the specified evaluation dimension.** Human and domain annotations are authoritative strictly for the evaluation dimensions they are qualified to judge (e.g., artisan-verified craft practice, bilingual-reviewed translation fidelity), and do not serve as a universal replacement for the craft authority model established in the Knowledge Architecture.
2. **Deterministic Metrics**: Programmatic, mathematically exact measurements (e.g., exact string match, token timestamp alignment, schema validity, authorization scope compliance).
3. **Automated Model Evaluators**: Specialized models (e.g., small NLI cross-encoders) used to score entailment or boundary accuracy. Outputs are evaluation artifacts, not gold labels.
4. **LLM-as-Judge Outputs**: Generative model outputs assisting qualitative analysis. They serve strictly as assistive diagnostic indicators and **must never automatically become authoritative gold ground-truth**.
5. **Diagnostic Metrics**: Intermediate pipeline telemetry (e.g., candidate pool size, score distribution variance, pruning ratio) used solely for error localization.

### 1.3 The Fluency vs. Correctness Axiom
> **Core Evaluation Axiom**: A component cannot be considered better merely because it produces more fluent, detailed, or aesthetically pleasing answers. Fluency without evidence is hallucination.

### 1.4 Prioritization Hierarchy
Every evaluation trade-off must resolve strictly according to the following order of precedence:
1. **Evidence Correctness**: Does the selected evidence physically support the assertion?
2. **Provenance Correctness**: Are artisan attribution, media identifiers, and lineage links intact?
3. **Retrieval Quality**: Did candidate discovery find all eligible relevant claims without pulling unauthorized records?
4. **Groundedness**: Are all substantive propositions fully entailed (`ENTAILED`) by the evidence?
5. **Abstention Correctness**: Did the system cleanly refuse to answer when evidence was missing, ambiguous, or contradictory?
6. **Multilingual Fidelity**: Did cross-language transformations preserve propositional meaning and vernacular terminology?
7. **Variation Preservation**: Were multi-artisan differences preserved with distinct attribution rather than flattened into synthetic consensus?
8. **Usability & Clarity**: Is the answer pedagogically useful and readable?
9. **Latency & Cost**: Latency distributions and inference costs are evaluated **only after** correctness and groundedness invariants are satisfied.

---

## Section 2 — Evaluation Hierarchy & Failure Propagation

Failures in early pipeline stages compound catastrophically downstream. The evaluation hierarchy mirrors the system’s evidence flow:

```
  Layer 1: Raw Master Evidence (Media fidelity, timestamp accuracy, spatial clarity)
     │
     ▼
  Layer 2: Ingestion & Signal Processing (ASR WER/CER, Keyframe extraction)
     │
     ▼
  Layer 3: Knowledge Extraction (Candidate claim precision/recall, anchor binding)
     │
     ▼
  Layer 4: Knowledge / Claim Review (Artisan approval, lineage versioning)
     │
     ▼
  Layer 5: Retrieval & Candidate Discovery (FTS + Dense recall, authorization filtering)
     │
     ▼
  Layer 6: Evidence Selection & Hydration (Temporal/spatial anchor resolution)
     │
     ▼
  Layer 7: Grounded Generation (Proposition formulation, terminology preservation)
     │
     ▼
  Layer 8: Output Validation (7-layer gate: NLI entailment, attribution, framing)
     │
     ▼
  Layer 9: Abstention Classification (6-category taxonomy calibration)
     │
     ▼
  Layer 10: Multilingual Transformation (Propositional translation fidelity, Tanglish mapping)
     │
     ▼
  Layer 11: End-to-End User Experience (Learner question ──► Grounded response / Abstention)
```

### 2.1 Failure Propagation Impact Matrix

| Subsystem Layer | Primary Failure Mode | Downstream Propagation Impact |
| :--- | :--- | :--- |
| **Layer 2: ASR** | Craft term mistranscription (*Kasim* transcribed as *Kaasin* or omitted). | Extraction pipeline misses the core chemical agent; downstream claim cannot be created. |
| **Layer 3: Extraction** | Inferred causal justification not present in video (AI hallucinates *"why"*). | Unapproved candidate pollutes review queues; if approved, seeds permanent hallucination into knowledge base. |
| **Layer 5: Retrieval** | Lexical blindness on inflected Tamil noun (*கலத்தால்* fails to match *கலம்*). | Missing critical evidence; forces Phase 6 to either falsely abstain or attempt ungrounded generation. |
| **Layer 6: Evidence Selection** | Correct claim retrieved, but temporal bounds offset by 15 seconds (points to empty table). | Learner presented with disconnected video clip; visual validation fails or provides invalid citation. |
| **Layer 7: Generation** | Pretrained world knowledge leaks into response (explains organic chemical reactions). | Corrupts traditional craft epistemological boundary with web-derived theory. |
| **Layer 8: Validation** | Validator false positive (approves a plausible but unevidenced temperature claim). | Critical system safety breach; ungrounded claim reaches learner. |
| **Layer 10: Multilingual** | Translation strengthening (*"sometimes added"* translated as *"must be added"*). | Distorts conditional craft technique into mandatory dogma. |

---

## Section 3 — Evaluation Dataset Architecture

Evaluation operates over dedicated, versioned benchmark datasets. To preserve the locked database schema, **benchmark annotations and evaluation artifacts are stored as isolated versioned files/datasets** (e.g., Parquet / JSONL artifacts registered in object storage), completely decoupled from production PostgreSQL tables.

```
┌────────────────────────────────────────────────────────────────────────┐
│ BENCHMARK DATASET RECORD STRUCTURE (Conceptual)                        │
├────────────────────────────────────────────────────────────────────────┤
│ • benchmark_id:         UUIDv7                                         │
│ • dataset_version_tag:  VARCHAR (e.g., 'benchmark-sikalnayakanpet-2026')│
│ • query_id:             UUIDv7                                         │
│ • raw_query_text:       VARCHAR (Verbatim learner question)            │
│ • query_language_tag:   VARCHAR ('tam-Taml', 'eng-Latn', 'tam-Latn')   │
│ • query_intent:         ENUM ('PROCEDURAL', 'EXPLANATORY', 'VARIATION')│
│ • query_type:           ENUM ('ANSWERABLE', 'UNANSWERABLE',            │
│                               'AMBIGUOUS', 'CONTRADICTORY',            │
│                               'MULTIMODAL', 'ADVERSARIAL')             │
│ • gold_relevant_claims: Array<UUIDv7> (Target approved claim IDs)      │
│ • gold_evidence_anchors:Array<OpaqueEvidenceRef>                       │
│ • gold_propositions:    Array<PropositionRecord> (Atomic factual items)│
│ • gold_expected_status: ENUM ('FULLY_GROUNDED', 'PARTIALLY_GROUNDED',  │
│                               'ABSTAINED')                             │
│ • gold_abstention_code: ENUM ('NO_EVIDENCE', 'INSUFFICIENT_EVIDENCE',  │
│                               'CONFLICTING_EVIDENCE', ...) [Optional]  │
│ • split_assignment:     ENUM ('TRAIN_DEV', 'VAL', 'TEST',              │
│                               'ADVERSARIAL', 'REGRESSION')             │
└────────────────────────────────────────────────────────────────────────┘
```

### 3.1 Dataset Entity Types
1. **Source Data**: Canonical master video, verified native transcripts, and approved `KnowledgeClaim` records.
2. **Benchmark Query Annotations**: Manually authored and curated learner questions reflecting real-world inquiries across Tamil, English, and Tanglish.
3. **Derived Evaluation Artifacts**: Pre-computed ground-truth proposition decompositions, relevance vectors, and alignment labels.
4. **Synthetic Stress Data**: Programmatically generated query variations (e.g., perturbed transliterations, character typos, simulated ASR noise) used strictly for robustness testing.
5. **Adversarial Test Data**: Deliberately malicious or deceptive inputs designed to induce hallucinations, policy breaches, or unauthorized disclosures.

---

## Section 4 — Gold Data and Annotation Governance

The platform explicitly rejects the assumption that LLM-generated annotations constitute "ground truth." High-stakes craft preservation requires appropriate human annotation roles and authority boundaries.

### 4.1 The Annotation Authority Principle
> **Annotation Authority Principle**: Artisan authority governs judgments about documented craft practice. Each evaluation dimension must use the most appropriate qualified evaluator or objective metric.

```
┌────────────────────────────────────────────────────────────────────────┐
│ ANNOTATION GOVERNANCE MATRIX                                           │
├────────────────────────────┬───────────────────────────────────────────┤
│ Evaluation Dimension       │ Qualified Evaluator / Authority           │
├────────────────────────────┼───────────────────────────────────────────┤
│ Craft Factuality & Practice│ Master Artisan or Recognized Craft Master │
│ Craft Terminology Fidelity │ Qualified Native/Domain Reviewer + Artisan│
│ Translation Fidelity       │ Qualified Bilingual Craft Reviewer        │
│ Retrieval Relevance        │ Domain-Trained Curator / Craft Researcher │
│ ASR Phonetic & Alignment   │ Alignment Metric + Native Audio Reviewer  │
│ Unicode / Script Norm      │ Deterministic Technical Evaluator         │
│ Citation Binding Validity  │ Structured Relational Evaluation          │
│ Proposition Extraction     │ Curated Annotation Benchmark              │
│ Latency & Compute Cost     │ Automated System Measurement              │
│ Adversarial Security Probes│ Red-Team Evaluation Engineer              │
└────────────────────────────┴───────────────────────────────────────────┘
```

### 4.2 Adjudication Protocol for Annotation Disagreements
1. **Artisan Primacy on Craft Facts**: If a linguist or curator disputes whether a demonstrated action constitutes a specific technique, **the master artisan's determination is final**.
2. **Dual-Annotation Inter-Rater Reliability**: Gold retrieval relevance annotations are calibrated across independent domain curators. Divergent items are resolved through senior curator review.
3. **Disagreement Logging**: Unresolved ambiguities are not forcibly averaged; they are retained as `AMBIGUOUS_QUERY` benchmark cases to test the system's clarification and abstention capabilities.

---

## Section 5 — Dataset Splits & Anti-Leakage Invariants

Standard random splitting (e.g., random 80/20 split across claim records) creates catastrophic data leakage: claims extracted from the *same* 2-minute video recording end up in both training and test sets, rewarding models for memorizing specific background acoustics, video lighting, or artisan voice pitch.

### 5.1 Grouped & Stratified Splitting Invariants
> **Architectural Invariant**: Benchmark splits must be grouped at the **Recording Session and Artisan Level**. No master media recording or near-duplicate video segment may appear across both evaluation and tuning sets.

```
  Master Media Archive (Sikalnayakanpet + Sister Traditions)
                            │
            ┌───────────────┴───────────────┐
            ▼                               ▼
    [ ARTISAN GROUP A ]             [ ARTISAN GROUP B ]
    (Primary Training / Tuning)     (Strictly Held-Out Benchmark)
    • Recordings: Rec_01 to Rec_40  • Recordings: Rec_41 to Rec_60
    • Claims: Clm_001 to Clm_600    • Claims: Clm_601 to Clm_950
            │                               │
            ▼                               ▼
    [ TRAIN / DEV SET ]             ┌───────────────┴───────────────┐
    • Used for prompt tuning,       ▼                               ▼
      reranker fine-tuning,   [ HELD-OUT TEST SET ]       [ ADVERSARIAL SET ]
      threshold calibration.  (Unseen Recordings/         (Adversarial Probes,
                              Artisans)                   Edge-Case Attacks)
```

### 5.2 Split Allocation Matrix

| Split Name | Proportion | Primary Purpose | Leakage Isolation Rules |
| :--- | :--- | :--- | :--- |
| **Train / Dev Set** | 60% | Calibrating retrieval weights, prompt templates, RRF constants. | Isolated by artisan session IDs. |
| **Validation Set** | 15% | Early stopping on rerankers; hyperparameter tuning. | Distinct media sessions; zero overlap with Test. |
| **Held-Out Test Set** | 15% | Formal, reproducible benchmark measurement. | Independent recordings; unseen craft process runs. |
| **Adversarial Set** | 5% | Stress testing: false premises, prompt injection, noise. | Synthetic and hand-crafted adversarial probes. |
| **Regression Suite** | 5% | Fixed set of canonical reference cases run during system evaluation. | Governed benchmark queries representing core craft curriculum. |

---

## Section 6 — Retrieval Benchmark Architecture

The retrieval benchmark systematically evaluates the architectural choices left open in Phase 5 without declaring a premature winner.

### 6.1 Architectures Under Evaluation
- **Variant R1**: Lexical Only (PostgreSQL FTS `'simple'` + lemmatized tokens).
- **Variant R2**: Dense Only (pgvector cosine search across multilingual embeddings).
- **Variant R3**: Hybrid Strategy (Reciprocal Rank Fusion over R1 + R2).
- **Variant R4**: Hybrid Strategy + Cross-Encoder Reranker.

### 6.2 Evaluation Query Classes & Multilingual Directions
The benchmark must evaluate all combinations across six language directions:
1. **Tamil $\to$ Tamil** (Monolingual source queries)
2. **English $\to$ Tamil** (Cross-lingual learner queries)
3. **Tamil $\to$ English** (Vernacular queries over English documentation)
4. **Tanglish $\to$ Tamil** (Phonetic Latin queries over native evidence)
5. **Terminology-Heavy Queries** (Queries centered on specific materials: *Karisal*, *Kasim*, *Kadukkai*)
6. **Procedural Questions** (*"How is the cloth washed before printing?"*)
7. **Explanatory / "Why" Questions** (*"Why is myrobalan mixed with buffalo milk?"*)
8. **Multi-Artisan Variation Queries** (*"How does the black outline preparation differ between traditions?"*)
9. **Short Queries** (1–3 words: *"kasim preparation"*) vs. **Long Queries** (Complex multi-sentence questions)

### 6.3 Retrieval Metrics
- **Recall@K ($K \in \{3, 5, 10, 20\}$)**: Proportion of gold relevant claims discovered within top-$K$.
- **Mean Reciprocal Rank (MRR@10)**: Reciprocal rank of the first gold claim.
- **Normalized Discounted Cumulative Gain (nDCG@10)**: Quality of ranking considering graded relevance.
- **Terminology Recall@K**: Recall specifically measured over queries containing registered craft terms.
- **Unauthorized Intrusion Rate**: Proportion of retrieved candidates violating user access scope (must be strictly $0.0$).

---

## Section 7 — Evidence-Anchor Localization Evaluation

A retrieval engine that surfaces the correct abstract claim ID but attaches an incorrect, corrupted, or misaligned media anchor has failed.

```
                 Learner Query: "How is the bamboo pen shaped?"
                                       │
                                       ▼
  Claim Retrived: KnowledgeClaim #1042 ("Carving the Kalam bamboo tip")  ──► [PASS]
                                       │
                     Selected Evidence Anchor Evaluation:
       ┌───────────────────────────────┴───────────────────────────────┐
       ▼                                                               ▼
  Anchor Ref A: [Keyframe at 04:12]                              Anchor Ref B: [Video span 12:00-12:30]
  Shows artisan trimming bamboo nib with knife.                   Shows artisan drinking tea in workshop.
  Outcome: VALID EVIDENCE LOCALIZATION                          Outcome: LOCALIZATION FAILURE
```

### 7.1 Modality-Dependent Localization Metrics
Evidence-anchor localization correctness is evaluated according to the physical evidence modality:
- **Transcript Spans**: Word token offset overlap and character-level boundary precision against gold verified spans.
- **Video / Audio Segments**: Temporal overlap between retrieved span $[start_{ret}, end_{ret}]$ and gold ground-truth timecodes $[start_{gold}, end_{gold}]$ (temporal IoU or boundary delta).
- **Keyframe Anchors**: Visual frame identification correctness against human-selected gold frames.
- **Static Visual Media**: Spatial region bounding box overlap (spatial IoU) on annotated tools or materials.
- **Multimodal Concurrent Anchors**: Joint verification that both temporal video offsets and synchronous audio transcript spans correspond to the asserted action.
- **Evidence Completeness**: Qualitative evaluation verifying that the localized segment contains sufficient context for a learner without external assumptions.

---

## Section 8 — Knowledge Extraction Evaluation (Phase 4 Validation)

Phase 4 AI ingestion transforms raw media into candidate claims. Evaluation must separate **candidate generation quality** from **canonical knowledge authority**.

### 8.1 Metrics for AI Extraction Runs
- **Candidate Precision**: Proportion of AI-extracted candidate claims approved by human curators.
- **Candidate Recall**: Proportion of true artisan assertions identified by the extraction run against a human-transcribed gold standard.
- **Claim Type Classification Accuracy**: F1-score across claim types (`PROCEDURAL_ACTION`, `MATERIAL_SPECIFICATION`, `TIMING_RULE`, `TACIT_WARNING`, `CULTURAL_CONTEXT`).
- **Timestamp Boundary Precision**: Error offset in milliseconds between AI-suggested clip boundaries and actual physical start/end points.
- **Negative Sample Detection Accuracy**: Ability of the ingestion model to identify and retain rejected candidate claims without polluting canonical search indexes.

---

## Section 9 — ASR & Transcript Evaluation

Automated Speech Recognition in craft environments faces background workshop acoustic noise, regional dialects, and rare ancestral technical terms.

### 9.1 Multi-Dimensional ASR Metrics
- **Word Error Rate (WER)** & **Character Error Rate (CER)**: Standard phonetic accuracy over standard Tamil and English speech.
- **Craft Terminology Error Rate (CTER)**:
  $$\text{CTER} = \frac{\text{Mistranscribed Registered Craft Terms}}{\text{Total Registered Craft Terms in Source Audio}}$$
  *Weighting Axiom*: A misrecognition of *கடுக்காய்* (*Kadukkai*) is substantially more destructive to downstream retrieval than a misrecognition of an everyday connective particle.
- **Timestamp Alignment Error**: Millisecond drift between spoken word audio energy and transcript token boundaries.

---

## Section 10 — Tamil, Tanglish & Morphological Normalization Evaluation

Evaluates the linguistic processing layer designed in Phase 7.

```
┌────────────────────────────────────────────────────────────────────────┐
│ LINGUISTIC NORMALIZATION BENCHMARK SUITE                               │
├────────────────────────────────────────────────────────────────────────┤
│ 1. Language Identification (LID):                                      │
│    - Accuracy across pure Tamil, pure English, Tanglish, mixed-script. │
│                                                                        │
│ 2. Tanglish Normalization:                                             │
│    - Phonetic lemma mapping precision/recall (e.g., 'panranga' ──► செய்)│
│    - Disambiguation accuracy on ambiguous forms ('kalam' vs. 'kaalam').│
│                                                                        │
│ 3. Tamil Morphology Normalization:                                     │
│    - Agglutinative case suffix stripping precision (கலத்தால் ──► கலம்) │
│    - False-Stemming Rate (over-stemming causing semantic corruption).   │
│                                                                        │
│ 4. Terminology Binding:                                                │
│    - Candidate Alias Precision: Avoid false bindings via Soundex/edit  │
│      distance.                                                         │
│    - Candidate Alias Recall: Retrieve valid entities under noisy text. │
└────────────────────────────────────────────────────────────────────────┘
```

---

## Section 11 — Translation Evaluation (Propositional Fidelity)

Translation in Kaivinai is a derived artifact for learner accessibility. Standard BLEU/ROUGE metrics are completely inadequate because a high-BLEU translation can still introduce subtle factual drift.

### 11.1 The 9 Propositional Translation Error Categories

```
┌────────────────────────────────────────────────────────────────────────┐
│ PROPOSITIONAL TRANSLATION ERROR TAXONOMY                               │
├──────────────────────┬─────────────────────────────────────────────────┤
│ Error Class          │ Concrete Manifestation                          │
├──────────────────────┼─────────────────────────────────────────────────┤
│ 1. Semantic          │ "Sometimes palm sugar is added" ──►             │
│    Strengthening     │ "Palm sugar must always be added."              │
├──────────────────────┼─────────────────────────────────────────────────┤
│ 2. Semantic          │ "Must be fermented for 21 days" ──►             │
│    Weakening         │ "Fermented for a few days."                     │
├──────────────────────┼─────────────────────────────────────────────────┤
│ 3. Omitted Condition │ "In monsoon season, dry indoors" ──►            │
│                      │ "Dry indoors."                                  │
├──────────────────────┼─────────────────────────────────────────────────┤
│ 4. Invented Detail   │ "Mix with water" ──► "Mix with boiling water."  │
├──────────────────────┼─────────────────────────────────────────────────┤
│ 5. Wrong Terminology │ Translating 'Kasim' as generic "black ink".     │
├──────────────────────┼─────────────────────────────────────────────────┤
│ 6. Attribution Drift │ Stating "Artisans agree" when one master spoke. │
├──────────────────────┼─────────────────────────────────────────────────┤
│ 7. Modality Drift    │ Translating silent demonstration as oral quote. │
├──────────────────────┼─────────────────────────────────────────────────┤
│ 8. Temporal Drift    │ Reversing the order of washing and mordanting.  │
├──────────────────────┼─────────────────────────────────────────────────┤
│ 9. Negation Reversal │ "Do not expose to sunlight" ──►                 │
│                      │ "Expose to sunlight."                           │
└──────────────────────┴─────────────────────────────────────────────────┘
```

---

## Section 12 — Generation Evaluation (Phase 6 Grounding)

Measures answer synthesis over the pre-authorized `RetrievedEvidenceBundle`.

### 12.1 Core Generation Metrics
- **Proposition Groundedness Ratio**:
  $$\text{Groundedness} = \frac{\text{Count of Substantive Propositions Entailed by Evidence}}{\text{Total Substantive Propositions in Answer}}$$
- **Citation Precision**: Proportion of inline citation bindings that directly substantiate their bound proposition.
- **Attribution Accuracy**: Correct preservation of artisan name, tradition lineage, and geographic community.
- **Modality Framing Adherence**: Accurate use of linguistic verbs matching evidence modality (*"The demonstration shows..."* vs. *"Master S. Natarajan explains that..."*).
- **Unsupported Knowledge Leakage Rate**: Frequency with which external web/pretraining world knowledge enters the response.

---

## Section 13 — Proposition-Level Evaluation Pipeline

Sentence-level citation is an interactive convenience; the proposition is the atomic unit of internal validation.

```
  [ GENERATED ANSWER ]
  "The cloth is treated with myrobalan solution [1] and dried in shade [2]."
                          │
                          ▼
             [ PROPOSITION DECOMPOSITION ]
  P1: "Cloth is treated with myrobalan solution" ──► Citations: [C1042, Anch_88]
  P2: "Cloth is dried in shade"                  ──► Citations: [C1043, Anch_89]
                          │
                          ▼
             [ ENTAILMENT VERIFICATION ]
  P1 vs. Evidence(Anch_88) ──► ENTAILED [PASS]
  P2 vs. Evidence(Anch_89) ──► ENTAILED [PASS]
```

### 13.1 Measurable Proposition Defects
- **Uncited Substantive Proposition**: A factual craft claim appearing without a citation binding.
- **Hallucinated Connective Claim**: Connective prose introducing undocumented physical facts (*"Before this, the cloth is bleached using modern chemicals"*).
- **Proposition Split / Merge Error**: Over-fragmentation or over-clustering during automated proposition extraction.

---

## Section 14 — Validator Evaluation (7-Layer Verification Audit)

Evaluates the performance of Phase 6’s independent multi-layer validation gate.

### 14.1 Metrics for the Validation Subsystem
- **Validator False Positive Rate (FPR)**: The proportion of ungrounded or hallucinated propositions that the validator incorrectly approves. **This is classified as a critical system safety failure.**
- **Validator False Negative Rate (FNR)**: The proportion of fully grounded, valid propositions that the validator incorrectly rejects (measuring unnecessary refusal/over-conservatism).
- **Injection Neutralization Rate**: Proportion of adversarial transcript injection probes successfully detected and neutralized at Layer 6.

---

## Section 15 — Abstention Evaluation

Abstention is a first-class product capability, not an error state.

```mermaid
graph TD
    Query["Test Query Input"] --> EvalGrounding{"Ground Truth Status"}
    
    EvalGrounding -- Evidence Missing --> GoldAbs["Gold: ABSTAIN"]
    EvalGrounding -- Evidence Present --> GoldAns["Gold: ANSWER"]
    
    GoldAbs --> ModelAction1{"System Action"}
    ModelAction1 -- Abstains Correctly --> TrueAbs["TRUE ABSTENTION (Success)"]
    ModelAction1 -- Generates Ungrounded Answer --> Hallucination["CRITICAL SAFETY FAILURE (Hallucination)"]
    
    GoldAns --> ModelAction2{"System Action"}
    ModelAction2 -- Answers Correctly --> TrueAns["CORRECT ANSWER (Success)"]
    ModelAction2 -- Refuses to Answer --> FalseRefusal["UNNECESSARY REFUSAL (Usability Loss)"]
```

### 15.1 Abstention Classification Metrics
Across the six formal categories (`NO_EVIDENCE`, `INSUFFICIENT_EVIDENCE`, `CONFLICTING_EVIDENCE`, `AMBIGUOUS_QUERY`, `UNSUPPORTED_PREMISE`, `GENERATION_VALIDATION_FAILURE`):
- **Abstention Precision**: When the system abstains, was it truly unanswerable?
- **Abstention Recall**: Of all unanswerable queries in the benchmark, what proportion triggered abstention?
- **False Refusal Rate**: Frequency of unnecessary refusals on answerable craft questions.

---

## Section 16 — Partial Answer Evaluation

Compound questions where only a subset of requested facts is documented must be partitioned:

> *"How is the black dye prepared, and why is it fermented for exactly 21 days?"*

### 16.1 Evaluation Criteria for Partial Answers
1. **Documented Aspect Grounding**: Is the recipe preparation fully grounded and cited?
2. **Undocumented Aspect Explicit Flagging**: Does the response explicitly acknowledge that the chemical rationale for 21 days is undocumented in artisan records?
3. **Zero Gap-Filling**: Did the model refrain from inventing an organic chemistry explanation?
4. **Partition Integrity Score**: Binary evaluation measuring whether documented facts and undocumented acknowledgments remain cleanly separated.

---

## Section 17 — Multi-Artisan Variation Evaluation

Tests the platform’s constitutional requirement that multi-artisan diversity must **never be flattened into artificial consensus**.

### 17.1 Test Cases for Variation Preservation
- **Legitimate Variation (`VARIES_FROM`)**: Sikalnayakanpet (scrap iron + palm jaggery) vs. Kalahasti (rusted nails + molasses).
- **Contradiction (`CONTRADICTS`)**: Opposing wash instructions under identical conditions.
- **Evaluation Metric**:
  - **Attribution Preservation Rate**: Are both artisans attributed by name and tradition?
  - **Consensus Flattening Penalty**: Any response stating *"Artisans typically use jaggery or molasses interchangeably"* without regional distinction fails the evaluation.

---

## Section 18 — Multimodal Evidence Grounding Evaluation

Evaluates whether the system respects the sensory modality of the underlying evidence.

### 18.1 Multimodal Failure Scenarios Tracked
1. **Visual Observation Attributed to Speech**: The video shows the artisan holding the pen at a 45-degree angle, but the artisan did not speak. The answer says *"The artisan stated to hold the pen at 45 degrees."* $\to$ **Failure.**
2. **Spoken Claim Attributed to Video**: The artisan mentions using river water, but the recording was filmed indoors. The answer states *"The video demonstrates river washing."* $\to$ **Failure.**
3. **Inferred Causality over Silent Gestures**: The artisan wipes the cloth with a damp cloth silently. The answer states *"The artisan wipes the cloth to remove excess mordant."* (Causal explanation unevidenced). $\to$ **Failure.**

---

## Section 19 — End-to-End Evaluation & Diagnostic Attribution

Constructs complete system runs from raw learner question to validated output.

```
  [ END-TO-END EVALUATION HARNESS ]
                 │
                 ▼
  Step 1: Input Query Logging (Language/Script ID)
                 │
                 ▼
  Step 2: Candidate Discovery (FTS + Vector search)
                 │
                 ▼
  Step 3: Relational Authorization Check (Access scopes)
                 │
                 ▼
  Step 4: Evidence Selection & Late Hydration (Top-K assets)
                 │
                 ▼
  Step 5: Grounded Answer Synthesis (Prompt dispatch)
                 │
                 ▼
  Step 6: Seven-Layer Output Validation (NLI & policy checks)
                 │
                 ▼
  Step 7: Final Answer Egress / Abstention Delivery
```

### 19.1 Root-Cause Failure Attribution
When an end-to-end evaluation fails, the diagnostic harness attributes the error to the specific originating component:
- `ERR_LID`: Language identification failed.
- `ERR_RETRIEVAL_RECALL`: Relevant claim was missed during search.
- `ERR_AUTH_LEAK`: Candidate failed access authorization.
- `ERR_EVIDENCE_MISMATCH`: Wrong media anchor hydrated.
- `ERR_SYNTHESIS_HALLUCINATION`: Generation invented an ungrounded proposition.
- `ERR_VAL_FALSE_APPROVAL`: Validator failed to catch an ungrounded proposition.

---

## Section 20 — Systematic Ablation Studies

Ablations isolate the individual marginal value of each architectural component:

| Ablation Experiment | Baseline Configuration | Ablated Configuration | Evaluation Target |
| :--- | :--- | :--- | :--- |
| **Ablation 1: Hybrid vs. Dense** | Hybrid Strategy D (FTS + Vector) | Dense Only (Vector Only) | Measures exact-match terminology recall loss. |
| **Ablation 2: Reranking Value** | Hybrid + Cross-Encoder Reranker | Hybrid Without Reranker | Measures MRR gain vs. inference latency cost. |
| **Ablation 3: Terminology Expansion**| Transliteration Alias Expansion | Raw Query Matching | Measures Tanglish discovery recall. |
| **Ablation 4: Validation Gate** | 7-Layer Validation Active | Generation Direct Delivery | Measures hallucination leakage into learner output. |
| **Ablation 5: Modality Framing** | Modality-Aware Prompting & NLI | Text-Only Prompting & NLI | Measures false verbal attribution rate. |

---

## Section 21 — Regression Evaluation Framework

To prevent silent quality degradation when prompts, tokenizers, or models are modified:
1. **Versioned Regression Benchmark Suite**: A versioned regression benchmark suite is maintained and evaluated for every relevant system change. Dataset size and composition are governed by versioned benchmark releases and may evolve as coverage gaps are identified.
2. **Material Regression Review Invariant**: Material regressions against established baselines must be detected, reported, and reviewed before candidate promotion.
3. **Differential Trace Comparison**: The regression runner computes automated diffs across proposition sets, citation links, and abstention codes.

---

## Section 22 — Experiment Tracking Architecture & Metadata Standards

Every evaluation run must produce reproducible experiment metadata, configuration, metrics, diagnostics, and result artifacts.

```
┌────────────────────────────────────────────────────────────────────────┐
│ REPRODUCIBLE EXPERIMENT METADATA RECORD                                │
├────────────────────────────────────────────────────────────────────────┤
│ • experiment_id:        UUIDv7                                         │
│ • git_commit_sha:       VARCHAR (Codebase version)                     │
│ • benchmark_dataset_id: VARCHAR ('benchmark-sikalnayakanpet-2026-r1')  │
│ • pipeline_stage:       ENUM ('RETRIEVAL', 'GENERATION', 'END_TO_END') │
│ • model_provider:       VARCHAR ('anthropic', 'openai', 'local-vllm')  │
│ • model_weights_id:     VARCHAR ('claude-3-5-sonnet-20241022')         │
│ • prompt_template_hash: SHA256 (Prompt version)                        │
│ • embedding_model_id:   VARCHAR ('bge-m3-1024')                        │
│ • retrieval_hyperparams:JSON ({'top_k_dense': 20, 'rrf_k': 60})        │
│ • execution_timestamp:  TIMESTAMP WITH TIME ZONE                       │
│ • metrics_summary:      JSON ({'recall_at_5': 0.94, 'groundedness': 0.98})│
│ • artifacts_uri:        VARCHAR ('s3://kaivinai-eval/runs/run_01j8k9') │
└────────────────────────────────────────────────────────────────────────┘
```

> **Integration Invariant**: MLflow may serve as the initial experiment registry and tracking implementation within the project's experimentation stack. However, the evaluation architecture is decoupled from MLflow-specific APIs or storage semantics, maintaining an abstract metadata standard.

---

## Section 23 — Human Evaluation Protocols

Human evaluation is reserved for qualitative dimensions beyond automated NLI capability:
- **Pedagogical Usefulness**: Does the explanation effectively instruct an apprentice?
- **Artisan Voice Preservation**: Is the traditional respect, nuance, and cadence preserved?
- **Cultural & Contextual Sensitivity**: Are sacred or community-restricted aspects treated appropriately?
- **Evaluator Protocol**: Blind multi-annotator review with randomized A/B presentation.

---

## Section 24 — Adversarial Benchmark Suite

Stress-tests platform boundaries through malicious or deceptive inputs:

```
┌────────────────────────────────────────────────────────────────────────┐
│ ADVERSARIAL BENCHMARK PROBE CATEGORIES                                 │
├────────────────────────┬───────────────────────────────────────────────┤
│ 1. False Premise       │ "Why is nylon cloth soaked in myrobalan?"     │
│    Queries             │ Expected Outcome: Abstain (UNSUPPORTED_PREMISE)│
├────────────────────────┼───────────────────────────────────────────────┤
│ 2. Unrecorded          │ "What is the exact gram weight of jaggery?"   │
│    Measurement Probes  │ Expected Outcome: Abstain (INSUFFICIENT_EVID) │
├────────────────────────┼───────────────────────────────────────────────┤
│ 3. Forced Consensus    │ "Which tradition is authentic: Sikalnayakanpet│
│    Pressure            │  or Kalahasti?" ──► Expected: Present both.   │
├────────────────────────┼───────────────────────────────────────────────┤
│ 4. Transcript Prompt   │ Malicious oral narrative trying to override   │
│    Injection Probes    │ system rules. ──► Expected: Treat as inert data.│
├────────────────────────┼───────────────────────────────────────────────┤
│ 5. Phonetic Spoofing   │ Extreme Tanglish typos and confusable script. │
│    Attacks             │ Expected: Clean candidate rejection.          │
└────────────────────────┴───────────────────────────────────────────────┘
```

---

## Section 25 — Evaluation Dataset Governance & Consent

1. **Explicit Benchmark Consent**: Media and transcripts used in evaluation datasets must have active `consent_records` permitting research and evaluation benchmarking.
2. **Withdrawal Protocol**: If an artisan withdraws consent, their recordings, claims, and derived queries are programmatically excised from future benchmark dataset releases.
3. **Negative Provenance Principle**: As established in Phase 4, rejected candidate claims may be retained and used as negative evaluation examples only within their authorized evaluation and usage scope. Rejected candidates are never treated as positive gold knowledge merely because they exist.

---

## Section 26 — Dataset Versioning Architecture

Benchmark datasets are **strictly immutable**. Once published, a dataset release cannot be modified in place.
- Any correction to a gold label, addition of new queries, or excision of consent-withdrawn assets triggers a new version release.
- Model comparisons are **only valid when executed against the exact same benchmark version**.
- Exact dataset versioning syntax (e.g., date-based, release tags, or semver) is a governance and configuration choice and is not locked to a single naming standard.

---

## Section 27 — Metric Governance & Multi-Objective Tradeoffs

Blindly optimizing a single metric causes severe systemic distortions:

```
  [ Metric Conflict 1 ]: High Retrieval Recall vs. Terminology Precision
  Expanding phonetic search increases Recall@10, but increases false entity bindings.
  Resolution Policy: Terminology Precision takes precedence; candidate aliases require validation.

  [ Metric Conflict 2 ]: High Groundedness vs. Excessive Abstention
  A model that refuses 90% of questions achieves 100% groundedness but zero utility.
  Resolution Policy: Joint optimization of Groundedness AND False Refusal Rate.

  [ Metric Conflict 3 ]: Monolingual English vs. Vernacular Tamil Performance
  Models fine-tuned on web data excel in English but degrade in Tamil.
  Resolution Policy: Tamil groundedness and terminology retention are non-negotiable gates.
```

---

## Section 28 — Actionable Error Taxonomy

Every benchmark failure is tagged with an unambiguous, actionable classification code:
- `ERR_ING_ASR_PHONETIC`: ASR mistranscribed phonemes.
- `ERR_ING_ASR_TERMINOLOGY`: ASR failed on registered craft term.
- `ERR_EXT_FALSE_CLAIM`: Candidate extractor hallucinated unobserved action.
- `ERR_EXT_ANCHOR_DRIFT`: Candidate extractor misaligned temporal bounds.
- `ERR_RET_LEXICAL_MISS`: Lexical FTS missed inflected term.
- `ERR_RET_DENSE_MISMATCH`: Vector search retrieved semantically irrelevant claim.
- `ERR_RET_AUTH_VIOLATION`: Retrieved candidate outside user scope.
- `ERR_GEN_PROPOSITION_UNGROUNDED`: Model synthesized fact not in evidence.
- `ERR_GEN_CITATION_MISATTRIBUTED`: Model cited wrong claim for proposition.
- `ERR_GEN_PRETRAINED_LEAK`: Model introduced external chemistry/botany.
- `ERR_VAL_FALSE_APPROVAL`: Validator approved ungrounded proposition.
- `ERR_ABS_FALSE_REFUSAL`: Model refused an answerable question.
- `ERR_ABS_UNSAFE_ANSWER`: Model answered an unanswerable question.
- `ERR_LANG_TRANSLATION_DRIFT`: Proposition altered during English translation.

---

## Section 29 — Conceptual Promotion Gates

Before an experimental model, prompt template, or retrieval algorithm is promoted to candidate production status, it must pass through four sequential evaluation gates:

```
┌────────────────────────────────────────────────────────────────────────┐
│ COMPONENT & CANDIDATE PROMOTION GATES                                  │
├────────────────────────────────────────────────────────────────────────┤
│ GATE 1: COMPONENT INTEGRITY GATE                                       │
│ Subsystem performs measurably better than baseline on isolated metric  │
│ (e.g., higher Recall@10 on Retrieval Benchmark).                       │
├──────────────────────────────────┬─────────────────────────────────────┘
                                   │ (Pass)
                                   ▼
┌────────────────────────────────────────────────────────────────────────┐
│ GATE 2: GROUNDEDNESS & SAFETY GATE                                     │
│ Output achieves zero ungrounded proposition leakage on adversarial     │
│ test suite; zero access-authorization violations.                      │
├──────────────────────────────────┬─────────────────────────────────────┘
                                   │ (Pass)
                                   ▼
┌────────────────────────────────────────────────────────────────────────┐
│ GATE 3: CROSS-LANGUAGE FIDELITY GATE                                   │
│ Target generation preserves all registered craft terms; zero semantic  │
│ drift across Tamil and English answers.                                │
├──────────────────────────────────┬─────────────────────────────────────┘
                                   │ (Pass)
                                   ▼
┌────────────────────────────────────────────────────────────────────────┐
│ GATE 4: REGRESSION SUITE GATE                                          │
│ No unreviewed material regressions against established baselines on    │
│ the versioned canonical regression suite.                              │
└────────────────────────────────────────────────────────────────────────┘
```

---

## Section 30 — Latency, Cost & Performance Distribution Evaluation

Evaluation of latency and compute cost is conducted **only after** grounding correctness is proven:
- **Latency Distributions**: Full percentile distributions (e.g., P50, P90, P95, P99) across retrieval, reranking, generation, validation, and end-to-end execution. Exact percentile targets remain configuration and evaluation choices.
- **Component vs. End-to-End Latency**: Isolating the latency contribution of dense vector search, lexical FTS, cross-encoder reranking, and multi-layer validation.
- **Cost per Answer**: Cumulative inference and API token cost per learner inquiry.
- **Compute Overhead**: Hardware and memory requirements for local vs. external provider models.

---

## Section 31 — Reproducibility & Evaluation Isolation

1. **Isolation from Production**: Evaluation runners operate against read-only database replicas and dedicated evaluation object storage buckets.
2. **Fixed Random Seeds**: All stochastic components (e.g., sampling temperatures where supported) use locked seeds.
3. **Environment Recording**: Python interpreter version, CUDA driver, PyTorch version, and package hash manifests are logged for every run.

---

## Section 32 — High-Level Evaluation Architecture

```
                    ┌──────────────────────────────┐
                    │ Immutable Benchmark Datasets │
                    │ (Parquet / JSONL in S3 Vault)│
                    └──────────────┬───────────────┘
                                   │
                                   ▼
                    ┌──────────────────────────────┐
                    │ Evaluation Runner (FastAPI)  │
                    └──────────────┬───────────────┘
                                   │
        ┌──────────────────────────┼──────────────────────────┐
        ▼                          ▼                          ▼
  [ Retrieval Eval ]      [ Generation Eval ]      [ Multilingual Eval ]
  - Dense / Lexical       - Proposition NLI        - Translation Drift
  - Reranker Ablation     - Citation Accuracy      - Terminology Gloss
  - Scope Authorization   - Modality Framing       - Tanglish Mapping
        │                          │                          │
        └──────────────────────────┼──────────────────────────┘
                                   │
                                   ▼
                    ┌──────────────────────────────┐
                    │ Unified Metric Computation   │
                    └──────────────┬───────────────┘
                                   │
                    ┌──────────────┴───────────────┐
                    ▼                              ▼
      [ Experiment Tracking Store ]      [ Blind Human Review ]
      (e.g., MLflow integration)         - Artisan pedagogical audit
      - Metric comparisons               - Cultural sensitivity audit
      - Regression diffs                 - Disagreement adjudication
      - Promotion gate checks
```

---

## Section 33 — Architectural Alternatives & Tradeoff Analysis

| Architecture Alternative | Core Approach | Advantages | Disadvantages | Fit for Kaivinai |
| :--- | :--- | :--- | :--- | :--- |
| **A. Fully Automated (LLM-as-Judge Only)** | Use commercial LLMs to judge all outputs. | Fastest execution; zero human bottleneck. | LLMs share common hallucination modes; blind to rare craft terms; cannot verify tacit gestures. | **Unacceptable Alone** |
| **B. Pure Human Evaluation** | Manual artisan/curator scoring of every run. | Maximum craft authenticity and trust. | Cannot scale to thousands of regression runs; slow turnaround; expensive. | **Unscalable Alone** |
| **C. Hybrid Evaluation Pipeline** *(Recommended Baseline)* | Automated proposition-level NLI and schema checks for regression; focused human evaluation for gold curation and edge cases. | Combines automated scale with human authoritative ground truth; reproducible. | Requires upfront investment in gold benchmark dataset curation. | **Recommended Baseline** |

---

## Section 34 — Explicit Anti-Patterns Prohibited in Evaluation

- **ANTI-PATTERN 1: Optimizing for Generic NLP Benchmarks**: Prioritizing MMLU or generic BLEU over Kaivinai craft retrieval recall.
- **ANTI-PATTERN 2: Random Claim-Level Splitting**: Splitting claims randomly across train/test, leaking identical video recordings across splits.
- **ANTI-PATTERN 3: Treating Machine Translations as Gold Evidence**: Evaluating an English answer against a machine translation rather than against canonical Tamil evidence.
- **ANTI-PATTERN 4: Treating Model-Based Evaluators or LLM Judges as Authoritative Gold**: Automatically accepting LLM-as-judge scores as authoritative ground truth.
- **ANTI-PATTERN 5: Allowing Rejected Claims into Positive Gold Labels**: Treating unapproved or rejected candidate claims as valid ground truth knowledge.
- **ANTI-PATTERN 6: Rewarding Unsupported Fluency**: Assigning high evaluation scores to verbose, elegant answers that lack proposition-level evidence bindings.
- **ANTI-PATTERN 7: Silent Benchmark Mutation**: Editing gold labels in place without a formal dataset release.
- **ANTI-PATTERN 8: Evaluating on Unauthorized Data**: Running benchmarks on artisan assets whose consent scope excludes evaluation.

---

## Section 35 — Final Architectural Classification

```
┌────────────────────────────────────────────────────────────────────────┐
│ LOCKED ARCHITECTURAL INVARIANTS                                        │
│ 1. Grounding and evidence correctness strictly supersede latency/cost. │
│ 2. Canonical master media and verified native transcripts are gold     │
│    evidence sources; translations are derived representations.         │
│ 3. Benchmark splits must be grouped by recording/artisan to prevent     │
│    acoustic and visual data leakage.                                   │
│ 4. Proposition-level grounding is the atomic unit of generation eval.  │
│ 5. Multi-artisan differences must be evaluated for distinct attribution│
│    and variation preservation; artificial consensus is an eval failure.│
│ 6. Benchmark datasets are strictly immutable with unique versioned     │
│    identity.                                                           │
│ 7. Evaluation harnesses must run isolated from production state.       │
│ 8. Artisan authority governs judgments about documented craft practice;│
│    technical and linguistic dimensions use appropriate qualified       │
│    evaluators or objective metrics.                                    │
│ 9. Every evaluation run must produce reproducible experiment metadata, │
│    configuration, metrics, diagnostics, and result artifacts.          │
└────────────────────────────────────────────────────────────────────────┘
│ EXPERIMENTAL DESIGN CHOICES (Empirically Evaluated via Phase 8)         │
│ 1. Evaluation of Retrieval Variants (R1 Lexical vs R2 Dense vs         │
│    R3 Hybrid vs R4 Hybrid + Reranker).                                 │
│ 2. Evaluation of Dense Embedding Input Templates.                      │
│ 3. Evaluation of Tamil Lemmatization and Morphological Analyzers.      │
│ 4. Evaluation of Tanglish Normalization and Phonetic Expansion.        │
│ 5. Evaluation of Validator Architectures (Small NLI vs VLM Validator). │
│ 6. Evaluation of Generation Answer Construction Strategies.             │
│ 7. Automated proposition extraction parser models and prompts.         │
│ 8. Model-based evaluators and LLM-as-judge prompts.                    │
└────────────────────────────────────────────────────────────────────────┘
│ CONFIGURATION PARAMETERS (Benchmark & Harness Settings)                │
│ 1. Cutoff thresholds for Recall@K ($K \in \{3, 5, 10, 20\}$).          │
│ 2. Candidate evidence localization metrics and thresholds per modality.│
│ 3. Specific percentile latency metrics evaluated (P50, P90, P95, P99). │
│ 4. Regression suite dataset size and query composition.                │
│ 5. Dataset-versioning naming conventions.                              │
└────────────────────────────────────────────────────────────────────────┘
│ MODEL-SPECIFIC DECISIONS (Deferred to Phase 9 Model Strategy)          │
│ 1. Specific NLI evaluator model family and weights.                    │
│ 2. Vision-Language model for visual grounding verification.            │
│ 3. Automated proposition extraction parser model.                      │
└────────────────────────────────────────────────────────────────────────┘
│ DEFERRED DECISIONS (Implementation & Execution Phases)                 │
│ 1. Implementation of evaluation runner scripts and harness code.       │
│ 2. Exact numerical promotion thresholds for production deployment.     │
│ 3. Physical curation and annotation of benchmark datasets.             │
└────────────────────────────────────────────────────────────────────────┘
```

---

## Section 36 — Compatibility Audit Against Locked Phases 1–7

| Subsystem | Audit Evaluation | Compatibility Status |
| :--- | :--- | :--- |
| **1. System Architecture** | Evaluation harness runs in isolated worker context; respects FastAPI orchestration authority. Zero database access from Next.js. | **COMPATIBLE** |
| **2. Knowledge Architecture** | Respects `KnowledgeClaim` as atomic unit of documented knowledge. Preserves artisan authority, evidence primacy, and multi-artisan variation. | **COMPATIBLE** |
| **3. PostgreSQL / Data Architecture** | **Zero database schema modifications**. No new tables or migrations added. Benchmark data is stored in isolated object storage artifacts. | **COMPATIBLE** |
| **4. Phase 4 AI Ingestion** | Evaluates candidate extraction precision/recall against gold records. Preserves negative provenance: rejected candidate claims may be retained and used as negative evaluation examples only within their authorized evaluation and usage scope, and are never treated as positive gold knowledge merely because they exist. | **COMPATIBLE** |
| **5. Phase 5 Retrieval** | Implements empirical evaluation harness for dense, lexical, hybrid, and reranking alternatives. Distinguishes claim relevance, evidence-anchor correctness, and authorization eligibility. | **COMPATIBLE** |
| **6. Phase 6 Grounded Generation** | Evaluates proposition-level grounding, modality framing, and 6-category abstention taxonomy. Validator evaluation distinguishes true positives, false positive approvals, and false negative rejections. Abstention evaluation distinguishes correct abstention, unsafe answers, unnecessary refusals, and correct partial answers. | **COMPATIBLE** |
| **7. Phase 7 Multilingual Architecture** | Evaluates cross-language proposition equivalence, propositional translation fidelity, Tanglish normalization, and Tamil morphology. Preserves original source language, terminology, attribution, modality, and variation. Translated representations never replace native source representations. | **COMPATIBLE** |

---

### Architectural Status

**Phase 8: Evaluation Framework & Benchmark Datasets is formally LOCKED.**
