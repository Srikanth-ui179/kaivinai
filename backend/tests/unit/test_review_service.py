"""Unit tests for ReviewService (Stage 17).

Verifies:
- Cultural Epistemic Sovereignty: ONLY the owning artisan can APPROVE or CORRECT candidate claims into canonical status.
- Separation of Duties (SoD): Curators CANNOT approve claims to canonical knowledge (CURATOR_CANNOT_APPROVE_CLAIM).
- Curatorial Verification: Curators can VERIFY candidate claims into CURATOR_VERIFIED without canonical promotion.
- Administrative Exclusion: Admins possess zero craft authority (ADMIN_ZERO_EPISTEMIC_AUTHORITY).
- Learner Exclusion: Learners cannot approve or view unapproved candidate drafts.
- Foreign Artisan Restriction: Artisans cannot approve claims created by other workshops.
- Fail-Closed Consent: Missing consent (CONSENT_REQUIRED) or revoked consent (CONSENT_REVOKED) blocks promotion.
- Version Lifecycle & Immutability: Version promotion and corrections maintain lineage, latest, and approved flags.
- Negative Sample Retention: Rejection transitions status to REJECTED without destructive deletion.
- Stale Re-review Conflict: Attempting to review an already-rejected claim raises 409 Conflict.
- Forensic Auditing: Every review action records immutable ReviewEvent and GovernanceAuditLog entries.
- Scope-gated Claim Detail & Candidate Listing: Learners and Admins cannot list candidate drafts.
"""

import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.core.errors import AuthorizationError, ConflictError, NotFoundError, ValidationError
from app.domain.claims import ClaimStatus, ClaimType, ClaimVersion, KnowledgeClaim
from app.domain.consent import AccessScope, ConsentDeed, UsageRights
from app.domain.craft import ArtisanProfile
from app.domain.evidence import ClaimEvidenceAnchor
from app.domain.governance import GovernanceAuditLog, ReviewAction, ReviewEvent
from app.domain.identity import SecurityContext, UserRole
from app.repositories.audit_repo import AuditRepository
from app.repositories.claim_repo import ClaimRepository
from app.repositories.consent_repo import ConsentRepository
from app.repositories.craft_repo import CraftRepository
from app.repositories.evidence_repo import EvidenceRepository
from app.services.policy_service import PolicyService
from app.services.review_service import ReviewService


@pytest.fixture
def claim_id() -> uuid.UUID:
    return uuid.uuid4()


@pytest.fixture
def lineage_id() -> uuid.UUID:
    return uuid.uuid4()


@pytest.fixture
def artisan_profile_id() -> uuid.UUID:
    return uuid.uuid4()


@pytest.fixture
def artisan_user_id() -> uuid.UUID:
    return uuid.uuid4()


@pytest.fixture
def tradition_id() -> uuid.UUID:
    return uuid.uuid4()


@pytest.fixture
def candidate_claim(
    claim_id: uuid.UUID,
    lineage_id: uuid.UUID,
    artisan_profile_id: uuid.UUID,
    tradition_id: uuid.UUID,
) -> KnowledgeClaim:
    return KnowledgeClaim(
        id=claim_id,
        lineage_id=lineage_id,
        artisan_id=artisan_profile_id,
        tradition_id=tradition_id,
        claim_type=ClaimType.TECHNIQUE,
        assertion_original="Sand-cast bronze cooling rate control",
        assertion_normalized_en="Sand-cast bronze cooling rate control",
        status=ClaimStatus.CANDIDATE,
    )


@pytest.fixture
def initial_version(
    claim_id: uuid.UUID,
    lineage_id: uuid.UUID,
) -> ClaimVersion:
    return ClaimVersion(
        id=uuid.uuid4(),
        claim_id=claim_id,
        lineage_id=lineage_id,
        version_number=1,
        is_latest_version=True,
        is_current_approved_version=False,
        assertion_snapshot="Sand-cast bronze cooling rate control",
        change_summary="Initial extraction draft",
    )


@pytest.fixture
def active_consent_deed(
    artisan_profile_id: uuid.UUID,
    claim_id: uuid.UUID,
) -> ConsentDeed:
    return ConsentDeed(
        id=uuid.uuid4(),
        artisan_id=artisan_profile_id,
        claim_id=claim_id,
        access_scope=AccessScope.PUBLIC,
        usage_rights=UsageRights.EDUCATIONAL_NON_COMMERCIAL,
        allows_ai_processing=True,
        allows_evaluation_use=True,
        is_revoked=False,
        revoked_at=None,
    )


