"""Unit tests for Stage 20 Hybrid Retrieval Engine Service.

Verifies:
1. Lexical retrieval channel execution.
2. Vector retrieval channel execution.
3. Hybrid Reciprocal Rank Fusion (RRF) calculation and ranking.
4. Linear convex score combination.
5. Early Retrieval Eligibility Gate enforcement (status, version, consent, scope, evidence).
6. Deterministic tie-breaking: primary (fused_score DESC), secondary (claim_id ASC).
7. Candidate bounding to top_k.
8. Cross-encoder reranker integration.
9. Graceful degradation when vector channel fails.
"""

import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock

import pytest

from app.domain.claims import (
    ClaimStatus,
    ClaimType,
    ClaimVersion,
    KnowledgeClaim,
)
from app.domain.consent import AccessScope, ConsentDeed, UsageRights
from app.domain.embeddings import EmbeddingModel
from app.domain.evidence import ClaimEvidenceAnchor
from app.domain.retrieval import (
    FusionStrategy,
    RetrievalQuery,
)
from app.services.policy_service import PolicyService
from app.services.retrieval_service import RetrievalService


def _create_test_claim(
    claim_id: uuid.UUID | None = None,
    lineage_id: uuid.UUID | None = None,
    artisan_id: uuid.UUID | None = None,
    tradition_id: uuid.UUID | None = None,
    assertion_original: str = "தேன் மெழுகு மற்றும் குங்கிலியம் சம அளவு கலக்க வேண்டும்",
    assertion_normalized_en: str = "Mix equal parts beeswax and dammar resin",
    status: ClaimStatus = ClaimStatus.ARTISAN_APPROVED,
) -> KnowledgeClaim:
    cid = claim_id or uuid.uuid4()
    lid = lineage_id or uuid.uuid4()
    aid = artisan_id or uuid.uuid4()
    tid = tradition_id or uuid.uuid4()
    return KnowledgeClaim(
        id=cid,
        lineage_id=lid,
        artisan_id=aid,
        tradition_id=tid,
        claim_type=ClaimType.TECHNIQUE,
        assertion_original=assertion_original,
        assertion_normalized_en=assertion_normalized_en,
        status=status,
    )


def _create_test_consent(
    artisan_id: uuid.UUID,
    claim_id: uuid.UUID | None = None,
    media_asset_id: uuid.UUID | None = None,
    access_scope: AccessScope = AccessScope.PUBLIC,
    is_revoked: bool = False,
) -> ConsentDeed:
    return ConsentDeed(
        id=uuid.uuid4(),
        artisan_id=artisan_id,
        claim_id=claim_id,
        media_asset_id=media_asset_id,
        access_scope=access_scope,
        usage_rights=UsageRights.EDUCATIONAL_NON_COMMERCIAL,
        is_revoked=is_revoked,
        revoked_at=datetime.now(UTC) if is_revoked else None,
    )


def _create_test_version(
    claim_id: uuid.UUID,
    lineage_id: uuid.UUID,
    is_current_approved: bool = True,
) -> ClaimVersion:
    return ClaimVersion(
        id=uuid.uuid4(),
        claim_id=claim_id,
        lineage_id=lineage_id,
        version_number=1,
        is_latest_version=True,
        is_current_approved_version=is_current_approved,
        assertion_snapshot="Snapshot assertion text",
    )


def _create_test_anchor(
    claim_id: uuid.UUID,
    master_media_id: uuid.UUID | None = None,
) -> ClaimEvidenceAnchor:
    return ClaimEvidenceAnchor(
        id=uuid.uuid4(),
        claim_id=claim_id,
        master_media_id=master_media_id or uuid.uuid4(),
        media_segment_id=uuid.uuid4(),
        confidence_score=0.95,
    )


@pytest.fixture
def mock_claim_repo() -> AsyncMock:
    repo = AsyncMock()
    repo.search_lexical_claims = AsyncMock(return_value=[])
    repo.get_claims_by_ids = AsyncMock(return_value={})
    repo.get_current_approved_version = AsyncMock(return_value=None)
    repo.list_relationships_for_claim = AsyncMock(return_value=[])
    return repo


@pytest.fixture
def mock_embedding_repo() -> AsyncMock:
    repo = AsyncMock()
    repo.get_active_model = AsyncMock(
        return_value=EmbeddingModel(
            id=uuid.uuid4(),
            model_name="mock-embedding-1024",
            dimension=1024,
            is_active=True,
        )
    )
    repo.find_similar_claims = AsyncMock(return_value=[])
    return repo


@pytest.fixture
def mock_consent_repo() -> AsyncMock:
    repo = AsyncMock()
    repo.list_deeds_for_claim = AsyncMock(return_value=[])
    repo.list_active_deeds_for_artisan = AsyncMock(return_value=[])
    repo.list_all_deeds_for_artisan = AsyncMock(return_value=[])
    repo.list_deeds_for_media = AsyncMock(return_value=[])
    return repo


@pytest.fixture
def mock_evidence_repo() -> AsyncMock:
    repo = AsyncMock()
    repo.list_anchors_for_claim = AsyncMock(return_value=[])
    return repo


@pytest.fixture
def policy_service() -> PolicyService:
    # Use real PolicyService for early retrieval gate evaluation
    return PolicyService()


