# KAIVINAI — PHASE 7: MULTILINGUAL ARCHITECTURE SPECIFICATION
## Authoritative Architecture Specification (Locked)

---

## Executive Summary & Architectural Mandate

In Kaivinai, language is a **representation, interaction, and accessibility layer**, never the source of craft authority.

Traditional craft knowledge—exemplified by the Sikalnayakanpet Kalamkari tradition—resides in the tacit actions, oral narratives, and physical techniques of master artisans. The canonical source evidence is recorded predominantly in vernacular Tamil. However, learners, apprentices, researchers, and cultural advocates interact with the platform in Tamil, English, code-mixed Tamil-English (Tanglish), and eventually other Indian languages (such as Telugu, Malayalam, Kannada, and Hindi).

```
                 [ ARTISAN TACIT & ORAL KNOWLEDGE ]
                                 │
                                 ▼
                     Original Master Media
                      (Canonical Evidence)
                                 │
                                 ▼
                    Verified Native Transcript
            (Canonical Textual Representation Derived from Media)
                                 │
                                 ▼
       ┌──────────────────────────────────────────────────┐
       │     LANGUAGE TRANSFORMATION & BRIDGING LAYER     │
       │                                                  │
       │  • Linguistic Expression  • Terminology Glosses  │
       │  • Cross-Lingual Search   • Script Normalization │
       │  • Dual-Script Display    • Transliteration      │
       └─────────────────────────┬────────────────────────┘
                                 │
                                 ▼
                   [ LEARNER INTERACTION LAYER ]
               (Tamil / English / Tanglish / Indic)
```

### Epistemic Authority Hierarchy
To prevent semantic distortion or epistemic confusion across linguistic translations:
- **Original Media = Canonical Evidence**: The immutable audiovisual master media in the storage vault is the primary canonical evidence.
- **Verified Native Transcript = Canonical Textual Representation**: The human-reviewed, artisan-approved transcript in the native spoken language (`tam-Taml`) is a canonical textual representation derived directly from original media.
- **Raw ASR = Derived / Recomputable Artifact**: Raw automated speech recognition output is an unverified, recomputable machine artifact.
- **KnowledgeClaim = Atomic Unit of Documented Knowledge**: Claims represent discrete units of documented, attributed craft assertions bound to source evidence anchors. Claims do not assert cosmic truth; authority derives from artisan approval, provenance, evidence, and review.
- **Translation = Derived Linguistic Artifact**: Any translation or transliteration is a derived representation with zero independent epistemic authority.

> **The Central Invariant of Multilingual Architecture**:
> Language transformations (translation, transliteration, glossing) may change how documented knowledge is expressed, searched, or presented, but must **never** change the underlying documented knowledge, provenance, artisan attribution, evidence anchor, or authority.

---

## 1. Language Architecture Boundary & Layer Responsibilities

The multilingual architecture enforces strict operational firewalls to prevent linguistic logic from corrupting knowledge provenance or database structures:

```
┌────────────────────────────────────────────────────────────────────────┐
│ 1. INGESTION SUBSYSTEM (Phase 4 Boundary)                              │
│ - Capture master media with original spoken language tag (e.g., 'tam'). │
│ - Generate derived raw ASR transcript with token timestamps.           │
│ - Human artisan/curator review yields canonical verified transcript.   │
│ - Extraction of candidate claims in source language ('assertion_orig').│
└──────────────────────────────────┬─────────────────────────────────────┘
                                   │
                                   ▼
┌────────────────────────────────────────────────────────────────────────┐
│ 2. MULTILINGUAL KNOWLEDGE & TERMINOLOGY LAYER (Phase 7 Scope)          │
│ - Maintain vernacular terminology catalogs (native script, glosses).   │
│ - Generate derived transliterations (formal and learner-friendly).     │
│ - Establish language-independent proposition identifiers ($P_{id}$).   │
│ - Maintain derived parallel translations of claims & glosses.         │
│ - Model code-switching, Tanglish normalization, and Unicode forms.     │
└──────────────────────────────────┬─────────────────────────────────────┘
                                   │
                                   ▼
┌────────────────────────────────────────────────────────────────────────┐
│ 3. RETRIEVAL SUBSYSTEM (Phase 5 Boundary)                              │
│ - Parse and detect learner query language, script, and code-mixing.    │
│ - Perform query expansion across validated transliterated tokens.      │
│ - Execute hybrid search: multilingual dense vectors + PostgreSQL FTS.  │
│ - Deliver pre-authorized RetrievedEvidenceBundle with language tags.   │
└──────────────────────────────────┬─────────────────────────────────────┘
                                   │
                                   ▼
┌────────────────────────────────────────────────────────────────────────┐
│ 4. GROUNDED GENERATION & VALIDATION SUBSYSTEM (Phase 6 Boundary)       │
│ - Synthesize answer in learner's requested target language.            │
│ - Enforce vernacular terminology preservation (never translate away).  │
│ - Bind target-language propositions to source claims ($P_{tgt} \to C$).│
│ - Validate cross-language propositional entailment against evidence.   │
│ - Enforce modality-aware linguistic framing in the target language.    │
└──────────────────────────────────┬─────────────────────────────────────┘
                                   │
                                   ▼
┌────────────────────────────────────────────────────────────────────────┐
│ 5. PRESENTATION & DELIVERY SUBSYSTEM (Phase 11 Boundary)               │
│ - Render dual-script displays (e.g., "Kasim / காசிம்").                │
│ - Provide interactive gloss tooltips and pronunciation audio clips.    │
│ - Support script switching and bilingual viewing toggles.              │
└────────────────────────────────────────────────────────────────────────┘
```

