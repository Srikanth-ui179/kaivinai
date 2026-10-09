"""Unit tests for IngestionService (Stage 14).

Verifies:
- Upload initiation with presigned S3 PUT URL generation.
- Natural content deduplication fast-path based on (sha256_checksum + artisan_id).
- Unsupported MIME types and invalid SHA-256 validation errors.
- Nonexistent craft tradition failure handling.
- Contextual authorization policy enforcement (role, ownership, consent).
- Whole-file SHA-256 integrity verification during promotion.
- Staging-to-vault atomic promotion without master-vault mutation bypasses.
- Direct bounded binary media upload flow.
- IDOR prevention and opaque reference isolation on metadata retrieval.
"""

import hashlib
import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.adapters.storage import (
    PresignedUrlResult,
    StorageAdapter,
    StorageIntegrityError,
    StorageObjectMetadata,
)
from app.core.errors import (
    AuthorizationError,
    NotFoundError,
    ValidationError,
)
from app.domain.base import utc_now
from app.domain.craft import ArtisanProfile, CraftTradition
from app.domain.evidence import MasterMediaAsset, MediaType
from app.domain.identity import SecurityContext, UserRole
from app.repositories.consent_repo import ConsentRepository
from app.repositories.craft_repo import CraftRepository
from app.repositories.evidence_repo import EvidenceRepository
from app.services.ingestion_service import (
    IngestionService,
    MediaUploadInitiateRequest,
    MediaUploadVerifyRequest,
    generate_upload_session_token,
)
from app.services.policy_service import PolicyDecision, PolicyService


@pytest.fixture
def mock_evidence_repo() -> MagicMock:
    repo = MagicMock(spec=EvidenceRepository)
    repo.get_master_media = AsyncMock(return_value=None)
    repo.get_master_media_by_hash = AsyncMock(return_value=None)
    repo.create_master_media = AsyncMock()
    return repo


@pytest.fixture
def mock_craft_repo() -> MagicMock:
    repo = MagicMock(spec=CraftRepository)
    repo.get_tradition = AsyncMock()
    repo.get_artisan = AsyncMock()
    repo.get_artisan_by_user_id = AsyncMock()
    return repo


@pytest.fixture
def mock_consent_repo() -> MagicMock:
    repo = MagicMock(spec=ConsentRepository)
    repo.get_deed = AsyncMock()
    return repo


@pytest.fixture
def mock_policy_service() -> MagicMock:
    service = MagicMock(spec=PolicyService)
    service.authorize_media_ingest = AsyncMock(
        return_value=PolicyDecision(allowed=True, code="ALLOWED", reason="Permitted")
    )
    return service


@pytest.fixture
def mock_storage_adapter() -> MagicMock:
    adapter = MagicMock(spec=StorageAdapter)
    adapter.generate_presigned_put_url = MagicMock(
        return_value=PresignedUrlResult(
            url="https://s3.local/staging/upload",
            expires_in_seconds=900,
            http_method="PUT",
            headers={"Content-Type": "video/mp4"},
        )
    )
    adapter.head_object = AsyncMock(
        return_value=StorageObjectMetadata(
            key="staging/test/media.mp4",
            content_length=1048576,
            content_type="video/mp4",
        )
    )
    adapter.promote_staging_to_vault = AsyncMock(
        return_value=StorageObjectMetadata(
            key="master-vault/test/sha.mp4",
            content_length=1048576,
            content_type="video/mp4",
        )
    )
    adapter.put_object = AsyncMock()
    adapter.delete_object = AsyncMock(return_value=True)
    return adapter


@pytest.fixture
def mock_redis() -> MagicMock:
    redis = MagicMock()
    redis.get = AsyncMock(return_value=None)
    redis.setex = AsyncMock(return_value=True)
    redis.delete = AsyncMock(return_value=1)
    return redis


@pytest.fixture
def ingestion_service(
    mock_evidence_repo: MagicMock,
    mock_craft_repo: MagicMock,
    mock_consent_repo: MagicMock,
    mock_policy_service: MagicMock,
    mock_storage_adapter: MagicMock,
    mock_redis: MagicMock,
) -> IngestionService:
    return IngestionService(
        evidence_repo=mock_evidence_repo,
        craft_repo=mock_craft_repo,
        consent_repo=mock_consent_repo,
        policy_service=mock_policy_service,
        storage_adapter=mock_storage_adapter,
        redis_client=mock_redis,
    )


