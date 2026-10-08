import uuid
from typing import cast

import pytest

from app.core.errors import AuthenticationError, ConflictError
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
