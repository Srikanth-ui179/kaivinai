"""Multilingual Engine & Vernacular Glossary API Routes (/v1/terms/*).

Fulfills Phase 7 Section 13, Phase 10 Section 15, and Phase 12 Security:
- GET /v1/terms: List registered vernacular terms with tradition, category, and status filters.
- GET /v1/terms/{term_id}: Fetch term details with fail-closed cultural restriction access evaluation.
- POST /v1/terms: Register or suggest vernacular craft terms (provisional machine quarantine).
- PUT /v1/terms/{term_id}: Update vernacular term with optimistic concurrency control (OCC).
- POST /v1/terms/validate: Verify cross-lingual propositional translation fidelity and term preservation.
- POST /v1/terms/tanglish: Analyze code-mixed and Tanglish craft queries.
- Strict Invariants:
  1. Vernacular primacy: machine translations cannot overwrite or invent canonical craft terms.
  2. Cultural restrictions: sacred and community-restricted terms cannot leak to unauthorized callers.
  3. Concurrency control: updates without exact expected_version return HTTP 409 Conflict.
"""

import logging
import uuid
from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, ConfigDict, Field

from app.api.deps import (
    get_multilingual_service,
    get_optional_security_context,
    get_security_context,
    get_vernacular_glossary_store,
)
from app.core.errors import (
    AuthorizationError,
    ConflictError,
    NotFoundError,
)
from app.domain.identity import SecurityContext, UserRole
from app.domain.multilingual import (
    PropositionFidelityReport,
    RegionalVariation,
    TermApprovalAuthority,
    TermAuthorityError,
    TermCategory,
    TermConcurrencyError,
    TermCulturalRestrictionError,
    TermStatus,
    VernacularTerm,
)
from app.services.terms_service import (
    MultilingualService,
    VernacularGlossaryPrimaryStore,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/terms", tags=["terms"])


# =============================================================================
# Request & Response Schemas
# =============================================================================


class RegionalVariationPayload(BaseModel):
    """Regional or lineage-specific terminology difference."""

    model_config = ConfigDict(extra="forbid")

    region: str = Field(..., min_length=1)
    variation_description: str = Field(..., min_length=1)
    local_term: str | None = None
    artisan_id: uuid.UUID | None = None


class TermCreateRequest(BaseModel):
    """Payload to create or suggest a vernacular craft term."""

    model_config = ConfigDict(extra="forbid")

    term_original: str = Field(..., min_length=1, description="Native vernacular craft term")
    language_code: str = Field(default="tam", description="ISO 639-3 language code")
    script_code: str = Field(default="Taml", description="ISO 15924 script code")
    transliteration_iso15919: str | None = Field(
        default=None, description="ISO 15919 scientific transliteration"
    )
    transliteration_learner: str | None = Field(
        default=None, description="Learner-friendly phonetic transliteration"
    )
    gloss_english: str | None = Field(
        default=None, description="Functional English gloss/definition"
    )
    context_description: str | None = Field(default=None, description="Craft usage context")
    tradition_id: uuid.UUID | None = Field(default=None, description="Craft tradition identity")
    category: TermCategory = Field(
        default=TermCategory.GENERAL, description="Craft domain taxonomy category"
    )
    status: TermStatus = Field(default=TermStatus.PROVISIONAL, description="Lifecycle status")
    authority: TermApprovalAuthority = Field(
        default=TermApprovalAuthority.PROVISIONAL_SUGGESTION,
        description="Approval authority tier",
    )
    validated_aliases: list[str] = Field(
        default_factory=list, description="Artisan-verified spelling variants"
    )
    candidate_retrieval_aliases: list[str] = Field(
        default_factory=list, description="Phonetic retrieval variants"
    )
    regional_variations: list[RegionalVariationPayload] = Field(default_factory=list)
    cultural_restrictions: list[str] = Field(
        default_factory=list, description="Cultural access restrictions"
    )
    evidence_anchor_ids: list[uuid.UUID] = Field(default_factory=list)
    claim_ids: list[uuid.UUID] = Field(default_factory=list)


class TermUpdateRequest(BaseModel):
    """Payload to update an existing vernacular term with OCC expected_version."""

    model_config = ConfigDict(extra="forbid")

    expected_version: int = Field(..., ge=1, description="Expected existing version for OCC")
    term_original: str | None = None
    language_code: str | None = None
    script_code: str | None = None
    transliteration_iso15919: str | None = None
    transliteration_learner: str | None = None
    gloss_english: str | None = None
    context_description: str | None = None
    tradition_id: uuid.UUID | None = None
    category: TermCategory | None = None
    status: TermStatus | None = None
    authority: TermApprovalAuthority | None = None
    validated_aliases: list[str] | None = None
    candidate_retrieval_aliases: list[str] | None = None
    cultural_restrictions: list[str] | None = None
    change_note: str | None = None


class TermResponse(BaseModel):
    """Public vernacular term response."""

    model_config = ConfigDict(extra="forbid")

    id: uuid.UUID
    term_original: str
    language_code: str
    script_code: str
    transliteration_iso15919: str | None = None
    transliteration_learner: str | None = None
    gloss_english: str | None = None
    context_description: str | None = None
    tradition_id: uuid.UUID | None = None
    category: TermCategory
    status: TermStatus
    authority: TermApprovalAuthority
    validated_aliases: list[str]
    candidate_retrieval_aliases: list[str]
    regional_variations: list[RegionalVariation]
    conflicting_meanings: list[str]
    cultural_restrictions: list[str]
    evidence_anchor_ids: list[uuid.UUID]
    claim_ids: list[uuid.UUID]
    version: int
    superseded_by_id: uuid.UUID | None = None
    created_at: datetime
    updated_at: datetime


class FidelityValidationRequest(BaseModel):
    """Payload to evaluate cross-language propositional fidelity."""

    model_config = ConfigDict(extra="forbid")

    source_text: str = Field(..., min_length=1, description="Source vernacular text")
    target_text: str = Field(..., min_length=1, description="Target translated text")
    preserved_terms: list[str] | None = Field(
        default=None, description="Explicit craft terms to verify"
    )


class TanglishAnalysisRequest(BaseModel):
    """Payload to analyze Tanglish or code-mixed learner craft query."""

    model_config = ConfigDict(extra="forbid")

    query: str = Field(..., min_length=1, description="Raw query text")
    tradition_id: uuid.UUID | None = Field(
        default=None, description="Optional craft tradition context"
    )


# =============================================================================
# Route Handlers
# =============================================================================


@router.get(
    "",
    response_model=list[TermResponse],
    status_code=status.HTTP_200_OK,
    summary="List registered vernacular craft terms",
)
async def list_terms(
    glossary_store: Annotated[
        VernacularGlossaryPrimaryStore, Depends(get_vernacular_glossary_store)
    ],
    security_context: Annotated[
        SecurityContext | None, Depends(get_optional_security_context)
    ] = None,
    tradition_id: Annotated[
        uuid.UUID | None, Query(description="Filter by craft tradition UUID")
    ] = None,
    category: Annotated[TermCategory | None, Query(description="Filter by term category")] = None,
    status_filter: Annotated[
        TermStatus | None, Query(alias="status", description="Filter by term status")
    ] = None,
) -> list[TermResponse]:
    """Retrieve registered vernacular terms enforcing cultural restriction isolation."""
    raw_terms = await glossary_store.list_terms(
        tradition_id=tradition_id,
        category=category,
        status=status_filter,
    )

    results: list[TermResponse] = []
    for term in raw_terms:
        # Protect culturally restricted terms from unauthorized discovery
        if term.cultural_restrictions:
            if security_context is None or security_context.role in (
                UserRole.LEARNER,
                UserRole.ADMIN,
            ):
                continue
        results.append(
            TermResponse(
                id=term.id,
                term_original=term.term_original,
                language_code=term.language_code,
                script_code=term.script_code,
                transliteration_iso15919=term.transliteration_iso15919,
                transliteration_learner=term.transliteration_learner,
                gloss_english=term.gloss_english,
                context_description=term.context_description,
                tradition_id=term.tradition_id,
                category=term.category,
                status=term.status,
                authority=term.authority,
                validated_aliases=term.validated_aliases,
                candidate_retrieval_aliases=term.candidate_retrieval_aliases,
                regional_variations=term.regional_variations,
                conflicting_meanings=term.conflicting_meanings,
                cultural_restrictions=term.cultural_restrictions,
                evidence_anchor_ids=term.evidence_anchor_ids,
                claim_ids=term.claim_ids,
                version=term.version,
                superseded_by_id=term.superseded_by_id,
                created_at=term.created_at,
                updated_at=term.updated_at,
            )
        )
    return results


@router.get(
    "/{term_id}",
    response_model=TermResponse,
    status_code=status.HTTP_200_OK,
    summary="Get vernacular craft term details",
)
async def get_term_detail(
    term_id: uuid.UUID,
    glossary_store: Annotated[
        VernacularGlossaryPrimaryStore, Depends(get_vernacular_glossary_store)
    ],
    security_context: Annotated[
        SecurityContext | None, Depends(get_optional_security_context)
    ] = None,
) -> TermResponse:
    """Fetch term details enforcing fail-closed cultural restriction access evaluation."""
    try:
        term = await glossary_store.get_term(
            term_id=term_id,
            security_context=security_context,
        )
    except TermCulturalRestrictionError as exc:
        raise AuthorizationError(
            message=str(exc),
            code="CULTURAL_RESTRICTION_DENIED",
        ) from exc

    if term is None:
        raise NotFoundError(
            message=f"Term with ID '{term_id}' not found.",
            code="TERM_NOT_FOUND",
        )

    return TermResponse(
        id=term.id,
        term_original=term.term_original,
        language_code=term.language_code,
        script_code=term.script_code,
        transliteration_iso15919=term.transliteration_iso15919,
        transliteration_learner=term.transliteration_learner,
        gloss_english=term.gloss_english,
        context_description=term.context_description,
        tradition_id=term.tradition_id,
        category=term.category,
        status=term.status,
        authority=term.authority,
        validated_aliases=term.validated_aliases,
        candidate_retrieval_aliases=term.candidate_retrieval_aliases,
        regional_variations=term.regional_variations,
        conflicting_meanings=term.conflicting_meanings,
        cultural_restrictions=term.cultural_restrictions,
        evidence_anchor_ids=term.evidence_anchor_ids,
        claim_ids=term.claim_ids,
        version=term.version,
        superseded_by_id=term.superseded_by_id,
        created_at=term.created_at,
        updated_at=term.updated_at,
    )


@router.post(
    "",
    response_model=TermResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register or suggest a vernacular craft term",
)
async def create_term(
    request: TermCreateRequest,
    security_context: Annotated[SecurityContext, Depends(get_security_context)],
    glossary_store: Annotated[
        VernacularGlossaryPrimaryStore, Depends(get_vernacular_glossary_store)
    ],
) -> TermResponse:
    """Create or suggest a vernacular craft term.

    If caller lacks ARTISAN or CURATOR authority, the term is quarantined
    strictly as PROVISIONAL with PROVISIONAL_SUGGESTION authority.
    """
    is_authorized_authority = security_context.role in (UserRole.ARTISAN, UserRole.CURATOR)
    status_tier = request.status if is_authorized_authority else TermStatus.PROVISIONAL
    authority_tier = (
        request.authority
        if is_authorized_authority
        else TermApprovalAuthority.PROVISIONAL_SUGGESTION
    )

    variations = [
        RegionalVariation(
            region=v.region,
            variation_description=v.variation_description,
            local_term=v.local_term,
            artisan_id=v.artisan_id,
        )
        for v in request.regional_variations
    ]

    domain_term = VernacularTerm(
        term_original=request.term_original,
        language_code=request.language_code,
        script_code=request.script_code,
        transliteration_iso15919=request.transliteration_iso15919,
        transliteration_learner=request.transliteration_learner,
        gloss_english=request.gloss_english,
        context_description=request.context_description,
        tradition_id=request.tradition_id,
        category=request.category,
        status=status_tier,
        authority=authority_tier,
        artisan_id=security_context.user_id if security_context.role == UserRole.ARTISAN else None,
        curator_id=security_context.user_id if security_context.role == UserRole.CURATOR else None,
        validated_aliases=request.validated_aliases,
        candidate_retrieval_aliases=request.candidate_retrieval_aliases,
        regional_variations=variations,
        cultural_restrictions=request.cultural_restrictions,
        evidence_anchor_ids=request.evidence_anchor_ids,
        claim_ids=request.claim_ids,
    )

    created = await glossary_store.create_term(
        term=domain_term,
        actor_user_id=security_context.user_id,
        is_machine_generated=not is_authorized_authority,
    )

    return TermResponse(
        id=created.id,
        term_original=created.term_original,
        language_code=created.language_code,
        script_code=created.script_code,
        transliteration_iso15919=created.transliteration_iso15919,
        transliteration_learner=created.transliteration_learner,
        gloss_english=created.gloss_english,
        context_description=created.context_description,
        tradition_id=created.tradition_id,
        category=created.category,
        status=created.status,
        authority=created.authority,
        validated_aliases=created.validated_aliases,
        candidate_retrieval_aliases=created.candidate_retrieval_aliases,
        regional_variations=created.regional_variations,
        conflicting_meanings=created.conflicting_meanings,
        cultural_restrictions=created.cultural_restrictions,
        evidence_anchor_ids=created.evidence_anchor_ids,
        claim_ids=created.claim_ids,
        version=created.version,
        superseded_by_id=created.superseded_by_id,
        created_at=created.created_at,
        updated_at=created.updated_at,
    )


@router.put(
    "/{term_id}",
    response_model=TermResponse,
    status_code=status.HTTP_200_OK,
    summary="Update vernacular craft term with optimistic concurrency control",
)
async def update_term(
    term_id: uuid.UUID,
    request: TermUpdateRequest,
    security_context: Annotated[SecurityContext, Depends(get_security_context)],
    glossary_store: Annotated[
        VernacularGlossaryPrimaryStore, Depends(get_vernacular_glossary_store)
    ],
) -> TermResponse:
    """Update term fields enforcing version concurrency and epistemic authority."""
    updates: dict[str, Any] = {
        k: v for k, v in request.model_dump(exclude_unset=True).items() if k != "expected_version"
    }

    try:
        updated = await glossary_store.update_term(
            term_id=term_id,
            updates=updates,
            actor_user_id=security_context.user_id,
            expected_version=request.expected_version,
            actor_role=security_context.role,
        )
    except KeyError as exc:
        raise NotFoundError(
            message=f"Term with ID '{term_id}' not found.",
            code="TERM_NOT_FOUND",
        ) from exc
    except TermConcurrencyError as exc:
        raise ConflictError(
            message=str(exc),
            code="TERM_VERSION_CONFLICT",
            details={"expected_version": request.expected_version},
        ) from exc
    except TermAuthorityError as exc:
        raise AuthorizationError(
            message=str(exc),
            code="TERM_AUTHORITY_DENIED",
        ) from exc

    return TermResponse(
        id=updated.id,
        term_original=updated.term_original,
        language_code=updated.language_code,
        script_code=updated.script_code,
        transliteration_iso15919=updated.transliteration_iso15919,
        transliteration_learner=updated.transliteration_learner,
        gloss_english=updated.gloss_english,
        context_description=updated.context_description,
        tradition_id=updated.tradition_id,
        category=updated.category,
        status=updated.status,
        authority=updated.authority,
        validated_aliases=updated.validated_aliases,
        candidate_retrieval_aliases=updated.candidate_retrieval_aliases,
        regional_variations=updated.regional_variations,
        conflicting_meanings=updated.conflicting_meanings,
        cultural_restrictions=updated.cultural_restrictions,
        evidence_anchor_ids=updated.evidence_anchor_ids,
        claim_ids=updated.claim_ids,
        version=updated.version,
        superseded_by_id=updated.superseded_by_id,
        created_at=updated.created_at,
        updated_at=updated.updated_at,
    )


@router.post(
    "/validate",
    response_model=PropositionFidelityReport,
    status_code=status.HTTP_200_OK,
    summary="Validate cross-language propositional fidelity and terminology preservation",
)
async def validate_translation_fidelity(
    request: FidelityValidationRequest,
    multilingual_service: Annotated[MultilingualService, Depends(get_multilingual_service)],
) -> PropositionFidelityReport:
    """Evaluate whether translated craft assertions preserve propositional properties and terms."""
    return multilingual_service.validate_proposition_fidelity(
        source_text=request.source_text,
        target_text=request.target_text,
        preserved_terms=request.preserved_terms,
    )


@router.post(
    "/tanglish",
    status_code=status.HTTP_200_OK,
    summary="Analyze Tanglish and code-mixed queries against vernacular glossary",
)
async def analyze_tanglish_query(
    request: TanglishAnalysisRequest,
    multilingual_service: Annotated[MultilingualService, Depends(get_multilingual_service)],
) -> dict[str, Any]:
    """Parse and resolve Tanglish query tokens while preserving raw query verbatim."""
    return await multilingual_service.process_tanglish_query(
        query=request.query,
        tradition_id=request.tradition_id,
    )
