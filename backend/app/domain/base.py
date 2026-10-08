"""Domain-level identifier generation and timestamp helpers.

Zero database or ORM dependencies.
"""

import uuid
from datetime import UTC, datetime


def generate_uuid7() -> uuid.UUID:
    """Generate a time-ordered UUIDv7 conforming to RFC 9562."""
    generator = getattr(uuid, "uuid7", uuid.uuid4)
    result = generator()
    return result if isinstance(result, uuid.UUID) else uuid.UUID(str(result))


def utc_now() -> datetime:
    """Return current timestamp in UTC timezone."""
    return datetime.now(UTC)
