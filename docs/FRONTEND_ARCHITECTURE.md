# KAIVINAI — PHASE 11: FRONTEND ARCHITECTURE & USER EXPERIENCE
## Authoritative Architecture Specification (PHASE 11: FRONTEND ARCHITECTURE & USER EXPERIENCE — LOCKED)

---

## Executive Summary & Central Architectural Principle

The central architectural mandate of Phase 11 is:

> **"The frontend is a cultural and pedagogical window into documented craft knowledge. It translates complex relational provenance, physical evidence, and artisan authority into an intuitive, accessible learning experience without ever claiming independent epistemic authority."**

Throughout Phases 1–10, Kaivinai has architecturally locked its core system invariants:
- **FastAPI Authoritative Gateway**: The sole backend gatekeeper, orchestrator, and policy enforcement boundary.
- **System of Record**: PostgreSQL + pgvector + PostgreSQL Full-Text Search.
- **Evidence Vault**: S3-compatible immutable object storage holding original master media.
- **Asynchronous Task Queue**: Redis + Celery for media decomposition, transcription, and candidate mining.
- **AI Capability Layer**: Abstract, provider-agnostic capability interfaces with decoupled provenance.
- **Epistemic Authority**: Original master media is canonical evidence; `KnowledgeClaim` is the atomic unit of documented knowledge; **artisan authority governs canonical craft knowledge**; AI models possess zero independent authority; multi-artisan variations must never be silently averaged or erased.
- **API Wire Contract**: Explicit typed Pydantic contracts, transport-independent async jobs, opaque `evidence_ref` tokens, streaming grounding safety, and first-class domain abstention.

Phase 11 defines how learners, practicing artisans, cultural curators, and platform administrators interact with this ecosystem through a **Next.js (React + TypeScript)** frontend. 

The frontend is strictly a presentation and interaction client. It does not contain an independent backend, does not execute direct database queries, does not call external AI model APIs, and does not perform autonomous authorization or canonical promotion decisions. Instead, it creates an immersive, trustworthy craft learning experience anchored in physical evidence, cultural fidelity, and vernacular integrity.

```
┌─────────────────────────────────────────────────────────────────────────────────────────┐
│                                    NEXT.JS FRONTEND                                     │
│  ┌───────────────────────┬──────────────────────────┬────────────────────────────────┐  │
│  │   Learner Experience  │     Artisan Studio       │       Curator Workspace        │  │
│  │  • Craft Discovery    │  • Media Contribution    │  • Claim Review Queue          │  │
│  │  • Process Stepper    │  • Consent Deeds         │  • Terminology Curation        │  │
│  │  • Grounded Q&A       │  • AI Candidate Review   │  • Variation Management        │  │
│  │  • Evidence Cards     │  • Canonical Approval    │  • Audit Trail Inspection      │  │
│  └───────────────────────┴──────────────────────────┴────────────────────────────────┘  │
│  ┌───────────────────────────────────────────────────────────────────────────────────┐  │
│  │                         FRONTEND DOMAIN & SHARED CORE                             │  │
│  │  • Typed API Client (OpenAPI / TypeScript)  • Evidence Player (Video/Audio/Crop)  │  │
│  │  • Multilingual Terminology Engine (ta/en)  • Citation & Proposition Binder       │  │
│  │  • Asynchronous Job State Machine           • Epistemic Trust & Abstention UI     │  │
│  └───────────────────────────────────────────────────────────────────────────────────┘  │
└────────────────────────────────────────────┬────────────────────────────────────────────┘
                                             │  HTTP/REST & SSE (Typed Wire Schemas)
                                             │  (Strict Least-Privilege Ingress)
                                             ▼
┌─────────────────────────────────────────────────────────────────────────────────────────┐
│                              FASTAPI AUTHORITATIVE GATEWAY                              │
│       (Authentication, Authorization, Consent Firewalls, Grounding, Orchestration)       │
└─────────────────────────────────────────────────────────────────────────────────────────┘
```

---

## Section 1 — Frontend Architectural Principles & Boundary Division

### 1.1 Presentation-Layer Authority & Boundary Invariants
The frontend is strictly an untrusted client environment. It manages user presentation, local viewport state, interactive controls, and client-side input validation. It is explicitly prohibited from:
1. Directly querying PostgreSQL, pgvector, or Redis.
2. Directly invoking external AI foundation model providers (OpenAI, Anthropic, Google, Hugging Face).
3. Making autonomous authorization, entitlement, or consent decisions.
4. Directly creating or mutating approved canonical `KnowledgeClaim` records.
5. Fabricating, inventing, or asserting authoritative provenance links.
6. Presenting raw AI model confidence scores as statements of factual truth.
7. Streaming unvalidated craft assertions to learners as authoritative knowledge.

### 1.2 Principle of Pedagogical & Cultural Fidelity
The platform does not emulate generic "AI chatbot" paradigms. Traditional craft knowledge (anchored illustratively in reference exemplars such as Sikalnayakanpet Kalamkari and Thanjavur traditions, but architecturally generic across all documented craft forms) is rooted in tacit motor skills, organic chemical transformations, regional tool geometries, and oral vernacular lineages. The frontend structure emphasizes:
- **Process Over Prompting**: Direct navigation through chronological craft stages, material preparations, and tool usages.
- **Evidence-First Presentation**: Authoritative craft knowledge presented by the frontend must preserve its provenance and evidence relationship where evidence is applicable. The UI must provide an appropriate path to inspect supporting evidence when such evidence is available and authorized.
- **Attribution Over Homogeneity**: Distinct artisan lineages and regional variations are celebrated rather than merged into a generic summary.

### 1.3 Strict Division of Responsibilities

| Responsibility Area | Frontend (Next.js / TypeScript) | Backend Gateway (FastAPI / Celery) |
|---|---|---|
| **Authentication** | Collects credentials, manages safe presentation-level session state, injects `Authorization` header without exposing credentials to untrusted scripts. | Validates signatures, checks revocation, resolves user identity, authoritatively constructs `SecurityContext`. |
| **Authorization & Consent** | Renders UI based on user role; disables forbidden actions for UX clarity. Frontend presentation state is not a security boundary. | Authoritatively enforces RBAC, checks consent deeds, blocks unauthorized reads/writes. |
| **Craft Authority** | Presents artisan decisions, captures approvals/rejections/corrections. | Enforces Category 4 canonical promotions, verifies artisan ownership, records audit logs. |
| **Knowledge Retrieval** | Dispatches query and filters to `/v1/retrieval`. | Executes hybrid search, eligibility gating, late evidence validation, returns `RetrievedEvidenceBundle`. |
| **Grounded QA** | Renders answer prose, binds inline citations, handles abstention and streaming events. | Synthesizes answers, executes proposition grounding, runs independent validation, guarantees safety. |
| **Evidence Resolution** | Requests resolution for `evidence_ref`, controls video player seek bounds and spatial crops. | Re-verifies access rights against consent, generates time-limited pre-signed S3 URLs. |
| **Media Upload** | Handles file selection, chunking, checksum generation, resumable direct S3 PUT. | Validates consent deed, issues pre-signed upload URLs, verifies uploaded file integrity. |
| **Async Tasks** | Polls job endpoint or consumes SSE stream, displays stage progression. | Orchestrates Celery workers, tracks execution stages, guarantees retry idempotency. |
| **Multilingual UX** | Manages UI language toggle, displays bilingual terms, handles Tanglish input. | Normalizes text, validates terminology against glossary, performs cross-lingual retrieval. |

---

## Section 2 — User Roles, Capabilities & Trust Boundaries

The user experience adapts to four distinct user roles, reflecting the cultural governance structure established in Phase 2 and Phase 10:

```
┌──────────────────────────────────────────────────────────────────────────────────────────┐
│                            ROLE & EXPERIENCE TOPOLOGY MATRIX                             │
├─────────────────┬──────────────────────────────────────────┬─────────────────────────────┤
│ User Role       │ Primary Experiential Focus               │ UI Presentation Constraints │
├─────────────────┼──────────────────────────────────────────┼─────────────────────────────┤
│ 1. Learner      │ Exploration, structured learning,        │ Public/Approved data only;  │
│                 │ grounded Q&A, evidence playback.         │ no candidate drafts or raw  │
│                 │                                          │ internal pipeline scores.   │
├─────────────────┼──────────────────────────────────────────┼─────────────────────────────┤
│ 2. Artisan      │ Knowledge preservation, media upload,    │ Full access to own assets;  │
│                 │ consent management, candidate review,    │ canonical promotion actions │
│                 │ canonical approval/rejection.            │ enabled for own lineage.    │
├─────────────────┼──────────────────────────────────────────┼─────────────────────────────┤
│ 3. Curator      │ Ethnographic stewardship, terminology    │ Review queue access; can    │
│                 │ validation, contradiction flagging,      │ recommend/flag, but CANNOT  │
│                 │ assisting artisan review workflows.      │ execute canonical approval. │
├─────────────────┼──────────────────────────────────────────┼─────────────────────────────┤
│ 4. Administrator│ System operations, user provisioning,    │ Platform telemetry only;    │
│                 │ service configuration, audit monitoring. │ ZERO craft authority; CANNOT│
│                 │                                          │ bypass consent or review.   │
└─────────────────┴──────────────────────────────────────────┴─────────────────────────────┘
```

