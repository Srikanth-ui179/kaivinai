"""Authoritative Celery application configuration and worker sandbox for Kaivinai.

Enforces:
1. Typed broker and result backend resolution with fail-fast fallback to Redis.
2. JSON-only task and result serialization (strictly prohibiting Python pickle).
3. Explicit queue topology: 'media_transcode', 'ai_extraction', and 'eval_offline'.
4. Task execution invariants: task tracking, late acknowledgment, prefetch limits,
   result expiration TTL, and bounded execution timeouts.
"""

import logging
from typing import Any

from celery import Celery
from celery.signals import before_task_publish, task_failure, task_postrun, task_prerun
from kombu import Exchange, Queue

from app.core.config import get_settings
from app.core.logging import (
    get_correlation_id,
    reset_correlation_id,
    set_correlation_id,
    validate_and_sanitize_correlation_id,
)

logger = logging.getLogger(__name__)

# Authoritative queue names per INFRASTRUCTURE_ARCHITECTURE.md Section 10
QUEUE_MEDIA_TRANSCODE = "media_transcode"
QUEUE_AI_EXTRACTION = "ai_extraction"
QUEUE_EVAL_OFFLINE = "eval_offline"

# Direct exchanges for isolated queue routing
media_exchange = Exchange(QUEUE_MEDIA_TRANSCODE, type="direct")
ai_exchange = Exchange(QUEUE_AI_EXTRACTION, type="direct")
eval_exchange = Exchange(QUEUE_EVAL_OFFLINE, type="direct")

CELERY_QUEUES: tuple[Queue, ...] = (
    Queue(QUEUE_MEDIA_TRANSCODE, media_exchange, routing_key=QUEUE_MEDIA_TRANSCODE),
    Queue(QUEUE_AI_EXTRACTION, ai_exchange, routing_key=QUEUE_AI_EXTRACTION),
    Queue(QUEUE_EVAL_OFFLINE, eval_exchange, routing_key=QUEUE_EVAL_OFFLINE),
)

# Explicit routing table mapping task modules to dedicated queues
CELERY_ROUTES: dict[str, dict[str, str]] = {
    "app.workers.transcode_tasks.*": {"queue": QUEUE_MEDIA_TRANSCODE},
    "app.workers.extraction_tasks.*": {"queue": QUEUE_AI_EXTRACTION},
    "app.workers.embedding_tasks.*": {"queue": QUEUE_AI_EXTRACTION},
    "app.workers.eval_tasks.*": {"queue": QUEUE_EVAL_OFFLINE},
    "app.workers.sandbox.ping_worker": {"queue": QUEUE_MEDIA_TRANSCODE},
    "app.workers.sandbox.failing_sandbox_task": {"queue": QUEUE_MEDIA_TRANSCODE},
    "app.workers.sandbox.*": {"queue": QUEUE_MEDIA_TRANSCODE},
}


def create_celery_app(
    broker_url: str | None = None,
    result_backend: str | None = None,
    task_always_eager: bool = False,
    extra_config: dict[str, Any] | None = None,
) -> Celery:
    """Create and configure the Celery application instance.

    Uses settings from app.core.config with automatic fallback of Celery broker
    and result backend to REDIS_URL.
    """
    settings = get_settings()

    broker = broker_url or settings.CELERY_BROKER_URL or settings.REDIS_URL
    backend = result_backend or settings.CELERY_RESULT_BACKEND or settings.REDIS_URL

    app = Celery("kaivinai", broker=broker, backend=backend)

    config: dict[str, Any] = {
        # Serialization: STRICTLY JSON ONLY
        # Rejects pickle, yaml, msgpack or arbitrary bytecode execution
        "task_serializer": "json",
        "result_serializer": "json",
        "accept_content": ["json"],
        "event_serializer": "json",
        # Timezone & Localization
        "timezone": "UTC",
        "enable_utc": True,
        # Queue Topology & Routing
        "task_queues": CELERY_QUEUES,
        "task_default_queue": QUEUE_MEDIA_TRANSCODE,
        "task_default_exchange": QUEUE_MEDIA_TRANSCODE,
        "task_default_routing_key": QUEUE_MEDIA_TRANSCODE,
        "task_routes": CELERY_ROUTES,
        # Task Execution Invariants & Worker Reliability
        "task_track_started": True,
        "task_acks_late": True,
        "task_reject_on_worker_lost": True,
        "worker_prefetch_multiplier": 1,
        "result_expires": settings.CELERY_RESULT_EXPIRES,
        "task_time_limit": settings.CELERY_TASK_TIME_LIMIT,
        "task_soft_time_limit": settings.CELERY_TASK_SOFT_TIME_LIMIT,
        "broker_connection_retry_on_startup": True,
        # Eager Execution (testing flag)
        "task_always_eager": task_always_eager,
    }

    if extra_config:
        config.update(extra_config)

    app.conf.update(config)

    # Register task modules
    app.autodiscover_tasks(
        [
            "app.workers.sandbox",
            "app.workers.transcode_tasks",
            "app.workers.extraction_tasks",
            "app.workers.embedding_tasks",
            "app.workers.eval_tasks",
        ]
    )

    return app


