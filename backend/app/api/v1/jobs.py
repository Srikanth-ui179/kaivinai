"""Asynchronous Job Progress API Routes (/v1/jobs/*).

Fulfills Phase 10 Section 9 & 26.7:
- GET /v1/jobs/{job_id}: Standardized async job progress and lifecycle query.
- Transport-independent state machine: PENDING, IN_PROGRESS, COMPLETED, FAILED, CANCELLED.
- Strictly non-leaking error envelopes and correlation ID preservation.
"""

import json
import logging
from datetime import datetime
from typing import Annotated, Any, Literal

import redis.asyncio as aioredis
from fastapi import APIRouter, Depends, Request, status
from pydantic import BaseModel, ConfigDict

from app.api.deps import get_redis, get_security_context
from app.core.errors import ErrorDetail, NotFoundError
from app.domain.base import utc_now
from app.domain.identity import SecurityContext

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/jobs", tags=["jobs"])


class AsyncJobResponse(BaseModel):
    """Standardized asynchronous job representation matching Phase 10 Section 26.7."""

    model_config = ConfigDict(extra="forbid")

    job_id: str
    job_type: str
    status: Literal["PENDING", "IN_PROGRESS", "COMPLETED", "FAILED", "CANCELLED"]
    created_at: datetime
    started_at: datetime | None = None
    completed_at: datetime | None = None
    progress: dict[str, Any] | None = None
    result_reference: str | None = None
    retry_state: dict[str, Any] | None = None
    error_detail: ErrorDetail | None = None
    correlation_id: str


@router.get(
    "/{job_id}",
    response_model=AsyncJobResponse,
    status_code=status.HTTP_200_OK,
    summary="Retrieve asynchronous job progress and status",
)
async def get_job_progress(
    job_id: str,
    request: Request,
    security_context: Annotated[SecurityContext, Depends(get_security_context)],
    redis_client: Annotated[aioredis.Redis, Depends(get_redis)],
) -> AsyncJobResponse:
    """Fetch status and progress for an asynchronous background job."""
    correlation_id = getattr(request.state, "correlation_id", "corr_unknown")

    # 1. Query Redis job cache
    try:
        raw_cached = await redis_client.get(f"job:{job_id}")
        if raw_cached:
            data = json.loads(raw_cached)
            return AsyncJobResponse.model_validate(data)
    except Exception as exc:
        logger.debug("Redis job lookup exception for %s: %s", job_id, exc)

    # 2. Check Celery task status if available
    try:
        from celery.result import AsyncResult

        from app.workers.celery_app import create_celery_app

        celery_app = create_celery_app()
        task_res = AsyncResult(job_id, app=celery_app)

        if task_res.state and task_res.state != "PENDING":
            status_map: dict[
                str, Literal["PENDING", "IN_PROGRESS", "COMPLETED", "FAILED", "CANCELLED"]
            ] = {
                "STARTED": "IN_PROGRESS",
                "RETRY": "IN_PROGRESS",
                "SUCCESS": "COMPLETED",
                "FAILURE": "FAILED",
                "REVOKED": "CANCELLED",
            }
            mapped_status = status_map.get(task_res.state, "IN_PROGRESS")
            result_ref = str(task_res.result) if mapped_status == "COMPLETED" else None

            return AsyncJobResponse(
                job_id=job_id,
                job_type="BACKGROUND_TASK",
                status=mapped_status,
                created_at=utc_now(),
                completed_at=utc_now()
                if mapped_status in ("COMPLETED", "FAILED", "CANCELLED")
                else None,
                result_reference=result_ref,
                correlation_id=correlation_id,
            )
    except Exception as exc:
        logger.debug("Celery task lookup exception for %s: %s", job_id, exc)

    # 3. If neither Redis nor active Celery state found, return 404
    raise NotFoundError(
        message=f"Job with ID '{job_id}' not found.",
        code="JOB_NOT_FOUND",
        details={"job_id": job_id},
    )
