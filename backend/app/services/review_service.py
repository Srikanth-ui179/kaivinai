"""Epistemic Review and Canonical Claim Promotion Service (Stage 17).

Fulfills Phase 4 Section 13, Phase 10 API Contracts Section 14, and Phase 12 Security & Governance:
- Preserves Candidate != Canonical invariant: Claims remain non-canonical until explicit artisan approval.
- Cultural Epistemic Sovereignty: ONLY the owning artisan possesses authority to approve or correct claims
  into canonical status (ARTISAN_APPROVED).
- Curators can triage, verify, request changes, flag for attention, or reject candidate claims, but CANNOT
  elevate claims to canonical knowledge (SoD invariant).
- Admins and Learners possess ZERO epistemic authority over artisanal craft claims.
- Fail-Closed Consent Deeds: Valid, unrevoked artisan consent deed required for canonical claim promotion.
- Immutable Claim Version Lifecycle: Approval binds the latest version snapshot as is_current_approved_version.
  Corrections increment version lineage, maintaining historical audit trail.
- Negative Sample Retention: Rejection transitions status to REJECTED without destructive deletion.
- Forensic Auditing: Every review action writes an immutable ReviewEvent and appends to GovernanceAuditLog.
"""

import logging
import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from app.services.embedding_service import EmbeddingService

from pydantic import BaseModel, ConfigDict, Field

from app.core.errors import AuthorizationError, ConflictError, NotFoundError, ValidationError
from app.domain.claims import ClaimStatus, KnowledgeClaim
from app.domain.consent import ConsentDeed
from app.domain.governance import ReviewAction
from app.domain.identity import SecurityContext, UserRole
from app.repositories.audit_repo import AuditRepository
from app.repositories.claim_repo import ClaimRepository
from app.repositories.consent_repo import ConsentRepository
from app.repositories.craft_repo import CraftRepository
from app.repositories.evidence_repo import EvidenceRepository
from app.services.policy_service import PolicyAction, PolicyService

logger = logging.getLogger(__name__)


class ClaimReviewResult(BaseModel):
    """Result payload of an epistemic review decision."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    claim_id: uuid.UUID
    status: ClaimStatus
    action: str
    reviewer_id: uuid.UUID
    reviewer_role: str
    version_number: int | None = None
    is_canonical: bool
    commentary: str | None = None
    review_event_id: uuid.UUID


class EvidenceAnchorDetail(BaseModel):
    """Grounding anchor detail for a knowledge claim."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: uuid.UUID
    master_media_id: uuid.UUID
    media_segment_id: uuid.UUID | None = None
    transcript_id: uuid.UUID | None = None
    keyframe_id: uuid.UUID | None = None
    confidence_score: float | None = None
    created_at: datetime


class ClaimVersionDetail(BaseModel):
    """Historical version detail for a knowledge claim."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: uuid.UUID
    version_number: int
    is_latest_version: bool
    is_current_approved_version: bool
    assertion_snapshot: str
    change_summary: str | None = None
    created_at: datetime


class ReviewEventDetail(BaseModel):
    """Historical review decision detail."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: uuid.UUID
    reviewer_id: uuid.UUID
    reviewer_role: str
    action: str
    previous_status: str
    new_status: str
    commentary: str | None = None
    created_at: datetime


