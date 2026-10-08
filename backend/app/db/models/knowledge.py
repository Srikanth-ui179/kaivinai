"""Knowledge claim, lineage, versioning, and evidence anchor persistence models."""

import uuid

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Float,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, generate_uuid7


class ClaimLineage(Base, TimestampMixin):
    """Conceptual claim tracking identity preserved across historical revisions."""

    __tablename__ = "claim_lineages"

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True,
        default=generate_uuid7,
    )
    tradition_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("craft_traditions.id", ondelete="RESTRICT"),
        nullable=False,
    )
    created_by_artisan_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("artisan_profiles.id", ondelete="RESTRICT"),
        nullable=False,
    )
    topic_code: Mapped[str] = mapped_column(
        String(100),
        index=True,
        nullable=False,
    )

    claims: Mapped[list["KnowledgeClaim"]] = relationship(
        back_populates="lineage",
    )
    versions: Mapped[list["ClaimVersion"]] = relationship(
        back_populates="lineage",
    )


class KnowledgeClaim(Base, TimestampMixin):
    """Atomic factual statement of artisanal craft technique or knowledge."""

    __tablename__ = "knowledge_claims"

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True,
        default=generate_uuid7,
    )
    lineage_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("claim_lineages.id", ondelete="RESTRICT"),
        nullable=False,
    )
    artisan_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("artisan_profiles.id", ondelete="RESTRICT"),
        nullable=False,
    )
    tradition_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("craft_traditions.id", ondelete="RESTRICT"),
        nullable=False,
    )
    claim_type: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )
    status: Mapped[str] = mapped_column(
        String(50),
        default="CANDIDATE",
        nullable=False,
    )
    assertion_original: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )
    assertion_normalized_en: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )
    language_code: Mapped[str] = mapped_column(
        String(10),
        default="tam",
        nullable=False,
    )

    lineage: Mapped["ClaimLineage"] = relationship(
        back_populates="claims",
    )
    versions: Mapped[list["ClaimVersion"]] = relationship(
        back_populates="claim",
    )
    evidence_anchors: Mapped[list["ClaimEvidenceAnchor"]] = relationship(
        back_populates="claim",
    )


class ClaimVersion(Base, TimestampMixin):
    """Historical version snapshot of a knowledge claim."""

    __tablename__ = "claim_versions"

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True,
        default=generate_uuid7,
    )
    claim_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("knowledge_claims.id", ondelete="RESTRICT"),
        nullable=False,
    )
    lineage_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("claim_lineages.id", ondelete="RESTRICT"),
        nullable=False,
    )
    version_number: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )
    is_latest_version: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False,
    )
    is_current_approved_version: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False,
    )
    assertion_snapshot: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )
    change_summary: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    __table_args__ = (
        UniqueConstraint(
            "claim_id",
            "version_number",
            name="uq_claim_versions_claim_version",
        ),
        Index(
            "uq_claim_lineage_latest_version",
            "lineage_id",
            unique=True,
            postgresql_where=text("is_latest_version = TRUE"),
        ),
        Index(
            "uq_claim_lineage_current_approved",
            "lineage_id",
            unique=True,
            postgresql_where=text("is_current_approved_version = TRUE"),
        ),
    )

    claim: Mapped["KnowledgeClaim"] = relationship(
        back_populates="versions",
    )
    lineage: Mapped["ClaimLineage"] = relationship(
        back_populates="versions",
    )


class ClaimEvidenceAnchor(Base, TimestampMixin):
    """Composite foreign key binding locking evidence components to the same master media."""

    __tablename__ = "claim_evidence_anchors"

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True,
        default=generate_uuid7,
    )
    claim_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("knowledge_claims.id", ondelete="RESTRICT"),
        nullable=False,
    )
    master_media_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("master_media_assets.id", ondelete="RESTRICT"),
        nullable=False,
    )
    media_segment_id: Mapped[uuid.UUID | None] = mapped_column(
        nullable=True,
    )
    transcript_id: Mapped[uuid.UUID | None] = mapped_column(
        nullable=True,
    )
    keyframe_id: Mapped[uuid.UUID | None] = mapped_column(
        nullable=True,
    )
    confidence_score: Mapped[float | None] = mapped_column(
        Float,
        nullable=True,
    )

    __table_args__ = (
        ForeignKeyConstraint(
            ["media_segment_id", "master_media_id"],
            ["media_segments.id", "media_segments.master_media_id"],
            name="fk_anchor_media_segment_composite",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["transcript_id", "master_media_id"],
            ["transcripts.id", "transcripts.master_media_id"],
            name="fk_anchor_transcript_composite",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["keyframe_id", "master_media_id"],
            ["keyframes.id", "keyframes.master_media_id"],
            name="fk_anchor_keyframe_composite",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "media_segment_id IS NOT NULL OR transcript_id IS NOT NULL OR keyframe_id IS NOT NULL",
            name="chk_anchor_at_least_one_target",
        ),
    )

    claim: Mapped["KnowledgeClaim"] = relationship(
        back_populates="evidence_anchors",
    )


class ClaimRelationship(Base, TimestampMixin):
    """Relational edge preserving divergence, corroboration, or contradiction between claims."""

    __tablename__ = "claim_relationships"

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True,
        default=generate_uuid7,
    )
    source_claim_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("knowledge_claims.id", ondelete="RESTRICT"),
        nullable=False,
    )
    target_claim_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("knowledge_claims.id", ondelete="RESTRICT"),
        nullable=False,
    )
    relationship_type: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )
    description: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    __table_args__ = (
        CheckConstraint(
            "source_claim_id != target_claim_id",
            name="chk_no_self_relationship",
        ),
        UniqueConstraint(
            "source_claim_id",
            "target_claim_id",
            "relationship_type",
            name="uq_claim_relationship_edge",
        ),
    )
