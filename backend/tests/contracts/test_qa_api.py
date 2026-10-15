"""API contract tests for /v1/qa/* endpoints (Stage 25).

Fulfills Phase 6 Section 11, Phase 10 Section 11 & 17.2, and Phase 12 Security:
- POST /v1/qa/query: Grounded craft answer synthesis with proposition-level citations.
- First-Class Domain Abstention: Missing or insufficient evidence returns HTTP 200
  with status=ABSTAINED and structured evidentiary gap detail (never a 500 failure).
- Firewall Decoupling: Zero storage vault keys or database access across QA boundary.
- Non-Leakage Invariant: Exclusively opaque HMAC-bound evidence_ref tokens emitted.
"""

import uuid
from collections.abc import Generator
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import status
from fastapi.testclient import TestClient

from app.adapters.interfaces import RetrievedEvidenceBundle
from app.api.deps import (
    get_current_user,
    get_evidence_service,
    get_grounded_qa_service,
    get_retrieval_service,
    get_security_context,
)
from app.domain.claims import ClaimStatus, ClaimType, KnowledgeClaim
from app.domain.grounded_generation import (
    AbstentionCategory,
    AbstentionPayload,
    AnswerCitation,
    AnswerProposition,
    GenerationProvenance,
    GroundedAnswer,
    GroundedAnswerStatus,
    GroundingValidationReport,
    PropositionEntailmentStatus,
    ValidationVerdict,
)
from app.domain.identity import SecurityContext, User, UserRole
from app.domain.retrieval import FusionStrategy, RetrievalResult, ScoredClaimCandidate
from app.main import app
from app.services.evidence_service import EvidenceService
from app.services.grounded_qa_service import GroundedQAService
from app.services.retrieval_service import RetrievalService


@pytest.fixture
def mock_retrieval_service() -> MagicMock:
    service = MagicMock(spec=RetrievalService)
    service.retrieve = AsyncMock()
    return service


@pytest.fixture
def mock_evidence_service() -> MagicMock:
    service = MagicMock(spec=EvidenceService)
    service.assemble_evidence_bundle = AsyncMock()
    return service


@pytest.fixture
def mock_qa_service() -> MagicMock:
    service = MagicMock(spec=GroundedQAService)
    service.synthesize_and_validate = AsyncMock()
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
    mock_retrieval_service: MagicMock,
    mock_evidence_service: MagicMock,
    mock_qa_service: MagicMock,
    sample_user: User,
    sample_security_context: SecurityContext,
) -> Generator[TestClient, None, None]:
    app.dependency_overrides[get_retrieval_service] = lambda: mock_retrieval_service
    app.dependency_overrides[get_evidence_service] = lambda: mock_evidence_service
    app.dependency_overrides[get_grounded_qa_service] = lambda: mock_qa_service
    app.dependency_overrides[get_current_user] = lambda: sample_user
    app.dependency_overrides[get_security_context] = lambda: sample_security_context

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()


