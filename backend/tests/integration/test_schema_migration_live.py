"""Live PostgreSQL integration tests for Phase 3 schema, constraints, and relational invariants."""

import asyncio
import uuid
from collections.abc import Generator

import pytest
from sqlalchemy.exc import DBAPIError, IntegrityError

from app.db.models import (
    ArtisanProfile,
    ClaimEvidenceAnchor,
    ClaimLineage,
    ClaimRelationship,
    ClaimVersion,
    ConsentDeed,
    CraftTradition,
    EmbeddingModel,
    KnowledgeClaim,
    MasterMediaAsset,
    Material,
    MaterialUsage,
    MediaSegment,
    Tool,
    ToolUsage,
    User,
)
from app.db.session import check_database_health, dispose_engine, get_async_session


@pytest.fixture(autouse=True)
def cleanup_engine_after_test() -> Generator[None, None, None]:
    """Ensure engine pool is cleanly disposed after each live test."""
    yield
    asyncio.run(dispose_engine())


@pytest.mark.asyncio
async def test_composite_foreign_key_anchor_locks_to_same_master_media() -> None:
    """Verify that claim_evidence_anchors composite FK rejects segment from different media."""
    if not await check_database_health():
        pytest.skip("Local PostgreSQL is offline; skipping live relational test.")

    async for session in get_async_session():
        # 1. Create User, Tradition, Artisan
        user = User(
            email=f"artisan_{uuid.uuid4().hex[:8]}@example.com",
            username=f"artisan_{uuid.uuid4().hex[:8]}",
            hashed_password="hashed_pw_test",
            role="ARTISAN",
        )
        session.add(user)
        await session.flush()

        tradition = CraftTradition(
            name=f"Tradition_{uuid.uuid4().hex[:8]}",
            code=f"TRAD_{uuid.uuid4().hex[:8]}",
            origin_region="Cauvery Delta",
        )
        session.add(tradition)
        await session.flush()

        artisan = ArtisanProfile(
            user_id=user.id,
            tradition_id=tradition.id,
            full_name="Master S. Natarajan",
        )
        session.add(artisan)
        await session.flush()

        # 2. Create two distinct master media assets
        media1 = MasterMediaAsset(
            artisan_id=artisan.id,
            tradition_id=tradition.id,
            sha256_checksum=f"sha256_{uuid.uuid4().hex}",
            s3_key=f"vault/media1_{uuid.uuid4().hex}.mp4",
            filename="master_demo_1.mp4",
            mime_type="video/mp4",
            file_size_bytes=1048576,
            media_type="VIDEO",
            duration_ms=60000,
        )
        media2 = MasterMediaAsset(
            artisan_id=artisan.id,
            tradition_id=tradition.id,
            sha256_checksum=f"sha256_{uuid.uuid4().hex}",
            s3_key=f"vault/media2_{uuid.uuid4().hex}.mp4",
            filename="master_demo_2.mp4",
            mime_type="video/mp4",
            file_size_bytes=2097152,
            media_type="VIDEO",
            duration_ms=120000,
        )
        session.add_all([media1, media2])
        await session.flush()

        # 3. Create a segment belonging exclusively to media1
        segment1 = MediaSegment(
            master_media_id=media1.id,
            start_ms=1000,
            end_ms=5000,
            segment_label="Kasim application step",
        )
        session.add(segment1)
        await session.flush()

        # 4. Create Lineage and KnowledgeClaim
        lineage = ClaimLineage(
            tradition_id=tradition.id,
            created_by_artisan_id=artisan.id,
            topic_code="DYE_PREPARATION_KASIM",
        )
        session.add(lineage)
        await session.flush()

        claim = KnowledgeClaim(
            lineage_id=lineage.id,
            artisan_id=artisan.id,
            tradition_id=tradition.id,
            claim_type="TECHNIQUE",
            status="ARTISAN_APPROVED",
            assertion_original="துணியில் கடுக்காய் பூசப்படுகிறது",
            assertion_normalized_en="Myrobalan is applied to the fabric",
        )
        session.add(claim)
        await session.flush()

        # 5. Valid Anchor: media1 + segment1 (belongs to media1) -> SUCCEEDS
        valid_anchor = ClaimEvidenceAnchor(
            claim_id=claim.id,
            master_media_id=media1.id,
            media_segment_id=segment1.id,
            confidence_score=0.98,
        )
        session.add(valid_anchor)
        await session.flush()
        assert valid_anchor.id is not None

        # 6. Invalid Anchor: media2 + segment1 (segment belongs to media1!) -> MUST FAIL
        invalid_anchor = ClaimEvidenceAnchor(
            claim_id=claim.id,
            master_media_id=media2.id,  # Mismatched master media!
            media_segment_id=segment1.id,
            confidence_score=0.50,
        )
        session.add(invalid_anchor)
        with pytest.raises(IntegrityError) as exc_info:
            await session.flush()
        assert "fk_anchor_media_segment_composite" in str(exc_info.value)

        # Rollback test transaction cleanly
        await session.rollback()