### 2.1 The Learner Experience
- **Goals**: Understand authentic traditional craft techniques; learn step-by-step procedures; understand material chemistry and tool preparation; discover regional variations; receive grounded, evidence-backed answers to craft questions.
- **Core Views**: Craft Explorer, Tradition Overview, Process Stepper, Material/Tool Catalog, Grounded Q&A Interface, Interactive Evidence Card Panel.
- **Permitted Actions**: Browse approved claims, execute grounded queries, inspect media evidence, navigate timestamps, switch display languages, submit learning feedback.
- **Forbidden UI**: Cannot view unapproved candidate extractions, rejected claims, private artisan contact information, or internal vector scores.

### 2.2 The Artisan Experience (The Epistemic Authority)
- **Goals**: Document lifelong tacit knowledge; maintain intellectual sovereignty over community traditions; define explicit consent deeds; review AI-extracted candidate claims; correct mistakes; approve canonical assertions.
- **Core Views**: Contribution Studio, Media Uploader, Consent Deed Manager, Candidate Claim Review Queue, Published Knowledge Lineage Explorer.
- **Permitted Actions**: Upload master recordings, grant/revoke consent scopes, approve candidates (Category 4 Canonical Transition), submit audio/text corrections, reject extraction errors, supersede existing claims.
- **UI Affirmation**: The UI explicitly labels the contributing artisan as the authority over their documented technique. Artisan authority governs canonical craft knowledge regardless of formal seniority title; exact governance may depend on the specific tradition and community context. Curators assist with organization and attention flagging, but cannot silently override required artisan authority.

### 2.3 The Curator Experience (The Cultural Steward)
- **Goals**: Assist artisans in recording and cataloging; verify dialectal transcriptions; link technical terminology to regional glossaries; identify potential contradictions across workshops; prepare candidate claims for artisan adjudication.
- **Core Views**: Curation Workspace, Candidate Triage Queue, Terminology Gloss Manager, Multi-Artisan Variation Matrix, Ingestion Run Monitor.
- **Permitted Actions**: Review candidate queues, edit non-canonical descriptive metadata (Category 1), attach review annotations (`FLAG_FOR_ATTENTION`, correction drafts), link glossary terms.
- **Bounded Role UI**: The UI makes it visually unambiguous that curator actions are recommendations. Approval buttons are clearly labeled *"Recommend for Artisan Review"*; curatorial votes **never** promote a claim to canonical status independently.

### 2.4 The Administrator Experience (Platform Operations)
- **Goals**: Monitor platform availability, manage user credentials, inspect Celery queue depth, review gateway error rates, manage storage quotas.
- **Core Views**: Infrastructure Dashboard, User Management, System Configuration, Observability & Traces.
- **Strict Boundary**: The administrative dashboard possesses **zero epistemic craft authority**. There are no "admin override" buttons on claim reviews, no ability to bypass artisan consent deeds, and no backdoor access to restricted craft secrets.

---

## Section 3 — The Learner Experience & Journey Architecture

The learner journey moves progressively from high-level cultural discovery to granular tacit understanding backed by physical evidence:

```
┌─────────────────────────────────────────────────────────────────────────────────────────┐
│                                 THE LEARNER JOURNEY                                     │
│                                                                                         │
│   [ 1. Discovery ] ──► [ 2. Tradition Hub ] ──► [ 3. Process Stepper ]                 │
│    Explore crafts,       Lineage, history,       Chronological steps,                   │
│    regions, materials    artisans, taxonomy      materials, tool usage                  │
│                                                            │                            │
│                                                            ▼                            │
│   [ 6. Deepening ] ◄── [ 5. Grounded Q&A ]  ◄── [ 4. Evidence Inspection ]             │
│    Explore variations,   Natural language Q&A,   Watch timestamped video,               │
│    related practices,    proposition citations,  examine spatial crops,                 │
│    vernacular glossary   abstention handling     read verified transcripts              │
└─────────────────────────────────────────────────────────────────────────────────────────┘
```

### 3.1 Craft Discovery & Tradition Pages
- **Craft Catalog**: Visual, geographic, and taxonomic exploration of supported crafts (anchored illustratively in reference exemplars such as Sikalnayakanpet Kalamkari and Thanjavur traditions, while remaining architecturally generic for any documented craft form).
- **Tradition Overview**: Details the historical lineage, geographical GI (Geographical Indication) context, contributing artisans, raw material sources (e.g., river water minerals, goat milk, myrobalan nuts), and signature aesthetic motifs.
- **Artisan Attribution Cards**: Prominently displays the craftspeople who provided the evidence for that tradition, honoring their lineage and workshop.

### 3.2 The Process Stepper & Procedural Learning
Craft knowledge is procedural. Rather than reading abstract articles, learners engage with structured **Process Steppers**:
- **Chronological Stages**: Illustrated by the reference exemplar: Stage 1: Cloth Preparation (*Vellai Thuni Padam Seithal*) $\rightarrow$ Stage 2: Iron Outlining (*Kasim / Karuppu Mai*) $\rightarrow$ Stage 3: Yellow Dye Application $\rightarrow$ Stage 4: Alum Boiling (*Alizari*).
- **Step Breakdown**: Each step reveals its associated `KnowledgeClaim` records, categorized into:
  - *Procedural Actions*: Exact physical motions, soak times, drying orientations.
  - *Material Cues*: Sensory cues (e.g., color shift from pale yellow to rust, tackiness of starch).
  - *Tacit Warnings / Taboos*: Warnings against direct sunlight during milk soaking, water hardness cautions.
- **Evidence Binding**: Authoritative craft knowledge presented by the frontend preserves its provenance and evidence relationship where evidence is applicable. The UI provides an appropriate path to inspect supporting evidence when such evidence is available and authorized.

### 3.3 Terminology & Gloss Integration
Original vernacular terminology is preserved as the authoritative linguistic anchor. Translations, functional glosses, and transliteration representations serve as derived accessibility representations:
- Translation must not silently erase or replace original craft terms where preserving them is important.
- Learners may receive clear, understandable explanations in their requested language while retaining access to the native terms.
- Interactive **Vernacular Tooltips** (e.g., hovering over *Kalam* in the Kalamkari exemplar) display: Native Script (*கலம்*), Transliteration representation (*kalam*), Functional Gloss (*Hand-carved bamboo pen with horsehair and felt reservoir*), and Provenance Anchor (*Sikalnayakanpet lineage*).

---

## Section 4 — Grounded Q&A Experience Architecture

The Grounded Q&A interface provides an interactive, natural-language dialog with the knowledge base, strictly mediated by Phase 5 Retrieval and Phase 6 Grounded Generation.

```
┌─────────────────────────────────────────────────────────────────────────────────────────┐
│                           GROUNDED Q&A INTERFACE LAYOUT                                 │
├─────────────────────────────────────────────────────────────────────────────────────────┤
│  [ Search / Question Input Bar: "How is the black outline dye prepared?" ] [ ta / en ]  │
├─────────────────────────────────────────────────────────────────────────────────────────┤
│                                                                                         │
│  ┌───────────────────────────────────────────────┐ ┌─────────────────────────────────┐  │
│  │ GROUNDED SYNTHESIS                            │ │ EVIDENTIARY CITATION DOCK       │  │
│  │                                               │ │                                 │  │
│  │ The black outline dye (*karuppu mai* or       │ │ [1] Master Raja (Sikalnayakanpet│  │
│  │ *kasim*) is prepared by fermenting rusted     │ │     Spoken Testimony & Demo     │  │
│  │ iron scrap with jaggery and palm wine         │ │     ▶ 02:14 - 02:45             │  │
│  │ for 21 days [1].                              │ │     "இரும்புத் துண்டுகளையும்...  │  │
│  │                                               │ │                                 │  │
│  │ In the Sikalnayakanpet tradition, buffalo     │ │ [2] Master Raja (Sikalnayakanpet│  │
│  │ milk is mixed into the cloth before drawing   │ │     Visual Demonstration        │  │
│  │ to prevent the iron solution from bleeding    │ │     ▶ 04:12 - 04:38 [Frame Crop]│  │
│  │ into the warp fibers [2].                     │ │                                 │  │
│  │                                               │ │ [3] Master Sundaram (Thanjavur) │  │
│  │ ── VARIATION NOTED ──────────────────────────  │ │     Documented Variation        │  │
│  │ In Thanjavur workshops, an alum pre-wash is   │ │     ▶ 01:15 - 01:42             │  │
│  │ used instead of buffalo milk [3].             │ │                                 │  │
│  └───────────────────────────────────────────────┘ └─────────────────────────────────┘  │
│                                                                                         │
│  [ Status: FULLY_GROUNDED ] [ Trace ID: trc_8f12a ] [ Verified by 3 Artisan Anchors ]   │
└─────────────────────────────────────────────────────────────────────────────────────────┘
```

### 4.1 UI Principles for Grounded QA
1. **No Delusion of AI Omniscience**: The interface never introduces responses with *"I think"* or *"Based on my knowledge"*. Answers are introduced with: *"Documented craft recordings show:"* or *"According to Artisan [Name] of [Tradition]:"*.
2. **Inline Proposition Badges**: Every factual sentence carries an interactive citation chip `[1]`, `[2]`. Clicking a chip scrolls and highlights the corresponding evidence card in the citation dock.
3. **Transparent Evidentiary Status**: The header explicitly indicates the grounding verdict:
   - `FULLY_GROUNDED`: All factual statements are backed by approved artisan evidence.
   - `PARTIALLY_GROUNDED`: Some aspects are evidenced; unsupported aspects are cleanly segregated into a limitation banner.
   - `ABSTAINED`: No verified evidence exists; the system safely abstains.
