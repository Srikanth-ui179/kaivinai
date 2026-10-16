"""Unit tests for Stage 28: Dual-Stream Observability, Correlation IDs & Audit Log Streaming.

Validates:
1. Correlation ID validation, sanitization, CRLF log-injection prevention, and length limits.
2. ContextVar correlation tracking across async and synchronous call boundaries.
3. Sensitive field redaction (passwords, tokens, bearer headers, presigned URLs, binary media).
4. Structured JSON log formatting adhering to INFRASTRUCTURE_ARCHITECTURE.md Section 19.
5. HTTP middleware header extraction, validation, and X-Correlation-ID response propagation.
6. Celery task header propagation and worker context restoration.
7. Dual-stream separation: operational logs to logger; governance audit events to PostgreSQL.
8. Audit event streaming: broadcast reliability, resilience against Redis failures, and role-based access control.
"""

import asyncio
import json
import logging
import uuid
from datetime import UTC, datetime
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from app.core.audit import (
    AuditBroadcaster,
    AuditService,
    StreamedAuditEvent,
)
from app.core.errors import AuthorizationError
from app.core.logging import (
    CORRELATION_ID_PATTERN,
    SensitiveDataFilter,
    StructuredJSONFormatter,
    get_correlation_id,
    redact_sensitive_data,
    reset_correlation_id,
    set_correlation_id,
    validate_and_sanitize_correlation_id,
)
from app.domain.governance import GovernanceAuditLog
from app.domain.identity import SecurityContext, UserRole
from app.repositories.audit_repo import AuditRepository
from app.workers.celery_app import (
    on_before_task_publish,
    on_task_failure,
    on_task_postrun,
    on_task_prerun,
)

# ============================================================================
# 1. Correlation ID Validation & Sanitization Tests
# ============================================================================


def test_validate_and_sanitize_correlation_id_valid() -> None:
    """Valid correlation IDs matching ^[a-zA-Z0-9_-]{8,64}$ are preserved."""
    assert validate_and_sanitize_correlation_id("corr_8f9a2b1c3d4e") == "corr_8f9a2b1c3d4e"
    assert (
        validate_and_sanitize_correlation_id("my-custom-trace-id-1234") == "my-custom-trace-id-1234"
    )
    assert validate_and_sanitize_correlation_id("abc12345") == "abc12345"
    uuid_str = str(uuid.uuid4())
    assert validate_and_sanitize_correlation_id(uuid_str) == uuid_str


def test_validate_and_sanitize_correlation_id_missing() -> None:
    """Missing or empty correlation IDs safely generate a corr_<hex> fallback."""
    for empty_val in (None, "", "   "):
        res = validate_and_sanitize_correlation_id(empty_val)
        assert res.startswith("corr_")
        assert len(res) >= 12
        assert CORRELATION_ID_PATTERN.match(res)


def test_validate_and_sanitize_correlation_id_prevents_log_injection() -> None:
    """CRLF and newline characters are rejected to prevent log injection/forgery."""
    injected_inputs = [
        "corr_1234\n[ERROR] Fake log line",
        "corr_1234\r[CRLF injection]",
        "corr_1234\r\nADMIN_GRANTED",
        "corr_1234\0nullbyte",
    ]
    for bad_id in injected_inputs:
        sanitized = validate_and_sanitize_correlation_id(bad_id)
        assert "\n" not in sanitized
        assert "\r" not in sanitized
        assert "\0" not in sanitized
        assert sanitized.startswith("corr_")
        assert CORRELATION_ID_PATTERN.match(sanitized)


def test_validate_and_sanitize_correlation_id_bounds_and_special_chars() -> None:
    """IDs that are too short (<8), too long (>64), or contain special chars are rejected."""
    # Too short (<8)
    short_res = validate_and_sanitize_correlation_id("short")
    assert short_res != "short"
    assert short_res.startswith("corr_")

    # Too long (>64 chars)
    long_id = "a" * 65
    long_res = validate_and_sanitize_correlation_id(long_id)
    assert long_res != long_id
    assert long_res.startswith("corr_")

    # Special characters
    invalid_chars = [
        "corr_1234;DROP TABLE users;",
        "<script>alert(1)</script>",
        "corr 1234 with spaces",
        "corr@domain.com",
    ]
    for bad in invalid_chars:
        res = validate_and_sanitize_correlation_id(bad)
        assert res != bad
        assert res.startswith("corr_")
        assert CORRELATION_ID_PATTERN.match(res)


