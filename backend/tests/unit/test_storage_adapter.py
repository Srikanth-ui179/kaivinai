"""Comprehensive unit tests for S3StorageAdapter, Presigned URLs, and Evidence Tokens (Stage 11).

Validates:
1. S3-compatible storage adapter initialization and configuration.
2. Presigned PUT URL generation with AWS SigV4 query-parameter signing and TTLs.
3. Presigned GET URL generation with streaming parameters.
4. Key builders for staging/, master-vault/, and derivatives/ namespaces.
5. Opaque evidence_ref generation and authorized presigned resolution.
6. Architectural Invariant: Presigned URL resolves only opaque token; raw storage keys never exposed.
7. Authorization re-verification and fail-closed consent enforcement on resolution.
8. Storage exceptions (StorageIntegrityError, ObjectNotFoundError).
"""

import inspect
import urllib.parse
import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock

import pytest

from app.adapters.storage import (
    ObjectNotFoundError,
    PresignedUrlResult,
    S3StorageAdapter,
    StorageError,
    StorageImmutableObjectError,
    StorageIntegrityError,
    StorageObject,
    StorageObjectMetadata,
    build_derivative_key,
    build_staging_key,
    build_vault_key,
    generate_evidence_token,
    resolve_evidence_stream,
)
from app.adapters.storage.s3 import (
    DERIVATIVES_PREFIX,
    STAGING_PREFIX,
    VAULT_PREFIX,
)
from app.core.errors import AuthorizationError
from app.domain.claims import ClaimStatus, ClaimType, KnowledgeClaim
from app.domain.consent import AccessScope, ConsentDeed, UsageRights
from app.domain.evidence import Keyframe, MasterMediaAsset, MediaSegment, MediaType
from app.domain.identity import SecurityContext, UserRole
from app.services.policy_service import PolicyService


@pytest.fixture
def storage_adapter() -> S3StorageAdapter:
    """Fixture providing an isolated S3StorageAdapter for unit tests."""
    return S3StorageAdapter(
        endpoint_url="http://localhost:9000",
        bucket_name="kaivinai-media",
        access_key_id="minioadmin",
        secret_access_key="minioadmin",
        region="us-east-1",
        use_ssl=False,
        default_put_ttl_seconds=900,
        default_get_ttl_seconds=300,
    )


@pytest.fixture
def policy_service() -> PolicyService:
    return PolicyService()


@pytest.fixture
def sample_artisan_id() -> uuid.UUID:
    return uuid.uuid4()


@pytest.fixture
def sample_master_media(sample_artisan_id: uuid.UUID) -> MasterMediaAsset:
    sha = "a" * 64
    return MasterMediaAsset(
        id=uuid.uuid4(),
        artisan_id=sample_artisan_id,
        tradition_id=uuid.uuid4(),
        sha256_checksum=sha,
        s3_key=f"master-vault/{sample_artisan_id}/{sha}.mp4",
        filename="kalamkari_technique.mp4",
        mime_type="video/mp4",
        file_size_bytes=10485760,
        media_type=MediaType.VIDEO,
        duration_ms=45000,
    )


@pytest.fixture
def sample_segment(sample_master_media: MasterMediaAsset) -> MediaSegment:
    return MediaSegment(
        id=uuid.uuid4(),
        master_media_id=sample_master_media.id,
        start_ms=5000,
        end_ms=15000,
        segment_label="Mordant preparation",
    )


@pytest.fixture
def sample_keyframe(
    sample_master_media: MasterMediaAsset, sample_segment: MediaSegment
) -> Keyframe:
    return Keyframe(
        id=uuid.uuid4(),
        master_media_id=sample_master_media.id,
        media_segment_id=sample_segment.id,
        timestamp_ms=8500,
        s3_key=f"derivatives/{sample_master_media.id}/keyframe_001.jpg",
        box_x=0.1,
        box_y=0.2,
        box_w=0.4,
        box_h=0.5,
    )


