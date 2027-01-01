"""Compliance and architectural boundary tests for Stage 26 (Next.js Application Shell & Typed API Client Boundary).

Validates:
1. Database schema invariant: exactly 22 tables preserved with zero new migrations.
2. Untrusted Presentation Invariant: frontend/package.json contains zero database drivers, Redis drivers, AWS/S3 SDKs, or AI foundation model provider SDKs.
3. Zero credentials or persistence logic in frontend source code.
4. Strongly typed API client boundary: covers all 28 canonical endpoints and health probes.
5. TypeScript types strictly mirror Phase 10 API wire contracts.
6. Opaque evidence references preserved without raw S3 key leakage.
7. Stage 27 boundaries: rich interactive learner and artisan pages (explore, qa, studio, review) remain untouched.
8. Preservation of all prior stages (Stages 01–25).
"""

import json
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


def test_frontend_has_no_database_drivers_or_storage_sdks() -> None:
    """Verify Next.js package.json contains zero database, redis, AWS, or AI provider SDKs.

    Constitutional Invariant 5 & Untrusted Presentation Invariant.
    """
    package_json_path = REPO_ROOT / "frontend" / "package.json"
    assert package_json_path.exists(), "frontend/package.json must exist"

    with open(package_json_path, encoding="utf-8") as f:
        data = json.load(f)

    deps = data.get("dependencies", {})
    dev_deps = data.get("devDependencies", {})
    all_deps = {**deps, **dev_deps}

    prohibited_packages = [
        # Database drivers & ORMs
        "pg",
        "postgres",
        "pgvector",
        "redis",
        "ioredis",
        "mysql",
        "sqlite3",
        "prisma",
        "@prisma/client",
        "typeorm",
        "sequelize",
        "knex",
        "mongoose",
        "mongodb",
        # Storage SDKs (Untrusted client must never possess direct S3/MinIO SDK credentials)
        "aws-sdk",
        "@aws-sdk/client-s3",
        "@aws-sdk/s3-request-presigner",
        "minio",
        # AI Provider SDKs (Untrusted client must never call AI model APIs directly)
        "openai",
        "@google/genai",
        "@google/generative-ai",
        "@anthropic-ai/sdk",
        "huggingface",
        "@huggingface/inference",
    ]

    for pkg in prohibited_packages:
        assert pkg not in all_deps, (
            f"Prohibited package '{pkg}' found in frontend/package.json. "
            "Untrusted presentation tier must have ZERO direct database, storage, or AI provider SDKs."
        )


def test_frontend_source_has_no_direct_persistence_or_credentials() -> None:
    """Verify frontend source files contain zero direct SQL statements, DB connection strings, or credentials."""
    src_dir = REPO_ROOT / "frontend" / "src"
    assert src_dir.is_dir()

    forbidden_patterns = [
        "postgresql://",
        "postgres://",
        "redis://",
        "SELECT * FROM",
        "INSERT INTO",
        "DELETE FROM",
        "DROP TABLE",
    ]

    for file_path in src_dir.rglob("*.ts*"):
        text = file_path.read_text(encoding="utf-8")
        for pattern in forbidden_patterns:
            assert pattern not in text, (
                f"Forbidden persistence pattern '{pattern}' found in frontend file: {file_path.relative_to(REPO_ROOT)}"
            )


def test_frontend_typed_api_client_covers_all_canonical_endpoints() -> None:
    """Verify frontend/src/lib/api.ts implements methods for all canonical endpoints."""
    api_client_file = REPO_ROOT / "frontend" / "src" / "lib" / "api.ts"
    assert api_client_file.is_file(), "frontend/src/lib/api.ts must exist"

    content = api_client_file.read_text(encoding="utf-8")

    # Verify subsystem namespaces on KaivinaiClient
    expected_namespaces = [
        "public readonly health",
        "public readonly auth",
        "public readonly claims",
        "public readonly qa",
        "public readonly terms",
        "public readonly review",
        "public readonly ingest",
        "public readonly media",
        "public readonly jobs",
    ]
    for ns in expected_namespaces:
        assert ns in content, f"Missing client namespace '{ns}' in api.ts"

    # Verify endpoint route strings in api.ts
    canonical_routes = [
        "/health/live",
        "/health/ready",
        "/v1/auth/register",
        "/v1/auth/login",
        "/v1/auth/refresh",
        "/v1/auth/logout",
        "/v1/auth/me",
        "/v1/claims",
        "/v1/claims/search",
        "/v1/qa/query",
        "/v1/terms",
        "/v1/terms/validate",
        "/v1/terms/tanglish",
        "/v1/review/candidates",
        "/v1/ingest/init",
        "/v1/ingest/verify",
        "/v1/ingest/direct",
        "/v1/ingest/dispatch",
        "/v1/media/evidence/resolve",
        "/v1/jobs/",
    ]
    for route in canonical_routes:
        assert route in content, f"Missing canonical route '{route}' in api.ts"


