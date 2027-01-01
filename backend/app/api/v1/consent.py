"""Artisan Consent Deed Management API Routes (/v1/consent/*).

Provides explicit, sovereign artisan consent deed creation, listing, and revocation:
- POST /v1/consent/deeds: Explicitly create a consent deed (no silent defaults).
- GET /v1/consent/deeds: List consent deeds for the authenticated artisan (or target artisan for CURATOR/ADMIN).
- POST /v1/consent/deeds/{deed_id}/revoke: Revoke an active consent deed with audit logging.

Security Invariants:
- LEARNER accounts cannot create, list, or revoke consent deeds.
- CURATOR accounts may inspect deeds for review workflows but cannot create or revoke deeds on behalf of artisans.
- Every creation and revocation records an immutable GovernanceAuditLog event.
- Silent auto-consent is strictly prohibited: allows_ai_processing, allows_evaluation_use, and
  affirmative_consent_confirmed must all be explicitly supplied (and confirmation must be True).
"""

import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, status
from pydantic import BaseModel, ConfigDict, Field

from app.api.deps import (
    get_audit_repository,
    get_consent_repository,
    get_craft_repository,
    require_role,
)
from app.core.errors import AuthorizationError, NotFoundError, ValidationError
from app.domain.consent import AccessScope, ConsentDeed, UsageRights
from app.domain.identity import SecurityContext, UserRole
from app.repositories.audit_repo import AuditRepository
from app.repositories.consent_repo import ConsentRepository
from app.repositories.craft_repo import CraftRepository

router = APIRouter(prefix="/consent", tags=["consent"])


class ConsentDeedCreateRequest(BaseModel):
    """Explicit payload for creating a sovereign artisan consent deed."""

    model_config = ConfigDict(extra="forbid")

    access_scope: AccessScope = Field(
        ...,
        description="Audience visibility tier (PUBLIC, RESEARCH_ONLY, RESTRICTED_COMMUNITY).",
    )
    usage_rights: UsageRights = Field(
        ...,
        description="Licensing tier (EDUCATIONAL_NON_COMMERCIAL, ALL_RIGHTS_RESERVED, CUSTOM_TERMS).",
    )
    allows_ai_processing: bool = Field(
        ...,
        description="Explicit artisan permission for AI signal processing/extraction.",
    )
    allows_evaluation_use: bool = Field(
        ...,
        description="Explicit artisan permission for offline evaluation benchmark inclusion.",
    )
    affirmative_consent_confirmed: bool = Field(
        ...,
        description="Must be explicitly true to affirm informed consent.",
    )
    terms_text: str | None = Field(
        default=None,
        max_length=4000,
        description="Optional custom terms or workshop notes recorded with the deed.",
    )
    tradition_id: uuid.UUID | None = Field(
        default=None,
        description="Tradition UUID used only if an ARTISAN needs initial profile provisioning.",
    )
    artisan_id: uuid.UUID | None = Field(
        default=None,
        description="Optional target artisan profile ID (must match caller unless ADMIN).",
    )
    media_asset_id: uuid.UUID | None = Field(
        default=None,
        description="Optional master media asset UUID to scope this deed.",
    )


class ConsentDeedResponse(BaseModel):
    """Wire representation of an artisan consent deed."""

    model_config = ConfigDict(from_attributes=True, frozen=True)

    id: uuid.UUID
    artisan_id: uuid.UUID
    media_asset_id: uuid.UUID | None = None
    claim_id: uuid.UUID | None = None
    access_scope: AccessScope
    usage_rights: UsageRights
    allows_ai_processing: bool
    allows_evaluation_use: bool
    terms_text: str | None = None
    is_revoked: bool
    revoked_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class ConsentDeedListResponse(BaseModel):
    """List of consent deeds scoped to an artisan profile."""

    model_config = ConfigDict(frozen=True)

    artisan_id: uuid.UUID
    deeds: list[ConsentDeedResponse]


def _to_response(deed: ConsentDeed) -> ConsentDeedResponse:
    return ConsentDeedResponse(
        id=deed.id,
        artisan_id=deed.artisan_id,
        media_asset_id=deed.media_asset_id,
        claim_id=deed.claim_id,
        access_scope=deed.access_scope,
        usage_rights=deed.usage_rights,
        allows_ai_processing=deed.allows_ai_processing,
        allows_evaluation_use=deed.allows_evaluation_use,
        terms_text=deed.terms_text,
        is_revoked=deed.is_revoked,
        revoked_at=deed.revoked_at,
        created_at=deed.created_at,
        updated_at=deed.updated_at,
    )


