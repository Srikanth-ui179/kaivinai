"""Live integration tests for Celery worker dispatch and Redis message transport.

Verifies:
1. Actual asynchronous dispatch through Redis broker (task_always_eager is False).
2. Broker queue message inspection directly in Redis.
3. Live end-to-end task execution and result reporting with a background Celery worker.
4. Bounded retry caps and dead-letter queue recording upon retry exhaustion.
"""

import json
import os
import subprocess
import sys
import tempfile
import time
from collections.abc import Generator
from pathlib import Path
from typing import Any

import pytest
import redis

from app.core.config import get_settings
from app.workers.celery_app import QUEUE_MEDIA_TRANSCODE, celery_app
from app.workers.sandbox import (
    DEAD_LETTER_KEY,
    failing_sandbox_task,
    ping_worker,
)

REPO_ROOT = Path(__file__).resolve().parent.parent.parent.parent
BACKEND_DIR = REPO_ROOT / "backend"


@pytest.fixture
def redis_client() -> redis.Redis:
    """Fixture providing a direct Redis client connected to the local development stack."""
    settings = get_settings()
    try:
        client: redis.Redis = redis.Redis.from_url(
            settings.REDIS_URL,
            decode_responses=True,
            socket_connect_timeout=1.0,
            socket_timeout=1.0,
        )
        if not client.ping():
            pytest.skip(
                f"Local Redis backing service is offline at {settings.REDIS_URL}; "
                "skipping live Celery test."
            )
    except Exception:
        pytest.skip(
            f"Local Redis backing service is offline at {settings.REDIS_URL}; "
            "skipping live Celery test."
        )
    return client


@pytest.fixture(scope="module")
def live_celery_worker() -> Generator[subprocess.Popen[bytes], None, None]:
    """Module-scoped fixture spawning a live Celery worker subprocess consuming from all queues."""
    settings = get_settings()
    try:
        test_client: redis.Redis = redis.Redis.from_url(
            settings.REDIS_URL,
            decode_responses=True,
            socket_connect_timeout=1.0,
            socket_timeout=1.0,
        )
        if not test_client.ping():
            pytest.skip(
                f"Local Redis backing service is offline at {settings.REDIS_URL}; "
                "skipping live Celery worker test."
            )
    except Exception:
        pytest.skip(
            f"Local Redis backing service is offline at {settings.REDIS_URL}; "
            "skipping live Celery worker test."
        )
    log_file = tempfile.TemporaryFile()
    proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "celery",
            "-A",
            "app.workers.celery_app",
            "worker",
            "-Q",
            "media_transcode,ai_extraction,eval_offline",
            "--pool=solo",
            "--concurrency=1",
            "-l",
            "warning",
        ],
        cwd=str(BACKEND_DIR),
        env={**os.environ, "PYTHONPATH": f"{REPO_ROOT}{os.pathsep}{BACKEND_DIR}"},
        stdout=log_file,
        stderr=log_file,
    )
    # Allow worker startup and queue registration
    time.sleep(2.5)
    if proc.poll() is not None:
        returncode = proc.poll()
        log_file.seek(0)
        output_bytes = log_file.read()
        raise RuntimeError(
            f"Celery worker subprocess exited unexpectedly with code {returncode}: "
            f"{output_bytes.decode('utf-8', errors='replace')}"
        )

    try:
        yield proc
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5.0)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
        log_file.close()


def test_live_redis_broker_message_dispatch(redis_client: redis.Redis) -> None:
    """Verify asynchronous dispatch enqueues genuine messages into Redis list without worker.

    Uses a dedicated probe queue without active consumers so that the test is completely
    independent of test execution order or running worker state.
    """
    # Strict invariant: Must NOT be eager in live integration tests
    assert celery_app.conf.task_always_eager is False

    dispatch_probe_queue = "test_broker_dispatch_probe"
    redis_client.delete(dispatch_probe_queue)

    test_trace = f"live-trace-{time.time()}"
    async_result = ping_worker.apply_async(
        kwargs={"payload": {"trace": test_trace}},
        queue=dispatch_probe_queue,
    )

    task_id = async_result.id
    assert task_id is not None

    try:
        # Inspect Redis queue directly
        queue_len = redis_client.llen(dispatch_probe_queue)
        assert queue_len > 0

        # Pop message to verify serialization format
        raw_message = redis_client.lpop(dispatch_probe_queue)
        assert raw_message is not None
        assert isinstance(raw_message, (str, bytes))

        parsed = json.loads(raw_message)
        # Kombu message structure
        assert parsed["headers"]["task"] == "app.workers.sandbox.ping_worker"
        assert parsed["headers"]["id"] == task_id
        assert parsed["properties"]["delivery_info"]["routing_key"] == dispatch_probe_queue
    finally:
        redis_client.delete(dispatch_probe_queue)


def test_live_worker_round_trip_execution(
    live_celery_worker: Any,
    redis_client: redis.Redis,
) -> None:
    """Verify end-to-end task execution and result backend reporting through Redis."""
    assert celery_app.conf.task_always_eager is False

    test_payload = {"test_marker": "round_trip_success", "timestamp": time.time()}
    async_result = ping_worker.apply_async(
        kwargs={"payload": test_payload},
        queue=QUEUE_MEDIA_TRANSCODE,
    )

    try:
        # Await result from Redis backend
        result = async_result.get(timeout=10.0)

        assert result["status"] == "ok"
        assert result["pong"] is True
        assert result["echo"] == test_payload
        assert result["task_id"] == async_result.id
        assert async_result.state == "SUCCESS"
    finally:
        redis_client.delete(f"celery-task-meta-{async_result.id}")


def test_live_worker_retry_exhaustion_and_dead_letter(
    live_celery_worker: Any,
    redis_client: redis.Redis,
) -> None:
    """Verify tasks that exhaust retries transition to FAILED and record dead-letter entry."""
    assert celery_app.conf.task_always_eager is False

    # Purge any old dead-letter entries
    redis_client.delete(DEAD_LETTER_KEY)

    # Dispatch task doomed to exhaust max_retries (max_retries=2, retry_delay=0.05)
    async_result = failing_sandbox_task.apply_async(
        kwargs={"fail_until_attempt": 999, "retry_delay": 0.05},
        queue=QUEUE_MEDIA_TRANSCODE,
    )

    try:
        # Task must fail
        with pytest.raises(RuntimeError):
            async_result.get(timeout=20.0)

        # Invariant 1: Celery result backend records FAILURE state
        assert async_result.state == "FAILURE"

        # Invariant 2: Explicit dead-letter entry is recorded in Redis
        matching_record: dict[str, Any] | None = None
        for _ in range(25):
            raw_items = redis_client.lrange(DEAD_LETTER_KEY, 0, -1)
            for item in raw_items:
                raw_str = item if isinstance(item, str) else item.decode("utf-8")
                try:
                    candidate = json.loads(raw_str)
                    if candidate.get("task_id") == async_result.id:
                        matching_record = candidate
                        break
                except (json.JSONDecodeError, TypeError):
                    continue
            if matching_record:
                break
            time.sleep(0.1)

        assert matching_record is not None, "Dead-letter entry was not found in Redis"
        assert matching_record["task_id"] == async_result.id
        assert matching_record["task_name"] == "app.workers.sandbox.failing_sandbox_task"
        assert matching_record["retries"] == 2
        assert "Simulated transient failure" in matching_record["exception"]
    finally:
        redis_client.delete(f"celery-task-meta-{async_result.id}")
        redis_client.delete(DEAD_LETTER_KEY)