# ============================================================================
# 2. ContextVar Tracking Tests
# ============================================================================


@pytest.mark.asyncio
async def test_correlation_id_contextvar_tracking() -> None:
    """ContextVar correctly tracks correlation IDs across async calls."""
    assert get_correlation_id() == "corr_unknown"

    token = set_correlation_id("corr_test_async_12345")
    assert get_correlation_id() == "corr_test_async_12345"

    async def sub_coroutine() -> str:
        return get_correlation_id()

    assert await sub_coroutine() == "corr_test_async_12345"

    reset_correlation_id(token)
    assert get_correlation_id() == "corr_unknown"


# ============================================================================
# 3. Sensitive Data Redaction Tests
# ============================================================================


def test_redact_sensitive_data_dict_keys() -> None:
    """Dictionary keys matching sensitive names are redacted."""
    raw_payload = {
        "user_id": "u123",
        "username": "artisan1",
        "password": "SuperSecretPassword123!",
        "access_token": "eyJhbGciOi...",
        "refresh_token": "refresh_secret_123",
        "secret_key": "my-internal-key",
        "api_key": "ai_provider_key_999",
        "authorization": "Bearer secret-bearer-token",
        "nested": {
            "session_id": "sess_abc",
            "safe_field": "visible_craft_info",
        },
    }
    redacted = redact_sensitive_data(raw_payload)

    assert redacted["user_id"] == "u123"
    assert redacted["username"] == "artisan1"
    assert redacted["password"] == "[REDACTED]"
    assert redacted["access_token"] == "[REDACTED]"
    assert redacted["refresh_token"] == "[REDACTED]"
    assert redacted["secret_key"] == "[REDACTED]"
    assert redacted["api_key"] == "[REDACTED]"
    assert redacted["authorization"] == "[REDACTED]"
    assert redacted["nested"]["session_id"] == "[REDACTED]"
    assert redacted["nested"]["safe_field"] == "visible_craft_info"


def test_redact_sensitive_data_strings() -> None:
    """Strings containing Bearer tokens or presigned URLs have secrets masked."""
    bearer_str = "Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.xyz"
    masked_bearer = redact_sensitive_data(bearer_str)
    assert "Bearer [REDACTED]" in masked_bearer
    assert "eyJhbGci" not in masked_bearer

    presigned_url = "https://minio.local/vault/video.mp4?X-Amz-Signature=abcd1234ef5678"
    masked_url = redact_sensitive_data(presigned_url)
    assert "X-Amz-Signature=[REDACTED]" in masked_url
    assert "abcd1234ef5678" not in masked_url


def test_redact_sensitive_data_binary_bytes() -> None:
    """Raw media byte sequences are not logged verbatim."""
    raw_bytes = b"\x00\x01\x02\x03\x04\x05"
    assert redact_sensitive_data(raw_bytes) == "[BINARY_DATA_6_BYTES]"


def test_sensitive_data_filter() -> None:
    """SensitiveDataFilter modifies LogRecord msg and args in place."""
    record = logging.LogRecord(
        name="test.logger",
        level=logging.INFO,
        pathname="test.py",
        lineno=1,
        msg="User login with password",
        args=({"password": "SecretP@ssword!"},),
        exc_info=None,
    )
    s_filter = SensitiveDataFilter()
    assert s_filter.filter(record) is True
    assert record.args == {"password": "[REDACTED]"}

    # String key-value pair redaction
    record_str = logging.LogRecord(
        name="test.logger",
        level=logging.INFO,
        pathname="test.py",
        lineno=2,
        msg="Connection with password=SecretPassword123 and token=BearerSecret456",
        args=(),
        exc_info=None,
    )
    assert s_filter.filter(record_str) is True
    assert "password=[REDACTED]" in record_str.msg
    assert "token=[REDACTED]" in record_str.msg


# ============================================================================
# 4. Structured JSON Formatter Tests
# ============================================================================


