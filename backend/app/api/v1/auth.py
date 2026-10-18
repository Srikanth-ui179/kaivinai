"""Authentication & Session Management API Routes (/v1/auth/*).

Fulfills Phase 10 API Contracts Section 19 and Phase 12 Security Architecture:
- User registration with password hashing.
- Credential authentication and token pair issuance.
- Refresh token rotation.
- Token revocation / logout.
- Current authenticated user resolution.
"""

import time
import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, ConfigDict, Field

from app.api.deps import get_auth_service, get_current_user, get_token_header
from app.core.security import decode_jwt_token
from app.domain.identity import User, UserRole
from app.services.auth_service import AuthService

router = APIRouter(prefix="/auth", tags=["auth"])


# Request & Response Schemas
class RegisterRequest(BaseModel):
    """Payload for new user registration."""

    model_config = ConfigDict(extra="forbid")

    email: str = Field(..., description="Unique email address")
    username: str = Field(..., min_length=3, max_length=50, description="Unique username")
    password: str = Field(..., min_length=8, description="Account password (min 8 characters)")
    role: UserRole | None = Field(
        default=UserRole.LEARNER,
        description="Public registration role (unconditionally forced to LEARNER for security)",
    )


class LoginRequest(BaseModel):
    """Payload for user login."""

    model_config = ConfigDict(extra="forbid")

    username_or_email: str = Field(..., description="Account username or registered email")
    password: str = Field(..., description="Plaintext account password")


class RefreshTokenRequest(BaseModel):
    """Payload for session token refresh."""

    model_config = ConfigDict(extra="forbid")

    refresh_token: str = Field(..., description="Cryptographically signed refresh token")


class LogoutRequest(BaseModel):
    """Optional payload for logout specifying refresh token to revoke."""

    model_config = ConfigDict(extra="forbid")

    refresh_token: str | None = Field(default=None, description="Optional refresh token to revoke")


class GoogleAuthRequest(BaseModel):
    """Payload for Google OAuth code exchange or ID token authentication."""

    model_config = ConfigDict(extra="forbid")

    code: str | None = Field(default=None, description="Google OAuth authorization code")
    credential: str | None = Field(default=None, description="Google ID token credential")
    redirect_uri: str | None = Field(default=None, description="Client redirect URI")


class GoogleAuthUrlResponse(BaseModel):
    """Authoritative Google OAuth authorization URL response."""

    url: str


class TokenResponse(BaseModel):
    """Token pair response returned upon successful authentication or refresh."""

    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
    expires_at: int
    scopes: list[str]


class UserResponse(BaseModel):
    """Public representation of authenticated User entity.

    STRICT INVARIANT:
    Excludes password hashes, secrets, and internal persistence properties.
    """

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    username: str
    role: UserRole
    is_active: bool
    created_at: datetime


class LogoutResponse(BaseModel):
    """Response returned upon successful session revocation."""

    status: str = "logged_out"


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new user account",
)
async def register(
    payload: RegisterRequest,
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
) -> UserResponse:
    """Register a new user account with securely hashed credentials.

    Security Invariant:
    Public self-registration unconditionally assigns UserRole.LEARNER.
    Client-supplied roles (e.g. ARTISAN, CURATOR, ADMIN) are never trusted
    during public self-registration; privileged roles require separate onboarding.
    """
    user = await auth_service.register(
        email=payload.email,
        username=payload.username,
        password=payload.password,
        role=UserRole.LEARNER,
    )
    return UserResponse(
        id=user.id,
        email=user.email,
        username=user.username,
        role=user.role,
        is_active=user.is_active,
        created_at=user.created_at,
    )


@router.post(
    "/login",
    response_model=TokenResponse,
    status_code=status.HTTP_200_OK,
    summary="Authenticate user credentials",
)
async def login(
    payload: LoginRequest,
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
) -> TokenResponse:
    """Verify credentials and issue signed access and refresh tokens."""
    user = await auth_service.authenticate(
        username_or_email=payload.username_or_email,
        password=payload.password,
    )
    tokens = auth_service.create_token_pair(user)
    return TokenResponse(**tokens)


@router.post(
    "/refresh",
    response_model=TokenResponse,
    status_code=status.HTTP_200_OK,
    summary="Refresh an expired access token",
)
async def refresh_token(
    payload: RefreshTokenRequest,
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
) -> TokenResponse:
    """Exchange a valid refresh token for a new access and refresh token pair."""
    tokens = await auth_service.refresh_session(payload.refresh_token)
    return TokenResponse(**tokens)


@router.post(
    "/logout",
    response_model=LogoutResponse,
    status_code=status.HTTP_200_OK,
    summary="Revoke active authentication session",
)
async def logout(
    token: Annotated[str, Depends(get_token_header)],
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
    payload: LogoutRequest | None = None,
) -> LogoutResponse:
    """Revoke the current access token and optional refresh token."""
    # Revoke access token
    access_payload = decode_jwt_token(token)
    jti = access_payload.get("jti")
    exp = access_payload.get("exp")
    if jti and exp:
        now = int(time.time())
        ttl = max(1, exp - now)
        await auth_service.revoke_token(jti, ttl)

    # Revoke optional refresh token
    if payload and payload.refresh_token:
        refresh_payload = decode_jwt_token(payload.refresh_token)
        r_jti = refresh_payload.get("jti")
        r_exp = refresh_payload.get("exp")
        if r_jti and r_exp:
            now = int(time.time())
            r_ttl = max(1, r_exp - now)
            await auth_service.revoke_token(r_jti, r_ttl)

    return LogoutResponse(status="logged_out")


@router.get(
    "/me",
    response_model=UserResponse,
    status_code=status.HTTP_200_OK,
    summary="Get current authenticated user profile",
)
async def get_me(
    current_user: Annotated[User, Depends(get_current_user)],
) -> UserResponse:
    """Return profile of currently authenticated caller."""
    return UserResponse(
        id=current_user.id,
        email=current_user.email,
        username=current_user.username,
        role=current_user.role,
        is_active=current_user.is_active,
        created_at=current_user.created_at,
    )


@router.get(
    "/google/url",
    response_model=GoogleAuthUrlResponse,
    status_code=status.HTTP_200_OK,
    summary="Get Google OAuth authorization URL",
)
async def get_google_auth_url(
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
    redirect_uri: str | None = None,
) -> GoogleAuthUrlResponse:
    """Generate Google OAuth 2.0 authorization URL."""
    url = auth_service.get_google_auth_url(redirect_uri=redirect_uri)
    return GoogleAuthUrlResponse(url=url)


@router.post(
    "/google",
    response_model=TokenResponse,
    status_code=status.HTTP_200_OK,
    summary="Authenticate with Google OAuth",
)
async def authenticate_google(
    payload: GoogleAuthRequest,
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
) -> TokenResponse:
    """Verify Google OAuth authorization code or ID token and issue token pair."""
    user = await auth_service.authenticate_google(
        code=payload.code,
        credential=payload.credential,
        redirect_uri=payload.redirect_uri,
    )
    tokens = auth_service.create_token_pair(user)
    return TokenResponse(**tokens)

