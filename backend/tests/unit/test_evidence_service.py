"""Unit tests for Stage 21 EvidenceService and Candidate Bounding Firewall."""

import uuid
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.adapters.interfaces import RetrievedEvidenceBundle
from app.domain.base import utc_now
from app.domain.claims import ClaimStatus, ClaimType, ClaimVersion, KnowledgeClaim
from app.domain.consent import AccessScope, ConsentDeed, UsageRights
from app.domain.evidence import (
    ClaimEvidenceAnchor,
    Keyframe,
    MasterMediaAsset,
    MediaSegment,
    MediaType,
    TranscriptSpan,
)
from app.domain.evidence_bundle import CandidateBoundingConfig
from app.domain.relationships import ClaimRelationship, RelationshipType
from app.domain.retrieval import FusionStrategy, RetrievalResult, ScoredClaimCandidate
from app.services.evidence_service import EvidenceService
from app.services.policy_service import PolicyDecision, PolicyService


def create_sample_claim(
    claim_id: uuid.UUID | None = None,
    lineage_id: uuid.UUID | None = None,
    artisan_id: uuid.UUID | None = None,
    status: ClaimStatus = ClaimStatus.ARTISAN_APPROVED,
    assertion: str = "Traditional cire-perdue method",
) -> KnowledgeClaim:
    cid = claim_id or uuid.uuid4()
    lid = lineage_id or uuid.uuid4()
    aid = artisan_id or uuid.uuid4()
    return KnowledgeClaim(
        id=cid,
        lineage_id=lid,
        artisan_id=aid,
        tradition_id=uuid.uuid4(),
        claim_type=ClaimType.TECHNIQUE,
        assertion_original=assertion,
        assertion_normalized_en="Lost-wax casting process",
        status=status,
        created_at=utc_now(),
    )


def create_sample_version(
    claim_id: uuid.UUID,
    lineage_id: uuid.UUID,
    version_number: int = 1,
    is_current: bool = True,
) -> ClaimVersion:
    return ClaimVersion(
        id=uuid.uuid4(),
        claim_id=claim_id,
        lineage_id=lineage_id,
        version_number=version_number,
        is_current_approved_version=is_current,
        assertion_snapshot="Traditional cire-perdue method",
        created_at=utc_now(),
    )


def create_sample_anchor(
    claim_id: uuid.UUID,
    master_media_id: uuid.UUID,
    segment_id: uuid.UUID | None = None,
    keyframe_id: uuid.UUID | None = None,
    transcript_id: uuid.UUID | None = None,
) -> ClaimEvidenceAnchor:
    seg = segment_id
    if seg is None and keyframe_id is None and transcript_id is None:
        seg = uuid.uuid4()
    return ClaimEvidenceAnchor(
        id=uuid.uuid4(),
        claim_id=claim_id,
        master_media_id=master_media_id,
        media_segment_id=seg,
        keyframe_id=keyframe_id,
        transcript_id=transcript_id,
        confidence_score=0.95,
        created_at=utc_now(),
    )


def create_sample_consent_deed(
    artisan_id: uuid.UUID,
    media_asset_id: uuid.UUID | None = None,
    claim_id: uuid.UUID | None = None,
    is_revoked: bool = False,
    allows_ai_processing: bool = True,
    access_scope: AccessScope = AccessScope.PUBLIC,
) -> ConsentDeed:
    return ConsentDeed(
        id=uuid.uuid4(),
        artisan_id=artisan_id,
        media_asset_id=media_asset_id,
        claim_id=claim_id,
        access_scope=access_scope,
        usage_rights=UsageRights.EDUCATIONAL_NON_COMMERCIAL,
        allows_ai_processing=allows_ai_processing,
        is_revoked=is_revoked,
        revoked_at=utc_now() if is_revoked else None,
        created_at=utc_now(),
    )


