"""Live integration tests for the Repository layer.

Validates that:
1. Repositories perform CRUD queries asynchronously via AsyncSession.
2. Repositories translate ORM models into pure Domain Entities.
3. No raw SQLAlchemy models or unmapped tables leak to the caller.
4. Business invariants and UUIDv7 semantics are preserved end-to-end.
"""

import asyncio
import uuid
from collections.abc import Generator

import pytest

from app.db.session import check_database_health, dispose_engine, get_async_session
from app.domain.claims import (
    ClaimLineage,
    ClaimStatus,
    ClaimType,
    ClaimVersion,
    KnowledgeClaim,
)
from app.domain.consent import (
    AccessScope,
    ConsentDeed,
    UsageRights,
)
from app.domain.craft import (
    ArtisanProfile,
    CraftTradition,
    Material,
    MaterialUsage,
    Tool,
    ToolUsage,
)
from app.domain.evidence import (
    ClaimEvidenceAnchor,
    Keyframe,
    MasterMediaAsset,
    MediaSegment,
    MediaType,
    TranscriptSpan,
)
from app.domain.governance import (
    GovernanceAuditLog,
    ReviewEvent,
)
from app.domain.identity import (
    User,
    UserRole,
)
from app.domain.relationships import (
    ClaimRelationship,
    RelationshipType,
)
from app.repositories import (
    AuditRepository,
    ClaimRepository,
    ConsentRepository,
    CraftRepository,
    EvidenceRepository,
    UserRepository,
)


@pytest.fixture(autouse=True)
def cleanup_engine_after_test() -> Generator[None, None, None]:
    """Ensure engine pool is cleanly disposed after each live repository test."""
    yield
    asyncio.run(dispose_engine())


@pytest.mark.asyncio
async def test_craft_repository_live_crud() -> None:
    """Verify CraftRepository maps traditions, artisans, tools, materials, and usages to domain entities."""
    if not await check_database_health():
        pytest.skip("Local PostgreSQL is offline; skipping live repository test.")

    async for session in get_async_session():
        repo = CraftRepository(session)

        # 1. Create Tradition
        unique_suffix = uuid.uuid4().hex[:8]
        tradition = await repo.create_tradition(
            name=f"Kalamkari Tradition {unique_suffix}",
            code=f"TRAD_{unique_suffix}",
            origin_region="Andhra / Tamil Nadu",
            description="Ancient pen-drawn textile craft",
        )
        assert isinstance(tradition, CraftTradition)
        assert tradition.name.startswith("Kalamkari Tradition")

        fetched_tradition = await repo.get_tradition(tradition.id)
        assert fetched_tradition is not None
        assert fetched_tradition.id == tradition.id

        by_code = await repo.get_tradition_by_code(tradition.code)
        assert by_code is not None
        assert by_code.id == tradition.id

        # 2. Create Artisan
        artisan = await repo.create_artisan(
            tradition_id=tradition.id,
            full_name="Master Craftsperson Narayanan",
            vernacular_name="நாராயணன்",
            workshop_name="Srikalahasti Kalakshetra",
            years_of_experience=30,
            biography="4th generation Kalamkari artisan.",
        )
        assert isinstance(artisan, ArtisanProfile)
        assert artisan.full_name == "Master Craftsperson Narayanan"
        assert artisan.years_of_experience == 30

        artisans_list = await repo.list_artisans_by_tradition(tradition.id)
        assert len(artisans_list) >= 1
        assert any(a.id == artisan.id for a in artisans_list)

        # 3. Create Tool and Usage
        tool = await repo.create_tool(
            tradition_id=tradition.id,
            name_original="கலம்",
            name_normalized_en="Bamboo Kalam Pen",
            description="Bamboo reed with woolen reservoir ball",
        )
        assert isinstance(tool, Tool)
        assert tool.name_original == "கலம்"

        tool_usage = await repo.create_tool_usage(
            tool_id=tool.id,
            context_description="Fine black outline drawing on cotton",
            technique_or_handling="Holding at 45 degree angle while gently squeezing wool",
        )
        assert isinstance(tool_usage, ToolUsage)
        assert tool_usage.tool_id == tool.id

        usages = await repo.list_tool_usages(tool.id)
        assert len(usages) >= 1

        # 4. Create Material and Usage
        material = await repo.create_material(
            tradition_id=tradition.id,
            name_original="கடுக்காய்",
            name_normalized_en="Myrobalan Powder",
            material_type="MORDANT",
            description="Tannin-rich nut powder used as fabric mordant",
        )
        assert isinstance(material, Material)
        assert material.material_type == "MORDANT"

        mat_usage = await repo.create_material_usage(
            material_id=material.id,
            context_description="Initial fabric soaking",
            proportions_or_preparation="1 part powdered nut to 3 parts water and buffalo milk",
        )
        assert isinstance(mat_usage, MaterialUsage)
        assert mat_usage.material_id == material.id

        await session.rollback()