@pytest.mark.asyncio
async def test_partial_unique_index_enforces_single_current_approved_version() -> None:
    """Verify that only one is_current_approved_version = TRUE is permitted per lineage."""
    if not await check_database_health():
        pytest.skip("Local PostgreSQL is offline; skipping live relational test.")

    async for session in get_async_session():
        tradition = CraftTradition(
            name=f"Tradition_{uuid.uuid4().hex[:8]}",
            code=f"TRAD_{uuid.uuid4().hex[:8]}",
        )
        session.add(tradition)
        await session.flush()

        user = User(
            email=f"artisan_{uuid.uuid4().hex[:8]}@example.com",
            username=f"artisan_{uuid.uuid4().hex[:8]}",
            hashed_password="pw",
            role="ARTISAN",
        )
        session.add(user)
        await session.flush()

        artisan = ArtisanProfile(
            user_id=user.id,
            tradition_id=tradition.id,
            full_name="Artisan Tester",
        )
        session.add(artisan)
        await session.flush()

        lineage = ClaimLineage(
            tradition_id=tradition.id,
            created_by_artisan_id=artisan.id,
            topic_code="LINEAGE_TEST",
        )
        session.add(lineage)
        await session.flush()

        claim = KnowledgeClaim(
            lineage_id=lineage.id,
            artisan_id=artisan.id,
            tradition_id=tradition.id,
            claim_type="TECHNIQUE",
            assertion_original="உண்மை",
            assertion_normalized_en="Truth",
        )
        session.add(claim)
        await session.flush()

        # Version 1 approved -> SUCCEEDS
        v1 = ClaimVersion(
            claim_id=claim.id,
            lineage_id=lineage.id,
            version_number=1,
            is_latest_version=False,
            is_current_approved_version=True,
            assertion_snapshot="Version 1 approved text",
        )
        session.add(v1)
        await session.flush()

        # Version 2 also approved on same lineage -> MUST FAIL partial unique index!
        v2 = ClaimVersion(
            claim_id=claim.id,
            lineage_id=lineage.id,
            version_number=2,
            is_latest_version=True,
            is_current_approved_version=True,
            assertion_snapshot="Version 2 conflicting approved text",
        )
        session.add(v2)
        with pytest.raises(IntegrityError) as exc_info:
            await session.flush()
        assert "uq_claim_lineage_current_approved" in str(exc_info.value)

        await session.rollback()