class TestGroundedQAContracts:
    """Validate HTTP wire behavior for /v1/qa/* endpoints."""

    def test_qa_fully_grounded_answer(
        self,
        client: TestClient,
        mock_retrieval_service: MagicMock,
        mock_evidence_service: MagicMock,
        mock_qa_service: MagicMock,
    ) -> None:
        """POST /v1/qa/query returns HTTP 200 with FULLY_GROUNDED answer and proposition citations."""
        claim_id = uuid.uuid4()
        artisan_id = uuid.uuid4()
        tradition_id = uuid.uuid4()
        evidence_ref = f"ev_sample_token_{uuid.uuid4().hex[:12]}"

        # 1. Retrieval result
        claim = KnowledgeClaim(
            id=claim_id,
            lineage_id=uuid.uuid4(),
            artisan_id=artisan_id,
            tradition_id=tradition_id,
            claim_type=ClaimType.TECHNIQUE,
            assertion_original="Kasim fermentation requires rusty iron nails and jaggery in mud pots.",
            assertion_normalized_en="Kasim fermentation requires rusty iron nails and jaggery in mud pots.",
            status=ClaimStatus.ARTISAN_APPROVED,
        )
        candidate = ScoredClaimCandidate(
            claim_id=claim.id,
            lineage_id=claim.lineage_id,
            artisan_id=claim.artisan_id,
            tradition_id=claim.tradition_id,
            assertion_original=claim.assertion_original,
            assertion_normalized_en=claim.assertion_normalized_en,
            language_code="tam",
            fused_score=0.93,
            final_rank=1,
        )
        ret_result = RetrievalResult(
            query_text="How is Kasim made?",
            candidates=[candidate],
            total_candidates=1,
            fusion_strategy=FusionStrategy.RRF,
            trace_id="ret_trace_abc",
        )
        mock_retrieval_service.retrieve_candidates.return_value = ret_result

        # 2. Evidence bundle
        bundle = RetrievedEvidenceBundle(
            bundle_id="bnd_trace_abc",
            query="How is Kasim made?",
            claims=[claim.model_dump(mode="json")],
            evidence_anchors=[{"evidence_ref": evidence_ref, "media_type": "VIDEO"}],
        )
        mock_evidence_service.assemble_evidence_bundle.return_value = bundle

        # 3. Grounded QA generation result
        citation = AnswerCitation(
            citation_index=1,
            claim_id=str(claim_id),
            evidence_ref=evidence_ref,
            artisan_id=str(artisan_id),
        )
        prop = AnswerProposition(
            proposition_id="prop_01",
            text="Kasim is fermented using iron nails and jaggery.",
            citation_indices=[1],
            entailment_status=PropositionEntailmentStatus.ENTAILED,
            supporting_claim_ids=[str(claim_id)],
            supporting_evidence_refs=[evidence_ref],
        )
        report = GroundingValidationReport(
            verdict=ValidationVerdict.PASSED,
            is_grounded=True,
            faithfulness_ratio=1.0,
            unsupported_claim_rate=0.0,
            citation_precision=1.0,
            total_propositions=1,
            entailed_propositions=1,
            unsupported_propositions=0,
            contradicted_propositions=0,
            indeterminate_propositions=0,
            modality_violations_count=0,
            propositions=[prop],
        )
        provenance = GenerationProvenance(
            bundle_id="bnd_trace_abc",
            retrieval_trace_id="ret_trace_abc",
        )
        grounded_answer = GroundedAnswer(
            answer_id="gen_trace_xyz",
            query="How is Kasim made?",
            target_language="eng",
            answer_text="Kasim is fermented using iron nails and jaggery.",
            status=GroundedAnswerStatus.FULLY_GROUNDED,
            propositions=[prop],
            citations=[citation],
            validation_report=report,
            provenance=provenance,
        )
        mock_qa_service.synthesize_and_validate.return_value = grounded_answer

        payload = {
            "raw_query": "How is Kasim made?",
            "target_language": "eng",
        }
        resp = client.post("/v1/qa/query", json=payload)
        assert resp.status_code == status.HTTP_200_OK

        data = resp.json()
        assert data["answer_status"] == "FULLY_GROUNDED"
        assert "Kasim is fermented" in data["answer_text"]
        assert len(data["propositions"]) == 1
        assert data["propositions"][0]["claim_id"] == str(claim_id)
        assert data["propositions"][0]["evidence_ref"] == evidence_ref
        assert data["propositions"][0]["entailment_status"] == "ENTAILED"
        assert data["retrieval_trace_id"] == "ret_trace_abc"
        assert data["generation_trace_id"] == "gen_trace_xyz"

        # Invariant: No storage keys leaked
        assert "s3://" not in str(data)

    def test_qa_first_class_abstention(
        self,
        client: TestClient,
        mock_retrieval_service: MagicMock,
        mock_evidence_service: MagicMock,
        mock_qa_service: MagicMock,
    ) -> None:
        """POST /v1/qa/query returns HTTP 200 with ABSTAINED status when evidence is missing (Phase 10 Section 1.9)."""
        ret_result = RetrievalResult(
            query_text="Unknown secret craft technique",
            candidates=[],
            total_candidates=0,
            fusion_strategy=FusionStrategy.RRF,
            trace_id="ret_trace_empty",
        )
        mock_retrieval_service.retrieve_candidates.return_value = ret_result

        bundle = RetrievedEvidenceBundle(
            bundle_id="bnd_trace_empty",
            query="Unknown secret craft technique",
            claims=[],
            evidence_anchors=[],
        )
        mock_evidence_service.assemble_evidence_bundle.return_value = bundle

        abstention = AbstentionPayload(
            category=AbstentionCategory.NO_EVIDENCE,
            reason="No verified canonical evidence exists for this inquiry.",
            abstention_message="No verified canonical evidence exists for this inquiry.",
            explanation_vernacular="இந்த கேள்விக்கு சரிபார்க்கப்பட்ட சான்றுகள் இல்லை.",
        )
        report = GroundingValidationReport(
            verdict=ValidationVerdict.ABSTAINED,
            is_grounded=False,
            faithfulness_ratio=0.0,
            unsupported_claim_rate=0.0,
            citation_precision=0.0,
            total_propositions=0,
            entailed_propositions=0,
            unsupported_propositions=0,
            contradicted_propositions=0,
            indeterminate_propositions=0,
            modality_violations_count=0,
        )
        provenance = GenerationProvenance(
            bundle_id="bnd_trace_empty",
            retrieval_trace_id="ret_trace_empty",
        )
        grounded_answer = GroundedAnswer(
            answer_id="gen_trace_empty",
            query="Unknown secret craft technique",
            target_language="tam",
            answer_text="",
            status=GroundedAnswerStatus.ABSTAINED,
            propositions=[],
            citations=[],
            validation_report=report,
            abstention=abstention,
            provenance=provenance,
        )
        mock_qa_service.synthesize_and_validate.return_value = grounded_answer

        payload = {
            "raw_query": "Unknown secret craft technique",
            "target_language": "tam",
        }
        resp = client.post("/v1/qa/query", json=payload)
        # Invariant: Domain abstention is NOT an HTTP 500 failure
        assert resp.status_code == status.HTTP_200_OK

        data = resp.json()
        assert data["answer_status"] == "ABSTAINED"
        assert data["abstention_detail"] is not None
        assert data["abstention_detail"]["reason_code"] == "NO_EVIDENCE"
        assert "en" in data["abstention_detail"]["explanation"]
        assert "ta" in data["abstention_detail"]["explanation"]

    def test_qa_validation_error_on_empty_query(
        self,
        client: TestClient,
    ) -> None:
        """POST /v1/qa/query returns 422 when raw_query is empty."""
        resp = client.post("/v1/qa/query", json={"raw_query": ""})
        assert resp.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY
        assert resp.json()["error"]["category"] == "VALIDATION_ERROR"

    def test_qa_uncontracted_grounded_answer_route_returns_404(
        self,
        client: TestClient,
    ) -> None:
        """POST /v1/qa/grounded-answer is unmounted and returns 404 (only /v1/qa/query is canonical)."""
        resp = client.post("/v1/qa/grounded-answer", json={"raw_query": "Kasim craft"})
        assert resp.status_code == status.HTTP_404_NOT_FOUND
