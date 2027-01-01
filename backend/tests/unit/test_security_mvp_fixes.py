"""Targeted security regression tests for MVP revival fixes (Agent 1).

Covers:
1. Google OAuth mock/test bypass strictly gated to development/test environments;
   staging and production fail closed with AuthenticationError.
2. Google OAuth newly provisioned users default to UserRole.LEARNER and do NOT
   receive an auto-provisioned ArtisanProfile. Existing ARTISAN users still do.
3. Direct media upload (/v1/ingest/direct) never silently auto-creates consent deeds;
   requires an explicit active deed or an existing active unrevoked deed on file.
4. Direct media upload enforces revoked/unauthorized/missing explicit consent deed checks.
5. Direct media upload does not allow LEARNER callers without an existing ArtisanProfile
   to auto-provision one.
"""

import uuid
from collections.abc import Generator
from datetime import UTC, datetime
from typing import Any, cast
from unittest.mock import AsyncMock, MagicMock, patch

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
from app.core.config import Settings
from app.core.errors import AuthenticationError
from app.domain.consent import AccessScope, ConsentDeed, UsageRights
from app.domain.craft import ArtisanProfile
from app.domain.evidence import MediaType
from app.domain.identity import SecurityContext, User, UserRole
from app.main import app
from app.repositories.consent_repo import ConsentRepository
from app.repositories.craft_repo import CraftRepository
from app.repositories.user_repo import UserRepository
from app.services.auth_service import AuthService
from app.services.ingestion_service import IngestionService, MediaAssetResponse


class InMemoryUserRepo:
    """Minimal in-memory UserRepository fake for isolated AuthService unit tests."""

    def __init__(self) -> None:
        self.users: dict[uuid.UUID, User] = {}
        self.passwords: dict[uuid.UUID, str] = {}

    async def create_user(
        self,
        email: str,
        username: str,
        hashed_password: str,
        role: UserRole = UserRole.LEARNER,
        is_active: bool = True,
        user_id: uuid.UUID | None = None,
    ) -> User:
        uid = user_id or uuid.uuid4()
        user = User(
            id=uid,
            email=email,
            username=username,
            role=role,
            is_active=is_active,
        )
        self.users[uid] = user
        self.passwords[uid] = hashed_password
        return user

    async def get_user_by_email(self, email: str) -> User | None:
        return next((u for u in self.users.values() if u.email.lower() == email.lower()), None)

    async def get_user_by_username(self, username: str) -> User | None:
        return next((u for u in self.users.values() if u.username == username), None)


def _make_settings(environment: str, google_client_id: str | None = None) -> Settings:
    if environment in ("staging", "production"):
        return Settings(
            _env_file=None,  # type: ignore[call-arg]
            ENVIRONMENT=cast(Any, environment),
            SECRET_KEY="s" * 40,
            DATABASE_URL="postgresql+asyncpg://appuser:strongpass@db.internal:5432/kaivinai",
            GOOGLE_CLIENT_ID=google_client_id,
            GOOGLE_CLIENT_SECRET="secret" if google_client_id else None,
            S3_ACCESS_KEY_ID="non-default-key",
            S3_SECRET_ACCESS_KEY="non-default-secret",
        )
    return Settings(
        _env_file=None,  # type: ignore[call-arg]
        ENVIRONMENT=cast(Any, environment),
        SECRET_KEY="t" * 40,
        GOOGLE_CLIENT_ID=google_client_id,
    )


def _make_craft_repo_mock() -> MagicMock:
    repo = MagicMock(spec=CraftRepository)
    repo.get_artisan_by_user_id = AsyncMock(return_value=None)
    repo.list_traditions = AsyncMock(return_value=[])
    repo.create_artisan = AsyncMock(
        side_effect=lambda **kwargs: ArtisanProfile(
            id=uuid.uuid4(),
            tradition_id=kwargs["tradition_id"],
            user_id=kwargs.get("user_id"),
            full_name=kwargs["full_name"],
            biography=kwargs.get("biography"),
        )
    )
    return repo


# =============================================================================
# 1. Google OAuth Mock/Test Bypass Hardening
# =============================================================================


