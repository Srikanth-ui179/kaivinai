"""S3-compatible object storage adapters and evidence token resolution."""

from app.adapters.storage.base import (
    ObjectNotFoundError,
    PresignedUrlResult,
    StorageAdapter,
    StorageError,
    StorageImmutableObjectError,
    StorageIntegrityError,
    StorageObject,
    StorageObjectMetadata,
)
from app.adapters.storage.evidence_token import (
    EvidenceTokenPayload,
    ResolvedEvidenceStream,
    generate_evidence_token,
    resolve_evidence_stream,
    verify_evidence_token,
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
from app.adapters.storage.supabase import SupabaseStorageAdapter

__all__ = [
    "DERIVATIVES_PREFIX",
    "EVALUATION_PREFIX",
    "EvidenceTokenPayload",
    "ObjectNotFoundError",
    "PresignedUrlResult",
    "ResolvedEvidenceStream",
    "S3StorageAdapter",
    "STAGING_PREFIX",
    "StorageAdapter",
    "StorageError",
    "StorageImmutableObjectError",
    "StorageIntegrityError",
    "StorageObject",
    "StorageObjectMetadata",
    "SupabaseStorageAdapter",
    "VAULT_PREFIX",
    "build_derivative_key",
    "build_staging_key",
    "build_vault_key",
    "generate_evidence_token",
    "resolve_evidence_stream",
    "verify_evidence_token",
]
