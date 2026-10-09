"""Live integration tests for ReviewService and Epistemic Review Workflows (Stage 17).

Validates end-to-end epistemic review, version lifecycle, and canonical promotion
backed by live PostgreSQL repositories:
- ClaimRepository (Knowledge claims, lineages, versions, unique partial indexes)
- ConsentRepository (Consent deed verification)
- CraftRepository (Artisans and traditions)
- AuditRepository (Review events and governance audit log)
- EvidenceRepository (Evidence anchors)
"""

import asyncio
import uuid
from collections.abc import Generator

import pytest

from app.core.errors import AuthorizationError
from app.db.session import (
    check_database_health,
    create_database_engine,
    dispose_engine,
    get_session_factory,
)
from app.domain.claims import ClaimStatus, ClaimType
from app.domain.consent import AccessScope, UsageRights
from app.domain.evidence import MediaType
from app.domain.governance import ReviewAction
from app.domain.identity import SecurityContext, UserRole
from app.repositories.audit_repo import AuditRepository
from app.repositories.claim_repo import ClaimRepository
from app.repositories.consent_repo import ConsentRepository
from app.repositories.craft_repo import CraftRepository
from app.repositories.evidence_repo import EvidenceRepository
from app.repositories.user_repo import UserRepository
from app.services.policy_service import PolicyService
from app.services.review_service import ReviewService


@pytest.fixture(autouse=True)
def cleanup_database_engine() -> Generator[None, None, None]:
    """Ensure clean async engine disposal across test event loops."""
    yield
    asyncio.run(dispose_engine())


@pytest.mark.asyncio
async def test_live_artisan_claim_review_and_canonical_promotion() -> None:
    """Validate live DB execution of artisan canonical promotion, versioning, and audit log."""
    if not await check_database_health():
        pytest.skip("Local PostgreSQL backing service is offline; skipping live review test.")

    engine = create_database_engine()
    session_factory = get_session_factory(engine)

    async with session_factory() as session:
        claim_repo = ClaimRepository(session)
        audit_repo = AuditRepository(session)
        consent_repo = ConsentRepository(session)
        craft_repo = CraftRepository(session)
        evidence_repo = EvidenceRepository(session)
        user_repo = UserRepository(session)
        policy_service = PolicyService(
            consent_repo=consent_repo,
            claim_repo=claim_repo,
            craft_repo=craft_repo,
        )
        review_service = ReviewService(
            claim_repo=claim_repo,
            audit_repo=audit_repo,
            consent_repo=consent_repo,
            craft_repo=craft_repo,
            evidence_repo=evidence_repo,
            policy_service=policy_service,
        )

        unique = uuid.uuid4().hex[:8]

        # 1. Tradition & Artisan Setup
        tradition = await craft_repo.create_tradition(
            name=f"Bronze Casting {unique}",
            code=f"BRZ_{unique.upper()}",
        )
        artisan_user = await user_repo.create_user(
            email=f"artisan_{unique}@thanjavur.in",
            username=f"artisan_{unique}",
            hashed_password="hashed_pass_placeholder",
            role=UserRole.ARTISAN,
        )
        artisan_profile = await craft_repo.create_artisan(
            tradition_id=tradition.id,
            user_id=artisan_user.id,
            full_name="Master Bronze Sthapati",
        )

        import hashlib

        sha256 = hashlib.sha256(f"sample_{unique}".encode()).hexdigest()
        master_media = await evidence_repo.create_master_media(
            artisan_id=artisan_profile.id,
            tradition_id=tradition.id,
            sha256_checksum=sha256,
            s3_key=f"masters/{unique}/sample.mp4",
            filename="sample.mp4",
            mime_type="video/mp4",
            file_size_bytes=1024 * 1024,
            media_type=MediaType.VIDEO,
        )
        await consent_repo.create_deed(
            artisan_id=artisan_profile.id,
            access_scope=AccessScope.PUBLIC,
            usage_rights=UsageRights.EDUCATIONAL_NON_COMMERCIAL,
            allows_ai_processing=True,
            allows_evaluation_use=True,
        )

        # 3. Create Claim Lineage, Candidate Claim, Version, and Evidence Anchor
        lineage = await claim_repo.create_lineage(
            tradition_id=tradition.id,
            created_by_artisan_id=artisan_profile.id,
            topic_code=f"wax_alloy_{unique}",
        )
        claim = await claim_repo.create_claim(
            lineage_id=lineage.id,
            artisan_id=artisan_profile.id,
            tradition_id=tradition.id,
            claim_type=ClaimType.TECHNIQUE,
            assertion_original="Natural beeswax and dammar resin ratio 4:1",
            assertion_normalized_en="Natural beeswax and dammar resin ratio 4:1",
            status=ClaimStatus.CANDIDATE,
        )
        v1 = await claim_repo.create_version(
            claim_id=claim.id,
            lineage_id=lineage.id,
            version_number=1,
            assertion_snapshot="Natural beeswax and dammar resin ratio 4:1",
            is_latest_version=True,
            is_current_approved_version=False,
            change_summary="Candidate draft from video",
        )
        keyframe = await evidence_repo.create_keyframe(
            master_media_id=master_media.id,
            timestamp_ms=1500,
            s3_key=f"keyframes/{unique}/frame_01.jpg",
        )
        await evidence_repo.create_evidence_anchor(
            claim_id=claim.id,
            master_media_id=master_media.id,
            keyframe_id=keyframe.id,
            confidence_score=0.92,
        )

        artisan_ctx = SecurityContext(
            user_id=artisan_user.id,
            email=artisan_user.email,
            username=artisan_user.username,
            role=UserRole.ARTISAN,
            scopes=["PUBLIC"],
        )

        # 4. Owning Artisan Reviews & Promotes
        res = await review_service.submit_claim_review(
            claim_id=claim.id,
            action=ReviewAction.APPROVE,
            security_context=artisan_ctx,
            commentary="Master approves this ratio formula.",
        )

        assert res.status == ClaimStatus.ARTISAN_APPROVED
        assert res.is_canonical is True
        assert res.version_number == 1

        # 5. Verify database persistence & partial unique index integrity
        reloaded_claim = await claim_repo.get_claim(claim.id)
        assert reloaded_claim is not None
        assert reloaded_claim.status == ClaimStatus.ARTISAN_APPROVED

        approved_v = await claim_repo.get_current_approved_version(lineage.id)
        assert approved_v is not None
        assert approved_v.id == v1.id
        assert approved_v.is_current_approved_version is True

        events = await audit_repo.list_review_events_for_claim(claim.id)
        assert len(events) == 1
        assert events[0].action == "APPROVE"
        assert events[0].reviewer_role == "ARTISAN"

        audit_logs = await audit_repo.list_audit_logs_for_resource("KNOWLEDGE_CLAIM", claim.id)
        assert len(audit_logs) >= 1
        assert audit_logs[0].action_type == "CLAIM_REVIEW_APPROVE"


