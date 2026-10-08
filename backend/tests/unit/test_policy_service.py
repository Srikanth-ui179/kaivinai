"""Comprehensive unit tests for Contextual Authorization and Policy Engine (Stage 10).

Validates the contextual authorization implementation strategy evaluating independent policy dimensions,
Separation of Duties (SoD), Artisan Epistemic Sovereignty, Access Rights vs. Usage Rights distinction,
and the Phase 5 Early Retrieval Eligibility Gate.
"""

import uuid
from datetime import UTC, datetime

import pytest

from app.core.errors import AuthorizationError
from app.domain.claims import ClaimStatus, ClaimType, KnowledgeClaim
from app.domain.consent import AccessScope, ConsentDeed, UsageRights
from app.domain.identity import SecurityContext, UserRole
from app.services.policy_service import PolicyAction, PolicyDecision, PolicyService


@pytest.fixture
def policy_service() -> PolicyService:
    return PolicyService()


@pytest.fixture
def artisan_id() -> uuid.UUID:
    return uuid.uuid4()


@pytest.fixture
def other_artisan_id() -> uuid.UUID:
    return uuid.uuid4()


@pytest.fixture
def approved_claim(artisan_id: uuid.UUID) -> KnowledgeClaim:
    return KnowledgeClaim(
        id=uuid.uuid4(),
        lineage_id=uuid.uuid4(),
        artisan_id=artisan_id,
        tradition_id=uuid.uuid4(),
        claim_type=ClaimType.TECHNIQUE,
        assertion_original="இயற்கை சாயம் தயாரிக்கும் முறை",
        assertion_normalized_en="Natural dye preparation method",
        status=ClaimStatus.ARTISAN_APPROVED,
    )


@pytest.fixture
def candidate_claim(artisan_id: uuid.UUID) -> KnowledgeClaim:
    return KnowledgeClaim(
        id=uuid.uuid4(),
        lineage_id=uuid.uuid4(),
        artisan_id=artisan_id,
        tradition_id=uuid.uuid4(),
        claim_type=ClaimType.TECHNIQUE,
        assertion_original="சோதனை முறை",
        assertion_normalized_en="Experimental method",
        status=ClaimStatus.CANDIDATE,
    )


@pytest.fixture
def public_consent_deed(artisan_id: uuid.UUID, approved_claim: KnowledgeClaim) -> ConsentDeed:
    return ConsentDeed(
        id=uuid.uuid4(),
        artisan_id=artisan_id,
        claim_id=approved_claim.id,
        access_scope=AccessScope.PUBLIC,
        usage_rights=UsageRights.EDUCATIONAL_NON_COMMERCIAL,
        allows_ai_processing=False,
        allows_evaluation_use=False,
    )


def test_inactive_account_fails_closed(policy_service: PolicyService) -> None:
    """Stage 1: Inactive user accounts fail closed across all operations."""
    context = SecurityContext(
        user_id=uuid.uuid4(),
        email="inactive@artisan.in",
        username="inactive_user",
        role=UserRole.ARTISAN,
        is_active=False,
    )
    decision = policy_service.evaluate_contextual_policy(
        context=context,
        action=PolicyAction.VIEW_CLAIM,
    )
    assert decision.allowed is False
    assert decision.code == "ACCOUNT_INACTIVE"