4. **Visual Segregation of Variations**: When artisans differ, the UI breaks the text into visually distinguished, attributed cards, preventing the false assumption that one artisan is wrong.
5. **Streaming Safety Invariant**: The frontend may display progress events, status updates, provisional states where explicitly supported, or validated answer chunks where the backend contract permits them. The frontend must **never** present unvalidated intermediate model output as authoritative craft knowledge. Authoritative grounding validation remains the sole responsibility of FastAPI and Phase 6; the frontend does not duplicate grounding logic.

---

## Section 5 — Evidence UX & Multimodal Anchor Presentation

Evidence is the bedrock of Kaivinai. The frontend provides an evidence player capability that renders video, audio, image crops, and transcripts with microsecond precision.

```
┌─────────────────────────────────────────────────────────────────────────────────────────┐
│                               MULTIMODAL EVIDENCE PLAYER                                │
├───────────────────────────────────────────────────────┬─────────────────────────────────┤
│  VIDEO / KEYFRAME VIEWPORT                            │ SYNCHRONIZED TRANSCRIPT         │
│  ┌─────────────────────────────────────────────────┐  │                                 │
│  │                                                 │  │ 02:10 [Introductory context]    │
│  │                                                 │  │                                 │
│  │        [ ACTIVE VIDEO / IMAGE PLAYBACK ]        │  │ 02:14 [ACTIVE SEGMENT ANCHOR]   │
│  │                                                 │  │ "இந்த இரும்புத் துண்டுகளையும்    │
│  │     ┌─────────────────────────────────────┐     │  │  பனை வெல்லத்தையும் சேர்த்து     │
│  │     │ Spatial Crop Highlight (Bounding Box│     │  │  21 நாட்கள் ஊற வைக்க வேண்டும்." │
│  │     │ of Bamboo Kalam Reservoir)          │     │  │                                 │
│  │     └─────────────────────────────────────┘     │  │ 02:45 [End of verified segment] │
│  │                                                 │  │                                 │
│  └─────────────────────────────────────────────────┘  │ [ Transliteration: indha... ]  │
│  [ ▶ Play Segment (02:14 - 02:45) ] [ Loop Anchor ]   │ [ Gloss: soak iron scraps... ] │
├───────────────────────────────────────────────────────┴─────────────────────────────────┤
│  ATTRIBUTION BAR: Artisan Raja • Sikalnayakanpet Kalamkari • Recorded August 2024       │
│  CONSENT SCOPE: Educational Public Stream • Evidence Ref: ev_ref_8f9a2b1c (Verified)    │
└─────────────────────────────────────────────────────────────────────────────────────────┘
```

### 5.1 Evidence Modality Components
1. **Temporal Video/Audio Segments**:
   - The player automatically seeks to $start\_ms$ and bounds playback to $end\_ms$.
   - A *"Loop Segment"* toggle enables learners to scrutinize fast manual gestures repeatedly.
   - **Media Inspection Controls**: Evidence-bound media should support appropriate inspection controls where technically available (such as segment looping or playback speed modulation). Exact playback rates and controls are experimental/configurable and evaluated for learning effectiveness rather than locked into architecture.
2. **Spatial Visual Highlighting (Keyframes & Static Images)**:
   - When evidence is anchored to a visual frame (e.g., tool angle, fiber structure), the viewport renders a non-destructive SVG bounding box overlay $(x, y, w, h)$ highlighting the exact physical phenomenon.
   - Zoom-and-pan controls allow inspection of textile weave density and ink penetration.
3. **Synchronized Verified Transcript Spans**:
   - Spoken words corresponding to the active claim are highlighted in real-time as the media plays.
   - Displays the verified native Tamil text, optional phonetic transliteration, and English functional gloss side-by-side.
4. **Opaque Reference Security**:
   - The frontend strictly consumes opaque `evidence_ref` tokens. The frontend never accesses or exposes S3 bucket keys, internal storage identifiers, provider credentials, or filesystem paths. Signed media access, where applicable, remains authoritatively managed by FastAPI and the Media Vault.

---

## Section 6 — Citation UX & Proposition-to-Evidence Navigation

The citation architecture translates abstract backend entailment graphs into an effortless, transparent UI.

```
┌─────────────────────────────────────────────────────────────────────────────────────────┐
│                       PROPOSITION-TO-EVIDENCE INTERACTION MODEL                         │
│                                                                                         │
│  [ Answer Prose ]                                                                       │
│  "Cloth is soaked in myrobalan [1] and dried in indirect shade [2]."                    │
│                                │                               │                        │
│             Click [1]          │                    Click [2]  │                        │
│                                ▼                               ▼                        │
│  ┌───────────────────────────────────────────┐ ┌─────────────────────────────────────┐  │
│  │ CITATION CARD 1                           │ │ CITATION CARD 2                     │  │
│  │ Proposition: "Cloth is soaked in myroba-  │ │ Proposition: "Cloth is dried in     │  │
│  │ lan nuts"                                 │ │ indirect shade"                     │  │
│  │ Status: ENTAILED (Verified)               │ │ Status: ENTAILED (Verified)         │  │
│  │ Claim ID: clm_102a (Approved V1.0)        │ │ Claim ID: clm_102b (Approved V1.0)  │  │
│  │ Anchor: Master Raja • Video Segment 01:14 │ │ Anchor: Master Raja • Visual Crop   │  │
│  │ [ Open in Evidence Player ↗ ]             │ │ [ Open in Evidence Player ↗ ]       │  │
│  └───────────────────────────────────────────┘ └─────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────────────────────────────────┘
```

### 6.1 Granular Citation Interaction Mechanics
1. **Hover Preview & Click Docking**: Hovering over citation marker `[1]` opens a lightweight popover showing artisan name, tradition, and evidence type. Clicking docks the full Evidence Player into view and scrolls to the exact segment.
2. **Multi-Claim Sentence Disambiguation**: When multiple claims support a single sentence (*"Cloth is soaked in myrobalan [1] and boiled with alizarin [2]"*), markers are bound directly to their respective sub-clauses, eliminating ambiguity.
3. **Bidirectional Highlighting**: Clicking an evidence card in the citation dock highlights the corresponding text sentence in the answer prose, reinforcing the direct entailment relationship.
4. **Partial Answer Segregation**: If a query asks two questions and only one is evidenced, the interface formats the response into two clear cards:
   - *Card A (Verified Knowledge)*: Fully evidenced answer with citations.
   - *Card B (Documented Limitation)*: Explicit statement of what is missing in the archive.

---

## Section 7 — Abstention & Epistemic Humility UX

In traditional craft preservation, **an unevidenced answer is a critical defect**. The abstention UX treats refusal as an authoritative, respectful outcome rather than a 404 or system crash.

```
┌─────────────────────────────────────────────────────────────────────────────────────────┐
│                           AUTHORITATIVE ABSTENTION PRESENTATION                         │
├─────────────────────────────────────────────────────────────────────────────────────────┤
│                                                                                         │
│  ℹ️ DOCUMENTATION BOUNDARY                                                              │
│  The master craft recordings do not currently document the exact boiling duration      │
│  for alizarin dye under monsoon humidity conditions.                                    │
│                                                                                         │
│  Native Explanation:                                                                    │
│  "மழைக்கால ஈரப்பதத்தில் அலிசரின் சாயக் கொதிப்பு நேரம் குறித்த விவரங்கள்                  │
│   சரிபார்க்கப்பட்ட மூலப் பதிவுகளில் இல்லை."                                             │
│                                                                                         │
│  Reason: INSUFFICIENT_EVIDENCE (Archive Gap)                                            │
│                                                                                         │
├─────────────────────────────────────────────────────────────────────────────────────────┤
│  RELATED DOCUMENTED TOPICS:                                                             │
│  • Standard boiling times in dry season (Recorded by Master Raja) [Explore ↗]           │
│  • Effect of river water minerals on dye fixing [Explore ↗]                             │
│                                                                                         │
│  CONTRIBUTE KNOWLEDGE:                                                                  │
│  Are you a practicing Kalamkari artisan? Help us document this practice [Artisan Portal]│
└─────────────────────────────────────────────────────────────────────────────────────────┘
```

### 7.1 Abstention UX Invariants
1. **Never Blame the User**: The UI never says *"Your query made no sense"*. It states: *"The current archive does not contain verified artisan recordings on this specific detail."*
2. **Distinct From Infrastructure Errors**:
   - An infrastructure error renders an orange/red alert with a *"Retry Connection"* button and correlation ID.
   - An abstention renders a calm, informative blue/gray cultural stewardship card explaining the archival boundary.
3. **Constructive Discovery Pathways**: When abstaining, the UI suggests closely related documented topics and invites practicing artisans to contribute.

---

## Section 8 — Variation & Multi-Artisan Practice Presentation UX

Kaivinai rejects the false premise that there is a single "universal truth" in handmade craft. Variations across families, workshops, and villages are preserved as valuable cultural diversity.

```
┌─────────────────────────────────────────────────────────────────────────────────────────┐
│                        MULTI-ARTISAN VARIATION MATRIX VIEW                              │
├─────────────────────────────────────────────────────────────────────────────────────────┤
│ TOPIC: Cloth Mordanting & Pre-Wash (*Vellai Thuni Padam Seithal*)                       │
├──────────────────────────────────────────┬──────────────────────────────────────────────┤
│ PRACTICE VARIATION A                     │ PRACTICE VARIATION B                         │
│ Master Raja (Sikalnayakanpet Workshop)   │ Master Sundaram (Thanjavur Workshop)         │
├──────────────────────────────────────────┼──────────────────────────────────────────────┤
│ Method: Buffalo Milk + Myrobalan Soak    │ Method: Cow Milk + Alum Pre-Wash             │
│                                          │                                              │
│ Reason Documented:                       │ Reason Documented:                           │
│ "Buffalo milk contains higher fat        │ "Alum tightens the fine cotton weave         │
│ content, which acts as a stronger resist │ without requiring heavy curdling washes."    │
│ against iron outline spreading."         │                                              │
│                                          │                                              │
│ Relationship: VARIES_FROM [clm_102b]     │ Relationship: VARIES_FROM [clm_102a]         │
│ Evidence: Spoken Demo ▶ 04:15            │ Evidence: Spoken Demo ▶ 02:40                │
└──────────────────────────────────────────┴──────────────────────────────────────────────┘
```