def create_sample_candidate(
    claim: KnowledgeClaim,
    rank: int = 1,
    score: float = 0.9,
) -> ScoredClaimCandidate:
    return ScoredClaimCandidate(
        claim_id=claim.id,
        lineage_id=claim.lineage_id,
        artisan_id=claim.artisan_id,
        tradition_id=claim.tradition_id,
        assertion_original=claim.assertion_original,
        assertion_normalized_en=claim.assertion_normalized_en,
        lexical_rank=rank,
        vector_rank=rank,
        lexical_score=score,
        vector_score=score,
        fused_score=score,
        final_rank=rank,
    )


@pytest.fixture
def mock_repos() -> dict[str, Any]:
    claim_repo = AsyncMock()
    evidence_repo = AsyncMock()
    consent_repo = AsyncMock()
    policy_service = MagicMock(spec=PolicyService)
    craft_repo = AsyncMock()

    # Default policy service: allow
    policy_service.evaluate_retrieval_eligibility.return_value = PolicyDecision(
        allowed=True,
        code="ELIGIBLE",
        reason="Eligible for educational retrieval",
    )

    return {
        "claim_repo": claim_repo,
        "evidence_repo": evidence_repo,
        "consent_repo": consent_repo,
        "policy_service": policy_service,
        "craft_repo": craft_repo,
    }


@pytest.fixture
def evidence_service(mock_repos: dict[str, Any]) -> EvidenceService:
    return EvidenceService(
        claim_repo=mock_repos["claim_repo"],
        evidence_repo=mock_repos["evidence_repo"],
        consent_repo=mock_repos["consent_repo"],
        policy_service=mock_repos["policy_service"],
        craft_repo=mock_repos["craft_repo"],
    )


@pytest.mark.asyncio
async def test_empty_retrieval_result_returns_empty_bundle(
    evidence_service: EvidenceService,
) -> None:
    """Verify empty retrieval result assembles a valid empty bundle without errors."""
    retrieval_res = RetrievalResult(
        query_text="Bronze casting",
        candidates=[],
        total_candidates=0,
        fusion_strategy=FusionStrategy.RRF,
        trace_id="test-trace-1",
    )
    bundle = await evidence_service.assemble_evidence_bundle(retrieval_res)
    assert isinstance(bundle, RetrievedEvidenceBundle)
    assert bundle.query == "Bronze casting"
    assert len(bundle.claims) == 0
    assert len(bundle.evidence_anchors) == 0
    assert len(bundle.relationships) == 0
    assert len(bundle.usage_rights) == 0