@pytest.fixture
def sample_claim(sample_artisan_id: uuid.UUID) -> KnowledgeClaim:
    return KnowledgeClaim(
        id=uuid.uuid4(),
        lineage_id=uuid.uuid4(),
        artisan_id=sample_artisan_id,
        tradition_id=uuid.uuid4(),
        claim_type=ClaimType.TECHNIQUE,
        assertion_original="Chay root mordant application",
        status=ClaimStatus.ARTISAN_APPROVED,
    )


@pytest.fixture
def sample_consent(sample_artisan_id: uuid.UUID, sample_claim: KnowledgeClaim) -> ConsentDeed:
    return ConsentDeed(
        id=uuid.uuid4(),
        artisan_id=sample_artisan_id,
        claim_id=sample_claim.id,
        access_scope=AccessScope.PUBLIC,
        usage_rights=UsageRights.EDUCATIONAL_NON_COMMERCIAL,
        allows_ai_processing=True,
    )


def test_storage_adapter_initialization(storage_adapter: S3StorageAdapter) -> None:
    """Verify S3StorageAdapter correctly initializes and parses host."""
    assert storage_adapter.bucket_name == "kaivinai-media"
    assert storage_adapter.host == "localhost:9000"
    assert storage_adapter.region == "us-east-1"
    assert storage_adapter.default_put_ttl_seconds == 900
    assert storage_adapter.default_get_ttl_seconds == 300


def test_generate_presigned_put_url_sigv4_structure(storage_adapter: S3StorageAdapter) -> None:
    """Verify presigned PUT URL adheres strictly to AWS SigV4 specification."""
    key = "staging/test-artisan/upload_001.mp4"
    result: PresignedUrlResult = storage_adapter.generate_presigned_put_url(
        key=key,
        content_type="video/mp4",
        expires_in_seconds=600,
    )

    assert result.http_method == "PUT"
    assert result.expires_in_seconds == 600
    assert "host" in result.headers
    assert result.headers["host"] == "localhost:9000"

    parsed = urllib.parse.urlparse(result.url)
    assert parsed.netloc == "localhost:9000"
    assert parsed.path == f"/kaivinai-media/{key}"

    query_params = urllib.parse.parse_qs(parsed.query)
    assert query_params["X-Amz-Algorithm"] == ["AWS4-HMAC-SHA256"]
    assert query_params["X-Amz-Expires"] == ["600"]
    assert query_params["X-Amz-SignedHeaders"] == ["host"]
    assert "X-Amz-Credential" in query_params
    assert "minioadmin" in query_params["X-Amz-Credential"][0]
    assert "X-Amz-Date" in query_params
    assert "X-Amz-Signature" in query_params
    assert len(query_params["X-Amz-Signature"][0]) == 64  # SHA-256 hex string


def test_generate_presigned_get_url_sigv4_structure(storage_adapter: S3StorageAdapter) -> None:
    """Verify presigned GET URL adheres strictly to AWS SigV4 specification."""
    key = "master-vault/test-artisan/canonical.mp4"
    result: PresignedUrlResult = storage_adapter.generate_presigned_get_url(
        key=key,
        expires_in_seconds=180,
        response_content_disposition='attachment; filename="evidence.mp4"',
    )

    assert result.http_method == "GET"
    assert result.expires_in_seconds == 180

    parsed = urllib.parse.urlparse(result.url)
    assert parsed.path == f"/kaivinai-media/{key}"

    query_params = urllib.parse.parse_qs(parsed.query)
    assert query_params["X-Amz-Algorithm"] == ["AWS4-HMAC-SHA256"]
    assert query_params["X-Amz-Expires"] == ["180"]
    assert query_params["response-content-disposition"] == ['attachment; filename="evidence.mp4"']
    assert "X-Amz-Signature" in query_params