### 8.1 Variation Presentation Principles
1. **Side-by-Side Equality**: Distinct practices are rendered in parallel columns or comparative tabs. Neither is labeled "Standard" or "Alternative".
2. **Explicit Causal Attributions**: The interface renders the artisan's exact reasoning (*"why they do it this way"*), honoring their lived craft wisdom.
3. **Relational Badges**: Claims linked via `VARIES_FROM` or `CONTRADICTS` carry subtle comparative chips that allow learners to flip between perspectives seamlessly.

---

## Section 9 — Multilingual, Vernacular & Transliteration UX

The multilingual engine ensures that vernacular Tamil is never subordinated to English, while remaining accessible to global learners.

```
┌─────────────────────────────────────────────────────────────────────────────────────────┐
│                          MULTILINGUAL INTERACTION SYSTEM                                │
├─────────────────────────────────────────────────────────────────────────────────────────┤
│                                                                                         │
│  [ Display Language: Tamil (தமிழ்) | English (ஆங்கிலம்) | Bilingual (இருமொழி) ]        │
│                                                                                         │
│  BILINGUAL CARD EXAMPLE:                                                                │
│  ┌───────────────────────────────────────────────────────────────────────────────────┐  │
│  │ கருப்பு மை தயாரிப்பு (Black Outline Dye Preparation)                             │  │
│  │                                                                                   │  │
│  │ [Ta] துருப்பிடித்த இரும்பை பனை வெல்லத்துடன் 21 நாட்கள் ஊற வைக்க வேண்டும்.        │  │
│  │ [En] Rusted iron must be steeped with palm jaggery for 21 days.                   │  │
│  │ [Tr] turuppiḍitta irumbai panai vellattudan 21 nātkaḷ ūṟa vaikka vēṇḍum.           │  │
│  │                                                                                   │  │
│  │ VERNACULAR GLOSSARY CHIPS:                                                        │  │
│  │ • கருப்பு மை (*karuppu mai*) [Fermented iron outline ink]                         │  │
│  │ • கலம் (*kalam*) [Bamboo pen with wool reservoir]                                 │  │
│  └───────────────────────────────────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────────────────────────────────┘
```

### 9.1 Language Interaction Modes
1. **Three-Way Viewport Toggle**:
   - *Tamil Primacy*: Native Tamil typography, vernacular headers, Tamil audio.
   - *English Accessibility*: English synthesis, preserving native terminology in transliterated chips.
   - *Bilingual Mode*: Synchronized parallel display designed for students, ethnographers, and bilingual diaspora learners.
2. **Tanglish & Code-Mixed Query Support**:
   - The search input accepts Tamil script (*கருப்பு மை*), Latin Tanglish (*karuppu mai eppadi seivathu*), or English (*how to make black dye*).
   - The query bar transparently indicates normalization (*"Searching for: கருப்பு மை / Black iron ink"*), without altering the user's input string.
3. **Phonetic Transliteration Drawer**:
   - Non-Tamil speakers can toggle an inline transliteration drawer displaying vernacular Tamil in scholarly Latin script, aiding pronunciation and auditory recognition during video playback.

---

## Section 10 — Artisan Experience & Contribution Studio

The **Artisan Contribution Studio** is a dignity-centered, accessible workspace designed for practicing artisans and craft practitioners to record, upload, review, and govern their knowledge.

```
┌─────────────────────────────────────────────────────────────────────────────────────────┐
│                            ARTISAN CONTRIBUTION STUDIO                                  │
├─────────────────────────────────────────────────────────────────────────────────────────┤
│  CONTRIBUTING ARTISAN: Raja Gurusamy (Sikalnayakanpet Kalamkari — Illustrative Exemplar)│
├─────────────────────────────────────────────────────────────────────────────────────────┤
│                                                                                         │
│  [ Step 1: Upload Media ] ──► [ Step 2: Consent Deed ] ──► [ Step 3: Candidate Review ] │
│                                                                                         │
│  CANDIDATE EXTRACTION ADJUDICATION QUEUE:                                               │
│                                                                                         │
│  ┌───────────────────────────────────────────────────────────────────────────────────┐  │
│  │ AI-EXTRACTED CANDIDATE CLAIM #04                                                  │  │
│  │ Video Source: "Iron Dye Preparation Part 2.mp4" (Segment 03:12 - 03:45)           │  │
│  │                                                                                   │  │
│  │ Extracted Assertion:                                                              │  │
│  │ "The iron solution is fermented for 10 days before application."                  │  │
│  │                                                                                   │  │
│  │ ⚠️ ARTISAN CORRECTION REQUIRED?                                                   │  │
│  │ Artisan Spoken Audio: "21 நாட்கள் ஊற வைக்கணும்..." (21 days)                     │  │
│  │                                                                                   │  │
│  │ ACTIONS:                                                                          │  │
│  │ [ ✓ APPROVE (Canonical) ]  [ ✏️ CORRECT ASSERTION ]  [ ✕ REJECT (Incorrect) ]      │  │
│  │                                                                                   │  │
│  │ [ 🎙️ Record Voice Note Correction ]                                               │  │
│  └───────────────────────────────────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────────────────────────────────┘
```

### 10.1 Key Artisan Workflows & Governance Invariants
1. **Media Contribution & Upload**:
   - Practicing artisans record techniques directly in workshop environments.
   - Resilient upload patterns support chunking, network drop recovery, and offline queuing. Exact upload UI, chunking parameters, and client transfer mechanics remain implementation-specific.
2. **Consent Deed Administration**:
   - Artisans explicitly declare and manage their consent deeds, defining permitted educational and community access scopes. Support for oral audio consent deeds provides an accessible alternative to written text forms.
3. **Candidate Claim Adjudication**:
   - Artisans review AI-extracted candidate claims, with options to approve, reject, or correct assertions.
   - Correction interfaces may include text editing or voice-note submissions. The exact voice-note recorder UI or transcription correction mechanics remain implementation-specific.
4. **Artisan Epistemic Primacy Affirmation**:
   - Approving a candidate promotes it to canonical status (`ARTISAN_APPROVED`).
   - The UI explicitly affirms that artisan authority governs canonical craft knowledge regardless of formal seniority title; exact governance depends on the tradition and community context. Curators assist with organization and attention flagging, but cannot silently override required artisan authority.

---

## Section 11 — Curator Experience & Stewardship Workspace

Cultural curators and ethnographers assist practicing artisans by organizing archival records, reviewing transcription quality, and linking ethnographic metadata.

```
┌─────────────────────────────────────────────────────────────────────────────────────────┐
│                             CURATOR STEWARDSHIP WORKSPACE                               │
├─────────────────────────────────────────────────────────────────────────────────────────┤
│  COMMUNITY: Sikalnayakanpet Craft Guild • ACTIVE BATCH: Batch #2026-08                  │
├─────────────────────────────────────────────────────────────────────────────────────────┤
│                                                                                         │
│  TRIAGE & ANNOTATION QUEUE:                                                             │
│                                                                                         │
│  ┌───────────────────────────────────────────────────────────────────────────────────┐  │
│  │ Candidate Claim #108: "Application of buffalo milk mordant"                       │  │
│  │ Source: Master Raja Video #02 • Extraction Confidence: High                       │  │
│  │                                                                                   │  │
│  │ Curatorial Actions:                                                               │  │
│  │ [ 🏷️ Attach Glossary Term: 'Vellai Thuni Padam Seithal' ]                          │  │
│  │ [ 🔍 Link Variation to Thanjavur Workshop Practice ]                              │  │
│  │ [ 🚩 Flag for Attention: Transcription audio unclear at 04:12 ]                   │  │
│  │                                                                                   │  │
│  │ ℹ️ GOVERNANCE RESTRICTION:                                                        │  │
│  │ Curators cannot approve canonical claims.                                         │  │
│  │ [ Forward to Artisan with Curatorial Annotations ↗ ]                              │  │
│  └───────────────────────────────────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────────────────────────────────┘
```

### 11.1 Curator Workflows & Guardrails
- **Assistance & Organization**: Curators assist artisans, recommend categorizations, flag unclear audio or low-confidence extractions (`FLAG_FOR_ATTENTION`), and organize candidate claims into coherent review batches.
- **Glossary Linking & Variation Mapping**: Curators associate extracted vernacular terms with regional glossaries and identify known regional divergences using `VARIES_FROM`.
- **Strict Curatorial Non-Override Invariant**: Curators possess no autonomous canonical approval authority. The UI provides recommendation and flagging actions only (*"Recommend for Artisan Review"*); it contains no mechanism for curators to silently bypass or override required artisan authority.

---

## Section 12 — Administrator Experience & Platform Operations Boundary

The Administrative UI is strictly operational, dedicated to platform infrastructure, user administration, and system health.