@pytest.mark.asyncio
async def test_assemble_evidence_bundle_happy_path(
    evidence_service: EvidenceService, mock_repos: dict[str, Any]
) -> None:
    """Verify complete evidence bundle assembly with hydrated bounds and opaque refs."""
    claim = create_sample_claim()
    version = create_sample_version(claim.id, claim.lineage_id)
    media_id = uuid.UUID("00000000-0000-0000-0000-000000000001")
    seg_id = uuid.UUID("00000000-0000-0000-0000-000000000002")
    kf_id = uuid.UUID("00000000-0000-0000-0000-000000000003")
    tr_id = uuid.UUID("00000000-0000-0000-0000-000000000004")

    anchor = create_sample_anchor(
        claim_id=claim.id,
        master_media_id=media_id,
        segment_id=seg_id,
        keyframe_id=kf_id,
        transcript_id=tr_id,
    )
    deed = create_sample_consent_deed(artisan_id=claim.artisan_id, media_asset_id=media_id)

    mock_repos["claim_repo"].get_claim.return_value = claim
    mock_repos["claim_repo"].get_current_approved_version.return_value = version
    mock_repos["claim_repo"].list_relationships_for_claim.return_value = []
    mock_repos["evidence_repo"].list_anchors_for_claim.return_value = [anchor]
    mock_repos["consent_repo"].list_deeds_for_media.return_value = [deed]

    # Hydration mocks
    master_media = MasterMediaAsset(
        id=media_id,
        artisan_id=claim.artisan_id,
        tradition_id=claim.tradition_id,
        sha256_checksum="a" * 64,
        s3_key="masters/video.mp4",
        media_type=MediaType.VIDEO,
        file_size_bytes=1000,
        created_at=utc_now(),
    )
    mock_repos["evidence_repo"].get_master_media.return_value = master_media
    mock_repos["evidence_repo"].get_segment.return_value = MediaSegment(
        id=seg_id,
        master_media_id=media_id,
        start_ms=1000,
        end_ms=4500,
        created_at=utc_now(),
    )
    mock_repos["evidence_repo"].get_keyframe.return_value = Keyframe(
        id=kf_id,
        master_media_id=media_id,
        s3_key="keyframes/kf1.jpg",
        box_x=0.1,
        box_y=0.2,
        box_w=0.4,
        box_h=0.5,
        created_at=utc_now(),
    )
    mock_repos["evidence_repo"].get_transcript.return_value = TranscriptSpan(
        id=tr_id,
        master_media_id=media_id,
        text_vernacular="Cire-perdue molten bronze pouring",
        created_at=utc_now(),
    )

    candidate = create_sample_candidate(claim, rank=1, score=0.93)
    retrieval_res = RetrievalResult(
        query_text="bronze casting",
        candidates=[candidate],
        total_candidates=1,
        fusion_strategy=FusionStrategy.RRF,
        trace_id="test-trace-2",
    )

    bundle = await evidence_service.assemble_evidence_bundle(retrieval_res)
    assert len(bundle.claims) == 1
    assert bundle.claims[0]["claim_id"] == str(claim.id)
    assert bundle.claims[0]["version_number"] == 1
    assert bundle.claims[0]["retrieval_rank"] == 1

    assert len(bundle.evidence_anchors) == 1
    anc = bundle.evidence_anchors[0]
    assert anc["anchor_id"] == str(anchor.id)
    assert anc["evidence_ref"].startswith("ev_")
    assert str(anchor.id) not in anc["evidence_ref"]  # internal database anchor.id never leaked
    assert "masters" not in anc["evidence_ref"]  # zero storage key leakage
    assert "s3://" not in anc["evidence_ref"]

    from app.adapters.storage.evidence_token import verify_evidence_token

    tok_payload = verify_evidence_token(anc["evidence_ref"])
    assert tok_payload.master_media_id == media_id
    assert tok_payload.claim_id == claim.id
    assert tok_payload.media_segment_id == seg_id
    assert tok_payload.keyframe_id == kf_id

    assert anc["temporal_bounds"] == {"start_ms": 1000, "end_ms": 4500}
    assert anc["spatial_bounds"] == {"box_x": 0.1, "box_y": 0.2, "box_w": 0.4, "box_h": 0.5}
    assert anc["transcript_excerpt"] == "Cire-perdue molten bronze pouring"

    assert len(bundle.usage_rights) == 1
    assert bundle.usage_rights[0]["allows_ai_processing"] is True


@pytest.mark.asyncio
async def test_candidate_bounding_deduplicates_and_limits_top_k(
    evidence_service: EvidenceService, mock_repos: dict[str, Any]
) -> None:
    """Verify Candidate Bounding Firewall truncates to max_candidates and deduplicates."""
    claims = [create_sample_claim() for _ in range(7)]
    claims_map = {c.id: c for c in claims}
    versions_map = {c.lineage_id: create_sample_version(c.id, c.lineage_id) for c in claims}
    media_id = uuid.uuid4()
    anchors_map = {
        c.id: [create_sample_anchor(claim_id=c.id, master_media_id=media_id)] for c in claims
    }
    mock_repos["claim_repo"].get_claim.side_effect = lambda cid: claims_map.get(cid)
    mock_repos["claim_repo"].get_current_approved_version.side_effect = lambda lid: (
        versions_map.get(lid)
    )
    mock_repos["claim_repo"].list_relationships_for_claim.return_value = []
    mock_repos["evidence_repo"].list_anchors_for_claim.side_effect = lambda cid: anchors_map.get(
        cid, []
    )
    mock_repos["evidence_repo"].get_master_media.return_value = MasterMediaAsset(
        id=media_id,
        artisan_id=claims[0].artisan_id,
        tradition_id=claims[0].tradition_id,
        sha256_checksum="b" * 64,
        s3_key="masters/v.mp4",
        media_type=MediaType.VIDEO,
        file_size_bytes=100,
        created_at=utc_now(),
    )
    deed = create_sample_consent_deed(artisan_id=claims[0].artisan_id, media_asset_id=media_id)
    mock_repos["consent_repo"].list_deeds_for_media.return_value = [deed]

    # Construct candidates with duplicate claims and > max_candidates (7 items, 1 duplicate)
    candidates = [
        create_sample_candidate(c, rank=idx + 1, score=0.9 - idx * 0.05)
        for idx, c in enumerate(claims)
    ]
    # Insert duplicate of claim 0
    candidates.insert(1, candidates[0])

    config = CandidateBoundingConfig(max_candidates=4)
    retrieval_res = RetrievalResult(
        query_text="test query",
        candidates=candidates,
        total_candidates=len(candidates),
        fusion_strategy=FusionStrategy.RRF,
        trace_id="test-trace-3",
    )

    bundle = await evidence_service.assemble_evidence_bundle(retrieval_res, config=config)
    # Bounded to max_candidates=4
    assert len(bundle.claims) == 4
    # Unique claims
    claim_ids = [c["claim_id"] for c in bundle.claims]
    assert len(claim_ids) == len(set(claim_ids))