def test_storage_key_builders(sample_artisan_id: uuid.UUID) -> None:
    """Verify partitioned namespace key generators."""
    # Staging key
    staging_key = build_staging_key(sample_artisan_id, "video clip.mp4")
    assert staging_key.startswith(f"{STAGING_PREFIX}{sample_artisan_id}/")
    assert "video%20clip.mp4" in staging_key

    # Vault key
    sha256 = "b" * 64
    vault_key = build_vault_key(sample_artisan_id, sha256, ext="mp4")
    assert vault_key == f"{VAULT_PREFIX}{sample_artisan_id}/{sha256}.mp4"

    # Derivative key
    asset_id = uuid.uuid4()
    deriv_key = build_derivative_key(asset_id, "keyframe_01.jpg")
    assert deriv_key == f"{DERIVATIVES_PREFIX}{asset_id}/keyframe_01.jpg"


def test_opaque_evidence_token_generation(sample_master_media: MasterMediaAsset) -> None:
    """Verify opaque evidence token generation produces non-guessable, properly prefixed, bound tokens."""
    token1 = generate_evidence_token(master_media_id=sample_master_media.id)
    token2 = generate_evidence_token(master_media_id=sample_master_media.id)

    assert token1.startswith("ev_")
    assert token2.startswith("ev_")
    assert token1 != token2
    assert "." in token1


def test_resolve_evidence_stream_authorized_success(
    storage_adapter: S3StorageAdapter,
    policy_service: PolicyService,
    sample_master_media: MasterMediaAsset,
    sample_segment: MediaSegment,
    sample_keyframe: Keyframe,
    sample_claim: KnowledgeClaim,
    sample_consent: ConsentDeed,
) -> None:
    """Verify authorized evidence stream resolution produces signed URL with bounds and rights."""
    learner_ctx = SecurityContext(
        user_id=uuid.uuid4(),
        email="learner@thanjavur.in",
        username="learner",
        role=UserRole.LEARNER,
        scopes=["PUBLIC"],
    )
    evidence_ref = generate_evidence_token(
        master_media_id=sample_master_media.id,
        claim_id=sample_claim.id,
        media_segment_id=sample_segment.id,
        keyframe_id=sample_keyframe.id,
    )

    resolved = resolve_evidence_stream(
        evidence_ref=evidence_ref,
        master_media=sample_master_media,
        context=learner_ctx,
        policy_service=policy_service,
        consent=sample_consent,
        storage_adapter=storage_adapter,
        claim=sample_claim,
        segment=sample_segment,
        keyframe=sample_keyframe,
        expires_in_seconds=300,
    )

    # Invariant: Opaque token preserved
    assert resolved.evidence_ref == evidence_ref
    assert resolved.media_type == "VIDEO"
    assert resolved.expires_in_seconds == 300

    # Invariant: Temporal and spatial bounds attached
    assert resolved.start_ms == 5000
    assert resolved.end_ms == 15000
    assert resolved.box_x == 0.1
    assert resolved.box_y == 0.2
    assert resolved.box_w == 0.4
    assert resolved.box_h == 0.5

    # Invariant: Delivery rights directives attached
    assert resolved.delivery_rights["in_browser_stream_only"] is True
    assert resolved.delivery_rights["download_allowed"] is False
    assert resolved.delivery_rights["watermark_required"] is True

    # Invariant: Signed URL generated
    assert "X-Amz-Signature" in resolved.presigned_url


def test_presigned_url_resolves_only_opaque_token(
    storage_adapter: S3StorageAdapter,
    policy_service: PolicyService,
    sample_master_media: MasterMediaAsset,
    sample_claim: KnowledgeClaim,
    sample_consent: ConsentDeed,
) -> None:
    """Architectural Compliance Invariant (IMPLEMENTATION_PLAN.md Section 22):

    Verify raw S3 bucket names and keys are never returned as identifiers in resolution payload.
    """
    learner_ctx = SecurityContext(
        user_id=uuid.uuid4(),
        email="learner@thanjavur.in",
        username="learner",
        role=UserRole.LEARNER,
        scopes=["PUBLIC"],
    )
    evidence_ref = generate_evidence_token(
        master_media_id=sample_master_media.id,
        claim_id=sample_claim.id,
    )

    resolved = resolve_evidence_stream(
        evidence_ref=evidence_ref,
        master_media=sample_master_media,
        context=learner_ctx,
        policy_service=policy_service,
        consent=sample_consent,
        storage_adapter=storage_adapter,
        claim=sample_claim,
    )

    # Payload dictionary must NOT contain internal storage keys or raw bucket identifiers as fields
    data = resolved.model_dump()
    assert "s3_key" not in data
    assert "bucket" not in data
    assert "bucket_name" not in data
    assert data["evidence_ref"] == evidence_ref
    assert not data["evidence_ref"].startswith("s3://")


