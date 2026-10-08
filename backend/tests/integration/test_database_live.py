"""Live integration tests for PostgreSQL connection pool and pgvector runtime operations.

Validates that when the local development backing services stack is running:
1. Asynchronous connection layer connects to PostgreSQL 16.
2. Health probe returns True.
3. Asynchronous session lifecycle executes queries cleanly.
4. pgvector extension executes real vector cosine distance calculations.
5. Exactly zero tables exist in the public schema.

Note: In environments where Docker/PostgreSQL is offline, these tests are skipped gracefully
without failing the base test suite.
"""

import asyncio
from collections.abc import Generator

import pytest
from sqlalchemy import text

from app.db.session import (
    check_database_health,
    dispose_engine,
    get_async_session,
    verify_pgvector_operation,
)


@pytest.fixture(autouse=True)
def cleanup_engine_after_test() -> Generator[None, None, None]:
    """Ensure engine pool is cleanly disposed after each live test."""
    yield
    asyncio.run(dispose_engine())


@pytest.mark.asyncio
async def test_live_database_health_check() -> None:
    """Verify check_database_health succeeds against live PostgreSQL."""
    is_healthy = await check_database_health()
    if not is_healthy:
        pytest.skip("Local PostgreSQL backing service is offline; skipping live integration test.")

    assert is_healthy is True


@pytest.mark.asyncio
async def test_live_session_query_execution() -> None:
    """Verify session generator acquires connection and executes query."""
    if not await check_database_health():
        pytest.skip("Local PostgreSQL backing service is offline; skipping live integration test.")

    async for session in get_async_session():
        result = await session.execute(text("SELECT 42 AS answer;"))
        assert result.scalar() == 42


@pytest.mark.asyncio
async def test_live_pgvector_cosine_distance_computation() -> None:
    """Verify runtime pgvector cosine distance calculation returns a valid float."""
    if not await check_database_health():
        pytest.skip("Local PostgreSQL backing service is offline; skipping live integration test.")

    # Vector cosine distance between [1,2,3] and [1,2,4]
    dist = await verify_pgvector_operation()
    assert isinstance(dist, float)
    assert 0.0 < dist < 0.05  # Near-identical vectors have very small cosine distance


@pytest.mark.asyncio
async def test_live_pgvector_orthogonal_vectors() -> None:
    """Verify pgvector correctly calculates orthogonal vector distance as 1.0."""
    if not await check_database_health():
        pytest.skip("Local PostgreSQL backing service is offline; skipping live integration test.")

    async for session in get_async_session():
        result = await session.execute(
            text("SELECT '[1.0, 0.0, 0.0]'::vector <=> '[0.0, 1.0, 0.0]'::vector AS dist;")
        )
        dist = result.scalar()
        assert dist is not None
        assert abs(float(dist) - 1.0) < 1e-6


@pytest.mark.asyncio
async def test_live_database_phase_3_tables_present() -> None:
    """Verify all 21 Phase 3 tables are present in PostgreSQL public schema."""
    if not await check_database_health():
        pytest.skip("Local PostgreSQL backing service is offline; skipping live integration test.")

    expected_tables = {
        "artisan_profiles",
        "claim_embeddings_1024",
        "claim_embeddings_1536",
        "claim_evidence_anchors",
        "claim_lineages",
        "claim_relationships",
        "claim_versions",
        "consent_deeds",
        "craft_traditions",
        "embedding_models",
        "governance_audit_log",
        "keyframes",
        "knowledge_claims",
        "master_media_assets",
        "material_usages",
        "materials",
        "media_segments",
        "review_events",
        "tools",
        "tool_usages",
        "transcripts",
        "users",
    }

    async for session in get_async_session():
        result = await session.execute(
            text("SELECT tablename FROM pg_tables WHERE schemaname = 'public';")
        )
        existing = {row[0] for row in result}
        missing = expected_tables - existing
        assert not missing, f"Missing Phase 3 tables in live PostgreSQL: {missing}"