@pytest.mark.asyncio
async def test_late_evidence_validation_rejects_missing_physical_media(
    evidence_service: EvidenceService, mock_repos: dict[str, Any]
) -> None:
    """Verify anchor is rejected when physical master media does not exist."""
    claim = create_sample_claim()
    version = create_sample_version(claim.id, claim.lineage_id)
    anchor = create_sample_anchor(claim_id=claim.id, master_media_id=uuid.uuid4())
    deed = create_sample_consent_deed(
        artisan_id=claim.artisan_id, media_asset_id=anchor.master_media_id
    )

    mock_repos["claim_repo"].get_claim.return_value = claim
    mock_repos["claim_repo"].get_current_approved_version.return_value = version
    mock_repos["evidence_repo"].list_anchors_for_claim.return_value = [anchor]
    mock_repos["consent_repo"].list_deeds_for_media.return_value = [deed]

    # Master media is None in physical repository
    mock_repos["evidence_repo"].get_master_media.return_value = None

    candidate = create_sample_candidate(claim)
    retrieval_res = RetrievalResult(
        query_text="bronze",
        candidates=[candidate],
        total_candidates=1,
        fusion_strategy=FusionStrategy.RRF,
        trace_id="test-trace-4",
    )

    # When require_physical_media=True, candidate should be pruned
    config = CandidateBoundingConfig(require_physical_media=True)
    bundle = await evidence_service.assemble_evidence_bundle(retrieval_res, config=config)
    assert len(bundle.claims) == 0
    assert len(bundle.evidence_anchors) == 0


@pytest.mark.asyncio
async def test_revoked_media_consent_overrides_artisan_consent(
    evidence_service: EvidenceService, mock_repos: dict[str, Any]
) -> None:
    """Verify revoked media-specific consent fails closed and cannot be overridden by artisan consent."""
    claim = create_sample_claim()
    version = create_sample_version(claim.id, claim.lineage_id)
    media_id = uuid.uuid4()
    anchor = create_sample_anchor(claim_id=claim.id, master_media_id=media_id)

    # Media deed is REVOKED
    revoked_media_deed = create_sample_consent_deed(
        artisan_id=claim.artisan_id,
        media_asset_id=media_id,
        is_revoked=True,
    )
    # Artisan deed is ACTIVE
    active_artisan_deed = create_sample_consent_deed(
        artisan_id=claim.artisan_id,
        media_asset_id=None,
        is_revoked=False,
    )

    mock_repos["claim_repo"].get_claim.return_value = claim
    mock_repos["claim_repo"].get_current_approved_version.return_value = version
    mock_repos["evidence_repo"].list_anchors_for_claim.return_value = [anchor]
    mock_repos["consent_repo"].list_deeds_for_media.return_value = [revoked_media_deed]
    mock_repos["consent_repo"].list_active_deeds_for_artisan.return_value = [active_artisan_deed]

    candidate = create_sample_candidate(claim)
    retrieval_res = RetrievalResult(
        query_text="bronze",
        candidates=[candidate],
        total_candidates=1,
        fusion_strategy=FusionStrategy.RRF,
        trace_id="test-trace-5",
    )

    bundle = await evidence_service.assemble_evidence_bundle(retrieval_res)
    # Candidate must be PRUNED because media deed is revoked
    assert len(bundle.claims) == 0
    assert len(bundle.evidence_anchors) == 0