@pytest.fixture
def mock_embedding_provider() -> AsyncMock:
    provider = AsyncMock()
    # Return 1024-dimensional dummy query vector
    provider.embed_texts = AsyncMock(return_value=[[0.05] * 1024])
    return provider


@pytest.mark.asyncio
async def test_lexical_only_retrieval(
    mock_claim_repo: AsyncMock,
    mock_embedding_repo: AsyncMock,
    mock_consent_repo: AsyncMock,
    mock_evidence_repo: AsyncMock,
    policy_service: PolicyService,
    mock_embedding_provider: AsyncMock,
) -> None:
    """Verify LEXICAL_ONLY fusion strategy retrieves and returns strictly lexical matches."""
    claim = _create_test_claim()
    version = _create_test_version(claim.id, claim.lineage_id, is_current_approved=True)
    consent = _create_test_consent(claim.artisan_id, claim.id)
    anchor = _create_test_anchor(claim.id)

    mock_claim_repo.search_lexical_claims.return_value = [(claim, 0.85)]
    mock_claim_repo.get_current_approved_version.return_value = version
    mock_consent_repo.list_deeds_for_claim.return_value = [consent]
    mock_evidence_repo.list_anchors_for_claim.return_value = [anchor]

    service = RetrievalService(
        claim_repo=mock_claim_repo,
        embedding_repo=mock_embedding_repo,
        consent_repo=mock_consent_repo,
        evidence_repo=mock_evidence_repo,
        policy_service=policy_service,
        embedding_provider=mock_embedding_provider,
    )

    query = RetrievalQuery(
        query_text="beeswax resin mixture",
        fusion_strategy=FusionStrategy.LEXICAL_ONLY,
        top_k=5,
    )
    result = await service.retrieve_candidates(query)

    assert result.total_candidates == 1
    assert len(result.candidates) == 1
    candidate = result.candidates[0]
    assert candidate.claim_id == claim.id
    assert candidate.lexical_score == 0.85
    assert candidate.fused_score == 0.85
    assert candidate.lexical_rank == 1
    assert candidate.vector_rank is None
    assert candidate.match_channels == ["lexical"]
    # Verify embedding provider was not called in lexical-only mode
    mock_embedding_provider.embed_texts.assert_not_called()


@pytest.mark.asyncio
async def test_dense_only_retrieval(
    mock_claim_repo: AsyncMock,
    mock_embedding_repo: AsyncMock,
    mock_consent_repo: AsyncMock,
    mock_evidence_repo: AsyncMock,
    policy_service: PolicyService,
    mock_embedding_provider: AsyncMock,
) -> None:
    """Verify DENSE_ONLY fusion strategy retrieves and returns strictly vector matches."""
    claim = _create_test_claim()
    version = _create_test_version(claim.id, claim.lineage_id, is_current_approved=True)
    consent = _create_test_consent(claim.artisan_id, claim.id)
    anchor = _create_test_anchor(claim.id)

    mock_embedding_repo.find_similar_claims.return_value = [(claim.id, 0.91)]
    mock_claim_repo.get_claims_by_ids.return_value = {claim.id: claim}
    mock_claim_repo.get_current_approved_version.return_value = version
    mock_consent_repo.list_deeds_for_claim.return_value = [consent]
    mock_evidence_repo.list_anchors_for_claim.return_value = [anchor]

    service = RetrievalService(
        claim_repo=mock_claim_repo,
        embedding_repo=mock_embedding_repo,
        consent_repo=mock_consent_repo,
        evidence_repo=mock_evidence_repo,
        policy_service=policy_service,
        embedding_provider=mock_embedding_provider,
    )

    query = RetrievalQuery(
        query_text="beeswax ratio",
        fusion_strategy=FusionStrategy.DENSE_ONLY,
        top_k=5,
    )
    result = await service.retrieve_candidates(query)

    assert result.total_candidates == 1
    candidate = result.candidates[0]
    assert candidate.claim_id == claim.id
    assert candidate.vector_score == 0.91
    assert candidate.fused_score == 0.91
    assert candidate.vector_rank == 1
    assert candidate.lexical_rank is None
    assert candidate.match_channels == ["vector"]
    # Verify search_lexical_claims was not called in dense-only mode
    mock_claim_repo.search_lexical_claims.assert_not_called()


