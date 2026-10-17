"""API contract tests for /v1/claims/* endpoints (Stage 25).

Fulfills Phase 10 API Contracts Section 6 & 10:
- GET /v1/claims: Approved canonical claims listing with pagination and filters.
- GET /v1/claims/{claim_id}: Approved claim detail with bound opaque evidence anchors.
- GET /v1/claims/{claim_id}/history: Immutable claim version audit history.
- GET /v1/claims/{claim_id}/relationships: Multi-artisan relational graph edges.
- POST /v1/claims/search: Hybrid retrieval candidate ranking.
- Invariants:
  1. Unapproved candidates are NEVER exposed across learner claims endpoints.
  2. Evidence references are exclusively opaque HMAC-bound tokens (zero S3 keys).
  3. Authentication and contextual authorization strictly enforced.
"""

import uuid
from collections.abc import Generator
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import status
from fastapi.testclient import TestClient

from app.api.deps import (
    get_claim_repository,
    get_current_user,
    get_evidence_repository,
    get_retrieval_service,
    get_security_context,
)
from app.domain.claims import (
    ClaimStatus,
    ClaimType,
    KnowledgeClaim,
)
from app.domain.evidence import ClaimEvidenceAnchor, MasterMediaAsset, MediaType
from app.domain.identity import SecurityContext, User, UserRole
from app.domain.relationships import ClaimRelationship, RelationshipType
from app.domain.retrieval import FusionStrategy, RetrievalResult, ScoredClaimCandidate
from app.main import app
from app.repositories.claim_repo import ClaimRepository
from app.repositories.evidence_repo import EvidenceRepository
from app.services.retrieval_service import RetrievalService
from app.services.review_service import ClaimVersionDetail


@pytest.fixture
def mock_claim_repo() -> MagicMock:
    repo = MagicMock(spec=ClaimRepository)
    repo.list_approved_claims = AsyncMock()
    repo.get_claim = AsyncMock()
    repo.get_current_approved_version = AsyncMock(return_value=None)
    repo.list_versions_for_claim = AsyncMock()
    repo.list_relationships_for_claim = AsyncMock()
    return repo


@pytest.fixture
def mock_evidence_repo() -> MagicMock:
    repo = MagicMock(spec=EvidenceRepository)
    repo.list_anchors_for_claim = AsyncMock()
    repo.get_master_media = AsyncMock()
    repo.get_segment = AsyncMock()
    repo.get_keyframe = AsyncMock()
    repo.get_transcript = AsyncMock()
    return repo


@pytest.fixture
def mock_retrieval_service() -> MagicMock:
    service = MagicMock(spec=RetrievalService)
    service.retrieve_candidates = AsyncMock()
    return service


@pytest.fixture
def sample_user() -> User:
    return User(
        id=uuid.uuid4(),
        email="learner@kaivinai.org",
        username="learner_user",
        role=UserRole.LEARNER,
        is_active=True,
    )


@pytest.fixture
def sample_security_context(sample_user: User) -> SecurityContext:
    return SecurityContext(
        user_id=sample_user.id,
        email=sample_user.email,
        username=sample_user.username,
        role=sample_user.role,
        is_active=True,
    )


@pytest.fixture
def client(
    mock_claim_repo: MagicMock,
    mock_evidence_repo: MagicMock,
    mock_retrieval_service: MagicMock,
    sample_user: User,
    sample_security_context: SecurityContext,
) -> Generator[TestClient, None, None]:
    app.dependency_overrides[get_claim_repository] = lambda: mock_claim_repo
    app.dependency_overrides[get_evidence_repository] = lambda: mock_evidence_repo
    app.dependency_overrides[get_retrieval_service] = lambda: mock_retrieval_service
    app.dependency_overrides[get_current_user] = lambda: sample_user
    app.dependency_overrides[get_security_context] = lambda: sample_security_context

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()


def _make_sample_claim(
    claim_id: uuid.UUID | None = None,
    artisan_id: uuid.UUID | None = None,
    tradition_id: uuid.UUID | None = None,
    is_approved: bool = True,
) -> KnowledgeClaim:
    return KnowledgeClaim(
        id=claim_id or uuid.uuid4(),
        lineage_id=uuid.uuid4(),
        artisan_id=artisan_id or uuid.uuid4(),
        tradition_id=tradition_id or uuid.uuid4(),
        claim_type=ClaimType.TECHNIQUE,
        assertion_original="Fermented iron bath requires exactly 21 days for full oxidization.",
        assertion_normalized_en="Fermented iron bath requires exactly 21 days for full oxidization.",
        status=ClaimStatus.ARTISAN_APPROVED if is_approved else ClaimStatus.CANDIDATE,
    )