@pytest.mark.asyncio
async def test_multi_media_claim_with_one_revoked_deed_is_pruned(
    evidence_service: EvidenceService, mock_repos: dict[str, Any]
) -> None:
    """Verify that multi-anchor claim with one revoked media asset fails closed."""
    claim = create_sample_claim()
    version = create_sample_version(claim.id, claim.lineage_id)
    m1 = uuid.uuid4()
    m2 = uuid.uuid4()
    a1 = create_sample_anchor(claim_id=claim.id, master_media_id=m1)
    a2 = create_sample_anchor(claim_id=claim.id, master_media_id=m2)

    # m1 has active deed, m2 has revoked deed
    d1 = create_sample_consent_deed(
        artisan_id=claim.artisan_id, media_asset_id=m1, is_revoked=False
    )
    d2 = create_sample_consent_deed(artisan_id=claim.artisan_id, media_asset_id=m2, is_revoked=True)

    mock_repos["claim_repo"].get_claim.return_value = claim
    mock_repos["claim_repo"].get_current_approved_version.return_value = version
    mock_repos["evidence_repo"].list_anchors_for_claim.return_value = [a1, a2]

    async def mock_list_deeds(mid: uuid.UUID) -> list[ConsentDeed]:
        if mid == m1:
            return [d1]
        elif mid == m2:
            return [d2]
        return []

    mock_repos["consent_repo"].list_deeds_for_media.side_effect = mock_list_deeds

    candidate = create_sample_candidate(claim)
    retrieval_res = RetrievalResult(
        query_text="bronze",
        candidates=[candidate],
        total_candidates=1,
        fusion_strategy=FusionStrategy.RRF,
        trace_id="test-trace-6",
    )

    bundle = await evidence_service.assemble_evidence_bundle(retrieval_res)
    assert len(bundle.claims) == 0


@pytest.mark.asyncio
async def test_ai_processing_forbidden_prunes_candidate(
    evidence_service: EvidenceService, mock_repos: dict[str, Any]
) -> None:
    """Verify that consent without AI processing permission prunes candidate."""
    claim = create_sample_claim()
    version = create_sample_version(claim.id, claim.lineage_id)
    media_id = uuid.uuid4()
    anchor = create_sample_anchor(claim_id=claim.id, master_media_id=media_id)

    # Deed has allows_ai_processing=False
    deed = create_sample_consent_deed(
        artisan_id=claim.artisan_id,
        media_asset_id=media_id,
        allows_ai_processing=False,
    )

    mock_repos["claim_repo"].get_claim.return_value = claim
    mock_repos["claim_repo"].get_current_approved_version.return_value = version
    mock_repos["evidence_repo"].list_anchors_for_claim.return_value = [anchor]
    mock_repos["consent_repo"].list_deeds_for_media.return_value = [deed]

    candidate = create_sample_candidate(claim)
    retrieval_res = RetrievalResult(
        query_text="bronze",
        candidates=[candidate],
        total_candidates=1,
        fusion_strategy=FusionStrategy.RRF,
        trace_id="test-trace-7",
    )

    bundle = await evidence_service.assemble_evidence_bundle(retrieval_res)
    assert len(bundle.claims) == 0