@pytest.mark.asyncio
async def test_hybrid_rrf_fusion(
    mock_claim_repo: AsyncMock,
    mock_embedding_repo: AsyncMock,
    mock_consent_repo: AsyncMock,
    mock_evidence_repo: AsyncMock,
    policy_service: PolicyService,
    mock_embedding_provider: AsyncMock,
) -> None:
    """Verify RRF correctly computes reciprocal rank scores across lexical and vector channels."""
    # Claim A matches both lexical (rank 1) and vector (rank 2)
    claim_a = _create_test_claim(assertion_normalized_en="Claim A")
    # Claim B matches lexical only (rank 2)
    claim_b = _create_test_claim(assertion_normalized_en="Claim B")
    # Claim C matches vector only (rank 1)
    claim_c = _create_test_claim(assertion_normalized_en="Claim C")

    claims = [claim_a, claim_b, claim_c]
    claims_by_id = {c.id: c for c in claims}

    mock_claim_repo.search_lexical_claims.return_value = [
        (claim_a, 0.95),  # lexical rank 1
        (claim_b, 0.70),  # lexical rank 2
    ]
    mock_embedding_repo.find_similar_claims.return_value = [
        (claim_c.id, 0.92),  # vector rank 1
        (claim_a.id, 0.88),  # vector rank 2
    ]
    mock_claim_repo.get_claims_by_ids.return_value = claims_by_id

    # Configure versions, consents, and anchors
    def get_version(lid: uuid.UUID) -> ClaimVersion:
        matching = [c for c in claims if c.lineage_id == lid]
        target = matching[0] if matching else claim_a
        return _create_test_version(target.id, lid, is_current_approved=True)

    mock_claim_repo.get_current_approved_version.side_effect = get_version
    mock_consent_repo.list_deeds_for_claim.side_effect = lambda cid: [
        _create_test_consent(claims_by_id[cid].artisan_id, cid)
    ]
    mock_evidence_repo.list_anchors_for_claim.side_effect = lambda cid: [_create_test_anchor(cid)]

    service = RetrievalService(
        claim_repo=mock_claim_repo,
        embedding_repo=mock_embedding_repo,
        consent_repo=mock_consent_repo,
        evidence_repo=mock_evidence_repo,
        policy_service=policy_service,
        embedding_provider=mock_embedding_provider,
    )

    query = RetrievalQuery(
        query_text="hybrid query",
        fusion_strategy=FusionStrategy.RRF,
        rrf_k=60,
        top_k=5,
    )
    result = await service.retrieve_candidates(query)

    assert result.total_candidates == 3
    # Expected RRF scores with k=60:
    # Claim A: 1/(60+1) + 1/(60+2) = 1/61 + 1/62 ≈ 0.016393 + 0.016129 = 0.032522
    # Claim C: 1/(60+1) = 1/61 ≈ 0.016393
    # Claim B: 1/(60+2) = 1/62 ≈ 0.016129
    # Order should be Claim A (1st), Claim C (2nd), Claim B (3rd)
    cands = result.candidates
    assert cands[0].claim_id == claim_a.id
    assert cands[0].fused_score == pytest.approx(0.032522, rel=1e-3)
    assert cands[0].match_channels == ["lexical", "vector"]

    assert cands[1].claim_id == claim_c.id
    assert cands[1].fused_score == pytest.approx(0.016393, rel=1e-3)
    assert cands[1].match_channels == ["vector"]

    assert cands[2].claim_id == claim_b.id
    assert cands[2].fused_score == pytest.approx(0.016129, rel=1e-3)
    assert cands[2].match_channels == ["lexical"]


@pytest.mark.asyncio
async def test_linear_convex_fusion(
    mock_claim_repo: AsyncMock,
    mock_embedding_repo: AsyncMock,
    mock_consent_repo: AsyncMock,
    mock_evidence_repo: AsyncMock,
    policy_service: PolicyService,
    mock_embedding_provider: AsyncMock,
) -> None:
    """Verify LINEAR fusion strategy computes convex combination of normalized scores."""
    claim_a = _create_test_claim(assertion_normalized_en="Claim A")
    claim_b = _create_test_claim(assertion_normalized_en="Claim B")
    claims_by_id = {claim_a.id: claim_a, claim_b.id: claim_b}

    # Lexical: A=1.0 (norm 1.0), B=0.5 (norm 0.5)
    mock_claim_repo.search_lexical_claims.return_value = [
        (claim_a, 1.0),
        (claim_b, 0.5),
    ]
    # Vector: A=0.8, B=0.9
    mock_embedding_repo.find_similar_claims.return_value = [
        (claim_b.id, 0.9),
        (claim_a.id, 0.8),
    ]
    mock_claim_repo.get_claims_by_ids.return_value = claims_by_id

    mock_claim_repo.get_current_approved_version.side_effect = lambda lid: (
        _create_test_version(claims_by_id[claim_a.id].id, lid, is_current_approved=True)
        if lid == claim_a.lineage_id
        else _create_test_version(claims_by_id[claim_b.id].id, lid, is_current_approved=True)
    )
    mock_consent_repo.list_deeds_for_claim.side_effect = lambda cid: [
        _create_test_consent(claims_by_id[cid].artisan_id, cid)
    ]
    mock_evidence_repo.list_anchors_for_claim.side_effect = lambda cid: [_create_test_anchor(cid)]

    service = RetrievalService(
        claim_repo=mock_claim_repo,
        embedding_repo=mock_embedding_repo,
        consent_repo=mock_consent_repo,
        evidence_repo=mock_evidence_repo,
        policy_service=policy_service,
        embedding_provider=mock_embedding_provider,
    )

    # Weights: lexical=0.5, vector=0.5
    # Claim A: 0.5 * 1.0 + 0.5 * 0.8 = 0.90
    # Claim B: 0.5 * 0.5 + 0.5 * 0.9 = 0.70
    query = RetrievalQuery(
        query_text="linear query",
        fusion_strategy=FusionStrategy.LINEAR,
        lexical_weight=0.5,
        vector_weight=0.5,
    )
    result = await service.retrieve_candidates(query)

    assert len(result.candidates) == 2
    assert result.candidates[0].claim_id == claim_a.id
    assert result.candidates[0].fused_score == pytest.approx(0.90, rel=1e-3)
    assert result.candidates[1].claim_id == claim_b.id
    assert result.candidates[1].fused_score == pytest.approx(0.70, rel=1e-3)


