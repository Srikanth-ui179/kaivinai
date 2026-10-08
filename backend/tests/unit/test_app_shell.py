"""Unit tests for FastAPI monolith application shell, middleware, and health probes."""

from unittest.mock import AsyncMock, patch

import pytest
from fastapi import APIRouter, FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel

from app.core.config import Settings
from app.core.errors import AppError, ErrorCategory
from app.main import create_app


@pytest.fixture
def test_app() -> FastAPI:
    """Create a FastAPI instance with test settings."""
    settings = Settings(
        ENVIRONMENT="test",
        SECRET_KEY="test-secret-key-that-is-at-least-32-chars-long",
        CORS_ORIGINS=["http://testserver", "http://localhost:3000"],
    )
    return create_app(settings=settings)


@pytest.fixture
def test_client(test_app: FastAPI) -> TestClient:
    """Create a TestClient with test settings."""
    return TestClient(test_app)


def test_app_initialization_metadata(test_app: FastAPI) -> None:
    """Verify application title, version, and settings binding."""
    assert test_app.title == "Kaivinai"
    assert test_app.version == "0.1.0"
    assert test_app.state.settings.ENVIRONMENT == "test"


def test_cors_middleware_headers(test_client: TestClient) -> None:
    """Verify CORS preflight and access-control headers."""
    response = test_client.options(
        "/health/live",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert response.status_code == 200
    assert response.headers.get("access-control-allow-origin") == "http://localhost:3000"


def test_correlation_id_generation_when_missing(test_client: TestClient) -> None:
    """Verify X-Correlation-ID is generated and returned when not provided by client."""
    response = test_client.get("/health/live")
    assert response.status_code == 200
    corr_id = response.headers.get("X-Correlation-ID")
    assert corr_id is not None
    assert corr_id.startswith("corr_")


def test_correlation_id_preservation_when_provided(test_client: TestClient) -> None:
    """Verify incoming X-Correlation-ID is preserved and echoed in response."""
    custom_corr = "corr_custom_test_trace_123"
    response = test_client.get("/health/live", headers={"X-Correlation-ID": custom_corr})
    assert response.status_code == 200
    assert response.headers.get("X-Correlation-ID") == custom_corr


def test_not_found_standard_error_envelope(test_client: TestClient) -> None:
    """Verify 404 responses conform to standardized Phase 10 APIError envelope."""
    response = test_client.get("/non-existent-route")
    assert response.status_code == 404
    data = response.json()
    assert "error" in data
    err = data["error"]
    assert err["code"] == "NOT_FOUND"
    assert err["category"] == ErrorCategory.NOT_FOUND
    assert err["http_status"] == 404
    assert "correlation_id" in err


def test_validation_error_standard_envelope(test_app: FastAPI, test_client: TestClient) -> None:
    """Verify request validation errors return 422 with standardized details."""

    class SampleBody(BaseModel):
        name: str
        age: int

    test_router = APIRouter()

    @test_router.post("/test-validation")
    async def sample_endpoint(payload: SampleBody) -> dict[str, str]:
        return {"status": "ok"}

    test_app.include_router(test_router)

    response = test_client.post("/test-validation", json={"name": "test", "age": "not-an-int"})
    assert response.status_code == 422
    data = response.json()
    assert "error" in data
    err = data["error"]
    assert err["code"] == "REQUEST_VALIDATION_FAILED"
    assert err["category"] == ErrorCategory.VALIDATION_ERROR
    assert "details" in err
    assert "validation_errors" in err["details"]


def test_app_error_custom_envelope(test_app: FastAPI, test_client: TestClient) -> None:
    """Verify custom AppError exceptions map to unified error response."""
    test_router = APIRouter()

    @test_router.get("/test-custom-error")
    async def error_endpoint() -> None:
        raise AppError(
            message="Custom domain failure",
            code="CUSTOM_DOMAIN_ERROR",
            category=ErrorCategory.AUTHORIZATION_ERROR,
            http_status=403,
            details={"reason": "scope_restricted"},
        )

    test_app.include_router(test_router)

    response = test_client.get("/test-custom-error")
    assert response.status_code == 403
    data = response.json()
    assert "error" in data
    err = data["error"]
    assert err["code"] == "CUSTOM_DOMAIN_ERROR"
    assert err["category"] == "AUTHORIZATION_ERROR"
    assert err["details"] == {"reason": "scope_restricted"}


def test_unhandled_exception_sanitization(test_app: FastAPI) -> None:
    """Verify unhandled exceptions return 500 without leaking internal details."""
    test_router = APIRouter()

    @test_router.get("/test-crash")
    async def crash_endpoint() -> None:
        raise RuntimeError("Sensitive internal database connection password=secret_pw")

    test_app.include_router(test_router)

    # Use a client with raise_server_exceptions=False to assert the HTTP 500 response
    safe_client = TestClient(test_app, raise_server_exceptions=False)
    response = safe_client.get("/test-crash")
    assert response.status_code == 500
    data = response.json()
    assert "error" in data
    err = data["error"]
    assert err["code"] == "INTERNAL_SERVER_ERROR"
    assert "secret_pw" not in str(data)
    assert err["message"] == "An unexpected internal server error occurred"


def test_liveness_probe_endpoint(test_client: TestClient) -> None:
    """Verify GET /health/live returns HTTP 200 alive."""
    response = test_client.get("/health/live")
    assert response.status_code == 200
    assert response.json() == {"status": "alive"}


@patch("app.api.health.check_database_health", new_callable=AsyncMock)
@patch("app.api.health.check_redis_health", new_callable=AsyncMock)
def test_readiness_probe_all_healthy(
    mock_redis: AsyncMock, mock_db: AsyncMock, test_client: TestClient
) -> None:
    """Verify GET /health/ready returns HTTP 200 when both DB and Redis are healthy."""
    mock_db.return_value = True
    mock_redis.return_value = True

    response = test_client.get("/health/ready")
    assert response.status_code == 200
    data = response.json()
    assert data == {
        "status": "ready",
        "database": "connected",
        "redis": "connected",
    }


@patch("app.api.health.check_database_health", new_callable=AsyncMock)
@patch("app.api.health.check_redis_health", new_callable=AsyncMock)
def test_readiness_probe_database_down(
    mock_redis: AsyncMock, mock_db: AsyncMock, test_client: TestClient
) -> None:
    """Verify GET /health/ready returns HTTP 503 when database is unreachable."""
    mock_db.return_value = False
    mock_redis.return_value = True

    response = test_client.get("/health/ready")
    assert response.status_code == 503
    data = response.json()
    assert data == {
        "status": "not_ready",
        "database": "disconnected",
        "redis": "connected",
    }
    # Ensure zero credentials or internal URLs leak
    assert "postgres" not in str(data)
    assert "5432" not in str(data)


@patch("app.api.health.check_database_health", new_callable=AsyncMock)
@patch("app.api.health.check_redis_health", new_callable=AsyncMock)
def test_readiness_probe_redis_down(
    mock_redis: AsyncMock, mock_db: AsyncMock, test_client: TestClient
) -> None:
    """Verify GET /health/ready returns HTTP 503 when Redis is unreachable."""
    mock_db.return_value = True
    mock_redis.return_value = False

    response = test_client.get("/health/ready")
    assert response.status_code == 503
    data = response.json()
    assert data == {
        "status": "not_ready",
        "database": "connected",
        "redis": "disconnected",
    }
    assert "redis" in data
    assert "6379" not in str(data)


@patch("app.api.health.check_database_health", new_callable=AsyncMock)
@patch("app.api.health.check_redis_health", new_callable=AsyncMock)
def test_readiness_probe_all_down(
    mock_redis: AsyncMock, mock_db: AsyncMock, test_client: TestClient
) -> None:
    """Verify GET /health/ready returns HTTP 503 when both DB and Redis are unreachable."""
    mock_db.return_value = False
    mock_redis.return_value = False

    response = test_client.get("/health/ready")
    assert response.status_code == 503
    data = response.json()
    assert data == {
        "status": "not_ready",
        "database": "disconnected",
        "redis": "disconnected",
    }
