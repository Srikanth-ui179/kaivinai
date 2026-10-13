"""Pure domain entities and invariants for Hybrid Retrieval Engine.

Fulfills Stage 20:
- Pure domain decoupling: ZERO SQLAlchemy imports or persistence concerns.
- Immutable validated domain entities for retrieval requests, candidates, and results.
- Canonical fusion strategies: Reciprocal Rank Fusion (RRF), Linear convex combination,
  Dense-only, and Lexical-only.
- Deterministic candidate ordering and tie-breaking contracts.
"""

import uuid
from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.domain.base import utc_now


class RetrievalDomainError(ValueError):
    """Base domain exception for retrieval engine operations."""


class InvalidRetrievalQueryError(RetrievalDomainError):
    """Raised when a retrieval query fails domain validation."""


class FusionStrategy(StrEnum):
    """Canonical candidate fusion algorithms evaluated by Phase 5 / Phase 8."""

    RRF = "RRF"
    LINEAR = "LINEAR"
    DENSE_ONLY = "DENSE_ONLY"
    LEXICAL_ONLY = "LEXICAL_ONLY"


class RetrievalQuery(BaseModel):
    """Domain specification for an authoritative craft knowledge retrieval query."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    query_text: str
    query_language: str = "eng"
    tradition_id: uuid.UUID | None = None
    caller_scopes: list[str] = Field(default_factory=lambda: ["PUBLIC"])
    top_k: int = Field(default=10, ge=1, le=100)
    fusion_strategy: FusionStrategy = FusionStrategy.RRF
    rrf_k: int = Field(default=60, ge=1, le=1000)
    vector_weight: float = Field(default=1.0, ge=0.0)
    lexical_weight: float = Field(default=1.0, ge=0.0)
    min_score_threshold: float = Field(default=0.0, ge=0.0)
    apply_reranker: bool = False
    include_variations: bool = False

    @field_validator("query_text")
    @classmethod
    def validate_query_text(cls, v: str) -> str:
        stripped = v.strip()
        if not stripped:
            raise InvalidRetrievalQueryError("Query text must not be empty or whitespace.")
        if len(stripped) > 1000:
            raise InvalidRetrievalQueryError("Query text length must not exceed 1000 characters.")
        return stripped

    @field_validator("caller_scopes")
    @classmethod
    def validate_scopes(cls, v: list[str]) -> list[str]:
        if not v:
            return ["PUBLIC"]
        return [s.strip().upper() for s in v if s.strip()]


class ScoredClaimCandidate(BaseModel):
    """An approved, eligible knowledge claim with channel-specific and fused relevance scores."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    claim_id: uuid.UUID
    lineage_id: uuid.UUID
    artisan_id: uuid.UUID
    tradition_id: uuid.UUID
    assertion_original: str
    assertion_normalized_en: str | None = None
    language_code: str = "tam"
    lexical_rank: int | None = None
    vector_rank: int | None = None
    lexical_score: float = Field(default=0.0, ge=0.0)
    vector_score: float = Field(default=0.0, ge=-1.0, le=1.0)
    fused_score: float = Field(default=0.0, ge=0.0)
    reranker_score: float | None = None
    final_rank: int = Field(default=1, ge=1)
    match_channels: list[str] = Field(default_factory=list)


class RetrievalResult(BaseModel):
    """Structured, immutable output of the Hybrid Retrieval Engine candidate ranking."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    query_text: str
    candidates: list[ScoredClaimCandidate] = Field(default_factory=list)
    total_candidates: int = Field(ge=0)
    fusion_strategy: FusionStrategy
    trace_id: str
    created_at: datetime = Field(default_factory=utc_now)
