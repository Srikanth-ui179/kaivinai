"""Pure Domain Entities and Value Objects for Kaivinai.

Strictly decoupled from SQLAlchemy ORM entities and database tables.
"""

from app.domain.base import (
    generate_uuid7,
    utc_now,
)
from app.domain.claims import (
    ClaimLineage,
    ClaimStatus,
    ClaimType,
    ClaimVersion,
    KnowledgeClaim,
)
from app.domain.consent import (
    AccessScope,
    ConsentDeed,
    UsageRights,
)
from app.domain.craft import (
    ArtisanProfile,
    CraftTradition,
    Material,
    MaterialUsage,
    Tool,
    ToolUsage,
)
from app.domain.embeddings import (
    ClaimEmbedding,
    EmbeddingDimensionMismatchError,
    EmbeddingDomainError,
    EmbeddingGenerationError,
    EmbeddingModel,
    EmbeddingSyncResult,
    IndexingEligibility,
    IndexingStatus,
    IneligibleClaimError,
    NonFiniteVectorError,
)
from app.domain.evidence import (
    ClaimEvidenceAnchor,
    Keyframe,
    MasterMediaAsset,
    MediaSegment,
    MediaType,
    TranscriptSpan,
)
from app.domain.evidence_bundle import (
    BundleAssemblyError,
    BundledClaim,
    BundledEvidenceAnchor,
    BundledRelationship,
    BundledUsageRights,
    BundleProvenance,
    CandidateBoundingConfig,
    CandidateBoundingError,
    EvidenceBundleDomainError,
    ProvenanceIntegrityError,
)
from app.domain.governance import (
    GovernanceAuditLog,
    ReviewAction,
    ReviewEvent,
    ReviewRole,
)
from app.domain.grounded_generation import (
    AbstentionPayload,
    AnswerCitation,
    AnswerProposition,
    CitationIntegrityError,
    FirewallAdjudicationError,
    GenerationConstraintError,
    GenerationProvenance,
    GroundedAnswer,
    GroundedAnswerStatus,
    GroundedGenerationConfig,
    GroundedGenerationDomainError,
    GroundingValidationReport,
    ModalityEntailmentError,
    ModalityEntailmentEvaluation,
    ModalityEntailmentStatus,
    ModalityType,
    PropositionEntailmentStatus,
)
from app.domain.identity import (
    SecurityContext,
    User,
    UserRole,
)
from app.domain.multilingual import VernacularTerm
from app.domain.relationships import (
    ClaimRelationship,
    RelationshipType,
)
from app.domain.retrieval import (
    FusionStrategy,
    InvalidRetrievalQueryError,
    RetrievalDomainError,
    RetrievalQuery,
    RetrievalResult,
    ScoredClaimCandidate,
)

__all__ = [
    # Base helpers
    "generate_uuid7",
    "utc_now",
    # Identity
    "User",
    "UserRole",
    "SecurityContext",
    # Claims
    "ClaimType",
    "ClaimStatus",
    "ClaimLineage",
    "KnowledgeClaim",
    "ClaimVersion",
    # Relationships
    "RelationshipType",
    "ClaimRelationship",
    # Evidence & Media
    "MediaType",
    "MasterMediaAsset",
    "MediaSegment",
    "TranscriptSpan",
    "Keyframe",
    "ClaimEvidenceAnchor",
    # Consent & Governance
    "AccessScope",
    "UsageRights",
    "ConsentDeed",
    "ReviewAction",
    "ReviewRole",
    "ReviewEvent",
    "GovernanceAuditLog",
    # Craft & Artisans
    "CraftTradition",
    "ArtisanProfile",
    "Tool",
    "ToolUsage",
    "Material",
    "MaterialUsage",
    # Multilingual
    "VernacularTerm",
    # Embeddings & Indexing
    "ClaimEmbedding",
    "EmbeddingDimensionMismatchError",
    "EmbeddingDomainError",
    "EmbeddingGenerationError",
    "EmbeddingModel",
    "EmbeddingSyncResult",
    "IndexingEligibility",
    "IndexingStatus",
    "IneligibleClaimError",
    "NonFiniteVectorError",
    # Retrieval
    "FusionStrategy",
    "InvalidRetrievalQueryError",
    "RetrievalDomainError",
    "RetrievalQuery",
    "RetrievalResult",
    "ScoredClaimCandidate",
    # Evidence Bundle & Candidate Bounding
    "BundleAssemblyError",
    "BundleProvenance",
    "BundledClaim",
    "BundledEvidenceAnchor",
    "BundledRelationship",
    "BundledUsageRights",
    "CandidateBoundingConfig",
    "CandidateBoundingError",
    "EvidenceBundleDomainError",
    "ProvenanceIntegrityError",
    # Grounded Generation Firewall & Modality Entailment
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
]
