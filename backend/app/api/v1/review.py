"""Epistemic Review API Routes (/v1/review/*).

Fulfills Phase 4 Section 13, Phase 10 Section 14, Phase 12 Security & Governance:
- POST /v1/review/claims/{claim_id}: Submit epistemic or curatorial review decision.
- GET /v1/review/candidates: List candidate knowledge claims pending review.
- GET /v1/review/claims/{claim_id}: Get claim details, historical versions, and evidence anchors.
- GET /v1/review/claims/{claim_id}/history: Get chronological review audit events for a claim.
- Idempotency Key header caching in Redis for 24 hours per Phase 10 Section 18.1.
- Strict Cultural Epistemic Sovereignty: Artisans hold exclusive canonical approval authority.
"""

import hashlib
import json
import logging
import uuid
from datetime import datetime
from typing import Annotated

import redis.asyncio as aioredis
from fastapi import (
    APIRouter,
    Depends,
    Header,
    Query,
    Request,
    Response,
    status,
)
from pydantic import BaseModel, ConfigDict, Field

from app.api.deps import (
    get_redis,
    get_review_service,
    get_security_context,
)
from app.core.errors import ConflictError
from app.domain.claims import ClaimStatus
from app.domain.governance import ReviewAction
from app.domain.identity import SecurityContext
from app.services.review_service import (
    ClaimVersionDetail,
    EvidenceAnchorDetail,
    ReviewEventDetail,
    ReviewService,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/review", tags=["review"])

IDEMPOTENCY_TTL_SECONDS = 86400  # 24 hours


class ClaimReviewRequest(BaseModel):
    """Payload for submitting a review decision on a knowledge claim."""

    model_config = ConfigDict(extra="forbid")

    action: ReviewAction
    commentary: str | None = None
    corrected_assertion: str | None = None
    corrected_normalized_en: str | None = None


class ClaimReviewResponse(BaseModel):
    """Response payload for a recorded review decision."""

    model_config = ConfigDict(extra="forbid")

    claim_id: uuid.UUID
    status: ClaimStatus
    action: str
    reviewer_id: uuid.UUID
    reviewer_role: str
    version_number: int | None = None
    is_canonical: bool
    commentary: str | None = None
    review_event_id: uuid.UUID


class KnowledgeClaimResponse(BaseModel):
    """Summary of a knowledge claim domain entity."""

    model_config = ConfigDict(extra="forbid")

    id: uuid.UUID
    lineage_id: uuid.UUID
    artisan_id: uuid.UUID
    tradition_id: uuid.UUID
    claim_type: str
    assertion_original: str
    assertion_normalized_en: str | None = None
    status: ClaimStatus
    created_at: datetime
    updated_at: datetime


class ClaimDetailResponse(BaseModel):
    """Comprehensive detail of a knowledge claim including versions, anchors, and history."""

    model_config = ConfigDict(extra="forbid")

    claim: KnowledgeClaimResponse
    versions: list[ClaimVersionDetail] = Field(default_factory=list)
    evidence_anchors: list[EvidenceAnchorDetail] = Field(default_factory=list)
    review_events: list[ReviewEventDetail] = Field(default_factory=list)


class CandidateClaimsListResponse(BaseModel):
    """Paginated list of candidate knowledge claims."""

    model_config = ConfigDict(extra="forbid")

    items: list[KnowledgeClaimResponse]
    total: int
    limit: int
    offset: int


class ReviewEventResponse(BaseModel):
    """Individual review event audit log entry."""

    model_config = ConfigDict(extra="forbid")

    id: uuid.UUID
    reviewer_id: uuid.UUID
    reviewer_role: str
    action: str
    previous_status: str
    new_status: str
    commentary: str | None = None
    created_at: datetime


async def _check_idempotency_cache(
    redis_client: aioredis.Redis,
    user_id: uuid.UUID,
    operation: str,
    idempotency_key: str | None,
    request_fingerprint: str,
    response: Response,
) -> dict[str, object] | None:
    """Retrieve cached idempotent response payload if present."""
    if not idempotency_key:
        return None
    try:
        cache_key = f"kaivinai:idempotency:{user_id}:{operation}:{idempotency_key}"
        cached = await redis_client.get(cache_key)
        if cached:
            parsed = json.loads(cached)
            cached_fingerprint = parsed.get("fingerprint")
            if cached_fingerprint and cached_fingerprint != request_fingerprint:
                raise ConflictError(
                    message="Idempotency key already in use with a different request payload.",
                    code="IDEMPOTENCY_CONFLICT",
                    details={
                        "idempotency_key": idempotency_key,
                        "operation": operation,
                    },
                )
            response.headers["X-Cache-Lookup"] = "HIT"
            result: dict[str, object] = parsed.get("data", parsed)
            return result
    except ConflictError:
        raise
    except Exception as exc:
        logger.warning("Redis idempotency cache lookup failed: %s", exc)
    response.headers["X-Cache-Lookup"] = "MISS"
    return None


async def _cache_idempotency_result(
    redis_client: aioredis.Redis,
    user_id: uuid.UUID,
    operation: str,
    idempotency_key: str | None,
    request_fingerprint: str,
    data: dict[str, object],
) -> None:
    """Cache successful idempotent response in Redis for 24 hours."""
    if not idempotency_key:
        return
    try:
        cache_key = f"kaivinai:idempotency:{user_id}:{operation}:{idempotency_key}"
        entry = {
            "fingerprint": request_fingerprint,
            "data": data,
        }
        await redis_client.setex(
            cache_key,
            IDEMPOTENCY_TTL_SECONDS,
            json.dumps(entry, default=str),
        )
    except Exception as exc:
        logger.warning("Redis idempotency cache write failed: %s", exc)


@router.post(
    "/claims/{claim_id}",
    response_model=ClaimReviewResponse,
    status_code=status.HTTP_200_OK,
    summary="Submit an epistemic or curatorial review decision for a claim",
)
async def submit_claim_review(
    claim_id: uuid.UUID,
    payload: ClaimReviewRequest,
    security_context: Annotated[SecurityContext, Depends(get_security_context)],
    review_service: Annotated[ReviewService, Depends(get_review_service)],
    redis_client: Annotated[aioredis.Redis, Depends(get_redis)],
    request: Request,
    response: Response,
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
    correlation_id: Annotated[str | None, Header(alias="X-Correlation-ID")] = None,
) -> ClaimReviewResponse:
    """Submit a review decision for a knowledge claim.

    Artisans can APPROVE or CORRECT candidate claims into canonical knowledge.
    Curators can VERIFY, REJECT, or FLAG candidate claims without canonical promotion.
    Idempotency-Key header is supported with 24-hour Redis caching.
    """
    fingerprint_raw = f"{claim_id}:{payload.model_dump_json()}"
    fingerprint = hashlib.sha256(fingerprint_raw.encode("utf-8")).hexdigest()

    cached = await _check_idempotency_cache(
        redis_client=redis_client,
        user_id=security_context.user_id,
        operation=f"review_claim_{claim_id}",
        idempotency_key=idempotency_key,
        request_fingerprint=fingerprint,
        response=response,
    )
    if cached is not None:
        return ClaimReviewResponse.model_validate(cached)

    client_ip = request.client.host if request.client else None

    result = await review_service.submit_claim_review(
        claim_id=claim_id,
        action=payload.action,
        security_context=security_context,
        commentary=payload.commentary,
        corrected_assertion=payload.corrected_assertion,
        corrected_normalized_en=payload.corrected_normalized_en,
        correlation_id=correlation_id,
        ip_address=client_ip,
    )

    response_data = ClaimReviewResponse(
        claim_id=result.claim_id,
        status=result.status,
        action=result.action,
        reviewer_id=result.reviewer_id,
        reviewer_role=result.reviewer_role,
        version_number=result.version_number,
        is_canonical=result.is_canonical,
        commentary=result.commentary,
        review_event_id=result.review_event_id,
    )

    await _cache_idempotency_result(
        redis_client=redis_client,
        user_id=security_context.user_id,
        operation=f"review_claim_{claim_id}",
        idempotency_key=idempotency_key,
        request_fingerprint=fingerprint,
        data=response_data.model_dump(mode="json"),
    )

    return response_data


@router.get(
    "/candidates",
    response_model=CandidateClaimsListResponse,
    status_code=status.HTTP_200_OK,
    summary="List candidate knowledge claims pending review or verification",
)
async def list_candidate_claims(
    security_context: Annotated[SecurityContext, Depends(get_security_context)],
    review_service: Annotated[ReviewService, Depends(get_review_service)],
    tradition_id: uuid.UUID | None = None,
    claim_status: Annotated[ClaimStatus | None, Query(alias="status")] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> CandidateClaimsListResponse:
    """List candidate claims pending review or verification.

    Restricted strictly to ARTISAN and CURATOR roles.
    Artisans are automatically scoped to claims created for their profile.
    """
    claims = await review_service.list_candidates(
        security_context=security_context,
        tradition_id=tradition_id,
        status=claim_status,
        limit=limit,
        offset=offset,
    )

    items = [
        KnowledgeClaimResponse(
            id=c.id,
            lineage_id=c.lineage_id,
            artisan_id=c.artisan_id,
            tradition_id=c.tradition_id,
            claim_type=c.claim_type.value,
            assertion_original=c.assertion_original,
            assertion_normalized_en=c.assertion_normalized_en,
            status=c.status,
            created_at=c.created_at,
            updated_at=c.updated_at,
        )
        for c in claims
    ]

    return CandidateClaimsListResponse(
        items=items,
        total=len(items),
        limit=limit,
        offset=offset,
    )


@router.get(
    "/claims/{claim_id}",
    response_model=ClaimDetailResponse,
    status_code=status.HTTP_200_OK,
    summary="Retrieve complete details for a knowledge claim including versions and evidence anchors",
)
async def get_claim_detail(
    claim_id: uuid.UUID,
    security_context: Annotated[SecurityContext, Depends(get_security_context)],
    review_service: Annotated[ReviewService, Depends(get_review_service)],
) -> ClaimDetailResponse:
    """Retrieve full details of a knowledge claim.

    Includes current assertions, historical versions, primary evidence anchors, and review history.
    Enforces contextual authorization: unapproved drafts are not accessible to Learners or Admins.
    """
    detail = await review_service.get_claim_detail(
        claim_id=claim_id,
        security_context=security_context,
    )

    claim_response = KnowledgeClaimResponse(
        id=detail.claim.id,
        lineage_id=detail.claim.lineage_id,
        artisan_id=detail.claim.artisan_id,
        tradition_id=detail.claim.tradition_id,
        claim_type=detail.claim.claim_type.value,
        assertion_original=detail.claim.assertion_original,
        assertion_normalized_en=detail.claim.assertion_normalized_en,
        status=detail.claim.status,
        created_at=detail.claim.created_at,
        updated_at=detail.claim.updated_at,
    )

    return ClaimDetailResponse(
        claim=claim_response,
        versions=detail.versions,
        evidence_anchors=detail.evidence_anchors,
        review_events=detail.review_events,
    )


@router.get(
    "/claims/{claim_id}/history",
    response_model=list[ReviewEventResponse],
    status_code=status.HTTP_200_OK,
    summary="List historical review decisions recorded for a knowledge claim",
)
async def get_claim_review_history(
    claim_id: uuid.UUID,
    security_context: Annotated[SecurityContext, Depends(get_security_context)],
    review_service: Annotated[ReviewService, Depends(get_review_service)],
) -> list[ReviewEventResponse]:
    """Retrieve chronological review audit trail for a knowledge claim."""
    history = await review_service.get_claim_history(
        claim_id=claim_id,
        security_context=security_context,
    )

    return [
        ReviewEventResponse(
            id=event.id,
            reviewer_id=event.reviewer_id,
            reviewer_role=event.reviewer_role,
            action=event.action,
            previous_status=event.previous_status,
            new_status=event.new_status,
            commentary=event.commentary,
            created_at=event.created_at,
        )
        for event in history
    ]
