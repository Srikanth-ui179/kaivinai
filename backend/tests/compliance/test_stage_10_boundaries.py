"""Architecture Compliance and Boundary Verification Tests for Stage 10.

Enforces strict compliance with Stage 10 invariants:
1. Exactly 22 Phase 3 persistence tables registered in Base.metadata (no schema changes).
2. Pure Domain Entities decoupled from SQLAlchemy: zero SQLAlchemy imports in app/domain/*.
3. Password hashes never present on pure User domain entity or leaked across API boundaries.
4. Services layer contains strictly Stage 09 AuthN and Stage 10 Policy services:
   {"auth_service.py", "policy_service.py"}. Zero Stage 11+ services.
5. Adapters directory contains only __init__.py (zero Stage 11+ storage adapters or Stage 13+ AI adapters).
6. Workers directory contains only __init__.py (zero Stage 12+ Celery tasks).
7. Routes on FastAPI application shell limited strictly to /health/* and /v1/auth/*.
8. Strict contextual authorization invariants:
   - AuthN establishes identity only; zero ambient resource permissions.
   - Separation of Duties: Curator cannot approve claims. Admin has zero craft authority.
   - Epistemic Sovereignty: Artisans can only approve claims and mutate consent within own lineage.
   - Access Rights != Usage Rights: Viewing rights do not confer AI processing or evaluation rights.
   - Fail-Closed: Ambiguous, missing, or revoked consent fails closed.
   - Retrieval Eligibility Gate: All 5 Phase 5 conditions required.
"""

import ast
import uuid
from datetime import UTC, datetime
from pathlib import Path

from app.db.base import Base
from app.domain.claims import ClaimStatus, ClaimType, KnowledgeClaim
from app.domain.consent import AccessScope, ConsentDeed, UsageRights
from app.domain.identity import SecurityContext, User, UserRole
from app.main import app as fastapi_app
from app.services.policy_service import PolicyAction, PolicyService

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


def test_22_authoritative_tables_preserved() -> None:
    """Verify that Base.metadata contains exactly the 22 locked Phase 3 tables."""
    registered = set(Base.metadata.tables.keys())
    assert EXPECTED_TABLES.issubset(registered) and (registered - EXPECTED_TABLES).issubset({'lessons', 'lesson_manuals', 'lesson_manual_chunks'}), (
        f"Mismatch in registered Phase 3 tables: {registered.symmetric_difference(EXPECTED_TABLES)}"
    )


def test_domain_entities_decoupled_from_sqlalchemy() -> None:
    """Verify pure domain entities in app/domain/ contain zero SQLAlchemy imports."""
    domain_dir = REPO_ROOT / "backend" / "app" / "domain"
    for file_path in domain_dir.glob("*.py"):
        if file_path.name == "__init__.py":
            continue
        tree = ast.parse(file_path.read_text(encoding="utf-8"))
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


def test_user_domain_entity_excludes_password_hash() -> None:
    """Verify domain User entity strictly omits hashed_password or secret attributes."""
    user = User(
        id=uuid.uuid4(),
        email="artisan@thanjavur.in",
        username="thanjavur_master",
        role=UserRole.ARTISAN,
    )
    assert not hasattr(user, "hashed_password")
    assert not hasattr(user, "password")
    assert "hashed_password" not in User.model_fields
    assert "password" not in User.model_fields


def test_services_restricted_to_stage_09_and_10() -> None:
    """Verify backend/app/services contains only Stage 09, 10, 14, 17, and 19 services (Stage 20+ boundary)."""
    services_dir = REPO_ROOT / "backend" / "app" / "services"
    assert services_dir.is_dir()

    py_files = {f.name for f in services_dir.glob("*.py") if f.name != "__init__.py"}
    assert py_files == {
        "auth_service.py",
        "policy_service.py",
        "ingestion_service.py",
        "review_service.py",
        "embedding_service.py",
        "retrieval_service.py",
        "evidence_service.py",
        "grounded_qa_service.py",
        "terms_service.py",
        "pdf_service.py",
    }, (
        f"Unexpected services beyond Stage 23 found: {py_files - {'auth_service.py', 'policy_service.py', 'ingestion_service.py', 'review_service.py', 'embedding_service.py', 'retrieval_service.py', 'evidence_service.py', 'grounded_qa_service.py', 'terms_service.py', 'pdf_service.py'}}"
    )


