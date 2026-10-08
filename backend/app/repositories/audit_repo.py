"""Governance Audit and Review Repository for Audit Logs and Epistemic Review Events.

Translates between SQLAlchemy ORM persistence models and pure domain entities.
"""

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.governance import (
    GovernanceAuditLog as GovernanceAuditLogORM,
)
from app.db.models.governance import (
    ReviewEvent as ReviewEventORM,
)
from app.domain.base import generate_uuid7
from app.domain.governance import (
    GovernanceAuditLog,
    ReviewEvent,
)


def _to_domain_audit_log(orm: GovernanceAuditLogORM) -> GovernanceAuditLog:
    return GovernanceAuditLog(
        id=orm.id,
        actor_id=orm.actor_id,
        action_type=orm.action_type,
        resource_type=orm.resource_type,
        resource_id=orm.resource_id,
        payload=orm.payload,
        ip_address=orm.ip_address,
        correlation_id=orm.correlation_id,
        created_at=orm.created_at,
    )


def _to_domain_review_event(orm: ReviewEventORM) -> ReviewEvent:
    return ReviewEvent(
        id=orm.id,
        claim_id=orm.claim_id,
        reviewer_id=orm.reviewer_id,
        reviewer_role=orm.reviewer_role,
        action=orm.action,
        commentary=orm.commentary,
        previous_status=orm.previous_status,
        new_status=orm.new_status,
        created_at=orm.created_at,
    )


class AuditRepository:
    """Async repository for append-only forensic audit logs and epistemic review decisions."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def record_audit_event(
        self,
        action_type: str,
        resource_type: str,
        resource_id: uuid.UUID,
        actor_id: uuid.UUID | None = None,
        payload: dict[str, Any] | None = None,
        ip_address: str | None = None,
        correlation_id: str | None = None,
        log_id: uuid.UUID | None = None,
    ) -> GovernanceAuditLog:
        """Append a forensic audit record to the immutable governance audit log."""
        domain_entity = GovernanceAuditLog(
            id=log_id or generate_uuid7(),
            actor_id=actor_id,
            action_type=action_type,
            resource_type=resource_type,
            resource_id=resource_id,
            payload=payload,
            ip_address=ip_address,
            correlation_id=correlation_id,
        )
        orm = GovernanceAuditLogORM(
            id=domain_entity.id,
            actor_id=actor_id,
            action_type=action_type,
            resource_type=resource_type,
            resource_id=resource_id,
            payload=payload,
            ip_address=ip_address,
            correlation_id=correlation_id,
        )
        self._session.add(orm)
        await self._session.flush()
        return _to_domain_audit_log(orm)

    async def get_audit_log(self, log_id: uuid.UUID) -> GovernanceAuditLog | None:
        """Fetch audit log record by primary key."""
        stmt = select(GovernanceAuditLogORM).where(GovernanceAuditLogORM.id == log_id)
        result = await self._session.execute(stmt)
        orm = result.scalar_one_or_none()
        return _to_domain_audit_log(orm) if orm else None

    async def list_audit_logs_for_resource(
        self, resource_type: str, resource_id: uuid.UUID
    ) -> list[GovernanceAuditLog]:
        """List audit stream entries for a given resource."""
        stmt = (
            select(GovernanceAuditLogORM)
            .where(
                GovernanceAuditLogORM.resource_type == resource_type,
                GovernanceAuditLogORM.resource_id == resource_id,
            )
            .order_by(GovernanceAuditLogORM.created_at.desc())
        )
        result = await self._session.execute(stmt)
        return [_to_domain_audit_log(row) for row in result.scalars().all()]

    async def record_review_event(
        self,
        claim_id: uuid.UUID,
        reviewer_id: uuid.UUID,
        reviewer_role: str,
        action: str,
        previous_status: str,
        new_status: str,
        commentary: str | None = None,
        event_id: uuid.UUID | None = None,
    ) -> ReviewEvent:
        """Persist an immutable review decision on a candidate claim."""
        domain_entity = ReviewEvent(
            id=event_id or generate_uuid7(),
            claim_id=claim_id,
            reviewer_id=reviewer_id,
            reviewer_role=reviewer_role,
            action=action,
            commentary=commentary,
            previous_status=previous_status,
            new_status=new_status,
        )
        orm = ReviewEventORM(
            id=domain_entity.id,
            claim_id=claim_id,
            reviewer_id=reviewer_id,
            reviewer_role=reviewer_role,
            action=action,
            commentary=commentary,
            previous_status=previous_status,
            new_status=new_status,
        )
        self._session.add(orm)
        await self._session.flush()
        return _to_domain_review_event(orm)

    async def list_review_events_for_claim(self, claim_id: uuid.UUID) -> list[ReviewEvent]:
        """List historical review events recorded for a candidate claim."""
        stmt = (
            select(ReviewEventORM)
            .where(ReviewEventORM.claim_id == claim_id)
            .order_by(ReviewEventORM.created_at.asc())
        )
        result = await self._session.execute(stmt)
        return [_to_domain_review_event(row) for row in result.scalars().all()]