@pytest.mark.asyncio
@pytest.mark.parametrize("environment", ["staging", "production"])
@pytest.mark.parametrize("prefix", ["mock_", "test_"])
@pytest.mark.parametrize("field", ["code", "credential"])
@pytest.mark.parametrize("client_id", [None, "configured-google-client-id"])
async def test_google_oauth_rejects_mock_and_test_tokens_in_deployed_envs(
    environment: str,
    prefix: str,
    field: str,
    client_id: str | None,
) -> None:
    """Staging and production MUST reject mock_/test_ OAuth codes and credentials fail-closed."""
    settings = _make_settings(environment=environment, google_client_id=client_id)
    user_repo = InMemoryUserRepo()
    craft_repo = _make_craft_repo_mock()

    with patch("app.services.auth_service.get_settings", return_value=settings):
        service = AuthService(
            user_repo=cast(UserRepository, user_repo),
            redis_client=MagicMock(),
            allow_in_memory_fallback=False,
            craft_repo=craft_repo,
        )
        kwargs = {field: f"{prefix}admin_account"}
        with patch("app.services.auth_service.httpx.AsyncClient") as mock_http:
            with pytest.raises(AuthenticationError) as exc_info:
                await service.authenticate_google(**kwargs)
            assert exc_info.value.code == "INVALID_GOOGLE_CREDENTIAL"
            mock_http.assert_not_called()

    assert len(user_repo.users) == 0
    craft_repo.create_artisan.assert_not_called()


# =============================================================================
# 2. Google OAuth Default Role & ArtisanProfile Provisioning
# =============================================================================


@pytest.mark.asyncio
@pytest.mark.parametrize("environment", ["development", "test"])
async def test_google_oauth_mock_allowed_in_dev_test_and_defaults_to_learner(
    environment: str,
) -> None:
    """Dev/test still accept mock_ codes, assigning LEARNER and skipping ArtisanProfile minting."""
    settings = _make_settings(environment=environment, google_client_id=None)
    user_repo = InMemoryUserRepo()
    craft_repo = _make_craft_repo_mock()

    with patch("app.services.auth_service.get_settings", return_value=settings):
        service = AuthService(
            user_repo=cast(UserRepository, user_repo),
            redis_client=None,
            allow_in_memory_fallback=True,
            craft_repo=craft_repo,
        )
        user = await service.authenticate_google(code="mock_new_learner")

    assert user.role == UserRole.LEARNER
    assert user.email == "new_learner@gmail.com"
    craft_repo.create_artisan.assert_not_called()


@pytest.mark.asyncio
async def test_google_oauth_existing_artisan_ensures_profile() -> None:
    """Existing ARTISAN signing in via Google keeps ARTISAN role and gets ArtisanProfile ensured."""
    settings = _make_settings(environment="test", google_client_id=None)
    user_repo = InMemoryUserRepo()
    craft_repo = _make_craft_repo_mock()
    existing = await user_repo.create_user(
        email="master@gmail.com",
        username="master_artisan",
        hashed_password="hashed_value",
        role=UserRole.ARTISAN,
        is_active=True,
    )

    with patch("app.services.auth_service.get_settings", return_value=settings):
        service = AuthService(
            user_repo=cast(UserRepository, user_repo),
            redis_client=None,
            allow_in_memory_fallback=True,
            craft_repo=craft_repo,
        )
        user = await service.authenticate_google(code="mock_master@gmail.com")

    assert user.id == existing.id
    assert user.role == UserRole.ARTISAN
    craft_repo.create_artisan.assert_awaited_once()


# =============================================================================
# 3. Direct Media Upload Consent & ArtisanProfile Security Controls
# =============================================================================


def _make_media_response(artisan_id: uuid.UUID, tradition_id: uuid.UUID) -> MediaAssetResponse:
    return MediaAssetResponse(
        media_asset_id=uuid.uuid4(),
        status="REGISTERED",
        artisan_id=artisan_id,
        tradition_id=tradition_id,
        sha256_checksum="a" * 64,
        filename="loom.mp4",
        mime_type="video/mp4",
        file_size_bytes=12,
        media_type=MediaType.VIDEO,
        created_at=datetime.now(UTC),
        is_duplicate=False,
    )


def _make_consent_deed(
    artisan_id: uuid.UUID,
    revoked: bool = False,
) -> ConsentDeed:
    now = datetime.now(UTC)
    return ConsentDeed(
        id=uuid.uuid4(),
        artisan_id=artisan_id,
        access_scope=AccessScope.PUBLIC,
        usage_rights=UsageRights.EDUCATIONAL_NON_COMMERCIAL,
        allows_ai_processing=True,
        allows_evaluation_use=True,
        is_revoked=revoked,
        revoked_at=now if revoked else None,
    )


