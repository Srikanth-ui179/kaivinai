"""Unit tests for EmbeddingService business logic, invariants, and eligibility checks."""

import uuid
from unittest.mock import AsyncMock

import pytest

from app.adapters.embeddings.mock import MockEmbeddingAdapter
from app.domain.base import utc_now
from app.domain.claims import ClaimStatus, ClaimType, ClaimVersion, KnowledgeClaim
from app.domain.consent import AccessScope, ConsentDeed, UsageRights
from app.domain.embeddings import (
    ClaimEmbedding,
    EmbeddingModel,
    IndexingStatus,
)
from app.domain.evidence import ClaimEvidenceAnchor
from app.repositories.claim_repo import ClaimRepository
from app.repositories.consent_repo import ConsentRepository
from app.repositories.embedding_repo import EmbeddingRepository
from app.repositories.evidence_repo import EvidenceRepository
from app.services.embedding_service import (
    DEFAULT_EMBEDDING_MODEL_NAME,
    EmbeddingProviderError,
    EmbeddingService,
    EmbeddingValidationError,
)


@pytest.fixture
def claim_id() -> uuid.UUID:
    return uuid.uuid4()


@pytest.fixture
def lineage_id() -> uuid.UUID:
    return uuid.uuid4()


@pytest.fixture
def artisan_id() -> uuid.UUID:
    return uuid.uuid4()


@pytest.fixture
def tradition_id() -> uuid.UUID:
    return uuid.uuid4()


@pytest.fixture
def model_id() -> uuid.UUID:
    return uuid.uuid4()


@pytest.fixture
def active_model(model_id: uuid.UUID) -> EmbeddingModel:
    return EmbeddingModel(
        id=model_id,
        model_name=DEFAULT_EMBEDDING_MODEL_NAME,
        provider="mock-internal",
        dimension=1024,
        is_active=True,
    )


@pytest.fixture
def approved_claim(
    claim_id: uuid.UUID,
    lineage_id: uuid.UUID,
    artisan_id: uuid.UUID,
    tradition_id: uuid.UUID,
) -> KnowledgeClaim:
    return KnowledgeClaim(
        id=claim_id,
        lineage_id=lineage_id,
        artisan_id=artisan_id,
        tradition_id=tradition_id,
        claim_type=ClaimType.TECHNIQUE,
        assertion_original="Master bronze casting requires traditional bee wax.",
        assertion_normalized_en="Master bronze casting requires traditional bee wax.",
        status=ClaimStatus.ARTISAN_APPROVED,
    )


@pytest.fixture
def candidate_claim(
    claim_id: uuid.UUID,
    lineage_id: uuid.UUID,
    artisan_id: uuid.UUID,
    tradition_id: uuid.UUID,
) -> KnowledgeClaim:
    return KnowledgeClaim(
        id=claim_id,
        lineage_id=lineage_id,
        artisan_id=artisan_id,
        tradition_id=tradition_id,
        claim_type=ClaimType.TECHNIQUE,
        assertion_original="Draft candidate assertion",
        status=ClaimStatus.CANDIDATE,
    )


@pytest.fixture
def approved_version(claim_id: uuid.UUID, lineage_id: uuid.UUID) -> ClaimVersion:
    return ClaimVersion(
        id=uuid.uuid4(),
        claim_id=claim_id,
        lineage_id=lineage_id,
        version_number=1,
        is_latest_version=True,
        is_current_approved_version=True,
        assertion_snapshot="Master bronze casting requires traditional bee wax.",
    )


@pytest.fixture
def evidence_anchor(claim_id: uuid.UUID) -> ClaimEvidenceAnchor:
    return ClaimEvidenceAnchor(
        claim_id=claim_id,
        master_media_id=uuid.uuid4(),
        media_segment_id=uuid.uuid4(),
        confidence_score=0.95,
    )