@pytest.fixture
def artisan_context(artisan_user_id: uuid.UUID) -> SecurityContext:
    return SecurityContext(
        user_id=artisan_user_id,
        email="artisan@thanjavur.in",
        username="artisan_master",
        role=UserRole.ARTISAN,
        scopes=["PUBLIC"],
    )


@pytest.fixture
def curator_context() -> SecurityContext:
    return SecurityContext(
        user_id=uuid.uuid4(),
        email="curator@thanjavur.in",
        username="curator_field",
        role=UserRole.CURATOR,
        scopes=["PUBLIC"],
    )


@pytest.fixture
def admin_context() -> SecurityContext:
    return SecurityContext(
        user_id=uuid.uuid4(),
        email="admin@platform.in",
        username="platform_admin",
        role=UserRole.ADMIN,
        scopes=["PUBLIC"],
    )


@pytest.fixture
def learner_context() -> SecurityContext:
    return SecurityContext(
        user_id=uuid.uuid4(),
        email="learner@school.in",
        username="apprentice_1",
        role=UserRole.LEARNER,
        scopes=["PUBLIC"],
    )


@pytest.fixture
def mock_claim_repo(
    candidate_claim: KnowledgeClaim,
    initial_version: ClaimVersion,
) -> MagicMock:
    repo = MagicMock(spec=ClaimRepository)
    repo.get_claim = AsyncMock(return_value=candidate_claim)
    repo.update_claim_status = AsyncMock()
    repo.update_claim_assertion = AsyncMock()
    repo.get_latest_version = AsyncMock(return_value=initial_version)
    repo.promote_version_to_approved = AsyncMock(
        return_value=initial_version.model_copy(update={"is_current_approved_version": True})
    )
    repo.demote_approved_version = AsyncMock()
    repo.create_corrected_version = AsyncMock(
        return_value=ClaimVersion(
            id=uuid.uuid4(),
            claim_id=candidate_claim.id,
            lineage_id=candidate_claim.lineage_id,
            version_number=2,
            is_latest_version=True,
            is_current_approved_version=True,
            assertion_snapshot="Corrected assertion text",
            change_summary="Artisan correction",
        )
    )
    repo.list_candidate_claims = AsyncMock(return_value=[candidate_claim])
    repo.list_versions_for_claim = AsyncMock(return_value=[initial_version])
    return repo


@pytest.fixture
def mock_audit_repo() -> MagicMock:
    repo = MagicMock(spec=AuditRepository)
    repo.record_review_event = AsyncMock(
        return_value=ReviewEvent(
            id=uuid.uuid4(),
            claim_id=uuid.uuid4(),
            reviewer_id=uuid.uuid4(),
            reviewer_role="ARTISAN",
            action="APPROVE",
            previous_status="CANDIDATE",
            new_status="ARTISAN_APPROVED",
        )
    )
    repo.record_audit_event = AsyncMock(
        return_value=GovernanceAuditLog(
            id=uuid.uuid4(),
            action_type="CLAIM_REVIEW_APPROVE",
            resource_type="KNOWLEDGE_CLAIM",
            resource_id=uuid.uuid4(),
        )
    )
    repo.list_review_events_for_claim = AsyncMock(return_value=[])
    return repo


@pytest.fixture
def mock_consent_repo(active_consent_deed: ConsentDeed) -> MagicMock:
    repo = MagicMock(spec=ConsentRepository)
    repo.list_all_deeds_for_artisan = AsyncMock(return_value=[active_consent_deed])
    repo.list_active_deeds_for_artisan = AsyncMock(return_value=[active_consent_deed])
    repo.list_deeds_for_media = AsyncMock(return_value=[])
    repo.list_deeds_for_claim = AsyncMock(return_value=[])
    return repo


