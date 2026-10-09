"""Contextual Authorization and Consent Enforcement Service (Stage 10).

Fulfills Phase 12 Security & Governance and Phase 5 Retrieval Architecture:
- Evaluates the contextual authorization model across independently locked policy dimensions:
  identity/state, role/SoD, resource relationship, consent, access scope, usage rights,
  artisan authority, and operational eligibility.
- Implementation Strategy: Organizes checks into an ordered evaluation strategy
  (identity -> role/SoD -> resource ownership -> consent/scope -> usage rights -> operational state).
  This six-stage organization is an internal implementation strategy for evaluating the independently
  locked policy dimensions, NOT a rigid architectural invariant; internal evaluation remains free to
  evolve, reorder, combine, or cache checks where correctness and fail-closed security permit (Phase 14 Section 10).
- Strict decoupling: Authentication != Authorization != Consent != Access Scope != Usage Rights.
- Cultural Epistemic Sovereignty: Artisans hold exclusive authority over their craft claims.
  Curators CANNOT approve claims. Admins possess ZERO craft epistemic authority.
- Access Rights != Usage Rights: Viewing permissions do NOT confer AI processing or evaluation use rights.
- PUBLIC Scope Semantics: Grants viewing access to authenticated callers possessing PUBLIC scope for
  approved canonical craft knowledge, but NEVER acts as an authorization bypass for claim approval,
  mutation authority, AI processing, evaluation dataset use, or candidate draft access.
- Fail-Closed: Ambiguous, missing, or revoked consent fails closed.
- Phase 5 Early Retrieval Eligibility Gate enforcement.
"""

import logging
import uuid
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.core.errors import AuthorizationError
from app.domain.claims import ClaimStatus, KnowledgeClaim
from app.domain.consent import AccessScope, ConsentDeed, UsageRights
from app.domain.identity import SecurityContext, UserRole
from app.repositories.claim_repo import ClaimRepository
from app.repositories.consent_repo import ConsentRepository
from app.repositories.craft_repo import CraftRepository

logger = logging.getLogger(__name__)


class PolicyAction(StrEnum):
    """Enumeration of protected domain operations subject to contextual authorization."""

    # Claim epistemic lifecycle actions
    VIEW_CLAIM = "VIEW_CLAIM"
    APPROVE_CLAIM = "APPROVE_CLAIM"
    TRIAGE_CLAIM = "TRIAGE_CLAIM"
    MUTATE_CLAIM = "MUTATE_CLAIM"

    # Consent deed governance actions
    VIEW_CONSENT = "VIEW_CONSENT"
    MUTATE_CONSENT = "MUTATE_CONSENT"

    # Downstream AI processing & evaluation actions
    PROCESS_AI = "PROCESS_AI"
    EVALUATION_USE = "EVALUATION_USE"

    # Media asset access and ingestion
    VIEW_MEDIA = "VIEW_MEDIA"
    INGEST_MEDIA = "INGEST_MEDIA"

    # Administrative operations
    SYSTEM_ADMIN = "SYSTEM_ADMIN"