@pytest.fixture
def active_consent(artisan_id: uuid.UUID, claim_id: uuid.UUID) -> ConsentDeed:
    return ConsentDeed(
        artisan_id=artisan_id,
        claim_id=claim_id,
        access_scope=AccessScope.PUBLIC,
        usage_rights=UsageRights.EDUCATIONAL_NON_COMMERCIAL,
        allows_ai_processing=True,
        allows_evaluation_use=True,
        is_revoked=False,
    )


@pytest.fixture
def mock_embedding_repo(active_model: EmbeddingModel) -> AsyncMock:
    repo = AsyncMock(spec=EmbeddingRepository)
    repo.get_model_by_name = AsyncMock(return_value=active_model)
    repo.get_or_create_model = AsyncMock(return_value=active_model)
    repo.upsert_claim_embedding = AsyncMock(
        return_value=ClaimEmbedding(
            claim_id=uuid.uuid4(),
            model_id=active_model.id,
            dimension=1024,
            embedding=[0.01] * 1024,
        )
    )
    repo.delete_claim_embeddings = AsyncMock(return_value=1)
    repo.delete_artisan_embeddings = AsyncMock(return_value=5)
    return repo


@pytest.fixture
def mock_claim_repo(
    approved_claim: KnowledgeClaim,
    approved_version: ClaimVersion,
) -> AsyncMock:
    repo = AsyncMock(spec=ClaimRepository)
    repo.get_claim = AsyncMock(return_value=approved_claim)
    repo.get_current_approved_version = AsyncMock(return_value=approved_version)
    return repo


@pytest.fixture
def mock_consent_repo(active_consent: ConsentDeed) -> AsyncMock:
    repo = AsyncMock(spec=ConsentRepository)
    repo.list_active_deeds_for_artisan = AsyncMock(return_value=[active_consent])
    repo.list_all_deeds_for_artisan = AsyncMock(return_value=[active_consent])
    repo.list_deeds_for_media = AsyncMock(return_value=[])
    repo.list_deeds_for_claim = AsyncMock(return_value=[])
    return repo


@pytest.fixture
def mock_evidence_repo(evidence_anchor: ClaimEvidenceAnchor) -> AsyncMock:
    repo = AsyncMock(spec=EvidenceRepository)
    repo.list_anchors_for_claim = AsyncMock(return_value=[evidence_anchor])
    return repo


@pytest.fixture
def embedding_provider() -> MockEmbeddingAdapter:
    return MockEmbeddingAdapter(dimension=1024)


@pytest.fixture
def embedding_service(
    mock_embedding_repo: AsyncMock,
    mock_claim_repo: AsyncMock,
    mock_consent_repo: AsyncMock,
    mock_evidence_repo: AsyncMock,
    embedding_provider: MockEmbeddingAdapter,
) -> EmbeddingService:
    return EmbeddingService(
        embedding_repo=mock_embedding_repo,
        claim_repo=mock_claim_repo,
        consent_repo=mock_consent_repo,
        evidence_repo=mock_evidence_repo,
        embedding_provider=embedding_provider,
    )


@pytest.mark.asyncio
async def test_check_eligibility_all_gates_pass(
    embedding_service: EmbeddingService,
    approved_claim: KnowledgeClaim,
) -> None:
    """Verify eligibility passes when all 4 gates are satisfied."""
    eligibility = await embedding_service.check_claim_indexing_eligibility(approved_claim)
    assert eligibility.is_eligible is True
    assert len(eligibility.reasons) == 0


@pytest.mark.asyncio
async def test_check_eligibility_gate_1_fails_candidate(
    embedding_service: EmbeddingService,
    candidate_claim: KnowledgeClaim,
) -> None:
    """Verify Gate 1: Non-ARTISAN_APPROVED claims (e.g. CANDIDATE) fail eligibility."""
    eligibility = await embedding_service.check_claim_indexing_eligibility(candidate_claim)
    assert eligibility.is_eligible is False
    assert any("not ARTISAN_APPROVED" in r for r in eligibility.reasons)


