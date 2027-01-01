"""Pure domain entities and invariants for Master Media, Segments, and Evidence Anchors."""

import uuid
from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.domain.base import generate_uuid7, utc_now


class MediaType(StrEnum):
    """Supported multimedia formats for tacit craft recording."""

    VIDEO = "VIDEO"
    AUDIO = "AUDIO"
    IMAGE = "IMAGE"
    DOCUMENT = "DOCUMENT"



class MasterMediaAsset(BaseModel):
    """Immutable primary media asset registered with SHA-256 integrity hash."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: uuid.UUID = Field(default_factory=generate_uuid7)
    artisan_id: uuid.UUID
    tradition_id: uuid.UUID
    sha256_checksum: str
    s3_key: str
    filename: str = "asset.bin"
    mime_type: str = "application/octet-stream"
    file_size_bytes: int = Field(default=0, ge=0)
    media_type: MediaType
    duration_ms: int | None = None
    width: int | None = None
    height: int | None = None
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)

    @field_validator("sha256_checksum")
    @classmethod
    def validate_sha256(cls, v: str) -> str:
        clean = v.strip().lower()
        if len(clean) != 64 or not all(c in "0123456789abcdef" for c in clean):
            raise ValueError("Invalid SHA-256 hash: must be 64 hexadecimal characters.")
        return clean

    @property
    def sha256_hash(self) -> str:
        """Alias for backward compatibility."""
        return self.sha256_checksum

    @model_validator(mode="after")
    def validate_duration_for_media_type(self) -> "MasterMediaAsset":
        if self.media_type in (MediaType.VIDEO, MediaType.AUDIO) and self.duration_ms is not None:
            if self.duration_ms < 0:
                raise ValueError("duration_ms must not be negative.")
        return self


class MediaSegment(BaseModel):
    """Temporal sub-segment of master media bounding a specific craft action."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: uuid.UUID = Field(default_factory=generate_uuid7)
    master_media_id: uuid.UUID
    start_ms: int = Field(ge=0)
    end_ms: int = Field(ge=0)
    segment_label: str | None = None
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)

    @model_validator(mode="after")
    def validate_segment_boundaries(self) -> "MediaSegment":
        if self.end_ms < self.start_ms:
            raise ValueError(
                f"end_ms ({self.end_ms}) cannot be earlier than start_ms ({self.start_ms})."
            )
        return self


class TranscriptSpan(BaseModel):
    """Timestamped vernacular spoken statement and English gloss."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: uuid.UUID = Field(default_factory=generate_uuid7)
    master_media_id: uuid.UUID
    media_segment_id: uuid.UUID | None = None
    start_ms: int | None = None
    end_ms: int | None = None
    text_vernacular: str
    text_english: str | None = None
    language_code: str = "tam"
    is_verified: bool = False
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)

    @field_validator("text_vernacular")
    @classmethod
    def validate_vernacular_text(cls, v: str) -> str:
        stripped = v.strip()
        if not stripped:
            raise ValueError("text_vernacular must not be empty.")
        return stripped


class Keyframe(BaseModel):
    """Visual frame and optional normalized spatial bounding box coordinates."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: uuid.UUID = Field(default_factory=generate_uuid7)
    master_media_id: uuid.UUID
    media_segment_id: uuid.UUID | None = None
    timestamp_ms: int | None = None
    s3_key: str
    box_x: float | None = None
    box_y: float | None = None
    box_w: float | None = None
    box_h: float | None = None
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)

    @model_validator(mode="after")
    def validate_box_coordinates(self) -> "Keyframe":
        for name, val in [
            ("box_x", self.box_x),
            ("box_y", self.box_y),
            ("box_w", self.box_w),
            ("box_h", self.box_h),
        ]:
            if val is not None and not (0.0 <= val <= 1.0):
                raise ValueError(f"{name} must be within normalized bounds [0.0, 1.0], got {val}.")
        return self


class ClaimEvidenceAnchor(BaseModel):
    """Concrete grounding link anchoring a claim to primary media evidence."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: uuid.UUID = Field(default_factory=generate_uuid7)
    claim_id: uuid.UUID
    master_media_id: uuid.UUID
    media_segment_id: uuid.UUID | None = None
    transcript_id: uuid.UUID | None = None
    keyframe_id: uuid.UUID | None = None
    confidence_score: float | None = None
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)

    @model_validator(mode="after")
    def validate_at_least_one_target(self) -> "ClaimEvidenceAnchor":
        if (
            self.media_segment_id is None
            and self.transcript_id is None
            and self.keyframe_id is None
        ):
            raise ValueError(
                "ClaimEvidenceAnchor must point to at least one evidence target: "
                "media_segment_id, transcript_id, or keyframe_id."
            )
        if self.confidence_score is not None and not (0.0 <= self.confidence_score <= 1.0):
            raise ValueError(
                f"confidence_score must be between 0.0 and 1.0, got {self.confidence_score}."
            )
        return self