@pytest.mark.asyncio
async def test_partial_unique_index_enforces_single_latest_version() -> None:
    """Verify that only one is_latest_version = TRUE is permitted per lineage."""
    if not await check_database_health():
        pytest.skip("Local PostgreSQL is offline; skipping live relational test.")

    async for session in get_async_session():
        tradition = CraftTradition(
            name=f"Tradition_{uuid.uuid4().hex[:8]}",
            code=f"TRAD_{uuid.uuid4().hex[:8]}",
        )
        session.add(tradition)
        await session.flush()

        artisan = ArtisanProfile(
            tradition_id=tradition.id,
            full_name="Artisan Latest Version Tester",
        )
        session.add(artisan)
        await session.flush()

        lineage = ClaimLineage(
            tradition_id=tradition.id,
            created_by_artisan_id=artisan.id,
            topic_code="LATEST_VER_TEST",
        )
        session.add(lineage)
        await session.flush()

        claim = KnowledgeClaim(
            lineage_id=lineage.id,
            artisan_id=artisan.id,
            tradition_id=tradition.id,
            claim_type="TECHNIQUE",
            assertion_original="வரைவு",
            assertion_normalized_en="Draft",
        )
        session.add(claim)
        await session.flush()

        # Version 1 latest -> SUCCEEDS
        v1 = ClaimVersion(
            claim_id=claim.id,
            lineage_id=lineage.id,
            version_number=1,
            is_latest_version=True,
            is_current_approved_version=False,
            assertion_snapshot="Draft 1 text",
        )
        session.add(v1)
        await session.flush()

        # Version 2 also flagged latest on same lineage -> MUST FAIL partial unique index!
        v2 = ClaimVersion(
            claim_id=claim.id,
            lineage_id=lineage.id,
            version_number=2,
            is_latest_version=True,
            is_current_approved_version=False,
            assertion_snapshot="Draft 2 conflicting latest text",
        )
        session.add(v2)
        with pytest.raises(IntegrityError) as exc_info:
            await session.flush()
        assert "uq_claim_lineage_latest_version" in str(exc_info.value)

        await session.rollback()


@pytest.mark.asyncio
async def test_embedding_model_registry_and_dimension_constraints() -> None:
    """Verify that claim_embeddings_1024 requires model with matching 1024 dimension."""
    if not await check_database_health():
        pytest.skip("Local PostgreSQL is offline; skipping live relational test.")

    async for session in get_async_session():
        # Registered model with dimension 1024
        model_1024 = EmbeddingModel(
            model_name=f"test-embed-1024-{uuid.uuid4().hex[:6]}",
            provider="LOCAL_TEST",
            dimension=1024,
        )
        # Registered model with dimension 1536
        model_1536 = EmbeddingModel(
            model_name=f"test-embed-1536-{uuid.uuid4().hex[:6]}",
            provider="LOCAL_TEST",
            dimension=1536,
        )
        session.add_all([model_1024, model_1536])
        await session.flush()

        tradition = CraftTradition(
            name=f"Tradition_{uuid.uuid4().hex[:8]}",
            code=f"TRAD_{uuid.uuid4().hex[:8]}",
        )
        session.add(tradition)
        await session.flush()

        artisan = ArtisanProfile(
            tradition_id=tradition.id,
            full_name="Artisan Embedding Tester",
        )
        session.add(artisan)
        await session.flush()

        lineage = ClaimLineage(
            tradition_id=tradition.id,
            created_by_artisan_id=artisan.id,
            topic_code="EMBED_TOPIC",
        )
        session.add(lineage)
        await session.flush()

        claim = KnowledgeClaim(
            lineage_id=lineage.id,
            artisan_id=artisan.id,
            tradition_id=tradition.id,
            claim_type="TECHNIQUE",
            assertion_original="உரையாடல்",
            assertion_normalized_en="Dialogue",
        )
        session.add(claim)
        await session.flush()

        # Valid 1024 embedding referencing 1024 model
        from app.db.models import ClaimEmbedding1024

        valid_emb = ClaimEmbedding1024(
            claim_id=claim.id,
            model_id=model_1024.id,
            expected_dimensions=1024,
            embedding=[0.01] * 1024,
        )
        session.add(valid_emb)
        await session.flush()
        assert valid_emb.id is not None

        # Invalid: referencing model_1536 with expected_dimensions=1024
        # Model 1536 has dimension 1536, so composite FK (model_id, 1024) -> (model_1536.id, 1536) FAILS!
        invalid_emb = ClaimEmbedding1024(
            claim_id=claim.id,
            model_id=model_1536.id,
            expected_dimensions=1024,
            embedding=[0.02] * 1024,
        )
        session.add(invalid_emb)
        with pytest.raises(IntegrityError) as exc_info:
            await session.flush()
        assert "fk_emb_1024_model_composite" in str(exc_info.value)

        await session.rollback()