@pytest.fixture
def artisan_security_context() -> SecurityContext:
    return SecurityContext(
        user_id=uuid.uuid4(),
        email="artisan@thanjavur.in",
        username="artisan_raman",
        role=UserRole.ARTISAN,
        scopes=["PUBLIC"],
    )


@pytest.mark.asyncio
async def test_initiate_upload_success(
    ingestion_service: IngestionService,
    mock_craft_repo: MagicMock,
    mock_evidence_repo: MagicMock,
    mock_storage_adapter: MagicMock,
    artisan_security_context: SecurityContext,
) -> None:
    """Verify upload initiation returns presigned S3 PUT URL and valid staging metadata."""
    artisan_id = uuid.uuid4()
    tradition_id = uuid.uuid4()
    mock_craft_repo.get_tradition.return_value = CraftTradition(
        id=tradition_id,
        name="Thanjavur Painting",
        code="THANJAVUR_PAINTING",
    )
    mock_evidence_repo.get_master_media_by_hash.return_value = None

    req = MediaUploadInitiateRequest(
        filename="gilding_technique.mp4",
        mime_type="video/mp4",
        file_size_bytes=1048576,
        sha256_checksum="e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
        artisan_id=artisan_id,
        tradition_id=tradition_id,
    )

    resp = await ingestion_service.initiate_upload(req, artisan_security_context)

    assert resp.is_duplicate is False
    assert resp.media_asset_id is None
    assert resp.presigned_url == "https://s3.local/staging/upload"
    assert resp.expires_in_seconds == 900
    assert resp.upload_id is not None
    assert resp.upload_id.startswith("upl_")
    mock_storage_adapter.generate_presigned_put_url.assert_called_once()


@pytest.mark.asyncio
async def test_initiate_upload_duplicate_fast_path(
    ingestion_service: IngestionService,
    mock_craft_repo: MagicMock,
    mock_evidence_repo: MagicMock,
    mock_storage_adapter: MagicMock,
    artisan_security_context: SecurityContext,
) -> None:
    """Verify duplicate upload returns is_duplicate=True and reuses existing asset without S3 URL."""
    artisan_id = uuid.uuid4()
    tradition_id = uuid.uuid4()
    existing_id = uuid.uuid4()
    sha = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"

    mock_craft_repo.get_tradition.return_value = CraftTradition(
        id=tradition_id,
        name="Thanjavur Painting",
        code="THANJAVUR_PAINTING",
    )
    mock_evidence_repo.get_master_media_by_hash.return_value = MasterMediaAsset(
        id=existing_id,
        artisan_id=artisan_id,
        tradition_id=tradition_id,
        sha256_checksum=sha,
        s3_key=f"master-vault/{artisan_id}/{sha}.mp4",
        filename="existing.mp4",
        mime_type="video/mp4",
        file_size_bytes=1048576,
        media_type=MediaType.VIDEO,
    )

    req = MediaUploadInitiateRequest(
        filename="new_copy.mp4",
        mime_type="video/mp4",
        file_size_bytes=1048576,
        sha256_checksum=sha,
        artisan_id=artisan_id,
        tradition_id=tradition_id,
    )

    resp = await ingestion_service.initiate_upload(req, artisan_security_context)

    assert resp.is_duplicate is True
    assert resp.media_asset_id == existing_id
    assert resp.presigned_url is None
    assert resp.expires_in_seconds == 0
    mock_storage_adapter.generate_presigned_put_url.assert_not_called()


@pytest.mark.asyncio
async def test_initiate_upload_rejects_unsupported_mime(
    ingestion_service: IngestionService,
    mock_craft_repo: MagicMock,
    artisan_security_context: SecurityContext,
) -> None:
    """Verify upload initiation fails closed on unsupported executable/binary MIME types."""
    tradition_id = uuid.uuid4()
    mock_craft_repo.get_tradition.return_value = CraftTradition(
        id=tradition_id,
        name="Thanjavur Painting",
        code="THANJAVUR_PAINTING",
    )

    req = MediaUploadInitiateRequest(
        filename="malicious.exe",
        mime_type="application/x-msdownload",
        file_size_bytes=1000,
        sha256_checksum="e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
        artisan_id=uuid.uuid4(),
        tradition_id=tradition_id,
    )

    with pytest.raises(ValidationError) as exc:
        await ingestion_service.initiate_upload(req, artisan_security_context)
    assert exc.value.code == "UNSUPPORTED_MIME_TYPE"


