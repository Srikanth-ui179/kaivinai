"""Pure domain entities and invariants for Knowledge Claims, Lineage, and Versions."""

import uuid
from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.domain.base import generate_uuid7, utc_now


class ClaimType(StrEnum):
    """Categorical classification of documented craft knowledge claims."""

    TECHNIQUE = "TECHNIQUE"
    MATERIAL_PREP = "MATERIAL_PREP"
    TACIT_CUE = "TACIT_CUE"
    TIMING = "TIMING"
    WARNING = "WARNING"
    SPIRITUAL_CONTEXT = "SPIRITUAL_CONTEXT"


class ClaimStatus(StrEnum):
    """Lifecycle review states for knowledge claims."""

    CANDIDATE = "CANDIDATE"
    CURATOR_VERIFIED = "CURATOR_VERIFIED"
    ARTISAN_APPROVED = "ARTISAN_APPROVED"
    REJECTED = "REJECTED"


class ClaimLineage(BaseModel):
    """Conceptual identity anchoring a craft assertion across versions and edits."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: uuid.UUID = Field(default_factory=generate_uuid7)
    tradition_id: uuid.UUID
    created_by_artisan_id: uuid.UUID
    topic_code: str
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)

    @field_validator("topic_code")
    @classmethod
    def validate_topic_code(cls, v: str) -> str:
        stripped = v.strip()
        if not stripped:
            raise ValueError("topic_code must not be empty.")
        return stripped


class KnowledgeClaim(BaseModel):
    """Atomic unit of documented tacit craft knowledge."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: uuid.UUID = Field(default_factory=generate_uuid7)
    lineage_id: uuid.UUID
    artisan_id: uuid.UUID
    tradition_id: uuid.UUID
    claim_type: ClaimType
    assertion_original: str
    assertion_normalized_en: str | None = None
    status: ClaimStatus = ClaimStatus.CANDIDATE
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)

    @field_validator("assertion_original")
    @classmethod
    def validate_assertion(cls, v: str) -> str:
        stripped = v.strip()
        if not stripped:
            raise ValueError("assertion_original must not be empty.")
        return stripped

    def can_transition_to(self, new_status: ClaimStatus) -> bool:
        """Enforce domain rules on claim lifecycle progression."""
        if self.status == new_status:
            return True
        valid_transitions: dict[ClaimStatus, set[ClaimStatus]] = {
            ClaimStatus.CANDIDATE: {
                ClaimStatus.CURATOR_VERIFIED,
                ClaimStatus.ARTISAN_APPROVED,
                ClaimStatus.REJECTED,
            },
            ClaimStatus.CURATOR_VERIFIED: {
                ClaimStatus.ARTISAN_APPROVED,
                ClaimStatus.REJECTED,
            },
            ClaimStatus.ARTISAN_APPROVED: {
                ClaimStatus.REJECTED,
            },
            ClaimStatus.REJECTED: {
                ClaimStatus.CANDIDATE,
            },
        }
        return new_status in valid_transitions.get(self.status, set())


class ClaimVersion(BaseModel):
    """Immutable version snapshot of a claim's assertions."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: uuid.UUID = Field(default_factory=generate_uuid7)
    claim_id: uuid.UUID
    lineage_id: uuid.UUID
    version_number: int = Field(ge=1)
    is_latest_version: bool = False
    is_current_approved_version: bool = False
    assertion_snapshot: str
    change_summary: str | None = None
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)

    @field_validator("assertion_snapshot")
    @classmethod
    def validate_snapshot(cls, v: str) -> str:
        stripped = v.strip()
        if not stripped:
            raise ValueError("assertion_snapshot must not be empty.")
        return stripped

    @model_validator(mode="after")
    def validate_approved_status_requires_content(self) -> "ClaimVersion":
        if self.is_current_approved_version and not self.assertion_snapshot.strip():
            raise ValueError("Approved version must contain non-empty assertion snapshot.")
        return self