# Default singleton application instance
celery_app = create_celery_app()

# Registry to track contextvar tokens per task for clean context isolation
_task_tokens: dict[str, Any] = {}


@before_task_publish.connect  # type: ignore[untyped-decorator]
def on_before_task_publish(
    sender: Any = None,
    headers: dict[str, Any] | None = None,
    body: Any = None,
    **kwargs: Any,
) -> None:
    """Inject current execution context correlation ID into Celery task headers on dispatch."""
    if headers is not None:
        active_corr_id = get_correlation_id()
        if active_corr_id and not headers.get("correlation_id"):
            headers["correlation_id"] = active_corr_id


@task_prerun.connect  # type: ignore[untyped-decorator]
def on_task_prerun(
    task_id: str | None = None,
    task: Any = None,
    args: Any = None,
    kwargs: Any = None,
    **extra: Any,
) -> None:
    """Extract correlation ID from Celery task headers and set in worker execution context."""
    corr_id: str | None = None
    if task and hasattr(task, "request") and task.request:
        headers = getattr(task.request, "headers", None)
        if headers and isinstance(headers, dict):
            corr_id = headers.get("correlation_id")
        if not corr_id and hasattr(task.request, "correlation_id"):
            corr_id = getattr(task.request, "correlation_id", None)

    sanitized = validate_and_sanitize_correlation_id(corr_id)
    token = set_correlation_id(sanitized)
    if task_id:
        _task_tokens[str(task_id)] = token

    logger.info(
        "Celery task execution started",
        extra={
            "event": "task_prerun",
            "task_id": str(task_id) if task_id else "unknown",
            "task_name": getattr(task, "name", str(task)),
            "correlation_id": sanitized,
        },
    )


@task_postrun.connect  # type: ignore[untyped-decorator]
def on_task_postrun(
    task_id: str | None = None,
    task: Any = None,
    retval: Any = None,
    state: str | None = None,
    **extra: Any,
) -> None:
    """Log structured task completion and reset worker execution context."""
    logger.info(
        "Celery task execution finished",
        extra={
            "event": "task_postrun",
            "task_id": str(task_id) if task_id else "unknown",
            "task_name": getattr(task, "name", str(task)),
            "state": state,
            "correlation_id": get_correlation_id(),
        },
    )
    if task_id and str(task_id) in _task_tokens:
        token = _task_tokens.pop(str(task_id))
        reset_correlation_id(token)


@task_failure.connect  # type: ignore[untyped-decorator]
def on_task_failure(
    task_id: str | None = None,
    exception: Exception | None = None,
    args: Any = None,
    kwargs: Any = None,
    traceback: Any = None,
    einfo: Any = None,
    **extra: Any,
) -> None:
    """Log structured task failure telemetry."""
    logger.error(
        "Celery task execution failed",
        extra={
            "event": "task_failure",
            "task_id": str(task_id) if task_id else "unknown",
            "error_type": type(exception).__name__ if exception else "UnknownException",
            "correlation_id": get_correlation_id(),
        },
        exc_info=einfo,
    )