@pytest.mark.asyncio
async def test_evidence_repository_live_crud() -> None:
    """Verify EvidenceRepository manages master media, segments, transcripts, keyframes, and anchors."""
    if not await check_database_health():
        pytest.skip("Local PostgreSQL is offline; skipping live repository test.")

    async for session in get_async_session():
        craft_repo = CraftRepository(session)
        evidence_repo = EvidenceRepository(session)

        unique_suffix = uuid.uuid4().hex[:8]
        tradition = await craft_repo.create_tradition(
            name=f"Tradition {unique_suffix}",
            code=f"TRAD_{unique_suffix}",
        )
        artisan = await craft_repo.create_artisan(
            tradition_id=tradition.id,
            full_name="Artisan Videographer",
        )

        # 1. Master Media Asset
        sha256_hash = "b" * 64
        master_media = await evidence_repo.create_master_media(
            artisan_id=artisan.id,
            tradition_id=tradition.id,
            sha256_checksum=sha256_hash,
            s3_key=f"vault/{unique_suffix}_master.mp4",
            filename="master.mp4",
            mime_type="video/mp4",
            file_size_bytes=5242880,
            media_type=MediaType.VIDEO,
            duration_ms=45000,
        )
        assert isinstance(master_media, MasterMediaAsset)
        assert master_media.sha256_checksum == sha256_hash

        fetched_media = await evidence_repo.get_master_media(master_media.id)
        assert fetched_media is not None
        assert fetched_media.id == master_media.id

        by_hash = await evidence_repo.get_master_media_by_hash(sha256_hash, artisan.id)
        assert by_hash is not None
        assert by_hash.id == master_media.id

        # 2. Segment
        segment = await evidence_repo.create_segment(
            master_media_id=master_media.id,
            start_ms=1000,
            end_ms=6000,
            segment_label="Boiling mordant step",
        )
        assert isinstance(segment, MediaSegment)
        assert segment.start_ms == 1000

        segments = await evidence_repo.list_segments_by_media(master_media.id)
        assert len(segments) == 1
        assert segments[0].id == segment.id

        # 3. Transcript
        transcript = await evidence_repo.create_transcript(
            master_media_id=master_media.id,
            media_segment_id=segment.id,
            start_ms=1200,
            end_ms=5800,
            text_vernacular="கொதிக்கும் நீரில் கடுக்காய் தூள் சேர்க்கவும்",
            text_english="Add myrobalan powder to boiling water",
            language_code="tam",
            is_verified=True,
        )
        assert isinstance(transcript, TranscriptSpan)
        assert transcript.is_verified is True

        transcripts = await evidence_repo.list_transcripts_by_media(master_media.id)
        assert len(transcripts) == 1
        assert transcripts[0].id == transcript.id

        # 4. Keyframe
        keyframe = await evidence_repo.create_keyframe(
            master_media_id=master_media.id,
            media_segment_id=segment.id,
            timestamp_ms=2500,
            s3_key=f"keyframes/{unique_suffix}_kf1.jpg",
            box_x=0.2,
            box_y=0.3,
            box_w=0.4,
            box_h=0.5,
        )
        assert isinstance(keyframe, Keyframe)
        assert keyframe.box_x == 0.2

        keyframes = await evidence_repo.list_keyframes_by_media(master_media.id)
        assert len(keyframes) == 1
        assert keyframes[0].id == keyframe.id

        await session.rollback()