@pytest.mark.asyncio
async def test_live_artisan_correction_creates_incremented_version() -> None:
    """Validate that CORRECT action creates a new approved version without partial index collisions."""
    if not await check_database_health():
        pytest.skip("Local PostgreSQL backing service is offline; skipping live review test.")

    engine = create_database_engine()
    session_factory = get_session_factory(engine)

    async with session_factory() as session:
        claim_repo = ClaimRepository(session)
        audit_repo = AuditRepository(session)
        consent_repo = ConsentRepository(session)
        craft_repo = CraftRepository(session)
        evidence_repo = EvidenceRepository(session)
        user_repo = UserRepository(session)
        policy_service = PolicyService(
            consent_repo=consent_repo,
            claim_repo=claim_repo,
            craft_repo=craft_repo,
        )
        review_service = ReviewService(
            claim_repo=claim_repo,
            audit_repo=audit_repo,
            consent_repo=consent_repo,
            craft_repo=craft_repo,
            evidence_repo=evidence_repo,
            policy_service=policy_service,
        )

        unique = uuid.uuid4().hex[:8]

        tradition = await craft_repo.create_tradition(
            name=f"Tanjore Glass {unique}",
            code=f"TGL_{unique.upper()}",
        )
        artisan_user = await user_repo.create_user(
            email=f"painter_{unique}@thanjavur.in",
            username=f"painter_{unique}",
            hashed_password="hashed_pass_placeholder",
            role=UserRole.ARTISAN,
        )
        artisan_profile = await craft_repo.create_artisan(
            tradition_id=tradition.id,
            user_id=artisan_user.id,
            full_name="Master Tanjore Painter",
        )
        await consent_repo.create_deed(
            artisan_id=artisan_profile.id,
            access_scope=AccessScope.PUBLIC,
            usage_rights=UsageRights.EDUCATIONAL_NON_COMMERCIAL,
            allows_ai_processing=True,
            allows_evaluation_use=True,
        )

        lineage = await claim_repo.create_lineage(
            tradition_id=tradition.id,
            created_by_artisan_id=artisan_profile.id,
            topic_code=f"gold_foil_{unique}",
        )
        claim = await claim_repo.create_claim(
            lineage_id=lineage.id,
            artisan_id=artisan_profile.id,
            tradition_id=tradition.id,
            claim_type=ClaimType.TECHNIQUE,
            assertion_original="22 karat gold foil must be applied with arabic gum",
            status=ClaimStatus.CANDIDATE,
        )
        await claim_repo.create_version(
            claim_id=claim.id,
            lineage_id=lineage.id,
            version_number=1,
            assertion_snapshot="22 karat gold foil must be applied with arabic gum",
            is_latest_version=True,
            is_current_approved_version=False,
        )

        artisan_ctx = SecurityContext(
            user_id=artisan_user.id,
            email=artisan_user.email,
            username=artisan_user.username,
            role=UserRole.ARTISAN,
            scopes=["PUBLIC"],
        )

        # Submit correction
        res = await review_service.submit_claim_review(
            claim_id=claim.id,
            action=ReviewAction.CORRECT,
            security_context=artisan_ctx,
            corrected_assertion="24 karat pure gold leaf must be applied over sukkan powder paste",
            commentary="Corrected to 24 karat leaf and sukkan paste formula",
        )

        assert res.status == ClaimStatus.ARTISAN_APPROVED
        assert res.version_number == 2
        assert res.is_canonical is True

        versions = await claim_repo.list_versions_for_claim(claim.id)
        assert len(versions) == 2
        assert versions[0].version_number == 1
        assert versions[0].is_latest_version is False
        assert versions[0].is_current_approved_version is False

        assert versions[1].version_number == 2
        assert versions[1].is_latest_version is True
        assert versions[1].is_current_approved_version is True
        assert "24 karat" in versions[1].assertion_snapshot


