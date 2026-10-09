"""Claim Repository for Knowledge Claims, Lineages, Versions, and Relationships.

Translates between SQLAlchemy ORM persistence models and pure domain entities.
"""

import uuid

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.knowledge import (
    ClaimLineage as ClaimLineageORM,
)
from app.db.models.knowledge import (
    ClaimRelationship as ClaimRelationshipORM,
)
from app.db.models.knowledge import (
    ClaimVersion as ClaimVersionORM,
)
from app.db.models.knowledge import (
    KnowledgeClaim as KnowledgeClaimORM,
)
from app.domain.base import generate_uuid7
from app.domain.claims import (
    ClaimLineage,
    ClaimStatus,
    ClaimType,
    ClaimVersion,
    KnowledgeClaim,
)
from app.domain.relationships import (
    ClaimRelationship,
    RelationshipType,
)


def _to_domain_lineage(orm: ClaimLineageORM) -> ClaimLineage:
    return ClaimLineage(
        id=orm.id,
        tradition_id=orm.tradition_id,
        created_by_artisan_id=orm.created_by_artisan_id,
        topic_code=orm.topic_code,
        created_at=orm.created_at,
        updated_at=orm.updated_at,
    )


def _to_domain_claim(orm: KnowledgeClaimORM) -> KnowledgeClaim:
    return KnowledgeClaim(
        id=orm.id,
        lineage_id=orm.lineage_id,
        artisan_id=orm.artisan_id,
        tradition_id=orm.tradition_id,
        claim_type=ClaimType(orm.claim_type),
        assertion_original=orm.assertion_original,
        assertion_normalized_en=orm.assertion_normalized_en,
        status=ClaimStatus(orm.status),
        created_at=orm.created_at,
        updated_at=orm.updated_at,
    )


def _to_domain_version(orm: ClaimVersionORM) -> ClaimVersion:
    return ClaimVersion(
        id=orm.id,
        claim_id=orm.claim_id,
        lineage_id=orm.lineage_id,
        version_number=orm.version_number,
        is_latest_version=orm.is_latest_version,
        is_current_approved_version=orm.is_current_approved_version,
        assertion_snapshot=orm.assertion_snapshot,
        change_summary=orm.change_summary,
        created_at=orm.created_at,
        updated_at=orm.updated_at,
    )


def _to_domain_relationship(orm: ClaimRelationshipORM) -> ClaimRelationship:
    return ClaimRelationship(
        id=orm.id,
        source_claim_id=orm.source_claim_id,
        target_claim_id=orm.target_claim_id,
        relationship_type=RelationshipType(orm.relationship_type),
        description=orm.description,
        created_at=orm.created_at,
        updated_at=orm.updated_at,
    )


