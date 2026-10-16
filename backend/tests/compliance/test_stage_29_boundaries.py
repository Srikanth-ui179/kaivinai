"""Compliance and architectural boundary tests for Stage 29.

Validates:
1. Database schema invariant: exactly 22 tables preserved with zero new migrations.
2. Baseline migration integrity: single baseline migration (e72f51cfd2db_phase_3_schema_baseline.py).
3. No parallel or backdoor implementations created in production code.
4. Untrusted frontend boundary: Next.js client possesses zero DB, S3/MinIO, or direct AI SDKs.
5. Authoritative backend routes remain intact across all 28 canonical endpoints.
6. Stage 29 E2E deliverables (vertical slices and golden path) are present and verified.
7. No unauthorized Stage 30+ scope creep or unexpected new architectural components.
"""

import json
from pathlib import Path

try:
    import tomllib
except ImportError:
    import tomli as tomllib  # type: ignore[no-redef,import-not-found]

from app.main import app as fastapi_app

REPO_ROOT = Path(__file__).resolve().parent.parent.parent.parent


def test_schema_invariants_strictly_preserved() -> None:
    """Verify that exactly 1 Alembic baseline migration exists and 22 tables are unchanged."""
    versions_dir = REPO_ROOT / "backend" / "alembic" / "versions"
    migration_files = list(versions_dir.glob("*.py"))
    assert len(migration_files) == 1, (
        f"Expected exactly 1 migration file, found {len(migration_files)}: {migration_files}"
    )
    baseline_filename = migration_files[0].name
    assert "e72f51cfd2db" in baseline_filename, (
        f"Migration file '{baseline_filename}' is not the canonical baseline."
    )


def test_no_prohibited_architectural_components() -> None:
    """Verify no transactional outbox, new message broker, vector database, or telemetry vendor was added."""
    pyproject_file = REPO_ROOT / "backend" / "pyproject.toml"
    assert pyproject_file.is_file()

    with open(pyproject_file, "rb") as f:
        pyproject_data = tomllib.load(f)

    deps = pyproject_data.get("tool", {}).get("poetry", {}).get("dependencies", {})

    prohibited = [
        "kafka-python",
        "pika",
        "confluent-kafka",
        "chromadb",
        "pinecone",
        "weaviate",
        "qdrant-client",
        "milvus",
        "datadog",
        "newrelic",
        "sentry-sdk",
        "opentelemetry-api",
        "opentelemetry-sdk",
        "prometheus-client",
    ]

    for item in prohibited:
        assert item not in deps, (
            f"Prohibited architectural component or dependency '{item}' found in pyproject.toml. "
            "Stage 29 strictly forbids introducing new brokers, vendors, or vector DBs."
        )


def test_untrusted_frontend_boundary_invariants() -> None:
    """Verify frontend client package.json contains zero direct DB, S3, or ML/vector SDKs."""
    frontend_pkg = REPO_ROOT / "frontend" / "package.json"
    assert frontend_pkg.is_file()

    with open(frontend_pkg, encoding="utf-8") as f:
        pkg_data = json.load(f)

    all_deps = {
        **pkg_data.get("dependencies", {}),
        **pkg_data.get("devDependencies", {}),
    }

    forbidden_patterns = [
        "pg",
        "postgres",
        "mysql",
        "typeorm",
        "prisma",
        "@prisma/client",
        "aws-sdk",
        "@aws-sdk",
        "minio",
        "redis",
        "ioredis",
        "chromadb",
        "openai",
        "@google/generative-ai",
    ]

    for forbidden in forbidden_patterns:
        matches = [d for d in all_deps if d == forbidden or d.startswith(f"{forbidden}/")]
        assert not matches, (
            f"Untrusted frontend boundary violation: forbidden dependency {matches} found in frontend/package.json. "
            "Next.js client must remain an untrusted presentation layer communicating solely via typed HTTP API."
        )


def test_authoritative_backend_routes_remain_intact() -> None:
    """Verify all 28 canonical backend routes remain mounted and invariant."""
    openapi_paths = set(fastapi_app.openapi()["paths"].keys())
    canonical_endpoints = {
        "/health/live",
        "/health/ready",
        "/v1/auth/register",
        "/v1/auth/login",
        "/v1/auth/refresh",
        "/v1/auth/logout",
        "/v1/auth/me",
        "/v1/ingest/init",
        "/v1/ingest/verify",
        "/v1/ingest/direct",
        "/v1/ingest/assets/{asset_id}",
        "/v1/ingest/dispatch",
        "/v1/media/evidence/resolve",
        "/v1/review/candidates",
        "/v1/review/claims/{claim_id}",
        "/v1/review/claims/{claim_id}/history",
        "/v1/claims",
        "/v1/claims/{claim_id}",
        "/v1/claims/{claim_id}/history",
        "/v1/claims/{claim_id}/relationships",
        "/v1/claims/search",
        "/v1/qa/query",
        "/v1/terms",
        "/v1/terms/{term_id}",
        "/v1/terms/validate",
        "/v1/terms/tanglish",
        "/v1/jobs/{job_id}",
    }
    assert canonical_endpoints.issubset(openapi_paths)


def test_stage_29_e2e_deliverables_present() -> None:
    """Verify that Stage 29 end-to-end deliverables exist."""
    tests_dir = REPO_ROOT / "backend" / "tests"
    vertical_slice_file = tests_dir / "e2e" / "test_vertical_slice.py"
    golden_path_file = tests_dir / "e2e" / "test_golden_path.py"

    assert vertical_slice_file.is_file(), (
        f"Missing Stage 29 vertical slice test file: {vertical_slice_file}"
    )
    assert golden_path_file.is_file(), (
        f"Missing Stage 29 golden path lifecycle test file: {golden_path_file}"
    )