def test_resolve_evidence_stream_fails_closed_on_revoked_consent(
    storage_adapter: S3StorageAdapter,
    policy_service: PolicyService,
    sample_master_media: MasterMediaAsset,
    sample_claim: KnowledgeClaim,
    sample_consent: ConsentDeed,
) -> None:
    """Verify evidence resolution fails closed if consent deed has been revoked."""
    learner_ctx = SecurityContext(
        user_id=uuid.uuid4(),
        email="learner@thanjavur.in",
        username="learner",
        role=UserRole.LEARNER,
        scopes=["PUBLIC"],
    )
    evidence_ref = generate_evidence_token(
        master_media_id=sample_master_media.id,
        claim_id=sample_claim.id,
    )
    revoked_deed = sample_consent.revoke(at_time=datetime.now(UTC))

    with pytest.raises(AuthorizationError) as exc_info:
        resolve_evidence_stream(
            evidence_ref=evidence_ref,
            master_media=sample_master_media,
            context=learner_ctx,
            policy_service=policy_service,
            consent=revoked_deed,
            storage_adapter=storage_adapter,
            claim=sample_claim,
        )

    assert exc_info.value.code == "CONSENT_REVOKED"
    assert exc_info.value.http_status == 403


def test_resolve_evidence_stream_fails_closed_on_scope_mismatch(
    storage_adapter: S3StorageAdapter,
    policy_service: PolicyService,
    sample_master_media: MasterMediaAsset,
    sample_claim: KnowledgeClaim,
    sample_consent: ConsentDeed,
) -> None:
    """Verify evidence resolution fails closed if caller lacks required access scope."""
    restricted_deed = sample_consent.model_copy(
        update={"access_scope": AccessScope.RESTRICTED_COMMUNITY}
    )
    learner_ctx = SecurityContext(
        user_id=uuid.uuid4(),
        email="learner@thanjavur.in",
        username="learner",
        role=UserRole.LEARNER,
        scopes=["PUBLIC"],  # lacks RESTRICTED_COMMUNITY
    )
    evidence_ref = generate_evidence_token(
        master_media_id=sample_master_media.id,
        claim_id=sample_claim.id,
    )

    with pytest.raises(AuthorizationError) as exc_info:
        resolve_evidence_stream(
            evidence_ref=evidence_ref,
            master_media=sample_master_media,
            context=learner_ctx,
            policy_service=policy_service,
            consent=restricted_deed,
            storage_adapter=storage_adapter,
            claim=sample_claim,
        )

    assert exc_info.value.code == "INSUFFICIENT_ACCESS_SCOPE"


def test_resolve_evidence_stream_fails_on_token_resource_substitution(
    storage_adapter: S3StorageAdapter,
    policy_service: PolicyService,
    sample_master_media: MasterMediaAsset,
    sample_claim: KnowledgeClaim,
    sample_consent: ConsentDeed,
) -> None:
    """Verify token cannot be substituted to access another master media object."""
    learner_ctx = SecurityContext(
        user_id=uuid.uuid4(),
        email="learner@thanjavur.in",
        username="learner",
        role=UserRole.LEARNER,
        scopes=["PUBLIC"],
    )
    other_media_id = uuid.uuid4()
    # Token generated for other_media_id
    tampered_ref = generate_evidence_token(
        master_media_id=other_media_id,
        claim_id=sample_claim.id,
    )

    with pytest.raises(AuthorizationError) as exc_info:
        resolve_evidence_stream(
            evidence_ref=tampered_ref,
            master_media=sample_master_media,  # does not match other_media_id
            context=learner_ctx,
            policy_service=policy_service,
            consent=sample_consent,
            storage_adapter=storage_adapter,
            claim=sample_claim,
        )

    assert exc_info.value.code == "EVIDENCE_RESOURCE_MISMATCH"