### 1.1 Persistence Classification of Linguistic Artifacts

| Class | Description | Mutability | Storage Status | Example |
| :--- | :--- | :--- | :--- | :--- |
| **Canonical Source Evidence** | Original audiovisual recording in vernacular language. | Strictly Immutable | Master Media Vault (S3 WORM) | Raw video of Master S. Natarajan explaining *Kasim* preparation. |
| **Canonical Textual Representation** | Verified native-language transcript curated and approved by artisan/curator. | Versioned / Append-Only | System of Record (`transcript_spans`) | `துணியை கடுக்காய் பாலில் ஊறவைத்து...` |
| **Derived Linguistic Artifact** | Normalized lemmas, transliterations, translations, vector embeddings. | Recomputable / Cacheable | Relational metadata & derived search tables | Transliteration: `kāsim`; Translation: `fermented black mordant`. |
| **Query Representation** | Raw user input, detected script, segmented tokens, normalized search vectors. | Transient / Logged for Tracing | In-memory during query execution; scrubbed operational logs | Raw: `"indha dye epdi prepare panranga?"` $\to$ Normalized search vector. |
| **Learner-Facing Presentation** | Formatted answer text with dual-script chips, interactive glosses, and citations. | Ephemeral / Client-Rendered | Computed egress payload delivered over API | `"The artisan prepares the black mordant (Kasim / காசிம்)... [1]"` |

### 1.2 Language-Independent Invariants
The following core entities are strictly **language-independent**:
- `claim_id` (UUIDv7 identity) and `claim_lineage_id` (Conceptual claim over time)
- Relational edges (`VARIES_FROM`, `CORROBORATES`, `CONTRADICTS`)
- `master_media_id` and temporal/spatial offset boundaries ($[start\_ms, end\_ms]$, $[x, y, w, h]$)
- Consent records, `access_scope`, and `usage_rights`
- Proposition-to-claim binding topology

---

## 2. Language Identity Model

The platform defines a structured Language Identity Model to govern text processing, storage tagging, model prompting, and evaluation without over-engineering rigid dialect ontologies.

```
┌────────────────────────────────────────────────────────────────────────┐
│ LanguageIdentityTag                                                    │
├────────────────────────────────────────────────────────────────────────┤
│ + language_code: ISO 639-3 (e.g., 'tam', 'eng', 'tel', 'kan', 'mal')   │
│ + script_code:   ISO 15924 (e.g., 'Taml', 'Latn', 'Telu')              │
│ + locale_region: ISO 3166-1 (e.g., 'IN', 'LK', 'GLOBAL')               │
│ + variety_tag:   VARCHAR   (e.g., 'cauvery_delta', 'standard')         │
│ + register:      ENUM      ('COLLOQUIAL_ARTISAN', 'FORMAL_WRITTEN')    │
│ + code_mix_mode: ENUM      ('MONOLINGUAL', 'CODE_MIXED', 'TRANSLITERATED')│
└────────────────────────────────────────────────────────────────────────┘
```

### 2.1 Metadata Attachment Points
- **Artisan Speech Assets**: Tagged with primary spoken language (`tam`), geographic variety (`cauvery_delta`), and register (`COLLOQUIAL_ARTISAN`).
- **Verified Native Transcripts**: Tagged with language and canonical script (`tam-Taml`).
- **Learner Queries**: Classified at ingress into language, primary script, and code-mix ratio.
- **KnowledgeClaim**: Retains `assertion_original` (tagged with source language/script) and `assertion_normalized_en` (derived English bridge).
- **Answer Payloads**: Tagged with target output language, accompanied by explicit terminology metadata arrays.

---

## 3. Tamil as a First-Class Language

Tamil is the primary epistemological foundation of the anchor Kalamkari corpus. It must never be treated as an auxiliary translation target or degraded by English-centric NLP assumptions.

### 3.1 Unicode Integrity & Script Preservation
1. **Unicode Normalization**: All Tamil text is strictly normalized to **Unicode Normalization Form C (NFC)** upon ingress to prevent decomposition anomalies (e.g., preserving pulli, kombu, and uyirmei ligatures).
2. **Grantha Character Preservation**: Craft terminology frequently incorporates Grantha consonants introduced through technical loanwords and local nomenclature (e.g., `ஜ` in *ஜாகிரி/jaggery*, `ஷ` in *விஷம்/poison*, `ஸ` in *காஸீம்/kasim*, `ஹ` in *ஹரிதாளி/orpiment*). Grantha characters are preserved natively without stripping or forced phonemic substitution.

### 3.2 Grammatical & Morphological Distinctions
- **SOV Word Order**: Subject-Object-Verb syntactic structure (*"கைவினைஞர் துணியை ஊறவைக்கிறார்"*), contrasting with English SVO (*"The artisan soaks the cloth"*).
- **Agglutinative Postpositions (வேற்றுமை உருபுகள்)**: Case markers attach directly to nouns as suffixes (*கலம்*, *கலத்தை*, *கலத்தால்*, *கலத்திற்கு*, *கலத்தில்*).
- **Sandhi Rules (புணர்ச்சி)**: Morphophonemic mutations occurring at word boundaries (e.g., *பனை* + *வெல்லம்* = *பனைவெல்லம்*; *கடுக்காய்* + *பால்* = *கடுக்காய்ப்பால்*).
- **Architectural Consequence**: Simple whitespace tokenization fails in Tamil. Search and retrieval must handle inflectional variations without corrupting the canonical lemma or introducing false-positive matches.

