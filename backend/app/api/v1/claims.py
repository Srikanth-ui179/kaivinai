"""Knowledge Claims & Retrieval API Routes (/v1/claims/*).

Fulfills Phase 5 Section 10, Phase 10 Sections 6 & 10, and Phase 12 Security:
- GET /v1/claims: List approved canonical claims with pagination and craft filters.
- GET /v1/claims/{claim_id}: Get approved claim details with bound evidence anchors.
- GET /v1/claims/{claim_id}/history: Get version history of a knowledge claim.
- GET /v1/claims/{claim_id}/relationships: Get directed multi-artisan relational graph edges.
- POST /v1/claims/search & POST /v1/claims/retrieve: Execute hybrid lexical + vector retrieval.
- Strict Invariant: Unapproved candidates are NEVER exposed to learners (Phase 10 Section 6.2).
"""

import logging
import uuid
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field

from app.adapters.storage.evidence_token import generate_evidence_token
from app.api.deps import (
    get_claim_repository,
    get_evidence_repository,
    get_optional_security_context,
    get_retrieval_service,
    get_security_context,
)
from app.core.errors import NotFoundError
from app.domain.claims import ClaimStatus, KnowledgeClaim
from app.domain.identity import SecurityContext
from app.domain.retrieval import FusionStrategy, RetrievalQuery
from app.repositories.claim_repo import ClaimRepository
from app.repositories.evidence_repo import EvidenceRepository
from app.services.retrieval_service import RetrievalService
from app.services.review_service import ClaimVersionDetail

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/claims", tags=["claims"])


# =============================================================================
# Request & Response Schemas matching Phase 10 Section 26.4 & 26.5
# =============================================================================


class EvidenceAnchorResponse(BaseModel):
    """Bound evidence anchor for an approved knowledge claim."""

    model_config = ConfigDict(extra="forbid")

    evidence_ref: str
    media_type: Literal["VIDEO", "AUDIO", "IMAGE", "TRANSCRIPT"]
    temporal_bounds: tuple[int, int] | None = None
    spatial_bounds: list[float] | None = None
    transcript_excerpt: str | None = None


class KnowledgeClaimResponse(BaseModel):
    """Canonical knowledge claim response conforming to Phase 10 Section 26.4."""

    model_config = ConfigDict(extra="forbid")

    claim_id: str
    version: str
    assertion_native: str
    assertion_normalized_en: str | None = None
    language: str = "tam"
    tradition_id: str
    artisan_id: str
    claim_type: str
    lifecycle_status: str
    is_current_approved_version: bool
    evidence_anchors: list[EvidenceAnchorResponse] = Field(default_factory=list)
    created_at: datetime


class ClaimsListResponse(BaseModel):
    """Paginated list of canonical approved claims."""

    model_config = ConfigDict(extra="forbid")

    claims: list[KnowledgeClaimResponse]
    total: int
    limit: int
    offset: int


class ClaimRelationshipResponse(BaseModel):
    """Directed relational edge between claims."""

    model_config = ConfigDict(extra="forbid")

    relationship_id: str
    source_claim_id: str
    target_claim_id: str
    relationship_type: str
    description: str | None = None


class ClaimRelationshipsResponse(BaseModel):
    """Directed graph edges connecting a target claim to related claims."""

    model_config = ConfigDict(extra="forbid")

    claim_id: str
    relationships: list[ClaimRelationshipResponse]


class RetrievalRequest(BaseModel):
    """Learner or researcher inquiry payload for candidate retrieval."""

    model_config = ConfigDict(extra="forbid")

    query_text: str = Field(..., min_length=1, description="Natural-language query string")
    query_language: Literal["tam", "eng", "tanglish"] = "tam"
    craft_scope: str | None = Field(default=None, description="Optional craft tradition code or ID")
    max_candidates: int = Field(
        default=5, ge=1, le=20, description="Upper bound on returned claims"
    )
    include_variations: bool = Field(
        default=True, description="Whether to traverse comparative edges"
    )


class RetrievalResponse(BaseModel):
    """Provenance-tracked retrieval response conforming to Phase 10 Section 26.5."""

    model_config = ConfigDict(extra="forbid")

    retrieval_trace_id: str
    claims: list[KnowledgeClaimResponse]
    evidence_bundle_ref: str
    candidate_count: int


# =============================================================================
# Helper Functions
# =============================================================================


