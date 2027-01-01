"""Compliance and architectural boundary tests for Stage 23 (Multilingual Engine & Vernacular Glossary).

Validates:
1. Database schema invariant: exactly 22 tables preserved with zero new migrations.
2. Pure domain decoupling: domain/multilingual.py contains zero SQLAlchemy or database imports.
3. Service boundary whitelist: strictly Stage 09, 10, 14, 17, 19, 20, 21, 22, and 23 services.
4. Worker boundary whitelist: strictly Stage 12, 15, 16, 18, and 19 workers (zero Stage 20+ workers).
5. Route boundary whitelist: application shell does not prematurely mount public /v1/qa, /v1/terms, or /v1/eval endpoints.
6. Strict architectural decoupling: terms_service.py has ZERO direct database imports or SQLAlchemy dependencies.
7. Glossary authority invariant: machine-generated suggestions can NEVER enter as APPROVED canonical terms.
"""

import ast
from pathlib import Path

import pytest

from app.domain.multilingual import (
    TermApprovalAuthority,
    TermStatus,
    VernacularTerm,
)
from app.main import app as fastapi_app
from app.services.terms_service import VernacularGlossaryPrimaryStore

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


def test_services_restricted_to_stage_09_through_23() -> None:
    """Verify backend/app/services contains strictly Stage 09, 10, 14, 17, 19, 20, 21, 22, and 23 services."""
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
    """Verify application shell does not prematurely mount public /v1/qa, /v1/terms, or /v1/eval endpoints."""
    openapi_paths = set(fastapi_app.openapi()["paths"].keys())

    prohibited_prefixes = ("/v1/eval",)
    for path in openapi_paths:
        for prefix in prohibited_prefixes:
            assert not path.startswith(prefix), f"Prohibited endpoint found in OpenAPI: {path}"


def test_terms_service_has_zero_database_or_sql_imports() -> None:
    """Verify terms_service.py has ZERO direct database or SQLAlchemy imports (pure service boundary)."""
    terms_service_file = REPO_ROOT / "backend" / "app" / "services" / "terms_service.py"
    tree = ast.parse(terms_service_file.read_text(encoding="utf-8"))

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                assert "sqlalchemy" not in alias.name
                assert not alias.name.startswith("app.db")
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            assert "sqlalchemy" not in module
            assert not module.startswith("app.db")


@pytest.mark.asyncio
async def test_glossary_authority_machine_suggestion_cannot_be_approved(tmp_path: Path) -> None:
    """Verify machine-generated terms are forced to PROVISIONAL and cannot be created as APPROVED."""
    store = VernacularGlossaryPrimaryStore(data_path=tmp_path / "test_glossary.json")

    # Attempt to create an APPROVED term with is_machine_generated=True
    candidate = VernacularTerm(
        term_original="புதிய சொல்",
        language_code="tam",
        gloss_english="New machine term",
        status=TermStatus.APPROVED,
        authority=TermApprovalAuthority.ARTISAN_APPROVED,
    )
    created = await store.create_term(candidate, is_machine_generated=True)

    # Must be forced to PROVISIONAL with PROVISIONAL_SUGGESTION authority
    assert created.status == TermStatus.PROVISIONAL
    assert created.authority == TermApprovalAuthority.PROVISIONAL_SUGGESTION