class ClaimRepository:
    """Async repository for Claim Lineages, Claims, Versions, and Relationships."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create_lineage(
        self,
        tradition_id: uuid.UUID,
        created_by_artisan_id: uuid.UUID,
        topic_code: str,
        lineage_id: uuid.UUID | None = None,
    ) -> ClaimLineage:
        """Create a new conceptual claim lineage."""
        orm = ClaimLineageORM(
            id=lineage_id or generate_uuid7(),
            tradition_id=tradition_id,
            created_by_artisan_id=created_by_artisan_id,
            topic_code=topic_code,
        )
        self._session.add(orm)
        await self._session.flush()
        return _to_domain_lineage(orm)

    async def get_lineage(self, lineage_id: uuid.UUID) -> ClaimLineage | None:
        """Fetch a claim lineage by primary key."""
        stmt = select(ClaimLineageORM).where(ClaimLineageORM.id == lineage_id)
        result = await self._session.execute(stmt)
        orm = result.scalar_one_or_none()
        return _to_domain_lineage(orm) if orm else None

    async def create_claim(
        self,
        lineage_id: uuid.UUID,
        artisan_id: uuid.UUID,
        tradition_id: uuid.UUID,
        claim_type: ClaimType,
        assertion_original: str,
        assertion_normalized_en: str | None = None,
        language_code: str = "tam",
        status: ClaimStatus = ClaimStatus.CANDIDATE,
        claim_id: uuid.UUID | None = None,
    ) -> KnowledgeClaim:
        """Persist a new knowledge claim."""
        norm_en = assertion_normalized_en or assertion_original
        orm = KnowledgeClaimORM(
            id=claim_id or generate_uuid7(),
            lineage_id=lineage_id,
            artisan_id=artisan_id,
            tradition_id=tradition_id,
            claim_type=claim_type.value,
            assertion_original=assertion_original,
            assertion_normalized_en=norm_en,
            language_code=language_code,
            status=status.value,
        )
        self._session.add(orm)
        await self._session.flush()
        return _to_domain_claim(orm)

    async def get_claim(self, claim_id: uuid.UUID) -> KnowledgeClaim | None:
        """Retrieve a claim by primary key."""
        stmt = select(KnowledgeClaimORM).where(KnowledgeClaimORM.id == claim_id)
        result = await self._session.execute(stmt)
        orm = result.scalar_one_or_none()
        return _to_domain_claim(orm) if orm else None

    async def list_claims_by_tradition(self, tradition_id: uuid.UUID) -> list[KnowledgeClaim]:
        """List all claims for a given craft tradition."""
        stmt = (
            select(KnowledgeClaimORM)
            .where(KnowledgeClaimORM.tradition_id == tradition_id)
            .order_by(KnowledgeClaimORM.created_at.desc())
        )
        result = await self._session.execute(stmt)
        return [_to_domain_claim(row) for row in result.scalars().all()]

    async def create_version(
        self,
        claim_id: uuid.UUID,
        lineage_id: uuid.UUID,
        version_number: int,
        assertion_snapshot: str,
        is_latest_version: bool = False,
        is_current_approved_version: bool = False,
        change_summary: str | None = None,
        version_id: uuid.UUID | None = None,
    ) -> ClaimVersion:
        """Create a version snapshot for a claim."""
        orm = ClaimVersionORM(
            id=version_id or generate_uuid7(),
            claim_id=claim_id,
            lineage_id=lineage_id,
            version_number=version_number,
            is_latest_version=is_latest_version,
            is_current_approved_version=is_current_approved_version,
            assertion_snapshot=assertion_snapshot,
            change_summary=change_summary,
        )
        self._session.add(orm)
        await self._session.flush()
        return _to_domain_version(orm)

    async def get_current_approved_version(self, lineage_id: uuid.UUID) -> ClaimVersion | None:
        """Fetch the active canonical approved version for a claim lineage."""
        stmt = select(ClaimVersionORM).where(
            ClaimVersionORM.lineage_id == lineage_id,
            ClaimVersionORM.is_current_approved_version == True,  # noqa: E712
        )
        result = await self._session.execute(stmt)
        orm = result.scalar_one_or_none()
        return _to_domain_version(orm) if orm else None

    async def get_latest_version(self, lineage_id: uuid.UUID) -> ClaimVersion | None:
        """Fetch the latest draft version for a claim lineage."""
        stmt = select(ClaimVersionORM).where(
            ClaimVersionORM.lineage_id == lineage_id,
            ClaimVersionORM.is_latest_version == True,  # noqa: E712
        )
        result = await self._session.execute(stmt)
        orm = result.scalar_one_or_none()
        return _to_domain_version(orm) if orm else None

    async def create_relationship(
        self,
        source_claim_id: uuid.UUID,
        target_claim_id: uuid.UUID,
        relationship_type: RelationshipType,
        description: str | None = None,
        relationship_id: uuid.UUID | None = None,
    ) -> ClaimRelationship:
        """Create a multi-artisan relational edge between claims."""
        # Domain validation
        ClaimRelationship(
            id=relationship_id or generate_uuid7(),
            source_claim_id=source_claim_id,
            target_claim_id=target_claim_id,
            relationship_type=relationship_type,
            description=description,
        )
        orm = ClaimRelationshipORM(
            id=relationship_id or generate_uuid7(),
            source_claim_id=source_claim_id,
            target_claim_id=target_claim_id,
            relationship_type=relationship_type.value,
            description=description,
        )
        self._session.add(orm)
        await self._session.flush()
        return _to_domain_relationship(orm)

    async def list_relationships_for_claim(self, claim_id: uuid.UUID) -> list[ClaimRelationship]:
        """List all relationships where the given claim is either source or target."""
        stmt = select(ClaimRelationshipORM).where(
            (ClaimRelationshipORM.source_claim_id == claim_id)
            | (ClaimRelationshipORM.target_claim_id == claim_id)
        )
        result = await self._session.execute(stmt)
        return [_to_domain_relationship(row) for row in result.scalars().all()]

    async def delete_candidate_claims(self, claim_ids: list[uuid.UUID]) -> None:
        """Delete unapproved candidate claims and their versions (used during partial retry cleanup)."""
        if not claim_ids:
            return
        # Delete versions for candidate claims
        stmt_v = delete(ClaimVersionORM).where(ClaimVersionORM.claim_id.in_(claim_ids))
        await self._session.execute(stmt_v)
        # Delete claims strictly where status is CANDIDATE
        stmt_c = delete(KnowledgeClaimORM).where(
            KnowledgeClaimORM.id.in_(claim_ids),
            KnowledgeClaimORM.status == ClaimStatus.CANDIDATE.value,
        )
        await self._session.execute(stmt_c)
        await self._session.flush()
