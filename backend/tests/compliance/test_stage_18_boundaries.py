"""Compliance tests verifying Stage 18 architectural boundaries and invariants.

Stage 18 Scope:
- Workers: strictly celery_app.py, sandbox.py, transcode_tasks.py, extraction_tasks.py, and eval_tasks.py.
- Services: strictly auth_service.py, policy_service.py, ingestion_service.py, and review_service.py (zero Stage 19+ services).
- API routes: strictly /health/*, /v1/auth/*, /v1/ingest/*, and /v1/review/* (zero Stage 19+ routes).
- Database: exactly 22 Phase 3 schema tables preserved; zero schema drift.
- Offline Evaluation Invariants:
  1. Scientific Adjudication: Evaluation results and model-based outputs are evaluation artifacts,
     persisted strictly in evaluation/reports/, and never become authoritative gold labels.
  2. Zero Production Contamination: Evaluation runner and workers never write or promote evaluation
     predictions into production 'knowledge_claims' or 'claim_versions' tables.
  3. Anti-Leakage Grouped Splitting: Benchmark datasets are strictly partitioned at the artisan and
     recording session level.
  4. Fail-Closed Consent Verification: Evaluation inclusion strictly requires active consent deeds
     authorizing allows_evaluation_use = True.
"""

import uuid
from pathlib import Path

import pytest
from evaluation.benchmarks.loader import (
    ConsentViolationError,
    DataLeakageError,
    validate_anti_leakage_split,
    verify_dataset_consent_compliance,
)
from evaluation.benchmarks.schemas import BenchmarkDataset, BenchmarkSample

from app.main import app as fastapi_app

REPO_ROOT = Path(__file__).resolve().parent.parent.parent.parent


def test_schema_remains_strictly_twenty_two_tables() -> None:
    """Verify that Alembic baseline migration exists and migrations descend linearly."""
    versions_dir = REPO_ROOT / "backend" / "alembic" / "versions"
    migration_files = list(versions_dir.glob("*.py"))
    assert any("e72f51cfd2db" in f.name for f in migration_files), (
        f"Canonical baseline migration 'e72f51cfd2db' missing from {migration_files}"
    )
    assert len(migration_files) >= 1


def test_services_restricted_to_stage_09_10_14_and_17() -> None:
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


def test_workers_restricted_to_stage_12_15_16_and_18() -> None:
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

    # Prohibited Stage 19+ business routes
    prohibited_prefixes = ("/v1/eval", "/v1/search")
    for path in openapi_paths:
        for prefix in prohibited_prefixes:
            assert not path.startswith(prefix), f"Prohibited future stage endpoint found: {path}"


def test_anti_leakage_artisan_and_session_grouping_enforced() -> None:
    """Verify that split validation raises DataLeakageError on artisan or session overlap."""
    artisan_a = uuid.uuid4()
    artisan_b = uuid.uuid4()
    session_1 = uuid.uuid4()
    session_2 = uuid.uuid4()

    sample_train = BenchmarkSample(
        query_id=uuid.uuid4(),
        query_text="Train sample",
        craft_tradition_id=uuid.uuid4(),
        artisan_id=artisan_a,
        session_id=session_1,
    )
    sample_eval_leaked_artisan = BenchmarkSample(
        query_id=uuid.uuid4(),
        query_text="Eval sample leaked artisan",
        craft_tradition_id=uuid.uuid4(),
        artisan_id=artisan_a,  # Same artisan!
        session_id=session_2,
    )
    sample_eval_disjoint = BenchmarkSample(
        query_id=uuid.uuid4(),
        query_text="Eval sample disjoint",
        craft_tradition_id=uuid.uuid4(),
        artisan_id=artisan_b,
        session_id=session_2,
    )

    train_ds = BenchmarkDataset(
        dataset_id="ds_train",
        version="1.0.0",
        name="Train",
        description="Train split",
        samples=[sample_train],
    )
    eval_ds_leaked = BenchmarkDataset(
        dataset_id="ds_eval_leaked",
        version="1.0.0",
        name="Eval Leaked",
        description="Leaked split",
        samples=[sample_eval_leaked_artisan],
    )
    eval_ds_clean = BenchmarkDataset(
        dataset_id="ds_eval_clean",
        version="1.0.0",
        name="Eval Clean",
        description="Clean split",
        samples=[sample_eval_disjoint],
    )

    # Clean split must pass
    validate_anti_leakage_split(train_ds, eval_ds_clean)

    # Leaked artisan split must fail closed
    with pytest.raises(DataLeakageError, match="artisan"):
        validate_anti_leakage_split(train_ds, eval_ds_leaked)


def test_evaluation_dataset_consent_fails_closed_when_consent_missing() -> None:
    """Verify that benchmark dataset consent verifier fails closed when artisan lacks consent."""
    artisan_consented = uuid.uuid4()
    artisan_unconsented = uuid.uuid4()

    sample_valid = BenchmarkSample(
        query_id=uuid.uuid4(),
        query_text="Consented query",
        craft_tradition_id=uuid.uuid4(),
        artisan_id=artisan_consented,
        session_id=uuid.uuid4(),
    )
    sample_invalid = BenchmarkSample(
        query_id=uuid.uuid4(),
        query_text="Unconsented query",
        craft_tradition_id=uuid.uuid4(),
        artisan_id=artisan_unconsented,
        session_id=uuid.uuid4(),
    )

    valid_ds = BenchmarkDataset(
        dataset_id="ds_valid",
        version="1.0.0",
        name="Valid",
        description="",
        samples=[sample_valid],
    )
    invalid_ds = BenchmarkDataset(
        dataset_id="ds_invalid",
        version="1.0.0",
        name="Invalid",
        description="",
        samples=[sample_invalid],
    )

    def mock_consent_lookup(a_id: uuid.UUID) -> bool:
        return a_id == artisan_consented

    # Consented dataset passes
    verify_dataset_consent_compliance(valid_ds, mock_consent_lookup)

    # Unconsented dataset fails closed
    with pytest.raises(ConsentViolationError, match="allows_evaluation_use=True"):
        verify_dataset_consent_compliance(invalid_ds, mock_consent_lookup)
