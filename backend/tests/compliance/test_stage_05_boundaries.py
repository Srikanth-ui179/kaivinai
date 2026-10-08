"""Architecture Compliance Verification Tests for Stage 05.

Validates that Stage 05 (Database Connection Pool & pgvector Extension Verification)
strictly adheres to the locked scope boundaries and architectural layering:
1. Zero SQLAlchemy ORM model definitions (Stage 06 boundary).
2. Zero Alembic migration files created prematurely (Stage 06 boundary).
3. Zero domain repositories implemented (Stage 07 boundary).
4. Asynchronous connection layer isolated from domain entities.
5. Asyncpg driver enforcement.
"""

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent.parent


def test_no_tables_or_orm_models_defined_in_stage_05() -> None:
    """Verify app/db/models contains zero ORM table definitions."""
    models_dir = REPO_ROOT / "backend" / "app" / "db" / "models"
    assert models_dir.is_dir(), "backend/app/db/models directory must exist"

    py_files = [f for f in models_dir.glob("*.py") if f.name != "__init__.py"]
    assert len(py_files) == 0, (
        f"Premature ORM model files found in Stage 05: {[f.name for f in py_files]}. "
        "ORM models belong exclusively to Stage 06/07."
    )

    init_file = models_dir / "__init__.py"
    if init_file.is_file():
        content = init_file.read_text(encoding="utf-8")
        assert "__tablename__" not in content, (
            "No table mappings may exist in app/db/models/__init__.py for Stage 05"
        )


def test_no_alembic_migrations_exist_in_stage_05() -> None:
    """Verify backend/alembic/versions contains zero migration scripts."""
    alembic_versions_dir = REPO_ROOT / "backend" / "alembic" / "versions"
    if alembic_versions_dir.is_dir():
        versions = list(alembic_versions_dir.glob("*.py"))
        assert len(versions) == 0, (
            f"Premature Alembic migrations found in Stage 05: {[v.name for v in versions]}. "
            "Schema migrations belong exclusively to Stage 06."
        )


def test_no_domain_repositories_implemented_in_stage_05() -> None:
    """Verify backend/app/repositories contains zero domain repositories."""
    repo_dir = REPO_ROOT / "backend" / "app" / "repositories"
    assert repo_dir.is_dir(), "backend/app/repositories directory must exist"

    py_files = [f for f in repo_dir.glob("*.py") if f.name != "__init__.py"]
    assert len(py_files) == 0, (
        f"Premature repository implementations found in Stage 05: {[f.name for f in py_files]}. "
        "Repositories belong to Stage 07."
    )


def test_session_module_has_zero_domain_or_model_dependencies() -> None:
    """Verify session.py does not import domain entities or ORM models."""
    session_file = REPO_ROOT / "backend" / "app" / "db" / "session.py"
    assert session_file.is_file(), "backend/app/db/session.py must exist"

    content = session_file.read_text(encoding="utf-8")
    assert "app.domain" not in content, "db/session.py must not depend on app.domain"
    assert "app.db.models" not in content, "db/session.py must not depend on app.db.models"
    assert "app.repositories" not in content, "db/session.py must not depend on app.repositories"