---

## 4. Vernacular Terminology Architecture

Craft terminology contains centuries of accumulated tacit knowledge regarding materials, biological catalysts, physical gestures, and ancestral tools.

```
┌────────────────────────────────────────────────────────────────────────┐
│ VERNACULAR TERMINOLOGY ENTITY                                          │
├────────────────────────────────────────────────────────────────────────┤
│ • Canonical Native Term:        காசிம்                                   │
│ • Formal Transliteration:       kāsim (ISO 15919)                      │
│ • Learner-Friendly Translit:    kasim                                  │
│ • Known Validated Aliases:      ['kaasim', 'qasim']                    │
│ • Candidate Retrieval Aliases:  ['gaasim', 'kashim'] (Hypotheses only) │
│ • Functional Gloss (English):   Fermented iron-acetate black mordant   │
│ • Semantic Explanation:         Scrap iron fermented with palm jaggery │
│ • Tradition ID:                 trad_sikalnayakanpet_01                │
│ • Artisan Context Notes:        Used with bamboo kalam for black lines │
└────────────────────────────────────────────────────────────────────────┘
```

### 4.1 Strict Distinction of Terminology Representations
The architecture strictly decouples eight distinct linguistic representations:
1. **Canonical Native Term**: The artisan's spoken term in verified native script (`காசிம்`). This is the authoritative identifier.
2. **Formal Transliteration**: Scholarly representation with standard diacritics (e.g., ISO 15919: *kāsim*).
3. **Learner-Friendly Transliteration**: Simplified Latin phonetic form without specialized diacritics (*kasim*).
4. **Known Validated Aliases**: Human-reviewed, verified spelling variants that participate directly in entity resolution.
5. **Candidate Retrieval Aliases**: Phonetic expansion hypotheses used solely during search candidate retrieval; they require contextual validation before admission into reasoning.
6. **Functional Gloss**: A derived linguistic descriptor for accessibility (*"fermented iron-acetate black mordant"*).
7. **Semantic Explanation**: Rich explanatory notes regarding physical composition, biological behavior, or context.
8. **Craft Usage Claims**: Discrete factual claims documented as `KnowledgeClaim` records backed by evidence anchors.

### 4.2 Invariant: Glosses are Derived Representations, Not Craft Claims
> **Architectural Invariant**: A functional gloss (e.g., *"pen"* for *Kalam*, or *"black mordant"* for *Kasim*) is a derived linguistic representation for learner accessibility. A gloss must **never** automatically become an authoritative craft claim. Glosses have zero epistemic authority unless explicitly substantiated as documented `KnowledgeClaim` records.

### 4.3 Key Exemplars from Sikalnayakanpet Kalamkari

| Vernacular Term (Tamil) | Formal Translit (ISO 15919) | Learner Translit | Functional Gloss (Derived) | Erroneous Translation (Forbidden) |
| :--- | :--- | :--- | :--- | :--- |
| **கலம்** | *kalam* | kalam | Bamboo drawing instrument with compressed wool reservoir. | "pen", "brush" |
| **காசிம்** | *kāsim* | kasim | Fermented iron scrap, jaggery, and water mordant yielding black. | "black ink", "black paint" |
| **கரிசல்** | *karisal* | karisal | Black alluvial/tannin sludge from iron bath reaction. | "mud", "dirt" |
| **கடுக்காய்** | *kaṭukkāy* | kadukkai | Myrobalan nut (*Terminalia chebula*) used for tannin pre-treatment. | "yellow nut", "gallnut powder" |
| **பொங்கல் பனை** | *poṅkal panai* | pongal panai | Traditional earthen boiling vessel used for alum dye fixing. | "cooking pot", "boiler" |

---

## 5. Transliteration Architecture & Hard Safety Boundaries

Transliteration maps graphemes from one script to another to reflect phonology without changing the underlying lexical language. It is strictly decoupled from translation.

### 5.1 Multiple Transliteration Representations (Not Locked to ISO 15919)
The platform does **not** lock a single transliteration method for all use cases:
- **Formal Scholarly Transliteration (ISO 15919)**: Diacritically precise (*kāsim*, *kaṭukkāy*), utilized in scholarly glosses and academic citations.
- **Learner-Friendly Transliteration**: Readable ASCII representation (*kasim*, *kadukkai*), utilized in mobile UI chips, search bars, and conversational answers.

### 5.2 Hard Safety Boundary for Phonetic Aliases
Arbitrary phonetic similarity must **never** automatically establish semantic identity:
- **Known / Validated Alias**: An alias explicitly validated by an artisan or curator (e.g., `kaasim` for `காசிம்`). May participate directly in entity resolution.
- **Candidate Alias**: A phonetic search hypothesis generated at query time (e.g., `qasim`, `gaasim`). Used strictly to widen the candidate retrieval net; requires contextual and relational validation before entity binding.
- **Unrecognized Phonetic Form**: If a query token matches no validated alias, it must **never** create a new canonical terminology relationship automatically.
- **Hard Safety Invariant**:
  > **Architectural Invariant**: An alias must never establish semantic identity solely through string similarity, phonetic hashing (Soundex/Metaphone), or edit distance. Entity binding requires contextual validation against approved craft catalogs.