```
┌─────────────────────────────────────────────────────────────────────────────────────────┐
│                           ADMINISTRATIVE OPERATIONS CONSOLE                             │
├─────────────────────────────────────────────────────────────────────────────────────────┤
│                                                                                         │
│  SYSTEM STATUS: HEALTHY • API GATEWAY: 99.98% • ACTIVE WORKERS: 8                       │
├──────────────────────────┬───────────────────────────┬──────────────────────────────────┤
│ INFRASTRUCTURE HEALTH    │ ASYNCHRONOUS PIPELINES    │ STORAGE & VAULT                  │
├──────────────────────────┼───────────────────────────┼──────────────────────────────────┤
│ PostgreSQL: 12ms avg     │ Celery Queue: 4 jobs      │ S3 Master Vault: 1.4 TB          │
│ Redis Buffer: Normal     │ ASR Pipeline: 1 active    │ Pre-signed Token Rate: 42/min    │
│ Gateway Memory: 420 MB   │ Failed Jobs (24h): 0      │ Quota Utilization: 28%           │
├──────────────────────────┴───────────────────────────┴──────────────────────────────────┤
│                                                                                         │
│  GOVERNANCE BOUNDARY INVARIANT:                                                         │
│  Administrator role possesses zero authority over canonical craft claims or artisan     │
│  consent deeds. Administrative actions are logged to immutable audit streams.           │
└─────────────────────────────────────────────────────────────────────────────────────────┘
```

### 12.1 Operational Boundaries & Governance Invariant
- **Administrative Responsibilities**: User account provisioning, infrastructure monitoring, Celery worker scaling, error log inspection, storage quotas.
- **Zero Craft Authority & Anti-Superuser Invariant**: The administrator role possesses zero craft authority and cannot override artisan decisions, alter canonical claims, bypass consent deeds, or access restricted craft knowledge. There is no superuser administrative path around craft governance.

---

## Section 13 — Media Upload & Asset Ingestion UX

Uploading multi-gigabyte master craft recordings requires resilient, transparent UX patterns.

```
┌─────────────────────────────────────────────────────────────────────────────────────────┐
│                                MEDIA UPLOAD WORKFLOW                                    │
│                                                                                         │
│  1. Selection & Client Validation ──► File format, MIME check, client SHA-256           │
│  2. Consent Deed Selection         ──► Bind to specific artisan consent deed            │
│  3. Gateway Handshake              ──► POST /media/upload/init (Pre-signed ticket)      │
│  4. Direct S3 Binary Upload        ──► Direct PUT with progress tracking                │
│  5. Gateway Verification           ──► POST /media/upload/verify (ETag match)           │
│  6. Ingestion Dispatch             ──► POST /ingestion/dispatch (Celery task enqueued)  │
└─────────────────────────────────────────────────────────────────────────────────────────┘
```

### 13.1 Resilient Upload UX Capabilities
- **Chunked & Resumable Uploads**: Large 4K video recordings are chunked to allow recovery if workshop cellular connections drop.
- **Client-Side SHA-256**: Checksums are computed locally in a Web Worker before upload, preventing corrupted file registration.
- **Storage Path Concealment**: The UI tracks progress against an internal upload ID; S3 bucket names and keys are never displayed in the console or DOM.

---

## Section 14 — Asynchronous Job Lifecycle & Stage Progression UX

The frontend translates backend `AsyncJobResponse` payloads into clear, meaningful progress states without inventing fake percentage spinners.

```
┌─────────────────────────────────────────────────────────────────────────────────────────┐
│                         ASYNCHRONOUS STAGE PROGRESSION TRACKER                          │
├─────────────────────────────────────────────────────────────────────────────────────────┤
│ JOB: "Sikalnayakanpet Dye Preparation Recording" • ID: job_99a8b7c6                     │
├─────────────────────────────────────────────────────────────────────────────────────────┤
│                                                                                         │
│  [ ✓ ] 1. Media Upload & Integrity Check        (Completed)                             │
│  [ ✓ ] 2. Audio Transcoding & Signal Split      (Completed)                             │
│  [ ⟳ ] 3. Tamil Speech Recognition (ASR)        (In Progress: Unit 3 of 5)              │
│        └─ "Transcribing audio segment 3 of 5 (Vernacular Tamil model)"                  │
│  [   ] 4. Visual Keyframe & Gesture Extraction  (Pending)                               │
│  [   ] 5. Proposition Candidate Mining          (Pending)                               │
│  [   ] 6. Awaiting Artisan Review               (Pending)                               │
│                                                                                         │
│  [ Cancel Job (Cooperative Abort) ]  [ View Background Log ]                            │
└─────────────────────────────────────────────────────────────────────────────────────────┘
```

### 14.1 Stage Progression Rules
1. **Discrete Units Over Arbitrary Percentages**: Rather than showing *"47%"*, the UI shows: *"Stage 3 of 5: Transcribing audio segment 3 of 5"*, mapping directly to Celery task metadata.
2. **Transport-Independent Polling / SSE**: The tracker utilizes SSE for interactive live screens, falling back smoothly to 3-second HTTP polling if the event stream disconnects.
3. **Cooperative Cancellation**: Tapping *"Cancel"* sends a cancellation signal to FastAPI, which safely halts downstream stages without corrupting partially registered assets.

---

## Section 15 — Frontend State Architecture & Separation of Concerns

To avoid monolithic or mutable global client stores, Kaivinai enforces a responsibility-driven state taxonomy:

```
┌─────────────────────────────────────────────────────────────────────────────────────────┐
│                           FRONTEND STATE TAXONOMY MATRIX                                │
├───────────────────┬────────────────────────────────────────┬────────────────────────────┤
│ State Category    │ Conceptual Ownership & Lifetime        │ Architectural Invariant    │
├───────────────────┼────────────────────────────────────────┼────────────────────────────┤
│ 1. Server State   │ Cached API representations (Claims,    │ Server state remains       │
│                   │ Assets, Traditions, Glossary).         │ distinct from local UI     │
│                   │ Server is authoritative owner.         │ state; caching/revalidation│
│                   │ Lifespan: Session / Cache TTL.         │ is explicit; not global.   │
├───────────────────┼────────────────────────────────────────┼────────────────────────────┤
│ 2. Session & Auth │ User presentation context, active role,│ Must be represented safely;│
│    State          │ safe token representation.             │ secrets unexposed; frontend│
│                   │ Lifespan: User Session.                │ state is presentation only.│
├───────────────────┼────────────────────────────────────────┼────────────────────────────┤
│ 3. Media Player   │ Current playhead $ms$, seek bounds,    │ Scoped to player component │
│    State          │ active bounding box crop, loop toggle. │ subtree; independent lifecycle.
├───────────────────┼────────────────────────────────────────┼────────────────────────────┤
│ 4. Form & Edit    │ Candidate corrections, review notes,   │ Scoped to edit/submission  │
│    State          │ upload metadata drafts.                │ workflow; discarded on done.
├───────────────────┼────────────────────────────────────────┼────────────────────────────┤
│ 5. Async Job      │ Active task IDs, discrete stage        │ Maps to backend job stages;│
│    State          │ progression, terminal outcome.         │ transport-independent.     │
├───────────────────┼────────────────────────────────────────┼────────────────────────────┤
│ 6. Q&A Streaming  │ Partial incoming event chunks, status  │ Terminal grounding commit; │
│    State          │ buffer, grounding verification report. │ no ungrounded authority.   │
├───────────────────┼────────────────────────────────────────┼────────────────────────────┤
│ 7. UI Preference  │ Language toggle (ta/en), transcript    │ Local presentation state;  │
│    State          │ drawer toggle, theme preference.       │ persists safely in client. │
└───────────────────┴────────────────────────────────────────┴────────────────────────────┘
```

### 15.1 State Responsibilities & Isolation Invariants
1. **Server State Separation**:
   - Server state must remain distinct from local UI state.
   - Server data caching, invalidation, and revalidation must be explicit.
   - Server state must not become global mutable client state unnecessarily.
   - Dedicated client cache libraries (such as TanStack Query or SWR) remain implementation candidates, classified as **IMPLEMENTATION-SPECIFIC**.
2. **Authentication & Session Representation**:
   - Authentication and session state must be represented safely in the frontend.
   - Credentials, tokens, and backend secrets must not be exposed unnecessarily to client-side scripts.
   - The backend gateway remains authoritative for authentication and authorization.
   - Frontend session state represents presentation state, not a security boundary. Exact session management mechanisms (e.g., HTTP-only cookie mirrors, React Context wrappers) remain **IMPLEMENTATION-SPECIFIC**.
3. **Local UI & Player State**:
   - Ephemeral media player state (scrubber position, active loop bounds, spatial zoom) belongs to the player subtree or local hooks, preventing unnecessary root component re-renders.

---

## Section 16 — Data Fetching, Rendering & Revalidation Strategy

Kaivinai adopts a flexible, responsibility-driven rendering and data-fetching strategy:

```
┌─────────────────────────────────────────────────────────────────────────────────────────┐
│                           BALANCED RENDERING & FETCHING ARCHITECTURE                    │
│                                                                                         │
│  [ Server Rendering (SSR / Static) ] ──────────────────────────────────────────────┐     │
│   • Applied where beneficial for initial delivery, SEO, and static craft docs.     │     │
│   • Respects backend authorization and content freshness.                           │     │
│   • Reduces client JavaScript execution overhead.                                   │     │
│                                                                                    │     │
│  [ Client Rendering (Interactive Islands) ] ───────────────────────────────────────┤     │
│   • Applied where continuous user interaction requires it:                         │     │
│     - Multimodal evidence player scrubbing and looping                             │     │
│     - Grounded Q&A dialogs and validation-gated streaming                           │     │
│     - Artisan candidate claim adjudication and voice-note recording                │     │
│   • Fetches via typed FastAPI client with bearer tokens.                           │     │
│   • Explicit revalidation triggers on review or mutation actions.                  │     │
└────────────────────────────────────────────────────────────────────────────────────┘
```

