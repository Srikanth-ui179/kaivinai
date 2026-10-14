"""Pure domain entities and invariants for Grounded Generation Firewall and Modality Entailment.

Fulfills Stage 22:
- Pure domain decoupling: ZERO SQLAlchemy imports or persistence concerns.
- Immutable validated domain entities for grounded answers, propositions, citations,
  validation reports, and abstentions.
- Modality Entailment Statuses and validation models distinguishing direct demonstration,
  plausible inference, unevidenced modality claims, and contradiction.
- Bounded generation configuration and citation integrity constraints.
- Strict non-leakage invariant: zero raw S3 keys, storage paths, or credentials permitted.
"""

import uuid
from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.domain.base import utc_now

# ==============================================================================
# Domain Enums
# ==============================================================================


class AbstentionCategory(StrEnum):
    """Formal Phase 6 abstention taxonomy categories."""

    NO_EVIDENCE = "NO_EVIDENCE"
    INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"
    CONFLICTING_EVIDENCE = "CONFLICTING_EVIDENCE"
    AMBIGUOUS_QUERY = "AMBIGUOUS_QUERY"
    UNSUPPORTED_PREMISE = "UNSUPPORTED_PREMISE"
    GENERATION_VALIDATION_FAILURE = "GENERATION_VALIDATION_FAILURE"


class ValidationVerdict(StrEnum):
    """Overall grounding validation gate verdict."""

    PASSED = "PASSED"
    REJECTED = "REJECTED"
    FLAGGED_FOR_HUMAN_REVIEW = "FLAGGED_FOR_HUMAN_REVIEW"
    ABSTAINED = "ABSTAINED"


class GroundedGenerationDomainError(ValueError):
    """Base domain exception for grounded generation and firewall operations."""


class CitationIntegrityError(GroundedGenerationDomainError):
    """Raised when citations are invalid, fabricated, out-of-bundle, or malformed."""


class ModalityEntailmentError(GroundedGenerationDomainError):
    """Raised when a proposition exceeds or violates source modality constraints."""


class FirewallAdjudicationError(GroundedGenerationDomainError):
    """Raised when generation firewall adjudication encounters an unrecoverable violation."""


class GenerationConstraintError(GroundedGenerationDomainError):
    """Raised when generation configuration limits or bounds are violated."""


# ==============================================================================
# Domain Enums
# ==============================================================================


class GroundedAnswerStatus(StrEnum):
    """Terminal outcome status of grounded answer synthesis and firewall adjudication."""

    FULLY_GROUNDED = "FULLY_GROUNDED"
    PARTIALLY_GROUNDED = "PARTIALLY_GROUNDED"
    ABSTAINED = "ABSTAINED"
    REJECTED = "REJECTED"


class PropositionEntailmentStatus(StrEnum):
    """Entailment classification of a discrete answer proposition against evidence."""

    ENTAILED = "ENTAILED"
    INFERRED = "INFERRED"
    UNSUPPORTED = "UNSUPPORTED"
    CONTRADICTED = "CONTRADICTED"
    INDETERMINATE = "INDETERMINATE"


class ModalityEntailmentStatus(StrEnum):
    """Modality-specific evidentiary support status for a proposition."""

    DIRECTLY_DEMONSTRATED = "DIRECTLY_DEMONSTRATED"
    MODALITY_INFERRED = "MODALITY_INFERRED"
    UNSUPPORTED_BY_MODALITY = "UNSUPPORTED_BY_MODALITY"
    MODALITY_CONTRADICTED = "MODALITY_CONTRADICTED"
    INDETERMINATE = "INDETERMINATE"


class ModalityType(StrEnum):
    """Source evidence media modality types."""

    VIDEO = "VIDEO"
    AUDIO = "AUDIO"
    IMAGE = "IMAGE"
    DOCUMENT = "DOCUMENT"


# ==============================================================================
# Domain Entities
# ==============================================================================


