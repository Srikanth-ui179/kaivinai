"""Unit tests for Celery worker application configuration, serialization, and sandbox tasks."""

from typing import Any

import pytest
from celery import Celery
from celery.exceptions import MaxRetriesExceededError

from app.workers.celery_app import (
    QUEUE_AI_EXTRACTION,
    QUEUE_EVAL_OFFLINE,
    QUEUE_MEDIA_TRANSCODE,
    create_celery_app,
)
from app.workers.sandbox import (
    failing_sandbox_task,
    ping_worker,
    validate_safe_payload,
)


@pytest.fixture
def eager_celery_app() -> Celery:
    """Fixture providing an eager Celery application instance for synchronous testing."""
    app = create_celery_app(task_always_eager=True)
    return app


def test_celery_configuration_and_serialization(eager_celery_app: Any) -> None:
    """Verify Celery app configuration, JSON-only serialization, and rejection of pickle."""
    conf = eager_celery_app.conf

    # Serialization invariants: strictly JSON only
    assert conf.task_serializer == "json"
    assert conf.result_serializer == "json"
    assert conf.accept_content == ["json"]
    assert "pickle" not in conf.accept_content
    assert "yaml" not in conf.accept_content
    assert "msgpack" not in conf.accept_content

    # Execution invariants
    assert conf.task_track_started is True
    assert conf.task_acks_late is True
    assert conf.worker_prefetch_multiplier == 1
    assert conf.result_expires == 3600
    assert conf.task_time_limit == 600
    assert conf.task_soft_time_limit == 540
    assert conf.timezone == "UTC"
    assert conf.enable_utc is True


def test_celery_queue_topology_and_routing(eager_celery_app: Any) -> None:
    """Verify the 3 authoritative queues and explicit routing table."""
    conf = eager_celery_app.conf
    queue_names = {q.name for q in conf.task_queues}
    expected_queues = {QUEUE_MEDIA_TRANSCODE, QUEUE_AI_EXTRACTION, QUEUE_EVAL_OFFLINE}
    assert queue_names == expected_queues

    routes = conf.task_routes
    assert routes["app.workers.transcode_tasks.*"]["queue"] == QUEUE_MEDIA_TRANSCODE
    assert routes["app.workers.extraction_tasks.*"]["queue"] == QUEUE_AI_EXTRACTION
    assert routes["app.workers.eval_tasks.*"]["queue"] == QUEUE_EVAL_OFFLINE
    assert routes["app.workers.sandbox.ping_worker"]["queue"] == QUEUE_MEDIA_TRANSCODE


def test_ping_worker_eager_execution(eager_celery_app: Any) -> None:
    """Verify ping_worker health-probe task executes cleanly in eager mode."""
    res = ping_worker.apply(kwargs={"payload": {"trace_id": "test-123"}})
    result = res.result

    assert result["status"] == "ok"
    assert result["pong"] is True
    assert result["echo"] == {"trace_id": "test-123"}
    assert "timestamp" in result
    assert "task_id" in result


def test_celery_broker_and_backend_fallback() -> None:
    """Verify Celery app resolves broker and result backend with fallback to REDIS_URL."""
    # Explicit custom URLs take precedence
    custom_app = create_celery_app(
        broker_url="redis://custom-broker:6379/1",
        result_backend="redis://custom-backend:6379/2",
    )
    assert custom_app.conf.broker_url == "redis://custom-broker:6379/1"
    assert custom_app.conf.result_backend == "redis://custom-backend:6379/2"

    # Default fallback resolves to REDIS_URL
    default_app = create_celery_app()
    assert default_app.conf.broker_url == "redis://localhost:6379/0"
    assert default_app.conf.result_backend == "redis://localhost:6379/0"


def test_celery_dynamic_router_resolution(eager_celery_app: Any) -> None:
    """Verify Celery router dynamically maps task names to their designated queues."""
    router = eager_celery_app.amqp.router

    media_route = router.route(options={}, name="app.workers.transcode_tasks.process_video")
    assert media_route["queue"].name == QUEUE_MEDIA_TRANSCODE

    ai_route = router.route(options={}, name="app.workers.extraction_tasks.extract_claims")
    assert ai_route["queue"].name == QUEUE_AI_EXTRACTION

    eval_route = router.route(options={}, name="app.workers.eval_tasks.run_benchmarks")
    assert eval_route["queue"].name == QUEUE_EVAL_OFFLINE

    sandbox_route = router.route(options={}, name="app.workers.sandbox.ping_worker")
    assert sandbox_route["queue"].name == QUEUE_MEDIA_TRANSCODE


