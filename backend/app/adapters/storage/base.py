"""Base interfaces, data structures, and exceptions for object storage adapters.

Fulfills Phase 12 Security & Governance and Phase 14 Stage 11 requirements:
- Abstract S3-compatible storage capability.
- Encapsulates presigned URL generation for secure, time-limited client interactions.
- Strictly decouples application and domain logic from low-level storage protocol details.
"""

from abc import ABC, abstractmethod
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class StorageError(Exception):
    """Base exception for all object storage operations."""

    def __init__(self, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details or {}


class ObjectNotFoundError(StorageError):
    """Raised when the specified storage key does not exist."""

    pass


class StorageIntegrityError(StorageError):
    """Raised when an object hash, checksum, or byte length check fails."""

    pass


class StorageImmutableObjectError(StorageError):
    """Raised when an operation attempts to overwrite or delete an immutable master-vault object."""

    pass


class PresignedUrlResult(BaseModel):
    """Time-limited pre-signed URL and invocation metadata."""

    model_config = ConfigDict(frozen=True)

    url: str
    expires_in_seconds: int = Field(ge=1)
    http_method: str = Field(pattern="^(GET|PUT|POST|DELETE|HEAD)$")
    headers: dict[str, str] = Field(default_factory=dict)


class StorageObjectMetadata(BaseModel):
    """Metadata describing an object persisted in storage."""

    model_config = ConfigDict(frozen=True)

    key: str
    content_length: int = Field(ge=0)
    content_type: str = "application/octet-stream"
    etag: str = ""
    last_modified: datetime | None = None
    sha256_checksum: str | None = None


class StorageObject(BaseModel):
    """Payload and metadata for a retrieved storage object."""

    model_config = ConfigDict(frozen=True)

    metadata: StorageObjectMetadata
    content: bytes


class StorageAdapter(ABC):
    """Abstract interface defining required S3-compatible object storage operations."""

    @abstractmethod
    def generate_presigned_put_url(
        self,
        key: str,
        content_type: str = "application/octet-stream",
        expires_in_seconds: int = 900,
    ) -> PresignedUrlResult:
        """Generate a time-limited pre-signed PUT URL for direct client upload."""
        pass

    @abstractmethod
    def generate_presigned_get_url(
        self,
        key: str,
        expires_in_seconds: int = 300,
        response_content_disposition: str | None = None,
    ) -> PresignedUrlResult:
        """Generate a time-limited pre-signed GET URL for secure media access/streaming."""
        pass

    @abstractmethod
    async def head_object(self, key: str) -> StorageObjectMetadata | None:
        """Retrieve object metadata without downloading object body. Returns None if not found."""
        pass

    @abstractmethod
    async def get_object(self, key: str) -> StorageObject:
        """Download object body and metadata. Raises ObjectNotFoundError if key missing."""
        pass

    @abstractmethod
    async def put_object(
        self,
        key: str,
        data: bytes,
        content_type: str = "application/octet-stream",
        allow_vault_overwrite: bool = False,
    ) -> StorageObjectMetadata:
        """Store raw bytes directly into the specified storage key."""
        pass

    @abstractmethod
    async def delete_object(self, key: str, allow_vault_delete: bool = False) -> bool:
        """Delete an object by key. Returns True if deleted or did not exist."""
        pass

    @abstractmethod
    async def promote_staging_to_vault(
        self,
        staging_key: str,
        vault_key: str,
        expected_sha256: str | None = None,
    ) -> StorageObjectMetadata:
        """Promote validated staging upload to master vault and purge staging file."""
        pass