@pytest.mark.asyncio
async def test_ineligible_claims_purged_fail_closed(
    mock_claim_repo: AsyncMock,
    mock_embedding_repo: AsyncMock,
    mock_consent_repo: AsyncMock,
    mock_evidence_repo: AsyncMock,
    policy_service: PolicyService,
    mock_embedding_provider: AsyncMock,
) -> None:
    """Verify claims with status CANDIDATE or REJECTED are excluded before ranking."""
    draft_claim = _create_test_claim(status=ClaimStatus.CANDIDATE)
    rejected_claim = _create_test_claim(status=ClaimStatus.REJECTED)

    # Vector index returned stale keys for unapproved claims
    mock_embedding_repo.find_similar_claims.return_value = [
        (draft_claim.id, 0.99),
        (rejected_claim.id, 0.95),
    ]
    mock_claim_repo.get_claims_by_ids.return_value = {
        draft_claim.id: draft_claim,
        rejected_claim.id: rejected_claim,
    }

    service = RetrievalService(
        claim_repo=mock_claim_repo,
        embedding_repo=mock_embedding_repo,
        consent_repo=mock_consent_repo,
        evidence_repo=mock_evidence_repo,
        policy_service=policy_service,
        embedding_provider=mock_embedding_provider,
    )

    query = RetrievalQuery(query_text="stale candidate probe")
    result = await service.retrieve_candidates(query)

    # Both unapproved claims must be purged fail-closed
    assert result.total_candidates == 0
    assert len(result.candidates) == 0


@pytest.mark.asyncio
async def test_superseded_version_claim_purged(
    mock_claim_repo: AsyncMock,
    mock_embedding_repo: AsyncMock,
    mock_consent_repo: AsyncMock,
    mock_evidence_repo: AsyncMock,
    policy_service: PolicyService,
    mock_embedding_provider: AsyncMock,
) -> None:
    """Verify claims that are NOT the current approved version on their lineage are excluded."""
    old_claim = _create_test_claim(status=ClaimStatus.ARTISAN_APPROVED)
    # Lineage has a newer approved version pointing to a different claim_id
    newer_version = _create_test_version(
        uuid.uuid4(), old_claim.lineage_id, is_current_approved=True
    )

    mock_claim_repo.search_lexical_claims.return_value = [(old_claim, 0.9)]
    # Approved version claim_id != old_claim.id
    mock_claim_repo.get_current_approved_version.return_value = newer_version

    service = RetrievalService(
        claim_repo=mock_claim_repo,
        embedding_repo=mock_embedding_repo,
        consent_repo=mock_consent_repo,
        evidence_repo=mock_evidence_repo,
        policy_service=policy_service,
        embedding_provider=mock_embedding_provider,
    )

    query = RetrievalQuery(query_text="superseded check")
    result = await service.retrieve_candidates(query)

    assert result.total_candidates == 0
    assert len(result.candidates) == 0


@pytest.mark.asyncio
async def test_revoked_consent_purged_fail_closed(
    mock_claim_repo: AsyncMock,
    mock_embedding_repo: AsyncMock,
    mock_consent_repo: AsyncMock,
    mock_evidence_repo: AsyncMock,
    policy_service: PolicyService,
    mock_embedding_provider: AsyncMock,
) -> None:
    """Verify claims whose consent deed has been revoked are purged fail-closed."""
    claim = _create_test_claim()
    version = _create_test_version(claim.id, claim.lineage_id, is_current_approved=True)
    revoked_consent = _create_test_consent(claim.artisan_id, claim.id, is_revoked=True)
    anchor = _create_test_anchor(claim.id)

    mock_claim_repo.search_lexical_claims.return_value = [(claim, 0.95)]
    mock_claim_repo.get_current_approved_version.return_value = version
    mock_consent_repo.list_deeds_for_claim.return_value = [revoked_consent]
    mock_evidence_repo.list_anchors_for_claim.return_value = [anchor]

    service = RetrievalService(
        claim_repo=mock_claim_repo,
        embedding_repo=mock_embedding_repo,
        consent_repo=mock_consent_repo,
        evidence_repo=mock_evidence_repo,
        policy_service=policy_service,
        embedding_provider=mock_embedding_provider,
    )

    query = RetrievalQuery(query_text="revoked consent check")
    result = await service.retrieve_candidates(query)

    assert result.total_candidates == 0
    assert len(result.candidates) == 0


@pytest.mark.asyncio
async def test_unauthorized_scope_excluded(
    mock_claim_repo: AsyncMock,
    mock_embedding_repo: AsyncMock,
    mock_consent_repo: AsyncMock,
    mock_evidence_repo: AsyncMock,
    policy_service: PolicyService,
    mock_embedding_provider: AsyncMock,
) -> None:
    """Verify claims with RESTRICTED access scope are excluded when caller only has PUBLIC scope."""
    claim = _create_test_claim()
    version = _create_test_version(claim.id, claim.lineage_id, is_current_approved=True)
    # Restricted consent deed
    restricted_consent = _create_test_consent(
        claim.artisan_id, claim.id, access_scope=AccessScope.RESTRICTED_COMMUNITY
    )
    anchor = _create_test_anchor(claim.id)

    mock_claim_repo.search_lexical_claims.return_value = [(claim, 0.95)]
    mock_claim_repo.get_current_approved_version.return_value = version
    mock_consent_repo.list_deeds_for_claim.return_value = [restricted_consent]
    mock_evidence_repo.list_anchors_for_claim.return_value = [anchor]

    service = RetrievalService(
        claim_repo=mock_claim_repo,
        embedding_repo=mock_embedding_repo,
        consent_repo=mock_consent_repo,
        evidence_repo=mock_evidence_repo,
        policy_service=policy_service,
        embedding_provider=mock_embedding_provider,
    )

    # Caller has PUBLIC scope only
    query = RetrievalQuery(query_text="scope check", caller_scopes=["PUBLIC"])
    result = await service.retrieve_candidates(query)

    assert result.total_candidates == 0
    assert len(result.candidates) == 0