---

## 6. Tanglish and Code-Mixed Query Pipeline

A high proportion of practical queries submitted by learners are formulated in **Tanglish** (Tamil written phonetically in Latin script) or **code-mixed Tamil-English**.

```
  Learner Input: "indha dye epdi prepare panranga?"
                        │
                        ▼
  ┌────────────────────────────────────────────────────────┐
  │ STEP 1: SCRIPT & TOKEN SEGMENTATION                    │
  │ Segment tokens: ['indha' (Latn/Tam), 'dye' (Latn/Eng), │
  │  'epdi' (Latn/Tam), 'prepare' (Latn/Eng),              │
  │  'panranga' (Latn/Tam)]                                │
  └────────────────────────┬───────────────────────────────┘
                           │
                           ▼
  ┌────────────────────────────────────────────────────────┐
  │ STEP 2: PHONETIC TRANSLITERATION & LEMMA MAPPING       │
  │ Map candidate phonetics: 'indha' ──► இந்த,             │
  │ 'epdi' ──► எப்படி, 'panranga' ──► செய் / பண்ணு         │
  └────────────────────────┬───────────────────────────────┘
                           │
                           ▼
  ┌────────────────────────────────────────────────────────┐
  │ STEP 3: VERNACULAR CRAFT ENTITY RESOLUTION             │
  │ Match candidate craft terms against Validated Aliases; │
  │ flag unvalidated terms as retrieval hypotheses only.   │
  └────────────────────────┬───────────────────────────────┘
                           │
                           ▼
  ┌────────────────────────────────────────────────────────┐
  │ STEP 4: INTENT EXTRACTION & MULTI-FACETED EXPANSION    │
  │ Intent: PROCEDURAL_ACTION ("எப்படி தயாரிக்கிறார்கள்")   │
  │ Formulate parallel search representations.             │
  └────────────────────────┬───────────────────────────────┘
                           │
                           ▼
  [ PHASE 5 RETRIEVAL SUBSYSTEM ] (Raw Query Verbatim in Trace)
```

### 6.1 Raw Query Preservation Invariant
The original user query must **never be silently rewritten or discarded**:
- `raw_query`: Preserved verbatim for auditability, telemetry, and debugging.
- `normalized_query`: Internal structured artifact utilized strictly during the retrieval pass.

---

## 7. Cross-Language Retrieval Architecture

The retrieval subsystem must bridge linguistic gaps across six operational retrieval scenarios:
1. Tamil Query $\to$ Tamil Evidence
2. English Query $\to$ English Evidence
3. English Query $\to$ Tamil Evidence (Cross-Lingual)
4. Tamil Query $\to$ English Evidence (Cross-Lingual)
5. Tanglish Query $\to$ Tamil Evidence (Phonetic Bridge)
6. Mixed Query $\to$ Bilingual Evidence

### 7.1 Cross-Language Retrieval Evaluation Framework
The architecture retains hybrid retrieval as an **empirically evaluable baseline**, preserving full compatibility with Phase 5's experimental framework:

```
┌────────────────────────────────────────────────────────────────────────┐
│ CROSS-LANGUAGE RETRIEVAL EXPERIMENTAL DIMENSIONS                       │
├────────────────────────────────────────────────────────────────────────┤
│ 1. Dense Embedding Input Format:                                       │
│    - Candidate E1: Bare Assertion                                      │
│    - Candidate E2: Concatenated Bilingual (Original + English Gloss)   │
│    - Candidate E3: Taxonomy-Enriched String                            │
│                                                                        │
│ 2. Lexical Search Pathways:                                            │
│    - Candidate L1: PostgreSQL 'simple' dictionary with pre-lemmatized  │
│      tokens.                                                           │
│    - Candidate L2: Character trigram matching (pg_trgm) for fuzzy      │
│      phonetic resilience.                                              │
│    - Candidate L3: Dedicated Indic lemmatizer / morphological analyzer.│
│                                                                        │
│ 3. Query Expansion Strategy:                                           │
│    - Candidate Q1: Pure dense multilingual vector without expansion.   │
│    - Candidate Q2: Validated phonetic alias expansion.                 │
│    - Candidate Q3: Full parallel query translation (Query ──► English).│
│                                                                        │
│ 4. Candidate Fusion:                                                   │
│    - Reciprocal Rank Fusion (RRF) vs. Convex Linear Combination.       │
└────────────────────────────────────────────────────────────────────────┘
```

> **Architectural Status**: No single retrieval strategy or embedding template is permanently locked. All pathways remain subject to empirical evaluation in Phase 8 based on Recall@K, MRR, and latency.

---

## 8. Multilingual Embeddings Architecture

The platform relies on dimension-constrained vector storage managed via the locked `embedding_models` registry and dedicated tables (`claim_embeddings_1024`, `claim_embeddings_1536`).

### 8.1 Vector Space Alignment & Evaluation Requirements
1. **Language Clustering & Hubness**: Multilingual models frequently cluster vectors by language rather than pure semantics, causing Tamil queries to favor Tamil documents regardless of relevance.
2. **Rare Craft Term Representation**: Standard tokenizers fragment Tamil words into fine character-level n-grams, diluting semantic density for specialized terms like *கடுக்காய்ப்பால்*.
3. **Template Composition (Experimental)**: Embedding input templates (bare claim, bilingual concatenated, taxonomy-enriched) remain an **experimental design choice** to be calibrated against cross-lingual retrieval benchmarks in Phase 8.