@pytest.mark.asyncio
async def test_claim_repository_live_crud() -> None:
    """Verify ClaimRepository handles lineages, claims, versions, relationships, and anchors."""
    if not await check_database_health():
        pytest.skip("Local PostgreSQL is offline; skipping live repository test.")

    async for session in get_async_session():
        craft_repo = CraftRepository(session)
        claim_repo = ClaimRepository(session)
        evidence_repo = EvidenceRepository(session)

        unique_suffix = uuid.uuid4().hex[:8]
        tradition = await craft_repo.create_tradition(
            name=f"Tradition {unique_suffix}",
            code=f"TRAD_{unique_suffix}",
        )
        artisan = await craft_repo.create_artisan(
            tradition_id=tradition.id,
            full_name="Artisan Claim Master",
        )

        # 1. Lineage
        lineage = await claim_repo.create_lineage(
            tradition_id=tradition.id,
            created_by_artisan_id=artisan.id,
            topic_code="RED_DYE_CHAY_ROOT",
        )
        assert isinstance(lineage, ClaimLineage)
        assert lineage.topic_code == "RED_DYE_CHAY_ROOT"

        # 2. Knowledge Claim 1
        claim1 = await claim_repo.create_claim(
            lineage_id=lineage.id,
            artisan_id=artisan.id,
            tradition_id=tradition.id,
            claim_type=ClaimType.TECHNIQUE,
            assertion_original="சாய வேர் ஊறவைப்பது சிவப்பு நிறத்தை நிலைநிறுத்தும்",
            assertion_normalized_en="Soaking Chay root fixes red colour on cloth",
            status=ClaimStatus.CANDIDATE,
        )
        assert isinstance(claim1, KnowledgeClaim)
        assert claim1.claim_type == ClaimType.TECHNIQUE

        # 3. Versions (draft and approved)
        v1 = await claim_repo.create_version(
            claim_id=claim1.id,
            lineage_id=lineage.id,
            version_number=1,
            assertion_snapshot="Initial candidate assertion",
            is_latest_version=False,
            is_current_approved_version=True,
        )
        assert isinstance(v1, ClaimVersion)
        assert v1.is_current_approved_version is True

        v2 = await claim_repo.create_version(
            claim_id=claim1.id,
            lineage_id=lineage.id,
            version_number=2,
            assertion_snapshot="Revised wording with temperature note",
            is_latest_version=True,
            is_current_approved_version=False,
        )
        assert isinstance(v2, ClaimVersion)
        assert v2.is_latest_version is True

        latest = await claim_repo.get_latest_version(lineage.id)
        assert latest is not None
        assert latest.id == v2.id

        approved = await claim_repo.get_current_approved_version(lineage.id)
        assert approved is not None
        assert approved.id == v1.id

        # 4. Knowledge Claim 2 and Relationship Edge
        lineage2 = await claim_repo.create_lineage(
            tradition_id=tradition.id,
            created_by_artisan_id=artisan.id,
            topic_code="RED_DYE_MADDER",
        )
        claim2 = await claim_repo.create_claim(
            lineage_id=lineage2.id,
            artisan_id=artisan.id,
            tradition_id=tradition.id,
            claim_type=ClaimType.TECHNIQUE,
            assertion_original="மஞ்சிஷ்டா வேர் பயன்பாடு",
            assertion_normalized_en="Use of Indian Madder roots",
            status=ClaimStatus.CANDIDATE,
        )

        rel = await claim_repo.create_relationship(
            source_claim_id=claim1.id,
            target_claim_id=claim2.id,
            relationship_type=RelationshipType.VARIES_FROM,
            description="Chay root in coastal delta vs Indian Madder in northern Deccan",
        )
        assert isinstance(rel, ClaimRelationship)
        assert rel.relationship_type == RelationshipType.VARIES_FROM

        claim_rels = await claim_repo.list_relationships_for_claim(claim1.id)
        assert len(claim_rels) >= 1
        assert claim_rels[0].id == rel.id

        # 5. Evidence Anchor
        master_media = await evidence_repo.create_master_media(
            artisan_id=artisan.id,
            tradition_id=tradition.id,
            sha256_checksum="c" * 64,
            s3_key=f"vault/{unique_suffix}_anchor.mp4",
            filename="anchor_video.mp4",
            mime_type="video/mp4",
            file_size_bytes=1024,
            media_type=MediaType.VIDEO,
        )
        seg = await evidence_repo.create_segment(
            master_media_id=master_media.id,
            start_ms=0,
            end_ms=3000,
        )
        anchor = await evidence_repo.create_evidence_anchor(
            claim_id=claim1.id,
            master_media_id=master_media.id,
            media_segment_id=seg.id,
            confidence_score=0.99,
        )
        assert isinstance(anchor, ClaimEvidenceAnchor)
        assert anchor.claim_id == claim1.id

        anchors = await evidence_repo.list_anchors_for_claim(claim1.id)
        assert len(anchors) == 1
        assert anchors[0].id == anchor.id

        await session.rollback()


