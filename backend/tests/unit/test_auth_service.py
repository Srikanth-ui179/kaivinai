import time
import uuid
from typing import Any, cast

import pytest

from app.core.errors import AuthenticationError, ConflictError
from app.core.security import create_jwt_token, decode_jwt_token
from app.domain.identity import User, UserRole
from app.repositories.user_repo import UserRepository
from app.services.auth_service import AuthService


class InMemoryUserRepository:
    """Mock UserRepository for fast isolated unit testing."""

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

    async def get_user(self, user_id: uuid.UUID) -> User | None:
        return self.users.get(user_id)

    async def get_user_by_email(self, email: str) -> User | None:
        for u in self.users.values():
            if u.email.lower() == email.lower():
                return u
        return None

    async def get_user_by_username(self, username: str) -> User | None:
        for u in self.users.values():
            if u.username == username:
                return u
        return None

    async def get_hashed_password_for_user(self, user_id: uuid.UUID) -> str | None:
        return self.passwords.get(user_id)


@pytest.fixture
def auth_service() -> AuthService:
    repo = InMemoryUserRepository()
    return AuthService(
        user_repo=cast(UserRepository, repo), redis_client=None
    )  # uses in-memory revocation


@pytest.mark.asyncio
async def test_register_user_success(auth_service: AuthService) -> None:
    user = await auth_service.register(
        email="artisan@thanjavur.in",
        username="thanjavur_master",
        password="ValidPassword123!",
        role=UserRole.ARTISAN,
    )
    assert user.email == "artisan@thanjavur.in"
    assert user.username == "thanjavur_master"
    assert user.role == UserRole.ARTISAN
    assert user.is_active is True


@pytest.mark.asyncio
async def test_register_short_password_rejected(auth_service: AuthService) -> None:
    with pytest.raises(ValueError, match="at least 8 characters"):
        await auth_service.register(
            email="short@test.com",
            username="short_user",
            password="123",
        )


@pytest.mark.asyncio
async def test_register_duplicate_email_conflict(auth_service: AuthService) -> None:
    await auth_service.register(
        email="dupe@test.com",
        username="user1",
        password="Password123!",
    )
    with pytest.raises(ConflictError) as exc_info:
        await auth_service.register(
            email="dupe@test.com",
            username="user2",
            password="Password123!",
        )
    assert exc_info.value.code == "EMAIL_ALREADY_EXISTS"


@pytest.mark.asyncio
async def test_register_duplicate_username_conflict(auth_service: AuthService) -> None:
    await auth_service.register(
        email="user1@test.com",
        username="samename",
        password="Password123!",
    )
    with pytest.raises(ConflictError) as exc_info:
        await auth_service.register(
            email="user2@test.com",
            username="samename",
            password="Password123!",
        )
    assert exc_info.value.code == "USERNAME_ALREADY_EXISTS"


@pytest.mark.asyncio
async def test_authenticate_success_with_email_and_username(auth_service: AuthService) -> None:
    await auth_service.register(
        email="auth@test.com",
        username="auth_user",
        password="Password123!",
    )
    # Auth via email
    user_by_email = await auth_service.authenticate("auth@test.com", "Password123!")
    assert user_by_email.username == "auth_user"

    # Auth via username
    user_by_username = await auth_service.authenticate("auth_user", "Password123!")
    assert user_by_username.email == "auth@test.com"


@pytest.mark.asyncio
async def test_authenticate_wrong_password_fails(auth_service: AuthService) -> None:
    await auth_service.register(
        email="wrong_pwd@test.com",
        username="wrong_pwd_user",
        password="Password123!",
    )
    with pytest.raises(AuthenticationError) as exc_info:
        await auth_service.authenticate("wrong_pwd@test.com", "BadPassword999!")
    assert exc_info.value.code == "INVALID_CREDENTIALS"


@pytest.mark.asyncio
async def test_authenticate_nonexistent_user_fails(auth_service: AuthService) -> None:
    with pytest.raises(AuthenticationError) as exc_info:
        await auth_service.authenticate("nonexistent@test.com", "Password123!")
    assert exc_info.value.code == "INVALID_CREDENTIALS"


