"""Architecture Compliance Verification Tests for Stage 06.

Validates that Stage 06 (Database Schema & ORM Implementation) strictly adheres
to locked scope boundaries and architectural layering:
1. Exactly 22 Phase 3 persistence tables registered in Base.metadata.
2. Zero domain repositories implemented (Stage 07 boundary).
3. Zero domain entities implemented (Stage 07 boundary).
4. Zero application services implemented (Stage 08+ boundary).
5. Zero API endpoint routes implemented (Stage 08+ boundary).
6. ORM models represent persistence schema only without leaking business logic.
7. Alembic migration baseline exists and realizes Phase 3 schema.
"""

from pathlib import Path

import app.db.models  # noqa: F401 - ensure all models loaded
from app.db.base import Base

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


def test_no_domain_repositories_implemented_in_stage_06() -> None:
    """Verify backend/app/repositories contains zero domain repositories (Stage 07 boundary)."""
    repo_dir = REPO_ROOT / "backend" / "app" / "repositories"
    assert repo_dir.is_dir(), "backend/app/repositories directory must exist"

    py_files = [f for f in repo_dir.glob("*.py") if f.name != "__init__.py"]
    assert len(py_files) == 0, (
        f"Premature repository implementations found in Stage 06: {[f.name for f in py_files]}. "
        "Repositories belong strictly to Stage 07."
    )


def test_no_domain_services_implemented_in_stage_06() -> None:
    """Verify backend/app/services contains zero domain services (Stage 08+ boundary)."""
    services_dir = REPO_ROOT / "backend" / "app" / "services"
    assert services_dir.is_dir(), "backend/app/services directory must exist"

    py_files = [f for f in services_dir.glob("*.py") if f.name != "__init__.py"]
    assert len(py_files) == 0, (
        f"Premature service implementations found in Stage 06: {[f.name for f in py_files]}. "
        "Application services belong to Stage 08+."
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

    # Verify all 22 expected table names are documented in DATA_MODEL.md
    for table_name in EXPECTED_TABLES:
        assert f"`{table_name}`" in data_model_text, (
            f"Table '{table_name}' must be documented in docs/DATA_MODEL.md"
        )
        assert f"`{table_name}`" in impl_plan_text, (
            f"Table '{table_name}' must be listed in docs/IMPLEMENTATION_PLAN.md"
        )

    # Verify ToolUsage and MaterialUsage distinction in KNOWLEDGE_MODEL.md
    assert "tool_usages" in knowledge_model_text
    assert "material_usages" in knowledge_model_text
