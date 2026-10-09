"""Worker sandbox task definitions, payload safety verification, and failure handling.

Provides:
1. Minimal worker sandbox health-probe task (ping_worker).
2. Reusable task base class enforcing payload safety, exponential backoff, and dead-letter reporting.
3. Controlled failure task for testing retry caps and transition to FAILED state.
"""

import json
import logging
import random
import re
from datetime import UTC, datetime
from typing import Any

import redis
from celery import Task

from app.core.config import get_settings
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)

# Redis dead-letter queue key for exhausted or unrecoverable background tasks
DEAD_LETTER_KEY = "kaivinai:dead_letter_queue"

_JSON_PRIMITIVES: tuple[type, ...] = (str, int, float, bool, type(None))

_CAMEL_RE1 = re.compile(r"([A-Z]+)([A-Z][a-z])")
_CAMEL_RE2 = re.compile(r"([a-z\d])([A-Z])")
_SPLIT_RE = re.compile(r"[^a-z0-9]+")

_CREDENTIAL_SEGMENTS: frozenset[str] = frozenset(
    {
        "password",
        "passwords",
        "passwd",
        "secret",
        "secrets",
        "token",
        "tokens",
        "key",
        "keys",
        "credential",
        "credentials",
        "auth",
        "authorization",
        "apikey",
        "apikeys",
    }
)


def validate_safe_payload(data: Any) -> None:
    """Validate that task arguments contain strictly JSON-serializable primitives.

    Performs recursive descent across dicts, lists, and tuples. Cycle detection
    is achieved by tracking the set of visited container object IDs; primitive
    types (str, int, float, bool, None) are not tracked because they are either
    interned or value types and cannot form cycles.

    Rejects:
    - ORM sessions and SQLAlchemy model instances (at any nesting depth)
    - Database connection objects and file handles / streams (at any nesting depth)
    - Raw media binary payloads: bytes and bytearray (at any nesting depth)
    - Sensitive credential or secret keys in any nested dictionary
    - Non-JSON-serializable arbitrary Python objects (caught by type check and
      confirmed by a final json.dumps fence)
    - Cyclic object graphs (safely terminated, not infinite recursion)

    Does NOT log the values of credential keys or secrets.
    """

    def _inspect(item: Any, seen: set[int]) -> None:  # noqa: C901
        """Recursively validate a single item.

        Args:
            item: The object to validate.
            seen: Set of id()s of container objects already on the current
                  inspection path; prevents infinite recursion on cycles.
        """
        # --- Prohibited structural types (checked before primitives) ---
        if isinstance(item, (bytes, bytearray)):
            raise ValueError(
                "Unsafe task payload: raw binary media bytes detected. "
                "Media must be referenced via storage tokens, not raw bytes in task payloads."
            )

        if hasattr(item, "read") and callable(item.read):
            raise ValueError("Unsafe task payload: file handle or I/O stream detected.")

        if hasattr(item, "_sa_instance_state") or (
            hasattr(item, "execute") and hasattr(item, "commit")
        ):
            raise ValueError(
                "Unsafe task payload: SQLAlchemy model or ORM session object detected."
            )

        # --- Safe JSON primitives - no further inspection needed ---
        if isinstance(item, _JSON_PRIMITIVES):
            return

        # --- Container types - recurse with cycle guard ---
        item_id = id(item)
        if item_id in seen:
            raise ValueError(
                "Unsafe task payload: cyclic object reference detected. "
                "Task payloads must be acyclic JSON-serializable structures."
            )
        seen = seen | {item_id}  # immutable update - does not mutate caller's set

        if isinstance(item, dict):
            for k, v in item.items():
                # Normalize key to detect credential tokens on identifier/word boundaries
                # (rejects 'password', 'api_key', 'access_token', 'client_secret', 'Authorization',
                # but accepts harmless keys containing substrings like 'keyboard', 'author', 'monkey')
                s = _CAMEL_RE1.sub(r"\1_\2", str(k))
                s = _CAMEL_RE2.sub(r"\1_\2", s).lower()
                segments = set(_SPLIT_RE.split(s))
                if bool(segments & _CREDENTIAL_SEGMENTS):
                    raise ValueError(
                        f"Unsafe task payload: detected sensitive credential key '{k}'."
                    )
                _inspect(v, seen)
            return

        if isinstance(item, (list, tuple)):
            for element in item:
                _inspect(element, seen)
            return

        # --- Catch-all: any other non-primitive, non-container type is rejected ---
        raise ValueError(
            f"Unsafe task payload: non-JSON-serializable object of type "
            f"'{type(item).__name__}' detected. Task payloads must contain only "
            "JSON-compatible primitives, dicts, lists, and tuples."
        )

    _inspect(data, set())

    # Final fence: confirm the entire structure round-trips through json.dumps.
    # This catches edge cases the structural walk may not cover (e.g., custom
    # __iter__ implementations that produce non-serializable items lazily).
    try:
        json.dumps(data)
    except (TypeError, ValueError) as exc:
        raise ValueError(
            f"Unsafe task payload: arguments must be JSON-serializable primitives. Rejection: {exc}"
        ) from exc