@pytest.mark.asyncio
async def test_check_eligibility_gate_2_fails_missing_version(
    embedding_service: EmbeddingService,
    approved_claim: KnowledgeClaim,
    mock_claim_repo: AsyncMock,
) -> None:
    """Verify Gate 2: Missing or inactive claim approved version fails eligibility."""
    mock_claim_repo.get_current_approved_version.return_value = None
    eligibility = await embedding_service.check_claim_indexing_eligibility(approved_claim)
    assert eligibility.is_eligible is False
    assert any("does not possess an active approved version" in r for r in eligibility.reasons)


@pytest.mark.asyncio
async def test_check_eligibility_gate_3_fails_zero_anchors(
    embedding_service: EmbeddingService,
    approved_claim: KnowledgeClaim,
    mock_evidence_repo: AsyncMock,
) -> None:
    """Verify Gate 3: Claims lacking evidence anchors fail eligibility."""
    mock_evidence_repo.list_anchors_for_claim.return_value = []
    eligibility = await embedding_service.check_claim_indexing_eligibility(approved_claim)
    assert eligibility.is_eligible is False
    assert any("zero evidence anchors" in r for r in eligibility.reasons)


@pytest.mark.asyncio
async def test_check_eligibility_gate_4_fails_consent_revoked(
    embedding_service: EmbeddingService,
    approved_claim: KnowledgeClaim,
    mock_consent_repo: AsyncMock,
) -> None:
    """Verify Gate 4: Revoked or missing artisan consent fails eligibility."""
    mock_consent_repo.list_active_deeds_for_artisan.return_value = []
    mock_consent_repo.list_all_deeds_for_artisan.return_value = []
    eligibility = await embedding_service.check_claim_indexing_eligibility(approved_claim)
    assert eligibility.is_eligible is False
    assert any("allows_ai_processing = True" in r for r in eligibility.reasons)


@pytest.mark.asyncio
async def test_sync_claim_embedding_successful(
    embedding_service: EmbeddingService,
    approved_claim: KnowledgeClaim,
    mock_embedding_repo: AsyncMock,
) -> None:
    """Verify full synchronization flow for eligible claim."""
    result = await embedding_service.sync_claim_embedding(approved_claim.id)
    assert result.status == IndexingStatus.INDEXED
    assert result.claim_id == approved_claim.id
    assert result.dimension == 1024
    mock_embedding_repo.upsert_claim_embedding.assert_awaited_once()


@pytest.mark.asyncio
async def test_sync_ineligible_claim_purges_existing_embedding(
    embedding_service: EmbeddingService,
    candidate_claim: KnowledgeClaim,
    mock_claim_repo: AsyncMock,
    mock_embedding_repo: AsyncMock,
) -> None:
    """Verify that syncing an ineligible claim automatically purges any existing vector."""
    mock_claim_repo.get_claim.return_value = candidate_claim
    result = await embedding_service.sync_claim_embedding(candidate_claim.id)
    assert result.status == IndexingStatus.PURGED
    mock_embedding_repo.delete_claim_embeddings.assert_awaited_once_with(
        candidate_claim.id, mock_embedding_repo.get_model_by_name.return_value.id
    )
    mock_embedding_repo.upsert_claim_embedding.assert_not_awaited()


@pytest.mark.asyncio
async def test_purge_artisan_embeddings_delegates_to_repo(
    embedding_service: EmbeddingService,
    artisan_id: uuid.UUID,
    mock_embedding_repo: AsyncMock,
) -> None:
    """Verify sovereign artisan revocation purges all vectors for that artisan."""
    purged_count = await embedding_service.purge_artisan_embeddings(artisan_id)
    assert purged_count == 5
    mock_embedding_repo.delete_artisan_embeddings.assert_awaited_once_with(artisan_id)