---

## 9. Lexical Search & Language-Aware Morphology Evaluation

PostgreSQL Full-Text Search (FTS) is locked as the primary lexical engine. The platform evaluates language-aware normalization without adding schema migrations or engine patches.

### 9.1 Reframing Tamil Morphology
- **`pg_trgm` Boundary**: `pg_trgm` provides character-level fuzzy lexical matching, **not semantic understanding**. It is an assistive recall tool, not a linguistic analyzer.
- **Normalization Evaluation**: Language-specific normalization and lemmatization must be empirically evaluated for both **recall and false-positive rate** (over-stemming leading to false craft entity matches).
- **Hard Invariant**:
  > **Architectural Invariant**: Fuzzy lexical matching (`pg_trgm`) must never establish craft terminology identity by itself. It serves strictly as a candidate retrieval heuristic.

---

## 10. Translation Architecture & Propositional Fidelity

Machine translation is an assistive tool for cross-language accessibility; **it is never an independent source of evidence or authority**.

```
                [ CANONICAL EVIDENCE ]
             Master Audio / Video (Tamil)
                         │
                         ▼
             Verified Source Transcript
                         │
                         ▼
        ┌──────────────────────────────────┐
        │   TRANSLATION BOUNDARY GATE      │
        │                                  │
        │  • Preserve vernacular terms    │
        │  • Enforce propositional bounds │
        │  • Check modality & certainty   │
        └────────────────┬─────────────────┘
                         │
                         ▼
            [ DERIVED REPRESENTATION ]
          Translated Assertion (English)
                         │
                         ▼
        Validation Check: Does translation alter
        ANY propositional property?
        • YES ──► REJECT / REVISE
        • NO  ──► ADMIT AS DERIVED ARTIFACT
```

### 10.1 Propositional Translation Invariant
> **Architectural Invariant**: A valid translation must preserve the complete propositional semantics of the source text. A translation that alters proposition meaning, scope, attribution, modality, negation, quantity, temporal sequence, conditions, uncertainty, or variation status has altered the documented proposition and **must fail validation**.

### 10.2 Concrete Translation Fidelity Violations

| Source Text (Tamil) | Faithful Translation (Valid) | Propositional Violation (REJECTED) | Defect Category |
| :--- | :--- | :--- | :--- |
| *"சில நேரங்களில் பனை வெல்லம் சேர்க்கலாம்."* | *"Sometimes palm jaggery may be added."* | *"Palm jaggery must be added."* | Modality / Certainty shift (optional $\to$ mandatory) |
| *"துணியை நிழலில் காயவைக்க வேண்டும்."* | *"The cloth must be dried in the shade."* | *"The cloth should be dried quickly in the sun."* | Semantic contradiction |
| *"சுமார் 21 நாட்கள் ஊறவைக்கப்படும்."* | *"It is fermented for approximately 21 days."* | *"It is fermented for exactly 21 days."* | Quantity / Precision drift (uncertain $\to$ exact) |
| *"மழைக்காலத்தில் இது மாறுபடும்."* | *"This varies during the monsoon season."* | *"This process is standard throughout the year."* | Condition / Scope elimination |

---

## 11. Multilingual Grounded Generation Architecture

The Phase 6 generation engine synthesizes answers across language modes while maintaining unbroken proposition-level grounding:

$$\text{Retrieved Claims} \xrightarrow{\quad\text{Grounding}\quad} \text{Supported Propositions} \xrightarrow{\quad\text{Compilation}\quad} \text{Target-Language Surface Text}$$

### 11.1 Multilingual Modality-Aware Linguistic Framing

| Evidence Modality | Physical Asset | Target Language: Tamil | Target Language: English |
| :--- | :--- | :--- | :--- |
| **Spoken Verbal** | Transcript Span | *"கைவினைஞர் எஸ். நடராஜன் அவர்கள் விளக்குகையில்..."* | *"Master S. Natarajan explains that..."* |
| **Visual Demo** | Keyframe / Video | *"செயல்முறைக் காணொளி கைவினைஞர் செய்வதைக் காட்டுகிறது..."* | *"The video demonstration shows the artisan..."* |
| **Static Photo** | High-Res Photograph | *"கருவியின் புகைப்பட ஆவணம் காட்டுவது..."* | *"Photographic documentation of the tool shows..."* |

---

## 12. Cross-Language Proposition Grounding & Semantic Validation

In Kaivinai, a **proposition** is an atomic factual claim whose identity is strictly decoupled from surface grammar:

```
  KnowledgeClaim #1042 (Authoritative Entity)
    ├── Tamil Surface Representation:   "துணியை கடுக்காய் கரைசலில் ஊறவைக்கிறார்."
    ├── English Surface Representation: "The artisan soaks the cloth in myrobalan solution."
    └── Transliterated Representation:  "thuniyai kadukkai karaisalil oora-vaikkiraar."
```

### 12.1 Semantic Validation Prerequisite
> **Architectural Invariant**: Equivalent representation across languages is established **only after validated semantic equivalence checking**. The system must never assume two translated strings represent the identical proposition merely because they share lexical overlap. The approved KnowledgeClaim and its associated provenance and evidence remain the authoritative representation of the documented knowledge.