def record_dead_letter(
    task_id: str,
    task_name: str,
    args: tuple[Any, ...],
    kwargs: dict[str, Any],
    exception: Exception | str,
    retries: int,
    redis_url: str | None = None,
) -> dict[str, Any]:
    """Record an exhausted failed task into the dead-letter list in Redis.

    Distinguishes the recorded FAILED state in the Celery result backend
    from explicit dead-letter capture for operational inspection and auditing.

    Architectural Limitation:
    Dead-letter records in Redis are transient operational logs (in-memory list).
    If Redis fails, disconnects, or experiences key eviction, dead-letter records
    can be lost. Long-term durable tracking of failed operations relies on
    PostgreSQL system-of-record state (e.g., ExtractionRun tables in Stage 14/16),
    not transient Redis message broker queues.
    """
    record: dict[str, Any] = {
        "task_id": task_id,
        "task_name": task_name,
        "args": list(args),
        "kwargs": kwargs,
        "exception": str(exception),
        "retries": retries,
        "timestamp": datetime.now(UTC).isoformat(),
    }
    logger.error(
        "Task %s (id=%s) exhausted retry limit (%d). Routing to dead-letter queue: %s",
        task_name,
        task_id,
        retries,
        exception,
    )
    url = redis_url or get_settings().REDIS_URL
    try:
        r = redis.Redis.from_url(url)
        r.rpush(DEAD_LETTER_KEY, json.dumps(record))
    except Exception as exc:
        logger.error(
            "Failed to persist dead-letter record into Redis for task %s: %s",
            task_id,
            exc,
            exc_info=True,
        )

    return record


class SandboxBaseTask(Task):  # type: ignore[misc]
    """Base Celery task enforcing payload safety, exponential backoff, and dead-lettering."""

    abstract = True
    max_retries = 3
    default_retry_delay = 1.0

    def __call__(self, *args: Any, **kwargs: Any) -> Any:
        """Validate payload safety before executing task logic."""
        validate_safe_payload({"args": args, "kwargs": kwargs})
        return super().__call__(*args, **kwargs)

    def on_failure(
        self,
        exc: Exception,
        task_id: str,
        args: tuple[Any, ...],
        kwargs: dict[str, Any],
        einfo: Any,
    ) -> None:
        """Invoked when a task fails and exhausts all retries."""
        record_dead_letter(
            task_id=task_id,
            task_name=self.name,
            args=args,
            kwargs=kwargs,
            exception=exc,
            retries=self.request.retries,
        )
        super().on_failure(exc, task_id, args, kwargs, einfo)


@celery_app.task(  # type: ignore[untyped-decorator]
    bind=True,
    base=SandboxBaseTask,
    name="app.workers.sandbox.ping_worker",
)
def ping_worker(self: Task, payload: dict[str, Any] | None = None) -> dict[str, Any]:
    """Minimal worker sandbox health-probe task.

    Demonstrates task dispatch, processing, and status reporting via Redis.
    """
    echo_data = payload or {}
    return {
        "status": "ok",
        "pong": True,
        "task_id": self.request.id,
        "worker": self.request.hostname or "sandbox_worker",
        "timestamp": datetime.now(UTC).isoformat(),
        "echo": echo_data,
    }


@celery_app.task(  # type: ignore[untyped-decorator]
    bind=True,
    base=SandboxBaseTask,
    name="app.workers.sandbox.failing_sandbox_task",
    max_retries=2,
    default_retry_delay=1.0,
)
def failing_sandbox_task(
    self: Task,
    fail_until_attempt: int = 999,
    retry_delay: float = 1.0,
) -> dict[str, Any]:
    """Demonstrates exponential backoff, retry caps, and transition to FAILED state."""
    attempt = self.request.retries + 1
    if attempt < fail_until_attempt:
        # Exponential backoff with jitter
        jitter = random.uniform(0.01, 0.05)
        backoff_delay = min((retry_delay * (2**self.request.retries)) + jitter, 60.0)
        raise self.retry(
            exc=RuntimeError(f"Simulated transient failure on attempt {attempt}"),
            countdown=backoff_delay,
        )
    return {"status": "ok", "attempt": attempt}
