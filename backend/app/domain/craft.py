"""Pure domain entities and invariants for Craft Traditions, Artisans, Tools, and Materials."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.domain.base import generate_uuid7, utc_now


class CraftTradition(BaseModel):
    """Cultural craft tradition representation."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: uuid.UUID = Field(default_factory=generate_uuid7)
    name: str
    code: str
    origin_region: str | None = None
    description: str | None = None
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)

    @field_validator("name", "code")
    @classmethod
    def validate_non_empty(cls, v: str) -> str:
        stripped = v.strip()
        if not stripped:
            raise ValueError("Field must not be empty.")
        return stripped


class ArtisanProfile(BaseModel):
    """Artisan profile representing a tacit craft knowledge holder."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: uuid.UUID = Field(default_factory=generate_uuid7)
    tradition_id: uuid.UUID
    user_id: uuid.UUID | None = None
    full_name: str
    vernacular_name: str | None = None
    workshop_name: str | None = None
    geographic_cluster: str | None = None
    years_of_experience: int | None = Field(default=None, ge=0)
    biography: str | None = None
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)

    @field_validator("full_name")
    @classmethod
    def validate_name(cls, v: str) -> str:
        stripped = v.strip()
        if not stripped:
            raise ValueError("full_name must not be empty.")
        return stripped

    @property
    def bio(self) -> str | None:
        """Alias for biography."""
        return self.biography


class Tool(BaseModel):
    """Reusable global tool catalog entry decoupled from contextual handling."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: uuid.UUID = Field(default_factory=generate_uuid7)
    tradition_id: uuid.UUID
    name_original: str
    name_normalized_en: str
    description: str | None = None
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)

    @field_validator("name_original", "name_normalized_en")
    @classmethod
    def validate_names(cls, v: str) -> str:
        stripped = v.strip()
        if not stripped:
            raise ValueError("Field must not be empty.")
        return stripped


class ToolUsage(BaseModel):
    """Contextual usage, handling angle, or technique of a tool in a craft step."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: uuid.UUID = Field(default_factory=generate_uuid7)
    tool_id: uuid.UUID
    material_id: uuid.UUID | None = None
    context_description: str
    technique_or_handling: str | None = None
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)

    @field_validator("context_description")
    @classmethod
    def validate_context(cls, v: str) -> str:
        stripped = v.strip()
        if not stripped:
            raise ValueError("context_description must not be empty.")
        return stripped


class Material(BaseModel):
    """Reusable global material catalog entry decoupled from contextual formulation."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: uuid.UUID = Field(default_factory=generate_uuid7)
    tradition_id: uuid.UUID
    name_original: str
    name_normalized_en: str
    material_type: str | None = None
    description: str | None = None
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)

    @field_validator("name_original", "name_normalized_en")
    @classmethod
    def validate_names(cls, v: str) -> str:
        stripped = v.strip()
        if not stripped:
            raise ValueError("Field must not be empty.")
        return stripped


class MaterialUsage(BaseModel):
    """Contextual preparation, boiling, or proportion bath of a material."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: uuid.UUID = Field(default_factory=generate_uuid7)
    material_id: uuid.UUID
    tool_id: uuid.UUID | None = None
    context_description: str
    proportions_or_preparation: str | None = None
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)

    @field_validator("context_description")
    @classmethod
    def validate_context(cls, v: str) -> str:
        stripped = v.strip()
        if not stripped:
            raise ValueError("context_description must not be empty.")
        return stripped