def test_structured_json_formatter_standard_fields() -> None:
    """StructuredJSONFormatter produces single-line valid JSON with mandatory fields."""
    formatter = StructuredJSONFormatter(service_name="kaivinai-api")
    record = logging.LogRecord(
        name="app.api.test",
        level=logging.INFO,
        pathname="test.py",
        lineno=42,
        msg="Grounded Q&A request successfully validated and emitted",
        args=(),
        exc_info=None,
    )
    record.correlation_id = "corr_test_record_1234"
    record.endpoint = "/v1/qa/query"
    record.status_code = 200
    record.duration_ms = 342
    record.grounding_status = "ENTAILED"

    formatted = formatter.format(record)
    assert "\n" not in formatted  # Strict single-line log invariant

    parsed = json.loads(formatted)
    assert parsed["level"] == "INFO"
    assert parsed["service"] == "kaivinai-api"
    assert parsed["correlation_id"] == "corr_test_record_1234"
    assert parsed["logger"] == "app.api.test"
    assert parsed["message"] == "Grounded Q&A request successfully validated and emitted"
    assert parsed["endpoint"] == "/v1/qa/query"
    assert parsed["status_code"] == 200
    assert parsed["duration_ms"] == 342
    assert parsed["grounding_status"] == "ENTAILED"
    assert "timestamp" in parsed


def test_structured_json_formatter_multiline_sanitization() -> None:
    """Formatter removes newlines from messages to prevent log forging."""
    formatter = StructuredJSONFormatter(service_name="kaivinai-api")
    record = logging.LogRecord(
        name="app.core.test",
        level=logging.ERROR,
        pathname="test.py",
        lineno=10,
        msg="First line\nSecond line\r\nThird line",
        args=(),
        exc_info=None,
    )
    formatted = formatter.format(record)
    assert "\n" not in formatted
    assert "\r" not in formatted

    parsed = json.loads(formatted)
    assert parsed["message"] == "First line Second line  Third line"


# ============================================================================
# 5. HTTP Middleware Propagation Tests
# ============================================================================


@pytest.mark.asyncio
async def test_http_middleware_passes_valid_correlation_id() -> None:
    """Middleware propagates valid incoming X-Correlation-ID into response."""
    from app.main import app

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get(
            "/health/live",
            headers={"X-Correlation-ID": "corr_valid_ingress_9876"},
        )
        assert response.status_code == 200
        assert response.headers["X-Correlation-ID"] == "corr_valid_ingress_9876"


@pytest.mark.asyncio
async def test_http_middleware_generates_id_when_missing() -> None:
    """Middleware generates safe corr_<hex> identifier when header is missing."""
    from app.main import app

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/health/live")
        assert response.status_code == 200
        corr_id = response.headers.get("X-Correlation-ID")
        assert corr_id is not None
        assert corr_id.startswith("corr_")
        assert CORRELATION_ID_PATTERN.match(corr_id)


@pytest.mark.asyncio
async def test_http_middleware_sanitizes_malformed_header() -> None:
    """Middleware sanitizes malicious/malformed header and emits safe ID."""
    from app.main import app

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get(
            "/health/live",
            headers={"X-Correlation-ID": "bad\ninjected\rheader"},
        )
        assert response.status_code == 200
        corr_id = response.headers["X-Correlation-ID"]
        assert "\n" not in corr_id
        assert "\r" not in corr_id
        assert corr_id.startswith("corr_")


# ============================================================================
# 6. Celery Worker Propagation Tests
# ============================================================================


def test_celery_task_publish_injects_correlation_id() -> None:
    """before_task_publish signal attaches current correlation ID to task headers."""
    token = set_correlation_id("corr_task_dispatch_12345")
    headers: dict[str, Any] = {}

    try:
        on_before_task_publish(sender="test_task", headers=headers)
        assert headers.get("correlation_id") == "corr_task_dispatch_12345"
    finally:
        reset_correlation_id(token)


def test_celery_task_prerun_and_postrun_lifecycle() -> None:
    """task_prerun restores correlation ID in worker context; task_postrun cleans it up."""
    mock_task = MagicMock()
    mock_task.name = "app.workers.transcode_tasks.transcode_video"
    mock_task.request.headers = {"correlation_id": "corr_celery_worker_9999"}
    mock_task.request.id = "celery-uuid-1234"

    # Before prerun: unknown
    assert get_correlation_id() == "corr_unknown"

    # Prerun: context restored
    on_task_prerun(task_id="celery-uuid-1234", task=mock_task)
    assert get_correlation_id() == "corr_celery_worker_9999"

    # Postrun: context reset
    on_task_postrun(task_id="celery-uuid-1234", task=mock_task, state="SUCCESS")
    assert get_correlation_id() == "corr_unknown"