def test_celery_rejects_pickle_deserialization(eager_celery_app: Any) -> None:
    """Verify that Celery serializer registry strictly refuses to deserialize pickle payloads."""
    import pickle

    from kombu.exceptions import ContentDisallowed
    from kombu.serialization import loads

    conf = eager_celery_app.conf
    pickle_data = pickle.dumps({"malicious": "payload"})

    with pytest.raises(ContentDisallowed, match="Refusing to deserialize untrusted content"):
        loads(
            pickle_data,
            content_type="application/x-python-serialize",
            content_encoding="binary",
            accept=conf.accept_content,
        )


def test_payload_safety_validator() -> None:
    """Verify validate_safe_payload enforces JSON safety and rejects unsafe objects."""
    import io

    # Valid JSON payloads
    validate_safe_payload({"name": "kalamkari", "steps": [1, 2, 3], "valid": True})

    # Raw media bytes rejected
    with pytest.raises(ValueError, match="raw binary media bytes detected"):
        validate_safe_payload({"media_bytes": b"\x00\x01\x02\x03"})

    with pytest.raises(ValueError, match="raw binary media bytes detected"):
        validate_safe_payload({"buffer": bytearray(b"video data")})

    # File handle / stream rejected
    with pytest.raises(ValueError, match="file handle or I/O stream detected"):
        validate_safe_payload({"stream": io.BytesIO(b"data")})

    # Non-serializable arbitrary object rejected
    class UnsafeObject:
        pass

    with pytest.raises(ValueError, match="Unsafe task payload"):
        validate_safe_payload({"unsafe": UnsafeObject()})

    # Sensitive credential keys rejected
    with pytest.raises(ValueError, match="detected sensitive credential key"):
        validate_safe_payload({"secret_key": "super_secret_value"})

    with pytest.raises(ValueError, match="detected sensitive credential key"):
        validate_safe_payload({"nested": {"user_password": "123"}})

    with pytest.raises(ValueError, match="detected sensitive credential key"):
        validate_safe_payload({"headers": {"Authorization": "Bearer token", "api_key": "key123"}})

    with pytest.raises(ValueError, match="detected sensitive credential key"):
        validate_safe_payload({"tokens": {"access_token": "jwt.abc.def"}})

    # ORM model marker rejected
    class MockORMModel:
        _sa_instance_state = True

    with pytest.raises(ValueError, match="SQLAlchemy model or ORM session"):
        validate_safe_payload({"model": MockORMModel()})

    # Active session object rejected
    class MockSession:
        def execute(self) -> None:
            pass

        def commit(self) -> None:
            pass

    with pytest.raises(ValueError, match="SQLAlchemy model or ORM session"):
        validate_safe_payload({"session": MockSession()})


def test_failing_sandbox_task_retry_cap(eager_celery_app: Any) -> None:
    """Verify failing_sandbox_task retries and ultimately fails when retries are exhausted."""
    res = failing_sandbox_task.apply(kwargs={"fail_until_attempt": 999})
    with pytest.raises((RuntimeError, MaxRetriesExceededError)):
        res.get()


def test_payload_safety_nested_prohibited_values() -> None:
    """validate_safe_payload rejects prohibited values hidden inside nested structures."""
    import io

    # bytes inside a nested list
    with pytest.raises(ValueError, match="raw binary media bytes detected"):
        validate_safe_payload({"steps": [1, 2, b"\x00\xff"]})

    # bytes inside a list-of-dicts
    with pytest.raises(ValueError, match="raw binary media bytes detected"):
        validate_safe_payload({"frames": [{"idx": 0, "data": b"binary"}]})

    # bytearray inside a tuple
    with pytest.raises(ValueError, match="raw binary media bytes detected"):
        validate_safe_payload({"buf": (bytearray(b"raw"),)})

    # file handle inside a nested dict
    with pytest.raises(ValueError, match="file handle or I/O stream detected"):
        validate_safe_payload({"outer": {"inner": {"stream": io.StringIO("text")}}})

    # ORM instance inside a list
    class FakeModel:
        _sa_instance_state = True

    with pytest.raises(ValueError, match="SQLAlchemy model or ORM session"):
        validate_safe_payload({"models": [FakeModel()]})

    # ORM session deeply nested
    class FakeSession:
        def execute(self) -> None:
            pass

        def commit(self) -> None:
            pass

    with pytest.raises(ValueError, match="SQLAlchemy model or ORM session"):
        validate_safe_payload({"a": {"b": {"c": FakeSession()}}})

    # Arbitrary non-JSON-serializable object deeply nested
    class CustomObj:
        pass

    with pytest.raises(ValueError, match="Unsafe task payload"):
        validate_safe_payload({"outer": [{"key": CustomObj()}]})


