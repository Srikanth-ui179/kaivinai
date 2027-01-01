"""Repository layer for Kaivinai.

Provides explicit async CRUD queries mapping SQLAlchemy ORM persistence models
to pure domain entities. Zero HTTP or controller logic.
"""

from app.repositories.audit_repo import AuditRepository
from app.repositories.claim_repo import ClaimRepository
from app.repositories.consent_repo import ConsentRepository
from app.repositories.craft_repo import CraftRepository
from app.repositories.embedding_repo import EmbeddingRepository
from app.repositories.evidence_repo import EvidenceRepository
from app.repositories.lesson_repo import LessonRepository
from app.repositories.user_repo import UserRepository

__all__ = [
    "AuditRepository",
    "ClaimRepository",
    "ConsentRepository",
    "CraftRepository",
    "EmbeddingRepository",
    "EvidenceRepository",
    "LessonRepository",
    "UserRepository",
]
