"""Pure domain entities and invariants for multi-artisan Claim Relationships."""

import uuid
from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.domain.base import generate_uuid7, utc_now


class RelationshipType(StrEnum):
    """Semantic relational edge types between knowledge claims."""

    CORROBORATES = "CORROBORATES"
    VARIES_FROM = "VARIES_FROM"
    CONTRADICTS = "CONTRADICTS"


class ClaimRelationship(BaseModel):
    """Relational edge preserving divergence, corroboration, or contradiction between claims."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: uuid.UUID = Field(default_factory=generate_uuid7)
    source_claim_id: uuid.UUID
    target_claim_id: uuid.UUID
    relationship_type: RelationshipType
    description: str | None = None
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)

    @model_validator(mode="after")
    def validate_no_self_edge(self) -> "ClaimRelationship":
        """Enforce domain invariant: direct self-referential edges are prohibited."""
        if self.source_claim_id == self.target_claim_id:
            raise ValueError(
                f"Self-referential claim relationship prohibited: "
                f"source_claim_id ({self.source_claim_id}) matches target_claim_id."
            )
        return self
