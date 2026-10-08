"""S3-compatible object storage adapters and evidence token resolution."""

from app.adapters.storage.base import (
    ObjectNotFoundError,
    PresignedUrlResult,
    StorageAdapter,
    StorageError,
    StorageIntegrityError,
    StorageObject,
    StorageObjectMetadata,
)
from app.adapters.storage.evidence_token import (
    ResolvedEvidenceStream,
    generate_evidence_token,
    resolve_evidence_stream,
)
from app.adapters.storage.s3 import (
    DERIVATIVES_PREFIX,
    EVALUATION_PREFIX,
    STAGING_PREFIX,
    VAULT_PREFIX,
    S3StorageAdapter,
    build_derivative_key,
    build_staging_key,
    build_vault_key,
)

__all__ = [
    "DERIVATIVES_PREFIX",
    "EVALUATION_PREFIX",
    "STAGING_PREFIX",
    "VAULT_PREFIX",
    "ObjectNotFoundError",
    "PresignedUrlResult",
    "ResolvedEvidenceStream",
    "S3StorageAdapter",
    "StorageAdapter",
    "StorageError",
    "StorageIntegrityError",
    "StorageObject",
    "StorageObjectMetadata",
    "build_derivative_key",
    "build_staging_key",
    "build_vault_key",
    "generate_evidence_token",
    "resolve_evidence_stream",
]
