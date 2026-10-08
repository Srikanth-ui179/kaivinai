"""Authoritative Authentication & Session Service.

Coordinates identity verification, password hashing, token generation,
session revocation, and SecurityContext construction.
"""

import logging
import time
import uuid
from typing import Any

import redis.asyncio as aioredis

from app.core.config import get_settings
from app.core.errors import AuthenticationError, ConflictError, NotFoundError
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_jwt_token,
    hash_password,
    verify_password,
)
from app.domain.identity import SecurityContext, User, UserRole
from app.repositories.user_repo import UserRepository

logger = logging.getLogger(__name__)

REVOCATION_KEY_PREFIX = "auth:revoked:"


class AuthService:
    """Service encapsulating user authentication and session management.

    Session Revocation Guarantees:
    - In deployed environments (staging, production), Redis is strictly required as the
      authoritative shared revocation store. If Redis is unreachable or unconfigured,
      operations that verify or mutate revocation state FAIL CLOSED (raising AuthenticationError)
      rather than permitting potentially revoked sessions.
    - An in-memory revocation fallback exists solely for explicitly isolated development or test
      contexts (allow_in_memory_fallback=True). Passing allow_in_memory_fallback=True in staging
      or production is strictly prohibited and raises a ValueError at initialization.
    """

    def __init__(
        self,
        user_repo: UserRepository,
        redis_client: aioredis.Redis | None = None,
        allow_in_memory_fallback: bool | None = None,
    ) -> None:
        self._user_repo = user_repo
        self._redis = redis_client

        settings = get_settings()
        is_deployed = settings.ENVIRONMENT in ("staging", "production")

        if allow_in_memory_fallback is not None:
            if allow_in_memory_fallback and is_deployed:
                raise ValueError(
                    f"In-memory revocation fallback is strictly prohibited in '{settings.ENVIRONMENT}' environment. "
                    "A shared Redis revocation store is required."
                )
            self._allow_in_memory_fallback = allow_in_memory_fallback
        else:
            # Default: never allow in-memory fallback in staging/production.
            # In dev/test, allow only when redis_client is omitted (isolated test context).
            self._allow_in_memory_fallback = (not is_deployed) and (redis_client is None)

        # In-memory revocation store (only used when explicitly permitted in dev/test)
        self._in_memory_revoked: set[str] = set()

    async def register(
        self,
        email: str,
        username: str,
        password: str,
        role: UserRole = UserRole.LEARNER,
    ) -> User:
        """Register a new user account with hashed credentials.

        Raises:
            ConflictError: If email or username is already taken.
            ValueError: If password does not meet security requirements.
        """
        if len(password) < 8:
            raise ValueError("Password must be at least 8 characters.")

        existing_email = await self._user_repo.get_user_by_email(email)
        if existing_email:
            raise ConflictError(
                message="A user with this email address already exists",
                code="EMAIL_ALREADY_EXISTS",
            )

        existing_username = await self._user_repo.get_user_by_username(username)
        if existing_username:
            raise ConflictError(
                message="A user with this username already exists",
                code="USERNAME_ALREADY_EXISTS",
            )

        hashed = hash_password(password)
        user = await self._user_repo.create_user(
            email=email,
            username=username,
            hashed_password=hashed,
            role=role,
        )
        return user

    async def authenticate(
        self,
        username_or_email: str,
        password: str,
    ) -> User:
        """Authenticate user credentials.

        Raises:
            AuthenticationError: On credential mismatch or inactive account.
        """
        clean_identifier = username_or_email.strip()
        user: User | None = None
        if "@" in clean_identifier:
            user = await self._user_repo.get_user_by_email(clean_identifier)
        else:
            user = await self._user_repo.get_user_by_username(clean_identifier)

        if not user:
            raise AuthenticationError(
                message="Invalid username/email or password",
                code="INVALID_CREDENTIALS",
            )

        if not user.is_active:
            raise AuthenticationError(
                message="User account is inactive or suspended",
                code="ACCOUNT_INACTIVE",
            )

        hashed_password = await self._user_repo.get_hashed_password_for_user(user.id)
        if not hashed_password or not verify_password(password, hashed_password):
            raise AuthenticationError(
                message="Invalid username/email or password",
                code="INVALID_CREDENTIALS",
            )

        return user

    def create_token_pair(
        self,
        user: User,
        scopes: list[str] | None = None,
    ) -> dict[str, Any]:
        """Generate access and refresh tokens for an authenticated user."""
        settings = get_settings()
        effective_scopes = scopes or ["PUBLIC"]
        access_token, access_jti, access_exp = create_access_token(
            user_id=user.id,
            email=user.email,
            username=user.username,
            role=user.role.value,
            scopes=effective_scopes,
            expires_minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES,
        )
        refresh_token, refresh_jti, refresh_exp = create_refresh_token(
            user_id=user.id,
            expires_days=7,
        )
        return {
            "access_token": access_token,
            "refresh_token": refresh_token,
            "token_type": "bearer",
            "expires_in": settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
            "expires_at": access_exp,
            "scopes": effective_scopes,
        }

    async def verify_token(self, token_str: str) -> dict[str, Any]:
        """Decode token and verify revocation state.

        Raises:
            AuthenticationError: If token is invalid, expired, or revoked.
        """
        payload = decode_jwt_token(token_str)
        jti = payload.get("jti")
        if jti and await self.is_token_revoked(jti):
            raise AuthenticationError(
                message="Authentication token has been revoked",
                code="TOKEN_REVOKED",
            )
        return payload

    async def refresh_session(self, refresh_token_str: str) -> dict[str, Any]:
        """Exchange a valid refresh token for a new token pair."""
        payload = await self.verify_token(refresh_token_str)
        if payload.get("type") != "refresh":
            raise AuthenticationError(
                message="Token provided is not a refresh token",
                code="INVALID_TOKEN_TYPE",
            )

        user_id_str = payload.get("sub")
        if not user_id_str:
            raise AuthenticationError(
                message="Refresh token lacks subject claim",
                code="INVALID_TOKEN_CLAIMS",
            )

        try:
            user_id = uuid.UUID(user_id_str)
        except ValueError as exc:
            raise AuthenticationError(
                message="Invalid user ID in token claim",
                code="INVALID_TOKEN_CLAIMS",
            ) from exc

        user = await self._user_repo.get_user(user_id)
        if not user:
            raise NotFoundError(
                message="User associated with token no longer exists",
                code="USER_NOT_FOUND",
            )

        if not user.is_active:
            raise AuthenticationError(
                message="User account is inactive or suspended",
                code="ACCOUNT_INACTIVE",
            )

        # Revoke old refresh token (rotation)
        old_jti = payload.get("jti")
        exp = payload.get("exp")
        if old_jti and exp:
            now = int(time.time())
            remaining_ttl = max(1, exp - now)
            await self.revoke_token(old_jti, remaining_ttl)

        return self.create_token_pair(user)

    async def revoke_token(self, jti: str, ttl_seconds: int) -> None:
        """Mark a token JTI as revoked until its expiry time.

        Raises:
            AuthenticationError: If the authoritative revocation store is required and unreachable (fails closed).
        """
        if self._redis is not None:
            try:
                key = f"{REVOCATION_KEY_PREFIX}{jti}"
                await self._redis.set(key, "1", ex=ttl_seconds)
                return
            except Exception as err:
                logger.error("Authoritative Redis token revocation failed: %s", err)
                if not self._allow_in_memory_fallback:
                    raise AuthenticationError(
                        message="Session revocation unavailable: shared revocation store unreachable",
                        code="REVOCATION_STORE_UNAVAILABLE",
                    ) from err
                logger.warning(
                    "Failing over to process-local in-memory revocation store (isolated dev/test only)."
                )

        if not self._allow_in_memory_fallback:
            raise AuthenticationError(
                message="Session revocation unavailable: shared revocation store required",
                code="REVOCATION_STORE_UNAVAILABLE",
            )

        self._in_memory_revoked.add(jti)

    async def is_token_revoked(self, jti: str) -> bool:
        """Check whether a token JTI is recorded as revoked.

        Raises:
            AuthenticationError: If the authoritative revocation store is required and unreachable (fails closed).
        """
        if self._redis is not None:
            try:
                key = f"{REVOCATION_KEY_PREFIX}{jti}"
                exists = await self._redis.exists(key)
                return bool(exists)
            except Exception as err:
                logger.error("Authoritative Redis token check failed: %s", err)
                if not self._allow_in_memory_fallback:
                    # Fail closed: cannot verify that the session has not been revoked
                    raise AuthenticationError(
                        message="Session verification unavailable: revocation store unreachable",
                        code="REVOCATION_CHECK_FAILED",
                    ) from err
                logger.warning(
                    "Failing over to process-local in-memory revocation check (isolated dev/test only)."
                )

        if not self._allow_in_memory_fallback:
            raise AuthenticationError(
                message="Session verification unavailable: shared revocation store required",
                code="REVOCATION_STORE_UNAVAILABLE",
            )

        return jti in self._in_memory_revoked

    def build_security_context(
        self,
        user: User,
        token_jti: str | None = None,
        scopes: list[str] | None = None,
    ) -> SecurityContext:
        """Construct immutable SecurityContext from authenticated User.

        CONFERS ZERO AMBIENT RESOURCE PERMISSIONS (AuthN != AuthZ).
        """
        return SecurityContext(
            user_id=user.id,
            email=user.email,
            username=user.username,
            role=user.role,
            scopes=scopes or ["PUBLIC"],
            is_active=user.is_active,
            token_jti=token_jti,
        )
