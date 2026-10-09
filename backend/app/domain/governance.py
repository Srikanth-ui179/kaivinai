"""Pure domain entities and invariants for Review Events and Governance Audit Logging."""

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.domain.base import generate_uuid7, utc_now


class ReviewAction(StrEnum):
    """Actions performed during epistemic or curator review."""

    APPROVE = "APPROVE"
    REJECT = "REJECT"
    REQUEST_CHANGES = "REQUEST_CHANGES"
    COMMENT = "COMMENT"
    CORRECT = "CORRECT"
    FLAG_FOR_ATTENTION = "FLAG_FOR_ATTENTION"
    VERIFY = "VERIFY"


class ReviewRole(StrEnum):
    """Reviewer authority classification."""

    ARTISAN = "ARTISAN"
    CURATOR = "CURATOR"
    ADMIN = "ADMIN"


class ReviewEvent(BaseModel):
    """Immutable record of an artisan or curator review decision on a candidate claim."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: uuid.UUID = Field(default_factory=generate_uuid7)
    claim_id: uuid.UUID
    reviewer_id: uuid.UUID
    reviewer_role: str
    action: str
    previous_status: str
    new_status: str
    commentary: str | None = None
    created_at: datetime = Field(default_factory=utc_now)

    @field_validator("reviewer_role", "action", "previous_status", "new_status")
    @classmethod
    def validate_non_empty(cls, v: str) -> str:
        stripped = v.strip()
        if not stripped:
            raise ValueError("Field must not be empty.")
        return stripped


class GovernanceAuditLog(BaseModel):
    """Append-only forensic audit entry capturing security, consent, and lifecycle events."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: uuid.UUID = Field(default_factory=generate_uuid7)
    actor_id: uuid.UUID | None = None
    action_type: str
    resource_type: str
    resource_id: uuid.UUID
    payload: dict[str, Any] | None = None
    ip_address: str | None = None
    correlation_id: str | None = None
    created_at: datetime = Field(default_factory=utc_now)

    @field_validator("action_type", "resource_type")
    @classmethod
    def validate_non_empty(cls, v: str) -> str:
        stripped = v.strip()
        if not stripped:
            raise ValueError("Field must not be empty.")
        return stripped
