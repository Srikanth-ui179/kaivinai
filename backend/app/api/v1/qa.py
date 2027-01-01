"""Grounded Q&A Generation API Routes (/v1/qa/*).

Fulfills Phase 6 Section 11, Phase 10 Section 11 & 17.2, and Phase 12 Security:
- POST /v1/qa/query: Synthesize evidence-grounded answers with independent validation.
- Strict Firewall Boundary: Phase 6 service maintains zero DB or storage vault access;
  retrieval and candidate bounding occur prior to firewall ingress.
- First-Class Domain Abstention: Missing or contradictory evidence returns status=ABSTAINED
  with structured evidentiary gap explanation rather than infrastructure error.
- Non-Leakage Invariant: Exclusively opaque evidence_ref tokens emitted in citations.
"""

import logging
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, ConfigDict, Field

from app.api.deps import (
    get_evidence_service,
    get_grounded_qa_service,
    get_optional_security_context,
    get_retrieval_service,
)
from app.core.config import get_settings
from app.domain.craft import resolve_tradition_id
from app.domain.identity import SecurityContext
from app.domain.retrieval import FusionStrategy, RetrievalQuery
from app.services.evidence_service import EvidenceService
from app.services.grounded_qa_service import GroundedQAService
from app.services.retrieval_service import RetrievalService

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/qa", tags=["qa"])


# =============================================================================
# Request & Response Schemas matching Phase 10 Section 26.6
# =============================================================================


class GroundedGenerationRequest(BaseModel):
    """Learner craft inquiry payload for grounded generation."""

    model_config = ConfigDict(extra="forbid")

    raw_query: str = Field(..., min_length=1, description="Natural-language learner inquiry")
    target_language: Literal["tam", "eng"] = Field(
        default="tam", description="Desired answer language"
    )
    craft_scope: str | None = Field(default=None, description="Optional craft tradition code or ID")
    retrieval_trace_id: str | None = Field(
        default=None, description="Optional preexisting retrieval trace"
    )


class PropositionBinding(BaseModel):
    """Atomic proposition bound to evidence citations and entailment verification."""

    model_config = ConfigDict(extra="forbid")

    proposition_text: str
    claim_id: str
    evidence_ref: str
    entailment_status: Literal["ENTAILED", "NEUTRAL", "CONTRADICTED"]


class GroundedAnswerResponse(BaseModel):
    """Validated grounded answer response conforming to Phase 10 Section 26.6."""

    model_config = ConfigDict(extra="forbid")

    answer_text: str | None
    answer_status: Literal["FULLY_GROUNDED", "PARTIALLY_GROUNDED", "ABSTAINED"]
    propositions: list[PropositionBinding] = Field(default_factory=list)
    variation_summary: str | None = None
    abstention_detail: dict[str, Any] | None = None
    retrieval_trace_id: str
    generation_trace_id: str


# =============================================================================
# Endpoint Handlers
# =============================================================================