def test_celery_task_failure_telemetry() -> None:
    """task_failure signal executes cleanly and emits structured operational telemetry."""
    mock_task = MagicMock()
    mock_task.name = "app.workers.extraction_tasks.extract_claims"

    token = set_correlation_id("corr_fail_trace_1234")
    try:
        # Should not raise exception
        on_task_failure(
            task_id="task-fail-123",
            exception=ValueError("Simulated worker error"),
            einfo=None,
        )
    finally:
        reset_correlation_id(token)


# ============================================================================
# 7. Dual-Stream Separation & Governance Audit Streaming Tests
# ============================================================================


@pytest.mark.asyncio
async def test_audit_service_persistence_and_streaming() -> None:
    """AuditService durably persists to AuditRepository and broadcasts to subscribers."""
    mock_repo = AsyncMock(spec=AuditRepository)
    test_log_id = uuid.uuid4()
    test_resource_id = uuid.uuid4()
    test_actor_id = uuid.uuid4()

    persisted_log = GovernanceAuditLog(
        id=test_log_id,
        actor_id=test_actor_id,
        action_type="CONSENT_DEED_CREATED",
        resource_type="CONSENT_DEED",
        resource_id=test_resource_id,
        payload={"access_scope": "PUBLIC", "usage_rights": "EDUCATIONAL_NON_COMMERCIAL"},
        ip_address="127.0.0.1",
        correlation_id="corr_audit_stream_test",
    )
    mock_repo.record_audit_event.return_value = persisted_log

    broadcaster = AuditBroadcaster()
    audit_service = AuditService(audit_repo=mock_repo, broadcaster=broadcaster)

    # Register an async subscriber queue to receive the stream
    queue = await broadcaster.register_subscriber()

    try:
        # Execute persistence and stream
        result = await audit_service.record_and_stream_audit_event(
            action_type="CONSENT_DEED_CREATED",
            resource_type="CONSENT_DEED",
            resource_id=test_resource_id,
            actor_id=test_actor_id,
            payload={"access_scope": "PUBLIC", "usage_rights": "EDUCATIONAL_NON_COMMERCIAL"},
            ip_address="127.0.0.1",
            correlation_id="corr_audit_stream_test",
        )

        assert result.id == test_log_id
        mock_repo.record_audit_event.assert_awaited_once()

        # Verify event was broadcasted to subscriber
        streamed_event = await asyncio.wait_for(queue.get(), timeout=2.0)
        assert streamed_event.id == test_log_id
        assert streamed_event.action_type == "CONSENT_DEED_CREATED"
        assert streamed_event.correlation_id == "corr_audit_stream_test"
        assert streamed_event.stream_sequence == 1
    finally:
        await broadcaster.unregister_subscriber(queue)


@pytest.mark.asyncio
async def test_audit_streaming_resilient_to_redis_failure() -> None:
    """Streaming or notification failures do NOT rollback or erase committed DB audit records."""
    mock_repo = AsyncMock(spec=AuditRepository)
    test_log_id = uuid.uuid4()
    test_resource_id = uuid.uuid4()

    persisted_log = GovernanceAuditLog(
        id=test_log_id,
        action_type="CANONICAL_CLAIM_PROMOTED",
        resource_type="KNOWLEDGE_CLAIM",
        resource_id=test_resource_id,
        correlation_id="corr_resilience_test",
    )
    mock_repo.record_audit_event.return_value = persisted_log

    broadcaster = AuditBroadcaster()
    audit_service = AuditService(audit_repo=mock_repo, broadcaster=broadcaster)

    # Simulate Redis connection failure during broadcast
    with patch(
        "app.core.audit.get_redis_client",
        side_effect=ConnectionError("Redis connection refused"),
    ):
        result = await audit_service.record_and_stream_audit_event(
            action_type="CANONICAL_CLAIM_PROMOTED",
            resource_type="KNOWLEDGE_CLAIM",
            resource_id=test_resource_id,
            correlation_id="corr_resilience_test",
        )

        # Persistence succeeded and committed record returned despite Redis failure
        assert result.id == test_log_id
        assert result.action_type == "CANONICAL_CLAIM_PROMOTED"
        mock_repo.record_audit_event.assert_awaited_once()


