"""Authoritative Authentication & Session Service.

Coordinates identity verification, password hashing, token generation,
session revocation, and SecurityContext construction.
"""

import logging
import secrets
import time
import urllib.parse
import uuid
from typing import Any

import httpx
import redis.asyncio as aioredis

from app.core.config import get_settings
from app.core.errors import AuthenticationError, ConflictError, NotFoundError, ValidationError
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_jwt_token,
    hash_password,
    verify_password,
)
from app.domain.identity import SecurityContext, User, UserRole
from app.repositories.craft_repo import CraftRepository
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
        craft_repo: CraftRepository | None = None,
    ) -> None:
        self._user_repo = user_repo
        self._redis = redis_client
        self._craft_repo = craft_repo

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

    def get_google_auth_url(self, redirect_uri: str | None = None) -> str:
        """Construct the authoritative Google OAuth 2.0 authorization URL."""
        settings = get_settings()
        client_id = settings.GOOGLE_CLIENT_ID or "mock-google-client-id"
        target_redirect = (
            redirect_uri
            or settings.GOOGLE_REDIRECT_URI
            or "https://kaivinai.vercel.app/auth/callback"
        )
        params = {
            "client_id": client_id,
            "redirect_uri": target_redirect,
            "response_type": "code",
            "scope": "openid email profile",
            "access_type": "offline",
            "prompt": "consent",
        }
        return f"https://accounts.google.com/o/oauth2/v2/auth?{urllib.parse.urlencode(params)}"

    async def authenticate_google(
        self,
        code: str | None = None,
        credential: str | None = None,
        redirect_uri: str | None = None,
    ) -> User:
        """Verify Google OAuth code or ID token and return/provision authenticated User entity."""
        settings = get_settings()
        google_profile: dict[str, Any] = {}

        if not code and not credential:
            raise ValidationError(
                message="Either authorization code or credential token is required for Google sign-in.",
                code="INVALID_GOOGLE_CREDENTIAL",
            )

        # 1. Dev / Mock Fast Path strictly restricted to development/test environments
        is_mock_token = bool(
            (code and (code.startswith("mock_") or code.startswith("test_")))
            or (credential and (credential.startswith("mock_") or credential.startswith("test_")))
        )
        is_mock_env = settings.ENVIRONMENT in ("development", "test")

        if is_mock_token and not is_mock_env:
            raise AuthenticationError(
                message="Mock or test Google OAuth credentials are strictly prohibited in this environment.",
                code="INVALID_GOOGLE_CREDENTIAL",
            )

        if is_mock_env and (is_mock_token or not settings.GOOGLE_CLIENT_ID):
            mock_id = (code or credential or "mock_user").replace("mock_", "").replace("test_", "")
            clean_email = f"{mock_id}@gmail.com" if "@" not in mock_id else mock_id
            google_profile = {
                "sub": f"google_{mock_id}",
                "email": clean_email,
                "name": mock_id.replace("_", " ").title() or "Learner User",
                "email_verified": True,
            }
        elif code:
            if not settings.GOOGLE_CLIENT_ID or not settings.GOOGLE_CLIENT_SECRET:
                raise AuthenticationError(
                    message="Google OAuth credentials (GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET) are not configured on the archive gateway.",
                    code="GOOGLE_AUTH_UNCONFIGURED",
                )
            target_redirect = (
                redirect_uri
                or settings.GOOGLE_REDIRECT_URI
                or "https://kaivinai.vercel.app/auth/callback"
            )
            async with httpx.AsyncClient(timeout=15.0) as http_client:
                token_resp = await http_client.post(
                    "https://oauth2.googleapis.com/token",
                    data={
                        "code": code,
                        "client_id": settings.GOOGLE_CLIENT_ID,
                        "client_secret": settings.GOOGLE_CLIENT_SECRET,
                        "redirect_uri": target_redirect,
                        "grant_type": "authorization_code",
                    },
                    headers={"Accept": "application/json"},
                )
                if token_resp.status_code != 200:
                    logger.warning("Google OAuth token exchange failed: %s", token_resp.text)
                    raise AuthenticationError(
                        message="Google authorization code exchange failed. Please re-authenticate.",
                        code="INVALID_GOOGLE_CODE",
                    )
                token_data = token_resp.json()
                access_token_google = token_data.get("access_token")
                id_token_google = token_data.get("id_token")

                if access_token_google:
                    userinfo_resp = await http_client.get(
                        "https://www.googleapis.com/oauth2/v3/userinfo",
                        headers={"Authorization": f"Bearer {access_token_google}"},
                    )
                    if userinfo_resp.status_code == 200:
                        google_profile = userinfo_resp.json()

                if not google_profile and id_token_google:
                    tokeninfo_resp = await http_client.get(
                        f"https://oauth2.googleapis.com/tokeninfo?id_token={id_token_google}"
                    )
                    if tokeninfo_resp.status_code == 200:
                        google_profile = tokeninfo_resp.json()

        elif credential:
            async with httpx.AsyncClient(timeout=15.0) as http_client:
                tokeninfo_resp = await http_client.get(
                    f"https://oauth2.googleapis.com/tokeninfo?id_token={credential}"
                )
                if tokeninfo_resp.status_code != 200:
                    raise AuthenticationError(
                        message="Google ID credential token verification failed.",
                        code="INVALID_GOOGLE_CREDENTIAL",
                    )
                google_profile = tokeninfo_resp.json()
        else:
            raise AuthenticationError(
                message="Either authorization code or credential token is required for Google sign-in.",
                code="MISSING_GOOGLE_CREDENTIALS",
            )

        email = google_profile.get("email")
        if not email:
            raise AuthenticationError(
                message="Google identity profile does not contain a verified email address.",
                code="GOOGLE_PROFILE_INCOMPLETE",
            )

        if str(google_profile.get("email_verified", "")).lower() == "false":
            raise AuthenticationError(
                message="Google email address has not been verified.",
                code="UNVERIFIED_EMAIL",
            )

        # 2. Find or Provision User
        clean_email = email.strip().lower()
        user = await self._user_repo.get_user_by_email(clean_email)
        if user:
            if not user.is_active:
                raise AuthenticationError(
                    message="User account is inactive or suspended",
                    code="ACCOUNT_INACTIVE",
                )
        else:
            raw_name = google_profile.get("name") or clean_email.split("@")[0]
            clean_name = "".join(
                c for c in raw_name.lower().replace(" ", "_") if c.isalnum() or c == "_"
            )[:40]
            username = clean_name or "learner"
            counter = 1
            base_username = username
            while await self._user_repo.get_user_by_username(username):
                username = f"{base_username}_{counter}"
                counter += 1

            random_pwd = secrets.token_urlsafe(32)
            hashed_pwd = hash_password(random_pwd)
            user = await self._user_repo.create_user(
                email=clean_email,
                username=username,
                hashed_password=hashed_pwd,
                role=UserRole.LEARNER,
                is_active=True,
            )

        # 3. Ensure ArtisanProfile is provisioned ONLY for users who already hold ARTISAN role
        if self._craft_repo and user.role == UserRole.ARTISAN:
            try:
                existing_profile = await self._craft_repo.get_artisan_by_user_id(user.id)
                if not existing_profile:
                    traditions = await self._craft_repo.list_traditions()
                    default_tradition_id = (
                        traditions[0].id
                        if traditions
                        else uuid.UUID("0192a000-0000-7000-8000-000000000004")
                    )
                    display_name = (
                        google_profile.get("name") or user.username.replace("_", " ").title()
                    )
                    await self._craft_repo.create_artisan(
                        tradition_id=default_tradition_id,
                        full_name=display_name,
                        user_id=user.id,
                        vernacular_name=None,
                    )
            except Exception as e:
                logger.warning(
                    "Could not auto-provision artisan profile for user %s: %s", user.id, e
                )

        return user