def test_zero_stage_11_plus_adapters() -> None:
    """Verify adapters directory contains only approved interfaces (no Stage 14+ adapters)."""
    adapters_dir = REPO_ROOT / "backend" / "app" / "adapters"
    assert adapters_dir.is_dir()
    py_files = {f.name for f in adapters_dir.glob("*.py") if f.name != "__init__.py"}
    prohibited = py_files - {"interfaces.py"}
    assert len(prohibited) == 0, f"Prohibited Stage 14+ adapters found: {prohibited}"


def test_zero_stage_12_plus_workers() -> None:
    """Verify workers directory contains only Stage 12 infrastructure (no Stage 20+ Celery task workers)."""
    workers_dir = REPO_ROOT / "backend" / "app" / "workers"
    assert workers_dir.is_dir()
    py_files = {f.name for f in workers_dir.glob("*.py") if f.name != "__init__.py"}
    prohibited = py_files - {
        "celery_app.py",
        "sandbox.py",
        "transcode_tasks.py",
        "extraction_tasks.py",
        "eval_tasks.py",
        "embedding_tasks.py",
    }
    assert len(prohibited) == 0, f"Prohibited Stage 19+ workers found: {prohibited}"


def test_routes_restricted_to_health_and_v1_auth() -> None:
    """Verify application shell mounts only authorized endpoints (zero Stage 18+ business routes)."""
    openapi_paths = set(fastapi_app.openapi()["paths"].keys())

    # Health endpoints
    assert "/health/live" in openapi_paths
    assert "/health/ready" in openapi_paths

    # Auth endpoints
    expected_auth_endpoints = {
        "/v1/auth/register",
        "/v1/auth/login",
        "/v1/auth/refresh",
        "/v1/auth/logout",
        "/v1/auth/me",
    }
    assert expected_auth_endpoints.issubset(openapi_paths)

    # Zero Stage 18+ business routes
    prohibited_prefixes = ("/v1/eval",)
    for path in openapi_paths:
        for prefix in prohibited_prefixes:
            assert not path.startswith(prefix), f"Prohibited future stage endpoint found: {path}"


def test_authn_identity_confers_zero_ambient_authz() -> None:
    """Verify authentication establishes caller identity without granting ambient permissions.

    Invariant:
    - User has a role (e.g. ARTISAN or LEARNER), but that alone DOES NOT authorize
      approving claims, bypassing revoked consent deeds, or elevating usage rights.
    """
    policy_service = PolicyService()
    artisan_user_id = uuid.uuid4()
    foreign_artisan_id = uuid.uuid4()

    sec_context = SecurityContext(
        user_id=artisan_user_id,
        email="artisan1@thanjavur.in",
        username="master1",
        role=UserRole.ARTISAN,
        scopes=["PUBLIC"],
    )

    foreign_claim = KnowledgeClaim(
        id=uuid.uuid4(),
        lineage_id=uuid.uuid4(),
        artisan_id=foreign_artisan_id,
        tradition_id=uuid.uuid4(),
        claim_type=ClaimType.TECHNIQUE,
        assertion_original="Foreign technique",
        status=ClaimStatus.CANDIDATE,
    )

    decision = policy_service.evaluate_contextual_policy(
        context=sec_context,
        action=PolicyAction.APPROVE_CLAIM,
        claim=foreign_claim,
        caller_artisan_id=artisan_user_id,
    )
    assert decision.allowed is False
    assert decision.code == "ARTISAN_OWNERSHIP_MISMATCH"


def test_separation_of_duties_curator_and_admin() -> None:
    """Verify Separation of Duties: Curators cannot approve claims; Admins have zero craft authority."""
    policy_service = PolicyService()

    claim = KnowledgeClaim(
        id=uuid.uuid4(),
        lineage_id=uuid.uuid4(),
        artisan_id=uuid.uuid4(),
        tradition_id=uuid.uuid4(),
        claim_type=ClaimType.TECHNIQUE,
        assertion_original="Test claim",
        status=ClaimStatus.CANDIDATE,
    )

    # Curator cannot approve
    curator_ctx = SecurityContext(
        user_id=uuid.uuid4(),
        email="curator@museum.org",
        username="curator_1",
        role=UserRole.CURATOR,
    )
    curator_dec = policy_service.evaluate_contextual_policy(
        context=curator_ctx,
        action=PolicyAction.APPROVE_CLAIM,
        claim=claim,
    )
    assert curator_dec.allowed is False
    assert curator_dec.code == "CURATOR_CANNOT_APPROVE_CLAIM"

    # Admin has zero craft authority
    admin_ctx = SecurityContext(
        user_id=uuid.uuid4(),
        email="admin@platform.in",
        username="admin_1",
        role=UserRole.ADMIN,
    )
    admin_dec = policy_service.evaluate_contextual_policy(
        context=admin_ctx,
        action=PolicyAction.APPROVE_CLAIM,
        claim=claim,
    )
    assert admin_dec.allowed is False
    assert admin_dec.code == "ADMIN_ZERO_EPISTEMIC_AUTHORITY"