@pytest.fixture
def mock_craft_repo(
    artisan_profile_id: uuid.UUID,
    artisan_user_id: uuid.UUID,
    tradition_id: uuid.UUID,
) -> MagicMock:
    repo = MagicMock(spec=CraftRepository)
    profile = ArtisanProfile(
        id=artisan_profile_id,
        tradition_id=tradition_id,
        user_id=artisan_user_id,
        full_name="Master Sthapati",
        workshop_name="Swamimalai Traditional Workshop",
    )
    repo.get_artisan_by_user_id = AsyncMock(return_value=profile)
    repo.get_artisan = AsyncMock(return_value=profile)
    return repo


@pytest.fixture
def mock_evidence_repo() -> MagicMock:
    repo = MagicMock(spec=EvidenceRepository)
    repo.list_anchors_for_claim = AsyncMock(return_value=[])
    return repo


@pytest.fixture
def review_service(
    mock_claim_repo: MagicMock,
    mock_audit_repo: MagicMock,
    mock_consent_repo: MagicMock,
    mock_craft_repo: MagicMock,
    mock_evidence_repo: MagicMock,
) -> ReviewService:
    policy_service = PolicyService()
    return ReviewService(
        claim_repo=mock_claim_repo,
        audit_repo=mock_audit_repo,
        consent_repo=mock_consent_repo,
        craft_repo=mock_craft_repo,
        evidence_repo=mock_evidence_repo,
        policy_service=policy_service,
    )


# =============================================================================
# 1. Epistemic Sovereignty & Canonical Promotion Tests
# =============================================================================


@pytest.mark.asyncio
async def test_artisan_successfully_approves_candidate_claim(
    review_service: ReviewService,
    claim_id: uuid.UUID,
    artisan_context: SecurityContext,
    mock_claim_repo: MagicMock,
    mock_audit_repo: MagicMock,
) -> None:
    """Owning artisan explicitly approves candidate claim, promoting it to canonical status."""
    result = await review_service.submit_claim_review(
        claim_id=claim_id,
        action=ReviewAction.APPROVE,
        security_context=artisan_context,
        commentary="Verified authentic technique.",
    )

    assert result.status == ClaimStatus.ARTISAN_APPROVED
    assert result.action == "APPROVE"
    assert result.is_canonical is True
    assert result.reviewer_role == "ARTISAN"

    # Verify repository calls
    mock_claim_repo.update_claim_status.assert_awaited_once_with(
        claim_id, ClaimStatus.ARTISAN_APPROVED
    )
    mock_claim_repo.promote_version_to_approved.assert_awaited_once()
    mock_audit_repo.record_review_event.assert_awaited_once()
    mock_audit_repo.record_audit_event.assert_awaited_once()


@pytest.mark.asyncio
async def test_curator_cannot_approve_canonical_claim(
    review_service: ReviewService,
    claim_id: uuid.UUID,
    curator_context: SecurityContext,
) -> None:
    """Cultural curator attempting to canonically approve a claim fails closed (SoD invariant)."""
    with pytest.raises(AuthorizationError) as exc_info:
        await review_service.submit_claim_review(
            claim_id=claim_id,
            action=ReviewAction.APPROVE,
            security_context=curator_context,
            commentary="Attempting curator canonical approval",
        )
    assert exc_info.value.code == "CURATOR_CANNOT_APPROVE_CLAIM"


@pytest.mark.asyncio
async def test_admin_zero_epistemic_authority(
    review_service: ReviewService,
    claim_id: uuid.UUID,
    admin_context: SecurityContext,
) -> None:
    """Platform administrator attempting to approve craft claim fails closed."""
    with pytest.raises(AuthorizationError) as exc_info:
        await review_service.submit_claim_review(
            claim_id=claim_id,
            action=ReviewAction.APPROVE,
            security_context=admin_context,
        )
    assert exc_info.value.code == "ADMIN_ZERO_EPISTEMIC_AUTHORITY"


@pytest.mark.asyncio
async def test_learner_cannot_approve_claim(
    review_service: ReviewService,
    claim_id: uuid.UUID,
    learner_context: SecurityContext,
) -> None:
    """Learners possess zero approval authority (PolicyService authoritative check)."""
    with pytest.raises(AuthorizationError) as exc_info:
        await review_service.submit_claim_review(
            claim_id=claim_id,
            action=ReviewAction.APPROVE,
            security_context=learner_context,
        )
    assert exc_info.value.code == "LEARNER_CANNOT_APPROVE_CLAIM"


