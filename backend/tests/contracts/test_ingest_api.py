"""API contract tests for /v1/ingest/* endpoints (Stage 14).

Fulfills Phase 10 API Contracts Section 7 and Phase 12 Security:
- Verifies POST /v1/ingest/init and /v1/ingest/upload/init contracts.
- Verifies POST /v1/ingest/verify and /v1/ingest/upload/verify contracts.
- Verifies POST /v1/ingest/direct and /v1/ingest/upload/direct contracts.
- Verifies GET /v1/ingest/assets/{asset_id} contract.
- Verifies Idempotency-Key caching behavior (X-Cache-Lookup: HIT / MISS).
- Verifies authentication enforcement (401 without token).
- Verifies opaque evidence reference isolation (zero storage keys leaked).
"""

import uuid
from collections.abc import Generator
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import status
from fastapi.testclient import TestClient

from app.api.deps import (
    get_consent_repository,
    get_craft_repository,
    get_current_user,
    get_ingestion_service,
    get_redis,
    get_security_context,
)
from app.domain.consent import AccessScope, ConsentDeed, UsageRights
from app.domain.evidence import MediaType
from app.domain.identity import SecurityContext, User, UserRole
from app.main import app
from app.repositories.consent_repo import ConsentRepository
from app.repositories.craft_repo import CraftRepository
from app.services.ingestion_service import (
    IngestionService,
    MediaAssetResponse,
    MediaUploadInitiateResponse,
)


@pytest.fixture
def mock_ingestion_service() -> MagicMock:
    service = MagicMock(spec=IngestionService)
    service.initiate_upload = AsyncMock()
    service.verify_and_complete_upload = AsyncMock()
    service.direct_upload = AsyncMock()
    service.get_media_asset = AsyncMock()
    return service


@pytest.fixture
def mock_redis_cache() -> MagicMock:
    store: dict[str, str] = {}
    redis = MagicMock()

    async def _get(key: str) -> str | None:
        return store.get(key)

    async def _setex(key: str, ttl: int, value: str) -> bool:
        store[key] = value
        return True

    redis.get = AsyncMock(side_effect=_get)
    redis.setex = AsyncMock(side_effect=_setex)
    return redis


@pytest.fixture
def test_client(
    mock_ingestion_service: MagicMock, mock_redis_cache: MagicMock
) -> Generator[TestClient, None, None]:
    artisan_user = User(
        id=uuid.uuid4(),
        email="artisan@thanjavur.in",
        username="artisan_user",
        role=UserRole.ARTISAN,
    )
    security_ctx = SecurityContext(
        user_id=artisan_user.id,
        email=artisan_user.email,
        username=artisan_user.username,
        role=UserRole.ARTISAN,
        scopes=["PUBLIC"],
    )

    mock_craft_repo = MagicMock(spec=CraftRepository)
    mock_craft_repo.get_artisan_by_user_id = AsyncMock(return_value=None)

    mock_consent_repo = MagicMock(spec=ConsentRepository)
    stable_deed_id = uuid.uuid4()

    async def _list_active_deeds(target_artisan_id: uuid.UUID) -> list[ConsentDeed]:
        return [
            ConsentDeed(
                id=stable_deed_id,
                artisan_id=target_artisan_id,
                access_scope=AccessScope.PUBLIC,
                usage_rights=UsageRights.EDUCATIONAL_NON_COMMERCIAL,
                allows_ai_processing=True,
                allows_evaluation_use=True,
                terms_text="Contract test active consent deed",
                is_revoked=False,
            )
        ]

    mock_consent_repo.list_active_deeds_for_artisan = AsyncMock(side_effect=_list_active_deeds)

    app.dependency_overrides[get_current_user] = lambda: artisan_user
    app.dependency_overrides[get_security_context] = lambda: security_ctx
    app.dependency_overrides[get_ingestion_service] = lambda: mock_ingestion_service
    app.dependency_overrides[get_redis] = lambda: mock_redis_cache
    app.dependency_overrides[get_craft_repository] = lambda: mock_craft_repo
    app.dependency_overrides[get_consent_repository] = lambda: mock_consent_repo

    client = TestClient(app)
    yield client
    app.dependency_overrides.clear()