@pytest.fixture
def ingest_deps() -> Generator[dict[str, Any], None, None]:
    artisan_user = User(
        id=uuid.uuid4(),
        email="artisan@kaivinai.org",
        username="artisan_one",
        role=UserRole.ARTISAN,
        is_active=True,
    )
    security_ctx = SecurityContext(
        user_id=artisan_user.id,
        email=artisan_user.email,
        username=artisan_user.username,
        role=UserRole.ARTISAN,
        scopes=["PUBLIC"],
    )

    mock_ingestion = MagicMock(spec=IngestionService)
    mock_ingestion.direct_upload = AsyncMock()

    mock_craft_repo = _make_craft_repo_mock()

    mock_consent_repo = MagicMock(spec=ConsentRepository)
    mock_consent_repo.list_active_deeds_for_artisan = AsyncMock(return_value=[])
    mock_consent_repo.get_deed = AsyncMock(return_value=None)
    mock_consent_repo.create_deed = AsyncMock()

    mock_redis = MagicMock()
    mock_redis.get = AsyncMock(return_value=None)
    mock_redis.setex = AsyncMock(return_value=True)

    app.dependency_overrides[get_current_user] = lambda: artisan_user
    app.dependency_overrides[get_security_context] = lambda: security_ctx
    app.dependency_overrides[get_ingestion_service] = lambda: mock_ingestion
    app.dependency_overrides[get_craft_repository] = lambda: mock_craft_repo
    app.dependency_overrides[get_consent_repository] = lambda: mock_consent_repo
    app.dependency_overrides[get_redis] = lambda: mock_redis

    with TestClient(app) as client:
        yield {
            "client": client,
            "user": artisan_user,
            "ctx": security_ctx,
            "ingestion": mock_ingestion,
            "craft_repo": mock_craft_repo,
            "consent_repo": mock_consent_repo,
        }

    app.dependency_overrides.clear()


def test_direct_upload_fails_closed_without_any_consent_deed(
    ingest_deps: dict[str, Any],
) -> None:
    """Omitting consent_deed_id with no active deed MUST fail closed and NEVER auto-create."""
    artisan_id = uuid.uuid4()
    tradition_id = uuid.uuid4()
    ingest_deps["consent_repo"].list_active_deeds_for_artisan.return_value = []

    resp = ingest_deps["client"].post(
        "/v1/ingest/direct",
        data={"artisan_id": str(artisan_id), "tradition_id": str(tradition_id)},
        files={"file": ("loom.mp4", b"video-bytes!", "video/mp4")},
    )

    assert resp.status_code == status.HTTP_403_FORBIDDEN
    assert resp.json()["error"]["code"] == "CONSENT_DEED_REQUIRED"
    ingest_deps["consent_repo"].create_deed.assert_not_called()
    ingest_deps["ingestion"].direct_upload.assert_not_called()


def test_direct_upload_fails_closed_when_only_revoked_deeds_returned(
    ingest_deps: dict[str, Any],
) -> None:
    """Even if list_active_deeds_for_artisan returns only revoked deeds, fail closed."""
    artisan_id = uuid.uuid4()
    tradition_id = uuid.uuid4()
    revoked_deed = _make_consent_deed(artisan_id=artisan_id, revoked=True)
    ingest_deps["consent_repo"].list_active_deeds_for_artisan.return_value = [revoked_deed]

    resp = ingest_deps["client"].post(
        "/v1/ingest/direct",
        data={"artisan_id": str(artisan_id), "tradition_id": str(tradition_id)},
        files={"file": ("loom.mp4", b"video-bytes!", "video/mp4")},
    )

    assert resp.status_code == status.HTTP_403_FORBIDDEN
    assert resp.json()["error"]["code"] == "CONSENT_DEED_REQUIRED"
    ingest_deps["consent_repo"].create_deed.assert_not_called()
    ingest_deps["ingestion"].direct_upload.assert_not_called()


def test_direct_upload_succeeds_with_existing_active_deed(
    ingest_deps: dict[str, Any],
) -> None:
    """Omitting consent_deed_id succeeds when the artisan already has an active unrevoked deed."""
    artisan_id = uuid.uuid4()
    tradition_id = uuid.uuid4()
    active_deed = _make_consent_deed(artisan_id=artisan_id, revoked=False)
    ingest_deps["consent_repo"].list_active_deeds_for_artisan.return_value = [active_deed]
    ingest_deps["ingestion"].direct_upload.return_value = _make_media_response(
        artisan_id=artisan_id, tradition_id=tradition_id
    )

    resp = ingest_deps["client"].post(
        "/v1/ingest/direct",
        data={"artisan_id": str(artisan_id), "tradition_id": str(tradition_id)},
        files={"file": ("loom.mp4", b"video-bytes!", "video/mp4")},
    )

    assert resp.status_code == status.HTTP_201_CREATED
    ingest_deps["consent_repo"].create_deed.assert_not_called()
    call_kwargs = ingest_deps["ingestion"].direct_upload.call_args.kwargs
    assert call_kwargs["consent_deed_id"] == active_deed.id


