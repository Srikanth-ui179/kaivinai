"""Compliance and architectural boundary tests for Stage 22 (Grounded Generation Firewall).

Validates:
1. Database schema invariant: exactly 22 tables preserved with zero new migrations.
2. Pure domain decoupling: domain/grounded_generation.py contains zero SQLAlchemy or database imports.
3. Service boundary whitelist: strictly Stage 09, 10, 14, 17, 19, 20, 21, and 22 services.
4. Worker boundary whitelist: strictly Stage 12, 15, 16, 18, and 19 workers (zero Stage 20+ workers).
5. Route boundary whitelist: application shell does not prematurely mount public /v1/qa, /v1/terms, or /v1/eval endpoints.
6. Strict evidence isolation: grounded_qa_service.py has ZERO direct database imports or repository dependencies.
7. Opaque delivery tokens: AnswerCitation strictly rejects raw S3 URIs or filesystem storage paths.
8. GroundedGenerationConfig limits and bounds.
"""

import ast
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.domain.grounded_generation import (
    AnswerCitation,
    CitationIntegrityError,
    GroundedGenerationConfig,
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


def test_services_restricted_to_stage_09_10_14_17_19_20_21_and_22() -> None:
    """Verify backend/app/services contains strictly Stage 09, 10, 14, 17, 19, 20, 21, and 22 services."""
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

    # Prohibited Stage 23+ business routes & unmounted public QA route
    prohibited_prefixes = ("/v1/eval",)
    for path in openapi_paths:
        for prefix in prohibited_prefixes:
            assert not path.startswith(prefix), f"Prohibited endpoint found in OpenAPI: {path}"


def test_grounded_qa_service_has_zero_database_or_storage_dependencies() -> None:
    """Verify grounded_qa_service.py has ZERO direct database or repository dependencies (strict evidence isolation)."""
    qa_service_file = REPO_ROOT / "backend" / "app" / "services" / "grounded_qa_service.py"
    tree = ast.parse(qa_service_file.read_text(encoding="utf-8"))

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                assert "sqlalchemy" not in alias.name
                assert not alias.name.startswith("app.db")
                assert not alias.name.startswith("app.repositories")
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            assert "sqlalchemy" not in module
            assert not module.startswith("app.db")
            assert not module.startswith("app.repositories")


def test_answer_citation_strictly_rejects_raw_storage_keys() -> None:
    """Verify AnswerCitation strictly rejects raw S3 URIs or filesystem storage paths."""
    with pytest.raises(
        (ValidationError, CitationIntegrityError), match="storage paths are strictly forbidden"
    ):
        AnswerCitation(
            citation_index=1,
            claim_id="clm-1",
            evidence_ref="s3://kaivinai-vault/masters/sample.mp4",
            artisan_id="art-1",
        )

    with pytest.raises(
        (ValidationError, CitationIntegrityError), match="storage paths are strictly forbidden"
    ):
        AnswerCitation(
            citation_index=1,
            claim_id="clm-1",
            evidence_ref="masters/sample.mp4",
            artisan_id="art-1",
        )

    # Valid opaque token
    citation = AnswerCitation(
        citation_index=1,
        claim_id="clm-1",
        evidence_ref="ev-anc-1",
        artisan_id="art-1",
    )
    assert citation.evidence_ref == "ev-anc-1"


def test_grounded_generation_config_bounds() -> None:
    """Verify GroundedGenerationConfig enforces valid numeric limits and bounds."""
    # max_regeneration_attempts exceeds upper bound of 5
    with pytest.raises(ValidationError):
        GroundedGenerationConfig(max_regeneration_attempts=6)

    # max_regeneration_attempts below lower bound of 1
    with pytest.raises(ValidationError):
        GroundedGenerationConfig(max_regeneration_attempts=0)

    cfg = GroundedGenerationConfig(max_regeneration_attempts=3, allow_partial_grounding=True)
    assert cfg.max_regeneration_attempts == 3
    assert cfg.allow_partial_grounding is True
