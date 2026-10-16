"""Authoritative Governance Audit Service & Streaming Broadcaster (Stage 28).

Phase 12 Section 25-26 & Phase 13 Section 18-19 Specification:
1. Dual-stream observability separation:
   - Operational logs: stdout/stderr structured JSON for debugging and monitoring.
   - Governance audit records: Immutable append-only PostgreSQL persistence in governance_audit_log.
2. Authoritative persistence first:
   - Audit events are committed to PostgreSQL via AuditRepository before streaming.
   - Streaming/notification failure NEVER silently erases or rolls back committed audit records.
3. Streaming broadcast & reliability:
   - Broadcasts committed audit events to Redis channel 'kaivinai:governance:audit'
     and active in-process async subscriber queues.
   - Tolerates Redis/network unavailability by falling back gracefully without failing DB writes.
4. Access control & authorization:
   - Audit stream subscription and queries restricted to CURATOR and ADMIN roles.
   - Replay capability from PostgreSQL allows reconnecting consumers to recover missed events.
"""

import asyncio
import json
import logging
import uuid
from collections.abc import AsyncGenerator
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict

from app.core.errors import AuthorizationError
from app.core.logging import get_correlation_id, redact_sensitive_data
from app.core.redis import get_redis_client
from app.domain.governance import GovernanceAuditLog
from app.domain.identity import SecurityContext, UserRole
from app.repositories.audit_repo import AuditRepository

logger = logging.getLogger(__name__)

# Canonical Redis Pub/Sub channel for governance audit events
AUDIT_STREAM_CHANNEL = "kaivinai:governance:audit"


class StreamedAuditEvent(BaseModel):
    """Event envelope for streaming governance audit records to authorized observers."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: uuid.UUID
    action_type: str
    resource_type: str
    resource_id: uuid.UUID
    actor_id: uuid.UUID | None = None
    reason: str | None = None
    metadata_payload: dict[str, Any] = {}
    correlation_id: str | None = None
    created_at: datetime
    stream_sequence: int = 1

    @classmethod
    def from_domain(
        cls,
        audit: GovernanceAuditLog,
        correlation_id: str | None = None,
        stream_sequence: int = 1,
    ) -> "StreamedAuditEvent":
        """Construct a StreamedAuditEvent from a domain GovernanceAuditLog instance."""
        reason_val: str | None = None
        if audit.payload and isinstance(audit.payload, dict):
            reason_raw = audit.payload.get("reason")
            if isinstance(reason_raw, str):
                reason_val = reason_raw

        return cls(
            id=audit.id,
            action_type=audit.action_type,
            resource_type=audit.resource_type,
            resource_id=audit.resource_id,
            actor_id=audit.actor_id,
            reason=reason_val,
            metadata_payload=audit.payload or {},
            correlation_id=audit.correlation_id or correlation_id or get_correlation_id(),
            created_at=audit.created_at,
            stream_sequence=stream_sequence,
        )


class AuditBroadcaster:
    """Manages publishing and in-process async subscription for governance audit events.

    Provides fan-out to local async subscriber queues and broadcasts to Redis Pub/Sub channel
    `kaivinai:governance:audit`.
    """

    def __init__(self) -> None:
        self._subscribers: set[asyncio.Queue[StreamedAuditEvent]] = set()
        self._lock = asyncio.Lock()
        self._sequence_counter: int = 0

    async def register_subscriber(self) -> asyncio.Queue[StreamedAuditEvent]:
        """Register an async subscriber queue for real-time audit streaming."""
        queue: asyncio.Queue[StreamedAuditEvent] = asyncio.Queue(maxsize=1000)
        async with self._lock:
            self._subscribers.add(queue)
        return queue

    async def unregister_subscriber(self, queue: asyncio.Queue[StreamedAuditEvent]) -> None:
        """Unregister a subscriber queue."""
        async with self._lock:
            self._subscribers.discard(queue)

    async def broadcast(self, event: StreamedAuditEvent) -> None:
        """Broadcast a committed audit event to local subscribers and Redis.

        Failure to publish to Redis or slow subscribers will log warnings but NEVER
        fail or erase the committed audit transaction.
        """
        # Monotonically increasing sequence number for in-process ordering
        self._sequence_counter += 1
        sequenced_event = event.model_copy(update={"stream_sequence": self._sequence_counter})

        # 1. Distribute to in-process memory subscriber queues
        async with self._lock:
            active_subs = list(self._subscribers)

        for q in active_subs:
            try:
                q.put_nowait(sequenced_event)
            except asyncio.QueueFull:
                logger.warning(
                    "Audit stream subscriber queue full, dropping frame for slow consumer",
                    extra={"event": "audit_queue_full", "subscriber_queue_size": q.qsize()},
                )

        # 2. Publish to Redis pub/sub channel for cross-instance and external subscribers
        try:
            redis = await get_redis_client()
            if redis is not None:
                payload = json.dumps(
                    {
                        "id": str(sequenced_event.id),
                        "action_type": sequenced_event.action_type,
                        "resource_type": sequenced_event.resource_type,
                        "resource_id": str(sequenced_event.resource_id),
                        "actor_id": str(sequenced_event.actor_id)
                        if sequenced_event.actor_id
                        else None,
                        "reason": sequenced_event.reason,
                        "metadata": redact_sensitive_data(sequenced_event.metadata_payload),
                        "correlation_id": sequenced_event.correlation_id,
                        "created_at": sequenced_event.created_at.isoformat(),
                        "stream_sequence": sequenced_event.stream_sequence,
                    }
                )
                await redis.publish(AUDIT_STREAM_CHANNEL, payload)
        except Exception as exc:
            # Redis broadcast failure must NEVER raise or compromise DB audit persistence
            logger.warning(
                "Failed to broadcast audit event to Redis channel",
                extra={
                    "event": "audit_redis_broadcast_failed",
                    "channel": AUDIT_STREAM_CHANNEL,
                    "error": str(exc),
                    "audit_event_id": str(event.id),
                },
            )


# Global singleton broadcaster instance
audit_broadcaster = AuditBroadcaster()


def schedule_audit_broadcast_after_commit(
    session: Any,
    event: StreamedAuditEvent,
    broadcaster: AuditBroadcaster,
    *,
    allow_fallback: bool = False,
) -> None:
    """Schedule an audit event notification to be broadcast only after transaction commit.

    Guarantees:
    - If the session commits successfully, all notifications are broadcast exactly once.
    - If the session rolls back or commit fails, no notification is broadcast.
    - Transaction ownership remains with the request dependency (e.g. get_db_session);
      no premature or partial commit is performed here.
    - A missing or invalid session context cannot trigger a premature fallback broadcast
      unless allow_fallback=True is explicitly set for standalone/mock use.
    """
    sync_session = getattr(session, "sync_session", session)
    if (
        sync_session is not None
        and hasattr(sync_session, "info")
        and isinstance(sync_session.info, dict)
    ):
        from sqlalchemy import event as sa_event

        info_dict = sync_session.info
        if "_audit_listeners_installed" not in info_dict:
            info_dict["_audit_listeners_installed"] = True
            info_dict["_post_commit_audit_events"] = []

            @sa_event.listens_for(sync_session, "after_commit")
            def _on_session_after_commit(s: Any) -> None:
                pending_events: list[StreamedAuditEvent] = s.info.pop(
                    "_post_commit_audit_events", []
                )
                try:
                    loop = asyncio.get_running_loop()
                    for ev in pending_events:
                        loop.create_task(broadcaster.broadcast(ev))
                except RuntimeError:
                    pass

            @sa_event.listens_for(sync_session, "after_rollback")
            def _on_session_after_rollback(s: Any) -> None:
                s.info.pop("_post_commit_audit_events", None)

            @sa_event.listens_for(sync_session, "after_soft_rollback")
            def _on_session_after_soft_rollback(s: Any, prev_tx: Any) -> None:
                s.info.pop("_post_commit_audit_events", None)

            orig_rollback = getattr(sync_session, "rollback", None)
            if callable(orig_rollback):

                def _wrapped_rollback(*args: Any, **kwargs: Any) -> Any:
                    sync_session.info.pop("_post_commit_audit_events", None)
                    return orig_rollback(*args, **kwargs)

                sync_session.rollback = _wrapped_rollback

            orig_close = getattr(sync_session, "close", None)
            if callable(orig_close):

                def _wrapped_close(*args: Any, **kwargs: Any) -> Any:
                    sync_session.info.pop("_post_commit_audit_events", None)
                    return orig_close(*args, **kwargs)

                sync_session.close = _wrapped_close

        if "_post_commit_audit_events" not in info_dict:
            info_dict["_post_commit_audit_events"] = []

        info_dict["_post_commit_audit_events"].append(event)
    elif hasattr(session, "on_commit_callbacks") and isinstance(session.on_commit_callbacks, list):
        session.on_commit_callbacks.append(lambda: broadcaster.broadcast(event))
    elif allow_fallback:
        # Standalone invocation without an active transactional session (explicit fallback only)
        try:
            loop = asyncio.get_running_loop()
            loop.create_task(broadcaster.broadcast(event))
        except RuntimeError:
            pass
    else:
        logger.warning(
            "Missing or non-transactional session context during audit broadcast scheduling; "
            "dropping uncommitted broadcast to preserve transaction boundary integrity",
            extra={"action_type": event.action_type, "resource_id": str(event.resource_id)},
        )


class AuditService:
    """Authoritative service coordinating immutable audit logging and real-time streaming."""

    def __init__(
        self,
        audit_repo: AuditRepository,
        broadcaster: AuditBroadcaster | None = None,
        policy_service: Any = None,
    ) -> None:
        self._audit_repo = audit_repo
        self._broadcaster = broadcaster or audit_broadcaster
        self._policy_service = policy_service

    async def record_and_stream_audit_event(
        self,
        action_type: str,
        resource_type: str,
        resource_id: uuid.UUID,
        actor_id: uuid.UUID | None = None,
        reason: str | None = None,
        payload: dict[str, Any] | None = None,
        metadata_payload: dict[str, Any] | None = None,
        correlation_id: str | None = None,
        ip_address: str | None = None,
        commit: bool = False,
    ) -> GovernanceAuditLog:
        """Persist an authoritative audit record in PostgreSQL, then stream to observers.

        Security invariants:
        - DB persistence is authoritative and MUST succeed before any streaming occurs.
        - In request transactions, broadcasting is deferred until transaction commit.
        - If DB persistence/commit fails or rolls back, zero events are streamed.
        - If streaming fails (e.g. Redis connection timeout), the committed DB record
          remains durably preserved and is returned safely.
        - Sensitive payload data is redacted before operational streaming.
        """
        active_corr_id = correlation_id or get_correlation_id()
        raw_payload = payload if payload is not None else (metadata_payload or {})
        sanitized_metadata = redact_sensitive_data(raw_payload)
        audit_payload = dict(sanitized_metadata)
        if reason:
            audit_payload["reason"] = reason

        # 1. Authoritative persistence in PostgreSQL
        audit_entry = await self._audit_repo.record_audit_event(
            action_type=action_type,
            resource_type=resource_type,
            resource_id=resource_id,
            actor_id=actor_id,
            payload=audit_payload,
            ip_address=ip_address,
            correlation_id=active_corr_id,
        )

        session = getattr(self._audit_repo, "_session", None)

        # Optional explicit commit before streaming announcement (for non-web standalone callers)
        if commit:
            if session is not None and hasattr(session, "commit"):
                await session.commit()
            event = StreamedAuditEvent.from_domain(audit_entry, correlation_id=active_corr_id)
            try:
                await self._broadcaster.broadcast(event)
            except Exception as exc:
                logger.warning(
                    "Streaming broadcaster encountered error during audit dispatch",
                    extra={
                        "event": "audit_stream_dispatch_error",
                        "error": str(exc),
                        "audit_event_id": str(audit_entry.id),
                    },
                )
            return audit_entry

        # 2. In transactional web request context, register after-commit hook
        # Notifications are emitted ONLY after the authoritative transaction commits in get_db_session()
        event = StreamedAuditEvent.from_domain(audit_entry, correlation_id=active_corr_id)
        schedule_audit_broadcast_after_commit(
            session=session,
            event=event,
            broadcaster=self._broadcaster,
            allow_fallback=(session is None),
        )

        return audit_entry

    def verify_audit_access_authorization(
        self,
        security_context: SecurityContext,
        resource_type: str | None = None,
        resource_id: uuid.UUID | None = None,
    ) -> None:
        """Verify the caller has authorization to observe or query the audit stream.

        Strictly follows the canonical contextual authorization model:
        1. Dimension 1: Account status — rejects inactive or suspended accounts fail-closed.
        2. Dimension 2: Role permission matrix & SoD — strictly restricts audit access to CURATOR and ADMIN.
        3. Dimension 3: Optional PolicyService integration — evaluates contextual policy constraints when available.
        """
        # Dimension 1: Account active status check (fail-closed)
        if not security_context.is_active:
            logger.warning(
                "Inactive or suspended user attempted audit stream access",
                extra={
                    "event": "audit_access_denied_inactive_account",
                    "user_id": str(security_context.user_id),
                },
            )
            raise AuthorizationError(
                message="User account is inactive or suspended",
                code="ACCOUNT_INACTIVE",
            )

        # Dimension 2: Role permission matrix check
        if security_context.role not in (UserRole.CURATOR, UserRole.ADMIN):
            logger.warning(
                "Unauthorized audit stream access attempt rejected",
                extra={
                    "event": "audit_access_denied",
                    "user_id": str(security_context.user_id),
                    "role": security_context.role.value,
                },
            )
            raise AuthorizationError(
                message="Audit stream access is restricted to Curators and Administrators.",
                code="INSUFFICIENT_ROLE_PERMISSIONS",
            )

        # Dimension 3: Optional PolicyService integration
        if self._policy_service is not None and security_context.role == UserRole.ADMIN:
            from app.services.policy_service import PolicyAction

            decision = self._policy_service.evaluate_contextual_policy(
                context=security_context,
                action=PolicyAction.SYSTEM_ADMIN,
            )
            decision.raise_if_denied()

    async def list_audit_events_for_resource(
        self,
        resource_type: str,
        resource_id: uuid.UUID,
        security_context: SecurityContext,
    ) -> list[GovernanceAuditLog]:
        """Query historical audit events for a specific resource. Requires CURATOR or ADMIN."""
        self.verify_audit_access_authorization(
            security_context,
            resource_type=resource_type,
            resource_id=resource_id,
        )

        if self._policy_service is not None and resource_type == "KNOWLEDGE_CLAIM":
            from app.services.policy_service import PolicyAction

            claim_repo = getattr(self._policy_service, "_claim_repo", None)
            if claim_repo is not None:
                claim = await claim_repo.get_claim(resource_id)
                if claim is not None:
                    decision = self._policy_service.evaluate_contextual_policy(
                        context=security_context,
                        action=PolicyAction.VIEW_CLAIM,
                        claim=claim,
                    )
                    decision.raise_if_denied()

        return await self._audit_repo.list_audit_logs_for_resource(
            resource_type=resource_type,
            resource_id=resource_id,
        )

    async def stream_audit_events(
        self,
        security_context: SecurityContext,
        timeout_seconds: float = 30.0,
        max_events: int | None = None,
    ) -> AsyncGenerator[StreamedAuditEvent, None]:
        """Stream real-time governance audit events as an asynchronous generator.

        Requires CURATOR or ADMIN privileges. Replaying from PostgreSQL can be done
        by querying AuditRepository before or concurrently with subscribing.
        """
        self.verify_audit_access_authorization(security_context)
        queue = await self._broadcaster.register_subscriber()
        emitted_count = 0

        try:
            while True:
                if max_events is not None and emitted_count >= max_events:
                    break
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=timeout_seconds)
                    yield event
                    emitted_count += 1
                except TimeoutError:
                    break
        finally:
            await self._broadcaster.unregister_subscriber(queue)