class AnswerCitation(BaseModel):
    """Opaque citation binding connecting an answer proposition to an approved claim and anchor."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    citation_index: int = Field(ge=1)
    claim_id: str
    evidence_ref: str
    artisan_id: str
    tradition_id: str | None = None
    media_type: str = ModalityType.VIDEO.value
    temporal_bounds: dict[str, int] | None = None
    spatial_bounds: dict[str, float] | None = None
    transcript_excerpt: str | None = None

    @field_validator("evidence_ref")
    @classmethod
    def validate_evidence_ref(cls, v: str) -> str:
        clean = v.strip()
        if not clean:
            raise CitationIntegrityError("evidence_ref must not be empty.")
        if clean.startswith("s3://") or "/" in clean or "\\" in clean:
            raise CitationIntegrityError(
                "evidence_ref must be an opaque delivery token; storage paths are strictly forbidden."
            )
        if not (clean.startswith("ev_") or clean.startswith("ev-")):
            raise CitationIntegrityError(
                "evidence_ref must use an authorized opaque prefix ('ev_' or 'ev-')."
            )
        return clean


class AnswerProposition(BaseModel):
    """Atomic substantive proposition extracted from a candidate answer."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    proposition_id: str
    text: str
    citation_indices: list[int] = Field(default_factory=list)
    entailment_status: PropositionEntailmentStatus
    modality_status: ModalityEntailmentStatus = ModalityEntailmentStatus.DIRECTLY_DEMONSTRATED
    supporting_claim_ids: list[str] = Field(default_factory=list)
    supporting_evidence_refs: list[str] = Field(default_factory=list)
    source_modalities: list[str] = Field(default_factory=list)
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)
    rationale: str | None = None

    @field_validator("text")
    @classmethod
    def validate_text(cls, v: str) -> str:
        clean = v.strip()
        if not clean:
            raise GroundedGenerationDomainError("Proposition text must not be empty.")
        return clean


class ModalityEntailmentEvaluation(BaseModel):
    """Detailed result of checking proposition alignment against cited evidence modalities."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    proposition_id: str
    status: ModalityEntailmentStatus
    evaluated_modalities: list[str] = Field(default_factory=list)
    reasons: list[str] = Field(default_factory=list)
    is_valid: bool = True


class GroundingValidationReport(BaseModel):
    """Comprehensive entailment, citation, and modality verification report."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    verdict: ValidationVerdict
    is_grounded: bool
    faithfulness_ratio: float = Field(ge=0.0, le=1.0)
    unsupported_claim_rate: float = Field(ge=0.0, le=1.0)
    citation_precision: float = Field(ge=0.0, le=1.0)
    total_propositions: int = Field(ge=0)
    entailed_propositions: int = Field(ge=0)
    unsupported_propositions: int = Field(ge=0)
    contradicted_propositions: int = Field(ge=0)
    indeterminate_propositions: int = Field(ge=0)
    modality_violations_count: int = Field(ge=0)
    propositions: list[AnswerProposition] = Field(default_factory=list)
    modality_evaluations: list[ModalityEntailmentEvaluation] = Field(default_factory=list)
    rejection_reason: str | None = None
    diagnostics: list[str] = Field(default_factory=list)


class AbstentionPayload(BaseModel):
    """Informative, respectful domain abstention explaining archival and evidentiary limits."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    is_abstained: bool = True
    category: AbstentionCategory
    reason: str
    abstention_message: str
    explanation_vernacular: str | None = None
    candidate_claims_evaluated: int = Field(default=0, ge=0)


class GenerationProvenance(BaseModel):
    """Lineage and audit metadata for the grounded generation and validation lifecycle."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    bundle_id: str
    retrieval_trace_id: str | None = None
    generator_model: str | None = None
    validator_model: str | None = None
    generation_attempts: int = Field(default=1, ge=1)
    execution_duration_ms: int = Field(default=0, ge=0)
    generated_at: datetime = Field(default_factory=utc_now)


class GroundedAnswer(BaseModel):
    """Validated, evidence-bound answer produced by the Phase 6 generation firewall."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    answer_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    query: str
    target_language: str = "tam"
    answer_text: str
    status: GroundedAnswerStatus
    propositions: list[AnswerProposition] = Field(default_factory=list)
    citations: list[AnswerCitation] = Field(default_factory=list)
    variation_summary: str | None = None
    validation_report: GroundingValidationReport
    abstention: AbstentionPayload | None = None
    provenance: GenerationProvenance
    created_at: datetime = Field(default_factory=utc_now)


class GroundedGenerationConfig(BaseModel):
    """Runtime limits and policy knobs for generation and validation firewall."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    max_regeneration_attempts: int = Field(default=2, ge=1, le=5)
    strict_citation_resolution: bool = True
    enforce_modality_entailment: bool = True
    allow_partial_grounding: bool = True
    minimum_faithfulness_ratio: float = Field(default=1.0, ge=0.0, le=1.0)
    max_unsupported_rate: float = Field(default=0.0, ge=0.0, le=1.0)


__all__ = [
    "AbstentionCategory",
    "AbstentionPayload",
    "AnswerCitation",
    "AnswerProposition",
    "CitationIntegrityError",
    "FirewallAdjudicationError",
    "GenerationConstraintError",
    "GenerationProvenance",
    "GroundedAnswer",
    "GroundedAnswerStatus",
    "GroundedGenerationConfig",
    "GroundedGenerationDomainError",
    "GroundingValidationReport",
    "ModalityEntailmentError",
    "ModalityEntailmentEvaluation",
    "ModalityEntailmentStatus",
    "ModalityType",
    "PropositionEntailmentStatus",
    "ValidationVerdict",
]
