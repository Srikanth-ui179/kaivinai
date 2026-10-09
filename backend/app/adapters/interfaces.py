"""Pure abstract interfaces and typed contracts for Phase 9 AI capability adapters.

All external AI model integrations and local inference runtimes reside strictly
behind these eight typed capability protocols:
1. SpeechToTextProvider: Audio-to-text transcription with timestamped segments.
2. EmbeddingProvider: Text-to-dense-vector embedding generation.
3. RerankerProvider: Cross-encoder candidate reranking over retrieved evidence.
4. ExtractionProvider: Multimodal candidate claim extraction from transcripts/keyframes.
5. GroundedGenerationProvider: Synthesis of natural language answers strictly from evidence.
6. GroundingValidatorProvider: Modality-aware entailment and citation verification.
7. TranslationProvider: Non-destructive cross-lingual text translation.
8. TransliterationProvider: Language-neutral transliteration and phonetic glossing.

Zero vendor SDK leakage: Concrete adapters isolate proprietary client libraries,
ensuring application logic depends exclusively on these contracts.
"""

import uuid
from enum import StrEnum
from typing import Any, Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field

# ==============================================================================
# Common Execution Trace Metadata
# ==============================================================================


class CostTelemetry(BaseModel):
    """Execution cost and resource consumption metrics."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    input_tokens: int = Field(default=0, ge=0)
    output_tokens: int = Field(default=0, ge=0)
    input_media_duration_sec: float = Field(default=0.0, ge=0.0)
    estimated_cost_usd: float = Field(default=0.0, ge=0.0)


class ExecutionTraceMetadata(BaseModel):
    """Standardized provenance metadata returned by every capability execution."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    trace_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    capability: str
    provider_id: str
    model_id: str
    model_version: str
    pipeline_version: str = "0.1.0"
    config_version: str = "default"
    prompt_template_version: str | None = None
    input_media_id: str | None = None
    retrieval_index_id: str | None = None
    evaluation_dataset_version: str | None = None
    experiment_id: str | None = None
    input_language: str = "ta"
    output_language: str = "ta"
    execution_start_time: str
    execution_duration_ms: int = Field(default=0, ge=0)
    cost_telemetry: CostTelemetry = Field(default_factory=CostTelemetry)


# ==============================================================================
# 1. Speech-to-Text Contract
# ==============================================================================


class TranscriptWord(BaseModel):
    """Time-aligned individual transcribed token with confidence."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    word: str
    start_ms: int = Field(ge=0)
    end_ms: int = Field(ge=0)
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)


class TranscriptSegment(BaseModel):
    """Timestamped transcription segment bounding a spoken utterance."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    start_ms: int = Field(ge=0)
    end_ms: int = Field(ge=0)
    text: str
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)
    words: list[TranscriptWord] = Field(default_factory=list)


class TranscriptResult(BaseModel):
    """Structured transcription output with alignment and detected language."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    full_text: str
    segments: list[TranscriptSegment] = Field(default_factory=list)
    words: list[TranscriptWord] = Field(default_factory=list)
    detected_language: str = "ta"
    language_confidence: float = Field(default=1.0, ge=0.0, le=1.0)
    trace: ExecutionTraceMetadata | None = None


@runtime_checkable
class SpeechToTextProvider(Protocol):
    """Phase 9 Capability: Audio-to-text transcription with timestamped segments."""

    async def transcribe(
        self,
        audio_bytes: bytes,
        language: str = "ta",
        glossary: list[str] | None = None,
    ) -> TranscriptResult:
        """Transcribe audio bytes into text with timestamped segments."""
        ...


# ==============================================================================
# 2. Embedding Contract
# ==============================================================================


class EmbeddingResult(BaseModel):
    """Structured vector embedding output with dimension and token counts."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    vectors: list[list[float]]
    dimension: int = Field(gt=0)
    token_counts: list[int] = Field(default_factory=list)
    trace: ExecutionTraceMetadata | None = None