def test_learner_permissions_and_boundaries(
    policy_service: PolicyService,
    approved_claim: KnowledgeClaim,
    candidate_claim: KnowledgeClaim,
    public_consent_deed: ConsentDeed,
) -> None:
    """Learners can view public approved claims, but cannot approve, mutate, or view drafts."""
    learner_context = SecurityContext(
        user_id=uuid.uuid4(),
        email="learner@craft.in",
        username="learner_1",
        role=UserRole.LEARNER,
        scopes=["PUBLIC"],
    )

    # 1. Learner viewing approved public claim -> ALLOWED
    dec = policy_service.evaluate_contextual_policy(
        context=learner_context,
        action=PolicyAction.VIEW_CLAIM,
        claim=approved_claim,
        consent=public_consent_deed,
    )
    assert dec.allowed is True
    assert dec.code == "ALLOWED"

    # 2. Learner viewing candidate draft -> FORBIDDEN
    dec = policy_service.evaluate_contextual_policy(
        context=learner_context,
        action=PolicyAction.VIEW_CLAIM,
        claim=candidate_claim,
        consent=public_consent_deed,
    )
    assert dec.allowed is False
    assert dec.code == "LEARNER_CANNOT_VIEW_CANDIDATE"

    # 3. Learner attempting claim approval -> FORBIDDEN
    dec = policy_service.evaluate_contextual_policy(
        context=learner_context,
        action=PolicyAction.APPROVE_CLAIM,
        claim=candidate_claim,
    )
    assert dec.allowed is False
    assert dec.code == "LEARNER_CANNOT_APPROVE_CLAIM"

    # 4. Learner attempting consent mutation -> FORBIDDEN
    dec = policy_service.evaluate_contextual_policy(
        context=learner_context,
        action=PolicyAction.MUTATE_CONSENT,
        consent=public_consent_deed,
    )
    assert dec.allowed is False
    assert dec.code == "FORBIDDEN_ROLE"

    # 5. Learner attempting access to restricted community claim without scope -> FORBIDDEN
    restricted_deed = public_consent_deed.model_copy(
        update={"access_scope": AccessScope.RESTRICTED_COMMUNITY}
    )
    dec = policy_service.evaluate_contextual_policy(
        context=learner_context,
        action=PolicyAction.VIEW_CLAIM,
        claim=approved_claim,
        consent=restricted_deed,
    )
    assert dec.allowed is False
    assert dec.code == "INSUFFICIENT_ACCESS_SCOPE"

    # 6. Learner with explicit community scope -> ALLOWED
    community_learner = learner_context.model_copy(
        update={"scopes": ["PUBLIC", "RESTRICTED_COMMUNITY"]}
    )
    dec = policy_service.evaluate_contextual_policy(
        context=community_learner,
        action=PolicyAction.VIEW_CLAIM,
        claim=approved_claim,
        consent=restricted_deed,
    )
    assert dec.allowed is True


def test_artisan_authority_and_ownership_invariants(
    policy_service: PolicyService,
    artisan_id: uuid.UUID,
    other_artisan_id: uuid.UUID,
    candidate_claim: KnowledgeClaim,
    public_consent_deed: ConsentDeed,
) -> None:
    """Artisans can only approve claims and mutate consent deeds within their own lineage."""
    artisan_context = SecurityContext(
        user_id=uuid.uuid4(),
        email="artisan@master.in",
        username="master_artisan",
        role=UserRole.ARTISAN,
        scopes=["PUBLIC"],
    )

    # 1. Owning artisan approving own candidate claim -> ALLOWED
    dec = policy_service.evaluate_contextual_policy(
        context=artisan_context,
        action=PolicyAction.APPROVE_CLAIM,
        claim=candidate_claim,
        caller_artisan_id=artisan_id,
    )
    assert dec.allowed is True
    assert dec.code == "ALLOWED"

    # 2. Foreign artisan attempting to approve other artisan's claim -> FORBIDDEN
    dec = policy_service.evaluate_contextual_policy(
        context=artisan_context,
        action=PolicyAction.APPROVE_CLAIM,
        claim=candidate_claim,
        caller_artisan_id=other_artisan_id,
    )
    assert dec.allowed is False
    assert dec.code == "ARTISAN_OWNERSHIP_MISMATCH"

    # 3. Owning artisan mutating own consent deed -> ALLOWED
    dec = policy_service.evaluate_contextual_policy(
        context=artisan_context,
        action=PolicyAction.MUTATE_CONSENT,
        consent=public_consent_deed,
        caller_artisan_id=artisan_id,
    )
    assert dec.allowed is True

    # 4. Foreign artisan attempting to mutate other artisan's consent deed -> FORBIDDEN
    dec = policy_service.evaluate_contextual_policy(
        context=artisan_context,
        action=PolicyAction.MUTATE_CONSENT,
        consent=public_consent_deed,
        caller_artisan_id=other_artisan_id,
    )
    assert dec.allowed is False
    assert dec.code == "CONSENT_OWNERSHIP_MISMATCH"

    # 5. Owning artisan viewing own candidate draft -> ALLOWED
    dec = policy_service.evaluate_contextual_policy(
        context=artisan_context,
        action=PolicyAction.VIEW_CLAIM,
        claim=candidate_claim,
        caller_artisan_id=artisan_id,
    )
    assert dec.allowed is True

    # 6. Foreign artisan viewing candidate draft of another artisan -> FORBIDDEN
    dec = policy_service.evaluate_contextual_policy(
        context=artisan_context,
        action=PolicyAction.VIEW_CLAIM,
        claim=candidate_claim,
        caller_artisan_id=other_artisan_id,
    )
    assert dec.allowed is False
    assert dec.code == "ARTISAN_CANDIDATE_ACCESS_RESTRICTED"