@pytest.mark.asyncio
async def test_review_fails_when_supporting_media_consent_is_revoked(
    review_service: ReviewService,
    claim_id: uuid.UUID,
    artisan_context: SecurityContext,
    mock_evidence_repo: MagicMock,
    mock_consent_repo: MagicMock,
    active_consent_deed: ConsentDeed,
) -> None:
    """Canonical promotion fails closed with CONSENT_REVOKED if supporting media consent is revoked."""
    from app.domain.evidence import ClaimEvidenceAnchor

    media_id = uuid.uuid4()
    anchor = ClaimEvidenceAnchor(
        id=uuid.uuid4(),
        claim_id=claim_id,
        master_media_id=media_id,
        keyframe_id=uuid.uuid4(),
        confidence_score=0.95,
    )
    mock_evidence_repo.list_anchors_for_claim = AsyncMock(return_value=[anchor])

    revoked_deed = active_consent_deed.revoke()
    mock_consent_repo.list_deeds_for_media = AsyncMock(return_value=[revoked_deed])

    with pytest.raises(AuthorizationError) as exc_info:
        await review_service.submit_claim_review(
            claim_id=claim_id,
            action=ReviewAction.APPROVE,
            security_context=artisan_context,
        )
    assert exc_info.value.code == "CONSENT_REVOKED"


@pytest.mark.asyncio
async def test_review_fails_when_supporting_media_consent_is_missing(
    review_service: ReviewService,
    claim_id: uuid.UUID,
    artisan_context: SecurityContext,
    mock_evidence_repo: MagicMock,
    mock_consent_repo: MagicMock,
) -> None:
    """Canonical promotion fails closed with CONSENT_REQUIRED if supporting media has no consent deed."""
    from app.domain.evidence import ClaimEvidenceAnchor

    media_id = uuid.uuid4()
    anchor = ClaimEvidenceAnchor(
        id=uuid.uuid4(),
        claim_id=claim_id,
        master_media_id=media_id,
        keyframe_id=uuid.uuid4(),
        confidence_score=0.95,
    )
    mock_evidence_repo.list_anchors_for_claim = AsyncMock(return_value=[anchor])
    mock_consent_repo.list_deeds_for_media = AsyncMock(return_value=[])
    mock_consent_repo.list_all_deeds_for_artisan = AsyncMock(return_value=[])

    with pytest.raises(AuthorizationError) as exc_info:
        await review_service.submit_claim_review(
            claim_id=claim_id,
            action=ReviewAction.APPROVE,
            security_context=artisan_context,
        )
    assert exc_info.value.code == "CONSENT_REQUIRED"


@pytest.mark.asyncio
async def test_foreign_artisan_cannot_approve_other_artisan_claim(
    review_service: ReviewService,
    claim_id: uuid.UUID,
    mock_craft_repo: MagicMock,
    tradition_id: uuid.UUID,
) -> None:
    """Artisan from a different workshop cannot approve claims created by another artisan."""
    foreign_artisan_user_id = uuid.uuid4()
    foreign_artisan_profile = ArtisanProfile(
        id=uuid.uuid4(),  # Different ID from claim.artisan_id
        tradition_id=tradition_id,
        user_id=foreign_artisan_user_id,
        full_name="Foreign Artisan",
        workshop_name="Another Workshop",
    )
    mock_craft_repo.get_artisan_by_user_id = AsyncMock(return_value=foreign_artisan_profile)

    foreign_ctx = SecurityContext(
        user_id=foreign_artisan_user_id,
        email="foreign@thanjavur.in",
        username="foreign_master",
        role=UserRole.ARTISAN,
        scopes=["PUBLIC"],
    )

    with pytest.raises(AuthorizationError) as exc_info:
        await review_service.submit_claim_review(
            claim_id=claim_id,
            action=ReviewAction.APPROVE,
            security_context=foreign_ctx,
        )
    assert exc_info.value.code == "ARTISAN_OWNERSHIP_MISMATCH"


# =============================================================================
# 2. Curatorial Verification & Triage Tests
# =============================================================================


