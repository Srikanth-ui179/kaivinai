"""Pure domain entities and invariants for Vector Embeddings, Registry, and Indexing Lifecycle.

Fulfills Stage 19:
- Dimension-constrained vector representation (1024 or 1536 per locked schema).
- Strict finite floating-point value validation (zero NaN/Inf).
- Lifecycle indexing state tracking: INDEXED, INELIGIBLE, PENDING, PURGED, ERROR.
- Pure domain decoupling: ZERO SQLAlchemy imports or persistence concerns.
"""

import math
import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.domain.base import generate_uuid7, utc_now


class EmbeddingDomainError(ValueError):
    """Base domain exception for embedding and vector invariants."""


class EmbeddingDimensionMismatchError(EmbeddingDomainError):
    """Raised when an embedding dimension does not match supported or model dimensions."""


class NonFiniteVectorError(EmbeddingDomainError):
    """Raised when an embedding vector contains NaN or Inf values."""


class IneligibleClaimError(EmbeddingDomainError):
    """Raised when attempting to index an ineligible knowledge claim."""


class EmbeddingGenerationError(EmbeddingDomainError):
    """Raised when embedding generation fails."""


class IndexingStatus(StrEnum):
    """Lifecycle state of a claim's vector index representation."""

    INDEXED = "INDEXED"
    INELIGIBLE = "INELIGIBLE"
    PENDING = "PENDING"
    PURGED = "PURGED"
    ERROR = "ERROR"
    SUCCESS = "INDEXED"  # Semantic alias for successful indexing


class IndexingEligibility(BaseModel):
    """Verdict on whether a knowledge claim meets canonical retrieval index criteria."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    is_eligible: bool
    reasons: list[str] = Field(default_factory=list)
    claim_id: uuid.UUID | None = None
    claim_version_id: uuid.UUID | None = None


class EmbeddingModel(BaseModel):
    """Domain representation of an approved embedding model and its dimensionality."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: uuid.UUID = Field(default_factory=generate_uuid7)
    model_name: str
    provider: str = "mock-internal"
    dimension: int = Field(gt=0)
    is_active: bool = True
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)

    @field_validator("model_name", "provider")
    @classmethod
    def validate_non_empty_strings(cls, v: str) -> str:
        stripped = v.strip()
        if not stripped:
            raise ValueError("Field must not be empty or whitespace.")
        return stripped

    @field_validator("dimension")
    @classmethod
    def validate_supported_dimensions(cls, v: int) -> int:
        if v not in (1024, 1536):
            raise EmbeddingDimensionMismatchError(
                f"Configured dimension must be 1024 or 1536; schema supports 1024 or 1536 (got {v})."
            )
        return v


class ClaimEmbedding(BaseModel):
    """Domain entity representing a derived dense vector embedding for a knowledge claim."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: uuid.UUID = Field(default_factory=generate_uuid7)
    claim_id: uuid.UUID
    claim_version_id: uuid.UUID | None = None
    model_id: uuid.UUID
    dimension: int = 1024
    model_dimension: int | None = None
    embedding: list[float]
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)

    @model_validator(mode="before")
    @classmethod
    def populate_dimension_alias(cls, data: Any) -> Any:
        if isinstance(data, dict):
            if "dimension" not in data and "model_dimension" in data:
                data["dimension"] = data["model_dimension"]
            elif "model_dimension" not in data and "dimension" in data:
                data["model_dimension"] = data["dimension"]
        return data

    @field_validator("dimension")
    @classmethod
    def validate_dimension_value(cls, v: int) -> int:
        if v not in (1024, 1536):
            raise EmbeddingDimensionMismatchError(
                f"Unsupported dimension {v}; must be 1024 or 1536."
            )
        return v

    @field_validator("embedding")
    @classmethod
    def validate_embedding_vector(cls, v: list[float]) -> list[float]:
        if not v:
            raise ValueError("Embedding vector cannot be empty.")
        for idx, val in enumerate(v):
            if math.isnan(val) or math.isinf(val):
                raise NonFiniteVectorError(
                    f"Embedding vector contains non-finite values at index {idx}: {val}"
                )
        return v

    @model_validator(mode="after")
    def validate_dimension_match(self) -> "ClaimEmbedding":
        if len(self.embedding) != self.dimension:
            raise EmbeddingDimensionMismatchError(
                f"Vector dimension {len(self.embedding)} does not match model dimension {self.dimension}."
            )
        return self


class EmbeddingSyncResult(BaseModel):
    """Result of an embedding synchronization operation."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    claim_id: uuid.UUID
    status: IndexingStatus
    indexed_version_id: uuid.UUID | None = None
    embedding_id: uuid.UUID | None = None
    model_id: uuid.UUID | None = None
    model_name: str | None = None
    dimension: int | None = None
    purged: bool = False
    reason: str | None = None
    details: list[str] = Field(default_factory=list)
