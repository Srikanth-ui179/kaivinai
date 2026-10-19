"""API contract tests for /v1/media/evidence/*, /v1/ingest/dispatch, and /v1/jobs/* (Stage 25).

Fulfills Phase 10 API Contracts Section 7, 8, 9, 16 & 26:
- POST /v1/ingest/dispatch: Asynchronous pipeline dispatch with ownership and consent checks.
- POST /v1/media/evidence/resolve (and /v1/ingest/evidence/resolve alias): Opaque evidence stream resolution.
- GET /v1/jobs/{job_id}: Standardized asynchronous job lifecycle querying.
- Invariants:
  1. Zero S3 storage keys leaked across public wire contracts.
  2. Consent revocation and missing AI processing permissions fail closed (403 Forbidden).
  3. Delivery rights strictly attached to stream responses (download_allowed=False).
"""

import json
import uuid
from collections.abc import Generator
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import status
from fastapi.testclient import TestClient

from app.adapters.storage.base import PresignedUrlResult, StorageAdapter
from app.adapters.storage.evidence_token import generate_evidence_token
from app.api.deps import (
    get_consent_repository,
    get_craft_repository,
    get_current_user,
    get_evidence_repository,
    get_ingestion_service,
    get_policy_service,
    get_redis,
    get_security_context,
    get_storage_adapter,
)
from app.core.config import Settings
from app.domain.consent import AccessScope, ConsentDeed, UsageRights
from app.domain.evidence import MasterMediaAsset, MediaType
from app.domain.identity import SecurityContext, User, UserRole
from app.main import app
from app.repositories.consent_repo import ConsentRepository
from app.repositories.craft_repo import CraftRepository
from app.repositories.evidence_repo import EvidenceRepository
from app.services.ingestion_service import IngestionService
from app.services.policy_service import PolicyService


@pytest.fixture
def mock_evidence_repo() -> MagicMock:
    repo = MagicMock(spec=EvidenceRepository)
    repo.get_master_media = AsyncMock()
    repo.get_segment = AsyncMock()
    repo.get_keyframe = AsyncMock()
    return repo


@pytest.fixture
def mock_consent_repo() -> MagicMock:
    repo = MagicMock(spec=ConsentRepository)
    repo.list_deeds_for_media = AsyncMock()
    repo.list_active_deeds_for_artisan = AsyncMock()
    return repo


@pytest.fixture
def mock_craft_repo() -> MagicMock:
    repo = MagicMock(spec=CraftRepository)
    repo.get_artisan_by_user_id = AsyncMock(return_value=None)
    return repo


@pytest.fixture
def mock_storage_adapter() -> MagicMock:
    adapter = MagicMock(spec=StorageAdapter)
    adapter.generate_presigned_get_url.return_value = PresignedUrlResult(
        url="https://vault.kaivinai.org/signed/stream?sig=abc123xyz",
        expires_in_seconds=300,
        http_method="GET",
    )
    return adapter


@pytest.fixture
def mock_policy_service() -> MagicMock:
    service = MagicMock(spec=PolicyService)
    decision = MagicMock()
    decision.allowed = True
    service.evaluate_contextual_policy.return_value = decision
    return service


@pytest.fixture
def mock_ingestion_service() -> MagicMock:
    service = MagicMock(spec=IngestionService)
    service._dispatch_media_ingestion_task = MagicMock(return_value="celery_task_123")
    return service


@pytest.fixture
def mock_redis() -> MagicMock:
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
def artisan_user() -> User:
    return User(
        id=uuid.uuid4(),
        email="master_artisan@kaivinai.org",
        username="master_artisan",
        role=UserRole.ARTISAN,
        is_active=True,
    )


@pytest.fixture
def artisan_context(artisan_user: User) -> SecurityContext:
    return SecurityContext(
        user_id=artisan_user.id,
        email=artisan_user.email,
        username=artisan_user.username,
        role=artisan_user.role,
        is_active=True,
    )


@pytest.fixture
def client(
    mock_evidence_repo: MagicMock,
    mock_consent_repo: MagicMock,
    mock_craft_repo: MagicMock,
    mock_storage_adapter: MagicMock,
    mock_policy_service: MagicMock,
    mock_ingestion_service: MagicMock,
    mock_redis: MagicMock,
    artisan_user: User,
    artisan_context: SecurityContext,
) -> Generator[TestClient, None, None]:
    app.dependency_overrides[get_evidence_repository] = lambda: mock_evidence_repo
    app.dependency_overrides[get_consent_repository] = lambda: mock_consent_repo
    app.dependency_overrides[get_craft_repository] = lambda: mock_craft_repo
    app.dependency_overrides[get_storage_adapter] = lambda: mock_storage_adapter
    app.dependency_overrides[get_policy_service] = lambda: mock_policy_service
    app.dependency_overrides[get_ingestion_service] = lambda: mock_ingestion_service
    app.dependency_overrides[get_redis] = lambda: mock_redis
    app.dependency_overrides[get_current_user] = lambda: artisan_user
    app.dependency_overrides[get_security_context] = lambda: artisan_context

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()