def test_curator_epistemic_boundaries_and_separation_of_duties(
    policy_service: PolicyService,
    candidate_claim: KnowledgeClaim,
    public_consent_deed: ConsentDeed,
) -> None:
    """Curators can triage and view drafts, but CANNOT approve claims or mutate consent."""
    curator_context = SecurityContext(
        user_id=uuid.uuid4(),
        email="curator@museum.org",
        username="curator_lead",
        role=UserRole.CURATOR,
        scopes=["PUBLIC"],
    )

    # 1. Curator triaging candidate claim -> ALLOWED
    dec = policy_service.evaluate_contextual_policy(
        context=curator_context,
        action=PolicyAction.TRIAGE_CLAIM,
        claim=candidate_claim,
    )
    assert dec.allowed is True

    # 2. Curator viewing candidate draft for triage -> ALLOWED
    dec = policy_service.evaluate_contextual_policy(
        context=curator_context,
        action=PolicyAction.VIEW_CLAIM,
        claim=candidate_claim,
    )
    assert dec.allowed is True

    # 3. Curator attempting canonical claim approval -> FORBIDDEN (SoD violation)
    dec = policy_service.evaluate_contextual_policy(
        context=curator_context,
        action=PolicyAction.APPROVE_CLAIM,
        claim=candidate_claim,
    )
    assert dec.allowed is False
    assert dec.code == "CURATOR_CANNOT_APPROVE_CLAIM"

    # 4. Curator attempting consent deed mutation -> FORBIDDEN
    dec = policy_service.evaluate_contextual_policy(
        context=curator_context,
        action=PolicyAction.MUTATE_CONSENT,
        consent=public_consent_deed,
    )
    assert dec.allowed is False
    assert dec.code == "FORBIDDEN_ROLE"


def test_admin_zero_epistemic_authority(
    policy_service: PolicyService,
    candidate_claim: KnowledgeClaim,
    public_consent_deed: ConsentDeed,
) -> None:
    """Platform administrators possess ZERO craft authority and cannot approve claims or view secrets."""
    admin_context = SecurityContext(
        user_id=uuid.uuid4(),
        email="admin@platform.in",
        username="sysadmin",
        role=UserRole.ADMIN,
        scopes=["PUBLIC"],
    )

    # 1. Admin executing system administration -> ALLOWED
    dec = policy_service.evaluate_contextual_policy(
        context=admin_context,
        action=PolicyAction.SYSTEM_ADMIN,
    )
    assert dec.allowed is True

    # 2. Admin attempting canonical claim approval -> FORBIDDEN (zero epistemic authority)
    dec = policy_service.evaluate_contextual_policy(
        context=admin_context,
        action=PolicyAction.APPROVE_CLAIM,
        claim=candidate_claim,
    )
    assert dec.allowed is False
    assert dec.code == "ADMIN_ZERO_EPISTEMIC_AUTHORITY"

    # 3. Admin attempting consent mutation -> FORBIDDEN
    dec = policy_service.evaluate_contextual_policy(
        context=admin_context,
        action=PolicyAction.MUTATE_CONSENT,
        consent=public_consent_deed,
    )
    assert dec.allowed is False
    assert dec.code == "FORBIDDEN_ROLE"

    # 4. Admin attempting to view candidate draft -> FORBIDDEN
    dec = policy_service.evaluate_contextual_policy(
        context=admin_context,
        action=PolicyAction.VIEW_CLAIM,
        claim=candidate_claim,
    )
    assert dec.allowed is False
    assert dec.code == "ADMIN_ZERO_EPISTEMIC_AUTHORITY"