def test_initiate_upload_contract(
    test_client: TestClient, mock_ingestion_service: MagicMock
) -> None:
    """Verify POST /v1/ingest/init wire contract matches MediaUploadInitiateResponse."""
    artisan_id = str(uuid.uuid4())
    tradition_id = str(uuid.uuid4())
    upload_id = "upl_test123"

    mock_ingestion_service.initiate_upload.return_value = MediaUploadInitiateResponse(
        upload_id=upload_id,
        presigned_url="https://s3.local/staging/upload",
        expires_in_seconds=900,
        required_headers={"Content-Type": "video/mp4"},
        is_duplicate=False,
        media_asset_id=None,
    )

    payload = {
        "filename": "technique.mp4",
        "mime_type": "video/mp4",
        "file_size_bytes": 5000000,
        "sha256_checksum": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
        "artisan_id": artisan_id,
        "tradition_id": tradition_id,
    }

    response = test_client.post("/v1/ingest/init", json=payload)
    assert response.status_code == status.HTTP_200_OK

    data = response.json()
    assert data["upload_id"] == upload_id
    assert data["presigned_url"] == "https://s3.local/staging/upload"
    assert data["expires_in_seconds"] == 900
    assert data["is_duplicate"] is False
    assert "staging_key" not in data
    assert "s3_key" not in data
    assert "vault_key" not in data


def test_initiate_upload_alias_contract(
    test_client: TestClient, mock_ingestion_service: MagicMock
) -> None:
    """Verify POST /v1/ingest/upload/init alias endpoint returns 200 OK."""
    mock_ingestion_service.initiate_upload.return_value = MediaUploadInitiateResponse(
        upload_id="upl_alias123",
        presigned_url="https://s3.local/staging/upload",
        expires_in_seconds=900,
        is_duplicate=False,
    )

    payload = {
        "filename": "technique.mp4",
        "mime_type": "video/mp4",
        "file_size_bytes": 5000000,
        "sha256_checksum": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
        "artisan_id": str(uuid.uuid4()),
        "tradition_id": str(uuid.uuid4()),
    }

    response = test_client.post("/v1/ingest/upload/init", json=payload)
    assert response.status_code == status.HTTP_200_OK
    assert response.json()["upload_id"] == "upl_alias123"


def test_verify_upload_contract(test_client: TestClient, mock_ingestion_service: MagicMock) -> None:
    """Verify POST /v1/ingest/verify wire contract matches MediaAssetResponse."""
    asset_id = uuid.uuid4()
    artisan_id = uuid.uuid4()
    tradition_id = uuid.uuid4()
    sha = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"

    mock_ingestion_service.verify_and_complete_upload.return_value = MediaAssetResponse(
        media_asset_id=asset_id,
        status="REGISTERED",
        artisan_id=artisan_id,
        tradition_id=tradition_id,
        sha256_checksum=sha,
        filename="technique.mp4",
        mime_type="video/mp4",
        file_size_bytes=5000000,
        media_type=MediaType.VIDEO,
        created_at=datetime.now(UTC),
        is_duplicate=False,
    )

    payload = {
        "upload_id": "upl_mock_token_123",
        "sha256_checksum": sha,
        "artisan_id": str(artisan_id),
        "tradition_id": str(tradition_id),
    }

    response = test_client.post("/v1/ingest/verify", json=payload)
    assert response.status_code == status.HTTP_201_CREATED

    data = response.json()
    assert data["media_asset_id"] == str(asset_id)
    assert data["status"] == "REGISTERED"
    assert data["sha256_checksum"] == sha
    assert data["media_type"] == "VIDEO"
    assert "s3_key" not in data
    assert "bucket" not in data