@pytest.mark.asyncio
async def test_relational_edge_traversal_bounded_and_excludes_unadmitted_claims(
    evidence_service: EvidenceService, mock_repos: dict[str, Any]
) -> None:
    """Verify multi-artisan relational traversal retains edges ONLY between admitted claims and enforces bounding limit."""
    claim1 = create_sample_claim(assertion="Method 1")
    claim2 = create_sample_claim(assertion="Method 2")
    version1 = create_sample_version(claim1.id, claim1.lineage_id)
    version2 = create_sample_version(claim2.id, claim2.lineage_id)

    media_id1 = uuid.uuid4()
    media_id2 = uuid.uuid4()
    anchor1 = create_sample_anchor(claim_id=claim1.id, master_media_id=media_id1)
    anchor2 = create_sample_anchor(claim_id=claim2.id, master_media_id=media_id2)

    deed1 = create_sample_consent_deed(artisan_id=claim1.artisan_id, media_asset_id=media_id1)
    deed2 = create_sample_consent_deed(artisan_id=claim2.artisan_id, media_asset_id=media_id2)

    async def mock_get_claim(cid: uuid.UUID) -> KnowledgeClaim | None:
        if cid == claim1.id:
            return claim1
        if cid == claim2.id:
            return claim2
        return None

    async def mock_get_version(lid: uuid.UUID) -> ClaimVersion | None:
        if lid == claim1.lineage_id:
            return version1
        if lid == claim2.lineage_id:
            return version2
        return None

    async def mock_list_anchors(cid: uuid.UUID) -> list[ClaimEvidenceAnchor]:
        if cid == claim1.id:
            return [anchor1]
        if cid == claim2.id:
            return [anchor2]
        return []

    async def mock_get_master_media(mid: uuid.UUID) -> MasterMediaAsset | None:
        return MasterMediaAsset(
            id=mid,
            artisan_id=uuid.uuid4(),
            tradition_id=uuid.uuid4(),
            sha256_checksum="c" * 64,
            s3_key=f"masters/{mid}.mp4",
            media_type=MediaType.VIDEO,
            file_size_bytes=100,
            created_at=utc_now(),
        )

    async def mock_list_deeds(mid: uuid.UUID) -> list[ConsentDeed]:
        if mid == media_id1:
            return [deed1]
        if mid == media_id2:
            return [deed2]
        return []

    mock_repos["claim_repo"].get_claim.side_effect = mock_get_claim
    mock_repos["claim_repo"].get_current_approved_version.side_effect = mock_get_version
    mock_repos["evidence_repo"].list_anchors_for_claim.side_effect = mock_list_anchors
    mock_repos["evidence_repo"].get_master_media.side_effect = mock_get_master_media
    mock_repos["consent_repo"].list_deeds_for_media.side_effect = mock_list_deeds

    # Provide relationships: 2 valid between claim1 and claim2, and 2 pointing to unadmitted claims
    unadmitted_cid = uuid.uuid4()
    rels = [
        ClaimRelationship(
            id=uuid.uuid4(),
            source_claim_id=claim1.id,
            target_claim_id=claim2.id,
            relationship_type=RelationshipType.VARIES_FROM,
            description="Valid variation 1",
            created_at=utc_now(),
        ),
        ClaimRelationship(
            id=uuid.uuid4(),
            source_claim_id=claim2.id,
            target_claim_id=claim1.id,
            relationship_type=RelationshipType.CORROBORATES,
            description="Valid corroboration 2",
            created_at=utc_now(),
        ),
        ClaimRelationship(
            id=uuid.uuid4(),
            source_claim_id=claim1.id,
            target_claim_id=unadmitted_cid,  # Must be excluded!
            relationship_type=RelationshipType.VARIES_FROM,
            description="Invalid unadmitted edge 3",
            created_at=utc_now(),
        ),
        ClaimRelationship(
            id=uuid.uuid4(),
            source_claim_id=unadmitted_cid,  # Must be excluded!
            target_claim_id=claim1.id,
            relationship_type=RelationshipType.CONTRADICTS,
            description="Invalid unadmitted edge 4",
            created_at=utc_now(),
        ),
    ]
    mock_repos["claim_repo"].list_relationships_for_claim.return_value = rels

    cand1 = create_sample_candidate(claim1, rank=1, score=0.95)
    cand2 = create_sample_candidate(claim2, rank=2, score=0.90)
    retrieval_res = RetrievalResult(
        query_text="bronze casting",
        candidates=[cand1, cand2],
        total_candidates=2,
        fusion_strategy=FusionStrategy.RRF,
        trace_id="test-trace-rel-1",
    )

    bundle = await evidence_service.assemble_evidence_bundle(retrieval_res)
    assert len(bundle.claims) == 2
    # Only edges connecting both admitted claims survive
    assert len(bundle.relationships) == 2
    for r in bundle.relationships:
        assert r["source_claim_id"] in (str(claim1.id), str(claim2.id))
        assert r["target_claim_id"] in (str(claim1.id), str(claim2.id))
        assert str(unadmitted_cid) not in (r["source_claim_id"], r["target_claim_id"])


