"""Pure domain entities for Multilingual Vernacular Glossary and Transliteration."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.domain.base import generate_uuid7, utc_now


class VernacularTerm(BaseModel):
    """Vernacular craft term preserving native script, transliteration, and English gloss."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: uuid.UUID = Field(default_factory=generate_uuid7)
    term_original: str
    language_code: str
    transliteration_iso15919: str | None = None
    gloss_english: str | None = None
    context_description: str | None = None
    created_at: datetime = Field(default_factory=utc_now)

    @field_validator("term_original", "language_code")
    @classmethod
    def validate_non_empty(cls, v: str) -> str:
        stripped = v.strip()
        if not stripped:
            raise ValueError("Field must not be empty.")
        return stripped