@pytest.mark.asyncio
async def test_claim_relationship_no_self_edge() -> None:
    """Verify that claim relationship self-edge constraint rejects direct self-reference."""
    if not await check_database_health():
        pytest.skip("Local PostgreSQL is offline; skipping live relational test.")

    async for session in get_async_session():
        tradition = CraftTradition(
            name=f"Tradition_{uuid.uuid4().hex[:8]}",
            code=f"TRAD_{uuid.uuid4().hex[:8]}",
        )
        session.add(tradition)
        await session.flush()

        artisan = ArtisanProfile(
            tradition_id=tradition.id,
            full_name="Artisan Rel Tester",
        )
        session.add(artisan)
        await session.flush()

        lineage = ClaimLineage(
            tradition_id=tradition.id,
            created_by_artisan_id=artisan.id,
            topic_code="REL_TOPIC",
        )
        session.add(lineage)
        await session.flush()

        claim = KnowledgeClaim(
            lineage_id=lineage.id,
            artisan_id=artisan.id,
            tradition_id=tradition.id,
            claim_type="TECHNIQUE",
            assertion_original="கூற்று",
            assertion_normalized_en="Claim",
        )
        session.add(claim)
        await session.flush()

        # Self-relationship edge -> MUST FAIL check constraint
        self_rel = ClaimRelationship(
            source_claim_id=claim.id,
            target_claim_id=claim.id,
            relationship_type="VARIES_FROM",
        )
        session.add(self_rel)
        with pytest.raises((IntegrityError, DBAPIError)) as exc_info:
            await session.flush()
        assert "chk_no_self_relationship" in str(exc_info.value)

        await session.rollback()


@pytest.mark.asyncio
async def test_consent_deed_persistence_and_governance_integrity() -> None:
    """Verify artisan consent deed persists access scope, usage rights, and AI processing."""
    if not await check_database_health():
        pytest.skip("Local PostgreSQL is offline; skipping live relational test.")

    async for session in get_async_session():
        tradition = CraftTradition(
            name=f"Tradition_{uuid.uuid4().hex[:8]}",
            code=f"TRAD_{uuid.uuid4().hex[:8]}",
        )
        session.add(tradition)
        await session.flush()

        artisan = ArtisanProfile(
            tradition_id=tradition.id,
            full_name="Master Craftsperson",
        )
        session.add(artisan)
        await session.flush()

        deed = ConsentDeed(
            artisan_id=artisan.id,
            access_scope="RESTRICTED_COMMUNITY",
            usage_rights="CUSTOM_TERMS",
            allows_ai_processing=False,
            allows_evaluation_use=False,
            terms_text="Strictly restricted to registered Cauvery delta apprentices.",
        )
        session.add(deed)
        await session.flush()

        assert deed.id is not None
        assert deed.access_scope == "RESTRICTED_COMMUNITY"
        assert deed.usage_rights == "CUSTOM_TERMS"
        assert deed.allows_ai_processing is False

        await session.rollback()


@pytest.mark.asyncio
async def test_tool_usage_and_material_usage_persistence() -> None:
    """Verify ToolUsage and MaterialUsage link reusable catalogs to craft context."""
    if not await check_database_health():
        pytest.skip("Local PostgreSQL is offline; skipping live relational test.")

    async for session in get_async_session():
        tradition = CraftTradition(
            name=f"Tradition_{uuid.uuid4().hex[:8]}",
            code=f"TRAD_{uuid.uuid4().hex[:8]}",
        )
        session.add(tradition)
        await session.flush()

        tool = Tool(
            tradition_id=tradition.id,
            name_original="கலம்",
            name_normalized_en="Kalam pen",
            description="Bamboo pen with wool reservoir",
        )
        material = Material(
            tradition_id=tradition.id,
            name_original="கடுக்காய்",
            name_normalized_en="Myrobalan",
            material_type="MORDANT",
        )
        session.add_all([tool, material])
        await session.flush()

        tool_usage = ToolUsage(
            tool_id=tool.id,
            material_id=material.id,
            context_description="Fine line drawing with fermented iron dye",
            technique_or_handling="45-degree angle squeeze onto cotton",
        )
        material_usage = MaterialUsage(
            material_id=material.id,
            tool_id=tool.id,
            context_description="Fabric mordanting bath before black line work",
            proportions_or_preparation="Boiled powdered nuts mixed with buffalo milk",
        )
        session.add_all([tool_usage, material_usage])
        await session.flush()

        assert tool_usage.id is not None
        assert material_usage.id is not None
        assert tool_usage.tool_id == tool.id
        assert material_usage.material_id == material.id

        await session.rollback()