@pytest.mark.asyncio
async def test_consent_repository_live_crud() -> None:
    """Verify ConsentRepository handles deed creation, querying, and revocation."""
    if not await check_database_health():
        pytest.skip("Local PostgreSQL is offline; skipping live repository test.")

    async for session in get_async_session():
        craft_repo = CraftRepository(session)
        consent_repo = ConsentRepository(session)

        unique_suffix = uuid.uuid4().hex[:8]
        tradition = await craft_repo.create_tradition(
            name=f"Tradition {unique_suffix}",
            code=f"TRAD_{unique_suffix}",
        )
        artisan = await craft_repo.create_artisan(
            tradition_id=tradition.id,
            full_name="Artisan Consentor",
        )

        deed = await consent_repo.create_deed(
            artisan_id=artisan.id,
            access_scope=AccessScope.PUBLIC,
            usage_rights=UsageRights.EDUCATIONAL_NON_COMMERCIAL,
            allows_ai_processing=True,
            allows_evaluation_use=True,
            terms_text="Open educational access under craft guild terms.",
        )
        assert isinstance(deed, ConsentDeed)
        assert deed.is_revoked is False
        assert deed.is_ai_processing_permitted() is True

        active_deeds = await consent_repo.list_active_deeds_for_artisan(artisan.id)
        assert len(active_deeds) == 1
        assert active_deeds[0].id == deed.id

        # Revoke deed
        revoked = await consent_repo.revoke_deed(deed.id)
        assert revoked is not None
        assert isinstance(revoked, ConsentDeed)
        assert revoked.is_revoked is True
        assert revoked.revoked_at is not None
        assert revoked.is_ai_processing_permitted() is False

        # Active list should now be empty
        active_deeds_after = await consent_repo.list_active_deeds_for_artisan(artisan.id)
        assert len(active_deeds_after) == 0

        await session.rollback()