def test_consent_revocation_fail_closed_invariant(
    policy_service: PolicyService,
    artisan_id: uuid.UUID,
    approved_claim: KnowledgeClaim,
    public_consent_deed: ConsentDeed,
) -> None:
    """Revoked consent deed immediately blocks viewing and processing for all authenticated callers."""
    learner_context = SecurityContext(
        user_id=uuid.uuid4(),
        email="learner@test.com",
        username="learner_user",
        role=UserRole.LEARNER,
        scopes=["PUBLIC"],
    )

    # 1. Active unrevoked deed allows viewing
    dec = policy_service.evaluate_contextual_policy(
        context=learner_context,
        action=PolicyAction.VIEW_CLAIM,
        claim=approved_claim,
        consent=public_consent_deed,
    )
    assert dec.allowed is True

    # 2. Revoked deed blocks viewing fail-closed
    revoked_deed = public_consent_deed.revoke(at_time=datetime.now(UTC))
    dec = policy_service.evaluate_contextual_policy(
        context=learner_context,
        action=PolicyAction.VIEW_CLAIM,
        claim=approved_claim,
        consent=revoked_deed,
    )
    assert dec.allowed is False
    assert dec.code == "CONSENT_REVOKED"

    # 3. Authenticated curator also blocked on revoked content
    curator_context = SecurityContext(
        user_id=uuid.uuid4(),
        email="curator@test.com",
        username="curator_user",
        role=UserRole.CURATOR,
        scopes=["PUBLIC"],
    )
    dec = policy_service.evaluate_contextual_policy(
        context=curator_context,
        action=PolicyAction.VIEW_CLAIM,
        claim=approved_claim,
        consent=revoked_deed,
    )
    assert dec.allowed is False
    assert dec.code == "CONSENT_REVOKED"

    # 4. Owning artisan can view their own revoked deed governance metadata
    artisan_context = SecurityContext(
        user_id=uuid.uuid4(),
        email="artisan@test.com",
        username="artisan_owner",
        role=UserRole.ARTISAN,
        scopes=["PUBLIC"],
    )
    dec = policy_service.evaluate_contextual_policy(
        context=artisan_context,
        action=PolicyAction.VIEW_CONSENT,
        consent=revoked_deed,
        caller_artisan_id=artisan_id,
    )
    assert dec.allowed is True


def test_access_rights_vs_usage_rights_separation(
    policy_service: PolicyService,
    artisan_id: uuid.UUID,
    approved_claim: KnowledgeClaim,
    public_consent_deed: ConsentDeed,
) -> None:
    """Access Rights != Usage Rights: Viewing rights do NOT confer AI processing or evaluation rights."""
    user_context = SecurityContext(
        user_id=uuid.uuid4(),
        email="viewer@test.com",
        username="viewer_user",
        role=UserRole.LEARNER,
        scopes=["PUBLIC"],
    )

    # 1. User has viewing access to public claim
    dec = policy_service.evaluate_contextual_policy(
        context=user_context,
        action=PolicyAction.VIEW_CLAIM,
        claim=approved_claim,
        consent=public_consent_deed,
    )
    assert dec.allowed is True

    # 2. AI Processing is FORBIDDEN when allows_ai_processing is False (default)
    dec = policy_service.evaluate_contextual_policy(
        context=user_context,
        action=PolicyAction.PROCESS_AI,
        claim=approved_claim,
        consent=public_consent_deed,
    )
    assert dec.allowed is False
    assert dec.code == "AI_PROCESSING_NOT_PERMITTED"

    # 3. AI Processing is ALLOWED when explicit consent deed enables it
    ai_permitted_deed = public_consent_deed.model_copy(update={"allows_ai_processing": True})
    dec = policy_service.evaluate_contextual_policy(
        context=user_context,
        action=PolicyAction.PROCESS_AI,
        claim=approved_claim,
        consent=ai_permitted_deed,
    )
    assert dec.allowed is True

    # 4. Revocation overrides explicit AI consent immediately
    revoked_ai_deed = ai_permitted_deed.revoke(at_time=datetime.now(UTC))
    dec = policy_service.evaluate_contextual_policy(
        context=user_context,
        action=PolicyAction.PROCESS_AI,
        claim=approved_claim,
        consent=revoked_ai_deed,
    )
    assert dec.allowed is False
    assert dec.code == "CONSENT_REVOKED"

    # 5. Evaluation use is FORBIDDEN when allows_evaluation_use is False
    dec = policy_service.evaluate_contextual_policy(
        context=user_context,
        action=PolicyAction.EVALUATION_USE,
        claim=approved_claim,
        consent=public_consent_deed,
    )
    assert dec.allowed is False
    assert dec.code == "EVALUATION_USE_NOT_PERMITTED"

    # 6. Evaluation use is ALLOWED when explicit consent deed enables it
    eval_permitted_deed = public_consent_deed.model_copy(update={"allows_evaluation_use": True})
    dec = policy_service.evaluate_contextual_policy(
        context=user_context,
        action=PolicyAction.EVALUATION_USE,
        claim=approved_claim,
        consent=eval_permitted_deed,
    )
    assert dec.allowed is True


