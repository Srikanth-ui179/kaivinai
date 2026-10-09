"""Live integration tests for PolicyService and Contextual Authorization (Stage 10).

Validates end-to-end contextual policy evaluation backed by live PostgreSQL repositories:
- ClaimRepository
- ConsentRepository
- CraftRepository
- UserRepository
"""

import asyncio
import uuid
from collections.abc import Generator

import pytest

from app.db.session import (
    check_database_health,
    create_database_engine,
    dispose_engine,
    get_session_factory,
)
from app.domain.claims import ClaimStatus, ClaimType
from app.domain.consent import AccessScope, UsageRights
from app.domain.identity import SecurityContext, UserRole
from app.repositories.claim_repo import ClaimRepository
from app.repositories.consent_repo import ConsentRepository
from app.repositories.craft_repo import CraftRepository
from app.repositories.user_repo import UserRepository
from app.services.policy_service import PolicyAction, PolicyService


@pytest.fixture(autouse=True)
def cleanup_database_engine() -> Generator[None, None, None]:
    """Ensure clean async engine disposal across test event loops."""
    yield
    asyncio.run(dispose_engine())


@pytest.mark.asyncio
async def test_live_policy_claim_access_and_ownership() -> None:
    """Validate database-backed claim access and artisan ownership evaluation."""
    if not await check_database_health():
        pytest.skip(
            "Local PostgreSQL backing service is offline; skipping live policy service test."
        )

    engine = create_database_engine()
    session_factory = get_session_factory(engine)

    async with session_factory() as session:
        claim_repo = ClaimRepository(session)
        consent_repo = ConsentRepository(session)
        craft_repo = CraftRepository(session)
        user_repo = UserRepository(session)

        policy_service = PolicyService(
            consent_repo=consent_repo,
            claim_repo=claim_repo,
            craft_repo=craft_repo,
        )

        unique_suffix = uuid.uuid4().hex[:8]

        # 1. Create Craft Tradition
        tradition = await craft_repo.create_tradition(
            name=f"Kalamkari {unique_suffix}",
            code=f"KAL_{unique_suffix.upper()}",
        )

        # 2. Create Artisan User & Profile
        artisan_user = await user_repo.create_user(
            email=f"artisan_{unique_suffix}@thanjavur.in",
            username=f"artisan_{unique_suffix}",
            hashed_password="hashed_pass_placeholder",
            role=UserRole.ARTISAN,
        )
        artisan_profile = await craft_repo.create_artisan(
            tradition_id=tradition.id,
            user_id=artisan_user.id,
            full_name="Master Craftsperson",
            workshop_name="Sikalnayakanpet Workshop",
        )

        # 3. Create Foreign Artisan User & Profile
        foreign_user = await user_repo.create_user(
            email=f"foreign_{unique_suffix}@thanjavur.in",
            username=f"foreign_{unique_suffix}",
            hashed_password="hashed_pass_placeholder",
            role=UserRole.ARTISAN,
        )
        await craft_repo.create_artisan(
            tradition_id=tradition.id,
            user_id=foreign_user.id,
            full_name="Foreign Craftsperson",
        )

        # 4. Create Learner User
        learner_user = await user_repo.create_user(
            email=f"learner_{unique_suffix}@craft.in",
            username=f"learner_{unique_suffix}",
            hashed_password="hashed_pass_placeholder",
            role=UserRole.LEARNER,
        )

        # 5. Create Claim Lineage and Knowledge Claim
        lineage = await claim_repo.create_lineage(
            tradition_id=tradition.id,
            created_by_artisan_id=artisan_profile.id,
            topic_code="NATURAL_DYE",
        )
        claim = await claim_repo.create_claim(
            lineage_id=lineage.id,
            artisan_id=artisan_profile.id,
            tradition_id=tradition.id,
            claim_type=ClaimType.TECHNIQUE,
            assertion_original="இயற்கை சாயம் முறை",
            status=ClaimStatus.ARTISAN_APPROVED,
        )

        # 6. Create Public Consent Deed
        consent_deed = await consent_repo.create_deed(
            artisan_id=artisan_profile.id,
            claim_id=claim.id,
            access_scope=AccessScope.PUBLIC,
            usage_rights=UsageRights.EDUCATIONAL_NON_COMMERCIAL,
            allows_ai_processing=False,
        )

        # Contexts
        artisan_context = SecurityContext(
            user_id=artisan_user.id,
            email=artisan_user.email,
            username=artisan_user.username,
            role=UserRole.ARTISAN,
        )
        foreign_context = SecurityContext(
            user_id=foreign_user.id,
            email=foreign_user.email,
            username=foreign_user.username,
            role=UserRole.ARTISAN,
        )
        learner_context = SecurityContext(
            user_id=learner_user.id,
            email=learner_user.email,
            username=learner_user.username,
            role=UserRole.LEARNER,
        )

        # Test A: Learner viewing public approved claim -> ALLOWED
        dec = await policy_service.authorize_claim_access(
            context=learner_context,
            claim_id=claim.id,
            action=PolicyAction.VIEW_CLAIM,
        )
        assert dec.allowed is True
        assert dec.code == "ALLOWED"

        # Test B: Owning artisan approving claim -> ALLOWED
        dec = await policy_service.authorize_claim_access(
            context=artisan_context,
            claim_id=claim.id,
            action=PolicyAction.APPROVE_CLAIM,
        )
        assert dec.allowed is True
        assert dec.code == "ALLOWED"

        # Test C: Foreign artisan approving claim -> FORBIDDEN (ownership mismatch)
        dec = await policy_service.authorize_claim_access(
            context=foreign_context,
            claim_id=claim.id,
            action=PolicyAction.APPROVE_CLAIM,
        )
        assert dec.allowed is False
        assert dec.code == "ARTISAN_OWNERSHIP_MISMATCH"

        # Test D: Owning artisan mutating consent -> ALLOWED
        dec = await policy_service.authorize_consent_mutation(
            context=artisan_context,
            deed_id=consent_deed.id,
        )
        assert dec.allowed is True

        # Test E: Foreign artisan mutating consent -> FORBIDDEN
        dec = await policy_service.authorize_consent_mutation(
            context=foreign_context,
            deed_id=consent_deed.id,
        )
        assert dec.allowed is False
        assert dec.code == "CONSENT_OWNERSHIP_MISMATCH"

        # Test F: Revoke deed and verify learner access is neutralized fail-closed
        await consent_repo.revoke_deed(consent_deed.id)
        dec = await policy_service.authorize_claim_access(
            context=learner_context,
            claim_id=claim.id,
            action=PolicyAction.VIEW_CLAIM,
        )
        assert dec.allowed is False
        assert dec.code == "CONSENT_REVOKED"