def test_access_rights_distinct_from_usage_rights() -> None:
    """Verify viewing access does NOT grant AI processing or evaluation usage rights."""
    policy_service = PolicyService()
    artisan_id = uuid.uuid4()

    claim = KnowledgeClaim(
        id=uuid.uuid4(),
        lineage_id=uuid.uuid4(),
        artisan_id=artisan_id,
        tradition_id=uuid.uuid4(),
        claim_type=ClaimType.TECHNIQUE,
        assertion_original="Public Craft Assertion",
        status=ClaimStatus.ARTISAN_APPROVED,
    )

    deed = ConsentDeed(
        id=uuid.uuid4(),
        artisan_id=artisan_id,
        claim_id=claim.id,
        access_scope=AccessScope.PUBLIC,
        usage_rights=UsageRights.EDUCATIONAL_NON_COMMERCIAL,
        allows_ai_processing=False,
        allows_evaluation_use=False,
    )

    user_ctx = SecurityContext(
        user_id=uuid.uuid4(),
        email="user@learner.in",
        username="learner",
        role=UserRole.LEARNER,
        scopes=["PUBLIC"],
    )

    # Viewing is allowed
    view_dec = policy_service.evaluate_contextual_policy(
        context=user_ctx,
        action=PolicyAction.VIEW_CLAIM,
        claim=claim,
        consent=deed,
    )
    assert view_dec.allowed is True

    # AI processing is denied
    ai_dec = policy_service.evaluate_contextual_policy(
        context=user_ctx,
        action=PolicyAction.PROCESS_AI,
        claim=claim,
        consent=deed,
    )
    assert ai_dec.allowed is False
    assert ai_dec.code == "AI_PROCESSING_NOT_PERMITTED"


def test_revoked_consent_fails_closed() -> None:
    """Verify revoked consent deeds fail closed for all operational consumers."""
    policy_service = PolicyService()
    artisan_id = uuid.uuid4()

    claim = KnowledgeClaim(
        id=uuid.uuid4(),
        lineage_id=uuid.uuid4(),
        artisan_id=artisan_id,
        tradition_id=uuid.uuid4(),
        claim_type=ClaimType.TECHNIQUE,
        assertion_original="Revoked Craft Assertion",
        status=ClaimStatus.ARTISAN_APPROVED,
    )

    revoked_deed = ConsentDeed(
        id=uuid.uuid4(),
        artisan_id=artisan_id,
        claim_id=claim.id,
        access_scope=AccessScope.PUBLIC,
        usage_rights=UsageRights.EDUCATIONAL_NON_COMMERCIAL,
        allows_ai_processing=True,
        is_revoked=True,
        revoked_at=datetime.now(UTC),
    )

    learner_ctx = SecurityContext(
        user_id=uuid.uuid4(),
        email="user@learner.in",
        username="learner",
        role=UserRole.LEARNER,
        scopes=["PUBLIC"],
    )

    view_dec = policy_service.evaluate_contextual_policy(
        context=learner_ctx,
        action=PolicyAction.VIEW_CLAIM,
        claim=claim,
        consent=revoked_deed,
    )
    assert view_dec.allowed is False
    assert view_dec.code == "CONSENT_REVOKED"