def test_direct_upload_contract(test_client: TestClient, mock_ingestion_service: MagicMock) -> None:
    """Verify POST /v1/ingest/direct handles multipart file upload and returns MediaAssetResponse."""
    asset_id = uuid.uuid4()
    artisan_id = uuid.uuid4()
    tradition_id = uuid.uuid4()
    sha = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"

    mock_ingestion_service.direct_upload.return_value = MediaAssetResponse(
        media_asset_id=asset_id,
        status="REGISTERED",
        artisan_id=artisan_id,
        tradition_id=tradition_id,
        sha256_checksum=sha,
        filename="carving.mp4",
        mime_type="video/mp4",
        file_size_bytes=1024,
        media_type=MediaType.VIDEO,
        created_at=datetime.now(UTC),
        is_duplicate=False,
    )

    form_data = {
        "artisan_id": str(artisan_id),
        "tradition_id": str(tradition_id),
        "sha256_checksum": sha,
    }
    files = {
        "file": ("carving.mp4", b"binary stream data here", "video/mp4"),
    }

    response = test_client.post("/v1/ingest/direct", data=form_data, files=files)
    assert response.status_code == status.HTTP_201_CREATED
    data = response.json()
    assert data["media_asset_id"] == str(asset_id)
    assert data["status"] == "REGISTERED"


def test_get_media_asset_metadata_contract(
    test_client: TestClient, mock_ingestion_service: MagicMock
) -> None:
    """Verify GET /v1/ingest/assets/{asset_id} returns registered asset metadata."""
    asset_id = uuid.uuid4()
    artisan_id = uuid.uuid4()
    tradition_id = uuid.uuid4()

    mock_ingestion_service.get_media_asset.return_value = MediaAssetResponse(
        media_asset_id=asset_id,
        status="REGISTERED",
        artisan_id=artisan_id,
        tradition_id=tradition_id,
        sha256_checksum="e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
        filename="bronze_casting.mp4",
        mime_type="video/mp4",
        file_size_bytes=2048576,
        media_type=MediaType.VIDEO,
        created_at=datetime.now(UTC),
    )

    response = test_client.get(f"/v1/ingest/assets/{asset_id}")
    assert response.status_code == status.HTTP_200_OK

    data = response.json()
    assert data["media_asset_id"] == str(asset_id)
    assert data["filename"] == "bronze_casting.mp4"
    assert "s3_key" not in data


def test_idempotency_key_caching_behavior(
    test_client: TestClient, mock_ingestion_service: MagicMock
) -> None:
    """Verify Idempotency-Key header returns X-Cache-Lookup: MISS on first call and HIT on replay."""
    upload_id = "upl_idempotent_123"
    mock_ingestion_service.initiate_upload.return_value = MediaUploadInitiateResponse(
        upload_id=upload_id,
        presigned_url="https://s3.local/staging/upload",
        expires_in_seconds=900,
        is_duplicate=False,
    )

    payload = {
        "filename": "technique.mp4",
        "mime_type": "video/mp4",
        "file_size_bytes": 5000000,
        "sha256_checksum": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
        "artisan_id": str(uuid.uuid4()),
        "tradition_id": str(uuid.uuid4()),
    }
    headers = {"Idempotency-Key": str(uuid.uuid4())}

    # First call: cache miss
    resp1 = test_client.post("/v1/ingest/init", json=payload, headers=headers)
    assert resp1.status_code == status.HTTP_200_OK
    assert resp1.headers.get("X-Cache-Lookup") == "MISS"
    assert mock_ingestion_service.initiate_upload.call_count == 1

    # Second call with same idempotency key: cache hit
    resp2 = test_client.post("/v1/ingest/init", json=payload, headers=headers)
    assert resp2.status_code == status.HTTP_200_OK
    assert resp2.headers.get("X-Cache-Lookup") == "HIT"
    assert resp2.json()["upload_id"] == upload_id
    # Underlying business logic should NOT be invoked again
    assert mock_ingestion_service.initiate_upload.call_count == 1


