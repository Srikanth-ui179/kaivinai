"""API contract tests for /v1/terms/* endpoints (Stage 25).

Fulfills Phase 7 Section 13, Phase 10 Section 15, and Phase 12 Security:
- GET /v1/terms: List registered vernacular terms with filters.
- GET /v1/terms/{term_id}: Fetch term details with fail-closed cultural restriction enforcement.
- POST /v1/terms: Register or suggest craft terms (machine suggestion quarantine).
- PUT /v1/terms/{term_id}: Optimistic concurrency control (OCC) conflict detection (409 Conflict).
- POST /v1/terms/validate: Cross-lingual proposition fidelity evaluation.
- POST /v1/terms/tanglish: Tanglish and code-mixed query analysis.
"""

import uuid
from collections.abc import Generator
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import status
from fastapi.testclient import TestClient

from app.api.deps import (
    get_current_user,
    get_multilingual_service,
    get_security_context,
    get_vernacular_glossary_store,
)
from app.domain.identity import SecurityContext, User, UserRole
from app.domain.multilingual import (
    PropositionFidelityReport,
    TermApprovalAuthority,
    TermCategory,
    TermConcurrencyError,
    TermCulturalRestrictionError,
    TermStatus,
    TranslationFidelityStatus,
    VernacularTerm,
)
from app.main import app
from app.services.terms_service import (
    MultilingualService,
    VernacularGlossaryPrimaryStore,
)


@pytest.fixture
def mock_glossary_store() -> MagicMock:
    store = MagicMock(spec=VernacularGlossaryPrimaryStore)
    store.list_terms = AsyncMock()
    store.get_term = AsyncMock()
    store.create_term = AsyncMock()
    store.update_term = AsyncMock()
    return store


@pytest.fixture
def mock_multilingual_service() -> MagicMock:
    service = MagicMock(spec=MultilingualService)
    service.validate_proposition_fidelity = MagicMock()
    service.process_tanglish_query = AsyncMock()
    return service


@pytest.fixture
def artisan_user() -> User:
    return User(
        id=uuid.uuid4(),
        email="artisan@kaivinai.org",
        username="artisan_user",
        role=UserRole.ARTISAN,
        is_active=True,
    )


@pytest.fixture
def artisan_context(artisan_user: User) -> SecurityContext:
    return SecurityContext(
        user_id=artisan_user.id,
        email=artisan_user.email,
        username=artisan_user.username,
        role=artisan_user.role,
        is_active=True,
    )


@pytest.fixture
def client(
    mock_glossary_store: MagicMock,
    mock_multilingual_service: MagicMock,
    artisan_user: User,
    artisan_context: SecurityContext,
) -> Generator[TestClient, None, None]:
    app.dependency_overrides[get_vernacular_glossary_store] = lambda: mock_glossary_store
    app.dependency_overrides[get_multilingual_service] = lambda: mock_multilingual_service
    app.dependency_overrides[get_current_user] = lambda: artisan_user
    app.dependency_overrides[get_security_context] = lambda: artisan_context

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()


def _make_sample_term(
    term_id: uuid.UUID | None = None,
    term_original: str = "கலம்",
    category: TermCategory = TermCategory.TOOL,
    status_val: TermStatus = TermStatus.APPROVED,
    version: int = 1,
    cultural_restrictions: list[str] | None = None,
) -> VernacularTerm:
    return VernacularTerm(
        id=term_id or uuid.uuid4(),
        term_original=term_original,
        language_code="tam",
        script_code="Taml",
        transliteration_iso15919="kalam",
        transliteration_learner="kalam",
        gloss_english="Bamboo drawing instrument with wool reservoir",
        category=category,
        status=status_val,
        authority=TermApprovalAuthority.ARTISAN_APPROVED,
        validated_aliases=["qalam"],
        candidate_retrieval_aliases=["kalamm"],
        cultural_restrictions=cultural_restrictions or [],
        version=version,
    )