@pytest.mark.asyncio
async def test_initiate_upload_nonexistent_tradition(
    ingestion_service: IngestionService,
    mock_craft_repo: MagicMock,
    artisan_security_context: SecurityContext,
) -> None:
    """Verify upload initiation fails with NotFoundError if craft tradition is missing."""
    mock_craft_repo.get_tradition.return_value = None

    req = MediaUploadInitiateRequest(
        filename="craft.mp4",
        mime_type="video/mp4",
        file_size_bytes=1000,
        sha256_checksum="e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
        artisan_id=uuid.uuid4(),
        tradition_id=uuid.uuid4(),
    )

    with pytest.raises(NotFoundError) as exc:
        await ingestion_service.initiate_upload(req, artisan_security_context)
    assert exc.value.code == "TRADITION_NOT_FOUND"


@pytest.mark.asyncio
async def test_initiate_upload_policy_denial(
    ingestion_service: IngestionService,
    mock_policy_service: MagicMock,
    artisan_security_context: SecurityContext,
) -> None:
    """Verify upload initiation respects policy engine denial (e.g. role violation)."""
    mock_policy_service.authorize_media_ingest.return_value = PolicyDecision(
        allowed=False,
        code="INSUFFICIENT_ROLE_PERMISSIONS",
        reason="Role cannot ingest media",
    )

    req = MediaUploadInitiateRequest(
        filename="craft.mp4",
        mime_type="video/mp4",
        file_size_bytes=1000,
        sha256_checksum="e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
        artisan_id=uuid.uuid4(),
        tradition_id=uuid.uuid4(),
    )

    with pytest.raises(AuthorizationError) as exc:
        await ingestion_service.initiate_upload(req, artisan_security_context)
    assert exc.value.code == "INSUFFICIENT_ROLE_PERMISSIONS"


@pytest.mark.asyncio
async def test_verify_and_complete_upload_success(
    ingestion_service: IngestionService,
    mock_evidence_repo: MagicMock,
    mock_storage_adapter: MagicMock,
    artisan_security_context: SecurityContext,
) -> None:
    """Verify upload completion promotes staging to vault and registers MasterMediaAsset."""
    artisan_id = uuid.uuid4()
    tradition_id = uuid.uuid4()
    asset_id = uuid.uuid4()
    sha = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"

    mock_storage_adapter.head_object.return_value = StorageObjectMetadata(
        key="staging/artisan/video.mp4",
        content_length=1048576,
        content_type="video/mp4",
    )
    mock_evidence_repo.create_master_media.return_value = MasterMediaAsset(
        id=asset_id,
        artisan_id=artisan_id,
        tradition_id=tradition_id,
        sha256_checksum=sha,
        s3_key=f"master-vault/{artisan_id}/{sha}.mp4",
        filename="video.mp4",
        mime_type="video/mp4",
        file_size_bytes=1048576,
        media_type=MediaType.VIDEO,
        created_at=utc_now(),
    )

    upload_id = generate_upload_session_token(
        artisan_id=artisan_id,
        tradition_id=tradition_id,
        user_id=artisan_security_context.user_id,
        filename="video.mp4",
        mime_type="video/mp4",
        file_size_bytes=1048576,
        sha256_checksum=sha,
        staging_key="staging/artisan/video.mp4",
    )
    req = MediaUploadVerifyRequest(
        upload_id=upload_id,
        sha256_checksum=sha,
        artisan_id=artisan_id,
        tradition_id=tradition_id,
        filename="video.mp4",
        mime_type="video/mp4",
        file_size_bytes=1048576,
    )

    resp = await ingestion_service.verify_and_complete_upload(req, artisan_security_context)

    assert resp.media_asset_id == asset_id
    assert resp.status == "REGISTERED"
    assert resp.is_duplicate is False
    assert resp.sha256_checksum == sha
    mock_storage_adapter.promote_staging_to_vault.assert_called_once()
    mock_evidence_repo.create_master_media.assert_called_once()


