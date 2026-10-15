"""Claim Repository for Knowledge Claims, Lineages, Versions, and Relationships.

Translates between SQLAlchemy ORM persistence models and pure domain entities.
"""

import uuid

from sqlalchemy import delete, func, or_, select, update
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

    async def update_claim_status(
        self, claim_id: uuid.UUID, new_status: ClaimStatus
    ) -> KnowledgeClaim | None:
        """Update lifecycle review state of a knowledge claim, respecting domain transitions."""
        current = await self.get_claim(claim_id)
        if current is None:
            return None
        if not current.can_transition_to(new_status):
            from app.core.errors import ConflictError

            raise ConflictError(
                message=f"Cannot transition claim from {current.status.value} to {new_status.value}",
                code="INVALID_STATE_TRANSITION",
                details={
                    "claim_id": str(claim_id),
                    "current_status": current.status.value,
                    "target_status": new_status.value,
                },
            )
        stmt = (
            update(KnowledgeClaimORM)
            .where(KnowledgeClaimORM.id == claim_id)
            .values(status=new_status.value)
            .returning(KnowledgeClaimORM)
        )
        result = await self._session.execute(stmt)
        orm = result.scalar_one_or_none()
        if orm is not None:
            await self._session.flush()
            return _to_domain_claim(orm)
        return None

    async def update_claim_assertion(
        self,
        claim_id: uuid.UUID,
        assertion_original: str,
        assertion_normalized_en: str | None = None,
    ) -> KnowledgeClaim | None:
        """Update original and normalized assertion text on a knowledge claim."""
        values: dict[str, str] = {"assertion_original": assertion_original}
        if assertion_normalized_en is not None:
            values["assertion_normalized_en"] = assertion_normalized_en
        stmt = (
            update(KnowledgeClaimORM)
            .where(KnowledgeClaimORM.id == claim_id)
            .values(**values)
            .returning(KnowledgeClaimORM)
        )
        result = await self._session.execute(stmt)
        orm = result.scalar_one_or_none()
        if orm is not None:
            await self._session.flush()
            return _to_domain_claim(orm)
        return None

    async def promote_version_to_approved(
        self, lineage_id: uuid.UUID, version_number: int
    ) -> ClaimVersion | None:
        """Promote a specific version of a lineage to current approved, demoting any existing approved version."""
        # 1. Demote existing approved version on lineage to satisfy partial unique index
        await self._session.execute(
            update(ClaimVersionORM)
            .where(
                ClaimVersionORM.lineage_id == lineage_id,
                ClaimVersionORM.is_current_approved_version == True,  # noqa: E712
            )
            .values(is_current_approved_version=False)
        )
        # 2. Promote target version
        stmt = (
            update(ClaimVersionORM)
            .where(
                ClaimVersionORM.lineage_id == lineage_id,
                ClaimVersionORM.version_number == version_number,
            )
            .values(is_current_approved_version=True)
            .returning(ClaimVersionORM)
        )
        result = await self._session.execute(stmt)
        orm = result.scalar_one_or_none()
        if orm is not None:
            await self._session.flush()
            return _to_domain_version(orm)
        return None

    async def demote_approved_version(self, lineage_id: uuid.UUID) -> None:
        """Demote any currently approved version on this lineage if claim is rejected."""
        await self._session.execute(
            update(ClaimVersionORM)
            .where(
                ClaimVersionORM.lineage_id == lineage_id,
                ClaimVersionORM.is_current_approved_version == True,  # noqa: E712
            )
            .values(is_current_approved_version=False)
        )
        await self._session.flush()

    async def create_corrected_version(
        self,
        claim_id: uuid.UUID,
        lineage_id: uuid.UUID,
        assertion_snapshot: str,
        change_summary: str | None = None,
        is_approved: bool = True,
        version_id: uuid.UUID | None = None,
    ) -> ClaimVersion:
        """Create a new incremented version for a claim, updating latest and approved flags."""
        max_v_stmt = (
            select(ClaimVersionORM.version_number)
            .where(ClaimVersionORM.claim_id == claim_id)
            .order_by(ClaimVersionORM.version_number.desc())
            .limit(1)
        )
        res = await self._session.execute(max_v_stmt)
        highest_v = res.scalar_one_or_none() or 0
        next_v = highest_v + 1

        # Clear previous is_latest_version on this lineage
        await self._session.execute(
            update(ClaimVersionORM)
            .where(
                ClaimVersionORM.lineage_id == lineage_id,
                ClaimVersionORM.is_latest_version == True,  # noqa: E712
            )
            .values(is_latest_version=False)
        )

        # If approved, clear previous is_current_approved_version on this lineage
        if is_approved:
            await self._session.execute(
                update(ClaimVersionORM)
                .where(
                    ClaimVersionORM.lineage_id == lineage_id,
                    ClaimVersionORM.is_current_approved_version == True,  # noqa: E712
                )
                .values(is_current_approved_version=False)
            )

        orm = ClaimVersionORM(
            id=version_id or generate_uuid7(),
            claim_id=claim_id,
            lineage_id=lineage_id,
            version_number=next_v,
            is_latest_version=True,
            is_current_approved_version=is_approved,
            assertion_snapshot=assertion_snapshot,
            change_summary=change_summary,
        )
        self._session.add(orm)
        await self._session.flush()
        return _to_domain_version(orm)

    async def list_candidate_claims(
        self,
        artisan_id: uuid.UUID | None = None,
        tradition_id: uuid.UUID | None = None,
        status: ClaimStatus | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[KnowledgeClaim]:
        """List knowledge claims filtered by status, artisan, and tradition with pagination."""
        stmt = select(KnowledgeClaimORM)
        if status is not None:
            stmt = stmt.where(KnowledgeClaimORM.status == status.value)
        else:
            stmt = stmt.where(
                KnowledgeClaimORM.status.in_(
                    [
                        ClaimStatus.CANDIDATE.value,
                        ClaimStatus.CURATOR_VERIFIED.value,
                    ]
                )
            )
        if artisan_id is not None:
            stmt = stmt.where(KnowledgeClaimORM.artisan_id == artisan_id)
        if tradition_id is not None:
            stmt = stmt.where(KnowledgeClaimORM.tradition_id == tradition_id)
        stmt = stmt.order_by(KnowledgeClaimORM.created_at.desc()).limit(limit).offset(offset)
        result = await self._session.execute(stmt)
        return [_to_domain_claim(row) for row in result.scalars().all()]

    async def list_versions_for_claim(self, claim_id: uuid.UUID) -> list[ClaimVersion]:
        """List all historical versions of a claim in ascending order of version number."""
        stmt = (
            select(ClaimVersionORM)
            .where(ClaimVersionORM.claim_id == claim_id)
            .order_by(ClaimVersionORM.version_number.asc())
        )
        result = await self._session.execute(stmt)
        return [_to_domain_version(row) for row in result.scalars().all()]

    async def get_claims_by_ids(
        self, claim_ids: list[uuid.UUID]
    ) -> dict[uuid.UUID, KnowledgeClaim]:
        """Fetch multiple knowledge claims by their primary keys in a single batch query."""
        if not claim_ids:
            return {}
        stmt = select(KnowledgeClaimORM).where(KnowledgeClaimORM.id.in_(claim_ids))
        result = await self._session.execute(stmt)
        return {row.id: _to_domain_claim(row) for row in result.scalars().all()}

    async def search_lexical_claims(
        self,
        query_text: str,
        tradition_id: uuid.UUID | None = None,
        limit: int = 50,
    ) -> list[tuple[KnowledgeClaim, float]]:
        """Search canonical claims using PostgreSQL full-text search with fallback matching.

        Queries KnowledgeClaimORM on both assertion_normalized_en ('english') and
        assertion_original ('simple') using ts_rank_cd, filtered by status ARTISAN_APPROVED.
        Returns list of (KnowledgeClaim, score) sorted by score descending.
        """
        cleaned_query = query_text.strip()
        if not cleaned_query:
            return []

        # PostgreSQL tsvector and plainto_tsquery expressions
        tsquery_en = func.plainto_tsquery("english", cleaned_query)
        tsvector_en = func.to_tsvector(
            "english", func.coalesce(KnowledgeClaimORM.assertion_normalized_en, "")
        )
        rank_en = func.ts_rank_cd(tsvector_en, tsquery_en)

        tsquery_simple = func.plainto_tsquery("simple", cleaned_query)
        tsvector_simple = func.to_tsvector(
            "simple", func.coalesce(KnowledgeClaimORM.assertion_original, "")
        )
        rank_simple = func.ts_rank_cd(tsvector_simple, tsquery_simple)

        # Full-text search match condition with ILIKE substring fallback
        match_condition = or_(
            tsvector_en.op("@@")(tsquery_en),
            tsvector_simple.op("@@")(tsquery_simple),
            func.coalesce(KnowledgeClaimORM.assertion_normalized_en, "").ilike(
                f"%{cleaned_query}%"
            ),
            func.coalesce(KnowledgeClaimORM.assertion_original, "").ilike(f"%{cleaned_query}%"),
        )

        # Combined ranking score with coalesce to prevent null propagation
        rank_score = (func.coalesce(rank_en, 0.0) + func.coalesce(rank_simple, 0.0)).label(
            "lexical_score"
        )

        stmt = select(KnowledgeClaimORM, rank_score).where(
            KnowledgeClaimORM.status == ClaimStatus.ARTISAN_APPROVED.value,
            match_condition,
        )
        if tradition_id is not None:
            stmt = stmt.where(KnowledgeClaimORM.tradition_id == tradition_id)

        stmt = stmt.order_by(rank_score.desc(), KnowledgeClaimORM.id.asc()).limit(limit)

        result = await self._session.execute(stmt)
        matches: list[tuple[KnowledgeClaim, float]] = []
        for row in result.all():
            orm = row[0]
            raw_score = float(row[1]) if row[1] is not None else 0.0
            score = max(raw_score, 0.05)
            matches.append((_to_domain_claim(orm), score))
        return matches

    async def list_approved_claims(
        self,
        tradition_id: uuid.UUID | None = None,
        craft_category: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[KnowledgeClaim], int]:
        """List canonical claims whose status is ARTISAN_APPROVED and version is current approved."""
        base_query = (
            select(KnowledgeClaimORM)
            .join(ClaimVersionORM, ClaimVersionORM.claim_id == KnowledgeClaimORM.id)
            .where(
                KnowledgeClaimORM.status == ClaimStatus.ARTISAN_APPROVED.value,
                ClaimVersionORM.is_current_approved_version == True,  # noqa: E712
            )
        )
        count_query = (
            select(func.count(KnowledgeClaimORM.id))
            .join(ClaimVersionORM, ClaimVersionORM.claim_id == KnowledgeClaimORM.id)
            .where(
                KnowledgeClaimORM.status == ClaimStatus.ARTISAN_APPROVED.value,
                ClaimVersionORM.is_current_approved_version == True,  # noqa: E712
            )
        )
        if tradition_id is not None:
            base_query = base_query.where(KnowledgeClaimORM.tradition_id == tradition_id)
            count_query = count_query.where(KnowledgeClaimORM.tradition_id == tradition_id)

        count_res = await self._session.execute(count_query)
        total = count_res.scalar_one_or_none() or 0

        stmt = (
            base_query.order_by(KnowledgeClaimORM.created_at.desc(), KnowledgeClaimORM.id.asc())
            .limit(limit)
            .offset(offset)
        )
        result = await self._session.execute(stmt)
        claims = [_to_domain_claim(row) for row in result.scalars().all()]
        return claims, total