class TestTermsAPIContracts:
    """Validate HTTP wire behavior for /v1/terms/* endpoints."""

    def test_list_terms_success(
        self,
        client: TestClient,
        mock_glossary_store: MagicMock,
    ) -> None:
        """GET /v1/terms returns 200 with registered vernacular terms."""
        t1 = _make_sample_term(term_original="கலம்")
        t2 = _make_sample_term(term_original="காசிம்", category=TermCategory.MATERIAL)
        mock_glossary_store.list_terms.return_value = [t1, t2]

        resp = client.get("/v1/terms")
        assert resp.status_code == status.HTTP_200_OK

        data = resp.json()
        assert len(data) == 2
        assert data[0]["term_original"] == "கலம்"
        assert data[1]["term_original"] == "காசிம்"

    def test_get_term_detail(
        self,
        client: TestClient,
        mock_glossary_store: MagicMock,
    ) -> None:
        """GET /v1/terms/{id} returns 200 with term details."""
        term = _make_sample_term()
        mock_glossary_store.get_term.return_value = term

        resp = client.get(f"/v1/terms/{term.id}")
        assert resp.status_code == status.HTTP_200_OK

        data = resp.json()
        assert data["id"] == str(term.id)
        assert data["term_original"] == "கலம்"
        assert data["transliteration_iso15919"] == "kalam"
        assert data["version"] == 1

    def test_get_term_not_found(
        self,
        client: TestClient,
        mock_glossary_store: MagicMock,
    ) -> None:
        """GET /v1/terms/{id} returns 404 if term not found."""
        mock_glossary_store.get_term.return_value = None

        resp = client.get(f"/v1/terms/{uuid.uuid4()}")
        assert resp.status_code == status.HTTP_404_NOT_FOUND
        assert resp.json()["error"]["code"] == "TERM_NOT_FOUND"

    def test_get_term_cultural_restriction_denied(
        self,
        client: TestClient,
        mock_glossary_store: MagicMock,
    ) -> None:
        """GET /v1/terms/{id} returns 403 when cultural restrictions block access."""
        mock_glossary_store.get_term.side_effect = TermCulturalRestrictionError(
            "Access to sacred guild formulation is restricted."
        )

        resp = client.get(f"/v1/terms/{uuid.uuid4()}")
        assert resp.status_code == status.HTTP_403_FORBIDDEN
        assert resp.json()["error"]["code"] == "CULTURAL_RESTRICTION_DENIED"

    def test_create_term_success(
        self,
        client: TestClient,
        mock_glossary_store: MagicMock,
    ) -> None:
        """POST /v1/terms returns 201 with created term."""
        created = _make_sample_term()
        mock_glossary_store.create_term.return_value = created

        payload = {
            "term_original": "கலம்",
            "language_code": "tam",
            "script_code": "Taml",
            "gloss_english": "Bamboo drawing instrument",
            "category": "TOOL",
        }
        resp = client.post("/v1/terms", json=payload)
        assert resp.status_code == status.HTTP_201_CREATED

        data = resp.json()
        assert data["term_original"] == "கலம்"
        assert data["category"] == "TOOL"

    def test_update_term_occ_concurrency_conflict(
        self,
        client: TestClient,
        mock_glossary_store: MagicMock,
    ) -> None:
        """PUT /v1/terms/{id} returns 409 Conflict when expected_version mismatches."""
        mock_glossary_store.update_term.side_effect = TermConcurrencyError(
            "Version conflict: expected 1, but found 2."
        )

        term_id = uuid.uuid4()
        payload = {
            "expected_version": 1,
            "gloss_english": "Updated definition",
        }
        resp = client.put(f"/v1/terms/{term_id}", json=payload)
        assert resp.status_code == status.HTTP_409_CONFLICT

        data = resp.json()
        assert data["error"]["code"] == "TERM_VERSION_CONFLICT"
        assert data["error"]["category"] == "CONFLICT"

    def test_validate_translation_fidelity(
        self,
        client: TestClient,
        mock_multilingual_service: MagicMock,
    ) -> None:
        """POST /v1/terms/validate returns propositional fidelity report."""
        report = PropositionFidelityReport(
            source_text="கலம் கொண்டு வரைக",
            target_text="Draw with the kalam instrument",
            status=TranslationFidelityStatus.FAITHFUL,
            violations=[],
            preserved_terms_verified=True,
            missing_terms=[],
            explanation="Propositional fidelity verified.",
        )
        mock_multilingual_service.validate_proposition_fidelity.return_value = report

        payload = {
            "source_text": "கலம் கொண்டு வரைக",
            "target_text": "Draw with the kalam instrument",
            "preserved_terms": ["கலம்"],
        }
        resp = client.post("/v1/terms/validate", json=payload)
        assert resp.status_code == status.HTTP_200_OK

        data = resp.json()
        assert data["status"] == "FAITHFUL"
        assert data["preserved_terms_verified"] is True
        assert len(data["violations"]) == 0

    def test_analyze_tanglish_query(
        self,
        client: TestClient,
        mock_multilingual_service: MagicMock,
    ) -> None:
        """POST /v1/terms/tanglish parses code-mixed query tokens."""
        mock_multilingual_service.process_tanglish_query.return_value = {
            "raw_query": "kalam epdi seivathu",
            "normalized_query": "kalam epdi seivathu",
            "language_tag": {"language_code": "tam", "script_code": "Latn"},
            "mapped_vernacular_terms": [{"raw_token": "kalam", "canonical_term": "கலம்"}],
            "unresolved_tokens": ["epdi", "seivathu"],
        }

        payload = {"query": "kalam epdi seivathu"}
        resp = client.post("/v1/terms/tanglish", json=payload)
        assert resp.status_code == status.HTTP_200_OK

        data = resp.json()
        assert data["raw_query"] == "kalam epdi seivathu"
        assert len(data["mapped_vernacular_terms"]) == 1
        assert data["mapped_vernacular_terms"][0]["canonical_term"] == "கலம்"

    def test_list_terms_unauthenticated_public_omits_restricted_terms(
        self,
        client: TestClient,
        mock_glossary_store: MagicMock,
    ) -> None:
        """GET /v1/terms succeeds without credentials and omits culturally restricted terms."""
        app.dependency_overrides.pop(get_security_context, None)
        try:
            public_term = _make_sample_term(term_original="கலம்", cultural_restrictions=[])
            restricted_term = _make_sample_term(
                term_original="இரகசியக் கலம்", cultural_restrictions=["COMMUNITY_SACRED_RESTRICTION"]
            )
            mock_glossary_store.list_terms.return_value = [public_term, restricted_term]

            resp = client.get("/v1/terms")
            assert resp.status_code == status.HTTP_200_OK

            data = resp.json()
            assert len(data) == 1
            assert data[0]["term_original"] == "கலம்"
        finally:
            app.dependency_overrides[get_security_context] = lambda: artisan_context

    def test_get_term_detail_unauthenticated_public_success(
        self,
        client: TestClient,
        mock_glossary_store: MagicMock,
    ) -> None:
        """GET /v1/terms/{id} succeeds without credentials for unrestricted terms."""
        app.dependency_overrides.pop(get_security_context, None)
        try:
            term = _make_sample_term(term_original="கலம்", cultural_restrictions=[])
            mock_glossary_store.get_term.return_value = term

            resp = client.get(f"/v1/terms/{term.id}")
            assert resp.status_code == status.HTTP_200_OK
            assert resp.json()["term_original"] == "கலம்"
        finally:
            app.dependency_overrides[get_security_context] = lambda: artisan_context

    def test_create_term_unauthenticated_fails_closed(
        self,
        client: TestClient,
        mock_glossary_store: MagicMock,
    ) -> None:
        """POST /v1/terms fails closed with 401 when unauthenticated."""
        app.dependency_overrides.pop(get_security_context, None)
        try:
            payload = {
                "term_original": "கலம்",
                "language_code": "tam",
                "script_code": "Taml",
                "gloss_english": "pen",
                "category": "TOOL",
            }
            resp = client.post("/v1/terms", json=payload)
            assert resp.status_code == status.HTTP_401_UNAUTHORIZED
            assert resp.json()["error"]["code"] == "AUTHENTICATION_REQUIRED"
        finally:
            app.dependency_overrides[get_security_context] = lambda: artisan_context