@pytest.mark.asyncio
async def test_verify_and_complete_upload_checksum_mismatch(
    ingestion_service: IngestionService,
    mock_storage_adapter: MagicMock,
    artisan_security_context: SecurityContext,
) -> None:
    """Verify upload completion fails closed when StorageAdapter detects checksum mismatch."""
    artisan_id = uuid.uuid4()
    tradition_id = uuid.uuid4()
    sha = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"

    mock_storage_adapter.head_object.return_value = StorageObjectMetadata(
        key="staging/artisan/video.mp4",
        content_length=1048576,
        content_type="video/mp4",
    )
    mock_storage_adapter.promote_staging_to_vault.side_effect = StorageIntegrityError(
        "Checksum mismatch promoting staging file"
    )

    upload_id = generate_upload_session_token(
        artisan_id=artisan_id,
        tradition_id=tradition_id,
        user_id=artisan_security_context.user_id,
        filename="video.mp4",
        mime_type="video/mp4",
        file_size_bytes=1048576,
        sha256_checksum=sha,
        staging_key="staging/artisan/video.mp4",
    )
    req = MediaUploadVerifyRequest(
        upload_id=upload_id,
        sha256_checksum=sha,
        artisan_id=artisan_id,
        tradition_id=tradition_id,
        filename="video.mp4",
        mime_type="video/mp4",
        file_size_bytes=1048576,
    )

    with pytest.raises(ValidationError) as exc:
        await ingestion_service.verify_and_complete_upload(req, artisan_security_context)
    assert exc.value.code == "CHECKSUM_MISMATCH"


@pytest.mark.asyncio
async def test_verify_missing_staging_object(
    ingestion_service: IngestionService,
    mock_storage_adapter: MagicMock,
    artisan_security_context: SecurityContext,
) -> None:
    """Verify upload completion fails if staging object does not exist."""
    mock_storage_adapter.head_object.return_value = None

    artisan_id = uuid.uuid4()
    tradition_id = uuid.uuid4()
    sha = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
    upload_id = generate_upload_session_token(
        artisan_id=artisan_id,
        tradition_id=tradition_id,
        user_id=artisan_security_context.user_id,
        filename="nonexistent.mp4",
        mime_type="video/mp4",
        file_size_bytes=1000,
        sha256_checksum=sha,
        staging_key="staging/artisan/nonexistent.mp4",
    )
    req = MediaUploadVerifyRequest(
        upload_id=upload_id,
        sha256_checksum=sha,
        artisan_id=artisan_id,
        tradition_id=tradition_id,
        filename="nonexistent.mp4",
        mime_type="video/mp4",
    )

    with pytest.raises(ValidationError) as exc:
        await ingestion_service.verify_and_complete_upload(req, artisan_security_context)
    assert exc.value.code == "STAGING_OBJECT_NOT_FOUND"


@pytest.mark.asyncio
async def test_direct_upload_success(
    ingestion_service: IngestionService,
    mock_craft_repo: MagicMock,
    mock_evidence_repo: MagicMock,
    mock_storage_adapter: MagicMock,
    artisan_security_context: SecurityContext,
) -> None:
    """Verify direct bounded upload writes to staging, promotes to vault, and registers DB asset."""
    artisan_id = uuid.uuid4()
    tradition_id = uuid.uuid4()
    asset_id = uuid.uuid4()
    content = b"fake video bytes for kalamkari"
    computed_sha = hashlib.sha256(content).hexdigest()

    mock_craft_repo.get_tradition.return_value = CraftTradition(
        id=tradition_id,
        name="Kalamkari",
        code="KALAMKARI",
    )
    mock_storage_adapter.promote_staging_to_vault.return_value = StorageObjectMetadata(
        key=f"master-vault/{artisan_id}/{computed_sha}.mp4",
        content_length=len(content),
        content_type="video/mp4",
    )
    mock_evidence_repo.create_master_media.return_value = MasterMediaAsset(
        id=asset_id,
        artisan_id=artisan_id,
        tradition_id=tradition_id,
        sha256_checksum=computed_sha,
        s3_key=f"master-vault/{artisan_id}/{computed_sha}.mp4",
        filename="kalamkari.mp4",
        mime_type="video/mp4",
        file_size_bytes=len(content),
        media_type=MediaType.VIDEO,
    )

    resp = await ingestion_service.direct_upload(
        artisan_id=artisan_id,
        tradition_id=tradition_id,
        filename="kalamkari.mp4",
        mime_type="video/mp4",
        content=content,
        context=artisan_security_context,
        sha256_checksum=computed_sha,
    )

    assert resp.media_asset_id == asset_id
    assert resp.status == "REGISTERED"
    assert resp.sha256_checksum == computed_sha
    mock_storage_adapter.put_object.assert_called_once()
    mock_storage_adapter.promote_staging_to_vault.assert_called_once()