@router.post(
    "/query",
    response_model=GroundedAnswerResponse,
    summary="Synthesize grounded craft answer",
    description="Generates an authoritative answer derived strictly from verified artisan evidence.",
)
async def synthesize_grounded_answer(
    request: GroundedGenerationRequest,
    response: Response,
    retrieval_service: Annotated[RetrievalService, Depends(get_retrieval_service)],
    evidence_service: Annotated[EvidenceService, Depends(get_evidence_service)],
    grounded_qa_service: Annotated[GroundedQAService, Depends(get_grounded_qa_service)],
    security_context: Annotated[
        SecurityContext | None, Depends(get_optional_security_context)
    ] = None,
) -> GroundedAnswerResponse:
    settings = get_settings()
    response.headers["X-AI-Generation-Provider"] = settings.GENERATION_PROVIDER
    response.headers["X-AI-Embedding-Provider"] = settings.EMBEDDING_PROVIDER
    response.headers["X-AI-Validation-Provider"] = settings.VALIDATION_PROVIDER
    response.headers["X-AI-Generation-Model"] = (
        settings.GEMINI_MODEL if settings.GENERATION_PROVIDER == "gemini" else "mock"
    )
    # 1. Candidate Discovery via Phase 5 Retrieval Engine
    tradition_uuid = resolve_tradition_id(request.craft_scope)

    retrieval_query = RetrievalQuery(
        query_text=request.raw_query,
        tradition_id=tradition_uuid,
        top_k=5,
        fusion_strategy=FusionStrategy.RRF,
    )

    retrieval_result = await retrieval_service.retrieve_candidates(
        query=retrieval_query,
        security_context=security_context,
    )

    # 2. Candidate Bounding and Late Evidence Assembly
    bundle = await evidence_service.assemble_evidence_bundle(
        retrieval_result=retrieval_result,
        security_context=security_context,
        craft_scope=request.craft_scope,
    )

    # 3. Grounded Synthesis across the Strict Generation Firewall
    grounded_answer = await grounded_qa_service.synthesize_and_validate(
        evidence_bundle=bundle,
        query=request.raw_query,
        target_language=request.target_language,
        security_context=security_context,
    )

    # 4. Map Proposition Bindings
    proposition_bindings: list[PropositionBinding] = []
    citation_map = {c.citation_index: c for c in grounded_answer.citations}

    for prop in grounded_answer.propositions:
        # Resolve associated claim_id and evidence_ref from citations
        claim_id_str = "claim_unknown"
        evidence_ref_str = "ev_unknown"

        if prop.citation_indices and prop.citation_indices[0] in citation_map:
            cit = citation_map[prop.citation_indices[0]]
            claim_id_str = cit.claim_id
            evidence_ref_str = cit.evidence_ref
        elif prop.supporting_claim_ids and prop.supporting_evidence_refs:
            claim_id_str = prop.supporting_claim_ids[0]
            evidence_ref_str = prop.supporting_evidence_refs[0]
        elif grounded_answer.citations:
            claim_id_str = grounded_answer.citations[0].claim_id
            evidence_ref_str = grounded_answer.citations[0].evidence_ref

        entailment_status_str: Literal["ENTAILED", "NEUTRAL", "CONTRADICTED"] = "ENTAILED"
        if prop.entailment_status:
            raw_status = prop.entailment_status.value.upper()
            if raw_status in {"ENTAILED", "NEUTRAL", "CONTRADICTED"}:
                entailment_status_str = raw_status  # type: ignore[assignment]

        proposition_bindings.append(
            PropositionBinding(
                proposition_text=prop.text,
                claim_id=claim_id_str,
                evidence_ref=evidence_ref_str,
                entailment_status=entailment_status_str,
            )
        )

    # 5. Build Abstention Detail Payload if applicable
    abstention_detail: dict[str, Any] | None = None
    if grounded_answer.abstention:
        ap = grounded_answer.abstention
        cat_val = ap.category.value if hasattr(ap.category, "value") else str(ap.category)
        abstention_detail = {
            "reason_code": cat_val,
            "explanation": {
                "en": ap.abstention_message or ap.reason,
                "ta": ap.explanation_vernacular or ap.reason,
            },
            "suggested_inquiries": [],
        }

    status_str: Literal["FULLY_GROUNDED", "PARTIALLY_GROUNDED", "ABSTAINED"] = "FULLY_GROUNDED"
    raw_ans_status = grounded_answer.status.value.upper()
    if raw_ans_status in {"FULLY_GROUNDED", "PARTIALLY_GROUNDED", "ABSTAINED"}:
        status_str = raw_ans_status  # type: ignore[assignment]

    return GroundedAnswerResponse(
        answer_text=grounded_answer.answer_text,
        answer_status=status_str,
        propositions=proposition_bindings,
        variation_summary=grounded_answer.variation_summary,
        abstention_detail=abstention_detail,
        retrieval_trace_id=retrieval_result.trace_id,
        generation_trace_id=grounded_answer.answer_id,
    )