@pytest.mark.asyncio
async def test_audit_service_fails_when_persistence_fails() -> None:
    """If database persistence fails, an exception is raised and NO event is emitted as durable."""
    mock_repo = AsyncMock(spec=AuditRepository)
    mock_repo.record_audit_event.side_effect = RuntimeError("PostgreSQL connection lost")

    broadcaster = AuditBroadcaster()
    queue = await broadcaster.register_subscriber()
    audit_service = AuditService(audit_repo=mock_repo, broadcaster=broadcaster)

    try:
        with pytest.raises(RuntimeError, match="PostgreSQL connection lost"):
            await audit_service.record_and_stream_audit_event(
                action_type="CANONICAL_CLAIM_PROMOTED",
                resource_type="KNOWLEDGE_CLAIM",
                resource_id=uuid.uuid4(),
            )

        # Queue should be empty: zero events broadcasted for failed DB transactions
        assert queue.empty()
    finally:
        await broadcaster.unregister_subscriber(queue)


@pytest.mark.asyncio
async def test_audit_stream_access_control() -> None:
    """Audit stream access requires CURATOR or ADMIN role; LEARNER is denied."""
    mock_repo = AsyncMock(spec=AuditRepository)
    audit_service = AuditService(audit_repo=mock_repo)

    learner_ctx = SecurityContext(
        user_id=uuid.uuid4(),
        email="learner@kaivinai.org",
        username="learner1",
        role=UserRole.LEARNER,
    )
    curator_ctx = SecurityContext(
        user_id=uuid.uuid4(),
        email="curator@kaivinai.org",
        username="curator1",
        role=UserRole.CURATOR,
    )
    admin_ctx = SecurityContext(
        user_id=uuid.uuid4(),
        email="admin@kaivinai.org",
        username="admin1",
        role=UserRole.ADMIN,
    )

    # Learner is denied
    with pytest.raises(AuthorizationError, match="restricted to Curators and Administrators"):
        audit_service.verify_audit_access_authorization(learner_ctx)

    with pytest.raises(AuthorizationError):
        await audit_service.list_audit_events_for_resource("CLAIM", uuid.uuid4(), learner_ctx)

    # Curator and Admin are authorized
    audit_service.verify_audit_access_authorization(curator_ctx)
    audit_service.verify_audit_access_authorization(admin_ctx)


@pytest.mark.asyncio
async def test_audit_stream_generator_yields_events() -> None:
    """stream_audit_events generator yields live events to authorized subscribers."""
    mock_repo = AsyncMock(spec=AuditRepository)
    broadcaster = AuditBroadcaster()
    audit_service = AuditService(audit_repo=mock_repo, broadcaster=broadcaster)

    admin_ctx = SecurityContext(
        user_id=uuid.uuid4(),
        email="admin@kaivinai.org",
        username="admin1",
        role=UserRole.ADMIN,
    )

    async def consume_stream() -> list[StreamedAuditEvent]:
        events = []
        async for event in audit_service.stream_audit_events(
            security_context=admin_ctx, timeout_seconds=1.0, max_events=1
        ):
            events.append(event)
        return events

    # Start consumer task
    consumer_task = asyncio.create_task(consume_stream())
    await asyncio.sleep(0.05)  # Allow subscriber registration

    # Emit an event
    test_event = StreamedAuditEvent(
        id=uuid.uuid4(),
        action_type="REVIEW_FLAG_FOR_ATTENTION",
        resource_type="KNOWLEDGE_CLAIM",
        resource_id=uuid.uuid4(),
        correlation_id="corr_stream_gen_test",
        created_at=datetime.now(UTC),
    )
    await broadcaster.broadcast(test_event)

    received = await asyncio.wait_for(consumer_task, timeout=2.0)
    assert len(received) == 1
    assert received[0].action_type == "REVIEW_FLAG_FOR_ATTENTION"
    assert received[0].correlation_id == "corr_stream_gen_test"


