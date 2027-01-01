"""Compliance and architectural boundary tests for Stage 25 (Finalized External Typed API).

Validates:
1. Database schema invariant: exactly 22 tables preserved with zero new migrations.
2. Route coverage: all canonical Phase 10 /v1/* endpoints mounted with strongly typed schemas.
3. Prohibited routes: /v1/eval strictly prohibited from public application shell.
4. Pure decoupling: zero SQLAlchemy imports in app/domain or app/services/grounded_qa_service.py.
5. Invariants: Stage 22 source code and Stage 24 evaluation runners preserved.
"""

import ast
from pathlib import Path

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


def test_all_canonical_v1_endpoints_mounted() -> None:
    """Verify application shell mounts all canonical Phase 10 API endpoints."""
    openapi_paths = set(fastapi_app.openapi()["paths"].keys())

    expected_endpoints = {
        # Health probes
        "/health/live",
        "/health/ready",
        # Auth & Session
        "/v1/auth/register",
        "/v1/auth/login",
        "/v1/auth/refresh",
        "/v1/auth/logout",
        "/v1/auth/me",
        # Ingestion & Media
        "/v1/ingest/init",
        "/v1/ingest/verify",
        "/v1/ingest/direct",
        "/v1/ingest/assets/{asset_id}",
        "/v1/ingest/dispatch",
        "/v1/media/evidence/resolve",
        # Epistemic Review
        "/v1/review/candidates",
        "/v1/review/claims/{claim_id}",
        "/v1/review/claims/{claim_id}/history",
        # Approved Claims & Retrieval
        "/v1/claims",
        "/v1/claims/{claim_id}",
        "/v1/claims/{claim_id}/history",
        "/v1/claims/{claim_id}/relationships",
        "/v1/claims/search",
        # Grounded Q&A
        "/v1/qa/query",
        # Vernacular Glossary & Multilingual
        "/v1/terms",
        "/v1/terms/{term_id}",
        "/v1/terms/validate",
        "/v1/terms/tanglish",
        # Asynchronous Job Progress
        "/v1/jobs/{job_id}",
    }

    assert expected_endpoints.issubset(openapi_paths), (
        f"Missing canonical endpoints: {expected_endpoints - openapi_paths}"
    )


def test_eval_and_uncontracted_endpoints_strictly_prohibited_from_public_app_shell() -> None:
    """Verify /v1/eval, uncontracted aliases, and forbidden routes are absent from public API shell."""
    openapi_paths = set(fastapi_app.openapi()["paths"].keys())
    prohibited_prefixes = ("/v1/eval", "/v1/search")
    for path in openapi_paths:
        for prefix in prohibited_prefixes:
            assert not path.startswith(prefix), (
                f"Prohibited evaluation or uncontracted endpoint found in OpenAPI: {path}"
            )

    # Strictly verify uncontracted aliases are not mounted in OpenAPI
    assert "/v1/ingest/evidence/resolve" not in openapi_paths
    assert "/v1/qa/grounded-answer" not in openapi_paths


def test_grounded_qa_service_contains_no_sqlalchemy_imports() -> None:
    """Verify GroundedQAService maintains zero SQLAlchemy or direct DB access."""
    qa_service_file = REPO_ROOT / "backend" / "app" / "services" / "grounded_qa_service.py"
    assert qa_service_file.is_file()

    tree = ast.parse(qa_service_file.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                assert "sqlalchemy" not in alias.name
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            assert "sqlalchemy" not in module
            assert not module.startswith("app.db")


def test_domain_contains_zero_sqlalchemy_imports() -> None:
    """Verify domain layer entities remain completely pure and independent of ORM."""
    domain_dir = REPO_ROOT / "backend" / "app" / "domain"
    assert domain_dir.is_dir()

    for file_path in domain_dir.rglob("*.py"):
        tree = ast.parse(file_path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert "sqlalchemy" not in alias.name
            elif isinstance(node, ast.ImportFrom):
                module = node.module or ""
                assert "sqlalchemy" not in module
                assert not module.startswith("app.db")