@runtime_checkable
class EmbeddingProvider(Protocol):
    """Phase 9 Capability: Text-to-dense-vector embedding generation."""

    async def embed_texts(
        self,
        texts: list[str],
        input_type: str = "DOCUMENT",
    ) -> list[list[float]]:
        """Generate dense vector embeddings for input text passages."""
        ...


# ==============================================================================
# 3. Reranker Contract
# ==============================================================================


class RerankerCandidate(BaseModel):
    """Candidate passage with identifier supplied for cross-encoder reranking."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    candidate_id: str
    text: str


class RankedCandidate(BaseModel):
    """Ordered candidate result with cross-encoder relevance score."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    candidate_id: str
    score: float = Field(ge=0.0, le=1.0)
    rank: int = Field(ge=1)


class RerankerResult(BaseModel):
    """Ranked candidate list with trace metadata."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    ranked_results: list[RankedCandidate]
    trace: ExecutionTraceMetadata | None = None


@runtime_checkable
class RerankerProvider(Protocol):
    """Phase 9 Capability: Cross-encoder candidate reranking over retrieved evidence."""

    async def rerank(
        self,
        query: str,
        candidate_texts: list[str],
    ) -> list[float]:
        """Score candidate texts against query returning relevance scores."""
        ...


# ==============================================================================
# 4. Multimodal Extraction Contract
# ==============================================================================


class KeyframeData(BaseModel):
    """Keyframe visual descriptor supplied to multimodal candidate extraction."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    keyframe_id: str
    timestamp_ms: int = Field(ge=0)
    s3_key: str
    box_coords: tuple[float, float, float, float] | None = None


class CandidateClaimDraft(BaseModel):
    """Extracted candidate claim asserting craft knowledge prior to governance review."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    claim_text: str
    claim_type: str = "TECHNIQUE"
    status: str = "CANDIDATE"
    materials: list[str] = Field(default_factory=list)
    tools: list[str] = Field(default_factory=list)
    temporal_bounds: tuple[int, int] | None = None
    keyframe_ids: list[str] = Field(default_factory=list)
    verbatim_quote: str | None = None
    confidence: float = Field(default=0.9, ge=0.0, le=1.0)
    trace: ExecutionTraceMetadata | None = None


@runtime_checkable
class ExtractionProvider(Protocol):
    """Phase 9 Capability: Multimodal candidate claim extraction from transcripts/keyframes."""

    async def extract_candidate_claims(
        self,
        transcript: str,
        keyframes: list[KeyframeData],
    ) -> list[CandidateClaimDraft]:
        """Extract candidate claims and evidence anchor bindings from multimodal media."""
        ...


# ==============================================================================
# 5. Grounded Generation Contract
# ==============================================================================


class AbstentionCategory(StrEnum):
    """Formal Phase 6 abstention taxonomy categories."""

    NO_EVIDENCE = "NO_EVIDENCE"
    INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"
    CONFLICTING_EVIDENCE = "CONFLICTING_EVIDENCE"
    AMBIGUOUS_QUERY = "AMBIGUOUS_QUERY"
    UNSUPPORTED_PREMISE = "UNSUPPORTED_PREMISE"
    GENERATION_VALIDATION_FAILURE = "GENERATION_VALIDATION_FAILURE"


class CitationBinding(BaseModel):
    """Explicit mapping connecting generated answer proposition to evidence claim."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    citation_index: int
    claim_id: str
    evidence_ref: str | None = None


class RetrievedEvidenceBundle(BaseModel):
    """Pre-authorized, sanitized evidence bundle compiled by Phase 5 retrieval."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    bundle_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    query: str
    claims: list[dict[str, Any]] = Field(default_factory=list)
    evidence_anchors: list[dict[str, Any]] = Field(default_factory=list)
    relationships: list[dict[str, Any]] = Field(default_factory=list)
    usage_rights: list[dict[str, Any]] = Field(default_factory=list)
    craft_scope: str | None = None


class GenerationDraft(BaseModel):
    """Synthesized natural language answer strictly bounded by evidence."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    answer_text: str
    citations: list[CitationBinding] = Field(default_factory=list)
    propositions: list[str] = Field(default_factory=list)
    is_abstained: bool = False
    abstention_category: AbstentionCategory | str | None = None
    abstention_reason: str | None = None
    variation_summary: str | None = None
    trace: ExecutionTraceMetadata | None = None