def test_direct_upload_succeeds_with_explicit_valid_consent_deed(
    ingest_deps: dict[str, Any],
) -> None:
    """Providing an explicit active unrevoked consent_deed_id belonging to the artisan succeeds."""
    artisan_id = uuid.uuid4()
    tradition_id = uuid.uuid4()
    explicit_deed = _make_consent_deed(artisan_id=artisan_id, revoked=False)
    ingest_deps["consent_repo"].get_deed.return_value = explicit_deed
    ingest_deps["ingestion"].direct_upload.return_value = _make_media_response(
        artisan_id=artisan_id, tradition_id=tradition_id
    )

    resp = ingest_deps["client"].post(
        "/v1/ingest/direct",
        data={
            "artisan_id": str(artisan_id),
            "tradition_id": str(tradition_id),
            "consent_deed_id": str(explicit_deed.id),
        },
        files={"file": ("loom.mp4", b"video-bytes!", "video/mp4")},
    )

    assert resp.status_code == status.HTTP_201_CREATED
    call_kwargs = ingest_deps["ingestion"].direct_upload.call_args.kwargs
    assert call_kwargs["consent_deed_id"] == explicit_deed.id


def test_direct_upload_rejects_revoked_explicit_consent_deed(
    ingest_deps: dict[str, Any],
) -> None:
    """Providing a revoked consent_deed_id MUST fail closed with CONSENT_REVOKED."""
    artisan_id = uuid.uuid4()
    tradition_id = uuid.uuid4()
    revoked_deed = _make_consent_deed(artisan_id=artisan_id, revoked=True)
    ingest_deps["consent_repo"].get_deed.return_value = revoked_deed

    resp = ingest_deps["client"].post(
        "/v1/ingest/direct",
        data={
            "artisan_id": str(artisan_id),
            "tradition_id": str(tradition_id),
            "consent_deed_id": str(revoked_deed.id),
        },
        files={"file": ("loom.mp4", b"video-bytes!", "video/mp4")},
    )

    assert resp.status_code == status.HTTP_403_FORBIDDEN
    assert resp.json()["error"]["code"] == "CONSENT_REVOKED"
    ingest_deps["ingestion"].direct_upload.assert_not_called()


def test_direct_upload_rejects_other_artisans_consent_deed(
    ingest_deps: dict[str, Any],
) -> None:
    """Providing a consent deed owned by a different artisan MUST fail closed."""
    artisan_id = uuid.uuid4()
    other_artisan_id = uuid.uuid4()
    tradition_id = uuid.uuid4()
    foreign_deed = _make_consent_deed(artisan_id=other_artisan_id, revoked=False)
    ingest_deps["consent_repo"].get_deed.return_value = foreign_deed

    resp = ingest_deps["client"].post(
        "/v1/ingest/direct",
        data={
            "artisan_id": str(artisan_id),
            "tradition_id": str(tradition_id),
            "consent_deed_id": str(foreign_deed.id),
        },
        files={"file": ("loom.mp4", b"video-bytes!", "video/mp4")},
    )

    assert resp.status_code == status.HTTP_403_FORBIDDEN
    assert resp.json()["error"]["code"] == "UNAUTHORIZED_CONSENT_DEED"
    ingest_deps["ingestion"].direct_upload.assert_not_called()


def test_direct_upload_rejects_missing_explicit_consent_deed(
    ingest_deps: dict[str, Any],
) -> None:
    """Providing a nonexistent consent_deed_id MUST return 404 CONSENT_DEED_NOT_FOUND."""
    artisan_id = uuid.uuid4()
    tradition_id = uuid.uuid4()
    ingest_deps["consent_repo"].get_deed.return_value = None

    resp = ingest_deps["client"].post(
        "/v1/ingest/direct",
        data={
            "artisan_id": str(artisan_id),
            "tradition_id": str(tradition_id),
            "consent_deed_id": str(uuid.uuid4()),
        },
        files={"file": ("loom.mp4", b"video-bytes!", "video/mp4")},
    )

    assert resp.status_code == status.HTTP_404_NOT_FOUND
    assert resp.json()["error"]["code"] == "CONSENT_DEED_NOT_FOUND"
    ingest_deps["ingestion"].direct_upload.assert_not_called()