def test_retrieval_early_eligibility_gate(
    policy_service: PolicyService,
    approved_claim: KnowledgeClaim,
    candidate_claim: KnowledgeClaim,
    public_consent_deed: ConsentDeed,
) -> None:
    """Validate Phase 5 Early Retrieval Eligibility Gate across all five invariants."""
    # 1. Normal state: all 5 conditions satisfied -> RETRIEVAL_ELIGIBLE
    dec = policy_service.evaluate_retrieval_eligibility(
        claim=approved_claim,
        consent=public_consent_deed,
        caller_scopes=["PUBLIC"],
        is_current_approved_version=True,
        has_evidence_anchor=True,
    )
    assert dec.allowed is True
    assert dec.code == "RETRIEVAL_ELIGIBLE"

    # 2. Invariant 1 failure: Candidate claim cannot enter retrieval
    dec = policy_service.evaluate_retrieval_eligibility(
        claim=candidate_claim,
        consent=public_consent_deed,
        caller_scopes=["PUBLIC"],
        is_current_approved_version=True,
        has_evidence_anchor=True,
    )
    assert dec.allowed is False
    assert dec.code == "CLAIM_NOT_CANONICAL"

    # 3. Invariant 2 failure: Draft or non-approved version fails gate
    dec = policy_service.evaluate_retrieval_eligibility(
        claim=approved_claim,
        consent=public_consent_deed,
        caller_scopes=["PUBLIC"],
        is_current_approved_version=False,
        has_evidence_anchor=True,
    )
    assert dec.allowed is False
    assert dec.code == "NOT_CURRENT_APPROVED_VERSION"

    # 4. Invariant 3 failure: Missing or revoked consent fails gate
    dec = policy_service.evaluate_retrieval_eligibility(
        claim=approved_claim,
        consent=None,
        caller_scopes=["PUBLIC"],
        is_current_approved_version=True,
        has_evidence_anchor=True,
    )
    assert dec.allowed is False
    assert dec.code == "MISSING_CONSENT_DEED"

    revoked_deed = public_consent_deed.revoke(at_time=datetime.now(UTC))
    dec = policy_service.evaluate_retrieval_eligibility(
        claim=approved_claim,
        consent=revoked_deed,
        caller_scopes=["PUBLIC"],
        is_current_approved_version=True,
        has_evidence_anchor=True,
    )
    assert dec.allowed is False
    assert dec.code == "CONSENT_REVOKED"

    # 5. Invariant 4 failure: Scope mismatch fails gate
    restricted_deed = public_consent_deed.model_copy(
        update={"access_scope": AccessScope.RESEARCH_ONLY}
    )
    dec = policy_service.evaluate_retrieval_eligibility(
        claim=approved_claim,
        consent=restricted_deed,
        caller_scopes=["PUBLIC"],  # lacks RESEARCH_ONLY
        is_current_approved_version=True,
        has_evidence_anchor=True,
    )
    assert dec.allowed is False
    assert dec.code == "INSUFFICIENT_ACCESS_SCOPE"

    # 6. Invariant 5 failure: Missing relational evidence anchor link fails gate
    dec = policy_service.evaluate_retrieval_eligibility(
        claim=approved_claim,
        consent=public_consent_deed,
        caller_scopes=["PUBLIC"],
        is_current_approved_version=True,
        has_evidence_anchor=False,
    )
    assert dec.allowed is False
    assert dec.code == "MISSING_EVIDENCE_ANCHOR"