class PolicyDecision(BaseModel):
    """Immutable outcome of a contextual policy evaluation."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    allowed: bool
    code: str
    reason: str
    details: dict[str, Any] = Field(default_factory=dict)

    def raise_if_denied(self) -> None:
        """Raise an AuthorizationError if the policy decision is not allowed."""
        if not self.allowed:
            raise AuthorizationError(
                message=self.reason,
                code=self.code,
                details=self.details,
            )


class PolicyService:
    """Authoritative contextual authorization and governance policy engine."""

    def __init__(
        self,
        consent_repo: ConsentRepository | None = None,
        claim_repo: ClaimRepository | None = None,
        craft_repo: CraftRepository | None = None,
    ) -> None:
        self._consent_repo = consent_repo
        self._claim_repo = claim_repo
        self._craft_repo = craft_repo

    def evaluate_contextual_policy(
        self,
        context: SecurityContext,
        action: PolicyAction,
        claim: KnowledgeClaim | None = None,
        consent: ConsentDeed | None = None,
        caller_artisan_id: uuid.UUID | None = None,
        is_community_member: bool = False,
        target_artisan_id: uuid.UUID | None = None,
    ) -> PolicyDecision:
        """Evaluate contextual authorization across locked policy dimensions.

        Implementation Organization Strategy:
        Evaluates the independently locked policy dimensions through an organized multi-stage sequence:
        - Dimension 1 (Identity & Active State): Rejects inactive accounts fail-closed.
        - Dimension 2 (Role & SoD): Enforces role bounds and separation of duties.
        - Dimension 3 (Resource Relationship & Artisan Authority): Lineage ownership and epistemic sovereignty.
        - Dimension 4 (Consent & Access Scope): Deed validity, revocation check, and scope authorization.
        - Dimension 5 (Usage Rights & Processing): Access vs. Usage separation (AI and evaluation rights).
        - Dimension 6 (Operational State & Final Decision): Emits immutable fail-closed PolicyDecision.

        Note: This multi-stage sequence is an internal implementation strategy that preserves
        fail-closed integrity. Individual checks may be reordered, cached, or optimized internally
        as permitted by Phase 14 Section 10 without altering the architectural model.
        """
        # =====================================================================
        # DIMENSION 1: Identity & Active Status Resolution
        # =====================================================================
        if not context.is_active:
            return PolicyDecision(
                allowed=False,
                code="ACCOUNT_INACTIVE",
                reason="User account is inactive or suspended",
            )

        # =====================================================================
        # DIMENSION 2: Role Permission Check (Matrix & SoD Enforcement)
        # =====================================================================
        role = context.role

        if action == PolicyAction.APPROVE_CLAIM:
            # Epistemic Invariant: ONLY contributing artisans possess authority to approve claims.
            if role == UserRole.CURATOR:
                return PolicyDecision(
                    allowed=False,
                    code="CURATOR_CANNOT_APPROVE_CLAIM",
                    reason="Cultural curators possess zero authority to approve canonical claims (SoD invariant)",
                )
            if role == UserRole.ADMIN:
                return PolicyDecision(
                    allowed=False,
                    code="ADMIN_ZERO_EPISTEMIC_AUTHORITY",
                    reason="Platform administrators possess zero craft epistemic authority (SoD invariant)",
                )
            if role == UserRole.LEARNER:
                return PolicyDecision(
                    allowed=False,
                    code="LEARNER_CANNOT_APPROVE_CLAIM",
                    reason="Learners cannot approve knowledge claims",
                )
            if role != UserRole.ARTISAN:
                return PolicyDecision(
                    allowed=False,
                    code="INSUFFICIENT_ROLE_PERMISSIONS",
                    reason=f"Role '{role.value}' cannot approve claims",
                )

        elif action == PolicyAction.MUTATE_CLAIM:
            # Artisans can mutate their claims; Curators can triage/draft candidate claims.
            # Learners and Admins can NEVER mutate claims.
            if role not in (UserRole.ARTISAN, UserRole.CURATOR):
                return PolicyDecision(
                    allowed=False,
                    code="FORBIDDEN_ROLE",
                    reason=f"Role '{role.value}' cannot mutate knowledge claims",
                )
            if (
                role == UserRole.CURATOR
                and claim is not None
                and claim.status == ClaimStatus.ARTISAN_APPROVED
            ):
                return PolicyDecision(
                    allowed=False,
                    code="CURATOR_CANNOT_MUTATE_APPROVED_CLAIM",
                    reason="Curators cannot mutate canonical artisan-approved claims",
                )

        elif action == PolicyAction.MUTATE_CONSENT:
            # Sovereign Invariant: ONLY the granting artisan can define or revoke their consent deed.
            if role != UserRole.ARTISAN:
                return PolicyDecision(
                    allowed=False,
                    code="FORBIDDEN_ROLE",
                    reason=f"Only artisans can mutate consent deeds; role '{role.value}' forbidden",
                )

        elif action == PolicyAction.TRIAGE_CLAIM:
            # Curators and Artisans can triage / flag candidate claims. Learners & Admins cannot.
            if role not in (UserRole.CURATOR, UserRole.ARTISAN):
                return PolicyDecision(
                    allowed=False,
                    code="FORBIDDEN_ROLE",
                    reason=f"Role '{role.value}' cannot triage candidate claims",
                )

        elif action == PolicyAction.SYSTEM_ADMIN:
            # System administration is reserved exclusively for ADMIN.
            if role != UserRole.ADMIN:
                return PolicyDecision(
                    allowed=False,
                    code="FORBIDDEN_ROLE",
                    reason="System administration requires ADMIN role",
                )

        elif action == PolicyAction.INGEST_MEDIA:
            # Media ingestion is permitted only for ARTISAN (for self) or CURATOR.
            if role not in (UserRole.ARTISAN, UserRole.CURATOR):
                return PolicyDecision(
                    allowed=False,
                    code="FORBIDDEN_ROLE",
                    reason=f"Role '{role.value}' cannot ingest media assets",
                )

        # =====================================================================
        # DIMENSION 3: Resource Ownership & Contextual Relationship
        # =====================================================================
        if action == PolicyAction.APPROVE_CLAIM and claim is not None:
            if caller_artisan_id is None:
                return PolicyDecision(
                    allowed=False,
                    code="ARTISAN_PROFILE_REQUIRED",
                    reason="Caller must have an associated artisan profile to approve claims",
                )
            if caller_artisan_id != claim.artisan_id:
                return PolicyDecision(
                    allowed=False,
                    code="ARTISAN_OWNERSHIP_MISMATCH",
                    reason="Artisans can only approve claims belonging to their own workshop or lineage",
                    details={
                        "claim_artisan_id": str(claim.artisan_id),
                        "caller_artisan_id": str(caller_artisan_id),
                    },
                )

        if action == PolicyAction.MUTATE_CLAIM and claim is not None:
            if role == UserRole.ARTISAN:
                if caller_artisan_id is None:
                    return PolicyDecision(
                        allowed=False,
                        code="ARTISAN_PROFILE_REQUIRED",
                        reason="Caller must have an associated artisan profile to mutate claims",
                    )
                if caller_artisan_id != claim.artisan_id:
                    return PolicyDecision(
                        allowed=False,
                        code="ARTISAN_OWNERSHIP_MISMATCH",
                        reason="Artisans can only mutate claims within their own workshop or lineage",
                        details={
                            "claim_artisan_id": str(claim.artisan_id),
                            "caller_artisan_id": str(caller_artisan_id),
                        },
                    )

        if action == PolicyAction.MUTATE_CONSENT and consent is not None:
            if caller_artisan_id is None or caller_artisan_id != consent.artisan_id:
                return PolicyDecision(
                    allowed=False,
                    code="CONSENT_OWNERSHIP_MISMATCH",
                    reason="Artisans can only mutate their own consent deeds",
                    details={
                        "consent_artisan_id": str(consent.artisan_id),
                        "caller_artisan_id": str(caller_artisan_id) if caller_artisan_id else None,
                    },
                )

        if action == PolicyAction.INGEST_MEDIA:
            if role == UserRole.ARTISAN:
                if caller_artisan_id is None:
                    return PolicyDecision(
                        allowed=False,
                        code="ARTISAN_PROFILE_REQUIRED",
                        reason="Caller must have an associated artisan profile to ingest media",
                    )
                if target_artisan_id is not None and caller_artisan_id != target_artisan_id:
                    return PolicyDecision(
                        allowed=False,
                        code="ARTISAN_OWNERSHIP_MISMATCH",
                        reason="Artisans can only ingest media for their own profile",
                        details={
                            "target_artisan_id": str(target_artisan_id),
                            "caller_artisan_id": str(caller_artisan_id),
                        },
                    )

        if action in (PolicyAction.VIEW_CLAIM, PolicyAction.VIEW_MEDIA) and claim is not None:
            # Learners cannot view candidate/unapproved drafts
            if claim.status != ClaimStatus.ARTISAN_APPROVED:
                if role == UserRole.LEARNER:
                    return PolicyDecision(
                        allowed=False,
                        code="LEARNER_CANNOT_VIEW_CANDIDATE",
                        reason="Learners can only access approved canonical craft knowledge",
                    )
                if role == UserRole.ADMIN:
                    return PolicyDecision(
                        allowed=False,
                        code="ADMIN_ZERO_EPISTEMIC_AUTHORITY",
                        reason="Administrators cannot access unapproved candidate craft knowledge",
                    )
                # An artisan viewing drafts from other artisans is restricted unless assigned
                if role == UserRole.ARTISAN and caller_artisan_id != claim.artisan_id:
                    return PolicyDecision(
                        allowed=False,
                        code="ARTISAN_CANDIDATE_ACCESS_RESTRICTED",
                        reason="Artisans cannot view candidate drafts of other artisans",
                    )

        # =====================================================================
        # DIMENSION 4: Consent Scope & Access Verification
        # =====================================================================
        # When evaluating access to an asset/claim protected by a consent deed:
        if consent is not None:
            # 4.1 Consent Revocation Check
            if consent.is_revoked or consent.revoked_at is not None:
                # Owning artisan may view their own revoked deed metadata, but no one may view
                # or process revoked craft content.
                is_owner_viewing_deed = (
                    action == PolicyAction.VIEW_CONSENT
                    and caller_artisan_id is not None
                    and caller_artisan_id == consent.artisan_id
                )
                if not is_owner_viewing_deed:
                    return PolicyDecision(
                        allowed=False,
                        code="CONSENT_REVOKED",
                        reason="Access denied: artisan consent deed has been revoked",
                        details={
                            "revoked_at": consent.revoked_at.isoformat()
                            if consent.revoked_at
                            else None
                        },
                    )

            if (
                action == PolicyAction.INGEST_MEDIA
                and target_artisan_id is not None
                and consent.artisan_id != target_artisan_id
            ):
                return PolicyDecision(
                    allowed=False,
                    code="CONSENT_OWNERSHIP_MISMATCH",
                    reason="Consent deed does not belong to the target artisan",
                    details={
                        "consent_artisan_id": str(consent.artisan_id),
                        "target_artisan_id": str(target_artisan_id),
                    },
                )

            # 4.2 Access Scope Check
            scope = consent.access_scope
            if scope == AccessScope.PUBLIC:
                # PUBLIC scope permits viewing access to all authenticated callers possessing PUBLIC scope
                # (the default scope for authenticated accounts).
                # Architectural Invariant: PUBLIC viewing access NEVER acts as an authorization bypass.
                # It does NOT grant claim approval, mutation authority, AI processing rights,
                # evaluation rights, access to candidate drafts, or access to restricted community assets.
                if not context.has_scope("PUBLIC"):
                    return PolicyDecision(
                        allowed=False,
                        code="INSUFFICIENT_ACCESS_SCOPE",
                        reason="Caller lacks PUBLIC access scope",
                    )
            elif scope == AccessScope.RESEARCH_ONLY:
                # Requires RESEARCH_ONLY scope or owning artisan
                is_owner = caller_artisan_id is not None and caller_artisan_id == consent.artisan_id
                if not is_owner and not context.has_scope("RESEARCH_ONLY"):
                    return PolicyDecision(
                        allowed=False,
                        code="INSUFFICIENT_ACCESS_SCOPE",
                        reason="Resource requires RESEARCH_ONLY access scope",
                    )
            elif scope == AccessScope.RESTRICTED_COMMUNITY:
                # Requires explicit RESTRICTED_COMMUNITY scope or verified community membership
                is_owner = caller_artisan_id is not None and caller_artisan_id == consent.artisan_id
                has_scope = context.has_scope("RESTRICTED_COMMUNITY") or is_community_member
                if not is_owner and not has_scope:
                    return PolicyDecision(
                        allowed=False,
                        code="INSUFFICIENT_ACCESS_SCOPE",
                        reason="Resource requires RESTRICTED_COMMUNITY access scope or verified community membership",
                    )
        elif action in (PolicyAction.PROCESS_AI, PolicyAction.EVALUATION_USE):
            # Fail closed: Downstream AI or evaluation operations REQUIRE explicit consent
            return PolicyDecision(
                allowed=False,
                code="MISSING_CONSENT_DEED",
                reason="Downstream processing requires an explicit active Artisan Consent Deed",
            )

        # =====================================================================
        # DIMENSION 5: Usage Rights & Processing Authorization (Access != Usage)
        # =====================================================================
        if action == PolicyAction.PROCESS_AI:
            if consent is None:
                return PolicyDecision(
                    allowed=False,
                    code="MISSING_CONSENT_DEED",
                    reason="AI processing requires an explicit Artisan Consent Deed",
                )
            if not consent.is_ai_processing_permitted():
                return PolicyDecision(
                    allowed=False,
                    code="AI_PROCESSING_NOT_PERMITTED",
                    reason="Artisan consent deed does not authorize AI model processing",
                )
            if (
                consent.usage_rights == UsageRights.ALL_RIGHTS_RESERVED
                and not consent.allows_ai_processing
            ):
                return PolicyDecision(
                    allowed=False,
                    code="AI_PROCESSING_NOT_PERMITTED",
                    reason="Content is ALL_RIGHTS_RESERVED; automated processing strictly forbidden",
                )

        if action == PolicyAction.EVALUATION_USE:
            if consent is None:
                return PolicyDecision(
                    allowed=False,
                    code="MISSING_CONSENT_DEED",
                    reason="Evaluation dataset use requires an explicit Artisan Consent Deed",
                )
            if consent.is_revoked or not consent.allows_evaluation_use:
                return PolicyDecision(
                    allowed=False,
                    code="EVALUATION_USE_NOT_PERMITTED",
                    reason="Artisan consent deed does not authorize evaluation dataset inclusion",
                )

        # =====================================================================
        # DIMENSION 6: Operational State & Final Policy Decision
        # =====================================================================
        return PolicyDecision(
            allowed=True,
            code="ALLOWED",
            reason="Operation permitted under current contextual policy",
        )

    def evaluate_retrieval_eligibility(
        self,
        claim: KnowledgeClaim,
        consent: ConsentDeed | None,
        caller_scopes: list[str],
        is_current_approved_version: bool,
        has_evidence_anchor: bool,
    ) -> PolicyDecision:
        """Evaluate Phase 5 Early Retrieval Eligibility Gate.

        A claim enters candidate retrieval and Q&A rankings ONLY when all five invariants hold:
        1. Claim lifecycle status is 'ARTISAN_APPROVED'
        2. is_current_approved_version == True
        3. Associated consent deed is active and unrevoked (revoked_at IS NULL)
        4. consent.access_scope is authorized in caller_scopes
        5. Basic relational link exists in claim_evidence_anchors
        """
        # 1. Claim status check
        if claim.status != ClaimStatus.ARTISAN_APPROVED:
            return PolicyDecision(
                allowed=False,
                code="CLAIM_NOT_CANONICAL",
                reason=f"Claim status '{claim.status.value}' cannot enter candidate retrieval (must be ARTISAN_APPROVED)",
            )

        # 2. Version canonical check
        if not is_current_approved_version:
            return PolicyDecision(
                allowed=False,
                code="NOT_CURRENT_APPROVED_VERSION",
                reason="Only the single current approved canonical version can enter candidate retrieval",
            )

        # 3. Consent presence & non-revocation check
        if consent is None:
            return PolicyDecision(
                allowed=False,
                code="MISSING_CONSENT_DEED",
                reason="Claim lacks associated Artisan Consent Deed (fail-closed)",
            )
        if consent.is_revoked or consent.revoked_at is not None:
            return PolicyDecision(
                allowed=False,
                code="CONSENT_REVOKED",
                reason="Claim associated consent deed has been revoked",
            )

        # 4. Scope authorization check
        if consent.access_scope.value not in caller_scopes:
            return PolicyDecision(
                allowed=False,
                code="INSUFFICIENT_ACCESS_SCOPE",
                reason=f"Consent access scope '{consent.access_scope.value}' is not within caller authorized scopes",
                details={
                    "required_scope": consent.access_scope.value,
                    "authorized_scopes": caller_scopes,
                },
            )

        # 5. Evidence anchor link existence
        if not has_evidence_anchor:
            return PolicyDecision(
                allowed=False,
                code="MISSING_EVIDENCE_ANCHOR",
                reason="Claim lacks verifiable relational evidence anchor",
            )

        return PolicyDecision(
            allowed=True,
            code="RETRIEVAL_ELIGIBLE",
            reason="Claim satisfies Phase 5 early retrieval eligibility gate",
        )

    async def authorize_claim_access(
        self,
        context: SecurityContext,
        claim_id: uuid.UUID,
        action: PolicyAction = PolicyAction.VIEW_CLAIM,
    ) -> PolicyDecision:
        """Evaluate contextual policy for a claim by ID using repository state."""
        if self._claim_repo is None or self._consent_repo is None or self._craft_repo is None:
            raise RuntimeError(
                "PolicyService requires repositories for database-backed evaluation."
            )

        claim = await self._claim_repo.get_claim(claim_id)
        if claim is None:
            return PolicyDecision(
                allowed=False,
                code="CLAIM_NOT_FOUND",
                reason=f"Knowledge claim '{claim_id}' not found",
            )

        # Resolve active consent deed bound to this claim
        deeds = await self._consent_repo.list_deeds_for_claim(claim_id)
        consent = deeds[0] if deeds else None

        # Resolve caller's artisan profile if caller is an ARTISAN
        caller_artisan_id: uuid.UUID | None = None
        if context.role == UserRole.ARTISAN:
            artisan_profile = await self._craft_repo.get_artisan_by_user_id(context.user_id)
            if artisan_profile:
                caller_artisan_id = artisan_profile.id

        return self.evaluate_contextual_policy(
            context=context,
            action=action,
            claim=claim,
            consent=consent,
            caller_artisan_id=caller_artisan_id,
        )

    async def authorize_consent_mutation(
        self,
        context: SecurityContext,
        deed_id: uuid.UUID,
    ) -> PolicyDecision:
        """Evaluate contextual policy for mutating a consent deed by ID."""
        if self._consent_repo is None or self._craft_repo is None:
            raise RuntimeError(
                "PolicyService requires repositories for database-backed evaluation."
            )

        deed = await self._consent_repo.get_deed(deed_id)
        if deed is None:
            return PolicyDecision(
                allowed=False,
                code="CONSENT_NOT_FOUND",
                reason=f"Consent deed '{deed_id}' not found",
            )

        caller_artisan_id: uuid.UUID | None = None
        if context.role == UserRole.ARTISAN:
            artisan_profile = await self._craft_repo.get_artisan_by_user_id(context.user_id)
            if artisan_profile:
                caller_artisan_id = artisan_profile.id

        return self.evaluate_contextual_policy(
            context=context,
            action=PolicyAction.MUTATE_CONSENT,
            consent=deed,
            caller_artisan_id=caller_artisan_id,
        )

    async def authorize_media_ingest(
        self,
        context: SecurityContext,
        artisan_id: uuid.UUID,
        consent_id: uuid.UUID | None = None,
    ) -> PolicyDecision:
        """Evaluate contextual policy for initiating or verifying media upload."""
        if self._craft_repo is None or self._consent_repo is None:
            raise RuntimeError(
                "PolicyService requires repositories for database-backed evaluation."
            )

        # 1. Verify target artisan exists
        artisan = await self._craft_repo.get_artisan(artisan_id)
        if artisan is None:
            return PolicyDecision(
                allowed=False,
                code="ARTISAN_NOT_FOUND",
                reason=f"Target artisan profile '{artisan_id}' does not exist",
            )

        # 2. Resolve caller artisan ID if caller is an ARTISAN
        caller_artisan_id: uuid.UUID | None = None
        if context.role == UserRole.ARTISAN:
            artisan_profile = await self._craft_repo.get_artisan_by_user_id(context.user_id)
            if artisan_profile:
                caller_artisan_id = artisan_profile.id

        # 3. Resolve consent deed if provided, or verify at least one active deed exists
        consent = None
        if consent_id is not None:
            consent = await self._consent_repo.get_deed(consent_id)
            if consent is None:
                return PolicyDecision(
                    allowed=False,
                    code="CONSENT_DEED_NOT_FOUND",
                    reason=f"Consent deed '{consent_id}' not found",
                )
        else:
            active_deeds = await self._consent_repo.list_active_deeds_for_artisan(artisan_id)
            if not active_deeds:
                return PolicyDecision(
                    allowed=False,
                    code="CONSENT_DEED_REQUIRED",
                    reason=(
                        f"Artisan '{artisan_id}' has no valid, unrevoked consent deed on file. "
                        "A valid consent deed is required before media ingestion."
                    ),
                )
            consent = active_deeds[0]

        return self.evaluate_contextual_policy(
            context=context,
            action=PolicyAction.INGEST_MEDIA,
            consent=consent,
            caller_artisan_id=caller_artisan_id,
            target_artisan_id=artisan_id,
        )