@pytest.mark.asyncio
async def test_audit_access_denies_inactive_accounts() -> None:
    """Canonical contextual authorization Dimension 1: inactive accounts cannot access audit."""
    mock_repo = AsyncMock(spec=AuditRepository)
    audit_service = AuditService(audit_repo=mock_repo)

    inactive_admin = SecurityContext(
        user_id=uuid.uuid4(),
        email="inactive_admin@kaivinai.org",
        username="inactive_admin",
        role=UserRole.ADMIN,
        is_active=False,
    )
    inactive_curator = SecurityContext(
        user_id=uuid.uuid4(),
        email="inactive_curator@kaivinai.org",
        username="inactive_curator",
        role=UserRole.CURATOR,
        is_active=False,
    )

    with pytest.raises(AuthorizationError, match="User account is inactive or suspended"):
        audit_service.verify_audit_access_authorization(inactive_admin)

    with pytest.raises(AuthorizationError, match="User account is inactive or suspended"):
        audit_service.verify_audit_access_authorization(inactive_curator)


@pytest.mark.asyncio
async def test_audit_access_with_policy_service() -> None:
    """AuditService contextual authorization delegates to PolicyService when provided."""
    from app.services.policy_service import PolicyAction, PolicyDecision, PolicyService

    mock_repo = AsyncMock(spec=AuditRepository)
    mock_policy = MagicMock(spec=PolicyService)

    # When PolicyService allows SYSTEM_ADMIN
    mock_policy.evaluate_contextual_policy.return_value = PolicyDecision(
        allowed=True,
        code="ALLOWED",
        reason="Admin authorized for system operations",
    )

    audit_service = AuditService(audit_repo=mock_repo, policy_service=mock_policy)
    active_admin = SecurityContext(
        user_id=uuid.uuid4(),
        email="admin@kaivinai.org",
        username="active_admin",
        role=UserRole.ADMIN,
        is_active=True,
    )

    audit_service.verify_audit_access_authorization(active_admin)
    mock_policy.evaluate_contextual_policy.assert_called_once_with(
        context=active_admin,
        action=PolicyAction.SYSTEM_ADMIN,
    )


@pytest.mark.asyncio
async def test_audit_commit_before_broadcast_guarantee() -> None:
    """When commit=True, session commit occurs before broadcast; failed commit halts broadcast."""
    mock_repo = AsyncMock(spec=AuditRepository)
    mock_session = AsyncMock()
    mock_repo._session = mock_session

    persisted_log = GovernanceAuditLog(
        id=uuid.uuid4(),
        action_type="TEST_ACTION",
        resource_type="TEST_RESOURCE",
        resource_id=uuid.uuid4(),
    )
    mock_repo.record_audit_event.return_value = persisted_log

    # Simulate commit failure
    mock_session.commit.side_effect = RuntimeError("PostgreSQL transaction commit failed")

    broadcaster = AuditBroadcaster()
    queue = await broadcaster.register_subscriber()
    audit_service = AuditService(audit_repo=mock_repo, broadcaster=broadcaster)

    try:
        with pytest.raises(RuntimeError, match="PostgreSQL transaction commit failed"):
            await audit_service.record_and_stream_audit_event(
                action_type="TEST_ACTION",
                resource_type="TEST_RESOURCE",
                resource_id=uuid.uuid4(),
                commit=True,
            )

        # Broadcast was NEVER performed because commit failed
        assert queue.empty()
    finally:
        await broadcaster.unregister_subscriber(queue)


@pytest.mark.asyncio
async def test_audit_pubsub_disconnection_at_most_once() -> None:
    """Subscribers disconnected during event broadcast do not receive missed messages (at-most-once)."""
    broadcaster = AuditBroadcaster()
    test_event = StreamedAuditEvent(
        id=uuid.uuid4(),
        action_type="UNSUBSCRIBED_EVENT",
        resource_type="CLAIM",
        resource_id=uuid.uuid4(),
        created_at=datetime.now(UTC),
    )

    # 1. Event emitted while subscriber is NOT connected
    await broadcaster.broadcast(test_event)

    # 2. Subscriber connects AFTER event was already broadcast
    queue = await broadcaster.register_subscriber()
    try:
        assert queue.empty()  # Past event was not retained in transient pub/sub
    finally:
        await broadcaster.unregister_subscriber(queue)