### 16.1 Rendering Strategy Invariants
1. **Context-Appropriate Rendering**:
   - Use server rendering where beneficial (e.g., public craft catalog pages, tradition overviews, static vernacular glossary entries).
   - Use client rendering where interaction requires it (e.g., interactive evidence player, candidate review tools, search inputs).
   - The frontend architecture should avoid unnecessary client-side JavaScript.
   - Caching and revalidation must respect backend authorization and content freshness.
   - The exact rendering mode (Server Components, SSR, ISR, CSR) remains an implementation decision informed by performance and UX evaluation.

### 16.2 Ingress Contract Client & Boundary Invariants
- The frontend consumes a **statically typed API client** generated directly from FastAPI's OpenAPI specification (`openapi.json`).
- Hand-written fetch wrappers, untyped `any` request payloads, and ad-hoc URL constructions are strictly prohibited.
- The frontend has zero direct database connections, zero model provider calls, and zero independent server-side database backends in Next.js.
- All network requests automatically attach `X-Request-ID` and trace context headers.

---

## Section 17 — Next.js Application Architecture & Route Decomposition

Kaivinai adopts the Next.js **App Router** (`app/`) architecture, structured into domain-oriented feature modules:

```
src/
├── app/                                # Next.js App Router Pages & Layouts
│   ├── (public)/                       # Learner-facing public routes
│   │   ├── crafts/
│   │   │   └── [traditionId]/          # Tradition overview & process stepper
│   │   ├── ask/                        # Grounded Q&A interface
│   │   └── glossary/                   # Vernacular craft terminology explorer
│   ├── studio/                         # Artisan contribution & review portal
│   │   ├── upload/                     # Resumable media uploader
│   │   └── reviews/                    # Candidate claim adjudication queue
│   ├── curation/                       # Curator workspace
│   │   └── triage/                     # Metadata linking & attention flags
│   ├── admin/                          # Operations & infrastructure console
│   └── layout.tsx                      # Root layout, fonts, bilingual shell
├── components/                         # UI Components
│   ├── shared/                         # Domain-agnostic design system primitives
│   │   ├── Button, Modal, Drawer, Tooltip, Badge, Tabs
│   └── domain/                         # Craft-specific presentation components
│       ├── evidence/                   # Multimodal Evidence Player, Spatial Crop
│       ├── qa/                         # Grounded Answer Card, Citation Dock
│       ├── process/                    # Procedural Stepper, Technique Map
│       ├── multilingual/               # Vernacular Chip, Script Toggle
│       └── studio/                     # Voice Note Recorder, Approval Banner
├── lib/                                # Core Utilities & Clients
│   ├── api/                            # Auto-generated typed FastAPI client
│   ├── hooks/                          # Reusable domain hooks (usePlayer, useJob)
│   └── utils/                          # Transliteration formatters, time offsets
└── types/                              # TypeScript interfaces mirrored from OpenAPI
```

---

## Section 18 — Component Architecture & Domain Boundaries

Components are decomposed strictly around user domain concepts, never database tables:

```
┌─────────────────────────────────────────────────────────────────────────────────────────┐
│                            COMPONENT DOMAIN BOUNDARIES                                  │
├───────────────────────┬─────────────────────────────────────────────────────────────────┤
│ Domain Module         │ Core User-Facing Component Roster                               │
├───────────────────────┼─────────────────────────────────────────────────────────────────┤
│ **Evidence Domain**   │ `<EvidencePlayer>`, `<SpatialCropOverlay>`, `<TranscriptSpan>`, │
│                       │ `<PlaybackBoundsScrubber>`, `<EvidenceCard>`                    │
├───────────────────────┼─────────────────────────────────────────────────────────────────┤
│ **Q&A Domain**        │ `<GroundedAnswerCard>`, `<CitationChip>`, `<CitationDock>`,     │
│                       │ `<AbstentionBanner>`, `<VariationSplitView>`                    │
├───────────────────────┼─────────────────────────────────────────────────────────────────┤
│ **Process Domain**    │ `<CraftProcessStepper>`, `<TechniqueCard>`, `<MaterialPill>`,   │
│                       │ `<TacitWarningCallout>`, `<ArtisanAttributionBadge>`            │
├───────────────────────┼─────────────────────────────────────────────────────────────────┤
│ **Multilingual**      │ `<VernacularTerm>`, `<BilingualGlossaryDrawer>`,                │
│                       │ `<TransliterationLabel>`, `<ScriptToggle>`                      │
├───────────────────────┼─────────────────────────────────────────────────────────────────┤
│ **Studio Domain**     │ `<ResumableUploader>`, `<ConsentDeedForm>`,                     │
│                       │ `<VoiceCorrectionRecorder>`, `<CandidateAdjudicationCard>`      │
└───────────────────────┴─────────────────────────────────────────────────────────────────┘
```

---

## Section 19 — Comprehensive Multimodal Accessibility (a11y)

Craft knowledge transfer requires deep sensory engagement. Kaivinai treats accessibility as an architectural foundation:

1. **Architectural Accessibility Requirement**:
   - Accessibility is an architectural requirement across all user interfaces, targeting applicable WCAG standards.
   - Comprehensive accessibility requirements include: full keyboard operability, screen-reader semantic structures, synchronized captions/transcripts, accessible focus management, accessible forms, non-color-only status indicators, high-legibility multilingual script rendering, reduced-motion preferences, and accessible multimedia.
2. **Screen Reader Semantic Hierarchy**:
   - Every citation chip `[1]` includes an accessible label (e.g., `aria-label="Citation 1: Spoken testimony by Artisan Raja regarding iron dye steeping"`).
   - Process steppers use proper `aria-current="step"` and ordered list semantics (`<ol>`, `<li>`).
3. **Multimodal Captions & Transcripts**:
   - Media players provide synchronized captions in both vernacular Tamil and translated English.
   - For audio recordings, interactive transcripts provide synchronized text seeking and visual highlight tracking.
4. **Visual Contrast & Non-Color Cues**:
   - Contrast, color palettes, focus indicators, and visual cues must be evaluated empirically against the implemented UI to satisfy applicable WCAG criteria. Universal numerical ratios (such as a fixed 7:1) are empirical evaluation targets rather than permanent architectural invariants.
   - Status indicators (e.g., `FULLY_GROUNDED`, `ABSTAINED`) never rely solely on color; they feature explicit text labels and iconography.
5. **Keyboard Operability & Focus Management**:
   - All interactive elements, media controls, evidence docks, citation chips, and dialogs must support complete keyboard navigation and accessible focus management.
   - Evidence players must support keyboard-operable inspection controls. Specific keyboard shortcut bindings (e.g., Space, J/L, bracket keys) remain configurable implementation-level details.

---

## Section 20 — Responsive Design & Adaptive Device Strategy

1. **Workshop-Adapted Contribution Flow**:
   - Practicing artisans frequently record and review in workshop environments using mobile devices.
   - The Artisan Studio is engineered for responsive mobile and handheld viewports, featuring large touch targets and camera/microphone access where supported.
2. **Adaptive Q&A Layout**:
   - Responsive layouts adapt grounded Q&A presentation: e.g., dual-pane side-by-side viewports on wider desktop screens and accessible bottom-sheet or stacked views on mobile screens. Exact breakpoint thresholds and layouts remain experimental and configurable.
3. **Low-Bandwidth Adaptation**:
   - Accommodates constrained network conditions (such as `navigator.connection.saveData`), allowing deferred high-resolution video streams in favor of verified keyframe crops and synchronized transcripts.

---

## Section 21 — Frontend Performance & Resource Delivery Architecture

Performance targets are empirical evaluation parameters governed by Phase 8; the frontend architecture incorporates defensive efficiency principles:
1. **Media Stream Lazy Loading**: Video and heavy audio streams defer binary preloading until activated by user interaction.
2. **Asset Optimization**: Responsive image formats (WebP/AVIF) and responsive source sets optimize high-resolution craft documentation.
3. **Code Splitting & Progressive Hydration**: Specialized studio tools (e.g., audio recorders, spatial crop annotators) are dynamically imported, minimizing initial bundle weight for learners.
4. **Bandwidth-Aware Architecture**: Efficient media loading, appropriate lazy loading, code splitting, and caching ensure responsive interaction across diverse network environments.

---

## Section 22 — Security, Consent Visibility & Privacy UX

1. **Safe Presentation of Session State**:
   - Authentication and session state must be represented safely in the frontend.
   - Credentials, bearer tokens, and internal backend secrets must never be exposed unnecessarily to client-side scripts.
   - Frontend session state is strictly presentation state; the backend gateway remains the sole authoritative security boundary for authentication and authorization. Exact session storage mechanics remain implementation-specific.
2. **Opaque Evidence Reference Isolation**:
   - The frontend consumes opaque `evidence_ref` tokens exclusively. It never receives, handles, or exposes raw S3 bucket keys, internal storage identifiers, provider credentials, or filesystem paths. Pre-signed media access remains authoritatively generated by FastAPI.
3. **Consent Scope Visibility**:
   - Every master media asset renders an immutable **Consent Scope Badge** (`PUBLIC_EDUCATIONAL`, `RESTRICTED_COMMUNITY`), reassuring artisans that their terms are transparently respected.
4. **Restricted Knowledge Shielding**:
   - Assets or claims tagged with community restrictions render an informational banner requiring verified guild credentials. The frontend enforces presentation-level shielding while FastAPI enforces authoritative authorization.