@pytest.mark.asyncio
async def test_curator_verifies_candidate_without_canonical_promotion(
    review_service: ReviewService,
    claim_id: uuid.UUID,
    curator_context: SecurityContext,
    mock_claim_repo: MagicMock,
    mock_audit_repo: MagicMock,
) -> None:
    """Curator can verify a candidate claim, transitioning it to CURATOR_VERIFIED without canonical promotion."""
    result = await review_service.submit_claim_review(
        claim_id=claim_id,
        action=ReviewAction.VERIFY,
        security_context=curator_context,
        commentary="Field observation confirms material usage.",
    )

    assert result.status == ClaimStatus.CURATOR_VERIFIED
    assert result.action == "VERIFY"
    assert result.is_canonical is False
    assert result.reviewer_role == "CURATOR"

    mock_claim_repo.update_claim_status.assert_awaited_once_with(
        claim_id, ClaimStatus.CURATOR_VERIFIED
    )
    # Crucial: Curatorial verification DOES NOT promote version to approved
    mock_claim_repo.promote_version_to_approved.assert_not_called()
    mock_audit_repo.record_review_event.assert_awaited_once()


@pytest.mark.asyncio
async def test_flag_for_attention_leaves_status_unchanged(
    review_service: ReviewService,
    claim_id: uuid.UUID,
    curator_context: SecurityContext,
    mock_claim_repo: MagicMock,
    mock_audit_repo: MagicMock,
) -> None:
    """Flagging for attention records commentary without altering claim lifecycle state."""
    result = await review_service.submit_claim_review(
        claim_id=claim_id,
        action=ReviewAction.FLAG_FOR_ATTENTION,
        security_context=curator_context,
        commentary="Please clarify wax layer thickness.",
    )

    assert result.status == ClaimStatus.CANDIDATE
    assert result.action == "FLAG_FOR_ATTENTION"
    assert result.is_canonical is False

    mock_claim_repo.update_claim_status.assert_not_called()
    mock_audit_repo.record_review_event.assert_awaited_once()


# =============================================================================
# 3. Artisan Correction Workflow Tests
# =============================================================================


@pytest.mark.asyncio
async def test_artisan_corrects_and_promotes_claim(
    review_service: ReviewService,
    claim_id: uuid.UUID,
    artisan_context: SecurityContext,
    mock_claim_repo: MagicMock,
    mock_audit_repo: MagicMock,
) -> None:
    """Artisan provides corrected wording, creating a new immutable version and promoting to canonical."""
    result = await review_service.submit_claim_review(
        claim_id=claim_id,
        action=ReviewAction.CORRECT,
        security_context=artisan_context,
        corrected_assertion="Wax mold must be heated to exactly 85 degrees Celsius.",
        corrected_normalized_en="Wax mold must be heated to exactly 85 degrees Celsius.",
        commentary="Corrected temperature threshold.",
    )

    assert result.status == ClaimStatus.ARTISAN_APPROVED
    assert result.action == "CORRECT"
    assert result.is_canonical is True
    assert result.version_number == 2

    mock_claim_repo.update_claim_assertion.assert_awaited_once_with(
        claim_id,
        "Wax mold must be heated to exactly 85 degrees Celsius.",
        "Wax mold must be heated to exactly 85 degrees Celsius.",
    )
    mock_claim_repo.create_corrected_version.assert_awaited_once()
    mock_audit_repo.record_review_event.assert_awaited_once()


@pytest.mark.asyncio
async def test_artisan_correction_missing_payload_fails(
    review_service: ReviewService,
    claim_id: uuid.UUID,
    artisan_context: SecurityContext,
) -> None:
    """Correct action without corrected assertion text raises ValidationError."""
    with pytest.raises(ValidationError) as exc_info:
        await review_service.submit_claim_review(
            claim_id=claim_id,
            action=ReviewAction.CORRECT,
            security_context=artisan_context,
            corrected_assertion="   ",  # whitespace only
        )
    assert exc_info.value.code == "INVALID_CORRECTION_PAYLOAD"


# =============================================================================
# 4. Rejection and Negative Sample Preservation Tests
# =============================================================================


@pytest.mark.asyncio
async def test_artisan_rejects_claim_preserves_negative_sample(
    review_service: ReviewService,
    claim_id: uuid.UUID,
    artisan_context: SecurityContext,
    mock_claim_repo: MagicMock,
    mock_audit_repo: MagicMock,
) -> None:
    """Rejection marks claim as REJECTED, demotes version, but retains record for benchmarks."""
    result = await review_service.submit_claim_review(
        claim_id=claim_id,
        action=ReviewAction.REJECT,
        security_context=artisan_context,
        commentary="Technique is inaccurate for this lineage.",
    )

    assert result.status == ClaimStatus.REJECTED
    assert result.action == "REJECT"
    assert result.is_canonical is False

    mock_claim_repo.update_claim_status.assert_awaited_once_with(claim_id, ClaimStatus.REJECTED)
    mock_claim_repo.demote_approved_version.assert_awaited_once()
    mock_audit_repo.record_review_event.assert_awaited_once()


