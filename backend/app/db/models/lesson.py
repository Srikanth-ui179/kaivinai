"""Lesson, LessonManual, and LessonManualChunk persistence models."""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, foreign, mapped_column, relationship

from app.db.base import Base, TimestampMixin, generate_uuid7

if TYPE_CHECKING:
    from app.db.models.craft import ArtisanProfile, CraftTradition
    from app.db.models.media import MasterMediaAsset


class Lesson(Base, TimestampMixin):
    """Artisan craft lesson entity representing a visual and manual learning module."""

    __tablename__ = "lessons"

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
    title: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )
    slug: Mapped[str] = mapped_column(
        String(255),
        unique=True,
        nullable=False,
    )
    description: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )
    difficulty_level: Mapped[str] = mapped_column(
        String(50),
        default="BEGINNER",
        nullable=False,
    )
    status: Mapped[str] = mapped_column(
        String(50),
        default="DRAFT",
        nullable=False,
    )
    video_media_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("master_media_assets.id", ondelete="SET NULL"),
        nullable=True,
    )
    video_external_url: Mapped[str | None] = mapped_column(
        String(1024),
        nullable=True,
    )

    __table_args__ = (
        CheckConstraint(
            "status IN ('DRAFT', 'PUBLISHED', 'ARCHIVED')",
            name="chk_lessons_status",
        ),
        CheckConstraint(
            "difficulty_level IN ('BEGINNER', 'INTERMEDIATE', 'ADVANCED')",
            name="chk_lessons_difficulty",
        ),
        CheckConstraint(
            "status = 'DRAFT' OR video_media_id IS NOT NULL OR video_external_url IS NOT NULL",
            name="chk_lessons_video_source",
        ),
    )

    artisan: Mapped["ArtisanProfile"] = relationship()
    tradition: Mapped["CraftTradition"] = relationship()
    video_media: Mapped["MasterMediaAsset | None"] = relationship()
    manuals: Mapped[list["LessonManual"]] = relationship(
        back_populates="lesson",
        cascade="all, delete-orphan",
    )


class LessonManual(Base, TimestampMixin):
    """Versioned instructional manual attached to a craft lesson."""

    __tablename__ = "lesson_manuals"

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True,
        default=generate_uuid7,
    )
    lesson_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("lessons.id", ondelete="CASCADE"),
        nullable=False,
    )
    media_asset_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("master_media_assets.id", ondelete="RESTRICT"),
        nullable=False,
    )
    version_number: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )
    status: Mapped[str] = mapped_column(
        String(50),
        default="PROCESSING",
        nullable=False,
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False,
    )
    total_pages: Mapped[int] = mapped_column(
        Integer,
        default=0,
        nullable=False,
    )
    pages_with_text: Mapped[int] = mapped_column(
        Integer,
        default=0,
        nullable=False,
    )
    total_chunks: Mapped[int] = mapped_column(
        Integer,
        default=0,
        nullable=False,
    )
    total_characters: Mapped[int] = mapped_column(
        Integer,
        default=0,
        nullable=False,
    )
    is_scanned_only: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False,
    )
    processing_error: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    __table_args__ = (
        UniqueConstraint(
            "lesson_id",
            "version_number",
            name="uq_lesson_manual_version",
        ),
        UniqueConstraint(
            "id",
            "lesson_id",
            name="uq_lesson_manuals_id_lesson_id",
        ),
        Index(
            "uq_lesson_active_manual",
            "lesson_id",
            unique=True,
            postgresql_where=text("is_active = TRUE"),
            sqlite_where=text("is_active = 1"),
        ),
        CheckConstraint(
            "status IN ('PROCESSING', 'READY', 'PUBLISHED', 'SUPERSEDED', 'FAILED')",
            name="chk_manual_status",
        ),
        CheckConstraint(
            "is_active = FALSE OR status = 'PUBLISHED'",
            name="chk_manual_active_published",
        ),
        CheckConstraint("version_number >= 1", name="chk_manual_version_positive"),
        CheckConstraint("total_pages >= 0", name="chk_manual_pages_non_negative"),
        CheckConstraint("total_chunks >= 0", name="chk_manual_chunks_non_negative"),
    )

    lesson: Mapped["Lesson"] = relationship(back_populates="manuals")
    media_asset: Mapped["MasterMediaAsset"] = relationship()
    chunks: Mapped[list["LessonManualChunk"]] = relationship(
        back_populates="manual",
        cascade="all, delete-orphan",
    )


class LessonManualChunk(Base, TimestampMixin):
    """Page-aware manual text chunk and 1024-dimensional vector embedding for RAG."""

    __tablename__ = "lesson_manual_chunks"

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True,
        default=generate_uuid7,
    )
    lesson_id: Mapped[uuid.UUID] = mapped_column(
        nullable=False,
    )
    manual_id: Mapped[uuid.UUID] = mapped_column(
        nullable=False,
    )
    page_number: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )
    chunk_index: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )
    content: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )
    char_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )
    word_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )
    model_id: Mapped[uuid.UUID] = mapped_column(
        nullable=False,
    )
    expected_dimensions: Mapped[int] = mapped_column(
        Integer,
        default=1024,
        nullable=False,
    )
    embedding: Mapped[list[float]] = mapped_column(
        Vector(1024),
        nullable=False,
    )

    __table_args__ = (
        ForeignKeyConstraint(
            ["manual_id", "lesson_id"],
            ["lesson_manuals.id", "lesson_manuals.lesson_id"],
            name="fk_manual_chunk_manual_lesson_composite",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["model_id", "expected_dimensions"],
            ["embedding_models.id", "embedding_models.dimension"],
            name="fk_manual_chunk_embedding_model_composite",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "expected_dimensions = 1024",
            name="chk_manual_chunk_dimensions",
        ),
        CheckConstraint(
            "page_number >= 1",
            name="chk_manual_chunk_page_positive",
        ),
        CheckConstraint(
            "chunk_index >= 0",
            name="chk_manual_chunk_index_non_negative",
        ),
        UniqueConstraint(
            "manual_id",
            "chunk_index",
            name="uq_manual_chunk_sequence",
        ),
        Index(
            "ix_manual_chunks_lookup",
            "lesson_id",
            "manual_id",
            "page_number",
        ),
        Index(
            "ix_manual_chunks_embedding_hnsw",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
            postgresql_with={"m": 16, "ef_construction": 64},
        ),
    )

    lesson: Mapped["Lesson"] = relationship(
        primaryjoin="LessonManualChunk.lesson_id == foreign(Lesson.id)",
        viewonly=True,
    )
    manual: Mapped["LessonManual"] = relationship(back_populates="chunks", overlaps="lesson")


__all__ = [
    "Lesson",
    "LessonManual",
    "LessonManualChunk",
]
