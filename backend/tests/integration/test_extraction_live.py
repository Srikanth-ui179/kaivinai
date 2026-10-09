"""Live integration tests for Stage 16 candidate knowledge extraction with live database, storage, and Redis.

Requires:
- Running PostgreSQL database (with 22 Phase 3 schema tables).
- Running MinIO S3 object storage.
- Running Redis instance.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Generator

import httpx
import pytest
from sqlalchemy import select

from app.adapters.storage.s3 import S3StorageAdapter, build_derivative_key
from app.core.config import get_settings
from app.core.redis import check_redis_health, get_redis_client
from app.db.base import generate_uuid7
from app.db.models.craft import ArtisanProfile, CraftTradition
from app.db.models.governance import GovernanceAuditLog
from app.db.models.identity import User
from app.db.models.knowledge import (
    ClaimEvidenceAnchor as ClaimEvidenceAnchorORM,
)
from app.db.models.knowledge import (
    ClaimVersion as ClaimVersionORM,
)
from app.db.models.knowledge import (
    KnowledgeClaim as KnowledgeClaimORM,
)
from app.db.session import (
    check_database_health,
    dispose_engine,
    get_session_factory,
)
from app.domain.claims import ClaimStatus
from app.domain.consent import AccessScope, UsageRights
from app.domain.evidence import MediaType
from app.domain.identity import UserRole
from app.repositories.consent_repo import ConsentRepository
from app.repositories.evidence_repo import EvidenceRepository
from app.workers.extraction_tasks import (
    ConcurrentExecutionError,
    ConsentRevokedError,
    execute_candidate_extraction,
)


@pytest.fixture(autouse=True)
def cleanup_database_engine() -> Generator[None, None, None]:
    """Ensure clean async engine disposal across test event loops."""
    yield
    asyncio.run(dispose_engine())


async def _check_minio_health(endpoint_url: str) -> bool:
    try:
        async with httpx.AsyncClient(timeout=1.5) as client:
            resp = await client.get(endpoint_url)
            return resp.status_code in (200, 403, 404)
    except Exception:
        return False


async def _check_live_extraction_stack_available() -> bool:
    settings = get_settings()
    if not await check_database_health():
        return False
    if not await check_redis_health():
        return False
    if not await _check_minio_health(settings.S3_ENDPOINT_URL):
        return False
    return True


@pytest.mark.asyncio
async def test_live_candidate_extraction_pipeline() -> None:
    """End-to-end integration test of candidate extraction, anchor binding, and governance audit."""
    if not await _check_live_extraction_stack_available():
        pytest.skip(
            "Live backing dependencies (PostgreSQL, Redis, or MinIO) not available in environment."
        )

    storage = S3StorageAdapter.from_settings()
    session_factory = get_session_factory()

    media_asset_id = generate_uuid7()
    artisan_id = generate_uuid7()
    tradition_id = generate_uuid7()
    user_id = generate_uuid7()

    async with session_factory() as session:
        # 1. Seed user, craft tradition, and artisan profile
        user = User(
            id=user_id,
            email=f"artisan_{user_id.hex[-8:]}@kaivinai.org",
            username=f"artisan_{user_id.hex[-8:]}",
            hashed_password="fake_hashed_password",
            role=UserRole.ARTISAN.value,
            is_active=True,
        )
        tradition = CraftTradition(
            id=tradition_id,
            name=f"Thanjavur Painting {tradition_id.hex[-8:]}",
            code=f"TN_THANJ_{tradition_id.hex[-8:]}",
            description="Traditional Thanjavur gold leaf craft",
            origin_region="Tamil Nadu",
        )
        artisan = ArtisanProfile(
            id=artisan_id,
            user_id=user_id,
            tradition_id=tradition_id,
            full_name="Master S. Ramanathan",
            workshop_name="Brihadisvara Studio",
            years_of_experience=35,
        )
        session.add_all([user, tradition, artisan])
        await session.flush()

        # 2. Seed active consent deed
        consent_repo = ConsentRepository(session)
        await consent_repo.create_deed(
            artisan_id=artisan_id,
            access_scope=AccessScope.PUBLIC,
            usage_rights=UsageRights.EDUCATIONAL_NON_COMMERCIAL,
            allows_ai_processing=True,
        )

        # 3. Register master media asset
        evidence_repo = EvidenceRepository(session)
        await evidence_repo.create_master_media(
            asset_id=media_asset_id,
            artisan_id=artisan_id,
            tradition_id=tradition_id,
            sha256_checksum="f" * 64,
            s3_key=f"vault/{artisan_id}/{media_asset_id}/master.mp4",
            filename="master.mp4",
            mime_type="video/mp4",
            file_size_bytes=50000,
            media_type=MediaType.VIDEO,
            duration_ms=6000,
        )

        # 4. Create sample keyframes and segments
        await evidence_repo.create_keyframe(
            master_media_id=media_asset_id,
            s3_key=f"derivatives/{artisan_id}/{media_asset_id}/keyframes/kf_01.jpg",
            timestamp_ms=1500,
            box_x=0.1,
            box_y=0.1,
            box_w=0.8,
            box_h=0.8,
        )
        await evidence_repo.create_keyframe(
            master_media_id=media_asset_id,
            s3_key=f"derivatives/{artisan_id}/{media_asset_id}/keyframes/kf_02.jpg",
            timestamp_ms=3500,
        )
        await evidence_repo.create_segment(
            master_media_id=media_asset_id,
            start_ms=0,
            end_ms=3000,
            segment_label="Preparation Phase",
        )
        await session.commit()

    # Seed mock audio bytes in storage derivatives
    audio_key = build_derivative_key(media_asset_id, "audio_16k.wav")
    synthetic_wav = b"RIFF" + b"\x00" * 32000
    await storage.put_object(audio_key, synthetic_wav, content_type="audio/wav")

    # 5. Execute candidate extraction pipeline
    result = await execute_candidate_extraction(
        media_asset_id=media_asset_id,
        storage_adapter=storage,
    )

    assert result["status"] == "COMPLETED"
    assert result["candidate_claim_count"] > 0
    assert result["anchor_count"] > 0
    assert result["transcript_count"] > 0

    # 6. Verify database records
    async with session_factory() as session:
        # Verify knowledge claims
        stmt_claims = select(KnowledgeClaimORM).where(
            KnowledgeClaimORM.artisan_id == artisan_id,
            KnowledgeClaimORM.tradition_id == tradition_id,
        )
        claims = (await session.execute(stmt_claims)).scalars().all()
        assert len(claims) > 0

        # CRITICAL INVARIANT: Candidate != Canonical Knowledge
        for c in claims:
            assert c.status == ClaimStatus.CANDIDATE.value
            assert c.status != ClaimStatus.ARTISAN_APPROVED.value

        # Verify claim versions
        stmt_versions = select(ClaimVersionORM).where(
            ClaimVersionORM.claim_id.in_([c.id for c in claims])
        )
        versions = (await session.execute(stmt_versions)).scalars().all()
        assert len(versions) == len(claims)
        for v in versions:
            assert v.is_current_approved_version is False
            assert v.is_latest_version is True

        # Verify claim evidence anchors
        stmt_anchors = select(ClaimEvidenceAnchorORM).where(
            ClaimEvidenceAnchorORM.master_media_id == media_asset_id
        )
        anchors = (await session.execute(stmt_anchors)).scalars().all()
        assert len(anchors) > 0
        for a in anchors:
            assert a.master_media_id == media_asset_id
            # Assert composite key integrity: at least one evidence target
            assert (
                a.keyframe_id is not None
                or a.transcript_id is not None
                or a.media_segment_id is not None
            )

        # Verify forensic audit log entry
        stmt_audit = select(GovernanceAuditLog).where(
            GovernanceAuditLog.resource_id == media_asset_id,
            GovernanceAuditLog.action_type == "CANDIDATE_EXTRACTION_COMPLETED",
        )
        audit_entry = (await session.execute(stmt_audit)).scalar_one_or_none()
        assert audit_entry is not None
        assert audit_entry.payload is not None
        assert audit_entry.payload.get("candidate_claim_count") == len(claims)

    # 7. Verify extraction manifest in MinIO
    manifest_key = build_derivative_key(media_asset_id, "extraction_manifest.json")
    manifest_obj = await storage.get_object(manifest_key)
    manifest_data = json.loads(manifest_obj.content)
    assert manifest_data["status"] == "COMPLETED"
    assert manifest_data["media_asset_id"] == str(media_asset_id)
    assert manifest_data["candidate_claim_count"] == len(claims)

    # 8. Test Idempotent Resumption
    skip_result = await execute_candidate_extraction(
        media_asset_id=media_asset_id,
        storage_adapter=storage,
    )
    assert skip_result["status"] == "ALREADY_PROCESSED"
    assert skip_result["is_idempotent_skip"] is True


@pytest.mark.asyncio
async def test_live_consent_revocation_halts_extraction() -> None:
    """Verify live fail-closed behavior when artisan consent deed is revoked."""
    if not await _check_live_extraction_stack_available():
        pytest.skip("Live backing dependencies not available.")

    session_factory = get_session_factory()
    storage = S3StorageAdapter.from_settings()

    media_asset_id = generate_uuid7()
    artisan_id = generate_uuid7()
    tradition_id = generate_uuid7()
    user_id = generate_uuid7()

    async with session_factory() as session:
        user = User(
            id=user_id,
            email=f"artisan_rev_{user_id.hex[-8:]}@kaivinai.org",
            username=f"artisan_rev_{user_id.hex[-8:]}",
            hashed_password="fake_password",
            role=UserRole.ARTISAN.value,
            is_active=True,
        )
        tradition = CraftTradition(
            id=tradition_id,
            name=f"Bronze Casting {tradition_id.hex[-8:]}",
            code=f"TN_BRONZE_{tradition_id.hex[-8:]}",
            description="Lost wax casting",
            origin_region="Swamimalai",
        )
        artisan = ArtisanProfile(
            id=artisan_id,
            user_id=user_id,
            tradition_id=tradition_id,
            full_name="Master Bronze Artisan",
            workshop_name="Swamimalai Foundry",
            years_of_experience=20,
        )
        session.add_all([user, tradition, artisan])
        await session.flush()

        evidence_repo = EvidenceRepository(session)
        await evidence_repo.create_master_media(
            asset_id=media_asset_id,
            artisan_id=artisan_id,
            tradition_id=tradition_id,
            sha256_checksum="e" * 64,
            s3_key=f"vault/{artisan_id}/{media_asset_id}/master.mp4",
            filename="master.mp4",
            mime_type="video/mp4",
            file_size_bytes=1000,
            media_type=MediaType.VIDEO,
        )

        # Consent deed with allows_ai_processing=False
        consent_repo = ConsentRepository(session)
        await consent_repo.create_deed(
            artisan_id=artisan_id,
            access_scope=AccessScope.RESTRICTED_COMMUNITY,
            usage_rights=UsageRights.ALL_RIGHTS_RESERVED,
            allows_ai_processing=False,
        )
        await session.commit()

    with pytest.raises(ConsentRevokedError, match="forbids AI processing"):
        await execute_candidate_extraction(
            media_asset_id=media_asset_id,
            storage_adapter=storage,
        )


@pytest.mark.asyncio
async def test_live_concurrent_extraction_locking() -> None:
    """Verify live Redis distributed lock prevents concurrent extraction runs on the same asset."""
    if not await check_redis_health():
        pytest.skip("Local Redis backing service is offline.")

    redis = get_redis_client()
    asset_id = generate_uuid7()
    lock_key = f"kaivinai:lock:extract:{asset_id}"
    token = "worker-lock-holder"

    # Pre-acquire the lock in Redis
    acquired = await redis.set(lock_key, token, nx=True, ex=30)
    assert acquired is True

    try:
        with pytest.raises(ConcurrentExecutionError, match="currently undergoing extraction"):
            await execute_candidate_extraction(
                media_asset_id=asset_id,
                redis_client=redis,
            )
    finally:
        await redis.delete(lock_key)
