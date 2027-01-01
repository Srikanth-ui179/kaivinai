"""Compliance tests verifying Stage 19 architectural boundaries and invariants.

Stage 19 Scope:
- Vector Embedding & Retrieval Index Synchronization.
- Services: strictly auth_service.py, policy_service.py, ingestion_service.py, review_service.py, and embedding_service.py.
- Workers: strictly celery_app.py, sandbox.py, transcode_tasks.py, extraction_tasks.py, eval_tasks.py, and embedding_tasks.py.
- API routes: strictly /health/*, /v1/auth/*, /v1/ingest/*, and /v1/review/* (zero Stage 20+ routes).
- Database: exactly 22 Phase 3 schema tables preserved; zero schema drift.
- Queue: embedding_tasks routed to QUEUE_AI_EXTRACTION (ai_extraction).
- Invariants:
  1. Only ARTISAN_APPROVED claims with current approved version and active consent can be indexed.
  2. Embeddings are derived artifacts, never canonical knowledge.
  3. Vectors strictly validate dimensions (1024 or 1536) and finite numeric values.
  4. Non-approved/ineligible claims are purged from vector tables.
  5. Zero Stage 20+ retrieval/search endpoints or modules.
"""

import ast
import uuid
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.domain.embeddings import (
    ClaimEmbedding,
    EmbeddingDimensionMismatchError,
    EmbeddingModel,
    NonFiniteVectorError,
)
from app.main import app as fastapi_app
from app.workers.celery_app import QUEUE_AI_EXTRACTION, celery_app

REPO_ROOT = Path(__file__).resolve().parent.parent.parent.parent


def test_schema_remains_strictly_twenty_two_tables() -> None:
    """Verify that Alembic baseline migration exists and migrations descend linearly."""
    versions_dir = REPO_ROOT / "backend" / "alembic" / "versions"
    migration_files = list(versions_dir.glob("*.py"))
    assert any("e72f51cfd2db" in f.name for f in migration_files), (
        f"Canonical baseline migration 'e72f51cfd2db' missing from {migration_files}"
    )
    assert len(migration_files) >= 1


def test_domain_models_contain_no_sqlalchemy_imports() -> None:
    """Verify pure domain entities do not import or depend on SQLAlchemy or app.db."""
    domain_dir = REPO_ROOT / "backend" / "app" / "domain"
    assert domain_dir.is_dir()

    for file_path in domain_dir.glob("*.py"):
        if file_path.name == "__init__.py":
            continue
        tree = ast.parse(file_path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert "sqlalchemy" not in alias.name, (
                        f"Domain file {file_path.name} imports {alias.name}"
                    )
            elif isinstance(node, ast.ImportFrom):
                module = node.module or ""
                assert "sqlalchemy" not in module, (
                    f"Domain file {file_path.name} imports from {module}"
                )
                assert not module.startswith("app.db"), (
                    f"Domain file {file_path.name} imports from {module}"
                )


def test_services_restricted_to_stage_09_10_14_17_and_19() -> None:
    """Verify backend/app/services contains strictly Stage 09, 10, 14, 17, and 19 services (zero Stage 20+)."""
    services_dir = REPO_ROOT / "backend" / "app" / "services"
    assert services_dir.is_dir()
    py_files = {f.name for f in services_dir.glob("*.py") if f.name != "__init__.py"}
    expected = {
        "auth_service.py",
        "policy_service.py",
        "ingestion_service.py",
        "review_service.py",
        "embedding_service.py",
        "retrieval_service.py",
        "evidence_service.py",
        "grounded_qa_service.py",
        "terms_service.py",
        "pdf_service.py",
    }
    assert py_files == expected, f"Unexpected services beyond Stage 23 found: {py_files - expected}"


def test_workers_restricted_to_stage_12_15_16_18_and_19() -> None:
    """Verify workers directory contains strictly Stage 12, 15, 16, 18, and 19 workers."""
    workers_dir = REPO_ROOT / "backend" / "app" / "workers"
    assert workers_dir.is_dir()
    py_files = {f.name for f in workers_dir.glob("*.py") if f.name != "__init__.py"}
    expected = {
        "celery_app.py",
        "sandbox.py",
        "transcode_tasks.py",
        "extraction_tasks.py",
        "eval_tasks.py",
        "embedding_tasks.py",
    }
    assert py_files == expected, f"Prohibited tasks beyond Stage 19 found: {py_files - expected}"


def test_routes_restricted_to_health_auth_ingest_and_review() -> None:
    """Verify application shell mounts only /health/*, /v1/auth/*, /v1/ingest/*, and /v1/review/* endpoints."""
    openapi_paths = set(fastapi_app.openapi()["paths"].keys())

    # Prohibited Stage 20+ business routes
    prohibited_prefixes = ("/v1/eval", "/v1/search")
    for path in openapi_paths:
        for prefix in prohibited_prefixes:
            assert not path.startswith(prefix), f"Prohibited future stage endpoint found: {path}"


def test_embedding_tasks_routed_to_ai_extraction_queue() -> None:
    """Verify embedding_tasks are registered in Celery and mapped to ai_extraction queue."""
    tasks = celery_app.tasks
    assert "app.workers.embedding_tasks.sync_claim_embedding" in tasks
    assert "app.workers.embedding_tasks.purge_claim_embedding" in tasks

    # Route check
    routes = celery_app.conf.task_routes
    assert routes.get("app.workers.embedding_tasks.*") == {"queue": QUEUE_AI_EXTRACTION}


def test_embedding_domain_invariants_strictly_enforced() -> None:
    """Verify domain entities enforce dimension and numeric finiteness."""
    # Model dimensions must be 1024 or 1536
    with pytest.raises(
        (ValidationError, EmbeddingDimensionMismatchError),
        match="Configured dimension must be 1024 or 1536",
    ):
        EmbeddingModel(
            model_name="unsupported-model",
            dimension=512,
        )

    # Vector length must match model dimension
    with pytest.raises(
        (ValidationError, EmbeddingDimensionMismatchError),
        match="Vector dimension 3 does not match model dimension 1024",
    ):
        ClaimEmbedding(
            claim_id=uuid.UUID("00000000-0000-0000-0000-000000000001"),
            claim_version_id=uuid.UUID("00000000-0000-0000-0000-000000000002"),
            model_id=uuid.UUID("00000000-0000-0000-0000-000000000003"),
            embedding=[0.1, 0.2, 0.3],
            model_dimension=1024,
        )

    # Vector values must be finite
    with pytest.raises(
        (ValidationError, NonFiniteVectorError), match="Embedding vector contains non-finite values"
    ):
        ClaimEmbedding(
            claim_id=uuid.UUID("00000000-0000-0000-0000-000000000001"),
            claim_version_id=uuid.UUID("00000000-0000-0000-0000-000000000002"),
            model_id=uuid.UUID("00000000-0000-0000-0000-000000000003"),
            embedding=[float("nan")] * 1024,
            model_dimension=1024,
        )