def test_resolve_evidence_stream_fails_on_tampered_token(
    storage_adapter: S3StorageAdapter,
    policy_service: PolicyService,
    sample_master_media: MasterMediaAsset,
    sample_claim: KnowledgeClaim,
    sample_consent: ConsentDeed,
) -> None:
    """Verify forged or tampered token signature is rejected fail-closed."""
    learner_ctx = SecurityContext(
        user_id=uuid.uuid4(),
        email="learner@thanjavur.in",
        username="learner",
        role=UserRole.LEARNER,
        scopes=["PUBLIC"],
    )
    valid_token = generate_evidence_token(master_media_id=sample_master_media.id)
    # Alter last character of signature
    tampered_token = valid_token[:-1] + ("A" if valid_token[-1] != "A" else "B")

    with pytest.raises(AuthorizationError) as exc_info:
        resolve_evidence_stream(
            evidence_ref=tampered_token,
            master_media=sample_master_media,
            context=learner_ctx,
            policy_service=policy_service,
            consent=sample_consent,
            storage_adapter=storage_adapter,
            claim=sample_claim,
        )

    assert exc_info.value.code == "INVALID_EVIDENCE_TOKEN"


def test_resolve_evidence_stream_fails_on_expired_token(
    storage_adapter: S3StorageAdapter,
    policy_service: PolicyService,
    sample_master_media: MasterMediaAsset,
    sample_claim: KnowledgeClaim,
    sample_consent: ConsentDeed,
) -> None:
    """Verify expired token is rejected fail-closed."""
    learner_ctx = SecurityContext(
        user_id=uuid.uuid4(),
        email="learner@thanjavur.in",
        username="learner",
        role=UserRole.LEARNER,
        scopes=["PUBLIC"],
    )
    expired_token = generate_evidence_token(
        master_media_id=sample_master_media.id,
        ttl_seconds=-10,  # expired 10 seconds ago
    )

    with pytest.raises(AuthorizationError) as exc_info:
        resolve_evidence_stream(
            evidence_ref=expired_token,
            master_media=sample_master_media,
            context=learner_ctx,
            policy_service=policy_service,
            consent=sample_consent,
            storage_adapter=storage_adapter,
            claim=sample_claim,
        )

    assert exc_info.value.code == "EVIDENCE_TOKEN_EXPIRED"


def test_storage_key_builders_sanitization_and_validation() -> None:
    """Verify key builders sanitize path traversal and enforce valid hashes."""
    artisan_id = uuid.uuid4()
    staging_key = build_staging_key(artisan_id, "../../../etc/passwd")
    assert ".." not in staging_key
    assert "passwd" in staging_key

    # Invalid SHA-256 for vault key must raise ValueError
    with pytest.raises(ValueError, match="Invalid SHA-256 hash"):
        build_vault_key(artisan_id, "invalid_short_hash")

    # Vault key with path traversal extension must be sanitized
    valid_hash = "a" * 64
    vault_key = build_vault_key(artisan_id, valid_hash, ext="../../mp4")
    assert ".." not in vault_key
    assert vault_key.endswith(".mp4")

    # Derivative key path traversal sanitized
    derivative_key = build_derivative_key(uuid.uuid4(), "../../../frame_01.jpg")
    assert ".." not in derivative_key
    assert "frame_01.jpg" in derivative_key


