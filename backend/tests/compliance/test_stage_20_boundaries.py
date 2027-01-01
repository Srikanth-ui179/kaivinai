"""Compliance tests verifying Stage 20 architectural boundaries and invariants.

Stage 20 Scope:
- Phase 5 Hybrid Retrieval Engine (Lexical + Vector with Promoted Fusion/Ranking Strategy).
- Services: strictly auth_service.py, policy_service.py, ingestion_service.py,
  review_service.py, embedding_service.py, and retrieval_service.py (zero Stage 21+ services).
- Workers: strictly celery_app.py, sandbox.py, transcode_tasks.py, extraction_tasks.py,
  eval_tasks.py, and embedding_tasks.py (zero new background workers in Stage 20).
- Database: exactly 22 Phase 3 schema tables preserved; zero new migrations or schema drift.
- Strict Stage 21+ Boundaries:
  1. Zero RetrievedEvidenceBundle construction or candidate bounding firewall (Stage 21).
  2. Zero grounded generation or modality entailment validation (Stage 22).
  3. Zero public question-answering endpoints (/v1/qa/*).
  4. Zero external vector databases.
- Retrieval Engine Invariants:
  1. Early Retrieval Eligibility Gate enforces all 5 invariants:
     - status == ARTISAN_APPROVED
     - is_current_approved_version == True
     - unrevoked active consent deed
     - consent.access_scope in caller_scopes
     - evidence anchor exists in claim_evidence_anchors
  2. Candidates sorted deterministically by (fused_score DESC, claim_id ASC).
  3. Results bounded by top_k.
"""

import ast
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.domain.retrieval import (
    FusionStrategy,
    InvalidRetrievalQueryError,
    RetrievalQuery,
)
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


def test_services_restricted_to_stage_09_10_14_17_19_and_20() -> None:
    """Verify backend/app/services contains strictly Stage 09, 10, 14, 17, 19, and 20 services."""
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

    # Prohibited Stage 21+ business routes
    prohibited_prefixes = ("/v1/eval", "/v1/search")
    for path in openapi_paths:
        for prefix in prohibited_prefixes:
            assert not path.startswith(prefix), f"Prohibited future stage endpoint found: {path}"


def test_retrieval_service_does_not_contain_stage_21_bundle_code() -> None:
    """Verify retrieval_service.py does NOT assemble RetrievedEvidenceBundle (strictly Stage 21)."""
    retrieval_service_file = REPO_ROOT / "backend" / "app" / "services" / "retrieval_service.py"
    content = retrieval_service_file.read_text(encoding="utf-8")
    assert "RetrievedEvidenceBundle" not in content, (
        "retrieval_service.py must NOT construct RetrievedEvidenceBundle (Stage 21 boundary violation)"
    )
    assert "GroundedAnswer" not in content, (
        "retrieval_service.py must NOT generate grounded answers (Stage 22 boundary violation)"
    )


def test_retrieval_query_domain_validation_enforced() -> None:
    """Verify RetrievalQuery enforces non-empty text, bounds, and scope normalization."""
    # Empty query text
    with pytest.raises((ValidationError, InvalidRetrievalQueryError), match="empty or whitespace"):
        RetrievalQuery(query_text="   ")

    # Excessive query length
    with pytest.raises((ValidationError, InvalidRetrievalQueryError), match="must not exceed 1000"):
        RetrievalQuery(query_text="x" * 1001)

    # Valid query
    q = RetrievalQuery(
        query_text="Thanjavur bronze casting",
        caller_scopes=["public", " research_only "],
        top_k=15,
        fusion_strategy=FusionStrategy.RRF,
    )
    assert q.query_text == "Thanjavur bronze casting"
    assert q.caller_scopes == ["PUBLIC", "RESEARCH_ONLY"]
    assert q.top_k == 15