async def _hydrate_claim_response(
    claim: KnowledgeClaim,
    claim_repo: ClaimRepository,
    evidence_repo: EvidenceRepository,
) -> KnowledgeClaimResponse:
    """Hydrate a domain KnowledgeClaim entity into a typed KnowledgeClaimResponse."""
    # Resolve approved version number
    approved_ver = await claim_repo.get_current_approved_version(claim.lineage_id)
    version_str = str(approved_ver.version_number) if approved_ver else "1.0"
    is_curr_approved = approved_ver is not None and approved_ver.claim_id == claim.id

    # Resolve bound evidence anchors
    anchors = await evidence_repo.list_anchors_for_claim(claim.id)
    anchor_responses: list[EvidenceAnchorResponse] = []

    for anchor in anchors:
        token = generate_evidence_token(
            master_media_id=anchor.master_media_id,
            claim_id=claim.id,
            media_segment_id=anchor.media_segment_id,
            keyframe_id=anchor.keyframe_id,
        )

        temporal: tuple[int, int] | None = None
        spatial: list[float] | None = None
        transcript_text: str | None = None

        if anchor.media_segment_id:
            seg = await evidence_repo.get_segment(anchor.media_segment_id)
            if seg:
                temporal = (seg.start_ms, seg.end_ms)

        if anchor.keyframe_id:
            kf = await evidence_repo.get_keyframe(anchor.keyframe_id)
            if kf and kf.box_x is not None:
                spatial = [
                    float(kf.box_x),
                    float(kf.box_y or 0.0),
                    float(kf.box_w or 1.0),
                    float(kf.box_h or 1.0),
                ]

        if anchor.transcript_id:
            tr = await evidence_repo.get_transcript(anchor.transcript_id)
            if tr:
                transcript_text = tr.text_vernacular

        media_type_str: Literal["VIDEO", "AUDIO", "IMAGE", "TRANSCRIPT"] = "VIDEO"
        master = await evidence_repo.get_master_media(anchor.master_media_id)
        if master:
            raw_type = master.media_type.value.upper()
            if raw_type in {"VIDEO", "AUDIO", "IMAGE", "TRANSCRIPT"}:
                media_type_str = raw_type  # type: ignore[assignment]

        anchor_responses.append(
            EvidenceAnchorResponse(
                evidence_ref=token,
                media_type=media_type_str,
                temporal_bounds=temporal,
                spatial_bounds=spatial,
                transcript_excerpt=transcript_text,
            )
        )

    return KnowledgeClaimResponse(
        claim_id=str(claim.id),
        version=version_str,
        assertion_native=claim.assertion_original,
        assertion_normalized_en=claim.assertion_normalized_en,
        language="tam",
        tradition_id=str(claim.tradition_id),
        artisan_id=str(claim.artisan_id),
        claim_type=claim.claim_type.value,
        lifecycle_status=claim.status.value,
        is_current_approved_version=is_curr_approved,
        evidence_anchors=anchor_responses,
        created_at=claim.created_at,
    )


# =============================================================================
# Endpoint Handlers
# =============================================================================


@router.get(
    "",
    response_model=ClaimsListResponse,
    summary="List approved canonical knowledge claims",
    description="Returns verified artisan-approved craft knowledge claims with pagination.",
)
async def list_approved_claims(
    claim_repo: Annotated[ClaimRepository, Depends(get_claim_repository)],
    evidence_repo: Annotated[EvidenceRepository, Depends(get_evidence_repository)],
    tradition_id: Annotated[
        uuid.UUID | None, Query(description="Filter by craft tradition UUID")
    ] = None,
    craft_category: Annotated[str | None, Query(description="Optional category filter")] = None,
    limit: Annotated[int, Query(ge=1, le=100, description="Page limit")] = 20,
    offset: Annotated[int, Query(ge=0, description="Page offset")] = 0,
) -> ClaimsListResponse:
    claims, total = await claim_repo.list_approved_claims(
        tradition_id=tradition_id,
        craft_category=craft_category,
        limit=limit,
        offset=offset,
    )

    responses: list[KnowledgeClaimResponse] = []
    for c in claims:
        responses.append(await _hydrate_claim_response(c, claim_repo, evidence_repo))

    return ClaimsListResponse(
        claims=responses,
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/{claim_id}",
    response_model=KnowledgeClaimResponse,
    summary="Get approved knowledge claim detail",
    description="Retrieve full details and bound evidence anchors for an approved claim.",
)
async def get_claim_detail(
    claim_id: uuid.UUID,
    claim_repo: Annotated[ClaimRepository, Depends(get_claim_repository)],
    evidence_repo: Annotated[EvidenceRepository, Depends(get_evidence_repository)],
) -> KnowledgeClaimResponse:
    claim = await claim_repo.get_claim(claim_id)
    if claim is None or claim.status != ClaimStatus.ARTISAN_APPROVED:
        raise NotFoundError(
            message=f"Approved knowledge claim '{claim_id}' not found.",
            code="CLAIM_NOT_FOUND",
            details={"claim_id": str(claim_id)},
        )

    return await _hydrate_claim_response(claim, claim_repo, evidence_repo)


