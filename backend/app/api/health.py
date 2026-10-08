"""Authoritative Health Probes for FastAPI Monolith Shell.

Fulfills Phase 13 Section 6.2 & Phase 14 Stage 08:
- GET /health/live: Basic liveness probe returning {"status": "alive"}.
- GET /health/ready: Deep readiness probe verifying active PostgreSQL & Redis connections.
  Returns HTTP 200 {"status": "ready", "database": "connected", "redis": "connected"}
  or HTTP 503 {"status": "not_ready", "database": "...", "redis": "..."}
  without exposing connection strings, passwords, server versions, or IP addresses.
"""

from fastapi import APIRouter, Response, status
from pydantic import BaseModel

from app.core.redis import check_redis_health
from app.db.session import check_database_health

router = APIRouter()


class LivenessResponse(BaseModel):
    """Payload returned by GET /health/live."""

    status: str = "alive"


class ReadinessResponse(BaseModel):
    """Payload returned by GET /health/ready."""

    status: str
    database: str
    redis: str


@router.get(
    "/live",
    response_model=LivenessResponse,
    status_code=status.HTTP_200_OK,
    summary="Liveness Probe",
)
async def liveness_probe() -> LivenessResponse:
    """Basic process liveness probe confirming FastAPI event loop responsiveness."""
    return LivenessResponse(status="alive")


@router.get(
    "/ready",
    response_model=ReadinessResponse,
    responses={
        status.HTTP_200_OK: {"model": ReadinessResponse, "description": "System ready"},
        status.HTTP_503_SERVICE_UNAVAILABLE: {
            "model": ReadinessResponse,
            "description": "Dependencies unavailable",
        },
    },
    summary="Readiness Probe",
)
async def readiness_probe(response: Response) -> ReadinessResponse:
    """Deep readiness probe verifying PostgreSQL and Redis backing service connectivity."""
    db_ok = await check_database_health()
    redis_ok = await check_redis_health()

    if db_ok and redis_ok:
        return ReadinessResponse(
            status="ready",
            database="connected",
            redis="connected",
        )

    response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return ReadinessResponse(
        status="not_ready",
        database="connected" if db_ok else "disconnected",
        redis="connected" if redis_ok else "disconnected",
    )
