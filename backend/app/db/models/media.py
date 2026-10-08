"""Media vault and decomposition persistence models."""

import uuid

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, generate_uuid7


class MasterMediaAsset(Base, TimestampMixin):
    """Immutable master recording registered in the media vault."""

    __tablename__ = "master_media_assets"

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True,
        default=generate_uuid7,
    )
    artisan_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("artisan_profiles.id", ondelete="RESTRICT"),
        nullable=False,
    )
    tradition_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("craft_traditions.id", ondelete="RESTRICT"),
        nullable=False,
    )
    sha256_checksum: Mapped[str] = mapped_column(
        String(64),
        index=True,
        nullable=False,
    )
    s3_key: Mapped[str] = mapped_column(
        String(1024),
        unique=True,
        nullable=False,
    )
    filename: Mapped[str] = mapped_column(
        String(512),
        nullable=False,
    )
    mime_type: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )
    file_size_bytes: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
    )
    media_type: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )
    duration_ms: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )
    width: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )
    height: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    __table_args__ = (
        UniqueConstraint(
            "sha256_checksum",
            "artisan_id",
            name="uq_media_sha256_artisan",
        ),
    )

    segments: Mapped[list["MediaSegment"]] = relationship(
        back_populates="master_media",
    )
    transcripts: Mapped[list["Transcript"]] = relationship(
        back_populates="master_media",
    )
    keyframes: Mapped[list["Keyframe"]] = relationship(
        back_populates="master_media",
    )


class MediaSegment(Base, TimestampMixin):
    """Temporal clip extracted from a master media recording."""

    __tablename__ = "media_segments"

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True,
        default=generate_uuid7,
    )
    master_media_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("master_media_assets.id", ondelete="RESTRICT"),
        nullable=False,
    )
    start_ms: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )
    end_ms: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )
    segment_label: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
    )

    __table_args__ = (
        CheckConstraint("start_ms >= 0", name="chk_segment_start_ms_non_negative"),
        CheckConstraint("end_ms >= start_ms", name="chk_segment_end_ge_start"),
        UniqueConstraint("id", "master_media_id", name="uq_media_segments_id_master_media"),
    )

    master_media: Mapped["MasterMediaAsset"] = relationship(
        back_populates="segments",
    )


class Transcript(Base, TimestampMixin):
    """Native vernacular and English translation transcript span."""

    __tablename__ = "transcripts"

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True,
        default=generate_uuid7,
    )
    master_media_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("master_media_assets.id", ondelete="RESTRICT"),
        nullable=False,
    )
    media_segment_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("media_segments.id", ondelete="RESTRICT"),
        nullable=True,
    )
    start_ms: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )
    end_ms: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )
    text_vernacular: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )
    text_english: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )
    language_code: Mapped[str] = mapped_column(
        String(10),
        default="tam",
        nullable=False,
    )
    is_verified: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False,
    )

    __table_args__ = (
        UniqueConstraint("id", "master_media_id", name="uq_transcripts_id_master_media"),
    )

    master_media: Mapped["MasterMediaAsset"] = relationship(
        back_populates="transcripts",
    )


class Keyframe(Base, TimestampMixin):
    """Representative visual frame or static image bounding region."""

    __tablename__ = "keyframes"

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True,
        default=generate_uuid7,
    )
    master_media_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("master_media_assets.id", ondelete="RESTRICT"),
        nullable=False,
    )
    media_segment_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("media_segments.id", ondelete="RESTRICT"),
        nullable=True,
    )
    timestamp_ms: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )
    s3_key: Mapped[str] = mapped_column(
        String(1024),
        nullable=False,
    )
    box_x: Mapped[float | None] = mapped_column(
        Float,
        nullable=True,
    )
    box_y: Mapped[float | None] = mapped_column(
        Float,
        nullable=True,
    )
    box_w: Mapped[float | None] = mapped_column(
        Float,
        nullable=True,
    )
    box_h: Mapped[float | None] = mapped_column(
        Float,
        nullable=True,
    )

    __table_args__ = (
        UniqueConstraint("id", "master_media_id", name="uq_keyframes_id_master_media"),
    )

    master_media: Mapped["MasterMediaAsset"] = relationship(
        back_populates="keyframes",
    )
