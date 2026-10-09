"""API contract tests for /v1/review/* endpoints (Stage 17).

Fulfills Phase 10 API Contracts Section 14 and Phase 12 Security:
- Verifies POST /v1/review/claims/{claim_id} review submission contracts.
- Verifies GET /v1/review/candidates candidate listing contracts.
- Verifies GET /v1/review/claims/{claim_id} claim detail contracts.
- Verifies GET /v1/review/claims/{claim_id}/history review audit history contracts.
- Verifies Idempotency-Key header caching in Redis (X-Cache-Lookup: HIT / MISS).
- Verifies Idempotency payload mismatch detection (409 Conflict).
- Verifies Cultural Epistemic Sovereignty: Curators cannot approve canonical claims (403 Forbidden).
- Verifies Authentication enforcement (401 without bearer token).
"""

import uuid
from collections.abc import Generator
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import status
from fastapi.testclient import TestClient

from app.api.deps import (
    get_current_user,
    get_redis,
    get_review_service,
    get_security_context,
)
from app.core.errors import AuthorizationError, NotFoundError
from app.domain.claims import ClaimStatus, ClaimType, KnowledgeClaim
from app.domain.identity import SecurityContext, User, UserRole
from app.main import app
from app.services.review_service import (
    ClaimDetailResult,
    ClaimReviewResult,
    ClaimVersionDetail,
    EvidenceAnchorDetail,
    ReviewEventDetail,
    ReviewService,
)


@pytest.fixture
def mock_review_service() -> MagicMock:
    service = MagicMock(spec=ReviewService)
    service.submit_claim_review = AsyncMock()
    service.get_claim_detail = AsyncMock()
    service.list_candidates = AsyncMock()
    service.get_claim_history = AsyncMock()
    return service


@pytest.fixture
def mock_redis_cache() -> MagicMock:
    store: dict[str, str] = {}
    redis = MagicMock()

    async def _get(key: str) -> str | None:
        return store.get(key)

    async def _setex(key: str, ttl: int, value: str) -> bool:
        store[key] = value
        return True

    redis.get = AsyncMock(side_effect=_get)
    redis.setex = AsyncMock(side_effect=_setex)
    return redis


@pytest.fixture
def artisan_user() -> User:
    return User(
        id=uuid.uuid4(),
        email="artisan@thanjavur.in",
        username="artisan_user",
        role=UserRole.ARTISAN,
    )


@pytest.fixture
def artisan_context(artisan_user: User) -> SecurityContext:
    return SecurityContext(
        user_id=artisan_user.id,
        email=artisan_user.email,
        username=artisan_user.username,
        role=UserRole.ARTISAN,
        scopes=["PUBLIC"],
    )


@pytest.fixture
def test_client(
    artisan_user: User,
    artisan_context: SecurityContext,
    mock_review_service: MagicMock,
    mock_redis_cache: MagicMock,
) -> Generator[TestClient, None, None]:
    app.dependency_overrides[get_current_user] = lambda: artisan_user
    app.dependency_overrides[get_security_context] = lambda: artisan_context
    app.dependency_overrides[get_review_service] = lambda: mock_review_service
    app.dependency_overrides[get_redis] = lambda: mock_redis_cache

    client = TestClient(app)
    yield client
    app.dependency_overrides.clear()


