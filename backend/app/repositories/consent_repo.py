"""Consent Repository for Artisan Consent Deeds and Governance.

Translates between SQLAlchemy ORM persistence models and pure domain entities.
"""

import uuid
from datetime import UTC, datetime

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.governance import ConsentDeed as ConsentDeedORM
from app.domain.base import generate_uuid7
from app.domain.consent import (
    AccessScope,
    ConsentDeed,
    UsageRights,
)


def _to_domain_deed(orm: ConsentDeedORM) -> ConsentDeed:
    return ConsentDeed(
        id=orm.id,
        artisan_id=orm.artisan_id,
        media_asset_id=orm.media_asset_id,
        claim_id=orm.claim_id,
        access_scope=AccessScope(orm.access_scope),
        usage_rights=UsageRights(orm.usage_rights),
        allows_ai_processing=orm.allows_ai_processing,
        allows_evaluation_use=orm.allows_evaluation_use,
        terms_text=orm.terms_text,
        is_revoked=orm.is_revoked,
        revoked_at=orm.revoked_at,
        created_at=orm.created_at,
        updated_at=orm.updated_at,
    )


class ConsentRepository:
    """Async repository for Artisan Consent Deeds."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create_deed(
        self,
        artisan_id: uuid.UUID,
        access_scope: AccessScope = AccessScope.PUBLIC,
        usage_rights: UsageRights = UsageRights.EDUCATIONAL_NON_COMMERCIAL,
        media_asset_id: uuid.UUID | None = None,
        claim_id: uuid.UUID | None = None,
        allows_ai_processing: bool = False,
        allows_evaluation_use: bool = False,
        terms_text: str | None = None,
        deed_id: uuid.UUID | None = None,
    ) -> ConsentDeed:
        """Create a new artisan consent deed."""
        domain_entity = ConsentDeed(
            id=deed_id or generate_uuid7(),
            artisan_id=artisan_id,
            media_asset_id=media_asset_id,
            claim_id=claim_id,
            access_scope=access_scope,
            usage_rights=usage_rights,
            allows_ai_processing=allows_ai_processing,
            allows_evaluation_use=allows_evaluation_use,
            terms_text=terms_text,
        )
        orm = ConsentDeedORM(
            id=domain_entity.id,
            artisan_id=artisan_id,
            media_asset_id=media_asset_id,
            claim_id=claim_id,
            access_scope=access_scope.value,
            usage_rights=usage_rights.value,
            allows_ai_processing=allows_ai_processing,
            allows_evaluation_use=allows_evaluation_use,
            terms_text=terms_text,
            is_revoked=False,
            revoked_at=None,
        )
        self._session.add(orm)
        await self._session.flush()
        return _to_domain_deed(orm)

    async def get_deed(self, deed_id: uuid.UUID) -> ConsentDeed | None:
        """Retrieve a consent deed by primary key."""
        stmt = select(ConsentDeedORM).where(ConsentDeedORM.id == deed_id)
        result = await self._session.execute(stmt)
        orm = result.scalar_one_or_none()
        return _to_domain_deed(orm) if orm else None

    async def list_active_deeds_for_artisan(self, artisan_id: uuid.UUID) -> list[ConsentDeed]:
        """List all unrevoked consent deeds granted by an artisan."""
        stmt = (
            select(ConsentDeedORM)
            .where(
                ConsentDeedORM.artisan_id == artisan_id,
                ConsentDeedORM.is_revoked == False,  # noqa: E712
            )
            .order_by(ConsentDeedORM.created_at.desc())
        )
        result = await self._session.execute(stmt)
        return [_to_domain_deed(row) for row in result.scalars().all()]

    async def list_all_deeds_for_artisan(self, artisan_id: uuid.UUID) -> list[ConsentDeed]:
        """List all consent deeds granted by an artisan, including revoked deeds."""
        stmt = (
            select(ConsentDeedORM)
            .where(ConsentDeedORM.artisan_id == artisan_id)
            .order_by(ConsentDeedORM.created_at.desc())
        )
        result = await self._session.execute(stmt)
        return [_to_domain_deed(row) for row in result.scalars().all()]

    async def list_deeds_for_media(self, media_asset_id: uuid.UUID) -> list[ConsentDeed]:
        """List all consent deeds bound to a master media asset."""
        stmt = (
            select(ConsentDeedORM)
            .where(ConsentDeedORM.media_asset_id == media_asset_id)
            .order_by(ConsentDeedORM.created_at.desc())
        )
        result = await self._session.execute(stmt)
        return [_to_domain_deed(row) for row in result.scalars().all()]

    async def list_deeds_for_claim(self, claim_id: uuid.UUID) -> list[ConsentDeed]:
        """List all consent deeds governing a knowledge claim."""
        stmt = (
            select(ConsentDeedORM)
            .where(ConsentDeedORM.claim_id == claim_id)
            .order_by(ConsentDeedORM.created_at.desc())
        )
        result = await self._session.execute(stmt)
        return [_to_domain_deed(row) for row in result.scalars().all()]

    async def revoke_deed(
        self, deed_id: uuid.UUID, revoked_at: datetime | None = None
    ) -> ConsentDeed | None:
        """Revoke a consent deed, strictly updating revocation timestamp and status."""
        timestamp = revoked_at or datetime.now(UTC)
        stmt = (
            update(ConsentDeedORM)
            .where(ConsentDeedORM.id == deed_id)
            .values(is_revoked=True, revoked_at=timestamp)
            .returning(ConsentDeedORM)
        )
        result = await self._session.execute(stmt)
        orm = result.scalar_one_or_none()
        if orm is not None:
            await self._session.flush()
            return _to_domain_deed(orm)
        return None