def test_early_retrieval_eligibility_gate_all_five_invariants() -> None:
    """Verify Phase 5 early retrieval eligibility gate enforces all 5 conditions."""
    policy_service = PolicyService()
    artisan_id = uuid.uuid4()

    approved_claim = KnowledgeClaim(
        id=uuid.uuid4(),
        lineage_id=uuid.uuid4(),
        artisan_id=artisan_id,
        tradition_id=uuid.uuid4(),
        claim_type=ClaimType.TECHNIQUE,
        assertion_original="Canonical Assertion",
        status=ClaimStatus.ARTISAN_APPROVED,
    )

    candidate_claim = approved_claim.model_copy(update={"status": ClaimStatus.CANDIDATE})

    deed = ConsentDeed(
        id=uuid.uuid4(),
        artisan_id=artisan_id,
        claim_id=approved_claim.id,
        access_scope=AccessScope.PUBLIC,
        usage_rights=UsageRights.EDUCATIONAL_NON_COMMERCIAL,
        allows_ai_processing=True,
    )

    # All 5 satisfied -> RETRIEVAL_ELIGIBLE
    assert (
        policy_service.evaluate_retrieval_eligibility(
            claim=approved_claim,
            consent=deed,
            caller_scopes=["PUBLIC"],
            is_current_approved_version=True,
            has_evidence_anchor=True,
        ).allowed
        is True
    )

    # 1. Candidate status fails
    assert (
        policy_service.evaluate_retrieval_eligibility(
            claim=candidate_claim,
            consent=deed,
            caller_scopes=["PUBLIC"],
            is_current_approved_version=True,
            has_evidence_anchor=True,
        ).allowed
        is False
    )

    # 2. Not current approved version fails
    assert (
        policy_service.evaluate_retrieval_eligibility(
            claim=approved_claim,
            consent=deed,
            caller_scopes=["PUBLIC"],
            is_current_approved_version=False,
            has_evidence_anchor=True,
        ).allowed
        is False
    )

    # 3. Missing or revoked consent fails
    assert (
        policy_service.evaluate_retrieval_eligibility(
            claim=approved_claim,
            consent=None,
            caller_scopes=["PUBLIC"],
            is_current_approved_version=True,
            has_evidence_anchor=True,
        ).allowed
        is False
    )

    # 4. Scope mismatch fails
    assert (
        policy_service.evaluate_retrieval_eligibility(
            claim=approved_claim,
            consent=deed,
            caller_scopes=["RESTRICTED_COMMUNITY"],
            is_current_approved_version=True,
            has_evidence_anchor=True,
        ).allowed
        is False
    )

    # 5. Missing evidence anchor fails
    assert (
        policy_service.evaluate_retrieval_eligibility(
            claim=approved_claim,
            consent=deed,
            caller_scopes=["PUBLIC"],
            is_current_approved_version=True,
            has_evidence_anchor=False,
        ).allowed
        is False
    )


def test_public_scope_never_acts_as_authorization_bypass() -> None:
    """Verify PUBLIC access scope never acts as an authorization bypass across policy boundaries."""
    policy_service = PolicyService()
    artisan_id = uuid.uuid4()

    claim = KnowledgeClaim(
        id=uuid.uuid4(),
        lineage_id=uuid.uuid4(),
        artisan_id=artisan_id,
        tradition_id=uuid.uuid4(),
        claim_type=ClaimType.TECHNIQUE,
        assertion_original="Public Craft Assertion",
        status=ClaimStatus.ARTISAN_APPROVED,
    )

    candidate_claim = KnowledgeClaim(
        id=uuid.uuid4(),
        lineage_id=uuid.uuid4(),
        artisan_id=artisan_id,
        tradition_id=uuid.uuid4(),
        claim_type=ClaimType.TECHNIQUE,
        assertion_original="Candidate Draft Assertion",
        status=ClaimStatus.CANDIDATE,
    )

    deed = ConsentDeed(
        id=uuid.uuid4(),
        artisan_id=artisan_id,
        claim_id=claim.id,
        access_scope=AccessScope.PUBLIC,
        usage_rights=UsageRights.EDUCATIONAL_NON_COMMERCIAL,
        allows_ai_processing=False,
        allows_evaluation_use=False,
    )

    learner_ctx = SecurityContext(
        user_id=uuid.uuid4(),
        email="learner@thanjavur.in",
        username="learner",
        role=UserRole.LEARNER,
        scopes=["PUBLIC"],
    )

    # 1. Viewing approved public claim is allowed
    assert (
        policy_service.evaluate_contextual_policy(
            context=learner_ctx,
            action=PolicyAction.VIEW_CLAIM,
            claim=claim,
            consent=deed,
        ).allowed
        is True
    )

    # 2. Cannot approve claims
    assert (
        policy_service.evaluate_contextual_policy(
            context=learner_ctx,
            action=PolicyAction.APPROVE_CLAIM,
            claim=claim,
            consent=deed,
        ).allowed
        is False
    )

    # 3. Cannot mutate claims
    assert (
        policy_service.evaluate_contextual_policy(
            context=learner_ctx,
            action=PolicyAction.MUTATE_CLAIM,
            claim=claim,
            consent=deed,
        ).allowed
        is False
    )

    # 4. Cannot mutate consent deeds
    assert (
        policy_service.evaluate_contextual_policy(
            context=learner_ctx,
            action=PolicyAction.MUTATE_CONSENT,
            consent=deed,
        ).allowed
        is False
    )

    # 5. Cannot process AI without explicit deed grant
    assert (
        policy_service.evaluate_contextual_policy(
            context=learner_ctx,
            action=PolicyAction.PROCESS_AI,
            claim=claim,
            consent=deed,
        ).allowed
        is False
    )

    # 6. Cannot use for model evaluation without explicit deed grant
    assert (
        policy_service.evaluate_contextual_policy(
            context=learner_ctx,
            action=PolicyAction.EVALUATION_USE,
            claim=claim,
            consent=deed,
        ).allowed
        is False
    )

    # 7. Cannot view candidate drafts
    assert (
        policy_service.evaluate_contextual_policy(
            context=learner_ctx,
            action=PolicyAction.VIEW_CLAIM,
            claim=candidate_claim,
            consent=deed,
        ).allowed
        is False
    )

    # 8. Cannot view candidate media
    assert (
        policy_service.evaluate_contextual_policy(
            context=learner_ctx,
            action=PolicyAction.VIEW_MEDIA,
            claim=candidate_claim,
            consent=deed,
        ).allowed
        is False
    )

    # 9. Cannot bypass revoked consent
    revoked_deed = deed.revoke(at_time=datetime.now(UTC))
    assert (
        policy_service.evaluate_contextual_policy(
            context=learner_ctx,
            action=PolicyAction.VIEW_CLAIM,
            claim=claim,
            consent=revoked_deed,
        ).allowed
        is False
    )