@pytest.mark.asyncio
async def test_direct_upload_empty_content(
    ingestion_service: IngestionService,
    artisan_security_context: SecurityContext,
) -> None:
    """Verify direct upload rejects empty 0-byte content."""
    with pytest.raises(ValidationError) as exc:
        await ingestion_service.direct_upload(
            artisan_id=uuid.uuid4(),
            tradition_id=uuid.uuid4(),
            filename="empty.mp4",
            mime_type="video/mp4",
            content=b"",
            context=artisan_security_context,
        )
    assert exc.value.code == "EMPTY_MEDIA_OBJECT"


@pytest.mark.asyncio
async def test_get_media_asset_idor_protection(
    ingestion_service: IngestionService,
    mock_craft_repo: MagicMock,
    mock_evidence_repo: MagicMock,
    artisan_security_context: SecurityContext,
) -> None:
    """Verify an artisan cannot view assets owned by a different artisan profile."""
    owner_artisan_id = uuid.uuid4()
    caller_artisan_id = uuid.uuid4()
    asset_id = uuid.uuid4()

    mock_evidence_repo.get_master_media.return_value = MasterMediaAsset(
        id=asset_id,
        artisan_id=owner_artisan_id,
        tradition_id=uuid.uuid4(),
        sha256_checksum="e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
        s3_key="master-vault/owner/file.mp4",
        filename="file.mp4",
        mime_type="video/mp4",
        file_size_bytes=1000,
        media_type=MediaType.VIDEO,
    )
    mock_craft_repo.get_artisan_by_user_id.return_value = ArtisanProfile(
        id=caller_artisan_id,
        user_id=artisan_security_context.user_id,
        tradition_id=uuid.uuid4(),
        full_name="Caller Artisan",
    )

    with pytest.raises(AuthorizationError) as exc:
        await ingestion_service.get_media_asset(asset_id, artisan_security_context)
    assert exc.value.code == "ARTISAN_OWNERSHIP_MISMATCH"


@pytest.mark.asyncio
async def test_verify_rejects_raw_storage_keys(
    ingestion_service: IngestionService,
    artisan_security_context: SecurityContext,
) -> None:
    """Verify raw storage paths (staging/...) are strictly prohibited as upload session identifiers."""
    req = MediaUploadVerifyRequest(
        upload_id="staging/artisan/raw_file.mp4",
        sha256_checksum="e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
    )
    with pytest.raises(ValidationError) as exc:
        await ingestion_service.verify_and_complete_upload(req, artisan_security_context)
    assert exc.value.code == "INVALID_UPLOAD_SESSION"


@pytest.mark.asyncio
async def test_verify_rejects_tampered_token(
    ingestion_service: IngestionService,
    artisan_security_context: SecurityContext,
) -> None:
    """Verify upload verification fails closed if session token HMAC signature is tampered."""
    req = MediaUploadVerifyRequest(
        upload_id="upl_tampered_payload_data.invalid_signature",
        sha256_checksum="e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
    )
    with pytest.raises(ValidationError) as exc:
        await ingestion_service.verify_and_complete_upload(req, artisan_security_context)
    assert exc.value.code == "INVALID_UPLOAD_SESSION"