@router.get(
    "/{claim_id}/history",
    response_model=list[ClaimVersionDetail],
    summary="Get chronological version history for a claim",
    description="Retrieve all historical iterations and assertion snapshots for a knowledge claim.",
)
async def get_claim_history(
    claim_id: uuid.UUID,
    claim_repo: Annotated[ClaimRepository, Depends(get_claim_repository)],
    security_context: Annotated[SecurityContext, Depends(get_security_context)],
) -> list[ClaimVersionDetail]:
    claim = await claim_repo.get_claim(claim_id)
    if claim is None:
        raise NotFoundError(
            message=f"Knowledge claim '{claim_id}' not found.",
            code="CLAIM_NOT_FOUND",
            details={"claim_id": str(claim_id)},
        )

    versions = await claim_repo.list_versions_for_claim(claim_id)
    return [
        ClaimVersionDetail(
            id=v.id,
            version_number=v.version_number,
            assertion_snapshot=v.assertion_snapshot,
            change_summary=v.change_summary,
            is_latest_version=v.is_latest_version,
            is_current_approved_version=v.is_current_approved_version,
            created_at=v.created_at,
        )
        for v in versions
    ]


@router.get(
    "/{claim_id}/relationships",
    response_model=ClaimRelationshipsResponse,
    summary="Get relational edges for a claim",
    description="Returns comparative, corroborative, and divergent edges connected to this claim.",
)
async def get_claim_relationships(
    claim_id: uuid.UUID,
    claim_repo: Annotated[ClaimRepository, Depends(get_claim_repository)],
    relationship_types: Annotated[list[str] | None, Query()] = None,
) -> ClaimRelationshipsResponse:
    claim = await claim_repo.get_claim(claim_id)
    if claim is None:
        raise NotFoundError(
            message=f"Knowledge claim '{claim_id}' not found.",
            code="CLAIM_NOT_FOUND",
            details={"claim_id": str(claim_id)},
        )

    edges = await claim_repo.list_relationships_for_claim(claim_id)
    type_filter = set(relationship_types) if relationship_types else None

    filtered_edges: list[ClaimRelationshipResponse] = []
    for edge in edges:
        if type_filter and edge.relationship_type.value not in type_filter:
            continue
        filtered_edges.append(
            ClaimRelationshipResponse(
                relationship_id=str(edge.id),
                source_claim_id=str(edge.source_claim_id),
                target_claim_id=str(edge.target_claim_id),
                relationship_type=edge.relationship_type.value,
                description=edge.description,
            )
        )

    return ClaimRelationshipsResponse(
        claim_id=str(claim_id),
        relationships=filtered_edges,
    )


@router.post(
    "/search",
    response_model=RetrievalResponse,
    summary="Execute hybrid knowledge retrieval",
    description="Retrieve approved, evidence-grounded knowledge claims using hybrid FTS and vector search.",
)
@router.post(
    "/retrieve",
    response_model=RetrievalResponse,
    include_in_schema=False,
)
async def search_claims(
    request: RetrievalRequest,
    retrieval_service: Annotated[RetrievalService, Depends(get_retrieval_service)],
    claim_repo: Annotated[ClaimRepository, Depends(get_claim_repository)],
    evidence_repo: Annotated[EvidenceRepository, Depends(get_evidence_repository)],
    security_context: Annotated[
        SecurityContext | None, Depends(get_optional_security_context)
    ] = None,
) -> RetrievalResponse:
    tradition_uuid: uuid.UUID | None = None
    if request.craft_scope:
        try:
            tradition_uuid = uuid.UUID(request.craft_scope)
        except ValueError:
            tradition_uuid = None

    query = RetrievalQuery(
        query_text=request.query_text,
        tradition_id=tradition_uuid,
        top_k=request.max_candidates,
        fusion_strategy=FusionStrategy.RRF,
    )

    result = await retrieval_service.retrieve_candidates(query, security_context=security_context)

    claims_responses: list[KnowledgeClaimResponse] = []
    for candidate in result.candidates:
        c = await claim_repo.get_claim(candidate.claim_id)
        if c:
            claims_responses.append(await _hydrate_claim_response(c, claim_repo, evidence_repo))

    bundle_ref = f"bundle_ref_{result.trace_id[:12]}"

    return RetrievalResponse(
        retrieval_trace_id=result.trace_id,
        claims=claims_responses,
        evidence_bundle_ref=bundle_ref,
        candidate_count=len(claims_responses),
    )
