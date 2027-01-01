"""Pure domain entities and business invariants for Lessons, LessonManuals, and Chunks.

Fulfills Kaivinai Visual Craft-Learning Platform Architecture:
- Lessons authored by master artisans with dual video support (vault video or external link).
- Versioned instructional PDF manuals with processing lifecycle tracking.
- Page-aware manual chunks tied strictly to manual and lesson scopes.
- Zero-bypass domain validation for publishing readiness, version integrity, and 1-based page citations.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.domain.base import generate_uuid7, utc_now


class LessonStatus(StrEnum):
    """Publishing lifecycle status of a craft lesson."""

    DRAFT = "DRAFT"
    PUBLISHED = "PUBLISHED"
    ARCHIVED = "ARCHIVED"


class LessonDifficulty(StrEnum):
    """Skill tier required for lesson comprehension."""

    BEGINNER = "BEGINNER"
    INTERMEDIATE = "INTERMEDIATE"
    ADVANCED = "ADVANCED"


class ManualStatus(StrEnum):
    """Processing and availability lifecycle of an instructional manual."""

    PROCESSING = "PROCESSING"
    READY = "READY"
    PUBLISHED = "PUBLISHED"
    SUPERSEDED = "SUPERSEDED"
    FAILED = "FAILED"


class Lesson(BaseModel):
    """Artisan craft lesson entity representing a visual and manual learning module."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: uuid.UUID = Field(default_factory=generate_uuid7)
    artisan_id: uuid.UUID
    tradition_id: uuid.UUID
    title: str
    slug: str
    description: str | None = None
    difficulty_level: LessonDifficulty = LessonDifficulty.BEGINNER
    status: LessonStatus = LessonStatus.DRAFT
    video_media_id: uuid.UUID | None = None
    video_external_url: str | None = None
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)

    @field_validator("title", "slug")
    @classmethod
    def validate_non_empty_strings(cls, v: str) -> str:
        stripped = v.strip()
        if not stripped:
            raise ValueError("Field must not be empty.")
        return stripped

    @model_validator(mode="after")
    def validate_video_source_for_published_lesson(self) -> Lesson:
        """Published lessons must provide a verifiable video source (vault media or external link)."""
        if self.status == LessonStatus.PUBLISHED:
            if self.video_media_id is None and not (
                self.video_external_url and self.video_external_url.strip()
            ):
                raise ValueError(
                    "A published lesson must provide a video_media_id or video_external_url."
                )
        return self


class LessonManual(BaseModel):
    """Versioned instructional PDF manual associated with a lesson."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: uuid.UUID = Field(default_factory=generate_uuid7)
    lesson_id: uuid.UUID
    media_asset_id: uuid.UUID
    version_number: int = Field(..., ge=1, description="One-based sequential manual version.")
    status: ManualStatus = ManualStatus.PROCESSING
    is_active: bool = False
    total_pages: int = Field(default=0, ge=0)
    pages_with_text: int = Field(default=0, ge=0)
    total_chunks: int = Field(default=0, ge=0)
    total_characters: int = Field(default=0, ge=0)
    is_scanned_only: bool = False
    processing_error: str | None = None
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)

    @model_validator(mode="after")
    def validate_active_state_consistency(self) -> LessonManual:
        """Active manual must be in PUBLISHED state with extractable content."""
        if self.is_active and self.status != ManualStatus.PUBLISHED:
            raise ValueError("An active lesson manual must be in PUBLISHED status.")
        return self


class LessonManualChunk(BaseModel):
    """Page-aware text chunk and vector embedding strictly scoped to a manual version."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: uuid.UUID = Field(default_factory=generate_uuid7)
    lesson_id: uuid.UUID
    manual_id: uuid.UUID
    page_number: int = Field(
        ..., ge=1, description="One-based physical page number matching student PDF viewer."
    )
    chunk_index: int = Field(..., ge=0, description="Zero-based sequence index within the manual.")
    content: str
    char_count: int = Field(..., ge=0)
    word_count: int = Field(..., ge=0)
    model_id: uuid.UUID
    expected_dimensions: int = Field(
        default=1024, description="Configured pgvector dimensionality."
    )
    embedding: list[float] | None = None
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)

    @field_validator("content")
    @classmethod
    def validate_content_non_empty(cls, v: str) -> str:
        stripped = v.strip()
        if not stripped:
            raise ValueError("Chunk content must not be empty.")
        return stripped

    @model_validator(mode="after")
    def validate_embedding_dimensions(self) -> LessonManualChunk:
        if self.expected_dimensions != 1024:
            raise ValueError(
                f"expected_dimensions must be 1024, received {self.expected_dimensions}."
            )
        if self.embedding is not None and len(self.embedding) != self.expected_dimensions:
            raise ValueError(
                f"Embedding vector dimension {len(self.embedding)} does not match expected {self.expected_dimensions}."
            )
        return self


__all__ = [
    "Lesson",
    "LessonDifficulty",
    "LessonManual",
    "LessonManualChunk",
    "LessonStatus",
    "ManualStatus",
]