@pytest.mark.asyncio
async def test_missing_evidence_anchor_excluded(
    mock_claim_repo: AsyncMock,
    mock_embedding_repo: AsyncMock,
    mock_consent_repo: AsyncMock,
    mock_evidence_repo: AsyncMock,
    policy_service: PolicyService,
    mock_embedding_provider: AsyncMock,
) -> None:
    """Verify claims without evidence anchor bindings are excluded."""
    claim = _create_test_claim()
    version = _create_test_version(claim.id, claim.lineage_id, is_current_approved=True)
    consent = _create_test_consent(claim.artisan_id, claim.id)

    mock_claim_repo.search_lexical_claims.return_value = [(claim, 0.95)]
    mock_claim_repo.get_current_approved_version.return_value = version
    mock_consent_repo.list_deeds_for_claim.return_value = [consent]
    # Zero anchors
    mock_evidence_repo.list_anchors_for_claim.return_value = []

    service = RetrievalService(
        claim_repo=mock_claim_repo,
        embedding_repo=mock_embedding_repo,
        consent_repo=mock_consent_repo,
        evidence_repo=mock_evidence_repo,
        policy_service=policy_service,
        embedding_provider=mock_embedding_provider,
    )

    query = RetrievalQuery(query_text="anchor check")
    result = await service.retrieve_candidates(query)

    assert result.total_candidates == 0
    assert len(result.candidates) == 0


@pytest.mark.asyncio
async def test_deterministic_tie_breaking(
    mock_claim_repo: AsyncMock,
    mock_embedding_repo: AsyncMock,
    mock_consent_repo: AsyncMock,
    mock_evidence_repo: AsyncMock,
    policy_service: PolicyService,
    mock_embedding_provider: AsyncMock,
) -> None:
    """Verify deterministic tie-breaking: identical scores broken by claim_id ASC."""
    # Create two claims with known deterministic UUIDs
    id_1 = uuid.UUID("11111111-1111-1111-1111-111111111111")
    id_2 = uuid.UUID("22222222-2222-2222-2222-222222222222")

    claim_2 = _create_test_claim(claim_id=id_2, assertion_normalized_en="Claim Two")
    claim_1 = _create_test_claim(claim_id=id_1, assertion_normalized_en="Claim One")

    # Both have identical lexical score 0.80
    mock_claim_repo.search_lexical_claims.return_value = [
        (claim_2, 0.80),
        (claim_1, 0.80),
    ]

    claims_by_id = {id_1: claim_1, id_2: claim_2}
    mock_claim_repo.get_current_approved_version.side_effect = lambda lid: (
        _create_test_version(id_1, lid, is_current_approved=True)
        if lid == claim_1.lineage_id
        else _create_test_version(id_2, lid, is_current_approved=True)
    )
    mock_consent_repo.list_deeds_for_claim.side_effect = lambda cid: [
        _create_test_consent(claims_by_id[cid].artisan_id, cid)
    ]
    mock_evidence_repo.list_anchors_for_claim.side_effect = lambda cid: [_create_test_anchor(cid)]

    service = RetrievalService(
        claim_repo=mock_claim_repo,
        embedding_repo=mock_embedding_repo,
        consent_repo=mock_consent_repo,
        evidence_repo=mock_evidence_repo,
        policy_service=policy_service,
        embedding_provider=mock_embedding_provider,
    )

    query = RetrievalQuery(
        query_text="tie breaking query",
        fusion_strategy=FusionStrategy.LEXICAL_ONLY,
    )
    result = await service.retrieve_candidates(query)

    assert len(result.candidates) == 2
    # Even though claim_2 was first in mock list, claim_1 has smaller UUID so must be first
    assert result.candidates[0].claim_id == id_1
    assert result.candidates[1].claim_id == id_2
    assert result.candidates[0].final_rank == 1
    assert result.candidates[1].final_rank == 2