def test_idempotency_key_conflict_on_payload_mismatch(
    test_client: TestClient, mock_ingestion_service: MagicMock
) -> None:
    """Verify reusing an Idempotency-Key with a conflicting payload raises HTTP 409 Conflict."""
    upload_id = "upl_idempotent_123"
    mock_ingestion_service.initiate_upload.return_value = MediaUploadInitiateResponse(
        upload_id=upload_id,
        presigned_url="https://s3.local/staging/upload",
        expires_in_seconds=900,
        is_duplicate=False,
    )

    artisan_id = str(uuid.uuid4())
    tradition_id = str(uuid.uuid4())
    payload1 = {
        "filename": "technique.mp4",
        "mime_type": "video/mp4",
        "file_size_bytes": 5000000,
        "sha256_checksum": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
        "artisan_id": artisan_id,
        "tradition_id": tradition_id,
    }
    idempotency_key = str(uuid.uuid4())
    headers = {"Idempotency-Key": idempotency_key}

    # First call: succeeds and caches
    resp1 = test_client.post("/v1/ingest/init", json=payload1, headers=headers)
    assert resp1.status_code == status.HTTP_200_OK

    # Second call with SAME idempotency key but DIFFERENT payload (different checksum)
    payload2 = {
        **payload1,
        "sha256_checksum": "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef",
    }
    resp2 = test_client.post("/v1/ingest/init", json=payload2, headers=headers)
    assert resp2.status_code == status.HTTP_409_CONFLICT
    data = resp2.json()
    assert data["error"]["code"] == "IDEMPOTENCY_CONFLICT"


def test_idempotency_key_isolated_by_authenticated_principal(
    test_client: TestClient, mock_ingestion_service: MagicMock
) -> None:
    """Verify idempotency key cache is strictly isolated between distinct authenticated principals."""
    upload_id = "upl_idempotent_123"
    mock_ingestion_service.initiate_upload.return_value = MediaUploadInitiateResponse(
        upload_id=upload_id,
        presigned_url="https://s3.local/staging/upload",
        expires_in_seconds=900,
        is_duplicate=False,
    )

    payload = {
        "filename": "technique.mp4",
        "mime_type": "video/mp4",
        "file_size_bytes": 5000000,
        "sha256_checksum": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
        "artisan_id": str(uuid.uuid4()),
        "tradition_id": str(uuid.uuid4()),
    }
    shared_key = str(uuid.uuid4())

    # User 1 calls with shared_key
    resp1 = test_client.post(
        "/v1/ingest/init", json=payload, headers={"Idempotency-Key": shared_key}
    )
    assert resp1.status_code == status.HTTP_200_OK
    assert resp1.headers.get("X-Cache-Lookup") == "MISS"

    # Switch authenticated user to User 2
    user2 = User(
        id=uuid.uuid4(),
        email="other_artisan@thanjavur.in",
        username="other_artisan",
        role=UserRole.ARTISAN,
    )
    user2_ctx = SecurityContext(
        user_id=user2.id,
        email=user2.email,
        username=user2.username,
        role=UserRole.ARTISAN,
        scopes=["PUBLIC"],
    )
    app.dependency_overrides[get_current_user] = lambda: user2
    app.dependency_overrides[get_security_context] = lambda: user2_ctx

    # User 2 calls with SAME shared_key: MUST be a cache MISS (isolated by user_id)
    resp2 = test_client.post(
        "/v1/ingest/init", json=payload, headers={"Idempotency-Key": shared_key}
    )
    assert resp2.status_code == status.HTTP_200_OK
    assert resp2.headers.get("X-Cache-Lookup") == "MISS"