class TestClaimsAPIContracts:
    """Validate HTTP wire behavior for /v1/claims/* endpoints."""

    def test_list_claims_success(
        self,
        client: TestClient,
        mock_claim_repo: MagicMock,
    ) -> None:
        """GET /v1/claims returns 200 with approved claims and pagination."""
        claim1 = _make_sample_claim()
        claim2 = _make_sample_claim()
        mock_claim_repo.list_approved_claims.return_value = ([claim1, claim2], 2)

        resp = client.get("/v1/claims?limit=10&offset=0")
        assert resp.status_code == status.HTTP_200_OK

        data = resp.json()
        assert "claims" in data
        assert data["total"] == 2
        assert data["limit"] == 10
        assert data["offset"] == 0
        assert len(data["claims"]) == 2
        assert data["claims"][0]["claim_id"] == str(claim1.id)
        assert data["claims"][0]["lifecycle_status"] == "ARTISAN_APPROVED"

    def test_get_claim_detail_with_anchors(
        self,
        client: TestClient,
        mock_claim_repo: MagicMock,
        mock_evidence_repo: MagicMock,
    ) -> None:
        """GET /v1/claims/{id} returns 200 with bound opaque evidence anchors."""
        claim = _make_sample_claim()
        mock_claim_repo.get_claim.return_value = claim

        media_id = uuid.uuid4()
        anchor = ClaimEvidenceAnchor(
            id=uuid.uuid4(),
            claim_id=claim.id,
            master_media_id=media_id,
            media_segment_id=uuid.uuid4(),
        )
        mock_evidence_repo.list_anchors_for_claim.return_value = [anchor]
        mock_evidence_repo.get_master_media.return_value = MasterMediaAsset(
            id=media_id,
            artisan_id=claim.artisan_id,
            tradition_id=claim.tradition_id,
            sha256_checksum="e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
            s3_key="vault/artisan/video.mp4",
            media_type=MediaType.VIDEO,
        )

        resp = client.get(f"/v1/claims/{claim.id}")
        assert resp.status_code == status.HTTP_200_OK

        data = resp.json()
        assert data["claim_id"] == str(claim.id)
        assert data["assertion_native"] == claim.assertion_original
        assert len(data["evidence_anchors"]) == 1
        # Invariant: evidence_ref must be opaque and start with 'ev_'
        assert data["evidence_anchors"][0]["evidence_ref"].startswith("ev_")
        assert "s3://" not in str(data)

    def test_get_claim_not_found(
        self,
        client: TestClient,
        mock_claim_repo: MagicMock,
    ) -> None:
        """GET /v1/claims/{id} returns 404 if claim does not exist."""
        mock_claim_repo.get_claim.return_value = None

        resp = client.get(f"/v1/claims/{uuid.uuid4()}")
        assert resp.status_code == status.HTTP_404_NOT_FOUND
        assert resp.json()["error"]["code"] == "CLAIM_NOT_FOUND"

    def test_get_unapproved_claim_returns_404_to_learner(
        self,
        client: TestClient,
        mock_claim_repo: MagicMock,
    ) -> None:
        """GET /v1/claims/{id} returns 404 for unapproved candidate claims (non-disclosure)."""
        unapproved_claim = _make_sample_claim(is_approved=False)
        mock_claim_repo.get_claim.return_value = unapproved_claim

        resp = client.get(f"/v1/claims/{unapproved_claim.id}")
        assert resp.status_code == status.HTTP_404_NOT_FOUND

    def test_get_claim_history(
        self,
        client: TestClient,
        mock_claim_repo: MagicMock,
    ) -> None:
        """GET /v1/claims/{id}/history returns 200 with chronological version records."""
        claim_id = uuid.uuid4()
        claim = _make_sample_claim(claim_id=claim_id)
        mock_claim_repo.get_claim.return_value = claim
        history_entry = ClaimVersionDetail(
            id=uuid.uuid4(),
            version_number=1,
            is_latest_version=True,
            is_current_approved_version=True,
            assertion_snapshot="Initial approved formulation",
            change_summary="Master artisan validated",
            created_at=datetime.now(UTC),
        )
        mock_claim_repo.list_versions_for_claim.return_value = [history_entry]

        resp = client.get(f"/v1/claims/{claim_id}/history")
        assert resp.status_code == status.HTTP_200_OK

        data = resp.json()
        assert len(data) == 1
        assert data[0]["version_number"] == 1
        assert data[0]["change_summary"] == "Master artisan validated"

    def test_get_claim_relationships(
        self,
        client: TestClient,
        mock_claim_repo: MagicMock,
    ) -> None:
        """GET /v1/claims/{id}/relationships returns directed graph edges."""
        claim_id = uuid.uuid4()
        claim = _make_sample_claim(claim_id=claim_id)
        mock_claim_repo.get_claim.return_value = claim
        target_id = uuid.uuid4()
        rel = ClaimRelationship(
            id=uuid.uuid4(),
            source_claim_id=claim_id,
            target_claim_id=target_id,
            relationship_type=RelationshipType.VARIES_FROM,
            description="Complementary step in cloth mordanting",
        )
        mock_claim_repo.list_relationships_for_claim.return_value = [rel]

        resp = client.get(f"/v1/claims/{claim_id}/relationships")
        assert resp.status_code == status.HTTP_200_OK

        data = resp.json()
        assert len(data["relationships"]) == 1
        assert data["relationships"][0]["target_claim_id"] == str(target_id)
        assert data["relationships"][0]["relationship_type"] == "VARIES_FROM"

    def test_search_claims_retrieval(
        self,
        client: TestClient,
        mock_retrieval_service: MagicMock,
        mock_claim_repo: MagicMock,
        mock_evidence_repo: MagicMock,
    ) -> None:
        """POST /v1/claims/search returns 200 with hybrid retrieval results."""
        claim = _make_sample_claim()
        candidate = ScoredClaimCandidate(
            claim_id=claim.id,
            lineage_id=claim.lineage_id,
            artisan_id=claim.artisan_id,
            tradition_id=claim.tradition_id,
            assertion_original=claim.assertion_original,
            assertion_normalized_en=claim.assertion_normalized_en,
            language_code="tam",
            fused_score=0.90,
            final_rank=1,
        )
        retrieval_res = RetrievalResult(
            query_text="iron mordant fermentation",
            candidates=[candidate],
            total_candidates=1,
            fusion_strategy=FusionStrategy.RRF,
            trace_id="ret_trace_12345",
        )
        mock_retrieval_service.retrieve_candidates.return_value = retrieval_res
        mock_claim_repo.get_claim.return_value = claim
        mock_evidence_repo.list_anchors_for_claim.return_value = []

        payload = {
            "query_text": "iron mordant fermentation",
            "query_language": "eng",
            "max_candidates": 5,
        }
        resp = client.post("/v1/claims/search", json=payload)
        assert resp.status_code == status.HTTP_200_OK

        data = resp.json()
        assert data["retrieval_trace_id"] == "ret_trace_12345"
        assert data["candidate_count"] == 1
        assert len(data["claims"]) == 1
        assert data["claims"][0]["claim_id"] == str(claim.id)

    def test_search_claims_validation_error(
        self,
        client: TestClient,
    ) -> None:
        """POST /v1/claims/search returns 422 on empty query."""
        resp = client.post("/v1/claims/search", json={"query_text": ""})
        assert resp.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY
        assert resp.json()["error"]["category"] == "VALIDATION_ERROR"

    def test_search_claims_unauthenticated_public_success(
        self,
        client: TestClient,
        mock_retrieval_service: MagicMock,
        mock_claim_repo: MagicMock,
        mock_evidence_repo: MagicMock,
        sample_security_context: SecurityContext,
    ) -> None:
        """POST /v1/claims/search succeeds without auth credentials for public visitors."""
        app.dependency_overrides.pop(get_security_context, None)
        try:
            claim = _make_sample_claim()
            candidate = ScoredClaimCandidate(
                claim_id=claim.id,
                lineage_id=claim.lineage_id,
                artisan_id=claim.artisan_id,
                tradition_id=claim.tradition_id,
                assertion_original=claim.assertion_original,
                assertion_normalized_en=claim.assertion_normalized_en,
                language_code="tam",
                fused_score=0.90,
                final_rank=1,
            )
            mock_retrieval_service.retrieve_candidates.return_value = RetrievalResult(
                query_text="natural dyes",
                candidates=[candidate],
                total_candidates=1,
                fusion_strategy=FusionStrategy.RRF,
                trace_id="unauth_trace_123",
            )
            mock_claim_repo.get_claim.return_value = claim
            mock_evidence_repo.list_anchors_for_claim.return_value = []

            resp = client.post("/v1/claims/search", json={"query_text": "natural dyes"})
            assert resp.status_code == status.HTTP_200_OK
            assert resp.json()["retrieval_trace_id"] == "unauth_trace_123"
        finally:
            app.dependency_overrides[get_security_context] = lambda: sample_security_context

    def test_get_claim_history_unauthenticated_fails_closed(
        self,
        client: TestClient,
        sample_security_context: SecurityContext,
    ) -> None:
        """GET /v1/claims/{id}/history requires authentication and fails closed with 401."""
        app.dependency_overrides.pop(get_security_context, None)
        try:
            resp = client.get(f"/v1/claims/{uuid.uuid4()}/history")
            assert resp.status_code == status.HTTP_401_UNAUTHORIZED
            assert resp.json()["error"]["code"] == "AUTHENTICATION_REQUIRED"
        finally:
            app.dependency_overrides[get_security_context] = lambda: sample_security_context