@pytest.mark.asyncio
async def test_candidate_bounding_to_top_k(
    mock_claim_repo: AsyncMock,
    mock_embedding_repo: AsyncMock,
    mock_consent_repo: AsyncMock,
    mock_evidence_repo: AsyncMock,
    policy_service: PolicyService,
    mock_embedding_provider: AsyncMock,
) -> None:
    """Verify candidate list is strictly truncated to top_k while preserving total count."""
    claims = [_create_test_claim() for _ in range(10)]
    mock_claim_repo.search_lexical_claims.return_value = [
        (c, float(10 - i)) for i, c in enumerate(claims)
    ]
    mock_claim_repo.get_current_approved_version.side_effect = lambda lid: _create_test_version(
        [c for c in claims if c.lineage_id == lid][0].id,
        lid,
        is_current_approved=True,
    )
    mock_consent_repo.list_deeds_for_claim.side_effect = lambda cid: [
        _create_test_consent(uuid.uuid4(), cid)
    ]
    mock_evidence_repo.list_anchors_for_claim.side_effect = lambda cid: [_create_test_anchor(cid)]

    service = RetrievalService(
        claim_repo=mock_claim_repo,
        embedding_repo=mock_embedding_repo,
        consent_repo=mock_consent_repo,
        evidence_repo=mock_evidence_repo,
        policy_service=policy_service,
        embedding_provider=mock_embedding_provider,
    )

    query = RetrievalQuery(
        query_text="bounding query",
        fusion_strategy=FusionStrategy.LEXICAL_ONLY,
        top_k=3,
    )
    result = await service.retrieve_candidates(query)

    assert result.total_candidates == 10
    assert len(result.candidates) == 3
    assert [c.final_rank for c in result.candidates] == [1, 2, 3]


@pytest.mark.asyncio
async def test_reranker_integration(
    mock_claim_repo: AsyncMock,
    mock_embedding_repo: AsyncMock,
    mock_consent_repo: AsyncMock,
    mock_evidence_repo: AsyncMock,
    policy_service: PolicyService,
    mock_embedding_provider: AsyncMock,
) -> None:
    """Verify cross-encoder reranker rescores candidates when apply_reranker=True."""
    claim_a = _create_test_claim(assertion_normalized_en="Claim A low relevance")
    claim_b = _create_test_claim(assertion_normalized_en="Claim B high relevance")
    claims_by_id = {claim_a.id: claim_a, claim_b.id: claim_b}

    # Lexical initially ranks A higher than B
    mock_claim_repo.search_lexical_claims.return_value = [
        (claim_a, 0.9),
        (claim_b, 0.5),
    ]
    mock_claim_repo.get_current_approved_version.side_effect = lambda lid: (
        _create_test_version(claims_by_id[claim_a.id].id, lid, is_current_approved=True)
        if lid == claim_a.lineage_id
        else _create_test_version(claims_by_id[claim_b.id].id, lid, is_current_approved=True)
    )
    mock_consent_repo.list_deeds_for_claim.side_effect = lambda cid: [
        _create_test_consent(claims_by_id[cid].artisan_id, cid)
    ]
    mock_evidence_repo.list_anchors_for_claim.side_effect = lambda cid: [_create_test_anchor(cid)]

    # Reranker provider flips order: scores B higher than A
    mock_reranker = AsyncMock()
    mock_reranker.rerank = AsyncMock(return_value=[0.20, 0.95])  # A=0.20, B=0.95

    service = RetrievalService(
        claim_repo=mock_claim_repo,
        embedding_repo=mock_embedding_repo,
        consent_repo=mock_consent_repo,
        evidence_repo=mock_evidence_repo,
        policy_service=policy_service,
        embedding_provider=mock_embedding_provider,
        reranker_provider=mock_reranker,
    )

    query = RetrievalQuery(
        query_text="rerank query",
        fusion_strategy=FusionStrategy.LEXICAL_ONLY,
        apply_reranker=True,
    )
    result = await service.retrieve_candidates(query)

    assert len(result.candidates) == 2
    # Reranker flipped order: Claim B is now #1
    assert result.candidates[0].claim_id == claim_b.id
    assert result.candidates[0].reranker_score == 0.95
    assert result.candidates[1].claim_id == claim_a.id
    assert result.candidates[1].reranker_score == 0.20


@pytest.mark.asyncio
async def test_active_artisan_consent_with_revoked_media_consent_purged(
    mock_claim_repo: AsyncMock,
    mock_embedding_repo: AsyncMock,
    mock_consent_repo: AsyncMock,
    mock_evidence_repo: AsyncMock,
    policy_service: PolicyService,
    mock_embedding_provider: AsyncMock,
) -> None:
    """Audit A: Active general artisan consent CANNOT override explicitly revoked media-level consent."""
    claim = _create_test_claim()
    media_id = uuid.uuid4()
    version = _create_test_version(claim.id, claim.lineage_id, is_current_approved=True)
    anchor = _create_test_anchor(claim.id, master_media_id=media_id)

    # Media-specific consent is REVOKED
    revoked_media_deed = _create_test_consent(
        artisan_id=claim.artisan_id,
        media_asset_id=media_id,
        is_revoked=True,
    )
    # Artisan has an active general consent
    active_artisan_deed = _create_test_consent(
        artisan_id=claim.artisan_id,
        is_revoked=False,
    )

    mock_claim_repo.search_lexical_claims.return_value = [(claim, 0.9)]
    mock_claim_repo.get_current_approved_version.return_value = version
    mock_evidence_repo.list_anchors_for_claim.return_value = [anchor]
    mock_consent_repo.list_deeds_for_media.return_value = [revoked_media_deed]
    mock_consent_repo.list_active_deeds_for_artisan.return_value = [active_artisan_deed]

    service = RetrievalService(
        claim_repo=mock_claim_repo,
        embedding_repo=mock_embedding_repo,
        consent_repo=mock_consent_repo,
        evidence_repo=mock_evidence_repo,
        policy_service=policy_service,
        embedding_provider=mock_embedding_provider,
    )

    query = RetrievalQuery(query_text="audit query", fusion_strategy=FusionStrategy.LEXICAL_ONLY)
    result = await service.retrieve_candidates(query)

    assert result.total_candidates == 0
    assert len(result.candidates) == 0


