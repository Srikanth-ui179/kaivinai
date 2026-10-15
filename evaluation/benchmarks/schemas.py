"""Benchmark dataset schemas for golden evaluation samples and proposition annotations."""

import uuid
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class GoldEvidenceReference(BaseModel):
    """Ground-truth reference to a supporting media derivative and localized interval."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    evidence_id: uuid.UUID
    master_media_id: uuid.UUID
    modality: Literal["video", "audio", "keyframe", "transcript"]
    media_segment_id: uuid.UUID | None = None
    keyframe_id: uuid.UUID | None = None
    transcript_id: uuid.UUID | None = None
    start_time_seconds: float | None = Field(default=None, ge=0.0)
    end_time_seconds: float | None = Field(default=None, ge=0.0)
    confidence: float = Field(default=1.0, gt=0.0, le=1.0)

    @model_validator(mode="after")
    def validate_temporal_interval(self) -> "GoldEvidenceReference":
        if (
            self.start_time_seconds is not None
            and self.end_time_seconds is not None
            and self.end_time_seconds < self.start_time_seconds
        ):
            raise ValueError(
                f"end_time_seconds ({self.end_time_seconds}) must be greater than or equal to "
                f"start_time_seconds ({self.start_time_seconds})"
            )
        return self


class GoldProposition(BaseModel):
    """Discrete, atomic proposition within a benchmark craft answer."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    proposition_id: str
    text: str
    expected_label: Literal["ENTAILED", "CONTRADICTED", "UNSUPPORTED"] = "ENTAILED"
    supporting_anchor_ids: list[uuid.UUID] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_proposition_invariants(self) -> "GoldProposition":
        if not self.text.strip():
            raise ValueError("Proposition text must not be empty or whitespace.")
        if self.expected_label == "ENTAILED" and not self.supporting_anchor_ids:
            raise ValueError(
                f"Proposition '{self.proposition_id}' with expected_label='ENTAILED' "
                "must reference at least one supporting evidence anchor."
            )
        if self.expected_label == "UNSUPPORTED" and self.supporting_anchor_ids:
            raise ValueError(
                f"Proposition '{self.proposition_id}' with expected_label='UNSUPPORTED' "
                "must not specify supporting evidence anchors."
            )
        return self


class BenchmarkSample(BaseModel):
    """Single benchmark evaluation record with golden annotations and grouping metadata."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    query_id: uuid.UUID
    query_text: str
    language: Literal["ta", "en", "mixed"] = "ta"
    craft_tradition_id: uuid.UUID
    artisan_id: uuid.UUID = Field(
        description="Artisan identifier used for anti-leakage split grouping"
    )
    session_id: uuid.UUID = Field(
        description="Recording session identifier used for anti-leakage split grouping"
    )
    positive_claim_ids: list[uuid.UUID] = Field(
        default_factory=list,
        description="Ground-truth artisan-approved claim IDs relevant to the query",
    )
    negative_claim_ids: list[uuid.UUID] = Field(
        default_factory=list,
        description="Ground-truth rejected candidate claim IDs acting as hard distractors",
    )
    evidence_references: list[GoldEvidenceReference] = Field(
        default_factory=list,
        description="Ground-truth supporting evidence anchors",
    )
    propositions: list[GoldProposition] = Field(
        default_factory=list,
        description="Atomic factual propositions for generation entailment testing",
    )
    expected_abstention: bool = Field(
        default=False,
        description="True if query is unanswerable from evidence and must trigger abstention",
    )
    abstention_category: str | None = Field(
        default=None,
        description="Formal abstention reason: OUT_OF_DOMAIN, UNOBSERVED_TECHNIQUE, INSUFFICIENT_EVIDENCE, etc.",
    )
    variation_claim_ids: list[uuid.UUID] = Field(
        default_factory=list,
        description="Multi-artisan variation claims that must be preserved rather than collapsed",
    )
    required_modalities: list[str] = Field(
        default_factory=list,
        description="Expected evidence modalities for procedural corroboration, e.g. video, audio",
    )
    registered_craft_terms: list[str] = Field(
        default_factory=list,
        description="Authoritative vernacular craft terms expected to be preserved",
    )
    target_language: str | None = Field(
        default=None,
        description="Expected translation target language code if cross-lingual",
    )
    query_type: str = Field(
        default="ANSWERABLE",
        description="Query classification: ANSWERABLE, UNANSWERABLE, AMBIGUOUS, CONTRADICTORY, PARTIAL, ADVERSARIAL",
    )
    governance_scope: str | None = Field(
        default=None,
        description="Access authorization scope required to evaluate positive claims",
    )
    metadata: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_sample_integrity(self) -> "BenchmarkSample":
        if not self.query_text.strip():
            raise ValueError("Query text must not be empty or whitespace.")

        # Disjoint positive and negative claims
        overlap = set(self.positive_claim_ids) & set(self.negative_claim_ids)
        if overlap:
            raise ValueError(
                f"Claim IDs cannot be both positive and negative distractors: {[str(c) for c in overlap]}"
            )

        # Abstention consistency
        if self.expected_abstention:
            if self.positive_claim_ids:
                raise ValueError(
                    "Sample with expected_abstention=True must not specify positive_claim_ids."
                )
            if not self.abstention_category or not self.abstention_category.strip():
                raise ValueError(
                    "Sample with expected_abstention=True must specify a valid abstention_category."
                )
        else:
            if self.abstention_category is not None:
                raise ValueError(
                    "Sample with expected_abstention=False must not specify an abstention_category."
                )

        # Referential integrity of proposition supporting anchors against sample evidence references
        valid_anchor_ids = {ref.evidence_id for ref in self.evidence_references}
        for prop in self.propositions:
            missing_anchors = set(prop.supporting_anchor_ids) - valid_anchor_ids
            if missing_anchors:
                raise ValueError(
                    f"Proposition '{prop.proposition_id}' references unknown evidence anchors: "
                    f"{[str(a) for a in missing_anchors]}"
                )

        return self


class BenchmarkDataset(BaseModel):
    """In-memory benchmark dataset bundle with versioned metadata."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    dataset_id: str
    version: str
    name: str
    description: str
    samples: list[BenchmarkSample]

    @property
    def total_samples(self) -> int:
        return len(self.samples)

    @property
    def artisan_ids(self) -> set[uuid.UUID]:
        return {s.artisan_id for s in self.samples}

    @property
    def session_ids(self) -> set[uuid.UUID]:
        return {s.session_id for s in self.samples}