@pytest.mark.asyncio
async def test_create_and_verify_token_pair(auth_service: AuthService) -> None:
    user = await auth_service.register(
        email="tokens@test.com",
        username="tokens_user",
        password="Password123!",
    )
    tokens = auth_service.create_token_pair(user)

    assert "access_token" in tokens
    assert "refresh_token" in tokens
    assert tokens["token_type"] == "bearer"

    payload = await auth_service.verify_token(tokens["access_token"])
    assert payload["sub"] == str(user.id)
    assert payload["type"] == "access"


@pytest.mark.asyncio
async def test_refresh_token_rotation(auth_service: AuthService) -> None:
    user = await auth_service.register(
        email="refresh@test.com",
        username="refresh_user",
        password="Password123!",
    )
    tokens = auth_service.create_token_pair(user)
    old_refresh = tokens["refresh_token"]

    new_tokens = await auth_service.refresh_session(old_refresh)
    assert new_tokens["access_token"] != tokens["access_token"]
    assert new_tokens["refresh_token"] != old_refresh

    # Old refresh token is revoked
    with pytest.raises(AuthenticationError) as exc_info:
        await auth_service.refresh_session(old_refresh)
    assert exc_info.value.code == "TOKEN_REVOKED"


@pytest.mark.asyncio
async def test_token_revocation(auth_service: AuthService) -> None:
    user = await auth_service.register(
        email="revoke@test.com",
        username="revoke_user",
        password="Password123!",
    )
    tokens = auth_service.create_token_pair(user)
    token = tokens["access_token"]

    payload = await auth_service.verify_token(token)
    jti = payload["jti"]

    await auth_service.revoke_token(jti, ttl_seconds=3600)

    with pytest.raises(AuthenticationError) as exc_info:
        await auth_service.verify_token(token)
    assert exc_info.value.code == "TOKEN_REVOKED"


def test_build_security_context_invariant(auth_service: AuthService) -> None:
    user = User(
        id=uuid.uuid4(),
        email="context@test.com",
        username="context_user",
        role=UserRole.ARTISAN,
        is_active=True,
    )
    context = auth_service.build_security_context(user, token_jti="jti_123", scopes=["PUBLIC"])

    assert context.user_id == user.id
    assert context.role == UserRole.ARTISAN
    assert context.has_role(UserRole.ARTISAN) is True
    assert context.has_role(UserRole.LEARNER) is False
    assert context.has_scope("PUBLIC") is True
    assert context.has_scope("RESTRICTED_COMMUNITY") is False


class MockRedisClient:
    """Mock Redis client for deterministic cross-instance and failure testing."""

    def __init__(self, shared_store: dict[str, str] | None = None) -> None:
        self.store: dict[str, str] = shared_store if shared_store is not None else {}
        self.should_fail: bool = False

    async def set(self, key: str, value: str, ex: int | None = None) -> bool:
        if self.should_fail:
            raise ConnectionError("Simulated Redis connection failure")
        self.store[key] = value
        return True

    async def exists(self, key: str) -> int:
        if self.should_fail:
            raise ConnectionError("Simulated Redis connection failure")
        return 1 if key in self.store else 0


@pytest.mark.asyncio
async def test_isolated_dev_test_in_memory_revocation_fallback() -> None:
    """Test 2: Isolated development/test fallback works when explicitly permitted."""
    repo = InMemoryUserRepository()
    service = AuthService(
        user_repo=cast(UserRepository, repo),
        redis_client=None,
        allow_in_memory_fallback=True,
    )
    user = await service.register(
        email="fallback@test.com",
        username="fallback_user",
        password="Password123!",
    )
    tokens = service.create_token_pair(user)
    token = tokens["access_token"]
    payload = await service.verify_token(token)

    # Revoke in-memory
    await service.revoke_token(payload["jti"], ttl_seconds=3600)

    # Verification fails closed on revoked token
    with pytest.raises(AuthenticationError) as exc_info:
        await service.verify_token(token)
    assert exc_info.value.code == "TOKEN_REVOKED"