@pytest.mark.asyncio
async def test_anchors_bounded_during_collection_without_unbounded_loading(
    evidence_service: EvidenceService, mock_repos: dict[str, Any]
) -> None:
    """Verify max_anchors_per_claim is enforced during collection and does not trigger unbounded repository queries."""
    claim = create_sample_claim()
    version = create_sample_version(claim.id, claim.lineage_id)
    media_ids = [uuid.uuid4() for _ in range(10)]
    anchors = [create_sample_anchor(claim_id=claim.id, master_media_id=mid) for mid in media_ids]
    deeds = [
        create_sample_consent_deed(artisan_id=claim.artisan_id, media_asset_id=mid)
        for mid in media_ids
    ]

    mock_repos["claim_repo"].get_claim.return_value = claim
    mock_repos["claim_repo"].get_current_approved_version.return_value = version
    mock_repos["evidence_repo"].list_anchors_for_claim.return_value = anchors

    media_fetches: list[uuid.UUID] = []

    async def mock_get_master_media(mid: uuid.UUID) -> MasterMediaAsset | None:
        media_fetches.append(mid)
        return MasterMediaAsset(
            id=mid,
            artisan_id=claim.artisan_id,
            tradition_id=claim.tradition_id,
            sha256_checksum="a" * 64,
            s3_key=f"masters/{mid}.mp4",
            media_type=MediaType.VIDEO,
            file_size_bytes=1000,
            created_at=utc_now(),
        )

    mock_repos["evidence_repo"].get_master_media.side_effect = mock_get_master_media
    mock_repos["consent_repo"].list_deeds_for_media.return_value = [deeds[0]]

    candidate = create_sample_candidate(claim)
    retrieval_res = RetrievalResult(
        query_text="wax",
        candidates=[candidate],
        total_candidates=1,
        fusion_strategy=FusionStrategy.RRF,
        trace_id="test-trace-collect-1",
    )

    # Limit to 2 anchors per claim
    cfg = CandidateBoundingConfig(max_anchors_per_claim=2, max_total_anchors=25)
    bundle = await evidence_service.assemble_evidence_bundle(retrieval_res, config=cfg)

    assert len(bundle.evidence_anchors) == 2
    # Crucial: verify that hydration loop terminated after 2 anchors rather than fetching all 10
    assert len(media_fetches) == 2


