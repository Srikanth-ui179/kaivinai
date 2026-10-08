"""Pure domain entities and invariants for Artisan Consent Deeds and Governance."""

import uuid
from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.domain.base import generate_uuid7, utc_now


class AccessScope(StrEnum):
    """Audience visibility tiers for craft assets and claims."""

    PUBLIC = "PUBLIC"
    RESEARCH_ONLY = "RESEARCH_ONLY"
    RESTRICTED_COMMUNITY = "RESTRICTED_COMMUNITY"


class UsageRights(StrEnum):
    """Artisan-specified licensing and intellectual rights tiers."""

    EDUCATIONAL_NON_COMMERCIAL = "EDUCATIONAL_NON_COMMERCIAL"
    ALL_RIGHTS_RESERVED = "ALL_RIGHTS_RESERVED"
    CUSTOM_TERMS = "CUSTOM_TERMS"


class ConsentDeed(BaseModel):
    """Artisan consent deed governing access scope, usage rights, and AI processing."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: uuid.UUID = Field(default_factory=generate_uuid7)
    artisan_id: uuid.UUID
    media_asset_id: uuid.UUID | None = None
    claim_id: uuid.UUID | None = None
    access_scope: AccessScope = AccessScope.PUBLIC
    usage_rights: UsageRights = UsageRights.EDUCATIONAL_NON_COMMERCIAL
    allows_ai_processing: bool = False
    allows_evaluation_use: bool = False
    terms_text: str | None = None
    is_revoked: bool = False
    revoked_at: datetime | None = None
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)

    @model_validator(mode="after")
    def validate_revocation_consistency(self) -> "ConsentDeed":
        if self.is_revoked and self.revoked_at is None:
            raise ValueError("Revoked consent deed must specify revoked_at timestamp.")
        if not self.is_revoked and self.revoked_at is not None:
            raise ValueError("Unrevoked consent deed must not have revoked_at timestamp set.")
        return self

    def revoke(self, at_time: datetime | None = None) -> "ConsentDeed":
        """Return an immutable copy of the consent deed marked revoked."""
        revocation_time = at_time or utc_now()
        return self.model_copy(
            update={
                "is_revoked": True,
                "revoked_at": revocation_time,
                "updated_at": revocation_time,
            }
        )

    def is_ai_processing_permitted(self) -> bool:
        """Enforce fail-closed invariant: revoked consent strictly prohibits AI processing."""
        return not self.is_revoked and self.allows_ai_processing