@router.post(
    "/deeds",
    response_model=ConsentDeedResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Explicitly create a sovereign artisan consent deed",
)
async def create_consent_deed(
    payload: ConsentDeedCreateRequest,
    request: Request,
    security_context: Annotated[
        SecurityContext, Depends(require_role(UserRole.ARTISAN, UserRole.ADMIN))
    ],
    consent_repo: Annotated[ConsentRepository, Depends(get_consent_repository)],
    craft_repo: Annotated[CraftRepository, Depends(get_craft_repository)],
    audit_repo: Annotated[AuditRepository, Depends(get_audit_repository)],
) -> ConsentDeedResponse:
    """Create a new explicit consent deed with immutable forensic audit logging."""
    if not payload.affirmative_consent_confirmed:
        raise ValidationError(
            message="Affirmative consent confirmation is required to register a consent deed.",
            code="CONSENT_CONFIRMATION_REQUIRED",
        )

    caller_profile = await craft_repo.get_artisan_by_user_id(security_context.user_id)

    if payload.artisan_id is not None:
        if security_context.role != UserRole.ADMIN and (
            caller_profile is None or caller_profile.id != payload.artisan_id
        ):
            raise AuthorizationError(
                message="Artisans may only create consent deeds for their own artisan profile.",
                code="UNAUTHORIZED_ARTISAN",
            )
        target_artisan = await craft_repo.get_artisan(payload.artisan_id)
        if target_artisan is None:
            raise NotFoundError(
                message=f"Artisan profile '{payload.artisan_id}' not found.",
                code="ARTISAN_NOT_FOUND",
            )
        target_artisan_id = target_artisan.id
    elif caller_profile is not None:
        target_artisan_id = caller_profile.id
    elif security_context.role == UserRole.ARTISAN:
        if payload.tradition_id is None:
            traditions = await craft_repo.list_traditions()
            if not traditions:
                raise ValidationError(
                    message="A craft tradition_id is required to initialize an artisan profile.",
                    code="TRADITION_REQUIRED",
                )
            tradition_id = traditions[0].id
        else:
            tradition = await craft_repo.get_tradition(payload.tradition_id)
            if tradition is None:
                raise ValidationError(
                    message=f"Craft tradition '{payload.tradition_id}' not found.",
                    code="TRADITION_NOT_FOUND",
                )
            tradition_id = tradition.id

        display_name = (
            security_context.email.split("@")[0].replace(".", " ").replace("_", " ").title()
            if security_context.email
            else security_context.username
        )
        caller_profile = await craft_repo.create_artisan(
            tradition_id=tradition_id,
            full_name=display_name,
            user_id=security_context.user_id,
            biography="Authenticated Kaivinai artisan contributor",
        )
        target_artisan_id = caller_profile.id
    else:
        raise ValidationError(
            message="Target artisan_id is required when an ADMIN creates a consent deed.",
            code="ARTISAN_ID_REQUIRED",
        )

    cleaned_terms = payload.terms_text.strip() if payload.terms_text else None
    deed = await consent_repo.create_deed(
        artisan_id=target_artisan_id,
        access_scope=payload.access_scope,
        usage_rights=payload.usage_rights,
        media_asset_id=payload.media_asset_id,
        allows_ai_processing=payload.allows_ai_processing,
        allows_evaluation_use=payload.allows_evaluation_use,
        terms_text=cleaned_terms,
    )

    correlation_id = getattr(request.state, "correlation_id", None)
    client_ip = request.client.host if request.client else None
    await audit_repo.record_audit_event(
        action_type="CONSENT_DEED_CREATED",
        resource_type="consent_deed",
        resource_id=deed.id,
        actor_id=security_context.user_id,
        payload={
            "artisan_id": str(target_artisan_id),
            "access_scope": deed.access_scope.value,
            "usage_rights": deed.usage_rights.value,
            "allows_ai_processing": deed.allows_ai_processing,
            "allows_evaluation_use": deed.allows_evaluation_use,
            "media_asset_id": str(deed.media_asset_id) if deed.media_asset_id else None,
        },
        ip_address=client_ip,
        correlation_id=correlation_id,
    )

    return _to_response(deed)