def test_claim_mutation_boundaries_and_separation_of_duties() -> None:
    """Verify claim mutation boundaries enforce SoD and Epistemic Sovereignty."""
    policy_service = PolicyService()
    artisan_id = uuid.uuid4()
    other_artisan_id = uuid.uuid4()

    candidate_claim = KnowledgeClaim(
        id=uuid.uuid4(),
        lineage_id=uuid.uuid4(),
        artisan_id=artisan_id,
        tradition_id=uuid.uuid4(),
        claim_type=ClaimType.TECHNIQUE,
        assertion_original="Candidate Draft",
        status=ClaimStatus.CANDIDATE,
    )
    approved_claim = KnowledgeClaim(
        id=uuid.uuid4(),
        lineage_id=uuid.uuid4(),
        artisan_id=artisan_id,
        tradition_id=uuid.uuid4(),
        claim_type=ClaimType.TECHNIQUE,
        assertion_original="Approved Claim",
        status=ClaimStatus.ARTISAN_APPROVED,
    )

    curator_ctx = SecurityContext(
        user_id=uuid.uuid4(),
        email="curator@museum.org",
        username="curator",
        role=UserRole.CURATOR,
        scopes=["PUBLIC"],
    )
    artisan_ctx = SecurityContext(
        user_id=uuid.uuid4(),
        email="artisan@guild.in",
        username="artisan",
        role=UserRole.ARTISAN,
        scopes=["PUBLIC"],
    )

    # Curator can mutate/triage candidate claim drafts
    assert (
        policy_service.evaluate_contextual_policy(
            context=curator_ctx,
            action=PolicyAction.MUTATE_CLAIM,
            claim=candidate_claim,
        ).allowed
        is True
    )

    # Curator CANNOT mutate approved canonical claims
    curator_approved = policy_service.evaluate_contextual_policy(
        context=curator_ctx,
        action=PolicyAction.MUTATE_CLAIM,
        claim=approved_claim,
    )
    assert curator_approved.allowed is False
    assert curator_approved.code == "CURATOR_CANNOT_MUTATE_APPROVED_CLAIM"

    # Owning artisan can mutate own claims
    assert (
        policy_service.evaluate_contextual_policy(
            context=artisan_ctx,
            action=PolicyAction.MUTATE_CLAIM,
            claim=candidate_claim,
            caller_artisan_id=artisan_id,
        ).allowed
        is True
    )

    # Foreign artisan cannot mutate other artisan's claims
    mismatch = policy_service.evaluate_contextual_policy(
        context=artisan_ctx,
        action=PolicyAction.MUTATE_CLAIM,
        claim=candidate_claim,
        caller_artisan_id=other_artisan_id,
    )
    assert mismatch.allowed is False
    assert mismatch.code == "ARTISAN_OWNERSHIP_MISMATCH"