@pytest.mark.asyncio
async def test_multiple_supporting_media_where_one_has_revoked_consent_purged(
    mock_claim_repo: AsyncMock,
    mock_embedding_repo: AsyncMock,
    mock_consent_repo: AsyncMock,
    mock_evidence_repo: AsyncMock,
    policy_service: PolicyService,
    mock_embedding_provider: AsyncMock,
) -> None:
    """Audit A: Multiple supporting media where one media consent is revoked must fail closed."""
    claim = _create_test_claim()
    media_1 = uuid.uuid4()
    media_2 = uuid.uuid4()
    version = _create_test_version(claim.id, claim.lineage_id, is_current_approved=True)
    anchor_1 = _create_test_anchor(claim.id, master_media_id=media_1)
    anchor_2 = _create_test_anchor(claim.id, master_media_id=media_2)

    deed_1 = _create_test_consent(claim.artisan_id, media_asset_id=media_1, is_revoked=False)
    deed_2 = _create_test_consent(claim.artisan_id, media_asset_id=media_2, is_revoked=True)

    mock_claim_repo.search_lexical_claims.return_value = [(claim, 0.9)]
    mock_claim_repo.get_current_approved_version.return_value = version
    mock_evidence_repo.list_anchors_for_claim.return_value = [anchor_1, anchor_2]

    def _list_media_deeds(mid: uuid.UUID) -> list[ConsentDeed]:
        if mid == media_1:
            return [deed_1]
        if mid == media_2:
            return [deed_2]
        return []

    mock_consent_repo.list_deeds_for_media.side_effect = _list_media_deeds

    service = RetrievalService(
        claim_repo=mock_claim_repo,
        embedding_repo=mock_embedding_repo,
        consent_repo=mock_consent_repo,
        evidence_repo=mock_evidence_repo,
        policy_service=policy_service,
        embedding_provider=mock_embedding_provider,
    )

    query = RetrievalQuery(query_text="audit query", fusion_strategy=FusionStrategy.LEXICAL_ONLY)
    result = await service.retrieve_candidates(query)

    assert result.total_candidates == 0
    assert len(result.candidates) == 0


@pytest.mark.asyncio
async def test_multiple_supporting_media_scope_mismatch_purged(
    mock_claim_repo: AsyncMock,
    mock_embedding_repo: AsyncMock,
    mock_consent_repo: AsyncMock,
    mock_evidence_repo: AsyncMock,
    policy_service: PolicyService,
    mock_embedding_provider: AsyncMock,
) -> None:
    """Audit A: If one supporting media has RESEARCH_ONLY scope and caller has PUBLIC, claim is purged."""
    claim = _create_test_claim()
    media_1 = uuid.uuid4()
    media_2 = uuid.uuid4()
    version = _create_test_version(claim.id, claim.lineage_id, is_current_approved=True)
    anchor_1 = _create_test_anchor(claim.id, master_media_id=media_1)
    anchor_2 = _create_test_anchor(claim.id, master_media_id=media_2)

    deed_1 = _create_test_consent(
        claim.artisan_id, media_asset_id=media_1, access_scope=AccessScope.PUBLIC
    )
    deed_2 = _create_test_consent(
        claim.artisan_id, media_asset_id=media_2, access_scope=AccessScope.RESEARCH_ONLY
    )

    mock_claim_repo.search_lexical_claims.return_value = [(claim, 0.9)]
    mock_claim_repo.get_current_approved_version.return_value = version
    mock_evidence_repo.list_anchors_for_claim.return_value = [anchor_1, anchor_2]

    def _list_media_deeds(mid: uuid.UUID) -> list[ConsentDeed]:
        if mid == media_1:
            return [deed_1]
        if mid == media_2:
            return [deed_2]
        return []

    mock_consent_repo.list_deeds_for_media.side_effect = _list_media_deeds

    service = RetrievalService(
        claim_repo=mock_claim_repo,
        embedding_repo=mock_embedding_repo,
        consent_repo=mock_consent_repo,
        evidence_repo=mock_evidence_repo,
        policy_service=policy_service,
        embedding_provider=mock_embedding_provider,
    )

    # Caller only possesses PUBLIC scope
    query = RetrievalQuery(
        query_text="audit query",
        fusion_strategy=FusionStrategy.LEXICAL_ONLY,
        caller_scopes=["PUBLIC"],
    )
    result = await service.retrieve_candidates(query)

    assert result.total_candidates == 0
    assert len(result.candidates) == 0