@pytest.mark.asyncio
async def test_verify_ownership_mismatch_denied(
    ingestion_service: IngestionService,
    artisan_security_context: SecurityContext,
) -> None:
    """Verify an artisan cannot verify an upload session initiated by a different user."""
    artisan_id = uuid.uuid4()
    tradition_id = uuid.uuid4()
    other_user_id = uuid.uuid4()
    sha = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
    token = generate_upload_session_token(
        artisan_id=artisan_id,
        tradition_id=tradition_id,
        user_id=other_user_id,
        filename="test.mp4",
        mime_type="video/mp4",
        file_size_bytes=1000,
        sha256_checksum=sha,
        staging_key="staging/artisan/test.mp4",
    )
    req = MediaUploadVerifyRequest(upload_id=token, sha256_checksum=sha)
    with pytest.raises(AuthorizationError) as exc:
        await ingestion_service.verify_and_complete_upload(req, artisan_security_context)
    assert exc.value.code == "UPLOAD_SESSION_OWNERSHIP_MISMATCH"


@pytest.mark.asyncio
async def test_get_media_asset_learner_requires_public_consent(
    ingestion_service: IngestionService,
    mock_evidence_repo: MagicMock,
    mock_consent_repo: MagicMock,
) -> None:
    """Verify learners cannot inspect metadata of restricted craft media without active public consent."""
    artisan_id = uuid.uuid4()
    asset_id = uuid.uuid4()
    mock_evidence_repo.get_master_media.return_value = MasterMediaAsset(
        id=asset_id,
        artisan_id=artisan_id,
        tradition_id=uuid.uuid4(),
        sha256_checksum="e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
        s3_key="master-vault/owner/file.mp4",
        filename="file.mp4",
        mime_type="video/mp4",
        file_size_bytes=1000,
        media_type=MediaType.VIDEO,
    )
    mock_consent_repo.list_active_deeds_for_artisan.return_value = []
    learner_context = SecurityContext(
        user_id=uuid.uuid4(),
        email="learner@thanjavur.in",
        username="learner_user",
        role=UserRole.LEARNER,
        scopes=["PUBLIC"],
    )
    with pytest.raises(AuthorizationError) as exc:
        await ingestion_service.get_media_asset(asset_id, learner_context)
    assert exc.value.code == "ACCESS_DENIED"


def test_signing_secret_insufficient_entropy_fails_closed() -> None:
    """Verify _get_signing_secret fails closed when secret has fewer than 32 characters."""
    from app.services.ingestion_service import _get_signing_secret

    with pytest.raises(RuntimeError) as exc:
        _get_signing_secret("too_short_secret")
    assert "insufficient entropy" in str(exc.value)


@pytest.mark.asyncio
async def test_verify_fails_closed_on_tampered_token_during_redis_outage(
    ingestion_service: IngestionService,
    artisan_security_context: SecurityContext,
    mock_redis: MagicMock,
) -> None:
    """Verify that even when Redis raises an exception or misses, tampered tokens fail closed."""
    # Simulate Redis connection failure / outage
    mock_redis.get.side_effect = ConnectionError("Redis connection refused")

    req = MediaUploadVerifyRequest(
        upload_id="upl_tampered_payload_bits.invalid_signature",
        sha256_checksum="e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
    )
    with pytest.raises(ValidationError) as exc:
        await ingestion_service.verify_and_complete_upload(req, artisan_security_context)
    assert exc.value.code == "INVALID_UPLOAD_SESSION"


@pytest.mark.asyncio
async def test_verify_fails_closed_on_expired_token_during_redis_outage(
    ingestion_service: IngestionService,
    artisan_security_context: SecurityContext,
    mock_redis: MagicMock,
) -> None:
    """Verify that even when Redis is down, an expired token fails closed."""
    mock_redis.get.side_effect = ConnectionError("Redis offline")

    # Generate an expired token (negative TTL)
    artisan_id = uuid.uuid4()
    tradition_id = uuid.uuid4()
    sha = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
    expired_token = generate_upload_session_token(
        artisan_id=artisan_id,
        tradition_id=tradition_id,
        user_id=artisan_security_context.user_id,
        filename="video.mp4",
        mime_type="video/mp4",
        file_size_bytes=1000,
        sha256_checksum=sha,
        staging_key="staging/artisan/video.mp4",
        ttl_seconds=-10,  # Expired 10 seconds ago
    )
    req = MediaUploadVerifyRequest(
        upload_id=expired_token,
        sha256_checksum=sha,
    )
    with pytest.raises(ValidationError) as exc:
        await ingestion_service.verify_and_complete_upload(req, artisan_security_context)
    assert exc.value.code == "UPLOAD_SESSION_EXPIRED"