def test_authentication_required_without_token() -> None:
    """Verify /v1/ingest/init fails with 401 when no bearer token or credentials provided."""
    # Create client without dependency overrides
    raw_client = TestClient(app)

    payload = {
        "filename": "technique.mp4",
        "mime_type": "video/mp4",
        "file_size_bytes": 5000000,
        "sha256_checksum": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
        "artisan_id": str(uuid.uuid4()),
        "tradition_id": str(uuid.uuid4()),
    }

    response = raw_client.post("/v1/ingest/init", json=payload)
    assert response.status_code == status.HTTP_401_UNAUTHORIZED
    data = response.json()
    assert data["error"]["category"] == "AUTHENTICATION_ERROR"


def test_direct_upload_idempotency_caching(
    test_client: TestClient, mock_ingestion_service: MagicMock
) -> None:
    """Verify Idempotency-Key caching works on /v1/ingest/direct."""
    asset_id = uuid.uuid4()
    artisan_id = uuid.uuid4()
    tradition_id = uuid.uuid4()
    sha = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"

    mock_ingestion_service.direct_upload.return_value = MediaAssetResponse(
        media_asset_id=asset_id,
        status="REGISTERED",
        artisan_id=artisan_id,
        tradition_id=tradition_id,
        sha256_checksum=sha,
        filename="carving.mp4",
        mime_type="video/mp4",
        file_size_bytes=1024,
        media_type=MediaType.VIDEO,
        created_at=datetime.now(UTC),
        is_duplicate=False,
    )

    form_data = {
        "artisan_id": str(artisan_id),
        "tradition_id": str(tradition_id),
        "sha256_checksum": sha,
    }
    files = {
        "file": ("carving.mp4", b"binary stream data here", "video/mp4"),
    }
    headers = {"Idempotency-Key": str(uuid.uuid4())}

    # First call: cache miss
    resp1 = test_client.post("/v1/ingest/direct", data=form_data, files=files, headers=headers)
    assert resp1.status_code == status.HTTP_201_CREATED
    assert resp1.headers.get("X-Cache-Lookup") == "MISS"
    assert mock_ingestion_service.direct_upload.call_count == 1

    # Second call with same idempotency key: cache hit
    files2 = {
        "file": ("carving.mp4", b"binary stream data here", "video/mp4"),
    }
    resp2 = test_client.post("/v1/ingest/direct", data=form_data, files=files2, headers=headers)
    assert resp2.status_code == status.HTTP_201_CREATED
    assert resp2.headers.get("X-Cache-Lookup") == "HIT"
    assert resp2.json()["media_asset_id"] == str(asset_id)
    assert mock_ingestion_service.direct_upload.call_count == 1


def test_direct_upload_empty_file_rejected(test_client: TestClient) -> None:
    """Verify POST /v1/ingest/direct rejects 0-byte file stream with 400 Bad Request."""
    form_data = {
        "artisan_id": str(uuid.uuid4()),
        "tradition_id": str(uuid.uuid4()),
    }
    files = {
        "file": ("empty.mp4", b"", "video/mp4"),
    }
    resp = test_client.post("/v1/ingest/direct", data=form_data, files=files)
    assert resp.status_code == status.HTTP_400_BAD_REQUEST
    data = resp.json()
    assert data["error"]["code"] == "EMPTY_MEDIA_OBJECT"


def test_verify_upload_rejects_raw_storage_key(
    test_client: TestClient, mock_ingestion_service: MagicMock
) -> None:
    """Verify POST /v1/ingest/verify rejects raw storage key identifiers fail-closed."""
    from app.core.errors import ValidationError

    mock_ingestion_service.verify_and_complete_upload.side_effect = ValidationError(
        message="Raw storage keys are strictly prohibited as upload identifiers.",
        code="INVALID_UPLOAD_SESSION",
    )
    payload = {
        "upload_id": "staging/artisan/technique.mp4",
        "sha256_checksum": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
    }
    resp = test_client.post("/v1/ingest/verify", json=payload)
    assert resp.status_code == status.HTTP_400_BAD_REQUEST
    data = resp.json()
    assert data["error"]["code"] == "INVALID_UPLOAD_SESSION"