def test_storage_exceptions() -> None:
    """Verify custom storage exceptions and hierarchies."""
    err = ObjectNotFoundError("Object not found", details={"key": "missing.mp4"})
    assert err.message == "Object not found"
    assert err.details["key"] == "missing.mp4"

    integ_err = StorageIntegrityError("Hash mismatch")
    assert str(integ_err) == "Hash mismatch"
    assert isinstance(integ_err, StorageError)

    immut_err = StorageImmutableObjectError("Cannot overwrite vault", details={"key": "vault/test"})
    assert immut_err.message == "Cannot overwrite vault"
    assert immut_err.details["key"] == "vault/test"
    assert isinstance(immut_err, StorageError)


def test_vault_immutability_prohibits_presigned_put(storage_adapter: S3StorageAdapter) -> None:
    """Architectural Invariant: Direct client presigned upload to master-vault is prohibited."""
    vault_key = "master-vault/artisan_123/master.mp4"
    with pytest.raises(StorageImmutableObjectError, match="prohibited") as exc_info:
        storage_adapter.generate_presigned_put_url(key=vault_key)
    assert exc_info.value.details["key"] == vault_key


@pytest.mark.asyncio
async def test_vault_immutability_prohibits_deletion(
    storage_adapter: S3StorageAdapter,
) -> None:
    """Architectural Invariant: Master vault objects cannot be deleted by ordinary operations."""
    vault_key = "master-vault/artisan_123/master.mp4"
    with pytest.raises(
        StorageImmutableObjectError, match="immutable and cannot be deleted"
    ) as exc_info:
        await storage_adapter.delete_object(key=vault_key)
    assert exc_info.value.details["key"] == vault_key


@pytest.mark.asyncio
async def test_vault_immutability_prohibits_direct_put(
    storage_adapter: S3StorageAdapter,
) -> None:
    """Architectural Invariant: Direct write to master-vault via put_object is strictly prohibited."""
    vault_key = "master-vault/artisan_123/master.mp4"
    with pytest.raises(
        StorageImmutableObjectError,
        match="Direct write to master vault via put_object is prohibited",
    ) as exc_info:
        await storage_adapter.put_object(key=vault_key, data=b"raw payload")
    assert exc_info.value.details["key"] == vault_key


def test_immutability_has_no_public_method_bypass_arguments(
    storage_adapter: S3StorageAdapter,
) -> None:
    """Architectural Invariant: Ordinary storage callers cannot bypass vault protections via flags."""
    put_params = inspect.signature(storage_adapter.put_object).parameters
    delete_params = inspect.signature(storage_adapter.delete_object).parameters

    assert "allow_vault_overwrite" not in put_params
    assert "allow_vault_delete" not in delete_params