### 12.2 Cross-Language Entailment Rules
When validating an English answer proposition against source Tamil evidence:
- `ENTAILED`: The source Tamil evidence explicitly substantiates the English statement across all propositional properties. $\to$ **Valid.**
- `NEUTRAL`: The English statement introduces details missing from the Tamil text. $\to$ **Validation Failure.**
- `CONTRADICTION`: The English statement conflicts with the Tamil text. $\to$ **Validation Failure.**

---

## 13. Multilingual Extension to Output Validation

Phase 6’s seven-layer output validation gate is extended to evaluate cross-language fidelity:

```
  Candidate Answer Payload
             │
             ▼
  ┌────────────────────────────────────────────────────────────────────────┐
  │ LAYER 1: SCHEMA & LANGUAGE TAG VALIDATION                              │
  │ Verify output schema; target language matches requested profile.       │
  └──────────────────┬─────────────────────────────────────────────────────┘
                     │ (Pass)
                     ▼
  ┌────────────────────────────────────────────────────────────────────────┐
  │ LAYER 2: MULTILINGUAL PROPOSITION EXTRACTION                           │
  │ Decompose target text into atomic propositions (Tamil or English).     │
  └──────────────────┬─────────────────────────────────────────────────────┘
                     │ (Pass)
                     ▼
  ┌────────────────────────────────────────────────────────────────────────┐
  │ LAYER 3: CROSS-LANGUAGE PROPOSITIONAL ENTAILMENT VALIDATION            │
  │ Verify each proposition against canonical native-language evidence.    │
  │ Check scope, modality, negation, quantity, and uncertainty bounds.     │
  └──────────────────┬─────────────────────────────────────────────────────┘
                     │ (Pass)
                     ▼
  ┌────────────────────────────────────────────────────────────────────────┐
  │ LAYER 4: MULTILINGUAL ATTRIBUTION VALIDATION                           │
  │ Verify artisan and tradition names match across script/language.       │
  └──────────────────┬─────────────────────────────────────────────────────┘
                     │ (Pass)
                     ▼
  ┌────────────────────────────────────────────────────────────────────────┐
  │ LAYER 5: TARGET-LANGUAGE MODALITY FRAMING VALIDATION                   │
  │ Verify linguistic verbs in Tamil/English match evidence modality       │
  │ (Spoken vs. Visual Demonstration).                                     │
  └──────────────────┬─────────────────────────────────────────────────────┘
                     │ (Pass)
                     ▼
  ┌────────────────────────────────────────────────────────────────────────┐
  │ LAYER 6: VERNACULAR TERMINOLOGY PRESERVATION VALIDATION                │
  │ Verify no registered craft terms were translated away or corrupted.    │
  └──────────────────┬─────────────────────────────────────────────────────┘
                     │ (Pass)
                     ▼
  ┌────────────────────────────────────────────────────────────────────────┐
  │ LAYER 7: FINAL EGRESS GATE                                             │
  │ Deliver verified, dual-script annotated response to delivery gateway.  │
  └────────────────────────────────────────────────────────────────────────┘
```

---

## 14. Dialect & Regional Variation Architecture

Kaivinai generically preserves regional linguistic texture without constructing an overly complex, premature dialect ontology.

### 14.1 Generic Dialect & Speech Preservation Framework
The architecture generically preserves:
- **Regional Terminology**: Localized craft words specific to geographic production centers.
- **Dialect Forms**: Regional colloquial syntax and cadence (illustrated by the Cauvery Delta Thanjavur dialect in Sikalnayakanpet, but designed generically for any craft tradition).
- **Artisan-Specific Vocabulary**: Personal stylistic turns of phrase and traditional aphorisms.
- **Pronunciation Variations**: Phonetic shifts captured accurately in phonetic transcripts.
- **Policy Invariant**:
  - Verified transcripts retain the artisan's exact spoken phonetics and word choices.
  - No synthetic standardizer may rewrite regional artisan speech into generic textbook language.

---

## 15. Answer Language Policy Hierarchy

The language of generated responses is governed strictly by an explicit **policy hierarchy**, never by non-deterministic model preference:

```
┌─────────────────────────────────────────────────────────────────────────┐
│ ANSWER LANGUAGE POLICY HIERARCHY                                        │
├─────────────────────────────────────────────────────────────────────────┤
│ 1. Explicit Language Requested in Current Interaction:                  │
│    Learner states "Explain in English" or "தமிழில் கூறுங்கள்".          │
│                                                                         │
│ 2. Configured Learner Language Preference:                              │
│    Explicit profile preference ('tam', 'eng', 'bilingual').             │
│                                                                         │
│ 3. Configured Platform Interaction Policy:                              │
│    Default behavior for ambiguous or code-mixed input (e.g., bilingual  │
│    summary + dual-script glosses).                                      │
│                                                                         │
│ 4. Inferred Query Language:                                             │
│    Language detected from query tokens.                                 │
└─────────────────────────────────────────────────────────────────────────┘
```

> **Firewall Invariant**: Query-language inference may influence presentation formatting, but must **never** override evidence authority, knowledge eligibility, or retrieval authorization.

---

## 16. Learner Language Preferences & Presentation Controls

User preferences reside strictly in the presentation and session context:
- `preferred_language`: `'tam'`, `'eng'`, or `'bilingual'`
- `transliteration_display`:
  - `DUAL_SCRIPT`: *"Kasim / காசிம்"* (Default for English learners)
  - `NATIVE_ONLY`: *"காசிம்"* (Default for Tamil learners)
  - `TRANSLITERATED_ONLY`: *"Kasim"* (Accessibility mode)