@pytest.mark.asyncio
async def test_re_review_of_rejected_claim_raises_conflict(
    review_service: ReviewService,
    claim_id: uuid.UUID,
    candidate_claim: KnowledgeClaim,
    artisan_context: SecurityContext,
    mock_claim_repo: MagicMock,
) -> None:
    """Attempting to approve or reject an already-rejected claim raises ConflictError."""
    mock_claim_repo.get_claim = AsyncMock(
        return_value=candidate_claim.model_copy(update={"status": ClaimStatus.REJECTED})
    )

    with pytest.raises(ConflictError) as exc_info:
        await review_service.submit_claim_review(
            claim_id=claim_id,
            action=ReviewAction.APPROVE,
            security_context=artisan_context,
        )
    assert exc_info.value.code == "CLAIM_ALREADY_REJECTED"


# =============================================================================
# 5. Consent Enforcement Tests
# =============================================================================


@pytest.mark.asyncio
async def test_approval_fails_closed_when_consent_revoked(
    review_service: ReviewService,
    claim_id: uuid.UUID,
    artisan_profile_id: uuid.UUID,
    artisan_context: SecurityContext,
    mock_consent_repo: MagicMock,
) -> None:
    """Artisan approval fails closed if their consent deed has been revoked."""
    revoked_deed = ConsentDeed(
        id=uuid.uuid4(),
        artisan_id=artisan_profile_id,
        access_scope=AccessScope.PUBLIC,
        usage_rights=UsageRights.EDUCATIONAL_NON_COMMERCIAL,
        allows_ai_processing=True,
        allows_evaluation_use=True,
        is_revoked=True,
        revoked_at=datetime.now(UTC),
    )
    mock_consent_repo.list_all_deeds_for_artisan = AsyncMock(return_value=[revoked_deed])

    with pytest.raises(AuthorizationError) as exc_info:
        await review_service.submit_claim_review(
            claim_id=claim_id,
            action=ReviewAction.APPROVE,
            security_context=artisan_context,
        )
    assert exc_info.value.code == "CONSENT_REVOKED"


@pytest.mark.asyncio
async def test_approval_fails_closed_when_no_consent_exists(
    review_service: ReviewService,
    claim_id: uuid.UUID,
    artisan_context: SecurityContext,
    mock_consent_repo: MagicMock,
) -> None:
    """Missing consent deeds strictly block canonical claim promotion."""
    mock_consent_repo.list_all_deeds_for_artisan = AsyncMock(return_value=[])

    with pytest.raises(AuthorizationError) as exc_info:
        await review_service.submit_claim_review(
            claim_id=claim_id,
            action=ReviewAction.APPROVE,
            security_context=artisan_context,
        )
    assert exc_info.value.code == "CONSENT_REQUIRED"


# =============================================================================
# 6. Detail Retrieval & Candidate Listing Tests
# =============================================================================


@pytest.mark.asyncio
async def test_get_claim_detail_with_anchors_and_history(
    review_service: ReviewService,
    claim_id: uuid.UUID,
    artisan_context: SecurityContext,
    candidate_claim: KnowledgeClaim,
    mock_evidence_repo: MagicMock,
    mock_audit_repo: MagicMock,
) -> None:
    """Retrieves full claim detail with evidence anchors and audit trail."""
    mock_evidence_repo.list_anchors_for_claim = AsyncMock(
        return_value=[
            ClaimEvidenceAnchor(
                id=uuid.uuid4(),
                claim_id=claim_id,
                master_media_id=uuid.uuid4(),
                keyframe_id=uuid.uuid4(),
                confidence_score=0.95,
            )
        ]
    )
    mock_audit_repo.list_review_events_for_claim = AsyncMock(
        return_value=[
            ReviewEvent(
                id=uuid.uuid4(),
                claim_id=claim_id,
                reviewer_id=artisan_context.user_id,
                reviewer_role="ARTISAN",
                action="APPROVE",
                previous_status="CANDIDATE",
                new_status="ARTISAN_APPROVED",
            )
        ]
    )

    detail = await review_service.get_claim_detail(
        claim_id=claim_id,
        security_context=artisan_context,
    )

    assert detail.claim.id == claim_id
    assert len(detail.versions) == 1
    assert len(detail.evidence_anchors) == 1
    assert len(detail.review_events) == 1