def _make_sample_media(artisan_id: uuid.UUID) -> MasterMediaAsset:
    return MasterMediaAsset(
        id=uuid.uuid4(),
        artisan_id=artisan_id,
        tradition_id=uuid.uuid4(),
        sha256_checksum="a" * 64,
        s3_key="vault/artisans/art_01/raw_video.mp4",
        filename="kalamkari_demo.mp4",
        mime_type="video/mp4",
        file_size_bytes=1024 * 1024 * 50,
        media_type=MediaType.VIDEO,
        duration_ms=60000,
    )


def _make_sample_consent(
    artisan_id: uuid.UUID, media_id: uuid.UUID, allows_ai: bool = True
) -> ConsentDeed:
    return ConsentDeed(
        id=uuid.uuid4(),
        artisan_id=artisan_id,
        media_asset_id=media_id,
        access_scope=AccessScope.PUBLIC,
        usage_rights=UsageRights.EDUCATIONAL_NON_COMMERCIAL,
        allows_ai_processing=allows_ai,
        is_revoked=False,
    )


class TestEvidenceAndJobsAPIContracts:
    """Validate HTTP wire behavior for evidence resolution, ingestion dispatch, and jobs."""

    def test_dispatch_ingestion_success(
        self,
        client: TestClient,
        mock_evidence_repo: MagicMock,
        mock_consent_repo: MagicMock,
        artisan_user: User,
    ) -> None:
        """POST /v1/ingest/dispatch returns 202 Accepted with IngestionJobResponse."""
        media = _make_sample_media(artisan_user.id)
        consent = _make_sample_consent(artisan_user.id, media.id, allows_ai=True)

        mock_evidence_repo.get_master_media.return_value = media
        mock_consent_repo.list_deeds_for_media.return_value = [consent]

        payload = {
            "media_asset_id": str(media.id),
            "pipeline_version": "pipe_v2.0",
        }
        resp = client.post("/v1/ingest/dispatch", json=payload)
        assert resp.status_code == status.HTTP_202_ACCEPTED

        data = resp.json()
        assert data["job_id"].startswith("job_")
        assert data["ingestion_run_id"].startswith("run_")
        assert data["media_asset_id"] == str(media.id)
        assert data["status"] == "ENQUEUED"

    def test_dispatch_ingestion_denied_without_ai_consent(
        self,
        client: TestClient,
        mock_evidence_repo: MagicMock,
        mock_consent_repo: MagicMock,
        artisan_user: User,
    ) -> None:
        """POST /v1/ingest/dispatch returns 403 when consent disallows AI processing."""
        media = _make_sample_media(artisan_user.id)
        consent = _make_sample_consent(artisan_user.id, media.id, allows_ai=False)

        mock_evidence_repo.get_master_media.return_value = media
        mock_consent_repo.list_deeds_for_media.return_value = [consent]

        payload = {
            "media_asset_id": str(media.id),
            "pipeline_version": "pipe_v2.0",
        }
        resp = client.post("/v1/ingest/dispatch", json=payload)
        assert resp.status_code == status.HTTP_403_FORBIDDEN
        assert resp.json()["error"]["code"] == "CONSENT_USAGE_RESTRICTION"

    def test_dispatch_ingestion_denied_for_other_artisan_media(
        self,
        client: TestClient,
        mock_evidence_repo: MagicMock,
    ) -> None:
        """POST /v1/ingest/dispatch returns 403 when artisan attempts to dispatch another's media."""
        other_artisan_id = uuid.uuid4()
        media = _make_sample_media(other_artisan_id)
        mock_evidence_repo.get_master_media.return_value = media

        payload = {
            "media_asset_id": str(media.id),
            "pipeline_version": "pipe_v2.0",
        }
        resp = client.post("/v1/ingest/dispatch", json=payload)
        assert resp.status_code == status.HTTP_403_FORBIDDEN
        assert resp.json()["error"]["code"] == "MEDIA_OWNERSHIP_VIOLATION"

    def test_resolve_evidence_stream_canonical_media_route(
        self,
        client: TestClient,
        mock_evidence_repo: MagicMock,
        mock_consent_repo: MagicMock,
        artisan_user: User,
    ) -> None:
        """POST /v1/media/evidence/resolve returns EvidenceStreamResponse with delivery rights."""
        media = _make_sample_media(artisan_user.id)
        consent = _make_sample_consent(artisan_user.id, media.id, allows_ai=True)

        token = generate_evidence_token(master_media_id=media.id)
        mock_evidence_repo.get_master_media.return_value = media
        mock_consent_repo.list_deeds_for_media.return_value = [consent]

        payload = {"evidence_ref": token}
        resp = client.post("/v1/media/evidence/resolve", json=payload)
        assert resp.status_code == status.HTTP_200_OK

        data = resp.json()
        assert data["evidence_ref"] == token
        assert "presigned_url" in data
        assert data["delivery_rights"]["download_allowed"] is False
        assert data["delivery_rights"]["in_browser_stream_only"] is True

        # Invariant: No raw S3 keys leaked in response
        assert "s3://" not in str(data)
        assert media.s3_key not in str(data)

    def test_resolve_evidence_stream_uncontracted_ingest_route_returns_404(
        self,
        client: TestClient,
    ) -> None:
        """POST /v1/ingest/evidence/resolve is unmounted and returns 404 (only /v1/media/evidence/resolve is canonical)."""
        resp = client.post("/v1/ingest/evidence/resolve", json={"evidence_ref": "ev_ref_123"})
        assert resp.status_code == status.HTTP_404_NOT_FOUND

    def test_resolve_evidence_stream_storage_unconfigured_fails_closed_503(
        self,
        client: TestClient,
        mock_evidence_repo: MagicMock,
        mock_consent_repo: MagicMock,
        artisan_user: User,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """POST /v1/media/evidence/resolve returns HTTP 503 when storage is unconfigured."""
        media = _make_sample_media(artisan_user.id)
        consent = _make_sample_consent(artisan_user.id, media.id, allows_ai=True)
        token = generate_evidence_token(master_media_id=media.id)

        mock_evidence_repo.get_master_media.return_value = media
        mock_consent_repo.list_deeds_for_media.return_value = [consent]

        unconfigured_settings = Settings(
            ENVIRONMENT="production",
            SECRET_KEY="production-secure-random-token-32-chars-long",
            DATABASE_URL="postgresql+asyncpg://prod_user:strong_pass@aws-0-ap-southeast-1.pooler.supabase.com:5432/postgres",
            REDIS_URL="rediss://default:token@host:6379",
            S3_ACCESS_KEY_ID=None,
            S3_SECRET_ACCESS_KEY=None,
        )
        monkeypatch.setattr("app.api.deps.get_settings", lambda: unconfigured_settings)

        # Remove the fixture override for get_storage_adapter so real dependency runs
        app.dependency_overrides.pop(get_storage_adapter, None)

        payload = {"evidence_ref": token}
        resp = client.post("/v1/media/evidence/resolve", json=payload)
        assert resp.status_code == status.HTTP_503_SERVICE_UNAVAILABLE

        err = resp.json()["error"]
        assert err["code"] == "STORAGE_NOT_CONFIGURED"
        assert err["category"] == "SERVICE_UNAVAILABLE"
        assert err["http_status"] == 503
        assert "Object storage vault is not configured" in err["message"]

    def test_resolve_evidence_stream_unauthenticated_fails_with_401_first(
        self,
        client: TestClient,
    ) -> None:
        """POST /v1/media/evidence/resolve preserves auth boundary even without storage."""
        # Remove auth overrides
        app.dependency_overrides.pop(get_current_user, None)
        app.dependency_overrides.pop(get_security_context, None)
        app.dependency_overrides.pop(get_storage_adapter, None)

        resp = client.post("/v1/media/evidence/resolve", json={"evidence_ref": "any_ref"})
        assert resp.status_code == status.HTTP_401_UNAUTHORIZED
        assert resp.json()["error"]["code"] == "AUTHENTICATION_REQUIRED"

    def test_dispatch_ingestion_storage_unconfigured_fails_closed_503(
        self,
        client: TestClient,
        mock_evidence_repo: MagicMock,
        mock_consent_repo: MagicMock,
        artisan_user: User,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """POST /v1/ingest/dispatch returns HTTP 503 when storage adapter is unconfigured."""
        media = _make_sample_media(artisan_user.id)
        consent = _make_sample_consent(artisan_user.id, media.id, allows_ai=True)
        mock_evidence_repo.get_master_media.return_value = media
        mock_consent_repo.list_deeds_for_media.return_value = [consent]

        unconfigured_settings = Settings(
            ENVIRONMENT="production",
            SECRET_KEY="production-secure-random-token-32-chars-long",
            DATABASE_URL="postgresql+asyncpg://prod_user:strong_pass@aws-0-ap-southeast-1.pooler.supabase.com:5432/postgres",
            REDIS_URL="rediss://default:token@host:6379",
            S3_ACCESS_KEY_ID=None,
            S3_SECRET_ACCESS_KEY=None,
        )
        monkeypatch.setattr("app.api.deps.get_settings", lambda: unconfigured_settings)

        # Remove ingestion_service and storage_adapter overrides so real dependency chain runs
        app.dependency_overrides.pop(get_ingestion_service, None)
        app.dependency_overrides.pop(get_storage_adapter, None)

        payload = {
            "media_asset_id": str(media.id),
            "pipeline_version": "pipe_v2.0",
        }
        resp = client.post("/v1/ingest/dispatch", json=payload)
        assert resp.status_code == status.HTTP_503_SERVICE_UNAVAILABLE

        err = resp.json()["error"]
        assert err["code"] == "STORAGE_NOT_CONFIGURED"
        assert err["category"] == "SERVICE_UNAVAILABLE"
        assert err["http_status"] == 503

    def test_get_job_progress_success(
        self,
        client: TestClient,
        mock_redis: MagicMock,
    ) -> None:
        """GET /v1/jobs/{job_id} returns 200 with AsyncJobResponse."""
        job_id = f"job_{uuid.uuid4()}"
        cached_job = {
            "job_id": job_id,
            "job_type": "MEDIA_INGESTION",
            "status": "IN_PROGRESS",
            "created_at": datetime.now(UTC).isoformat(),
            "started_at": datetime.now(UTC).isoformat(),
            "completed_at": None,
            "progress": {
                "current_stage": "ASR_TRANSCRIPTION",
                "completed_units": 2,
                "total_units": 4,
                "stage_message": "Transcribing vernacular audio",
            },
            "result_reference": None,
            "error_detail": None,
            "correlation_id": "corr_test123",
        }
        mock_redis.get.side_effect = None
        mock_redis.get.return_value = json.dumps(cached_job)

        resp = client.get(f"/v1/jobs/{job_id}")
        assert resp.status_code == status.HTTP_200_OK

        data = resp.json()
        assert data["job_id"] == job_id
        assert data["status"] == "IN_PROGRESS"
        assert data["progress"]["current_stage"] == "ASR_TRANSCRIPTION"

    def test_get_job_progress_not_found(
        self,
        client: TestClient,
        mock_redis: MagicMock,
    ) -> None:
        """GET /v1/jobs/{job_id} returns 404 when job is not known."""
        mock_redis.get.return_value = None

        resp = client.get(f"/v1/jobs/job_nonexistent_{uuid.uuid4()}")
        assert resp.status_code == status.HTTP_404_NOT_FOUND
        assert resp.json()["error"]["code"] == "JOB_NOT_FOUND"

    def test_get_job_progress_failed_with_safe_error_detail(
        self,
        client: TestClient,
        mock_redis: MagicMock,
    ) -> None:
        """GET /v1/jobs/{job_id} returns 200 with status=FAILED and safe error details."""
        job_id = f"job_{uuid.uuid4()}"
        cached_job = {
            "job_id": job_id,
            "job_type": "MEDIA_INGESTION",
            "status": "FAILED",
            "created_at": datetime.now(UTC).isoformat(),
            "started_at": datetime.now(UTC).isoformat(),
            "completed_at": datetime.now(UTC).isoformat(),
            "progress": {
                "current_stage": "ASR_TRANSCRIPTION",
                "completed_units": 1,
                "total_units": 4,
                "stage_message": "Audio format unrecoverable",
            },
            "result_reference": None,
            "error_detail": {
                "code": "MEDIA_PROCESSING_FAILED",
                "message": "Audio segment could not be processed.",
                "category": "INTERNAL",
                "http_status": 500,
                "correlation_id": "corr_fail123",
            },
            "correlation_id": "corr_fail123",
        }
        mock_redis.get.side_effect = None
        mock_redis.get.return_value = json.dumps(cached_job)

        resp = client.get(f"/v1/jobs/{job_id}")
        assert resp.status_code == status.HTTP_200_OK

        data = resp.json()
        assert data["job_id"] == job_id
        assert data["status"] == "FAILED"
        assert data["error_detail"] is not None
        assert data["error_detail"]["code"] == "MEDIA_PROCESSING_FAILED"
        # Invariant: No raw exceptions, paths, or secrets in error detail
        assert "Traceback" not in str(data)
        assert "s3://" not in str(data)