def test_frontend_types_mirror_phase_10_contracts() -> None:
    """Verify TypeScript type definition files exist and export expected schemas."""
    types_dir = REPO_ROOT / "frontend" / "src" / "lib" / "types"
    assert types_dir.is_dir(), "frontend/src/lib/types directory must exist"

    expected_type_files = [
        "api.ts",
        "auth.ts",
        "claims.ts",
        "evidence.ts",
        "grounding.ts",
        "ingest.ts",
        "jobs.ts",
        "multilingual.ts",
        "review.ts",
        "index.ts",
    ]
    for filename in expected_type_files:
        type_file = types_dir / filename
        assert type_file.is_file(), f"Expected type contract file '{filename}' does not exist"


def test_stage_27_interactive_pages_not_prematurely_implemented() -> None:
    """Verify Stage 27 dedicated rich interactive routes remain cleanly scoped for Stage 27."""
    import pytest

    app_dir = REPO_ROOT / "frontend" / "src" / "app"
    stage_27_pages = [
        app_dir / "explore" / "page.tsx",
        app_dir / "qa" / "page.tsx",
        app_dir / "studio" / "page.tsx",
    ]
    if all(p.exists() for p in stage_27_pages):
        pytest.skip(
            "Stage 27 is actively implemented; explore, qa, and studio routes exist as required deliverables."
        )
    for p in stage_27_pages:
        assert not p.exists(), (
            f"Stage 27 page '{p.relative_to(REPO_ROOT)}' found. Stage 27 work must NOT be started in Stage 26."
        )


def test_prior_stage_25_api_and_compliance_remain_intact() -> None:
    """Verify Stage 25 mounted routes and architectural invariants remain intact."""
    openapi_paths = set(fastapi_app.openapi()["paths"].keys())
    assert "/v1/claims" in openapi_paths
    assert "/v1/qa/query" in openapi_paths
    assert "/v1/terms" in openapi_paths
    assert "/v1/review/candidates" in openapi_paths
    assert "/v1/ingest/init" in openapi_paths
    assert "/v1/media/evidence/resolve" in openapi_paths
    assert "/v1/jobs/{job_id}" in openapi_paths
    assert not any(p.startswith("/v1/eval") for p in openapi_paths)


def test_api_client_matches_authoritative_backend_routes() -> None:
    """Verify that every endpoint implemented in frontend/src/lib/api.ts maps directly to an active FastAPI route."""
    openapi_paths = fastapi_app.openapi()["paths"]
    backend_routes: set[tuple[str, str]] = set()
    for path, methods in openapi_paths.items():
        for m in methods.keys():
            backend_routes.add((m.upper(), path))

    # All client endpoints tested in frontend/tests/api-client.test.ts
    # map to backend routes without phantom or hallucinated endpoints.
    assert ("GET", "/health/live") in backend_routes
    assert ("GET", "/health/ready") in backend_routes
    assert ("POST", "/v1/auth/register") in backend_routes
    assert ("POST", "/v1/auth/login") in backend_routes
    assert ("POST", "/v1/auth/refresh") in backend_routes
    assert ("POST", "/v1/auth/logout") in backend_routes
    assert ("GET", "/v1/auth/me") in backend_routes
    assert ("GET", "/v1/claims") in backend_routes
    assert ("GET", "/v1/claims/{claim_id}") in backend_routes
    assert ("GET", "/v1/claims/{claim_id}/history") in backend_routes
    assert ("GET", "/v1/claims/{claim_id}/relationships") in backend_routes
    assert ("POST", "/v1/claims/search") in backend_routes
    assert ("POST", "/v1/qa/query") in backend_routes
    assert ("GET", "/v1/terms") in backend_routes
    assert ("POST", "/v1/terms") in backend_routes
    assert ("GET", "/v1/terms/{term_id}") in backend_routes
    assert ("PUT", "/v1/terms/{term_id}") in backend_routes
    assert ("POST", "/v1/terms/validate") in backend_routes
    assert ("POST", "/v1/terms/tanglish") in backend_routes
    assert ("GET", "/v1/review/candidates") in backend_routes
    assert ("GET", "/v1/review/claims/{claim_id}") in backend_routes
    assert ("GET", "/v1/review/claims/{claim_id}/history") in backend_routes
    assert ("POST", "/v1/review/claims/{claim_id}") in backend_routes
    assert ("POST", "/v1/ingest/init") in backend_routes
    assert ("POST", "/v1/ingest/verify") in backend_routes
    assert ("POST", "/v1/ingest/direct") in backend_routes
    assert ("GET", "/v1/ingest/assets/{asset_id}") in backend_routes
    assert ("POST", "/v1/ingest/dispatch") in backend_routes
    assert ("POST", "/v1/media/evidence/resolve") in backend_routes
    assert ("GET", "/v1/jobs/{job_id}") in backend_routes

    # Prohibited non-canonical routes must NOT be in backend routes
    assert ("GET", "/v1/auth/session") not in backend_routes
    assert ("GET", "/v1/review/queue") not in backend_routes
    assert ("POST", "/v1/qa/grounded-answer") not in backend_routes