@pytest.mark.asyncio
async def test_learner_cannot_view_unapproved_draft_claim(
    review_service: ReviewService,
    claim_id: uuid.UUID,
    learner_context: SecurityContext,
) -> None:
    """Learners are barred from viewing unapproved candidate drafts (VIEW_CLAIM policy)."""
    with pytest.raises(AuthorizationError) as exc_info:
        await review_service.get_claim_detail(
            claim_id=claim_id,
            security_context=learner_context,
        )
    assert exc_info.value.code == "LEARNER_CANNOT_VIEW_CANDIDATE"


@pytest.mark.asyncio
async def test_list_candidates_restricted_to_artisan_and_curator(
    review_service: ReviewService,
    learner_context: SecurityContext,
    curator_context: SecurityContext,
    artisan_context: SecurityContext,
    mock_claim_repo: MagicMock,
) -> None:
    """Learners cannot list candidate claims; artisans and curators can."""
    with pytest.raises(AuthorizationError):
        await review_service.list_candidates(security_context=learner_context)

    # Curator succeeds
    curator_claims = await review_service.list_candidates(security_context=curator_context)
    assert len(curator_claims) == 1

    # Artisan succeeds
    artisan_claims = await review_service.list_candidates(security_context=artisan_context)
    assert len(artisan_claims) == 1


@pytest.mark.asyncio
async def test_review_nonexistent_claim_raises_not_found(
    review_service: ReviewService,
    artisan_context: SecurityContext,
    mock_claim_repo: MagicMock,
) -> None:
    """Submitting review for non-existent claim raises NotFoundError."""
    mock_claim_repo.get_claim = AsyncMock(return_value=None)
    with pytest.raises(NotFoundError) as exc_info:
        await review_service.submit_claim_review(
            claim_id=uuid.uuid4(),
            action=ReviewAction.APPROVE,
            security_context=artisan_context,
        )
    assert exc_info.value.code == "CLAIM_NOT_FOUND"


@pytest.mark.asyncio
async def test_review_service_audit_notification_emitted_only_after_commit(
    review_service: ReviewService,
    claim_id: uuid.UUID,
    artisan_context: SecurityContext,
    mock_audit_repo: MagicMock,
) -> None:
    """Audit notification is emitted only after authoritative session commit, never on rollback."""
    import asyncio

    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    from app.core.audit import audit_broadcaster

    engine = create_engine("sqlite:///:memory:")
    session = Session(bind=engine)
    mock_audit_repo._session = session

    queue = await audit_broadcaster.register_subscriber()

    try:
        # 1. Submit review within uncommitted transaction
        result = await review_service.submit_claim_review(
            claim_id=claim_id,
            action=ReviewAction.APPROVE,
            security_context=artisan_context,
        )
        assert result.action == "APPROVE"

        # 2. Before commit: broadcaster queue must be empty
        assert queue.empty(), "Audit broadcast leaked before authoritative transaction commit"

        # 3. Simulate rollback: event must be dropped
        session.rollback()
        await asyncio.sleep(0.02)
        assert queue.empty(), "Audit broadcast emitted despite transaction rollback"

        # 4. Now perform a new review in a committing transaction
        await review_service.submit_claim_review(
            claim_id=claim_id,
            action=ReviewAction.APPROVE,
            security_context=artisan_context,
        )
        assert queue.empty()

        # 5. Authoritative transaction commits
        session.commit()
        await asyncio.sleep(0.02)

        # 6. Notification received exactly once
        assert not queue.empty(), "Audit broadcast failed to emit after authoritative commit"
        emitted = queue.get_nowait()
        assert emitted.action_type == "CLAIM_REVIEW_APPROVE"
        assert queue.empty(), "Audit notification duplicated"
    finally:
        await audit_broadcaster.unregister_subscriber(queue)
        session.close()