@pytest.mark.asyncio
async def test_live_claim_rejection_demotes_approved_version_and_preserves_negative_sample() -> (
    None
):
    """Validate that REJECT demotes any approved version, marks status REJECTED, and preserves records."""
    if not await check_database_health():
        pytest.skip("Local PostgreSQL backing service is offline; skipping live review test.")

    engine = create_database_engine()
    session_factory = get_session_factory(engine)

    async with session_factory() as session:
        claim_repo = ClaimRepository(session)
        audit_repo = AuditRepository(session)
        consent_repo = ConsentRepository(session)
        craft_repo = CraftRepository(session)
        evidence_repo = EvidenceRepository(session)
        user_repo = UserRepository(session)
        policy_service = PolicyService(
            consent_repo=consent_repo,
            claim_repo=claim_repo,
            craft_repo=craft_repo,
        )
        review_service = ReviewService(
            claim_repo=claim_repo,
            audit_repo=audit_repo,
            consent_repo=consent_repo,
            craft_repo=craft_repo,
            evidence_repo=evidence_repo,
            policy_service=policy_service,
        )

        unique = uuid.uuid4().hex[:8]
        tradition = await craft_repo.create_tradition(
            name=f"Weaving {unique}",
            code=f"WV_{unique.upper()}",
        )
        artisan_user = await user_repo.create_user(
            email=f"weaver_{unique}@thanjavur.in",
            username=f"weaver_{unique}",
            hashed_password="hashed_pass_placeholder",
            role=UserRole.ARTISAN,
        )
        artisan_profile = await craft_repo.create_artisan(
            tradition_id=tradition.id,
            user_id=artisan_user.id,
            full_name="Master Weaver",
        )
        await consent_repo.create_deed(
            artisan_id=artisan_profile.id,
            access_scope=AccessScope.PUBLIC,
            usage_rights=UsageRights.EDUCATIONAL_NON_COMMERCIAL,
            allows_ai_processing=True,
            allows_evaluation_use=True,
        )

        lineage = await claim_repo.create_lineage(
            tradition_id=tradition.id,
            created_by_artisan_id=artisan_profile.id,
            topic_code=f"silk_warp_{unique}",
        )
        claim = await claim_repo.create_claim(
            lineage_id=lineage.id,
            artisan_id=artisan_profile.id,
            tradition_id=tradition.id,
            claim_type=ClaimType.TECHNIQUE,
            assertion_original="Synthetic nylon thread mixed into pure mulberry warp",
            status=ClaimStatus.CANDIDATE,
        )
        await claim_repo.create_version(
            claim_id=claim.id,
            lineage_id=lineage.id,
            version_number=1,
            assertion_snapshot="Synthetic nylon thread mixed into pure mulberry warp",
            is_latest_version=True,
            is_current_approved_version=False,
        )

        artisan_ctx = SecurityContext(
            user_id=artisan_user.id,
            email=artisan_user.email,
            username=artisan_user.username,
            role=UserRole.ARTISAN,
            scopes=["PUBLIC"],
        )

        # Reject claim
        res = await review_service.submit_claim_review(
            claim_id=claim.id,
            action=ReviewAction.REJECT,
            security_context=artisan_ctx,
            commentary="Nylon mixing violates traditional pure mulberry silk standard.",
        )

        assert res.status == ClaimStatus.REJECTED
        assert res.is_canonical is False

        # Verify claim and version are preserved (negative sample retention)
        reloaded = await claim_repo.get_claim(claim.id)
        assert reloaded is not None
        assert reloaded.status == ClaimStatus.REJECTED

        approved_v = await claim_repo.get_current_approved_version(lineage.id)
        assert approved_v is None

        versions = await claim_repo.list_versions_for_claim(claim.id)
        assert len(versions) == 1
        assert versions[0].is_current_approved_version is False