def test_policy_decision_raise_if_denied() -> None:
    """PolicyDecision.raise_if_denied raises AuthorizationError on denied decisions and succeeds on allowed."""
    allowed_decision = PolicyDecision(
        allowed=True,
        code="ALLOWED",
        reason="Operation permitted",
    )
    # Should not raise
    allowed_decision.raise_if_denied()

    denied_decision = PolicyDecision(
        allowed=False,
        code="CURATOR_CANNOT_APPROVE_CLAIM",
        reason="Curator cannot approve claims",
    )
    with pytest.raises(AuthorizationError) as exc_info:
        denied_decision.raise_if_denied()
    assert exc_info.value.code == "CURATOR_CANNOT_APPROVE_CLAIM"
    assert exc_info.value.http_status == 403


def test_public_scope_never_acts_as_authorization_bypass(
    policy_service: PolicyService,
    artisan_id: uuid.UUID,
    approved_claim: KnowledgeClaim,
    candidate_claim: KnowledgeClaim,
    public_consent_deed: ConsentDeed,
) -> None:
    """Verify that PUBLIC access scope strictly permits viewing and NEVER acts as an authorization bypass."""
    learner_ctx = SecurityContext(
        user_id=uuid.uuid4(),
        email="learner@test.com",
        username="learner_user",
        role=UserRole.LEARNER,
        scopes=["PUBLIC"],
    )

    # 1. Viewing approved public claim is allowed
    assert (
        policy_service.evaluate_contextual_policy(
            context=learner_ctx,
            action=PolicyAction.VIEW_CLAIM,
            claim=approved_claim,
            consent=public_consent_deed,
        ).allowed
        is True
    )

    # 2. PUBLIC scope does NOT confer claim approval authority
    dec = policy_service.evaluate_contextual_policy(
        context=learner_ctx,
        action=PolicyAction.APPROVE_CLAIM,
        claim=approved_claim,
        consent=public_consent_deed,
    )
    assert dec.allowed is False
    assert dec.code == "LEARNER_CANNOT_APPROVE_CLAIM"

    # 3. PUBLIC scope does NOT confer claim mutation authority
    dec = policy_service.evaluate_contextual_policy(
        context=learner_ctx,
        action=PolicyAction.MUTATE_CLAIM,
        claim=approved_claim,
        consent=public_consent_deed,
    )
    assert dec.allowed is False
    assert dec.code == "FORBIDDEN_ROLE"

    # 4. PUBLIC scope does NOT confer consent deed mutation authority
    dec = policy_service.evaluate_contextual_policy(
        context=learner_ctx,
        action=PolicyAction.MUTATE_CONSENT,
        consent=public_consent_deed,
    )
    assert dec.allowed is False
    assert dec.code == "FORBIDDEN_ROLE"

    # 5. PUBLIC scope does NOT confer AI processing rights
    dec = policy_service.evaluate_contextual_policy(
        context=learner_ctx,
        action=PolicyAction.PROCESS_AI,
        claim=approved_claim,
        consent=public_consent_deed,
    )
    assert dec.allowed is False
    assert dec.code == "AI_PROCESSING_NOT_PERMITTED"

    # 6. PUBLIC scope does NOT confer evaluation dataset rights
    dec = policy_service.evaluate_contextual_policy(
        context=learner_ctx,
        action=PolicyAction.EVALUATION_USE,
        claim=approved_claim,
        consent=public_consent_deed,
    )
    assert dec.allowed is False
    assert dec.code == "EVALUATION_USE_NOT_PERMITTED"

    # 7. PUBLIC scope does NOT allow viewing candidate drafts
    dec = policy_service.evaluate_contextual_policy(
        context=learner_ctx,
        action=PolicyAction.VIEW_CLAIM,
        claim=candidate_claim,
        consent=public_consent_deed,
    )
    assert dec.allowed is False
    assert dec.code == "LEARNER_CANNOT_VIEW_CANDIDATE"

    # 8. PUBLIC scope does NOT allow viewing candidate media
    dec = policy_service.evaluate_contextual_policy(
        context=learner_ctx,
        action=PolicyAction.VIEW_MEDIA,
        claim=candidate_claim,
        consent=public_consent_deed,
    )
    assert dec.allowed is False
    assert dec.code == "LEARNER_CANNOT_VIEW_CANDIDATE"

    # 9. PUBLIC scope does NOT bypass consent revocation
    revoked_deed = public_consent_deed.revoke(at_time=datetime.now(UTC))
    dec = policy_service.evaluate_contextual_policy(
        context=learner_ctx,
        action=PolicyAction.VIEW_CLAIM,
        claim=approved_claim,
        consent=revoked_deed,
    )
    assert dec.allowed is False
    assert dec.code == "CONSENT_REVOKED"

    # 10. Caller explicitly lacking PUBLIC scope in context is denied access
    no_public_ctx = learner_ctx.model_copy(update={"scopes": []})
    dec = policy_service.evaluate_contextual_policy(
        context=no_public_ctx,
        action=PolicyAction.VIEW_CLAIM,
        claim=approved_claim,
        consent=public_consent_deed,
    )
    assert dec.allowed is False
    assert dec.code == "INSUFFICIENT_ACCESS_SCOPE"