def test_artisan_approve_claim_contract(
    test_client: TestClient,
    mock_review_service: MagicMock,
    artisan_user: User,
) -> None:
    """Verify POST /v1/review/claims/{id} wire contract for artisan approval."""
    claim_id = uuid.uuid4()
    review_event_id = uuid.uuid4()

    mock_review_service.submit_claim_review.return_value = ClaimReviewResult(
        claim_id=claim_id,
        status=ClaimStatus.ARTISAN_APPROVED,
        action="APPROVE",
        reviewer_id=artisan_user.id,
        reviewer_role="ARTISAN",
        version_number=1,
        is_canonical=True,
        commentary="Approved technique",
        review_event_id=review_event_id,
    )

    response = test_client.post(
        f"/v1/review/claims/{claim_id}",
        json={
            "action": "APPROVE",
            "commentary": "Approved technique",
        },
    )

    assert response.status_code == status.HTTP_200_OK
    body = response.json()
    assert body["claim_id"] == str(claim_id)
    assert body["status"] == "ARTISAN_APPROVED"
    assert body["action"] == "APPROVE"
    assert body["is_canonical"] is True
    assert body["version_number"] == 1
    assert body["review_event_id"] == str(review_event_id)


def test_review_idempotency_caching(
    test_client: TestClient,
    mock_review_service: MagicMock,
    artisan_user: User,
) -> None:
    """Verify Idempotency-Key caching returns cached response on second call."""
    claim_id = uuid.uuid4()
    review_event_id = uuid.uuid4()

    mock_review_service.submit_claim_review.return_value = ClaimReviewResult(
        claim_id=claim_id,
        status=ClaimStatus.ARTISAN_APPROVED,
        action="APPROVE",
        reviewer_id=artisan_user.id,
        reviewer_role="ARTISAN",
        version_number=1,
        is_canonical=True,
        commentary="Approved once",
        review_event_id=review_event_id,
    )

    idempotency_key = "idemp_review_001"
    payload = {"action": "APPROVE", "commentary": "Approved once"}

    # First request
    resp1 = test_client.post(
        f"/v1/review/claims/{claim_id}",
        json=payload,
        headers={"Idempotency-Key": idempotency_key},
    )
    assert resp1.status_code == status.HTTP_200_OK

    # Second request with identical payload
    resp2 = test_client.post(
        f"/v1/review/claims/{claim_id}",
        json=payload,
        headers={"Idempotency-Key": idempotency_key},
    )
    assert resp2.status_code == status.HTTP_200_OK
    assert resp2.headers.get("X-Cache-Lookup") == "HIT"
    assert resp2.json()["claim_id"] == str(claim_id)
    # Service called only once
    assert mock_review_service.submit_claim_review.await_count == 1


def test_review_idempotency_payload_mismatch_conflict(
    test_client: TestClient,
    mock_review_service: MagicMock,
    artisan_user: User,
) -> None:
    """Verify Idempotency-Key reuse with different payload returns 409 Conflict."""
    claim_id = uuid.uuid4()
    mock_review_service.submit_claim_review.return_value = ClaimReviewResult(
        claim_id=claim_id,
        status=ClaimStatus.ARTISAN_APPROVED,
        action="APPROVE",
        reviewer_id=artisan_user.id,
        reviewer_role="ARTISAN",
        version_number=1,
        is_canonical=True,
        commentary="Original",
        review_event_id=uuid.uuid4(),
    )

    idempotency_key = "idemp_conflict_key"

    # First request
    resp1 = test_client.post(
        f"/v1/review/claims/{claim_id}",
        json={"action": "APPROVE", "commentary": "Original"},
        headers={"Idempotency-Key": idempotency_key},
    )
    assert resp1.status_code == status.HTTP_200_OK

    # Second request with different action/commentary
    resp2 = test_client.post(
        f"/v1/review/claims/{claim_id}",
        json={"action": "REJECT", "commentary": "Different"},
        headers={"Idempotency-Key": idempotency_key},
    )
    assert resp2.status_code == status.HTTP_409_CONFLICT
    assert resp2.json()["error"]["code"] == "IDEMPOTENCY_CONFLICT"


