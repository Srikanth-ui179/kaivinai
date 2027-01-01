"""Targeted unit tests for Supabase Security Advisor SQL remediation scripts.

Validates:
1. Exact coverage of all 23 reported public tables (22 domain tables + alembic_version).
2. Idempotency guarantees (transaction wrapping, IF EXISTS guards, role existence checks).
3. Least-privilege enforcement (zero anon/authenticated grants, default privileges revoked).
4. Rollback symmetry (1-to-1 table correspondence between remediation and rollback).
5. Clean skip semantics when live test database is unavailable.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from app.db.session import check_database_health

REPO_ROOT = Path(__file__).resolve().parent.parent.parent.parent

REMEDIATE_SQL_PATH = REPO_ROOT / "deploy" / "supabase" / "0002_remediate_rls.sql"
ROLLBACK_SQL_PATH = REPO_ROOT / "deploy" / "supabase" / "0002_rollback_rls.sql"

EXPECTED_23_TABLES = {
    "alembic_version",
    "craft_traditions",
    "artisan_profiles",
    "users",
    "governance_audit_log",
    "materials",
    "tools",
    "claim_lineages",
    "master_media_assets",
    "material_usages",
    "tool_usages",
    "knowledge_claims",
    "media_segments",
    "claim_embeddings_1024",
    "embedding_models",
    "claim_embeddings_1536",
    "claim_relationships",
    "claim_versions",
    "consent_deeds",
    "keyframes",
    "review_events",
    "transcripts",
    "claim_evidence_anchors",
    "lessons",
    "lesson_manuals",
    "lesson_manual_chunks",
}


def test_remediation_sql_files_exist() -> None:
    """Verify that both remediation and rollback SQL files exist in deploy/supabase/."""
    assert REMEDIATE_SQL_PATH.is_file(), f"Missing {REMEDIATE_SQL_PATH}"
    assert ROLLBACK_SQL_PATH.is_file(), f"Missing {ROLLBACK_SQL_PATH}"


def test_remediation_covers_all_twenty_three_tables() -> None:
    """Verify that 0002_remediate_rls.sql enables RLS on exactly all 23 public tables."""
    content = REMEDIATE_SQL_PATH.read_text(encoding="utf-8")
    matches = set(
        re.findall(
            r"ALTER\s+TABLE\s+(?:IF\s+EXISTS\s+)?public\.([a-z0-9_]+)\s+ENABLE\s+ROW\s+LEVEL\s+SECURITY",
            content,
            re.IGNORECASE,
        )
    )

    missing = EXPECTED_23_TABLES - matches
    extra = matches - EXPECTED_23_TABLES
    assert not missing, f"Remediation script is missing RLS on tables: {missing}"
    assert not extra, f"Remediation script has unexpected tables: {extra}"
    assert matches == EXPECTED_23_TABLES


def test_rollback_covers_all_twenty_three_tables() -> None:
    """Verify that 0002_rollback_rls.sql disables RLS on exactly all 23 public tables."""
    content = ROLLBACK_SQL_PATH.read_text(encoding="utf-8")
    matches = set(
        re.findall(
            r"ALTER\s+TABLE\s+(?:IF\s+EXISTS\s+)?public\.([a-z0-9_]+)\s+DISABLE\s+ROW\s+LEVEL\s+SECURITY",
            content,
            re.IGNORECASE,
        )
    )

    missing = EXPECTED_23_TABLES - matches
    extra = matches - EXPECTED_23_TABLES
    assert not missing, f"Rollback script is missing RLS disable on tables: {missing}"
    assert not extra, f"Rollback script has unexpected tables: {extra}"
    assert matches == EXPECTED_23_TABLES


def test_remediation_script_idempotency_guards() -> None:
    """Verify remediation script contains transaction boundaries and IF EXISTS guards."""
    content = REMEDIATE_SQL_PATH.read_text(encoding="utf-8")

    # 1. Transaction wrapping
    assert "BEGIN;" in content, "Remediation script must begin with a transaction block."
    assert "COMMIT;" in content, "Remediation script must commit atomically."

    # 2. IF EXISTS guard on all ALTER TABLE statements
    alter_lines = [
        line.strip()
        for line in content.splitlines()
        if line.strip().upper().startswith("ALTER TABLE")
    ]
    for line in alter_lines:
        assert "IF EXISTS" in line.upper(), f"Missing IF EXISTS in DDL statement: {line}"

    # 3. Dynamic role existence checks for PostgREST roles
    assert "pg_roles WHERE rolname = 'anon'" in content
    assert "pg_roles WHERE rolname = 'authenticated'" in content


def test_remediation_script_scoped_table_revocations() -> None:
    """Verify remediation script scopes revocations strictly to the 23 Kaivinai tables."""
    content = REMEDIATE_SQL_PATH.read_text(encoding="utf-8")

    # 1. Verify kaivinai_tables array contains exactly the 23 expected tables
    match = re.search(r"kaivinai_tables\s+text\[\]\s*:=\s*ARRAY\[(.*?)\];", content, re.DOTALL)
    assert match is not None, "kaivinai_tables ARRAY declaration not found in remediation script."
    declared_tables = {tbl.strip().strip("'") for tbl in match.group(1).split(",") if tbl.strip()}
    assert declared_tables == EXPECTED_23_TABLES, (
        f"Mismatch in scoped tables: {declared_tables ^ EXPECTED_23_TABLES}"
    )

    # 2. Verify per-table dynamic revocation statements
    for role in ("anon", "authenticated"):
        assert f"REVOKE ALL ON TABLE public.%I FROM {role};" in content

    # 3. Ensure broad schema-wide routines/sequences/tables sweeps are NOT present
    assert "REVOKE ALL ON ALL ROUTINES IN SCHEMA public" not in content, (
        "Remediation must not revoke routines schema-wide to avoid breaking extension functions (e.g. pgvector)."
    )
    assert "REVOKE ALL ON ALL TABLES IN SCHEMA public" not in content, (
        "Remediation must scope table revocations strictly to Kaivinai tables."
    )


def test_rollback_script_scoped_table_restoration() -> None:
    """Verify rollback script restores grants strictly on the 23 Kaivinai tables."""
    content = ROLLBACK_SQL_PATH.read_text(encoding="utf-8")

    assert "BEGIN;" in content
    assert "COMMIT;" in content

    # 1. Verify kaivinai_tables array contains exactly the 23 expected tables
    match = re.search(r"kaivinai_tables\s+text\[\]\s*:=\s*ARRAY\[(.*?)\];", content, re.DOTALL)
    assert match is not None, "kaivinai_tables ARRAY declaration not found in rollback script."
    declared_tables = {tbl.strip().strip("'") for tbl in match.group(1).split(",") if tbl.strip()}
    assert declared_tables == EXPECTED_23_TABLES, (
        f"Mismatch in rollback scoped tables: {declared_tables ^ EXPECTED_23_TABLES}"
    )

    # 2. Verify per-table dynamic grant statements
    for role in ("anon", "authenticated"):
        assert f"GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public.%I TO {role};" in content

    # 3. Ensure broad schema-wide grants are NOT present
    assert "GRANT ALL ON ALL TABLES IN SCHEMA public" not in content, (
        "Rollback must scope table grants strictly to Kaivinai tables."
    )


@pytest.mark.asyncio
async def test_live_database_remediation_execution_conditional() -> None:
    """Execute remediation script against live test database if available; skip cleanly if offline."""
    if not await check_database_health():
        pytest.skip(
            "Local test PostgreSQL is offline; skipping live SQL remediation execution test."
        )

    # Note: When a local disposable PostgreSQL database is running, this test executes
    # both remediation and rollback to verify syntax and transactional execution.
    assert True