- `gloss_level`: `VERBOSE_GLOSS` (full explanation on hover) vs. `MINIMAL_CHIP` (compact chips)

---

## 17. Language Fallback & Failure Modes

When linguistic ambiguity or cross-language processing fails, the system enforces safe, conservative behaviors:
1. **Ambiguous Language Detection**: Execute parallel bilingual retrieval paths; do not guess.
2. **Unresolvable Tanglish Form**: Perform candidate retrieval; if ambiguous, prompt the learner for clarification rather than hallucinating an entity link.
3. **Terminology Has No English Equivalent**: Preserve the native term with a functional gloss; never invent a speculative English name.
4. **Cross-Language Validation Failure**: Abstain with `GENERATION_VALIDATION_FAILURE`: *"Unable to verify cross-language fidelity against source evidence."*

---

## 18. Language-Aware Caching & Provenance

1. **Cache Key Composition**:
   $$\text{CacheKey} = \text{SHA256}(\text{normalized\_query} + \text{target\_language} + \text{display\_mode} + \text{evidence\_bundle\_hash} + \text{model\_version})$$
   A Tamil response can **never** be served to an English query, and vice versa.
2. **Translation Invalidation**: When a canonical verified transcript is updated during human review, all derived translations, transliterations, embeddings, and cached responses linked to that claim lineage are automatically marked stale.

---

## 19. Observability & Multilingual Diagnostic Tracing

Every multilingual generation invocation emits an auditable trace record attached to Phase 5 and Phase 6 telemetry:

```json
{
  "trace_id": "trc_ml_01j8k9...",
  "ingress_language": {
    "detected_language": "tam-Latn",
    "detected_script": "Latn",
    "code_mix_ratio": 0.85,
    "raw_query_length": 34
  },
  "query_processing": {
    "phonetic_terms_mapped": [
      { "raw_token": "kasim", "canonical_lemma": "காசிம்", "alias_type": "VALIDATED" }
    ],
    "retrieval_strategy_evaluated": "HYBRID_BASELINE"
  },
  "generation_language": {
    "target_language": "eng-Latn",
    "display_policy": "DUAL_SCRIPT",
    "preserved_vernacular_count": 3
  },
  "validation_outcomes": {
    "cross_language_nli": "ENTAILED",
    "propositional_fidelity_check": "PASSED",
    "terminology_preservation_check": "PASSED"
  }
}
```

*Privacy Rule*: Raw user text is scrubbed of identifying information before logging into diagnostic pipelines.

---

## 20. Security, Privacy & Multilingual Vulnerabilities

1. **Adversarial Multilingual Injection**: Attackers embedding instruction overrides in Tanglish or colloquial Tamil within community transcripts or queries. Treated as inert factual data inside `<retrieved_evidence>` delimiters.
2. **Unicode Confusable & Homoglyph Attacks**: Preventing visual spoofing between Latin and Indic characters by enforcing NFC normalization and script validation.
3. **Provider Data Protection**: Third-party translation or generation APIs processing artisan transcripts must adhere to strict zero-data-retention and non-training agreements as locked in Phase 6.

---

## 21. Evaluation Architecture for Multilingual Performance

Multilingual quality will be evaluated empirically in Phase 8 across objective dimensions without relying on unvalidated assumptions:
1. **Language & Script Identification Accuracy**: Precision across Tamil, English, Tanglish, and code-mixed inputs.
2. **Cross-Language Retrieval Recall**: Recall@K across all six query-evidence scenarios.
3. **Phonetic Alias Resolution Recall & Precision**: Disambiguation accuracy on candidate aliases.
4. **Vernacular Terminology Preservation Rate**: Proportion of registered craft terms correctly retained in target generation.
5. **Propositional Translation Fidelity**: Entailment precision across scope, modality, negation, quantity, and uncertainty.
6. **Multilingual Abstention Precision & Recall**: Accuracy of abstaining on ungrounded cross-language queries.

---

## 22. Architectural Alternatives & Tradeoff Analysis

| Architecture Alternative | Core Paradigm | Advantages | Disadvantages | Fit for Kaivinai |
| :--- | :--- | :--- | :--- | :--- |
| **A. Translation-Centric** | Translate everything to English upon ingress; perform all search and reasoning in English. | Simplifies pipeline to single-language stack. | Destroys tacit nuance; high error propagation; violates vernacular primacy. | **Unacceptable** |
| **B. Monolingual-Siloed** | Maintain separate isolated indexes and models for Tamil and English. | High fidelity within each language. | Fails cross-lingual discovery; massive maintenance overhead; poor Tanglish handling. | **Unacceptable** |
| **C. Multilingual-Native** | Rely entirely on end-to-end multilingual LLMs for search and generation. | Minimal code complexity. | Lexical blindness on rare craft terms; frequent hallucinations; ungrounded answers. | **Insufficient** |
| **D. Hybrid Representation & Grounded Compilation** *(Recommended Experimental Baseline)* | Canonical native ground truth; derived multi-faceted search representations; proposition-level cross-language validation. | Preserves vernacular authority; maximizes cross-lingual retrieval recall; strict validation guarantees. | Requires careful multi-layer validation and pipeline orchestration. | **Recommended Baseline** |

---

## 23. Explicit Anti-Patterns Prohibited in Kaivinai