---

## Section 23 — Error, Loading, Stale & Empty State System

The UI never uses a generic "Something went wrong" screen. Every condition has an expressive state component:

```
┌─────────────────────────────────────────────────────────────────────────────────────────┐
│                              EXPRESSIVE STATE MATRIX                                    │
├────────────────────┬────────────────────────────────────────────────────────────────────┤
│ State Type         │ Visual Treatment & User Guidance                                   │
├────────────────────┼────────────────────────────────────────────────────────────────────┤
│ **Archival Empty** │ "No recordings documented for this process step yet. Invite a      │
│                    │ practicing artisan to contribute [Artisan Portal]."                │
├────────────────────┼────────────────────────────────────────────────────────────────────┤
│ **Abstention**     │ Cultural stewardship card explaining the exact evidentiary gap in  │
│                    │ both English and Tamil, with suggested related documented topics.  │
├────────────────────┼────────────────────────────────────────────────────────────────────┤
│ **Network Drop**   │ Non-blocking toast: "Connection lost. Upload paused. Resuming      │
│                    │ automatically when connection returns..."                          │
├────────────────────┼────────────────────────────────────────────────────────────────────┤
│ **Stale Draft**    │ "A newer approved version of this claim exists (V2.0) [View New ↗]"│
├────────────────────┼────────────────────────────────────────────────────────────────────┤
│ **Forbidden Role** │ "Curators cannot execute canonical promotions. This action is      │
│                    │ reserved exclusively for the contributing artisan under governance"│
└────────────────────┴────────────────────────────────────────────────────────────────────┘
```

---

## Section 24 — Grounded Answer Presentation Architecture

The structure of an answer guarantees transparent epistemic lineage:

```
GroundedAnswerContainer
├── EpistemicStatusBar (FULLY_GROUNDED / PARTIALLY_GROUNDED / ABSTAINED)
├── AnswerProseView
│   ├── Sentence [1] (Inline Citation Chip bound to Claim #1)
│   ├── Sentence [2] (Inline Citation Chip bound to Claim #2)
│   └── VariationCalloutBox (Comparative differences between Artisan A and Artisan B)
├── CitationDock (Side-by-side or Bottom Sheet)
│   ├── EvidenceCard #1 (Spoken Testimony • Artisan Raja [Illustrative Exemplar] • Seek 02:14-02:45)
│   └── EvidenceCard #2 (Visual Demonstration • Artisan Sundaram [Illustrative Exemplar] • Crop)
└── LimitationBoundaryFooter (Transparent summary of unevidenced aspects)
```

*Prohibition*: Internal model reasoning traces, chain-of-thought tokens, or probability scores are **never** rendered to learners. Trust is built on human evidence, not AI explanations.

---

## Section 25 — Craft Pedagogy & Learning Experience Design

Kaivinai is designed for genuine traditional craft learning, going far beyond superficial Q&A. While specific examples throughout this specification cite reference traditions (such as Sikalnayakanpet Kalamkari and Thanjavur traditions), the pedagogical architecture is fully craft-generic across any documented craft form:
1. **Sensory & Tacit Cues**: UI callouts highlight sensory cues that cannot be captured in textbooks (e.g., smell of fermented solutions, acoustic ring of properly fired bronze, tactile tackiness of cloth).
2. **Tool Geometry Diagrams**: High-resolution diagrams showing physical tool geometries, binding angles, and ergonomic grips.
3. **Material Sourcing Lineage**: Maps and guides showing raw material sourcing, mineral properties, and traditional supplier contexts.

---

## Section 26 — UX Design for Epistemic Trust & Humility

The UI deliberately cultivates **epistemic humility**:
- **Banned Language**: *"AI thinks"*, *"Our AI discovered"*, *"100% verified by algorithms"*, *"Definitive craft rules"*.
- **Mandated Language**: *"Documented by Artisan [Name]"*, *"According to workshop practice in [Tradition/Location]"*, *"Archive currently holds no verified evidence for this step"*.
- **Artisan Prominence**: Contributing artisans' names, lineages, and workshop contexts appear prominently, honoring their intellectual sovereignty.

---

## Section 27 — Frontend Observability, Telemetry & Privacy Boundaries

1. **Correlation Propagation**: Every user interaction, grounded query, and upload request propagates `X-Request-ID` and `X-Correlation-ID` for end-to-end tracing across FastAPI and Celery.
2. **Privacy Firewall**:
   - Frontend telemetry logs interaction events (e.g., `CLICK_CITATION`, `PLAY_EVIDENCE`, `TOGGLE_LANGUAGE`).
   - Frontend telemetry **never** logs raw video/audio chunks, restricted craft secrets, or personal phone numbers.

---

## Section 28 — UX Usability Evaluation & Phase 8 Integration

Frontend usability is formally evaluated against the scientific framework established in Phase 8:
- **Evidence Discoverability Rate**: Percentage of learners who inspect the supporting evidence card after receiving an answer.
- **Abstention Comprehension**: Usability tests verifying that learners understand *why* the system refused to answer rather than assuming system breakage.
- **Multilingual Friction Metric**: Tracking the time required for vernacular Tamil speakers to complete contribution and review workflows.
- **Variation Clarity**: Testing whether learners can distinguish two contrasting artisan practices without assuming one is "wrong".

---

## Section 29 — Architectural Alternatives & Tradeoff Analysis

```
┌──────────────────────────────────────────────────────────────────────────────────────────┐
│                           FRONTEND ARCHITECTURE TRADEOFF MATRIX                          │
├─────────────────────┬──────────────┬──────────────────┬───────────────┬──────────────────┤
│ Architectural Model │ Pedagogical  │ Strict API       │ Bundle / SSR  │ Maintenance /    │
│                     │ & Media Fit  │ Decoupling       │ Performance   │ Complexity       │
├─────────────────────┼──────────────┼──────────────────┼───────────────┼──────────────────┤
│ 1. Traditional Next │ MEDIUM       │ POOR (Risk of DB │ HIGH          │ MEDIUM           │
│    Monolith (API rts│              │ in Next API rts) │               │                  │
├─────────────────────┼──────────────┼──────────────────┼───────────────┼──────────────────┤
│ 2. Client-Heavy SPA │ HIGH         │ EXCELLENT        │ POOR (SEO &   │ LOW              │
│    (Pure Vite/React)│              │ (FastAPI only)   │ Initial Load) │                  │
├─────────────────────┼──────────────┼──────────────────┼───────────────┼──────────────────┤
│ **3. Next.js App    │ **EXCELLENT**│ **EXCELLENT**    │ **EXCELLENT** │ **LOW-MEDIUM**   │
│    Router + Typed   │ (SSR Docs +  │ (No DB in Next;  │ (Optimized    │ (Optimal student │
│    FastAPI Client** │ Interactive) │ OpenAPI typed)   │ Media/Fonts)  │ team balance)    │
├─────────────────────┼──────────────┼──────────────────┼───────────────┼──────────────────┤
│ 4. Micro-Frontends  │ POOR         │ COMPLEX          │ VERY POOR     │ VERY HIGH        │
│    (Multiple apps)  │ (Fragmented) │                  │ (Overhead)    │ (Overengineered) │
└─────────────────────┴──────────────┴──────────────────┴───────────────┴──────────────────┘
```

### Architectural Selection: Model 3 (Next.js App Router + Typed FastAPI Client)
- Combines server-side rendering for tradition documentation and search indexing with rich interactive client components for media playback and grounded Q&A.
- Enforces an absolute firewall: Next.js contains **zero server routes that connect to databases**; all data flows through FastAPI.

---

## Section 30 — Frontend Anti-Patterns Catalog (Strictly Prohibited)

1. **Direct Database Access**: Next.js Server Components importing database clients or querying PostgreSQL/pgvector directly.
2. **Direct AI Foundation Model Calls**: Browser or Next.js code calling OpenAI, Anthropic, or Hugging Face APIs directly.
3. **Frontend Authorization as Security**: Treating frontend UI state, hidden buttons, or client conditionals as a security boundary; FastAPI authoritatively enforces all permissions.
4. **Duplicating Backend Business Logic**: Re-implementing proposition validation, retrieval fusion, or grounding scoring logic in TypeScript.
5. **Database-Table-Driven Component Trees**: Designing UI components that mirror relational tables (`<KnowledgeClaimsTable>`, `<MediaSegmentsGrid>`) instead of user-facing pedagogical concepts.
6. **Exposing Internal S3 Paths**: Rendering raw S3 URIs (`s3://...`) or internal storage keys in the DOM or network payloads.
7. **Model Confidence as Truth**: Displaying percentage chips (*"98% True"*) derived from LLM output probabilities.
8. **Streaming Unvalidated Assertions**: Emitting raw generation tokens to learners as authoritative knowledge before Phase 6 grounding validation completes.
9. **Silent Consensus Averaging**: Flattening multi-artisan variations into a single generic consensus answer.
10. **Silent Terminology Erasure / Replacement**: Silently translating vernacular terms away into generic approximations rather than preserving native terminology as authoritative and providing translations as derived representations.
11. **Global Mutable Server State**: Converting server API responses into bloated global mutable client state rather than maintaining explicit caching, isolation, and revalidation boundaries.
12. **Premature Micro-Frontends**: Splitting the frontend into multiple separate repositories or overengineered remote containers.
13. **Speculative Future Features**: Writing dead UI mockups for unimplemented robotic or sensor capabilities.
14. **Generic AI Chatbot Replacement**: Replacing structured process steppers, vernacular tooltips, and evidence cards with a generic conversational text box.

---

