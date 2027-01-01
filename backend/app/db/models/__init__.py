"""SQLAlchemy ORM models representing persistence schema only.

Phase 14 Stage 06: Authoritative realization of locked Phase 3 data architecture.
"""

from app.db.models.craft import (
    ArtisanProfile,
    CraftTradition,
    Material,
    MaterialUsage,
    Tool,
    ToolUsage,
)
from app.db.models.embedding import (
    ClaimEmbedding1024,
    ClaimEmbedding1536,
    EmbeddingModel,
)
from app.db.models.governance import (
    ConsentDeed,
    GovernanceAuditLog,
    ReviewEvent,
)
from app.db.models.identity import User
from app.db.models.knowledge import (
    ClaimEvidenceAnchor,
    ClaimLineage,
    ClaimRelationship,
    ClaimVersion,
    KnowledgeClaim,
)
from app.db.models.lesson import (
    Lesson,
    LessonManual,
    LessonManualChunk,
)
from app.db.models.media import (
    Keyframe,
    MasterMediaAsset,
    MediaSegment,
    Transcript,
)

__all__ = [
    # Identity
    "User",
    # Craft
    "CraftTradition",
    "ArtisanProfile",
    "Tool",
    "ToolUsage",
    "Material",
    "MaterialUsage",
    # Media
    "MasterMediaAsset",
    "MediaSegment",
    "Transcript",
    "Keyframe",
    # Knowledge
    "ClaimLineage",
    "KnowledgeClaim",
    "ClaimVersion",
    "ClaimEvidenceAnchor",
    "ClaimRelationship",
    # Embedding
    "EmbeddingModel",
    "ClaimEmbedding1024",
    "ClaimEmbedding1536",
    # Governance
    "ConsentDeed",
    "ReviewEvent",
    "GovernanceAuditLog",
    # Lessons & Manuals
    "Lesson",
    "LessonManual",
    "LessonManualChunk",
]