class ClaimDetailResult(BaseModel):
    """Full detail of a knowledge claim including versions, anchors, and review trail."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    claim: KnowledgeClaim
    versions: list[ClaimVersionDetail] = Field(default_factory=list)
    evidence_anchors: list[EvidenceAnchorDetail] = Field(default_factory=list)
    review_events: list[ReviewEventDetail] = Field(default_factory=list)


class ReviewService:
    """Orchestrates epistemic review workflows, canonical claim promotions, and audit trails."""

    def __init__(
        self,
        claim_repo: ClaimRepository,
        audit_repo: AuditRepository,
        consent_repo: ConsentRepository,
        craft_repo: CraftRepository,
        evidence_repo: EvidenceRepository,
        policy_service: PolicyService,
        embedding_service: "EmbeddingService | None" = None,
        audit_service: Any = None,
    ) -> None:
        self._claim_repo = claim_repo
        self._audit_repo = audit_repo
        self._consent_repo = consent_repo
        self._craft_repo = craft_repo
        self._evidence_repo = evidence_repo
        self._policy_service = policy_service
        self._embedding_service = embedding_service
        self._audit_service = audit_service

    async def _resolve_consent_for_claim(self, claim: KnowledgeClaim) -> ConsentDeed | None:
        """Resolve the governing consent deed for a knowledge claim.

        Inspects the primary evidence anchors to locate the master media assets supporting
        this claim:
        - If supporting master media exists, checks media-specific deeds first.
        - If any supporting media deed is revoked, returns that revoked deed so policy
          evaluation fails closed (CONSENT_REVOKED).
        - If a supporting media asset has no media-specific deed, falls back to the
          artisan-level consent deed for that artisan.
        - If any supporting media asset lacks both media and artisan consent, returns None
          (missing consent fails closed).
        - If no anchors exist (e.g. standalone test claims), falls back to claim-level
          or artisan-level deeds.
        """
        anchors = await self._evidence_repo.list_anchors_for_claim(claim.id)
        if anchors:
            media_ids = {a.master_media_id for a in anchors if a.master_media_id is not None}
            if media_ids:
                resolved_media_deeds: list[ConsentDeed] = []
                for mid in media_ids:
                    deeds = await self._consent_repo.list_deeds_for_media(mid)
                    if deeds:
                        if deeds[0].is_revoked:
                            return deeds[0]
                        resolved_media_deeds.append(deeds[0])
                    else:
                        artisan_deeds = await self._consent_repo.list_all_deeds_for_artisan(
                            claim.artisan_id
                        )
                        if not artisan_deeds:
                            return None
                        if artisan_deeds[0].is_revoked:
                            return artisan_deeds[0]
                        resolved_media_deeds.append(artisan_deeds[0])
                return resolved_media_deeds[0]

        # Fallback to claim-specific or artisan-specific deeds
        claim_deeds = await self._consent_repo.list_deeds_for_claim(claim.id)
        if claim_deeds:
            return claim_deeds[0]

        artisan_deeds = await self._consent_repo.list_all_deeds_for_artisan(claim.artisan_id)
        return artisan_deeds[0] if artisan_deeds else None

    async def submit_claim_review(
        self,
        claim_id: uuid.UUID,
        action: ReviewAction,
        security_context: SecurityContext,
        commentary: str | None = None,
        corrected_assertion: str | None = None,
        corrected_normalized_en: str | None = None,
        correlation_id: str | None = None,
        ip_address: str | None = None,
    ) -> ClaimReviewResult:
        """Process an epistemic or curatorial review action on a knowledge claim.

        Enforces:
        - Cultural Epistemic Sovereignty: Only the owning artisan can APPROVE or CORRECT.
        - Separation of Duties: Curators cannot approve canonical claims (SoD).
        - Administrative Exclusion: Admins possess zero craft authority.
        - Fail-Closed Consent: Missing or revoked consent blocks canonical promotion.
        - Immutable Versioning & Partial Indexes.
        - Negative Sample Retention: Rejection preserves the claim for audit/benchmarks.
        - Append-only ReviewEvent and GovernanceAuditLog recording.
        """
        # 1. Fetch Claim
        claim = await self._claim_repo.get_claim(claim_id)
        if claim is None:
            raise NotFoundError(
                message=f"Knowledge claim '{claim_id}' not found",
                code="CLAIM_NOT_FOUND",
                details={"claim_id": str(claim_id)},
            )

        # 2. Check current state conflicts
        if claim.status == ClaimStatus.REJECTED and action not in (
            ReviewAction.COMMENT,
            ReviewAction.FLAG_FOR_ATTENTION,
        ):
            raise ConflictError(
                message="Cannot review a claim that has already been rejected.",
                code="CLAIM_ALREADY_REJECTED",
                details={"claim_id": str(claim_id), "status": claim.status.value},
            )

        # 3. Resolve caller artisan profile if caller is an Artisan
        caller_artisan_id: uuid.UUID | None = None
        if security_context.role == UserRole.ARTISAN:
            artisan_profile = await self._craft_repo.get_artisan_by_user_id(
                security_context.user_id
            )
            if artisan_profile is not None:
                caller_artisan_id = artisan_profile.id

        # 4. Resolve consent deed for supporting media / claim
        consent_deed = await self._resolve_consent_for_claim(claim)

        # 5. Evaluate Contextual Policy based on action
        previous_status = claim.status
        target_version_number: int | None = None
        is_canonical = False

        if action in (ReviewAction.APPROVE, ReviewAction.CORRECT):
            # Fail-closed consent deed requirement for canonical promotion
            if consent_deed is None:
                raise AuthorizationError(
                    message="Active artisan consent deed is required to approve or promote claims",
                    code="CONSENT_REQUIRED",
                    details={"artisan_id": str(claim.artisan_id)},
                )

            # PolicyService is authoritative: evaluates role authority, epistemic sovereignty,
            # workshop ownership, and consent validity
            decision = self._policy_service.evaluate_contextual_policy(
                context=security_context,
                action=PolicyAction.APPROVE_CLAIM,
                claim=claim,
                consent=consent_deed,
                caller_artisan_id=caller_artisan_id,
            )
            decision.raise_if_denied()

            if action == ReviewAction.APPROVE:
                new_status = ClaimStatus.ARTISAN_APPROVED
                await self._claim_repo.update_claim_status(claim.id, new_status)
                latest_v = await self._claim_repo.get_latest_version(claim.lineage_id)
                if latest_v is not None:
                    promoted = await self._claim_repo.promote_version_to_approved(
                        claim.lineage_id, latest_v.version_number
                    )
                    target_version_number = (
                        promoted.version_number if promoted else latest_v.version_number
                    )
                is_canonical = True

            else:  # ReviewAction.CORRECT
                if not corrected_assertion or not corrected_assertion.strip():
                    raise ValidationError(
                        message="Corrected assertion text is required for CORRECT action",
                        code="INVALID_CORRECTION_PAYLOAD",
                    )
                new_status = ClaimStatus.ARTISAN_APPROVED
                await self._claim_repo.update_claim_assertion(
                    claim.id,
                    corrected_assertion.strip(),
                    corrected_normalized_en.strip() if corrected_normalized_en else None,
                )
                await self._claim_repo.update_claim_status(claim.id, new_status)
                new_version = await self._claim_repo.create_corrected_version(
                    claim_id=claim.id,
                    lineage_id=claim.lineage_id,
                    assertion_snapshot=corrected_assertion.strip(),
                    change_summary=commentary or "Artisan correction during epistemic review",
                    is_approved=True,
                )
                target_version_number = new_version.version_number
                is_canonical = True

            # Synchronize vector index if embedding service is configured
            if self._embedding_service is not None and is_canonical:
                try:
                    await self._embedding_service.sync_claim_embedding(claim.id)
                except Exception as emb_exc:
                    logger.warning(
                        "Embedding sync deferred or failed for approved claim %s: %s",
                        claim.id,
                        emb_exc,
                    )

        elif action == ReviewAction.VERIFY:
            # Curatorial verification / triage
            decision = self._policy_service.evaluate_contextual_policy(
                context=security_context,
                action=PolicyAction.TRIAGE_CLAIM,
                claim=claim,
            )
            decision.raise_if_denied()

            new_status = ClaimStatus.CURATOR_VERIFIED
            await self._claim_repo.update_claim_status(claim.id, new_status)
            latest_v = await self._claim_repo.get_latest_version(claim.lineage_id)
            target_version_number = latest_v.version_number if latest_v else None
            # Curatorial verification does NOT promote to canonical
            is_canonical = False

        elif action == ReviewAction.REJECT:
            # Rejection preserves negative sample
            policy_action = (
                PolicyAction.MUTATE_CLAIM
                if security_context.role == UserRole.ARTISAN
                else PolicyAction.TRIAGE_CLAIM
            )
            decision = self._policy_service.evaluate_contextual_policy(
                context=security_context,
                action=policy_action,
                claim=claim,
                caller_artisan_id=caller_artisan_id,
            )
            decision.raise_if_denied()

            new_status = ClaimStatus.REJECTED
            await self._claim_repo.update_claim_status(claim.id, new_status)
            await self._claim_repo.demote_approved_version(claim.lineage_id)
            latest_v = await self._claim_repo.get_latest_version(claim.lineage_id)
            target_version_number = latest_v.version_number if latest_v else None
            is_canonical = False

            # Purge vector index entry so rejected claims cannot be retrieved
            if self._embedding_service is not None:
                try:
                    await self._embedding_service.purge_claim_embedding(claim.id)
                except Exception as emb_exc:
                    logger.warning(
                        "Embedding purge failed for rejected claim %s: %s",
                        claim.id,
                        emb_exc,
                    )

        elif action in (
            ReviewAction.FLAG_FOR_ATTENTION,
            ReviewAction.REQUEST_CHANGES,
            ReviewAction.COMMENT,
        ):
            # Triage commentary / attention flag leaves claim status unchanged
            decision = self._policy_service.evaluate_contextual_policy(
                context=security_context,
                action=PolicyAction.TRIAGE_CLAIM,
                claim=claim,
            )
            decision.raise_if_denied()

            new_status = claim.status
            latest_v = await self._claim_repo.get_latest_version(claim.lineage_id)
            target_version_number = latest_v.version_number if latest_v else None
            is_canonical = claim.status == ClaimStatus.ARTISAN_APPROVED

        else:
            raise ValidationError(
                message=f"Unsupported review action '{action}'",
                code="UNSUPPORTED_REVIEW_ACTION",
            )

        # 6. Record Immutable Review Event
        review_event = await self._audit_repo.record_review_event(
            claim_id=claim.id,
            reviewer_id=security_context.user_id,
            reviewer_role=security_context.role.value,
            action=action.value,
            previous_status=previous_status.value,
            new_status=new_status.value,
            commentary=commentary,
        )

        # 7. Record Governance Audit Log
        audit_payload: dict[str, Any] = {
            "claim_id": str(claim.id),
            "lineage_id": str(claim.lineage_id),
            "action": action.value,
            "previous_status": previous_status.value,
            "new_status": new_status.value,
            "reviewer_role": security_context.role.value,
            "version_number": target_version_number,
            "is_canonical": is_canonical,
        }
        if commentary:
            audit_payload["commentary"] = commentary

        if self._audit_service is not None:
            await self._audit_service.record_and_stream_audit_event(
                action_type=f"CLAIM_REVIEW_{action.value}",
                resource_type="KNOWLEDGE_CLAIM",
                resource_id=claim.id,
                actor_id=security_context.user_id,
                payload=audit_payload,
                ip_address=ip_address,
                correlation_id=correlation_id,
            )
        else:
            audit_log = await self._audit_repo.record_audit_event(
                action_type=f"CLAIM_REVIEW_{action.value}",
                resource_type="KNOWLEDGE_CLAIM",
                resource_id=claim.id,
                actor_id=security_context.user_id,
                payload=audit_payload,
                ip_address=ip_address,
                correlation_id=correlation_id,
            )
            try:
                from app.core.audit import (
                    StreamedAuditEvent,
                    audit_broadcaster,
                    schedule_audit_broadcast_after_commit,
                )

                session = getattr(self._audit_repo, "_session", None)
                schedule_audit_broadcast_after_commit(
                    session=session,
                    event=StreamedAuditEvent.from_domain(audit_log, correlation_id=correlation_id),
                    broadcaster=audit_broadcaster,
                )
            except Exception as broadcast_err:
                logger.warning(
                    "Audit broadcast scheduling failed during review (non-fatal): %s",
                    str(broadcast_err),
                    extra={"correlation_id": correlation_id},
                )

        logger.info(
            "Claim review completed: claim_id=%s, action=%s, new_status=%s, reviewer_id=%s, is_canonical=%s",
            claim.id,
            action.value,
            new_status.value,
            security_context.user_id,
            is_canonical,
        )

        return ClaimReviewResult(
            claim_id=claim.id,
            status=new_status,
            action=action.value,
            reviewer_id=security_context.user_id,
            reviewer_role=security_context.role.value,
            version_number=target_version_number,
            is_canonical=is_canonical,
            commentary=commentary,
            review_event_id=review_event.id,
        )

    async def get_claim_detail(
        self,
        claim_id: uuid.UUID,
        security_context: SecurityContext,
    ) -> ClaimDetailResult:
        """Fetch complete knowledge claim details including versions, anchors, and review trail.

        Enforces PolicyAction.VIEW_CLAIM:
        - Learners and Admins cannot view unapproved drafts.
        - Artisans can only view drafts within their own workshop.
        - Curators can inspect candidate drafts across traditions.
        """
        claim = await self._claim_repo.get_claim(claim_id)
        if claim is None:
            raise NotFoundError(
                message=f"Knowledge claim '{claim_id}' not found",
                code="CLAIM_NOT_FOUND",
                details={"claim_id": str(claim_id)},
            )

        caller_artisan_id: uuid.UUID | None = None
        if security_context.role == UserRole.ARTISAN:
            artisan_profile = await self._craft_repo.get_artisan_by_user_id(
                security_context.user_id
            )
            if artisan_profile is not None:
                caller_artisan_id = artisan_profile.id

        consent_deed = await self._resolve_consent_for_claim(claim)

        decision = self._policy_service.evaluate_contextual_policy(
            context=security_context,
            action=PolicyAction.VIEW_CLAIM,
            claim=claim,
            consent=consent_deed,
            caller_artisan_id=caller_artisan_id,
        )
        decision.raise_if_denied()

        raw_versions = await self._claim_repo.list_versions_for_claim(claim.id)
        raw_anchors = await self._evidence_repo.list_anchors_for_claim(claim.id)
        raw_events = await self._audit_repo.list_review_events_for_claim(claim.id)

        versions = [
            ClaimVersionDetail(
                id=v.id,
                version_number=v.version_number,
                is_latest_version=v.is_latest_version,
                is_current_approved_version=v.is_current_approved_version,
                assertion_snapshot=v.assertion_snapshot,
                change_summary=v.change_summary,
                created_at=v.created_at,
            )
            for v in raw_versions
        ]

        evidence_anchors = [
            EvidenceAnchorDetail(
                id=a.id,
                master_media_id=a.master_media_id,
                media_segment_id=a.media_segment_id,
                transcript_id=a.transcript_id,
                keyframe_id=a.keyframe_id,
                confidence_score=a.confidence_score,
                created_at=a.created_at,
            )
            for a in raw_anchors
        ]

        review_events = [
            ReviewEventDetail(
                id=e.id,
                reviewer_id=e.reviewer_id,
                reviewer_role=e.reviewer_role,
                action=e.action,
                previous_status=e.previous_status,
                new_status=e.new_status,
                commentary=e.commentary,
                created_at=e.created_at,
            )
            for e in raw_events
        ]

        return ClaimDetailResult(
            claim=claim,
            versions=versions,
            evidence_anchors=evidence_anchors,
            review_events=review_events,
        )

    async def list_candidates(
        self,
        security_context: SecurityContext,
        tradition_id: uuid.UUID | None = None,
        status: ClaimStatus | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[KnowledgeClaim]:
        """List claims pending review or triaged.

        Restricted strictly to ARTISAN and CURATOR roles (Learners and Admins cannot view drafts).
        Artisans are scoped to their own candidates.
        """
        if security_context.role not in (UserRole.ARTISAN, UserRole.CURATOR):
            raise AuthorizationError(
                message="Only artisans and cultural curators can list candidate claims for review",
                code="INSUFFICIENT_ROLE_PERMISSIONS",
                details={"role": security_context.role.value},
            )

        filter_artisan_id: uuid.UUID | None = None
        if security_context.role == UserRole.ARTISAN:
            artisan_profile = await self._craft_repo.get_artisan_by_user_id(
                security_context.user_id
            )
            if artisan_profile is None:
                return []
            filter_artisan_id = artisan_profile.id

        return await self._claim_repo.list_candidate_claims(
            artisan_id=filter_artisan_id,
            tradition_id=tradition_id,
            status=status,
            limit=limit,
            offset=offset,
        )

    async def get_claim_history(
        self,
        claim_id: uuid.UUID,
        security_context: SecurityContext,
    ) -> list[ReviewEventDetail]:
        """List epistemic review history for a given claim."""
        detail = await self.get_claim_detail(claim_id, security_context)
        return detail.review_events
