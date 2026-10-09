"""Unit tests for Celery embedding tasks and sandbox payload validation."""

import uuid
from unittest.mock import AsyncMock, patch

import pytest

from app.workers.celery_app import QUEUE_AI_EXTRACTION, celery_app
from app.workers.embedding_tasks import purge_claim_embedding, sync_claim_embedding


def test_sync_claim_embedding_missing_claim_id_rejected() -> None:
    """Verify task rejects payload without claim_id."""
    with pytest.raises(ValueError, match="Missing 'claim_id'"):
        sync_claim_embedding.run(payload={})


def test_sync_claim_embedding_malformed_uuid_rejected() -> None:
    """Verify task rejects malformed UUID string."""
    with pytest.raises(ValueError, match="Invalid UUID for claim_id"):
        sync_claim_embedding.run(payload={"claim_id": "not-a-valid-uuid"})


def test_sync_claim_embedding_unsafe_payload_rejected() -> None:
    """Verify task rejects payload with prohibited/sensitive fields or non-serializable objects."""
    with pytest.raises(ValueError, match="detected sensitive credential key"):
        sync_claim_embedding.run(payload={"claim_id": str(uuid.uuid4()), "password": "secret"})

    with pytest.raises(ValueError, match="non-JSON-serializable object"):
        sync_claim_embedding.run(payload={"claim_id": str(uuid.uuid4()), "raw_file": object()})


def test_purge_claim_embedding_missing_claim_id_rejected() -> None:
    """Verify purge task rejects payload without claim_id."""
    with pytest.raises(ValueError, match="Missing 'claim_id'"):
        purge_claim_embedding.run(payload={})


def test_sync_claim_embedding_successful() -> None:
    """Verify sync_claim_embedding task executes and returns expected dictionary."""
    claim_id = str(uuid.uuid4())
    mock_ret = {
        "claim_id": claim_id,
        "status": "INDEXED",
        "embedding_id": str(uuid.uuid4()),
        "model_id": str(uuid.uuid4()),
        "dimension": 1024,
        "details": ["Successfully synchronized embedding into vector index."],
    }

    with patch(
        "app.workers.embedding_tasks.execute_claim_embedding_sync", new_callable=AsyncMock
    ) as mock_exec:
        mock_exec.return_value = mock_ret
        output = sync_claim_embedding.run(payload={"claim_id": claim_id})

    assert output["claim_id"] == claim_id
    assert output["status"] == "INDEXED"
    assert output["dimension"] == 1024


def test_sync_claim_embedding_ineligible_purged() -> None:
    """Verify sync_claim_embedding task returns INELIGIBLE/PURGED for unapproved claim."""
    claim_id = str(uuid.uuid4())
    mock_ret = {
        "claim_id": claim_id,
        "status": "PURGED",
        "embedding_id": None,
        "model_id": str(uuid.uuid4()),
        "dimension": 1024,
        "details": ["Claim status 'CANDIDATE' is not ARTISAN_APPROVED."],
    }

    with patch(
        "app.workers.embedding_tasks.execute_claim_embedding_sync", new_callable=AsyncMock
    ) as mock_exec:
        mock_exec.return_value = mock_ret
        output = sync_claim_embedding.run(payload={"claim_id": claim_id})

    assert output["claim_id"] == claim_id
    assert output["status"] == "PURGED"
    assert "not ARTISAN_APPROVED" in output["details"][0]


def test_purge_claim_embedding_successful() -> None:
    """Verify purge_claim_embedding task executes and returns purge confirmation."""
    claim_id = str(uuid.uuid4())
    mock_ret = {
        "claim_id": claim_id,
        "status": "PURGED",
        "purged_count": 1,
    }

    with patch(
        "app.workers.embedding_tasks.execute_claim_embedding_purge", new_callable=AsyncMock
    ) as mock_exec:
        mock_exec.return_value = mock_ret
        output = purge_claim_embedding.run(payload={"claim_id": claim_id})

    assert output["claim_id"] == claim_id
    assert output["status"] == "PURGED"
    assert output["purged_count"] == 1


def test_task_queue_routing() -> None:
    """Verify task routing configuration routes embedding tasks to QUEUE_AI_EXTRACTION."""
    route = celery_app.conf.task_routes.get("app.workers.embedding_tasks.*")
    assert route == {"queue": QUEUE_AI_EXTRACTION}