@pytest.mark.asyncio
async def test_evidence_ref_cryptographic_verification_and_non_authorization(
    evidence_service: EvidenceService, mock_repos: dict[str, Any]
) -> None:
    """Verify evidence_ref is a verifiable cryptographic token and cannot bypass policy on resolution."""
    from app.adapters.storage.evidence_token import (
        resolve_evidence_stream,
        verify_evidence_token,
    )
    from app.core.errors import AuthorizationError
    from app.domain.identity import SecurityContext, UserRole

    claim = create_sample_claim()
    version = create_sample_version(claim.id, claim.lineage_id)
    media_id = uuid.uuid4()
    anchor = create_sample_anchor(claim_id=claim.id, master_media_id=media_id)
    deed = create_sample_consent_deed(artisan_id=claim.artisan_id, media_asset_id=media_id)

    master_media = MasterMediaAsset(
        id=media_id,
        artisan_id=claim.artisan_id,
        tradition_id=claim.tradition_id,
        sha256_checksum="b" * 64,
        s3_key="vault/01/video.mp4",
        media_type=MediaType.VIDEO,
        file_size_bytes=5000,
        created_at=utc_now(),
    )

    mock_repos["claim_repo"].get_claim.return_value = claim
    mock_repos["claim_repo"].get_current_approved_version.return_value = version
    mock_repos["evidence_repo"].list_anchors_for_claim.return_value = [anchor]
    mock_repos["evidence_repo"].get_master_media.return_value = master_media
    mock_repos["consent_repo"].list_deeds_for_media.return_value = [deed]

    candidate = create_sample_candidate(claim)
    retrieval_res = RetrievalResult(
        query_text="bronze casting",
        candidates=[candidate],
        total_candidates=1,
        fusion_strategy=FusionStrategy.RRF,
        trace_id="test-trace-token-1",
    )

    bundle = await evidence_service.assemble_evidence_bundle(retrieval_res)
    assert len(bundle.evidence_anchors) == 1
    token = bundle.evidence_anchors[0]["evidence_ref"]

    # 1. Verification succeeds for valid token
    payload = verify_evidence_token(token)
    assert payload.master_media_id == media_id
    assert payload.claim_id == claim.id

    # 2. Tampered token fails verification
    tampered_token = token[:-4] + "xxxx"
    with pytest.raises(AuthorizationError):
        verify_evidence_token(tampered_token)

    # 3. Possession of token does NOT grant authorization if policy denies stream access
    mock_storage = MagicMock()
    mock_policy = MagicMock()
    mock_policy.evaluate_contextual_policy.return_value = PolicyDecision(
        allowed=False,
        code="CONSENT_REVOKED",
        reason="Media-specific consent has been revoked",
    )

    unauthorized_context = SecurityContext(
        user_id=uuid.uuid4(),
        email="learner@example.com",
        username="learner1",
        role=UserRole.LEARNER,
        scopes=["PUBLIC"],
    )

    with pytest.raises(AuthorizationError, match="Media-specific consent has been revoked"):
        resolve_evidence_stream(
            evidence_ref=token,
            master_media=master_media,
            context=unauthorized_context,
            policy_service=mock_policy,
            consent=deed,
            storage_adapter=mock_storage,
        )


@pytest.mark.asyncio
async def test_empty_s3_key_on_master_media_rejects_anchor(
    evidence_service: EvidenceService, mock_repos: dict[str, Any]
) -> None:
    """Verify master media record with empty s3_key fails physical media check and prunes candidate."""
    claim = create_sample_claim()
    version = create_sample_version(claim.id, claim.lineage_id)
    media_id = uuid.uuid4()
    anchor = create_sample_anchor(claim_id=claim.id, master_media_id=media_id)
    deed = create_sample_consent_deed(artisan_id=claim.artisan_id, media_asset_id=media_id)

    # Master media with empty s3_key
    master_media = MasterMediaAsset(
        id=media_id,
        artisan_id=claim.artisan_id,
        tradition_id=claim.tradition_id,
        sha256_checksum="d" * 64,
        s3_key="",  # Empty physical key!
        media_type=MediaType.VIDEO,
        file_size_bytes=0,
        created_at=utc_now(),
    )

    mock_repos["claim_repo"].get_claim.return_value = claim
    mock_repos["claim_repo"].get_current_approved_version.return_value = version
    mock_repos["evidence_repo"].list_anchors_for_claim.return_value = [anchor]
    mock_repos["evidence_repo"].get_master_media.return_value = master_media
    mock_repos["consent_repo"].list_deeds_for_media.return_value = [deed]

    candidate = create_sample_candidate(claim)
    retrieval_res = RetrievalResult(
        query_text="bronze casting",
        candidates=[candidate],
        total_candidates=1,
        fusion_strategy=FusionStrategy.RRF,
        trace_id="test-trace-empty-key-1",
    )

    bundle = await evidence_service.assemble_evidence_bundle(retrieval_res)
    # Groundless claim due to empty physical media key pruned
    assert len(bundle.claims) == 0
    assert len(bundle.evidence_anchors) == 0
