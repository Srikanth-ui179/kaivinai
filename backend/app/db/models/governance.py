"""Governance, consent deed, review, and audit log persistence models."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import Boolean, DateTime, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, generate_uuid7, utc_now


class ConsentDeed(Base, TimestampMixin):
    """Artisan consent deed governing access scope, usage rights, and AI processing."""

    __tablename__ = "consent_deeds"

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True,
        default=generate_uuid7,
    )
    artisan_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("artisan_profiles.id", ondelete="RESTRICT"),
        nullable=False,
    )
    media_asset_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("master_media_assets.id", ondelete="RESTRICT"),
        nullable=True,
    )
    claim_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("knowledge_claims.id", ondelete="RESTRICT"),
        nullable=True,
    )
    access_scope: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )
    usage_rights: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )
    allows_ai_processing: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False,
    )
    allows_evaluation_use: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False,
    )
    terms_text: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )
    is_revoked: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False,
    )
    revoked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )


class ReviewEvent(Base):
    """Immutable record of an artisan or curator review decision on a candidate claim."""

    __tablename__ = "review_events"

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True,
        default=generate_uuid7,
    )
    claim_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("knowledge_claims.id", ondelete="RESTRICT"),
        nullable=False,
    )
    reviewer_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    reviewer_role: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )
    action: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )
    commentary: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )
    previous_status: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )
    new_status: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )


class GovernanceAuditLog(Base):
    """Append-only forensic audit stream capturing security, consent, and lifecycle events."""

    __tablename__ = "governance_audit_log"

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True,
        default=generate_uuid7,
    )
    actor_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
    )
    action_type: Mapped[str] = mapped_column(
        String(100),
        index=True,
        nullable=False,
    )
    resource_type: Mapped[str] = mapped_column(
        String(100),
        index=True,
        nullable=False,
    )
    resource_id: Mapped[uuid.UUID] = mapped_column(
        index=True,
        nullable=False,
    )
    payload: Mapped[dict[str, Any] | None] = mapped_column(
        JSONB,
        nullable=True,
    )
    ip_address: Mapped[str | None] = mapped_column(
        String(45),
        nullable=True,
    )
    correlation_id: Mapped[str | None] = mapped_column(
        String(100),
        index=True,
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )
