"""Asynchronous Celery worker for Vector Embedding and Index Synchronization (Stage 19).

Enforces:
1. Strict Queue Routing: Runs on QUEUE_AI_EXTRACTION ('ai_extraction') alongside extraction tasks.
2. Worker Sandbox Invariants: Safe JSON-serializable payloads only (zero ORM sessions, credentials, or raw media).
3. Idempotency & Conflict-Freedom: Repeated deliveries or retries safely upsert or purge without unique constraint violations.
4. Epistemic Integrity: Synchronizes only eligible claims; automatically purges ineligible claims.
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from collections.abc import Coroutine
from typing import Any, TypeVar

from celery import Task

from app.adapters.embeddings import GeminiEmbeddingAdapter, MockEmbeddingAdapter
from app.core.config import get_settings
from app.db.session import get_session_factory
from app.domain.embeddings import IndexingStatus
from app.repositories.audit_repo import AuditRepository
from app.repositories.claim_repo import ClaimRepository
from app.repositories.consent_repo import ConsentRepository
from app.repositories.embedding_repo import EmbeddingRepository
from app.repositories.evidence_repo import EvidenceRepository
from app.services.embedding_service import (
    EmbeddingProviderError,
    EmbeddingService,
    EmbeddingValidationError,
)
from app.workers.celery_app import QUEUE_AI_EXTRACTION, celery_app
from app.workers.sandbox import SandboxBaseTask, validate_safe_payload

logger = logging.getLogger("kaivinai.workers.embedding")

T = TypeVar("T")


def run_coro_sync(coro: Coroutine[Any, Any, T]) -> T:
    """Execute an async coroutine synchronously from sync Celery task worker threads."""
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = None

    if loop is not None and loop.is_running():
        import concurrent.futures

        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
            return pool.submit(asyncio.run, coro).result()
    else:
        return asyncio.run(coro)


async def execute_claim_embedding_sync(
    claim_id: uuid.UUID,
    model_name: str | None = None,
    options: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Execute vector embedding synchronization asynchronously within isolated DB session."""
    session_factory = get_session_factory()
    async with session_factory() as session:
        embedding_repo = EmbeddingRepository(session)
        claim_repo = ClaimRepository(session)
        consent_repo = ConsentRepository(session)
        evidence_repo = EvidenceRepository(session)
        audit_repo = AuditRepository(session)

        settings = get_settings()
        provider = (
            GeminiEmbeddingAdapter(
                api_key=settings.effective_gemini_api_key,
                model_id=settings.GEMINI_EMBEDDING_MODEL,
                dimension=settings.EMBEDDING_DIMENSION,
            )
            if settings.EMBEDDING_PROVIDER == "gemini"
            else MockEmbeddingAdapter(
                dimension=settings.EMBEDDING_DIMENSION,
                model_id=f"mock-embedding-{settings.EMBEDDING_DIMENSION}-v1",
            )
        )

        service = EmbeddingService(
            embedding_repo=embedding_repo,
            claim_repo=claim_repo,
            consent_repo=consent_repo,
            evidence_repo=evidence_repo,
            embedding_provider=provider,
            audit_repo=audit_repo,
            default_model_name=provider.model_id,
            default_dimension=settings.EMBEDDING_DIMENSION,
            default_provider="google-gemini"
            if settings.EMBEDDING_PROVIDER == "gemini"
            else "mock-internal",
        )

        result = await service.sync_claim_embedding(claim_id=claim_id, model_name=model_name)
        await session.commit()

        return {
            "claim_id": str(result.claim_id),
            "status": result.status.value,
            "embedding_id": str(result.embedding_id) if result.embedding_id else None,
            "model_id": str(result.model_id) if result.model_id else None,
            "dimension": result.dimension,
            "details": result.details,
        }


async def execute_claim_embedding_purge(
    claim_id: uuid.UUID,
    model_id: uuid.UUID | None = None,
) -> dict[str, Any]:
    """Execute vector embedding purge asynchronously within isolated DB session."""
    session_factory = get_session_factory()
    async with session_factory() as session:
        embedding_repo = EmbeddingRepository(session)
        claim_repo = ClaimRepository(session)
        consent_repo = ConsentRepository(session)
        evidence_repo = EvidenceRepository(session)
        provider = MockEmbeddingAdapter(dimension=1024)

        service = EmbeddingService(
            embedding_repo=embedding_repo,
            claim_repo=claim_repo,
            consent_repo=consent_repo,
            evidence_repo=evidence_repo,
            embedding_provider=provider,
        )

        purged_count = await service.purge_claim_embedding(claim_id=claim_id, model_id=model_id)
        await session.commit()

        return {
            "claim_id": str(claim_id),
            "status": IndexingStatus.PURGED.value,
            "purged_count": purged_count,
        }


@celery_app.task(  # type: ignore[untyped-decorator]
    bind=True,
    base=SandboxBaseTask,
    name="app.workers.embedding_tasks.sync_claim_embedding",
    queue=QUEUE_AI_EXTRACTION,
    max_retries=3,
    default_retry_delay=5.0,
)
def sync_claim_embedding(self: Task, payload: dict[str, Any]) -> dict[str, Any]:
    """Celery background task for asynchronous vector embedding generation and index synchronization.

    Enforces:
    - JSON-safe payload validation.
    - Idempotent upsert or automatic purge of ineligible claims.
    - Transient retry with exponential backoff; terminal failure isolation.
    """
    validate_safe_payload(payload)

    raw_claim_id = payload.get("claim_id")
    if not raw_claim_id:
        raise ValueError("Missing 'claim_id' in task payload")

    try:
        claim_id = uuid.UUID(str(raw_claim_id))
    except (ValueError, TypeError) as exc:
        raise ValueError(f"Invalid UUID for claim_id: {raw_claim_id}") from exc

    model_name = payload.get("model_name")
    options = payload.get("options") or {}

    try:
        return run_coro_sync(
            execute_claim_embedding_sync(claim_id, model_name=model_name, options=options)
        )
    except (EmbeddingValidationError, ValueError) as term_exc:
        logger.error(
            "Terminal domain failure during embedding sync for claim %s: %s",
            claim_id,
            term_exc,
            exc_info=True,
        )
        raise term_exc
    except EmbeddingProviderError as prov_exc:
        logger.warning(
            "Transient provider failure in sync_claim_embedding for claim %s (attempt %d): %s",
            claim_id,
            self.request.retries + 1,
            prov_exc,
        )
        backoff = min((self.default_retry_delay * (2**self.request.retries)), 60.0)
        raise self.retry(exc=prov_exc, countdown=backoff) from prov_exc
    except Exception as exc:
        logger.warning(
            "Unexpected error in sync_claim_embedding for claim %s (attempt %d): %s",
            claim_id,
            self.request.retries + 1,
            exc,
        )
        backoff = min((self.default_retry_delay * (2**self.request.retries)), 60.0)
        raise self.retry(exc=exc, countdown=backoff) from exc


@celery_app.task(  # type: ignore[untyped-decorator]
    bind=True,
    base=SandboxBaseTask,
    name="app.workers.embedding_tasks.purge_claim_embedding",
    queue=QUEUE_AI_EXTRACTION,
    max_retries=3,
    default_retry_delay=5.0,
)
def purge_claim_embedding(self: Task, payload: dict[str, Any]) -> dict[str, Any]:
    """Celery background task for purging vector embeddings when a claim is rejected or unconsented."""
    validate_safe_payload(payload)

    raw_claim_id = payload.get("claim_id")
    if not raw_claim_id:
        raise ValueError("Missing 'claim_id' in task payload")

    try:
        claim_id = uuid.UUID(str(raw_claim_id))
    except (ValueError, TypeError) as exc:
        raise ValueError(f"Invalid UUID for claim_id: {raw_claim_id}") from exc

    raw_model_id = payload.get("model_id")
    model_id = uuid.UUID(str(raw_model_id)) if raw_model_id else None

    try:
        return run_coro_sync(execute_claim_embedding_purge(claim_id, model_id=model_id))
    except Exception as exc:
        logger.error(
            "Error in purge_claim_embedding for claim %s: %s",
            claim_id,
            exc,
            exc_info=True,
        )
        raise exc