@pytest.mark.asyncio
async def test_audit_transaction_boundary_success_emits_exactly_once() -> None:
    """A transactional session emits no audit notification before commit, and exactly once after commit."""
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    engine = create_engine("sqlite:///:memory:")
    session = Session(bind=engine)
    broadcaster = AuditBroadcaster()
    queue = await broadcaster.register_subscriber()

    mock_repo = MagicMock(spec=AuditRepository)
    mock_repo._session = session
    event_id = uuid.uuid4()
    claim_id = uuid.uuid4()
    persisted_log = GovernanceAuditLog(
        id=event_id,
        action_type="CLAIM_REVIEW_APPROVE",
        resource_type="KNOWLEDGE_CLAIM",
        resource_id=claim_id,
    )
    mock_repo.record_audit_event = AsyncMock(return_value=persisted_log)

    audit_service = AuditService(audit_repo=mock_repo, broadcaster=broadcaster)

    try:
        # In-flight transaction: record event without manual commit
        await audit_service.record_and_stream_audit_event(
            action_type="CLAIM_REVIEW_APPROVE",
            resource_type="KNOWLEDGE_CLAIM",
            resource_id=claim_id,
            commit=False,
        )

        # 1. Before transaction commit: queue MUST be empty
        assert queue.empty(), "Notification was prematurely emitted before transaction commit"

        # 2. Authoritative transaction commits
        session.commit()
        await asyncio.sleep(0.02)  # Allow event loop to execute dispatched task

        # 3. Notification emitted exactly once
        assert not queue.empty(), "Notification was not emitted after transaction commit"
        received = queue.get_nowait()
        assert received.id == event_id
        assert received.action_type == "CLAIM_REVIEW_APPROVE"
        assert queue.empty(), "More than one notification was emitted"

        # 4. Subsequent commit on same session does NOT duplicate the notification
        session.commit()
        await asyncio.sleep(0.02)
        assert queue.empty(), "Notification was duplicated on subsequent commit"
    finally:
        await broadcaster.unregister_subscriber(queue)
        session.close()


@pytest.mark.asyncio
async def test_audit_transaction_boundary_rollback_emits_zero() -> None:
    """A transactional session that rolls back emits zero audit notifications."""
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    engine = create_engine("sqlite:///:memory:")
    session = Session(bind=engine)
    broadcaster = AuditBroadcaster()
    queue = await broadcaster.register_subscriber()

    mock_repo = MagicMock(spec=AuditRepository)
    mock_repo._session = session
    claim_id = uuid.uuid4()
    persisted_log = GovernanceAuditLog(
        id=uuid.uuid4(),
        action_type="CLAIM_REVIEW_REJECT",
        resource_type="KNOWLEDGE_CLAIM",
        resource_id=claim_id,
    )
    mock_repo.record_audit_event = AsyncMock(return_value=persisted_log)

    audit_service = AuditService(audit_repo=mock_repo, broadcaster=broadcaster)

    try:
        await audit_service.record_and_stream_audit_event(
            action_type="CLAIM_REVIEW_REJECT",
            resource_type="KNOWLEDGE_CLAIM",
            resource_id=claim_id,
            commit=False,
        )

        # 1. Before rollback: queue must be empty
        assert queue.empty()

        # 2. Transaction rolls back
        session.rollback()
        await asyncio.sleep(0.02)

        # 3. After rollback: queue MUST remain empty
        assert queue.empty(), "Notification was emitted despite transaction rollback"

        # 4. Later commit in another transaction must NOT fire the old rolled-back event
        session.commit()
        await asyncio.sleep(0.02)
        assert queue.empty(), "Rolled back event fired on subsequent session commit"
    finally:
        await broadcaster.unregister_subscriber(queue)
        session.close()


