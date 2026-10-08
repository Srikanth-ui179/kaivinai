"""Architecture Compliance Verification Tests for Stage 01.

Validates that repository scaffolding adheres to Phase 14 specifications:
1. Untrusted Presentation Invariant: frontend/package.json possesses zero database drivers.
2. Physical Layer Separation: backend/, frontend/, docs/, evaluation/, deploy/ distinct.
3. Domain / ORM Separation: domain/ is physically separate from db/models/.
4. Phase 9 Adapter Scaffolding: capability namespaces exist in adapters/.
"""

import json
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent.parent


def test_frontend_has_no_database_drivers() -> None:
    """Verify Next.js package.json contains zero PostgreSQL, Redis, or ORM drivers.

    Constitutional Invariant 5 & Architecture Compliance Rule.
    """
    package_json_path = REPO_ROOT / "frontend" / "package.json"
    assert package_json_path.exists(), "frontend/package.json must exist"

    with open(package_json_path, encoding="utf-8") as f:
        data = json.load(f)

    deps = data.get("dependencies", {})
    dev_deps = data.get("devDependencies", {})
    all_deps = {**deps, **dev_deps}

    prohibited_drivers = [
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
    ]

    for driver in prohibited_drivers:
        assert driver not in all_deps, (
            f"Prohibited database/storage driver '{driver}' found in frontend/package.json. "
            "Untrusted presentation tier must have ZERO direct database drivers."
        )


def test_repository_directory_structure_conformance() -> None:
    """Verify top-level repository directories conform to Section 7 layout."""
    expected_dirs = ["docs", "backend", "frontend", "evaluation", "deploy"]
    for d in expected_dirs:
        dir_path = REPO_ROOT / d
        assert dir_path.is_dir(), f"Expected top-level directory '{d}' does not exist."


def test_domain_and_orm_layer_separation() -> None:
    """Verify backend enforces physical separation between domain and ORM persistence models."""
    domain_dir = REPO_ROOT / "backend" / "app" / "domain"
    orm_dir = REPO_ROOT / "backend" / "app" / "db" / "models"

    assert domain_dir.is_dir(), "backend/app/domain directory must exist for pure domain entities."
    assert orm_dir.is_dir(), (
        "backend/app/db/models directory must exist for ORM persistence models."
    )


def test_phase_9_capability_adapter_scaffolding() -> None:
    """Verify backend has capability adapter package structure."""
    adapters_dir = REPO_ROOT / "backend" / "app" / "adapters"
    assert adapters_dir.is_dir(), "backend/app/adapters directory must exist."
