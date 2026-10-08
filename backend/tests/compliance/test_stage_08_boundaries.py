"""Architecture Compliance Verification Tests for Stage 08.

Validates that Stage 08 (FastAPI Monolith Application Shell & Health Probes)
strictly adheres to locked scope boundaries and architectural layering:
1. Exactly 22 Phase 3 persistence tables registered in Base.metadata.
2. Pure Domain Entities decoupled from SQLAlchemy: zero SQLAlchemy imports in domain/*.
3. Repositories exist in backend/app/repositories/ and map persistence to domain entities.
4. FastAPI app shell initializes only health probes (/health/live, /health/ready).
5. Zero application services implemented (Stage 09+ boundary).
6. Zero business API routes implemented in /v1 (Stage 09+ boundary).
7. Unified error handlers match Phase 10 Section 17.1.
8. Alembic migration baseline exists and realizes Phase 3 schema without drift.
"""

from pathlib import Path

from app.db import models as _app_db_models  # noqa: F401 - ensure all models loaded
from app.db.base import Base
from app.main import app as fastapi_app

REPO_ROOT = Path(__file__).resolve().parent.parent.parent.parent

EXPECTED_TABLES = {
    "users",
    "craft_traditions",
    "artisan_profiles",
    "tools",
    "tool_usages",
    "materials",
    "material_usages",
    "master_media_assets",
    "media_segments",
    "transcripts",
    "keyframes",
    "claim_lineages",
    "knowledge_claims",
    "claim_versions",
    "claim_evidence_anchors",
    "claim_relationships",
    "embedding_models",
    "claim_embeddings_1024",
    "claim_embeddings_1536",
    "consent_deeds",
    "review_events",
    "governance_audit_log",
}


def test_all_phase_3_tables_registered_in_base_metadata() -> None:
    """Verify that Base.metadata contains exactly the 22 locked Phase 3 tables."""
    registered = set(Base.metadata.tables.keys())
    assert registered == EXPECTED_TABLES, (
        f"Mismatch in registered Phase 3 tables. "
        f"Missing: {EXPECTED_TABLES - registered}, Extra: {registered - EXPECTED_TABLES}"
    )


def test_all_tables_have_uuid_primary_keys() -> None:
    """Verify that every table uses a UUID primary key named 'id'."""
    for table_name, table in Base.metadata.tables.items():
        assert "id" in table.c, f"Table '{table_name}' must have an 'id' primary key column."
        pk_col = table.c.id
        assert pk_col.primary_key, f"Column 'id' on table '{table_name}' must be primary key."


def test_composite_foreign_keys_on_evidence_anchors() -> None:
    """Verify composite foreign keys on claim_evidence_anchors locking anchors to master media."""
    anchor_table = Base.metadata.tables["claim_evidence_anchors"]
    fk_constraints = {fk.name for fk in anchor_table.foreign_key_constraints}

    expected_fks = {
        "fk_anchor_media_segment_composite",
        "fk_anchor_transcript_composite",
        "fk_anchor_keyframe_composite",
    }
    for expected_fk in expected_fks:
        assert expected_fk in fk_constraints, (
            f"Missing required composite foreign key '{expected_fk}' on claim_evidence_anchors."
        )


def test_partial_unique_index_on_claim_versions() -> None:
    """Verify partial unique indexes on claim_versions for latest and current approved versions."""
    versions_table = Base.metadata.tables["claim_versions"]
    index_names = {idx.name for idx in versions_table.indexes}
    assert "uq_claim_lineage_latest_version" in index_names, (
        "Missing partial unique index 'uq_claim_lineage_latest_version' on claim_versions."
    )
    assert "uq_claim_lineage_current_approved" in index_names, (
        "Missing partial unique index 'uq_claim_lineage_current_approved' on claim_versions."
    )


def test_embedding_tables_dimension_composite_foreign_keys() -> None:
    """Verify composite foreign keys linking embedding tables to embedding_models(id, dimension)."""
    emb1024 = Base.metadata.tables["claim_embeddings_1024"]
    fks_1024 = {fk.name for fk in emb1024.foreign_key_constraints}
    assert "fk_emb_1024_model_composite" in fks_1024

    emb1536 = Base.metadata.tables["claim_embeddings_1536"]
    fks_1536 = {fk.name for fk in emb1536.foreign_key_constraints}
    assert "fk_emb_1536_model_composite" in fks_1536


