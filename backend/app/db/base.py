"""SQLAlchemy Declarative Base and common metadata registry."""

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import DateTime
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def generate_uuid7() -> uuid.UUID:
    """Generate a time-ordered UUIDv7 conforming to RFC 9562."""
    generator = getattr(uuid, "uuid7", uuid.uuid4)
    result = generator()
    return result if isinstance(result, uuid.UUID) else uuid.UUID(str(result))


def utc_now() -> datetime:
    """Return current timestamp in UTC timezone."""
    return datetime.now(UTC)


class Base(DeclarativeBase):
    """Authoritative SQLAlchemy DeclarativeBase for Kaivinai persistence models."""

    type_annotation_map: dict[Any, Any] = {
        uuid.UUID: UUID(as_uuid=True),
        datetime: DateTime(timezone=True),
    }


class TimestampMixin:
    """Standard audit timestamps for persistence records."""

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
        nullable=False,
    )