@runtime_checkable
class GroundedGenerationProvider(Protocol):
    """Phase 9 Capability: Synthesis of natural language answer strictly from evidence."""

    async def generate_grounded_answer(
        self,
        prompt: str,
        evidence_bundle: RetrievedEvidenceBundle,
    ) -> GenerationDraft:
        """Synthesize answer bounded strictly by authorized evidence bundle."""
        ...


# ==============================================================================
# 6. Grounding Validator Contract
# ==============================================================================


class EntailmentStatus(StrEnum):
    """Proposition-level entailment classification status."""

    ENTAILED = "ENTAILED"
    CONTRADICTED = "CONTRADICTED"
    UNSUPPORTED = "UNSUPPORTED"


class ValidationVerdict(StrEnum):
    """Overall grounding validation gate verdict."""

    PASSED = "PASSED"
    REJECTED = "REJECTED"
    FLAGGED_FOR_HUMAN_REVIEW = "FLAGGED_FOR_HUMAN_REVIEW"


class PropositionEvaluation(BaseModel):
    """Discrete proposition evaluated against evidence bundle."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    text: str
    entailment_status: EntailmentStatus
    supporting_claim_ids: list[str] = Field(default_factory=list)
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)


class ValidationReport(BaseModel):
    """Comprehensive entailment and citation verification report."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    verdict: ValidationVerdict
    propositions: list[PropositionEvaluation] = Field(default_factory=list)
    unsupported_claim_rate: float = Field(ge=0.0, le=1.0)
    is_grounded: bool
    rejection_reason: str | None = None
    trace: ExecutionTraceMetadata | None = None


@runtime_checkable
class GroundingValidatorProvider(Protocol):
    """Phase 9 Capability: Modality-aware entailment and citation verification."""

    async def validate_entailment(
        self,
        candidate_propositions: list[str],
        evidence_bundle: RetrievedEvidenceBundle,
    ) -> ValidationReport:
        """Validate proposition-level entailment strictly against evidence bundle."""
        ...


# ==============================================================================
# 7. Translation Contract
# ==============================================================================


class TranslationResult(BaseModel):
    """Translated text with terminology preservation verification."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    translated_text: str
    preserved_terms_verified: bool = True
    missing_preserved_terms: list[str] = Field(default_factory=list)
    trace: ExecutionTraceMetadata | None = None


@runtime_checkable
class TranslationProvider(Protocol):
    """Phase 9 Capability: Non-destructive cross-lingual text translation."""

    async def translate(
        self,
        text: str,
        source_lang: str,
        target_lang: str,
    ) -> str:
        """Translate text between languages preserving registered vernacular terms."""
        ...


# ==============================================================================
# 8. Transliteration Contract
# ==============================================================================


class TransliterationScheme(StrEnum):
    """Supported transliteration and phonetic glossing schemes."""

    ISO_15919 = "ISO_15919"
    LEARNER_PHONETIC = "LEARNER_PHONETIC"
    CANONICAL_ENTITY = "CANONICAL_ENTITY"


class TransliterationResult(BaseModel):
    """Phonetic representation with target scheme and optional canonical term."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    transliterated_text: str
    scheme: str
    canonical_term: str | None = None
    trace: ExecutionTraceMetadata | None = None


@runtime_checkable
class TransliterationProvider(Protocol):
    """Phase 9 Capability: Language-neutral transliteration and phonetic glossing."""

    async def transliterate(
        self,
        text: str,
        source_script: str,
        target_scheme: str,
    ) -> str:
        """Generate transliterated phonetic representation of vernacular term."""
        ...