@pytest.mark.asyncio
async def test_sync_fails_when_provider_errors(
    embedding_service: EmbeddingService,
    approved_claim: KnowledgeClaim,
    embedding_provider: MockEmbeddingAdapter,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify provider failures raise EmbeddingProviderError and fail closed."""
    monkeypatch.setattr(
        embedding_provider,
        "embed_texts",
        AsyncMock(side_effect=RuntimeError("Provider connection failure")),
    )
    with pytest.raises(EmbeddingProviderError, match="EmbeddingProvider failed to generate vector"):
        await embedding_service.sync_claim_embedding(approved_claim.id)


@pytest.mark.asyncio
async def test_sync_fails_on_dimension_mismatch(
    embedding_service: EmbeddingService,
    approved_claim: KnowledgeClaim,
    embedding_provider: MockEmbeddingAdapter,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify provider dimension mismatch raises EmbeddingValidationError."""
    monkeypatch.setattr(
        embedding_provider,
        "embed_texts",
        AsyncMock(return_value=[[0.1] * 512]),  # 512 instead of 1024
    )
    with pytest.raises(EmbeddingValidationError, match="Vector dimension mismatch"):
        await embedding_service.sync_claim_embedding(approved_claim.id)


@pytest.mark.asyncio
async def test_check_eligibility_denied_when_media_consent_revoked_even_if_artisan_consent_active(
    embedding_service: EmbeddingService,
    approved_claim: KnowledgeClaim,
    evidence_anchor: ClaimEvidenceAnchor,
    artisan_id: uuid.UUID,
    active_consent: ConsentDeed,
    mock_consent_repo: AsyncMock,
) -> None:
    """Verify that an explicitly revoked media-specific deed cannot be overridden by active artisan consent."""
    revoked_media_deed = ConsentDeed(
        media_asset_id=evidence_anchor.master_media_id,
        artisan_id=artisan_id,
        access_scope=AccessScope.PUBLIC,
        usage_rights=UsageRights.EDUCATIONAL_NON_COMMERCIAL,
        allows_ai_processing=True,
        allows_evaluation_use=True,
        is_revoked=True,
        revoked_at=utc_now(),
    )
    # Artisan consent is active, but media-specific consent is revoked
    mock_consent_repo.list_all_deeds_for_artisan.return_value = [active_consent]
    mock_consent_repo.list_active_deeds_for_artisan.return_value = [active_consent]
    mock_consent_repo.list_deeds_for_media.return_value = [revoked_media_deed]

    eligibility = await embedding_service.check_claim_indexing_eligibility(approved_claim)
    assert eligibility.is_eligible is False
    assert any("consent deed has been revoked" in r for r in eligibility.reasons)


@pytest.mark.asyncio
async def test_check_eligibility_permitted_with_valid_media_specific_consent(
    embedding_service: EmbeddingService,
    approved_claim: KnowledgeClaim,
    evidence_anchor: ClaimEvidenceAnchor,
    artisan_id: uuid.UUID,
    mock_consent_repo: AsyncMock,
    mock_embedding_repo: AsyncMock,
) -> None:
    """Verify that valid media-specific consent allows indexing under canonical rules."""
    valid_media_deed = ConsentDeed(
        media_asset_id=evidence_anchor.master_media_id,
        artisan_id=artisan_id,
        access_scope=AccessScope.PUBLIC,
        usage_rights=UsageRights.EDUCATIONAL_NON_COMMERCIAL,
        allows_ai_processing=True,
        allows_evaluation_use=True,
        is_revoked=False,
    )
    # Artisan has no profile deed, but media asset has an explicit active deed
    mock_consent_repo.list_all_deeds_for_artisan.return_value = []
    mock_consent_repo.list_active_deeds_for_artisan.return_value = []
    mock_consent_repo.list_deeds_for_media.return_value = [valid_media_deed]

    eligibility = await embedding_service.check_claim_indexing_eligibility(approved_claim)
    assert eligibility.is_eligible is True
    assert len(eligibility.reasons) == 0

    sync_result = await embedding_service.sync_claim_embedding(approved_claim.id)
    assert sync_result.status == IndexingStatus.INDEXED
    mock_embedding_repo.upsert_claim_embedding.assert_awaited_once()


@pytest.mark.asyncio
async def test_check_eligibility_fails_closed_on_missing_and_revoked_general_consent(
    embedding_service: EmbeddingService,
    approved_claim: KnowledgeClaim,
    artisan_id: uuid.UUID,
    mock_consent_repo: AsyncMock,
) -> None:
    """Verify that both missing consent and revoked general consent fail closed."""
    # 1. Missing consent entirely
    mock_consent_repo.list_deeds_for_media.return_value = []
    mock_consent_repo.list_all_deeds_for_artisan.return_value = []
    mock_consent_repo.list_active_deeds_for_artisan.return_value = []

    elig_missing = await embedding_service.check_claim_indexing_eligibility(approved_claim)
    assert elig_missing.is_eligible is False
    assert any("lacks an active, unrevoked ConsentDeed" in r for r in elig_missing.reasons)

    # 2. Revoked general consent
    revoked_general = ConsentDeed(
        artisan_id=artisan_id,
        access_scope=AccessScope.PUBLIC,
        usage_rights=UsageRights.EDUCATIONAL_NON_COMMERCIAL,
        allows_ai_processing=True,
        allows_evaluation_use=True,
        is_revoked=True,
        revoked_at=utc_now(),
    )
    mock_consent_repo.list_all_deeds_for_artisan.return_value = [revoked_general]
    mock_consent_repo.list_active_deeds_for_artisan.return_value = []

    elig_revoked = await embedding_service.check_claim_indexing_eligibility(approved_claim)
    assert elig_revoked.is_eligible is False
    assert any("consent deed has been revoked" in r for r in elig_revoked.reasons)


@pytest.mark.asyncio
async def test_check_eligibility_multiple_evidence_anchors_one_revoked_fails_closed(
    embedding_service: EmbeddingService,
    approved_claim: KnowledgeClaim,
    artisan_id: uuid.UUID,
    mock_evidence_repo: AsyncMock,
    mock_consent_repo: AsyncMock,
) -> None:
    """Verify that when multiple evidence anchors support a claim and one is revoked, indexing is denied."""
    media_id_1 = uuid.uuid4()
    media_id_2 = uuid.uuid4()
    anchor_1 = ClaimEvidenceAnchor(
        claim_id=approved_claim.id,
        master_media_id=media_id_1,
        media_segment_id=uuid.uuid4(),
        confidence_score=0.9,
    )
    anchor_2 = ClaimEvidenceAnchor(
        claim_id=approved_claim.id,
        master_media_id=media_id_2,
        media_segment_id=uuid.uuid4(),
        confidence_score=0.85,
    )
    mock_evidence_repo.list_anchors_for_claim.return_value = [anchor_1, anchor_2]

    deed_1 = ConsentDeed(
        media_asset_id=media_id_1,
        artisan_id=artisan_id,
        allows_ai_processing=True,
        is_revoked=False,
    )
    deed_2_revoked = ConsentDeed(
        media_asset_id=media_id_2,
        artisan_id=artisan_id,
        allows_ai_processing=True,
        is_revoked=True,
        revoked_at=utc_now(),
    )

    async def _mock_list_deeds_for_media(mid: uuid.UUID) -> list[ConsentDeed]:
        if mid == media_id_1:
            return [deed_1]
        elif mid == media_id_2:
            return [deed_2_revoked]
        return []

    mock_consent_repo.list_deeds_for_media = AsyncMock(side_effect=_mock_list_deeds_for_media)

    eligibility = await embedding_service.check_claim_indexing_eligibility(approved_claim)
    assert eligibility.is_eligible is False
    assert any(
        f"Supporting media asset '{media_id_2}' consent deed has been revoked" in r
        for r in eligibility.reasons
    )