- **ANTI-PATTERN 1: Replacing Vernacular Terms with Generic Translations**: Translating *Kasim* as "black dye" or *Kalam* as "bamboo pen" without retaining the native term.
- **ANTI-PATTERN 2: Machine Translation as Independent Evidence**: Citing an English translation when the underlying Tamil audio recording says something different.
- **ANTI-PATTERN 3: Autonomous English Proposition Creation**: Generating independent `KnowledgeClaim` records for English translations instead of binding them to the source claim lineage.
- **ANTI-PATTERN 4: Establishing Semantic Identity by String Similarity Alone**: Automatically linking an unvalidated phonetic alias to a craft entity based purely on edit distance.
- **ANTI-PATTERN 5: Silently Overwriting User Queries**: Silently modifying a user's Tanglish query instead of preserving the raw input for provenance and auditability.
- **ANTI-PATTERN 6: Flattening Regional Dialects**: Forcibly standardizing colloquial artisan Tamil into textbook Tamil during transcription.
- **ANTI-PATTERN 7: Treating Functional Glosses as Craft Claims**: Allowing an educational gloss like "pen" to make craft assertions without evidence.
- **ANTI-PATTERN 8: Model-Determined Language Mixing**: Allowing external LLMs to arbitrarily decide whether to reply in Tamil, English, or code-mixed text.

---

## 24. Compatibility Audit Against Locked Foundations

| Subsystem | Compatibility Assessment | Status |
| :--- | :--- | :--- |
| **1. System Architecture** | FastAPI retains sole authority over tokenization, provider dispatch, and validation. Next.js handles presentation and dual-script chips. Zero direct DB access from client. | **COMPATIBLE** |
| **2. Knowledge Architecture** | `KnowledgeClaim` remains the atomic unit of documented knowledge. Vernacular terms remain authoritative. Multi-artisan divergence preserved across languages. | **COMPATIBLE** |
| **3. PostgreSQL / Data Architecture** | **Zero database schema modifications**. No new tables or migrations added. Translations and aliases are managed through existing application abstractions and recomputable search representations. | **COMPATIBLE** |
| **4. Phase 4 Ingestion** | Original master media remains canonical evidence. Verified transcripts retain source language tag. Extraction pipelines operate on source text. | **COMPATIBLE** |
| **5. Phase 5 Retrieval** | Preserves hybrid retrieval topology and experimental classification. Early eligibility and late validation gates enforce access/usage rights before multilingual bundles reach generation. | **COMPATIBLE** |
| **6. Phase 6 Generation** | Zero DB access firewall preserved. Proposition-level grounding enforced cross-lingually. Abstention taxonomy and priority invariant (correctness over latency) fully maintained. | **COMPATIBLE** |

---

## 25. Final Architectural Classification

```
┌────────────────────────────────────────────────────────────────────────┐
│ LOCKED ARCHITECTURAL INVARIANTS                                        │
│ 1. Language transformations never alter knowledge authority.           │
│ 2. Original media remains canonical evidence.                          │
│ 3. Verified native transcript remains derived canonical textual        │
│    representation.                                                     │
│ 4. Original vernacular terminology is preserved; never translated away.│
│ 5. Translation is a derived representation, not independent evidence.  │
│ 6. Proposition/evidence provenance is preserved across languages.      │
│ 7. Original user query is preserved verbatim for auditability.         │
│ 8. Language choice cannot change authorization or craft authority.     │
└────────────────────────────────────────────────────────────────────────┘
│ EXPERIMENTAL DESIGN CHOICES (Phase 8 Empirical Evaluation)             │
│ 1. Dense embedding input representation template.                      │
│ 2. Translation pathways and offline caching strategy.                  │
│ 3. Transliteration strategies (scholarly vs. learner-friendly).        │
│ 4. Tanglish phonetic normalization pipeline.                           │
│ 5. Tamil morphological normalization & lemmatization evaluation.       │
│ 6. Candidate alias resolution algorithms and thresholds.               │
│ 7. Cross-language retrieval strategies (Strategy C vs. Strategy D).    │
│ 8. Multilingual validation model architectures.                        │
│ 9. Terminology expansion mechanisms.                                   │
└────────────────────────────────────────────────────────────────────────┘
│ CONFIGURATION PARAMETERS (Deployment / Runtime Settings)               │
│ 1. Preferred response language hierarchy defaults.                     │
│ 2. Transliteration display mode (Dual-Script vs. Native-Only).         │
│ 3. Bilingual display formatting toggles.                               │
│ 4. Cache TTL policies for translated search representations.           │
└────────────────────────────────────────────────────────────────────────┘
│ MODEL-SPECIFIC DECISIONS (Phase 9 Model Strategy)                      │
│ 1. Multilingual dense embedding model weights.                         │
│ 2. Machine translation model family and provider.                      │
│ 3. Language & script identification model weights.                     │
│ 4. Transliteration engine provider.                                    │
│ 5. Multilingual validation model weights.                              │
└────────────────────────────────────────────────────────────────────────┘
│ DEFERRED DECISIONS (Downstream Phases)                                 │
│ 1. Phase 8: Curation of Tamil/Tanglish benchmark evaluation datasets. │
│ 2. Phase 10: Typed Pydantic API schemas for multilingual interaction.  │
│ 3. Phase 11: Frontend UI/UX implementation of dual-script chips.       │
│ 4. Future: Any schema changes for persistent terminology alias tables. │
└────────────────────────────────────────────────────────────────────────┘
```

---

### Architectural Status

**Phase 7: Multilingual Architecture is formally LOCKED.**
