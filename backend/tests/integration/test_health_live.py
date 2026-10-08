"""Integration tests verifying FastAPI health probes against live backing services."""

import asyncio
from collections.abc import Generator

import pytest
from httpx import ASGITransport, AsyncClient

from app.core.config import get_settings
from app.core.redis import check_redis_health
from app.db.session import check_database_health, dispose_engine
from app.main import app


@pytest.fixture(autouse=True)
def cleanup_engine_after_test() -> Generator[None, None, None]:
    """Ensure engine pool is cleanly disposed after each live test."""
    yield
    asyncio.run(dispose_engine())


@pytest.mark.asyncio
async def test_live_backing_services_direct_health() -> None:
    """Verify direct async connectivity to live PostgreSQL and Redis."""
    settings = get_settings()
    db_healthy = await check_database_health()
    if not db_healthy:
        pytest.skip("Live PostgreSQL database is not reachable at DATABASE_URL")

    redis_healthy = await check_redis_health(redis_url=settings.REDIS_URL)
    if not redis_healthy:
        pytest.skip("Live Redis instance is not reachable at REDIS_URL")

    assert db_healthy is True
    assert redis_healthy is True


@pytest.mark.asyncio
async def test_live_health_endpoints_via_asgi_client() -> None:
    """Verify live GET /health/live and /health/ready over ASGI transport."""
    db_healthy = await check_database_health()
    redis_healthy = await check_redis_health()
    if not (db_healthy and redis_healthy):
        pytest.skip("Live backing services not ready for live ASGI probe testing")

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Test /health/live
        live_resp = await client.get("/health/live")
        assert live_resp.status_code == 200
        assert live_resp.json() == {"status": "alive"}
        assert live_resp.headers.get("X-Correlation-ID") is not None

        # 2. Test /health/ready
        ready_resp = await client.get("/health/ready")
        assert ready_resp.status_code == 200
        data = ready_resp.json()
        assert data == {
            "status": "ready",
            "database": "connected",
            "redis": "connected",
        }
        assert ready_resp.headers.get("X-Correlation-ID") is not None
