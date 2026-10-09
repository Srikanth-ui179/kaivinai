"""Authoritative Celery application configuration and worker sandbox for Kaivinai.

Enforces:
1. Typed broker and result backend resolution with fail-fast fallback to Redis.
2. JSON-only task and result serialization (strictly prohibiting Python pickle).
3. Explicit queue topology: 'media_transcode', 'ai_extraction', and 'eval_offline'.
4. Task execution invariants: task tracking, late acknowledgment, prefetch limits,
   result expiration TTL, and bounded execution timeouts.
"""

from typing import Any

from celery import Celery
from kombu import Exchange, Queue

from app.core.config import get_settings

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