def test_payload_safety_nested_credential_keys() -> None:
    """validate_safe_payload rejects credential-bearing keys at any nesting depth."""
    # Credential key two levels deep (password)
    with pytest.raises(ValueError, match="detected sensitive credential key"):
        validate_safe_payload({"config": {"db": {"password": "s3cr3t"}}})

    # api_key inside a list-element dict
    with pytest.raises(ValueError, match="detected sensitive credential key"):
        validate_safe_payload({"services": [{"name": "s3", "api_key": "AKID123"}]})

    # access_token in a list of dicts
    with pytest.raises(ValueError, match="detected sensitive credential key"):
        validate_safe_payload({"headers": [{"access_token": "Bearer xyz"}]})

    # client_secret nested
    with pytest.raises(ValueError, match="detected sensitive credential key"):
        validate_safe_payload({"oauth": {"client_secret": "cs_live_999"}})

    # authorization header case-insensitive
    with pytest.raises(ValueError, match="detected sensitive credential key"):
        validate_safe_payload({"request": {"authorization": "Bearer token123"}})

    with pytest.raises(ValueError, match="detected sensitive credential key"):
        validate_safe_payload({"request": {"Authorization": "Bearer token123"}})

    # jwt_secret at depth 3
    with pytest.raises(ValueError, match="detected sensitive credential key"):
        validate_safe_payload({"auth": {"tokens": {"jwt_secret": "hs256key"}}})

    # private_key four levels deep
    with pytest.raises(ValueError, match="detected sensitive credential key"):
        validate_safe_payload({"a": {"b": {"c": {"private_key": "PEM DATA"}}}})


def test_payload_safety_harmless_substring_keys_accepted() -> None:
    """validate_safe_payload accepts harmless keys that contain substrings like key or auth."""
    # Harmless words containing 'key' or 'auth' as substrings
    validate_safe_payload({"keyboard": "mechanical", "author": "artisan", "monkey": "chimp"})

    # Nested craft-domain concepts: keyframe_id, authenticity, authority
    validate_safe_payload(
        {
            "media": {
                "keyframe_id": 42,
                "keyframe_timestamp_ms": 1500,
                "authenticity_score": 0.99,
            },
            "provenance": {
                "artisan_authority": "master_weaver",
            },
        }
    )

    # In lists
    validate_safe_payload({"items": [{"donkey": True, "turnkey": "solution"}]})


def test_payload_safety_legitimate_nested_json() -> None:
    """validate_safe_payload accepts valid, deeply nested JSON-compatible payloads."""
    # Complex nested structure with all JSON primitives
    validate_safe_payload(
        {
            "task": "transcode",
            "media_id": "opaque-uuid-1234",
            "options": {
                "resolution": "1080p",
                "codec": "h264",
                "passes": [1, 2],
                "metadata": {
                    "tags": ["craft", "kalamkari"],
                    "approved": True,
                    "score": 0.98,
                    "notes": None,
                },
            },
            "priority": 3,
            "retry_limit": 5,
        }
    )

    # Tuples at various depths
    validate_safe_payload({"dims": (1920, 1080), "nested": {"coords": (0.1, 0.9)}})

    # Empty structures
    validate_safe_payload({})
    validate_safe_payload([])
    validate_safe_payload({"a": [], "b": {}, "c": ()})

    # Lists of lists
    validate_safe_payload({"matrix": [[1, 2], [3, 4], [5, 6]]})

    # All JSON primitives at top level
    validate_safe_payload("plain string")
    validate_safe_payload(42)
    validate_safe_payload(3.14)
    validate_safe_payload(True)
    validate_safe_payload(None)


def test_payload_safety_cyclic_structure() -> None:
    """validate_safe_payload safely terminates on cyclic object references."""
    # Cyclic dict: d["self"] = d
    cyclic_dict: dict[str, Any] = {}
    cyclic_dict["self"] = cyclic_dict
    with pytest.raises(ValueError, match="cyclic object reference detected"):
        validate_safe_payload(cyclic_dict)

    # Cyclic list: lst[0] = lst
    cyclic_list: list[Any] = []
    cyclic_list.append(cyclic_list)
    with pytest.raises(ValueError, match="cyclic object reference detected"):
        validate_safe_payload({"data": cyclic_list})

    # Mutually referential dicts
    a: dict[str, Any] = {}
    b: dict[str, Any] = {}
    a["b"] = b
    b["a"] = a
    with pytest.raises(ValueError, match="cyclic object reference detected"):
        validate_safe_payload(a)


def test_payload_safety_shared_references_accepted() -> None:
    """validate_safe_payload accepts non-cyclic shared (DAG/diamond) references."""
    # Shared dict referenced in multiple places within an acyclic payload
    shared_meta: dict[str, Any] = {"status": "active", "version": 1}
    payload: dict[str, Any] = {
        "primary": shared_meta,
        "secondary": shared_meta,
        "history": [shared_meta, shared_meta],
    }
    # Must not raise ValueError for cyclic reference
    validate_safe_payload(payload)

    # Shared list referenced multiple times
    shared_tags: list[str] = ["craft", "weaving"]
    multi_ref_payload: dict[str, Any] = {
        "left_tags": shared_tags,
        "right_tags": shared_tags,
    }
    validate_safe_payload(multi_ref_payload)