@router.get(
    "/deeds",
    response_model=ConsentDeedListResponse,
    status_code=status.HTTP_200_OK,
    summary="List consent deeds for an artisan profile",
)
async def list_consent_deeds(
    security_context: Annotated[
        SecurityContext,
        Depends(require_role(UserRole.ARTISAN, UserRole.CURATOR, UserRole.ADMIN)),
    ],
    consent_repo: Annotated[ConsentRepository, Depends(get_consent_repository)],
    craft_repo: Annotated[CraftRepository, Depends(get_craft_repository)],
    artisan_id: Annotated[
        uuid.UUID | None, Query(description="Target artisan profile UUID")
    ] = None,
    include_revoked: Annotated[
        bool, Query(description="Include previously revoked consent deeds")
    ] = False,
) -> ConsentDeedListResponse:
    """List consent deeds scoped strictly by caller role and artisan ownership."""
    caller_profile = await craft_repo.get_artisan_by_user_id(security_context.user_id)

    if security_context.role == UserRole.ARTISAN:
        if caller_profile is None:
            raise NotFoundError(
                message="No artisan profile found for this account yet. Create a consent deed to initialize your profile.",
                code="ARTISAN_PROFILE_NOT_FOUND",
            )
        if artisan_id is not None and artisan_id != caller_profile.id:
            raise AuthorizationError(
                message="Artisans may only view consent deeds belonging to their own profile.",
                code="UNAUTHORIZED_ARTISAN",
            )
        target_artisan_id = caller_profile.id
    else:
        if artisan_id is not None:
            target_artisan_id = artisan_id
        elif caller_profile is not None:
            target_artisan_id = caller_profile.id
        else:
            raise ValidationError(
                message="Specify artisan_id query parameter to list deeds as Curator or Admin.",
                code="ARTISAN_ID_REQUIRED",
            )

    deeds = (
        await consent_repo.list_all_deeds_for_artisan(target_artisan_id)
        if include_revoked
        else await consent_repo.list_active_deeds_for_artisan(target_artisan_id)
    )
    return ConsentDeedListResponse(
        artisan_id=target_artisan_id,
        deeds=[_to_response(d) for d in deeds],
    )


@router.post(
    "/deeds/{deed_id}/revoke",
    response_model=ConsentDeedResponse,
    status_code=status.HTTP_200_OK,
    summary="Revoke an active artisan consent deed",
)
async def revoke_consent_deed(
    deed_id: uuid.UUID,
    request: Request,
    security_context: Annotated[
        SecurityContext, Depends(require_role(UserRole.ARTISAN, UserRole.ADMIN))
    ],
    consent_repo: Annotated[ConsentRepository, Depends(get_consent_repository)],
    craft_repo: Annotated[CraftRepository, Depends(get_craft_repository)],
    audit_repo: Annotated[AuditRepository, Depends(get_audit_repository)],
) -> ConsentDeedResponse:
    """Revoke an existing consent deed and append an immutable audit log record."""
    existing = await consent_repo.get_deed(deed_id)
    if existing is None:
        raise NotFoundError(
            message=f"Consent deed '{deed_id}' not found.",
            code="CONSENT_DEED_NOT_FOUND",
        )

    if security_context.role != UserRole.ADMIN:
        caller_profile = await craft_repo.get_artisan_by_user_id(security_context.user_id)
        if caller_profile is None or existing.artisan_id != caller_profile.id:
            raise AuthorizationError(
                message="Artisans may only revoke their own consent deeds.",
                code="UNAUTHORIZED_CONSENT_DEED",
            )

    if existing.is_revoked:
        return _to_response(existing)

    revoked = await consent_repo.revoke_deed(deed_id)
    if revoked is None:
        raise NotFoundError(
            message=f"Consent deed '{deed_id}' not found.",
            code="CONSENT_DEED_NOT_FOUND",
        )

    correlation_id = getattr(request.state, "correlation_id", None)
    client_ip = request.client.host if request.client else None
    await audit_repo.record_audit_event(
        action_type="CONSENT_DEED_REVOKED",
        resource_type="consent_deed",
        resource_id=revoked.id,
        actor_id=security_context.user_id,
        payload={
            "artisan_id": str(revoked.artisan_id),
            "revoked_at": revoked.revoked_at.isoformat() if revoked.revoked_at else None,
        },
        ip_address=client_ip,
        correlation_id=correlation_id,
    )

    return _to_response(revoked)