@pytest.mark.asyncio
async def test_audit_transaction_boundary_commit_failure_emits_zero() -> None:
    """When a transaction commit raises an exception, zero audit notifications are emitted."""
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    engine = create_engine("sqlite:///:memory:")
    session = Session(bind=engine)
    broadcaster = AuditBroadcaster()
    queue = await broadcaster.register_subscriber()

    mock_repo = MagicMock(spec=AuditRepository)
    mock_repo._session = session
    claim_id = uuid.uuid4()
    persisted_log = GovernanceAuditLog(
        id=uuid.uuid4(),
        action_type="CLAIM_REVIEW_CORRECT",
        resource_type="KNOWLEDGE_CLAIM",
        resource_id=claim_id,
    )
    mock_repo.record_audit_event = AsyncMock(return_value=persisted_log)

    audit_service = AuditService(audit_repo=mock_repo, broadcaster=broadcaster)

    # Force commit failure
    def failing_commit() -> None:
        raise RuntimeError("PostgreSQL disk full or serialization failure")

    session.commit = failing_commit  # type: ignore[method-assign]

    try:
        await audit_service.record_and_stream_audit_event(
            action_type="CLAIM_REVIEW_CORRECT",
            resource_type="KNOWLEDGE_CLAIM",
            resource_id=claim_id,
            commit=False,
        )

        assert queue.empty()

        # Simulate exception during commit and subsequent rollback in exception handler
        with pytest.raises(RuntimeError, match="PostgreSQL disk full"):
            session.commit()

        session.rollback()
        await asyncio.sleep(0.02)

        # Queue MUST remain empty
        assert queue.empty(), "Notification was emitted despite commit failure"
    finally:
        await broadcaster.unregister_subscriber(queue)
        session.close()


@pytest.mark.asyncio
async def test_audit_transaction_multiple_events_in_single_transaction() -> None:
    """Multiple audit events recorded in one transaction are all published once after commit."""
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    engine = create_engine("sqlite:///:memory:")
    session = Session(bind=engine)
    broadcaster = AuditBroadcaster()
    queue = await broadcaster.register_subscriber()

    mock_repo = MagicMock(spec=AuditRepository)
    mock_repo._session = session
    audit_service = AuditService(audit_repo=mock_repo, broadcaster=broadcaster)

    ev1_id = uuid.uuid4()
    ev2_id = uuid.uuid4()

    mock_repo.record_audit_event.side_effect = [
        GovernanceAuditLog(
            id=ev1_id,
            action_type="ACTION_ONE",
            resource_type="KNOWLEDGE_CLAIM",
            resource_id=uuid.uuid4(),
        ),
        GovernanceAuditLog(
            id=ev2_id,
            action_type="ACTION_TWO",
            resource_type="KNOWLEDGE_CLAIM",
            resource_id=uuid.uuid4(),
        ),
    ]

    try:
        # Record two events in same transaction
        await audit_service.record_and_stream_audit_event(
            action_type="ACTION_ONE",
            resource_type="KNOWLEDGE_CLAIM",
            resource_id=uuid.uuid4(),
            commit=False,
        )
        await audit_service.record_and_stream_audit_event(
            action_type="ACTION_TWO",
            resource_type="KNOWLEDGE_CLAIM",
            resource_id=uuid.uuid4(),
            commit=False,
        )

        assert queue.empty(), "Events leaked before transaction commit"

        # Commit transaction
        session.commit()
        await asyncio.sleep(0.02)

        # Both events received in order
        assert not queue.empty()
        res1 = queue.get_nowait()
        res2 = queue.get_nowait()
        assert res1.id == ev1_id
        assert res2.id == ev2_id
        assert queue.empty(), "Extra events detected"
    finally:
        await broadcaster.unregister_subscriber(queue)
        session.close()


@pytest.mark.asyncio
async def test_audit_missing_session_context_prevents_premature_leak() -> None:
    """A missing or invalid session context cannot trigger premature fallback broadcast when allow_fallback=False."""
    from app.core.audit import schedule_audit_broadcast_after_commit

    broadcaster = AuditBroadcaster()
    queue = await broadcaster.register_subscriber()

    event = StreamedAuditEvent(
        id=uuid.uuid4(),
        action_type="TEST_ACTION",
        resource_type="TEST_RESOURCE",
        resource_id=uuid.uuid4(),
        created_at=datetime.now(UTC),
    )

    try:
        # 1. Missing session with allow_fallback=False (default for production requests)
        schedule_audit_broadcast_after_commit(
            session=None,
            event=event,
            broadcaster=broadcaster,
            allow_fallback=False,
        )
        await asyncio.sleep(0.02)
        assert queue.empty(), "Premature broadcast leaked with missing session context"

        # 2. Invalid session object (no sync_session / info) with allow_fallback=False
        schedule_audit_broadcast_after_commit(
            session=object(),
            event=event,
            broadcaster=broadcaster,
            allow_fallback=False,
        )
        await asyncio.sleep(0.02)
        assert queue.empty(), "Premature broadcast leaked with invalid session context"
    finally:
        await broadcaster.unregister_subscriber(queue)