@pytest.mark.asyncio
async def test_deployed_environment_strictly_prohibits_in_memory_fallback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test 3: Production/staging strictly forbids in-memory fallback."""
    from app.core.config import get_settings

    settings = get_settings()
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")

    repo = InMemoryUserRepository()
    with pytest.raises(ValueError, match="strictly prohibited in 'production'"):
        AuthService(
            user_repo=cast(UserRepository, repo),
            redis_client=None,
            allow_in_memory_fallback=True,
        )


@pytest.mark.asyncio
async def test_redis_unavailable_in_security_required_mode_fails_closed() -> None:
    """Test 4: When shared revocation is required and Redis is unavailable, operations fail closed."""
    repo = InMemoryUserRepository()
    mock_redis = MockRedisClient()

    service = AuthService(
        user_repo=cast(UserRepository, repo),
        redis_client=cast(Any, mock_redis),
        allow_in_memory_fallback=False,  # Enforce shared revocation
    )

    user = await service.register(
        email="failclosed@test.com",
        username="failclosed_user",
        password="Password123!",
    )
    tokens = service.create_token_pair(user)
    token = tokens["access_token"]
    payload = decode_jwt_token(token)

    # 1. Normal state: token verifies OK
    verified = await service.verify_token(token)
    assert verified["sub"] == str(user.id)

    # 2. Redis becomes unavailable: verify_token MUST fail closed rather than assuming valid!
    mock_redis.should_fail = True
    with pytest.raises(AuthenticationError) as exc_info:
        await service.verify_token(token)
    assert exc_info.value.code == "REVOCATION_CHECK_FAILED"

    # 3. Redis becomes unavailable: revoke_token MUST fail closed rather than silently swallowing
    with pytest.raises(AuthenticationError) as exc_info:
        await service.revoke_token(payload["jti"], ttl_seconds=3600)
    assert exc_info.value.code == "REVOCATION_STORE_UNAVAILABLE"


@pytest.mark.asyncio
async def test_revoked_token_cannot_be_accepted_through_different_process_context() -> None:
    """Test 5: Token revoked in process A cannot be accepted in process B (authoritative shared store)."""
    shared_redis_store: dict[str, str] = {}
    redis_instance_a = MockRedisClient(shared_store=shared_redis_store)
    redis_instance_b = MockRedisClient(shared_store=shared_redis_store)

    repo_a = InMemoryUserRepository()
    repo_b = InMemoryUserRepository()

    service_a = AuthService(
        user_repo=cast(UserRepository, repo_a),
        redis_client=cast(Any, redis_instance_a),
        allow_in_memory_fallback=False,
    )
    service_b = AuthService(
        user_repo=cast(UserRepository, repo_b),
        redis_client=cast(Any, redis_instance_b),
        allow_in_memory_fallback=False,
    )

    user = await service_a.register(
        email="shared@test.com",
        username="shared_user",
        password="Password123!",
    )
    tokens = service_a.create_token_pair(user)
    token = tokens["access_token"]
    payload = decode_jwt_token(token)

    # Process B can verify token before revocation
    await service_b.verify_token(token)

    # Process A revokes the token
    await service_a.revoke_token(payload["jti"], ttl_seconds=3600)

    # Process B (different memory space) verifies token -> MUST detect revocation via Redis!
    with pytest.raises(AuthenticationError) as exc_info:
        await service_b.verify_token(token)
    assert exc_info.value.code == "TOKEN_REVOKED"


@pytest.mark.asyncio
async def test_token_expiry_works_independently_of_revocation_store() -> None:
    """Test 6: Expired token fails immediately with TOKEN_EXPIRED independently of revocation state."""
    repo = InMemoryUserRepository()
    mock_redis = MockRedisClient()

    service = AuthService(
        user_repo=cast(UserRepository, repo),
        redis_client=cast(Any, mock_redis),
        allow_in_memory_fallback=False,
    )

    user_id = uuid.uuid4()
    # Create an already expired token (exp in past)
    expired_payload = {
        "sub": str(user_id),
        "email": "expired@test.com",
        "username": "expired_user",
        "role": "LEARNER",
        "scopes": ["PUBLIC"],
        "iat": int(time.time()) - 3600,
        "exp": int(time.time()) - 60,
        "jti": str(uuid.uuid4()),
        "type": "access",
    }
    expired_token = create_jwt_token(expired_payload)

    # Even if Redis is down, expired token is rejected by cryptographic timestamp validation
    mock_redis.should_fail = True
    with pytest.raises(AuthenticationError) as exc_info:
        await service.verify_token(expired_token)
    assert exc_info.value.code == "TOKEN_EXPIRED"


@pytest.fixture
def auth_client(auth_service: AuthService) -> Any:
    """Provide a TestClient with get_auth_service overridden by the in-memory test auth service."""
    from fastapi.testclient import TestClient

    from app.api.deps import get_auth_service
    from app.core.config import Settings
    from app.main import create_app

    settings = Settings(
        ENVIRONMENT="test",
        SECRET_KEY="test-secret-key-that-is-at-least-32-chars-long",
    )
    app = create_app(settings=settings)
    app.dependency_overrides[get_auth_service] = lambda: auth_service
    return TestClient(app)


def test_public_registration_omitted_role_defaults_to_learner(auth_client: Any) -> None:
    """Public registration with omitted role defaults to LEARNER."""
    response = auth_client.post(
        "/v1/auth/register",
        json={
            "email": "omitted_role@test.com",
            "username": "omitted_user",
            "password": "Password123!",
        },
    )
    assert response.status_code == 201
    data = response.json()
    assert data["role"] == "LEARNER"
    assert data["email"] == "omitted_role@test.com"


def test_public_registration_artisan_role_coerced_to_learner(auth_client: Any) -> None:
    """Attempts to claim ARTISAN role during public registration are untrusted and yield LEARNER."""
    response = auth_client.post(
        "/v1/auth/register",
        json={
            "email": "claim_artisan@test.com",
            "username": "artisan_applicant",
            "password": "Password123!",
            "role": "ARTISAN",
        },
    )
    assert response.status_code == 201
    data = response.json()
    assert data["role"] == "LEARNER"


def test_public_registration_curator_role_coerced_to_learner(auth_client: Any) -> None:
    """Attempts to claim CURATOR role during public registration are untrusted and yield LEARNER."""
    response = auth_client.post(
        "/v1/auth/register",
        json={
            "email": "claim_curator@test.com",
            "username": "curator_applicant",
            "password": "Password123!",
            "role": "CURATOR",
        },
    )
    assert response.status_code == 201
    data = response.json()
    assert data["role"] == "LEARNER"


def test_public_registration_admin_role_coerced_to_learner(auth_client: Any) -> None:
    """Attempts to claim ADMIN role during public registration are untrusted and yield LEARNER."""
    response = auth_client.post(
        "/v1/auth/register",
        json={
            "email": "claim_admin@test.com",
            "username": "admin_applicant",
            "password": "Password123!",
            "role": "ADMIN",
        },
    )
    assert response.status_code == 201
    data = response.json()
    assert data["role"] == "LEARNER"


def test_public_registration_invalid_role_rejected(auth_client: Any) -> None:
    """Submitting an invalid/arbitrary role is safely rejected with HTTP 422."""
    response = auth_client.post(
        "/v1/auth/register",
        json={
            "email": "invalid_role@test.com",
            "username": "invalid_role_user",
            "password": "Password123!",
            "role": "SUPERUSER",
        },
    )
    assert response.status_code == 422
    data = response.json()
    assert "error" in data


def test_google_auth_url_endpoint(auth_client: Any) -> None:
    """GET /v1/auth/google/url returns valid authorization URL with redirect_uri."""
    response = auth_client.get(
        "/v1/auth/google/url?redirect_uri=http://localhost:3000/auth/callback"
    )
    assert response.status_code == 200
    data = response.json()
    assert "url" in data
    assert "accounts.google.com" in data["url"]
    assert "redirect_uri=" in data["url"]


def test_google_auth_exchange_success(auth_client: Any) -> None:
    """POST /v1/auth/google provisions a user and returns valid JWT access and refresh tokens."""
    response = auth_client.post(
        "/v1/auth/google",
        json={
            "code": "test_google_auth_code_123",
            "redirect_uri": "http://localhost:3000/auth/callback",
        },
    )
    assert response.status_code == 200
    data = response.json()
    assert "access_token" in data
    assert "refresh_token" in data
    assert data["token_type"].lower() == "bearer"

    payload = decode_jwt_token(data["access_token"])
    assert payload["role"] in ("ARTISAN", "LEARNER")
    assert "google_auth_code" in payload["email"]


def test_google_auth_missing_credentials_rejected(auth_client: Any) -> None:
    """POST /v1/auth/google without code or credential returns 400 error."""
    response = auth_client.post(
        "/v1/auth/google",
        json={},
    )
    assert response.status_code == 400
    data = response.json()
    assert data["error"]["code"] == "INVALID_GOOGLE_CREDENTIAL"

