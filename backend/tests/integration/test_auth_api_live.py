"""Live integration tests for Authentication & Session API (/v1/auth/*).

Validates end-to-end HTTP request/response flows against live PostgreSQL and Redis:
- User registration, duplicate conflict prevention, and credential hashing.
- Login and token pair generation.
- Access to /v1/auth/me protected endpoint.
- Refresh token rotation.
- Token revocation on logout.
- Unified error response envelope compliance.
"""

import asyncio
import uuid
from collections.abc import Generator

import httpx
import pytest
from httpx import ASGITransport

from app.core.redis import check_redis_health
from app.db.session import check_database_health, dispose_engine
from app.main import create_app


@pytest.fixture(autouse=True)
def cleanup_database_engine() -> Generator[None, None, None]:
    """Ensure clean async engine disposal across test event loops."""
    yield
    asyncio.run(dispose_engine())


@pytest.mark.asyncio
async def test_live_auth_full_lifecycle() -> None:
    """Validate full registration, login, profile query, refresh, and logout lifecycle."""
    if not await check_database_health() or not await check_redis_health():
        pytest.skip(
            "Local PostgreSQL or Redis backing service is offline; skipping live auth API test."
        )

    app = create_app()
    unique_suffix = uuid.uuid4().hex[:8]
    email = f"artisan_{unique_suffix}@thanjavur.in"
    username = f"master_{unique_suffix}"
    password = "SecureCraftPass123!"

    async with httpx.AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://testserver",
    ) as client:
        # 1. Register new user
        reg_resp = await client.post(
            "/v1/auth/register",
            json={
                "email": email,
                "username": username,
                "password": password,
                "role": "ARTISAN",
            },
        )
        assert reg_resp.status_code == 201, reg_resp.text
        user_data = reg_resp.json()
        assert user_data["email"] == email
        assert user_data["username"] == username
        assert user_data["role"] == "ARTISAN"
        assert user_data["is_active"] is True
        assert "password" not in user_data
        assert "hashed_password" not in user_data

        # 2. Duplicate registration returns 409 Conflict with standard error envelope
        dupe_resp = await client.post(
            "/v1/auth/register",
            json={
                "email": email,
                "username": f"other_{unique_suffix}",
                "password": password,
            },
        )
        assert dupe_resp.status_code == 409
        dupe_error = dupe_resp.json()
        assert "error" in dupe_error
        assert dupe_error["error"]["category"] == "CONFLICT"
        assert dupe_error["error"]["code"] == "EMAIL_ALREADY_EXISTS"

        # 3. Login with wrong password returns 401 Unauthorized
        bad_login = await client.post(
            "/v1/auth/login",
            json={"username_or_email": email, "password": "WrongPassword999!"},
        )
        assert bad_login.status_code == 401
        bad_error = bad_login.json()
        assert bad_error["error"]["category"] == "AUTHENTICATION_ERROR"
        assert bad_error["error"]["code"] == "INVALID_CREDENTIALS"

        # 4. Login with correct password returns 200 OK with token pair
        login_resp = await client.post(
            "/v1/auth/login",
            json={"username_or_email": email, "password": password},
        )
        assert login_resp.status_code == 200
        token_data = login_resp.json()
        assert "access_token" in token_data
        assert "refresh_token" in token_data
        assert token_data["token_type"] == "bearer"
        access_token = token_data["access_token"]
        refresh_token = token_data["refresh_token"]

        # 5. Access /v1/auth/me without authorization header returns 401
        unauth_resp = await client.get("/v1/auth/me")
        assert unauth_resp.status_code == 401
        assert unauth_resp.json()["error"]["code"] == "AUTHENTICATION_REQUIRED"

        # 6. Access /v1/auth/me with valid access token returns 200 OK
        me_resp = await client.get(
            "/v1/auth/me",
            headers={"Authorization": f"Bearer {access_token}"},
        )
        assert me_resp.status_code == 200
        me_data = me_resp.json()
        assert me_data["id"] == user_data["id"]
        assert me_data["email"] == email

        # 7. Refresh token rotation exchanges refresh token for new tokens
        refresh_resp = await client.post(
            "/v1/auth/refresh",
            json={"refresh_token": refresh_token},
        )
        assert refresh_resp.status_code == 200
        new_token_data = refresh_resp.json()
        new_access_token = new_token_data["access_token"]
        assert new_access_token != access_token

        # 8. Old refresh token cannot be reused (rotation revoked it)
        reuse_resp = await client.post(
            "/v1/auth/refresh",
            json={"refresh_token": refresh_token},
        )
        assert reuse_resp.status_code == 401

        # 9. Logout revokes the access token
        logout_resp = await client.post(
            "/v1/auth/logout",
            headers={"Authorization": f"Bearer {new_access_token}"},
        )
        assert logout_resp.status_code == 200
        assert logout_resp.json()["status"] == "logged_out"

        # 10. Accessing /v1/auth/me with revoked token returns 401 Unauthorized
        revoked_me_resp = await client.get(
            "/v1/auth/me",
            headers={"Authorization": f"Bearer {new_access_token}"},
        )
        assert revoked_me_resp.status_code == 401
        assert revoked_me_resp.json()["error"]["code"] == "TOKEN_REVOKED"
