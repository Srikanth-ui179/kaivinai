"""Pure domain entities and invariants for RetrievedEvidenceBundle Assembly and Candidate Bounding.

Fulfills Stage 21:
- Pure domain decoupling: ZERO SQLAlchemy imports or persistence concerns.
- Immutable validated domain entities for bundled claims, evidence anchors, relationships, and usage rights.
- Candidate Bounding Firewall configuration and validation.
- Sanitized opaque evidence references (ZERO S3 storage keys or credentials leaked).
"""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.domain.base import utc_now
from app.domain.claims import ClaimType
from app.domain.consent import AccessScope, UsageRights
from app.domain.evidence import MediaType
from app.domain.relationships import RelationshipType


class EvidenceBundleDomainError(ValueError):
    """Base domain exception for evidence bundle operations."""


class CandidateBoundingError(EvidenceBundleDomainError):
    """Raised when candidate bounding rules or limits are violated."""


class ProvenanceIntegrityError(EvidenceBundleDomainError):
    """Raised when evidence provenance links are invalid, contradictory, or malformed."""


class BundleAssemblyError(EvidenceBundleDomainError):
    """Raised when evidence bundle assembly fails or cannot satisfy invariants."""


class BundledClaim(BaseModel):
    """An approved, validated knowledge claim admitted into the evidence bundle."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    claim_id: str
    lineage_id: str
    version_number: int = Field(ge=1)
    claim_type: str = ClaimType.TECHNIQUE.value
    assertion_original: str
    assertion_normalized_en: str | None = None
    language_code: str = "tam"
    artisan_id: str
    tradition_id: str
    retrieval_rank: int = Field(ge=1)
    retrieval_score: float = Field(ge=0.0)

    @field_validator("assertion_original")
    @classmethod
    def validate_assertion(cls, v: str) -> str:
        clean = v.strip()
        if not clean:
            raise ProvenanceIntegrityError("Claim assertion must not be empty.")
        return clean


class BundledEvidenceAnchor(BaseModel):
    """Sanitized evidence anchor with opaque evidence_ref and hydrated media bounds."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    anchor_id: str
    claim_id: str
    evidence_ref: str
    master_media_id: str
    media_type: str = MediaType.VIDEO.value
    media_segment_id: str | None = None
    temporal_bounds: dict[str, int] | None = None
    spatial_bounds: dict[str, float] | None = None
    transcript_id: str | None = None
    transcript_excerpt: str | None = None
    confidence_score: float | None = Field(default=None, ge=0.0, le=1.0)

    @field_validator("evidence_ref")
    @classmethod
    def validate_evidence_ref(cls, v: str) -> str:
        clean = v.strip()
        if not clean:
            raise ProvenanceIntegrityError("evidence_ref must not be empty.")
        # Firewall invariant: direct storage paths or s3 keys must never leak
        if clean.startswith("s3://") or "/" in clean or "\\" in clean:
            raise ProvenanceIntegrityError(
                "evidence_ref must be an opaque identifier; storage paths are strictly forbidden."
            )
        if not (clean.startswith("ev_") or clean.startswith("ev-")):
            raise ProvenanceIntegrityError(
                "evidence_ref must use an authorized opaque prefix ('ev_' or 'ev-')."
            )
        return clean


class BundledRelationship(BaseModel):
    """Traversed multi-artisan relational edge between bundled claims."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    relationship_id: str
    source_claim_id: str
    target_claim_id: str
    relationship_type: str = RelationshipType.VARIES_FROM.value
    description: str | None = None


class BundledUsageRights(BaseModel):
    """Explicitly verified consent deed confirming permissions for educational AI synthesis."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    claim_id: str
    artisan_id: str
    media_asset_id: str | None = None
    access_scope: str = AccessScope.PUBLIC.value
    usage_rights: str = UsageRights.EDUCATIONAL_NON_COMMERCIAL.value
    allows_ai_processing: bool = True
    allows_evaluation_use: bool = False


class BundleProvenance(BaseModel):
    """Audit and lineage metadata anchoring bundle construction."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    retrieval_trace_id: str
    assembled_at: datetime = Field(default_factory=utc_now)
    total_candidates_evaluated: int = Field(ge=0)
    admitted_candidates_count: int = Field(ge=0)
    total_anchors_count: int = Field(ge=0)
    bounded_max_candidates: int = Field(ge=1, le=20)


class CandidateBoundingConfig(BaseModel):
    """Typed limits and firewall constraints for candidate and evidence bounding."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    max_candidates: int = Field(default=5, ge=1, le=20)
    max_anchors_per_claim: int = Field(default=5, ge=1, le=20)
    max_total_anchors: int = Field(default=25, ge=1, le=100)
    max_relationships: int = Field(default=20, ge=0, le=50)
    include_variations: bool = True
    require_physical_media: bool = True