@pytest.mark.asyncio
async def test_live_review_fails_closed_when_supporting_media_consent_revoked() -> None:
    """Validate that review fails closed if supporting master media consent is revoked."""
    if not await check_database_health():
        pytest.skip("Local PostgreSQL backing service is offline; skipping live review test.")

    engine = create_database_engine()
    session_factory = get_session_factory(engine)

    async with session_factory() as session:
        claim_repo = ClaimRepository(session)
        audit_repo = AuditRepository(session)
        consent_repo = ConsentRepository(session)
        craft_repo = CraftRepository(session)
        evidence_repo = EvidenceRepository(session)
        user_repo = UserRepository(session)
        policy_service = PolicyService(
            consent_repo=consent_repo,
            claim_repo=claim_repo,
            craft_repo=craft_repo,
        )
        review_service = ReviewService(
            claim_repo=claim_repo,
            audit_repo=audit_repo,
            consent_repo=consent_repo,
            craft_repo=craft_repo,
            evidence_repo=evidence_repo,
            policy_service=policy_service,
        )

        unique = uuid.uuid4().hex[:8]
        tradition = await craft_repo.create_tradition(
            name=f"Wood Carving {unique}",
            code=f"WC_{unique.upper()}",
        )
        artisan_user = await user_repo.create_user(
            email=f"carver_{unique}@thanjavur.in",
            username=f"carver_{unique}",
            hashed_password="hashed_pass_placeholder",
            role=UserRole.ARTISAN,
        )
        artisan_profile = await craft_repo.create_artisan(
            tradition_id=tradition.id,
            user_id=artisan_user.id,
            full_name="Master Wood Carver",
        )

        import hashlib

        sha256 = hashlib.sha256(f"sample_media_{unique}".encode()).hexdigest()
        master_media = await evidence_repo.create_master_media(
            artisan_id=artisan_profile.id,
            tradition_id=tradition.id,
            sha256_checksum=sha256,
            s3_key=f"masters/{unique}/sample.mp4",
            filename="sample.mp4",
            mime_type="video/mp4",
            file_size_bytes=1024 * 1024,
            media_type=MediaType.VIDEO,
        )
        deed = await consent_repo.create_deed(
            artisan_id=artisan_profile.id,
            media_asset_id=master_media.id,
            access_scope=AccessScope.PUBLIC,
            usage_rights=UsageRights.EDUCATIONAL_NON_COMMERCIAL,
            allows_ai_processing=True,
            allows_evaluation_use=True,
        )

        lineage = await claim_repo.create_lineage(
            tradition_id=tradition.id,
            created_by_artisan_id=artisan_profile.id,
            topic_code=f"teak_seasoning_{unique}",
        )
        claim = await claim_repo.create_claim(
            lineage_id=lineage.id,
            artisan_id=artisan_profile.id,
            tradition_id=tradition.id,
            claim_type=ClaimType.TECHNIQUE,
            assertion_original="Teak wood must be shade-seasoned for 180 days",
            status=ClaimStatus.CANDIDATE,
        )
        await claim_repo.create_version(
            claim_id=claim.id,
            lineage_id=lineage.id,
            version_number=1,
            assertion_snapshot="Teak wood must be shade-seasoned for 180 days",
            is_latest_version=True,
            is_current_approved_version=False,
        )
        keyframe = await evidence_repo.create_keyframe(
            master_media_id=master_media.id,
            timestamp_ms=1000,
            s3_key=f"keyframes/{unique}/frame_01.jpg",
        )
        await evidence_repo.create_evidence_anchor(
            claim_id=claim.id,
            master_media_id=master_media.id,
            keyframe_id=keyframe.id,
            confidence_score=0.98,
        )

        # Now revoke the media consent deed
        await consent_repo.revoke_deed(deed.id)

        artisan_ctx = SecurityContext(
            user_id=artisan_user.id,
            email=artisan_user.email,
            username=artisan_user.username,
            role=UserRole.ARTISAN,
            scopes=["PUBLIC"],
        )

        with pytest.raises(AuthorizationError) as exc_info:
            await review_service.submit_claim_review(
                claim_id=claim.id,
                action=ReviewAction.APPROVE,
                security_context=artisan_ctx,
            )
        assert exc_info.value.code == "CONSENT_REVOKED"