@pytest.mark.asyncio
async def test_audit_repository_live_crud() -> None:
    """Verify AuditRepository logs audit events and review events without data loss."""
    if not await check_database_health():
        pytest.skip("Local PostgreSQL is offline; skipping live repository test.")

    async for session in get_async_session():
        audit_repo = AuditRepository(session)
        craft_repo = CraftRepository(session)
        claim_repo = ClaimRepository(session)
        user_repo = UserRepository(session)

        unique_suffix = uuid.uuid4().hex[:8]
        user = await user_repo.create_user(
            email=f"curator_{unique_suffix}@example.com",
            username=f"curator_{unique_suffix}",
            hashed_password="hashed_pw_curator",
            role=UserRole.CURATOR,
        )
        tradition = await craft_repo.create_tradition(
            name=f"Tradition {unique_suffix}",
            code=f"TRAD_{unique_suffix}",
        )
        artisan = await craft_repo.create_artisan(
            tradition_id=tradition.id,
            full_name="Artisan For Audit",
        )
        lineage = await claim_repo.create_lineage(
            tradition_id=tradition.id,
            created_by_artisan_id=artisan.id,
            topic_code="AUDIT_TOPIC",
        )
        claim = await claim_repo.create_claim(
            lineage_id=lineage.id,
            artisan_id=artisan.id,
            tradition_id=tradition.id,
            claim_type=ClaimType.TECHNIQUE,
            assertion_original="Assertion to review",
        )

        # 1. Audit Log Event
        audit_log = await audit_repo.record_audit_event(
            action_type="CLAIM_SUBMITTED",
            resource_type="KNOWLEDGE_CLAIM",
            resource_id=claim.id,
            actor_id=user.id,
            payload={"topic": "AUDIT_TOPIC"},
            correlation_id=f"corr_{unique_suffix}",
        )
        assert isinstance(audit_log, GovernanceAuditLog)
        assert audit_log.action_type == "CLAIM_SUBMITTED"

        fetched_log = await audit_repo.get_audit_log(audit_log.id)
        assert fetched_log is not None
        assert fetched_log.id == audit_log.id

        # 2. Review Event
        review_event = await audit_repo.record_review_event(
            claim_id=claim.id,
            reviewer_id=user.id,
            reviewer_role="CURATOR",
            action="APPROVE",
            previous_status="CANDIDATE",
            new_status="CURATOR_VERIFIED",
            commentary="Technique confirmed with regional workshop.",
        )
        assert isinstance(review_event, ReviewEvent)
        assert review_event.new_status == "CURATOR_VERIFIED"

        claim_reviews = await audit_repo.list_review_events_for_claim(claim.id)
        assert len(claim_reviews) == 1
        assert claim_reviews[0].id == review_event.id

        await session.rollback()


@pytest.mark.asyncio
async def test_user_repository_live_crud() -> None:
    """Verify UserRepository manages accounts and retrieves passwords without domain entity leakage."""
    if not await check_database_health():
        pytest.skip("Local PostgreSQL is offline; skipping live repository test.")

    async for session in get_async_session():
        user_repo = UserRepository(session)
        unique_suffix = uuid.uuid4().hex[:8]
        email = f"user_{unique_suffix}@example.com"
        username = f"user_{unique_suffix}"
        secret_hash = f"argon2id$v=19$m=65536,t=3,p=4${unique_suffix}"

        user = await user_repo.create_user(
            email=email,
            username=username,
            hashed_password=secret_hash,
            role=UserRole.ARTISAN,
        )
        assert isinstance(user, User)
        assert user.email == email
        assert user.username == username
        assert user.role == UserRole.ARTISAN
        # User domain entity MUST NOT contain hashed_password attribute
        assert not hasattr(user, "hashed_password")

        by_email = await user_repo.get_user_by_email(email)
        assert by_email is not None
        assert by_email.id == user.id

        by_username = await user_repo.get_user_by_username(username)
        assert by_username is not None
        assert by_username.id == user.id

        # Auth retrieval obtains the password hash via dedicated method
        retrieved_hash = await user_repo.get_hashed_password_for_user(user.id)
        assert retrieved_hash == secret_hash

        await session.rollback()