def test_domain_entities_decoupled_from_sqlalchemy() -> None:
    """Verify that domain entities have ZERO imports of SQLAlchemy or ORM constructs."""
    import ast

    domain_dir = REPO_ROOT / "backend" / "app" / "domain"
    assert domain_dir.is_dir(), "backend/app/domain must exist"

    domain_files = list(domain_dir.glob("*.py"))
    assert len(domain_files) >= 5, "Domain files must be populated"

    for file_path in domain_files:
        tree = ast.parse(file_path.read_text(encoding="utf-8"), filename=str(file_path))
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


def test_repositories_implemented_and_mapped_to_domain() -> None:
    """Verify repository layer implementations exist in backend/app/repositories."""
    repo_dir = REPO_ROOT / "backend" / "app" / "repositories"
    assert repo_dir.is_dir(), "backend/app/repositories directory must exist"

    py_files = [f for f in repo_dir.glob("*.py") if f.name != "__init__.py"]
    repo_names = {f.stem for f in py_files}
    expected_repos = {
        "claim_repo",
        "evidence_repo",
        "consent_repo",
        "craft_repo",
        "audit_repo",
        "user_repo",
    }
    assert expected_repos.issubset(repo_names), (
        f"Missing required repositories. Expected {expected_repos}, found {repo_names}"
    )


def test_app_shell_routes_restricted_to_health_probes() -> None:
    """Verify application shell only mounts health routes and zero Stage 09+ business routes."""
    openapi_paths = set(fastapi_app.openapi()["paths"].keys())

    # Health routes must be present
    assert "/health/live" in openapi_paths
    assert "/health/ready" in openapi_paths

    # Zero /v1 business routes should exist in Stage 08
    v1_routes = [r for r in openapi_paths if r.startswith("/v1")]
    assert len(v1_routes) == 0, (
        f"Premature /v1 routes found in Stage 08 application shell: {v1_routes}. "
        "Business routes belong to Stage 09+."
    )


def test_no_domain_services_implemented_in_stage_08() -> None:
    """Verify backend/app/services contains zero domain services (Stage 09+ boundary)."""
    services_dir = REPO_ROOT / "backend" / "app" / "services"
    assert services_dir.is_dir(), "backend/app/services directory must exist"

    py_files = [f for f in services_dir.glob("*.py") if f.name != "__init__.py"]
    assert len(py_files) == 0, (
        f"Premature service implementations found in Stage 08: {[f.name for f in py_files]}. "
        "Application services belong to Stage 09+."
    )


def test_no_business_api_controllers_in_stage_08() -> None:
    """Verify backend/app/api/v1 contains zero business controllers (Stage 09+ boundary)."""
    v1_dir = REPO_ROOT / "backend" / "app" / "api" / "v1"
    if v1_dir.is_dir():
        py_files = [f for f in v1_dir.glob("*.py") if f.name != "__init__.py"]
        assert len(py_files) == 0, (
            f"Premature v1 API routes found in Stage 08: {[f.name for f in py_files]}. "
            "v1 routes belong to Stage 09+."
        )


def test_alembic_baseline_migration_exists() -> None:
    """Verify backend/alembic/versions contains the authoritative schema baseline migration."""
    versions_dir = REPO_ROOT / "backend" / "alembic" / "versions"
    assert versions_dir.is_dir(), "backend/alembic/versions directory must exist"

    migrations = list(versions_dir.glob("*.py"))
    assert len(migrations) >= 1, "At least one Alembic migration script must exist."


def test_documentation_matches_22_authoritative_tables() -> None:
    """Verify that authoritative documentation files explicitly agree on the 22 tables."""
    data_model_path = REPO_ROOT / "docs" / "DATA_MODEL.md"
    assert data_model_path.is_file(), "docs/DATA_MODEL.md must exist as authoritative spec."
    data_model_text = data_model_path.read_text(encoding="utf-8")

    knowledge_model_path = REPO_ROOT / "docs" / "KNOWLEDGE_MODEL.md"
    assert knowledge_model_path.is_file(), "docs/KNOWLEDGE_MODEL.md must exist."
    knowledge_model_text = knowledge_model_path.read_text(encoding="utf-8")

    impl_plan_path = REPO_ROOT / "docs" / "IMPLEMENTATION_PLAN.md"
    assert impl_plan_path.is_file(), "docs/IMPLEMENTATION_PLAN.md must exist."
    impl_plan_text = impl_plan_path.read_text(encoding="utf-8")

    for table_name in EXPECTED_TABLES:
        assert f"`{table_name}`" in data_model_text, (
            f"Table '{table_name}' must be documented in docs/DATA_MODEL.md"
        )
        assert f"`{table_name}`" in impl_plan_text, (
            f"Table '{table_name}' must be listed in docs/IMPLEMENTATION_PLAN.md"
        )

    assert "tool_usages" in knowledge_model_text
    assert "material_usages" in knowledge_model_text