## Section 31 — Phase 1–10 Full Compatibility Audit

| Phase | Subsystem Dimension | Compatibility Verification |
|---|---|---|
| **Phase 1** | Problem & Product Vision | **COMPATIBLE.** Contributing artisans remain the sole source of craft truth; reference traditions (e.g., Sikalnayakanpet Kalamkari and Thanjavur traditions) serve as illustrative exemplars while architecture is craft-generic; AI is strictly supporting intelligence; physical evidence anchors all claims. |
| **Phase 2** | Knowledge Architecture | **COMPATIBLE.** `KnowledgeClaim` remains the atomic unit of documented knowledge; multi-artisan variation is preserved without consensus averaging; vernacular terminology is preserved as authoritative source evidence. |
| **Phase 3** | PostgreSQL Data Architecture | **COMPATIBLE.** **Zero database schema modifications, zero migrations, zero new tables.** Frontend has zero direct database connections and relies strictly on existing persistence models. |
| **Phase 4** | AI Ingestion Pipeline | **COMPATIBLE.** Candidate extractions remain untrusted drafts subject to mandatory human governance; negative evaluation data consent scopes are respected; upload workflows dispatch asynchronous jobs. |
| **Phase 5** | Retrieval Subsystem | **COMPATIBLE.** Frontend consumes authorized retrieval bundles compiled by Phase 5 via FastAPI; never executes independent queries or vector searches; opaque `evidence_ref` tokens resolved via signed gateway endpoints. |
| **Phase 6** | Grounded Generation | **COMPATIBLE.** Proposition-level grounding validation and authoritative generation remain backend responsibilities; frontend strictly respects streaming safety firewalls; domain abstention is rendered as a first-class respectful outcome. |
| **Phase 7** | Multilingual Architecture | **COMPATIBLE.** Original vernacular terminology is preserved and remains authoritative; translations, functional glosses, and transliterations serve as derived accessibility representations; no silent erasure or replacement of native terms; cross-lingual search and Tanglish queries supported. |
| **Phase 8** | Evaluation Framework | **COMPATIBLE.** Usability evaluation aligns with Phase 8 empirical metrics; evaluation APIs and gold benchmark sets remain strictly isolated from learner UI; UX metrics are not conflated with craft truth. |
| **Phase 9** | Model Strategy & Selection | **COMPATIBLE.** Frontend is completely model-agnostic; consumes abstract capability outputs via FastAPI; zero vendor-specific SDKs or endpoints in frontend code. |
| **Phase 10** | API Contracts & Boundaries | **COMPATIBLE.** Frontend consumes explicit FastAPI wire contracts without inventing alternative backend semantics; async jobs map to transport-independent stages; opaque evidence references conceal storage internals; boundaries between roles and states strictly honored. |

**Explicit Database Confirmation**: **NO DATABASE SCHEMA CHANGES.** Phase 11 introduces zero migrations, zero DDL updates, and zero table additions.

---

## Section 32 — Final Architectural Classification

### 1. LOCKED (Architectural Invariants)
- **Frontend / Backend Responsibility Boundary**: Next.js is strictly an untrusted presentation client; FastAPI is the sole authoritative backend and orchestration boundary.
- **Client Access Prohibition**: Zero direct frontend access to PostgreSQL, pgvector, Redis, S3 object storage, or external AI model provider APIs; zero secondary database backends inside Next.js.
- **Evidence & Provenance Preservation Invariant**: Authoritative craft knowledge presented by the frontend must preserve its provenance and evidence relationship where evidence is applicable. The UI must provide an appropriate path to inspect supporting evidence when such evidence is available and authorized.
- **Authorization & Security Boundary**: Frontend session state is presentation state, not a security boundary; server-side authorization and consent enforcement remain authoritative; backend enforces consent scopes and usage rights.
- **Streaming Grounding Safety**: Intermediate generation tokens must never be presented to learners as authoritative craft knowledge without passing Phase 6 grounding validation; FastAPI and Phase 6 own validation; frontend does not duplicate grounding logic.
- **Artisan Authority Presentation**: Artisan authority governs canonical craft knowledge; curators assist, organize, and flag but cannot silently override required artisan authority; administrators manage platform health with zero craft authority and no consent bypass.
- **Multi-Artisan Variation Preservation**: Variations across artisans and traditions must be rendered side-by-side with explicit attribution, never averaged or erased into false consensus.
- **Vernacular Terminology Preservation**: Original vernacular terminology is preserved and remains authoritative; translations, functional glosses, and transliterations are derived representations; translation must not silently erase or replace original terms where preserving them is important; learners may receive understandable explanations in their requested language.
- **Accessibility as Architectural Requirement**: Accessibility is a non-negotiable architectural requirement across all user interfaces, targeting applicable WCAG requirements (including keyboard operability, screen readers, synchronized captions/transcripts, focus management, accessible forms, non-color-only status indicators, multilingual script legibility, and reduced motion).
- **Epistemic Abstention UX**: Missing evidence triggers an authoritative, respectful domain abstention explaining the archival boundary rather than speculative synthesis or generic 404 errors.
- **Opaque Evidence Reference Isolation**: Public APIs and client components reference evidence strictly through opaque `evidence_ref` tokens; S3 storage paths, keys, and internal identifiers remain completely unexposed.
- **Zero Database Schema Modifications**: Phase 11 introduces zero database migrations, new tables, or schema modifications.

### 2. EXPERIMENTAL (Empirically Evaluated via Phase 8 & Usability Testing)
- **Interactive Citation Layouts**: Side-by-side docking vs. slide-up bottom sheets vs. interactive popovers across different screen viewports.
- **Bilingual Display Density**: Evaluating cognitive load between split-column parallel bilingual views, drawer overlays, and hover-activated vernacular glosses.
- **Progressive Streaming Presentation Modes**: Progress status events vs. validated proposition-chunked emission vs. provisional streaming with terminal commit gating.
- **Detailed Media Inspection UX**: Specific inspection controls, segment looping interactions, and playback speed adjustments evaluated for learning effectiveness.
- **Caching & Revalidation Strategies**: Evaluating cache invalidation timings and revalidation intervals under varying network conditions.
- **Responsive Interaction Patterns**: Dynamic adaptation between desktop split-views and mobile drawer sheets.

### 3. CONFIGURATION (Operational Parameters)
- Visual theme design tokens (color palettes, font families, typography scale, spacing units).
- Maximum client-side upload chunk size and upload retry limits.
- Default pagination limits across catalog and review views.
- Polling intervals and subscription reconnect timeouts for asynchronous job tracking.
- Low-bandwidth asset quality thresholds and default media loading behaviors.
- UI timing parameters, debouncing intervals, and animation transition curves.

### 4. IMPLEMENTATION-SPECIFIC (Component & Library Details)
- State management and caching library (TanStack Query, SWR, or equivalent candidate).
- Authentication and session state presentation mechanism (React Context, HTTP-only cookie mirror, or equivalent safe presentation layer).
- CSS and styling framework (Vanilla CSS, CSS Modules, or confirmed TailwindCSS version).
- Component library and design system primitives.
- Video player wrapper library (native HTML5 `<video>` custom wrapper vs. Video.js or equivalent).
- Form management and client validation library (React Hook Form, Formik, native forms with Zod).
- API client generation tooling (openapi-typescript, openapi-generator, or equivalent).
- Route-level rendering mode choices (SSR vs. CSR vs. ISR per route based on empirical evaluation).
- Exact keyboard shortcut key assignments (e.g., Space, J/L, bracket keys).

### 5. DEFERRED (Scheduled for Future Capabilities)
- Learner real-time webcam gesture comparison (Capability K).
- Interactive audio pronunciation coaching.
- Collaborative multi-curator live annotation canvas.
- Offline progressive web application (PWA) sync for remote village fieldwork.

---

## Section 33 — Audit Checklist & Final Locked Status Statement

### Audit Verification
1. FastAPI remains the authoritative backend boundary: **VERIFIED.**
2. Next.js remains presentation/client only: **VERIFIED.**
3. No direct client access to PostgreSQL, pgvector, Redis, or model providers: **VERIFIED.**
4. No database schema changes, migrations, or new tables introduced: **VERIFIED.**
5. No implementation code, endpoint files, or page files created: **VERIFIED.**
6. Evidence-first pedagogical presentation strictly enforced: **VERIFIED.**
7. Artisan authority over canonical craft knowledge preserved: **VERIFIED.**
8. Curators and admins strictly prevented from overriding artisan authority: **VERIFIED.**
9. Streaming grounding safety guarantees upheld: **VERIFIED.**
10. Opaque evidence references maintained without leaking storage keys: **VERIFIED.**
11. Domain abstention rendered as first-class respectful outcome: **VERIFIED.**
12. Multi-artisan variations preserved without synthetic averaging: **VERIFIED.**
13. Vernacular Tamil primacy and terminology preserved: **VERIFIED.**
14. Comprehensive multimodal accessibility (a11y) established as architectural requirement: **VERIFIED.**
15. Resilient, chunked media upload UX defined: **VERIFIED.**
16. Async job tracking uses discrete stages instead of fake percentages: **VERIFIED.**
17. Frontend state categories separated without bloated global stores: **VERIFIED.**
18. Next.js App Router structured into clean domain modules: **VERIFIED.**
19. Frontend anti-patterns cataloged and prohibited: **VERIFIED.**
20. Phases 1–10 architectural decisions remain completely unchanged: **VERIFIED.**

### Status Statement
**PHASE 11: FRONTEND ARCHITECTURE & USER EXPERIENCE — LOCKED**

---
*End of Phase 11 Specification Document.*