def test_mutate_claim_permissions_and_boundaries(
    policy_service: PolicyService,
    artisan_id: uuid.UUID,
    other_artisan_id: uuid.UUID,
    approved_claim: KnowledgeClaim,
    candidate_claim: KnowledgeClaim,
) -> None:
    """Verify claim mutation boundaries: Artisans within lineage, Curators during draft triage only."""
    learner_ctx = SecurityContext(
        user_id=uuid.uuid4(),
        email="learner@test.com",
        username="learner",
        role=UserRole.LEARNER,
    )
    curator_ctx = SecurityContext(
        user_id=uuid.uuid4(),
        email="curator@test.com",
        username="curator",
        role=UserRole.CURATOR,
    )
    artisan_ctx = SecurityContext(
        user_id=uuid.uuid4(),
        email="artisan@test.com",
        username="artisan",
        role=UserRole.ARTISAN,
    )

    # 1. Learner cannot mutate claims
    dec = policy_service.evaluate_contextual_policy(
        context=learner_ctx,
        action=PolicyAction.MUTATE_CLAIM,
        claim=candidate_claim,
    )
    assert dec.allowed is False
    assert dec.code == "FORBIDDEN_ROLE"

    # 2. Curator can mutate/triage candidate claim drafts
    dec = policy_service.evaluate_contextual_policy(
        context=curator_ctx,
        action=PolicyAction.MUTATE_CLAIM,
        claim=candidate_claim,
    )
    assert dec.allowed is True

    # 3. Curator CANNOT mutate approved canonical claims
    dec = policy_service.evaluate_contextual_policy(
        context=curator_ctx,
        action=PolicyAction.MUTATE_CLAIM,
        claim=approved_claim,
    )
    assert dec.allowed is False
    assert dec.code == "CURATOR_CANNOT_MUTATE_APPROVED_CLAIM"

    # 4. Owning artisan can mutate own claims
    dec = policy_service.evaluate_contextual_policy(
        context=artisan_ctx,
        action=PolicyAction.MUTATE_CLAIM,
        claim=candidate_claim,
        caller_artisan_id=artisan_id,
    )
    assert dec.allowed is True

    # 5. Foreign artisan cannot mutate other artisan's claims
    dec = policy_service.evaluate_contextual_policy(
        context=artisan_ctx,
        action=PolicyAction.MUTATE_CLAIM,
        claim=candidate_claim,
        caller_artisan_id=other_artisan_id,
    )
    assert dec.allowed is False
    assert dec.code == "ARTISAN_OWNERSHIP_MISMATCH"