@pytest.mark.asyncio
async def test_promote_staging_to_vault_fast_path_duplicate_detection(
    storage_adapter: S3StorageAdapter,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Architectural Invariant: Staging-to-vault promotion early-rejects existing vault objects."""
    staging_key = "staging/artisan_123/clip.mp4"
    sha = "c" * 64
    vault_key = f"master-vault/artisan_123/{sha}.mp4"
    content = b"Artisanal video data"

    existing_vault_meta = StorageObjectMetadata(
        key=vault_key,
        content_length=len(content),
        content_type="video/mp4",
        etag="vault_etag",
    )

    monkeypatch.setattr(storage_adapter, "head_object", AsyncMock(return_value=existing_vault_meta))

    with pytest.raises(StorageImmutableObjectError, match="already exists") as exc_info:
        await storage_adapter.promote_staging_to_vault(
            staging_key=staging_key,
            vault_key=vault_key,
            expected_sha256=sha,
        )
    assert exc_info.value.details["vault_key"] == vault_key


@pytest.mark.asyncio
async def test_promote_staging_to_vault_atomic_conditional_write_precondition_failed_412(
    storage_adapter: S3StorageAdapter,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Architectural Invariant: Race-safe conditional PUT failure (HTTP 412) raises StorageImmutableObjectError."""
    staging_key = "staging/artisan_123/clip.mp4"
    sha = "d" * 64
    vault_key = f"master-vault/artisan_123/{sha}.mp4"
    content = b"Artisanal video data"

    staging_obj = StorageObject(
        metadata=StorageObjectMetadata(
            key=staging_key,
            content_length=len(content),
            content_type="video/mp4",
            sha256_checksum=sha,
        ),
        content=content,
    )

    # Fast path check returns None (simulating race window where object did not yet exist)
    monkeypatch.setattr(storage_adapter, "head_object", AsyncMock(return_value=None))
    monkeypatch.setattr(storage_adapter, "get_object", AsyncMock(return_value=staging_obj))

    # _atomic_put_vault_object raises StorageImmutableObjectError on 412 Precondition Failed
    conflict_err = StorageImmutableObjectError(
        "Master vault object already exists at master-vault/... and cannot be overwritten (conditional write conflict).",
        details={"key": vault_key, "status": 412},
    )
    monkeypatch.setattr(
        storage_adapter, "_atomic_put_vault_object", AsyncMock(side_effect=conflict_err)
    )

    with pytest.raises(StorageImmutableObjectError, match="conditional write conflict") as exc_info:
        await storage_adapter.promote_staging_to_vault(
            staging_key=staging_key,
            vault_key=vault_key,
            expected_sha256=sha,
        )
    assert exc_info.value.details["status"] == 412


@pytest.mark.asyncio
async def test_promote_staging_to_vault_atomic_conditional_write_conflict_409(
    storage_adapter: S3StorageAdapter,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Architectural Invariant: S3 conditional conflict (HTTP 409) raises StorageImmutableObjectError."""
    staging_key = "staging/artisan_123/clip.mp4"
    sha = "e" * 64
    vault_key = f"master-vault/artisan_123/{sha}.mp4"
    content = b"Artisanal video data"

    staging_obj = StorageObject(
        metadata=StorageObjectMetadata(
            key=staging_key,
            content_length=len(content),
            content_type="video/mp4",
            sha256_checksum=sha,
        ),
        content=content,
    )

    monkeypatch.setattr(storage_adapter, "head_object", AsyncMock(return_value=None))
    monkeypatch.setattr(storage_adapter, "get_object", AsyncMock(return_value=staging_obj))

    conflict_err = StorageImmutableObjectError(
        "Master vault object already exists and cannot be overwritten (conditional write conflict).",
        details={"key": vault_key, "status": 409},
    )
    monkeypatch.setattr(
        storage_adapter, "_atomic_put_vault_object", AsyncMock(side_effect=conflict_err)
    )

    with pytest.raises(StorageImmutableObjectError, match="conditional write conflict") as exc_info:
        await storage_adapter.promote_staging_to_vault(
            staging_key=staging_key,
            vault_key=vault_key,
            expected_sha256=sha,
        )
    assert exc_info.value.details["status"] == 409


@pytest.mark.asyncio
async def test_promote_staging_to_vault_enforces_vault_prefix(
    storage_adapter: S3StorageAdapter,
) -> None:
    """Architectural Invariant: Target key for promotion must reside under master-vault/."""
    with pytest.raises(ValueError, match="Target vault key must start with"):
        await storage_adapter.promote_staging_to_vault(
            staging_key="staging/123/file.mp4",
            vault_key="derivatives/123/file.mp4",
        )


def test_storage_not_configured_error_properties() -> None:
    """Verify StorageNotConfiguredError inherits from StorageError and AppError with 503 status."""
    from app.api.deps import StorageNotConfiguredError
    from app.core.errors import AppError, ErrorCategory

    err = StorageNotConfiguredError()
    assert isinstance(err, StorageError)
    assert isinstance(err, AppError)
    assert err.http_status == 503
    assert err.code == "STORAGE_NOT_CONFIGURED"
    assert err.category == ErrorCategory.SERVICE_UNAVAILABLE
    assert "Object storage vault is not configured" in err.message


def test_get_storage_adapter_fail_closed_when_unconfigured(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify get_storage_adapter() raises StorageNotConfiguredError when S3 is unconfigured."""
    from app.api.deps import StorageNotConfiguredError, get_storage_adapter
    from app.core.config import Settings

    unconfigured_settings = Settings(
        ENVIRONMENT="production",
        SECRET_KEY="production-secure-random-token-32-chars-long",
        DATABASE_URL="postgresql+asyncpg://prod_user:strong_pass@aws-0-ap-southeast-1.pooler.supabase.com:5432/postgres",
        REDIS_URL="rediss://default:token@host:6379",
        S3_ACCESS_KEY_ID=None,
        S3_SECRET_ACCESS_KEY=None,
    )
    monkeypatch.setattr("app.api.deps.get_settings", lambda: unconfigured_settings)

    with pytest.raises(StorageNotConfiguredError) as exc_info:
        get_storage_adapter()
    assert exc_info.value.http_status == 503
    assert exc_info.value.code == "STORAGE_NOT_CONFIGURED"


def test_get_storage_adapter_success_when_configured(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify get_storage_adapter() returns S3StorageAdapter when S3 is configured."""
    from app.api.deps import get_storage_adapter
    from app.core.config import Settings

    configured_settings = Settings(
        ENVIRONMENT="production",
        SECRET_KEY="production-secure-random-token-32-chars-long",
        DATABASE_URL="postgresql+asyncpg://prod_user:strong_pass@aws-0-ap-southeast-1.pooler.supabase.com:5432/postgres",
        REDIS_URL="rediss://default:token@host:6379",
        S3_ACCESS_KEY_ID="valid-access-key",
        S3_SECRET_ACCESS_KEY="valid-secret-key",
    )
    monkeypatch.setattr("app.api.deps.get_settings", lambda: configured_settings)

    adapter = get_storage_adapter()
    assert isinstance(adapter, S3StorageAdapter)
    assert adapter.access_key_id == "valid-access-key"


def test_s3_storage_adapter_from_settings_raises_when_unconfigured(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify S3StorageAdapter.from_settings() raises StorageError when S3 is unconfigured."""
    from app.core.config import Settings

    unconfigured_settings = Settings(
        ENVIRONMENT="production",
        SECRET_KEY="production-secure-random-token-32-chars-long",
        DATABASE_URL="postgresql+asyncpg://prod_user:strong_pass@aws-0-ap-southeast-1.pooler.supabase.com:5432/postgres",
        REDIS_URL="rediss://default:token@host:6379",
        S3_ACCESS_KEY_ID=None,
        S3_SECRET_ACCESS_KEY=None,
    )
    monkeypatch.setattr("app.core.config.get_settings", lambda: unconfigured_settings)

    with pytest.raises(StorageError) as exc_info:
        S3StorageAdapter.from_settings()
    assert "Object storage vault is not configured" in str(exc_info.value)


def test_get_storage_adapter_success_when_supabase_configured(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify get_storage_adapter() returns SupabaseStorageAdapter when Supabase is configured."""
    from app.adapters.storage.supabase import SupabaseStorageAdapter
    from app.api.deps import get_storage_adapter
    from app.core.config import Settings

    supabase_settings = Settings(
        ENVIRONMENT="production",
        SECRET_KEY="production-secure-random-token-32-chars-long",
        DATABASE_URL="postgresql+asyncpg://prod_user:strong_pass@aws-0-ap-southeast-1.pooler.supabase.com:5432/postgres",
        REDIS_URL="rediss://default:token@host:6379",
        S3_ACCESS_KEY_ID=None,
        S3_SECRET_ACCESS_KEY=None,
        SUPABASE_URL="https://yojxslilnlczdplruqmh.supabase.co",
        SUPABASE_SERVICE_ROLE_KEY="valid-service-role-key",
        SUPABASE_STORAGE_BUCKET="kaivinai-vault",
    )
    monkeypatch.setattr("app.api.deps.get_settings", lambda: supabase_settings)

    adapter = get_storage_adapter()
    assert isinstance(adapter, SupabaseStorageAdapter)
    assert adapter.supabase_url == "https://yojxslilnlczdplruqmh.supabase.co"
    assert adapter.bucket_name == "kaivinai-vault"
    assert adapter.service_role_key == "valid-service-role-key"
