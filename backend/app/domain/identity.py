"""Pure domain entities and invariants for Identity and User Accounts."""

import uuid
from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.domain.base import generate_uuid7, utc_now


class UserRole(StrEnum):
    """System access role classification."""

    LEARNER = "LEARNER"
    ARTISAN = "ARTISAN"
    CURATOR = "CURATOR"
    ADMIN = "ADMIN"


class User(BaseModel):
    """User account entity representing authenticated actors in the system."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: uuid.UUID = Field(default_factory=generate_uuid7)
    email: str
    username: str
    role: UserRole = UserRole.LEARNER
    is_active: bool = True
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)

    @field_validator("email")
    @classmethod
    def validate_email(cls, v: str) -> str:
        clean = v.strip().lower()
        if "@" not in clean or "." not in clean.split("@")[-1]:
            raise ValueError("Invalid email format.")
        return clean

    @field_validator("username")
    @classmethod
    def validate_username(cls, v: str) -> str:
        clean = v.strip()
        if not clean or len(clean) < 3:
            raise ValueError("username must be at least 3 characters.")
        return clean