def test_curator_cannot_approve_canonical_claim_contract(
    mock_review_service: MagicMock,
    mock_redis_cache: MagicMock,
) -> None:
    """Verify curator calling APPROVE returns 403 Forbidden (CURATOR_CANNOT_APPROVE_CLAIM)."""
    curator_user = User(
        id=uuid.uuid4(),
        email="curator@thanjavur.in",
        username="curator_user",
        role=UserRole.CURATOR,
    )
    curator_context = SecurityContext(
        user_id=curator_user.id,
        email=curator_user.email,
        username=curator_user.username,
        role=UserRole.CURATOR,
        scopes=["PUBLIC"],
    )

    app.dependency_overrides[get_current_user] = lambda: curator_user
    app.dependency_overrides[get_security_context] = lambda: curator_context
    app.dependency_overrides[get_review_service] = lambda: mock_review_service
    app.dependency_overrides[get_redis] = lambda: mock_redis_cache

    mock_review_service.submit_claim_review.side_effect = AuthorizationError(
        message="Cultural curators possess zero authority to approve canonical claims (SoD invariant)",
        code="CURATOR_CANNOT_APPROVE_CLAIM",
    )

    client = TestClient(app)
    try:
        claim_id = uuid.uuid4()
        response = client.post(
            f"/v1/review/claims/{claim_id}",
            json={"action": "APPROVE", "commentary": "Curator attempting approval"},
        )
        assert response.status_code == status.HTTP_403_FORBIDDEN
        assert response.json()["error"]["code"] == "CURATOR_CANNOT_APPROVE_CLAIM"
    finally:
        app.dependency_overrides.clear()


def test_curator_verify_claim_contract(
    mock_review_service: MagicMock,
    mock_redis_cache: MagicMock,
) -> None:
    """Verify curator calling VERIFY succeeds with CURATOR_VERIFIED and is_canonical=False."""
    curator_user = User(
        id=uuid.uuid4(),
        email="curator@thanjavur.in",
        username="curator_user",
        role=UserRole.CURATOR,
    )
    curator_context = SecurityContext(
        user_id=curator_user.id,
        email=curator_user.email,
        username=curator_user.username,
        role=UserRole.CURATOR,
        scopes=["PUBLIC"],
    )

    claim_id = uuid.uuid4()
    mock_review_service.submit_claim_review.return_value = ClaimReviewResult(
        claim_id=claim_id,
        status=ClaimStatus.CURATOR_VERIFIED,
        action="VERIFY",
        reviewer_id=curator_user.id,
        reviewer_role="CURATOR",
        version_number=1,
        is_canonical=False,
        commentary="Curator verified technique",
        review_event_id=uuid.uuid4(),
    )

    app.dependency_overrides[get_current_user] = lambda: curator_user
    app.dependency_overrides[get_security_context] = lambda: curator_context
    app.dependency_overrides[get_review_service] = lambda: mock_review_service
    app.dependency_overrides[get_redis] = lambda: mock_redis_cache

    client = TestClient(app)
    try:
        response = client.post(
            f"/v1/review/claims/{claim_id}",
            json={"action": "VERIFY", "commentary": "Curator verified technique"},
        )
        assert response.status_code == status.HTTP_200_OK
        body = response.json()
        assert body["status"] == "CURATOR_VERIFIED"
        assert body["is_canonical"] is False
    finally:
        app.dependency_overrides.clear()


def test_get_candidates_contract(
    test_client: TestClient,
    mock_review_service: MagicMock,
) -> None:
    """Verify GET /v1/review/candidates wire contract."""
    c1 = KnowledgeClaim(
        id=uuid.uuid4(),
        lineage_id=uuid.uuid4(),
        artisan_id=uuid.uuid4(),
        tradition_id=uuid.uuid4(),
        claim_type=ClaimType.TECHNIQUE,
        assertion_original="Technique 1",
        status=ClaimStatus.CANDIDATE,
    )
    mock_review_service.list_candidates.return_value = [c1]

    response = test_client.get("/v1/review/candidates?limit=10&offset=0")
    assert response.status_code == status.HTTP_200_OK
    body = response.json()
    assert body["total"] == 1
    assert len(body["items"]) == 1
    assert body["items"][0]["id"] == str(c1.id)
    assert body["items"][0]["status"] == "CANDIDATE"