def test_direct_upload_learner_without_artisan_profile_fails_closed(
    ingest_deps: dict[str, Any],
) -> None:
    """LEARNER omitting artisan_id without an existing profile MUST NOT mint an ArtisanProfile."""
    learner = User(
        id=uuid.uuid4(),
        email="learner@kaivinai.org",
        username="learner_one",
        role=UserRole.LEARNER,
        is_active=True,
    )
    learner_ctx = SecurityContext(
        user_id=learner.id,
        email=learner.email,
        username=learner.username,
        role=UserRole.LEARNER,
        scopes=["PUBLIC"],
    )
    app.dependency_overrides[get_current_user] = lambda: learner
    app.dependency_overrides[get_security_context] = lambda: learner_ctx

    ingest_deps["craft_repo"].get_artisan_by_user_id.return_value = None

    resp = ingest_deps["client"].post(
        "/v1/ingest/direct",
        data={"tradition_id": str(uuid.uuid4())},
        files={"file": ("loom.mp4", b"video-bytes!", "video/mp4")},
    )

    assert resp.status_code == status.HTTP_403_FORBIDDEN
    assert resp.json()["error"]["code"] == "ARTISAN_PROFILE_REQUIRED"
    ingest_deps["craft_repo"].create_artisan.assert_not_called()
    ingest_deps["consent_repo"].create_deed.assert_not_called()
    ingest_deps["ingestion"].direct_upload.assert_not_called()


def test_direct_upload_learner_with_existing_profile_and_deed_succeeds(
    ingest_deps: dict[str, Any],
) -> None:
    """LEARNER who already holds an ArtisanProfile and active deed can resolve without minting."""
    tradition_id = uuid.uuid4()
    learner = User(
        id=uuid.uuid4(),
        email="learner_with_profile@kaivinai.org",
        username="learner_two",
        role=UserRole.LEARNER,
        is_active=True,
    )
    learner_ctx = SecurityContext(
        user_id=learner.id,
        email=learner.email,
        username=learner.username,
        role=UserRole.LEARNER,
        scopes=["PUBLIC"],
    )
    existing_profile = ArtisanProfile(
        id=uuid.uuid4(),
        tradition_id=tradition_id,
        user_id=learner.id,
        full_name="Existing Profile",
    )
    active_deed = _make_consent_deed(artisan_id=existing_profile.id, revoked=False)

    app.dependency_overrides[get_current_user] = lambda: learner
    app.dependency_overrides[get_security_context] = lambda: learner_ctx
    ingest_deps["craft_repo"].get_artisan_by_user_id.return_value = existing_profile
    ingest_deps["consent_repo"].list_active_deeds_for_artisan.return_value = [active_deed]
    ingest_deps["ingestion"].direct_upload.return_value = _make_media_response(
        artisan_id=existing_profile.id, tradition_id=tradition_id
    )

    resp = ingest_deps["client"].post(
        "/v1/ingest/direct",
        data={"tradition_id": str(tradition_id)},
        files={"file": ("loom.mp4", b"video-bytes!", "video/mp4")},
    )

    assert resp.status_code == status.HTTP_201_CREATED
    ingest_deps["craft_repo"].create_artisan.assert_not_called()
    call_kwargs = ingest_deps["ingestion"].direct_upload.call_args.kwargs
    assert call_kwargs["artisan_id"] == existing_profile.id
    assert call_kwargs["consent_deed_id"] == active_deed.id


def test_direct_upload_artisan_without_profile_still_requires_consent_deed(
    ingest_deps: dict[str, Any],
) -> None:
    """ARTISAN auto-provisioning a missing profile must still fail closed without a consent deed."""
    tradition_id = uuid.uuid4()
    ingest_deps["craft_repo"].get_artisan_by_user_id.return_value = None
    ingest_deps["consent_repo"].list_active_deeds_for_artisan.return_value = []

    resp = ingest_deps["client"].post(
        "/v1/ingest/direct",
        data={"tradition_id": str(tradition_id)},
        files={"file": ("loom.mp4", b"video-bytes!", "video/mp4")},
    )

    assert resp.status_code == status.HTTP_403_FORBIDDEN
    assert resp.json()["error"]["code"] == "CONSENT_DEED_REQUIRED"
    ingest_deps["craft_repo"].create_artisan.assert_awaited_once()
    ingest_deps["consent_repo"].create_deed.assert_not_called()
    ingest_deps["ingestion"].direct_upload.assert_not_called()