@pytest.mark.asyncio
async def test_approval_status_and_current_version_flag_disagree_purged(
    mock_claim_repo: AsyncMock,
    mock_embedding_repo: AsyncMock,
    mock_consent_repo: AsyncMock,
    mock_evidence_repo: AsyncMock,
    policy_service: PolicyService,
    mock_embedding_provider: AsyncMock,
) -> None:
    """Audit A: Claims where status and current-version flag disagree are purged."""
    # Sub-case 1: claim.status is CANDIDATE, but version has is_current_approved_version=True
    claim_1 = _create_test_claim(status=ClaimStatus.CANDIDATE)
    version_1 = _create_test_version(claim_1.id, claim_1.lineage_id, is_current_approved=True)
    consent_1 = _create_test_consent(claim_1.artisan_id, claim_1.id)
    anchor_1 = _create_test_anchor(claim_1.id)

    # Sub-case 2: claim.status is ARTISAN_APPROVED, but version has is_current_approved_version=False
    claim_2 = _create_test_claim(status=ClaimStatus.ARTISAN_APPROVED)
    version_2 = _create_test_version(claim_2.id, claim_2.lineage_id, is_current_approved=False)
    consent_2 = _create_test_consent(claim_2.artisan_id, claim_2.id)
    anchor_2 = _create_test_anchor(claim_2.id)

    mock_claim_repo.search_lexical_claims.return_value = [(claim_1, 0.9), (claim_2, 0.8)]
    mock_claim_repo.get_current_approved_version.side_effect = lambda lid: (
        version_1 if lid == claim_1.lineage_id else version_2
    )
    mock_consent_repo.list_deeds_for_claim.side_effect = lambda cid: (
        [consent_1] if cid == claim_1.id else [consent_2]
    )
    mock_evidence_repo.list_anchors_for_claim.side_effect = lambda cid: (
        [anchor_1] if cid == claim_1.id else [anchor_2]
    )

    service = RetrievalService(
        claim_repo=mock_claim_repo,
        embedding_repo=mock_embedding_repo,
        consent_repo=mock_consent_repo,
        evidence_repo=mock_evidence_repo,
        policy_service=policy_service,
        embedding_provider=mock_embedding_provider,
    )

    query = RetrievalQuery(query_text="audit query", fusion_strategy=FusionStrategy.LEXICAL_ONLY)
    result = await service.retrieve_candidates(query)

    assert result.total_candidates == 0
    assert len(result.candidates) == 0


@pytest.mark.asyncio
async def test_fail_closed_when_consent_repository_raises_exception(
    mock_claim_repo: AsyncMock,
    mock_embedding_repo: AsyncMock,
    mock_consent_repo: AsyncMock,
    mock_evidence_repo: AsyncMock,
    policy_service: PolicyService,
    mock_embedding_provider: AsyncMock,
) -> None:
    """Audit A: Unhandled database/repository exceptions during eligibility gate must fail closed."""
    claim = _create_test_claim()
    version = _create_test_version(claim.id, claim.lineage_id, is_current_approved=True)
    anchor = _create_test_anchor(claim.id)

    mock_claim_repo.search_lexical_claims.return_value = [(claim, 0.9)]
    mock_claim_repo.get_current_approved_version.return_value = version
    mock_evidence_repo.list_anchors_for_claim.return_value = [anchor]
    # Repository fails during media consent lookup
    mock_consent_repo.list_deeds_for_media.side_effect = RuntimeError(
        "PostgreSQL transient connection drop"
    )

    service = RetrievalService(
        claim_repo=mock_claim_repo,
        embedding_repo=mock_embedding_repo,
        consent_repo=mock_consent_repo,
        evidence_repo=mock_evidence_repo,
        policy_service=policy_service,
        embedding_provider=mock_embedding_provider,
    )

    query = RetrievalQuery(query_text="audit query", fusion_strategy=FusionStrategy.LEXICAL_ONLY)
    # Must fail closed without bubbling unhandled exception to caller
    result = await service.retrieve_candidates(query)

    assert result.total_candidates == 0
    assert len(result.candidates) == 0


@pytest.mark.asyncio
async def test_non_finite_dense_query_vector_skips_dense_channel(
    mock_claim_repo: AsyncMock,
    mock_embedding_repo: AsyncMock,
    mock_consent_repo: AsyncMock,
    mock_evidence_repo: AsyncMock,
    policy_service: PolicyService,
    mock_embedding_provider: AsyncMock,
) -> None:
    """Audit C: Non-finite query vector (NaN or Inf) gracefully skips dense channel."""
    claim = _create_test_claim()
    version = _create_test_version(claim.id, claim.lineage_id, is_current_approved=True)
    consent = _create_test_consent(claim.artisan_id, claim.id)
    anchor = _create_test_anchor(claim.id)

    # Lexical channel succeeds
    mock_claim_repo.search_lexical_claims.return_value = [(claim, 0.75)]
    mock_claim_repo.get_current_approved_version.return_value = version
    mock_consent_repo.list_deeds_for_claim.return_value = [consent]
    mock_evidence_repo.list_anchors_for_claim.return_value = [anchor]

    # Embedding provider returns NaN vector
    nan_vector = [float("nan")] * 1024
    mock_embedding_provider.embed_texts.return_value = [nan_vector]

    service = RetrievalService(
        claim_repo=mock_claim_repo,
        embedding_repo=mock_embedding_repo,
        consent_repo=mock_consent_repo,
        evidence_repo=mock_evidence_repo,
        policy_service=policy_service,
        embedding_provider=mock_embedding_provider,
    )

    query = RetrievalQuery(
        query_text="nan vector query",
        fusion_strategy=FusionStrategy.RRF,
    )
    result = await service.retrieve_candidates(query)

    # Dense channel is skipped, lexical candidate survives
    assert result.total_candidates == 1
    assert result.candidates[0].claim_id == claim.id