def test_get_claim_detail_contract(
    test_client: TestClient,
    mock_review_service: MagicMock,
) -> None:
    """Verify GET /v1/review/claims/{id} wire contract."""
    claim_id = uuid.uuid4()
    claim = KnowledgeClaim(
        id=claim_id,
        lineage_id=uuid.uuid4(),
        artisan_id=uuid.uuid4(),
        tradition_id=uuid.uuid4(),
        claim_type=ClaimType.MATERIAL_PREP,
        assertion_original="Clay wax blend",
        status=ClaimStatus.ARTISAN_APPROVED,
    )
    version = ClaimVersionDetail(
        id=uuid.uuid4(),
        version_number=1,
        is_latest_version=True,
        is_current_approved_version=True,
        assertion_snapshot="Clay wax blend",
        change_summary=None,
        created_at=datetime.now(UTC),
    )
    anchor = EvidenceAnchorDetail(
        id=uuid.uuid4(),
        master_media_id=uuid.uuid4(),
        confidence_score=0.98,
        created_at=datetime.now(UTC),
    )
    event = ReviewEventDetail(
        id=uuid.uuid4(),
        reviewer_id=uuid.uuid4(),
        reviewer_role="ARTISAN",
        action="APPROVE",
        previous_status="CANDIDATE",
        new_status="ARTISAN_APPROVED",
        commentary="Approved",
        created_at=datetime.now(UTC),
    )

    mock_review_service.get_claim_detail.return_value = ClaimDetailResult(
        claim=claim,
        versions=[version],
        evidence_anchors=[anchor],
        review_events=[event],
    )

    response = test_client.get(f"/v1/review/claims/{claim_id}")
    assert response.status_code == status.HTTP_200_OK
    body = response.json()
    assert body["claim"]["id"] == str(claim_id)
    assert len(body["versions"]) == 1
    assert len(body["evidence_anchors"]) == 1
    assert len(body["review_events"]) == 1


def test_get_claim_history_contract(
    test_client: TestClient,
    mock_review_service: MagicMock,
) -> None:
    """Verify GET /v1/review/claims/{id}/history wire contract."""
    claim_id = uuid.uuid4()
    event = ReviewEventDetail(
        id=uuid.uuid4(),
        reviewer_id=uuid.uuid4(),
        reviewer_role="ARTISAN",
        action="APPROVE",
        previous_status="CANDIDATE",
        new_status="ARTISAN_APPROVED",
        commentary="Approved by artisan",
        created_at=datetime.now(UTC),
    )
    mock_review_service.get_claim_history.return_value = [event]

    response = test_client.get(f"/v1/review/claims/{claim_id}/history")
    assert response.status_code == status.HTTP_200_OK
    body = response.json()
    assert len(body) == 1
    assert body[0]["id"] == str(event.id)
    assert body[0]["action"] == "APPROVE"


def test_nonexistent_claim_returns_404(
    test_client: TestClient,
    mock_review_service: MagicMock,
) -> None:
    """Reviewing or fetching non-existent claim returns 404 Not Found."""
    claim_id = uuid.uuid4()
    mock_review_service.get_claim_detail.side_effect = NotFoundError(
        message=f"Knowledge claim '{claim_id}' not found",
        code="CLAIM_NOT_FOUND",
    )

    response = test_client.get(f"/v1/review/claims/{claim_id}")
    assert response.status_code == status.HTTP_404_NOT_FOUND
    assert response.json()["error"]["code"] == "CLAIM_NOT_FOUND"


def test_unauthenticated_request_rejected() -> None:
    """Requests without authentication token return 401 Unauthorized."""
    client = TestClient(app)
    response = client.post(
        f"/v1/review/claims/{uuid.uuid4()}",
        json={"action": "APPROVE"},
    )
    assert response.status_code == status.HTTP_401_UNAUTHORIZED
