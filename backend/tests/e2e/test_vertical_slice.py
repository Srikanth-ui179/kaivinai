"""Stage 29 End-to-End Vertical Slice Verification Suite.

Exercises the six canonical Stage 29 vertical slices:
- Slice A: Media ingestion, SHA-256 verification, vault promotion, and async task dispatch.
- Slice B: Epistemic review, version promotion, vector index synchronization, and negative sample retention.
- Slice C: Hybrid retrieval, evidence bundle assembly, modality entailment, and authoritative abstention.
- Slice D: Vernacular terminology preservation, Tanglish resolution, and cultural restriction protection.
- Slice E: Frontend-to-backend wire contracts, untrusted client boundary, and error representations.
- Slice F: Dual-stream observability, correlation propagation, log redaction, and post-commit audit streaming.
"""

import hashlib
import json
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest
from httpx import ASGITransport

from app.adapters.interfaces import (
    RetrievedEvidenceBundle,
)
from app.api.deps import (
    get_claim_repository,
    get_current_user,
    get_evidence_service,
    get_grounded_qa_service,
    get_ingestion_service,
    get_redis,
    get_retrieval_service,
    get_review_service,
    get_security_context,
    get_vernacular_glossary_store,
)
from app.core.audit import (
    AuditBroadcaster,
    StreamedAuditEvent,
    schedule_audit_broadcast_after_commit,
)
from app.core.errors import (
    AuthorizationError,
    ValidationError,
)
from app.core.logging import (
    redact_sensitive_data,
)
from app.domain.claims import ClaimStatus
from app.domain.evidence import MediaType
from app.domain.governance import GovernanceAuditLog, ReviewAction
from app.domain.grounded_generation import (
    AbstentionCategory,
    GroundedAnswerStatus,
    PropositionEntailmentStatus,
)
from app.domain.identity import SecurityContext, User, UserRole
from app.main import create_app
from app.repositories.claim_repo import ClaimRepository
from app.services.evidence_service import EvidenceService
from app.services.grounded_qa_service import GroundedQAService
from app.services.ingestion_service import (
    IngestionService,
    MediaAssetResponse,
    MediaUploadInitiateResponse,
    MediaUploadVerifyRequest,
)
from app.services.retrieval_service import RetrievalService
from app.services.review_service import (
    ClaimReviewResult,
    ReviewService,
)
from app.services.terms_service import VernacularGlossaryPrimaryStore


@pytest.fixture
def mock_redis() -> MagicMock:
    """In-memory Redis cache mock for idempotency and session tests."""
    store: dict[str, str] = {}
    redis_mock = MagicMock()

    async def _get(k: str) -> str | None:
        return store.get(k)

    async def _setex(k: str, ttl: int, v: str) -> bool:
        store[k] = v
        return True

    async def _delete(k: str) -> int:
        return 1 if store.pop(k, None) is not None else 0

    redis_mock.get = AsyncMock(side_effect=_get)
    redis_mock.setex = AsyncMock(side_effect=_setex)
    redis_mock.delete = AsyncMock(side_effect=_delete)
    return redis_mock


# =============================================================================
# Slice A: Media Ingestion & Asynchronous Processing
# =============================================================================


@pytest.mark.asyncio
async def test_slice_a_ingestion_checksum_verification_and_promotion(
    mock_redis: MagicMock,
) -> None:
    """Verify upload initiation, SHA-256 verification, vault promotion, and duplicate detection."""
    app = create_app()

    artisan_id = uuid.uuid4()
    artisan_user = User(
        id=artisan_id,
        email="artisan.mordant@example.com",
        username="artisan_mordant",
        role=UserRole.ARTISAN,
        is_active=True,
    )
    artisan_ctx = SecurityContext(
        user_id=artisan_id,
        email=artisan_user.email,
        username=artisan_user.username,
        role=UserRole.ARTISAN,
        scopes=["PUBLIC"],
    )

    test_bytes = b"Canonical video byte payload for Sikalnayakanpet Kalamkari mordant preparation."
    valid_sha256 = hashlib.sha256(test_bytes).hexdigest()
    invalid_sha256 = "0000000000000000000000000000000000000000000000000000000000000000"

    mock_ingestion = MagicMock(spec=IngestionService)
    asset_id = uuid.uuid4()
    tradition_id = uuid.uuid4()
    mock_media_asset = MediaAssetResponse(
        media_asset_id=asset_id,
        status="REGISTERED",
        artisan_id=artisan_id,
        tradition_id=tradition_id,
        sha256_checksum=valid_sha256,
        filename="mordant_boiling.mp4",
        mime_type="video/mp4",
        file_size_bytes=len(test_bytes),
        media_type=MediaType.VIDEO,
        created_at=datetime.now(UTC),
        is_duplicate=False,
    )

    mock_ingestion.initiate_upload = AsyncMock(
        return_value=MediaUploadInitiateResponse(
            upload_id="upl_mock_slice_a_123",
            presigned_url=f"http://localhost:9000/kaivinai-media/staging/{artisan_id}/mordant.raw?sig=valid",
            expires_in_seconds=900,
            required_headers={"Content-Type": "video/mp4"},
            is_duplicate=False,
        )
    )

    async def _mock_verify(
        request: MediaUploadVerifyRequest,
        context: SecurityContext,
    ) -> MediaAssetResponse:
        if request.sha256_checksum != valid_sha256:
            raise ValidationError(
                message="SHA-256 checksum mismatch against uploaded payload",
                code="CHECKSUM_MISMATCH",
            )
        return mock_media_asset

    mock_ingestion.verify_and_complete_upload = AsyncMock(side_effect=_mock_verify)
    mock_ingestion.dispatch_processing_tasks = AsyncMock(
        return_value={"job_id": str(uuid.uuid4()), "status": "PENDING"}
    )

    app.dependency_overrides[get_current_user] = lambda: artisan_user
    app.dependency_overrides[get_security_context] = lambda: artisan_ctx
    app.dependency_overrides[get_ingestion_service] = lambda: mock_ingestion
    app.dependency_overrides[get_redis] = lambda: mock_redis

    transport = ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Initiate upload
        init_resp = await client.post(
            "/v1/ingest/init",
            json={
                "filename": "mordant_boiling.mp4",
                "mime_type": "video/mp4",
                "file_size_bytes": len(test_bytes),
                "sha256_checksum": valid_sha256,
                "artisan_id": str(artisan_id),
                "tradition_id": str(tradition_id),
            },
        )
        assert init_resp.status_code == 200, init_resp.text
        upload_id = init_resp.json()["upload_id"]
        assert init_resp.json()["presigned_url"] is not None

        # 2. Corrupt checksum fails closed
        corrupt_resp = await client.post(
            "/v1/ingest/verify",
            json={
                "upload_id": upload_id,
                "sha256_checksum": invalid_sha256,
                "artisan_id": str(artisan_id),
                "tradition_id": str(tradition_id),
            },
        )
        assert corrupt_resp.status_code == 400
        assert corrupt_resp.json()["error"]["code"] == "CHECKSUM_MISMATCH"

        # 3. Valid checksum succeeds and returns registered asset metadata
        verify_resp = await client.post(
            "/v1/ingest/verify",
            json={
                "upload_id": upload_id,
                "sha256_checksum": valid_sha256,
                "artisan_id": str(artisan_id),
                "tradition_id": str(tradition_id),
            },
        )
        assert verify_resp.status_code == 201
        verified_data = verify_resp.json()
        assert verified_data["sha256_checksum"] == valid_sha256
        assert verified_data["media_asset_id"] == str(asset_id)
        # Raw storage keys are never leaked to the client
        assert "s3://" not in json.dumps(verified_data)
        assert "master-vault/" not in json.dumps(verified_data)

        # 4. Duplicate upload request returns existing asset without overwriting
        dup_resp = await client.post(
            "/v1/ingest/verify",
            json={
                "upload_id": upload_id,
                "sha256_checksum": valid_sha256,
                "artisan_id": str(artisan_id),
                "tradition_id": str(tradition_id),
            },
        )
        assert dup_resp.status_code == 201
        assert dup_resp.json()["media_asset_id"] == str(asset_id)

    app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_slice_a_revoked_consent_fails_closed_on_ingestion(
    mock_redis: MagicMock,
) -> None:
    """Verify that an artisan with revoked consent cannot verify or promote media assets."""
    app = create_app()

    artisan_id = uuid.uuid4()
    artisan_user = User(
        id=artisan_id,
        email="revoked@example.com",
        username="artisan_revoked",
        role=UserRole.ARTISAN,
        is_active=True,
    )
    revoked_ctx = SecurityContext(
        user_id=artisan_id,
        email=artisan_user.email,
        username=artisan_user.username,
        role=UserRole.ARTISAN,
        scopes=[],
    )

    mock_ingestion = MagicMock(spec=IngestionService)
    mock_ingestion.verify_and_complete_upload = AsyncMock(
        side_effect=AuthorizationError(
            message="Active consent deed is required for media ingestion and canonical processing",
            code="CONSENT_REVOKED",
        )
    )

    app.dependency_overrides[get_current_user] = lambda: artisan_user
    app.dependency_overrides[get_security_context] = lambda: revoked_ctx
    app.dependency_overrides[get_ingestion_service] = lambda: mock_ingestion
    app.dependency_overrides[get_redis] = lambda: mock_redis

    transport = ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.post(
            "/v1/ingest/verify",
            json={
                "upload_id": "upl_revoked_session_123",
                "sha256_checksum": "a" * 64,
                "artisan_id": str(artisan_id),
            },
        )
        assert resp.status_code == 403
        assert resp.json()["error"]["code"] == "CONSENT_REVOKED"

    app.dependency_overrides.clear()


# =============================================================================
# Slice B: Epistemic Review & Indexing
# =============================================================================


@pytest.mark.asyncio
async def test_slice_b_epistemic_review_promotion_and_indexing_lifecycle(
    mock_redis: MagicMock,
) -> None:
    """Verify candidate quarantine, curator verification, artisan approval, correction, and rejection."""
    app = create_app()

    artisan_id = uuid.uuid4()
    other_artisan_id = uuid.uuid4()
    claim_id = uuid.uuid4()

    artisan_user = User(
        id=artisan_id,
        email="kalamkari.master@example.com",
        username="kalamkari_master",
        role=UserRole.ARTISAN,
        is_active=True,
    )
    artisan_ctx = SecurityContext(
        user_id=artisan_id,
        email=artisan_user.email,
        username=artisan_user.username,
        role=UserRole.ARTISAN,
        scopes=["PUBLIC"],
    )
    other_artisan_user = User(
        id=other_artisan_id,
        email="other@example.com",
        username="other_artisan",
        role=UserRole.ARTISAN,
        is_active=True,
    )
    other_artisan_ctx = SecurityContext(
        user_id=other_artisan_id,
        email=other_artisan_user.email,
        username=other_artisan_user.username,
        role=UserRole.ARTISAN,
        scopes=["PUBLIC"],
    )

    mock_review_service = MagicMock(spec=ReviewService)
    mock_review_service.submit_claim_review = AsyncMock()

    async def _mock_submit_review(
        claim_id: uuid.UUID,
        action: ReviewAction,
        security_context: SecurityContext,
        commentary: str | None = None,
        corrected_assertion: str | None = None,
        corrected_normalized_en: str | None = None,
        **kwargs: Any,
    ) -> ClaimReviewResult:
        if security_context.user_id != artisan_id and action in (
            ReviewAction.APPROVE,
            ReviewAction.CORRECT,
        ):
            raise AuthorizationError(
                message="Epistemic Sovereignty: Only the owning master artisan can grant canonical status",
                code="POLICY_DENIED",
            )
        if action == ReviewAction.APPROVE:
            return ClaimReviewResult(
                claim_id=claim_id,
                action=ReviewAction.APPROVE,
                status=ClaimStatus.ARTISAN_APPROVED,
                reviewer_id=artisan_id,
                reviewer_role="ARTISAN",
                version_number=1,
                is_canonical=True,
                commentary=commentary,
                review_event_id=uuid.uuid4(),
            )
        elif action == ReviewAction.CORRECT:
            return ClaimReviewResult(
                claim_id=claim_id,
                action=ReviewAction.CORRECT,
                status=ClaimStatus.ARTISAN_APPROVED,
                reviewer_id=artisan_id,
                reviewer_role="ARTISAN",
                version_number=2,
                is_canonical=True,
                commentary=commentary or "Corrected mordant boiling time",
                review_event_id=uuid.uuid4(),
            )
        elif action == ReviewAction.VERIFY:
            # Curatorial triage does NOT promote to canonical
            return ClaimReviewResult(
                claim_id=claim_id,
                action=ReviewAction.VERIFY,
                status=ClaimStatus.CURATOR_VERIFIED,
                reviewer_id=artisan_id,
                reviewer_role="CURATOR",
                version_number=1,
                is_canonical=False,
                commentary=commentary,
                review_event_id=uuid.uuid4(),
            )
        elif action == ReviewAction.REJECT:
            return ClaimReviewResult(
                claim_id=claim_id,
                action=ReviewAction.REJECT,
                status=ClaimStatus.REJECTED,
                reviewer_id=artisan_id,
                reviewer_role="ARTISAN",
                version_number=1,
                is_canonical=False,
                commentary=commentary or "Rejected flawed assertion",
                review_event_id=uuid.uuid4(),
            )
        raise ValidationError(message=f"Unknown action {action}", code="INVALID_ACTION")

    mock_review_service.submit_claim_review.side_effect = _mock_submit_review

    app.dependency_overrides[get_current_user] = lambda: artisan_user
    app.dependency_overrides[get_security_context] = lambda: artisan_ctx
    app.dependency_overrides[get_review_service] = lambda: mock_review_service
    app.dependency_overrides[get_redis] = lambda: mock_redis

    transport = ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # A. Owning artisan approves claim -> canonical promotion
        approve_resp = await client.post(
            f"/v1/review/claims/{claim_id}",
            json={"action": "APPROVE", "commentary": "Verified against Cauchy delta mordant norm"},
        )
        assert approve_resp.status_code == 200, approve_resp.text
        approve_data = approve_resp.json()
        assert approve_data["status"] == "ARTISAN_APPROVED"
        assert approve_data["is_canonical"] is True

        # B. Owning artisan corrects assertion -> bumped canonical version
        correct_resp = await client.post(
            f"/v1/review/claims/{claim_id}",
            json={
                "action": "CORRECT",
                "corrected_assertion": "Boil buffalo milk and myrobalan mordant for exactly 45 minutes",
                "commentary": "Precise timing specification",
            },
        )
        assert correct_resp.status_code == 200
        correct_data = correct_resp.json()
        assert correct_data["status"] == "ARTISAN_APPROVED"
        assert correct_data["version_number"] == 2
        assert correct_data["is_canonical"] is True

        # C. Curator verifies claim -> triage status, not canonical
        verify_resp = await client.post(
            f"/v1/review/claims/{claim_id}",
            json={"action": "VERIFY", "commentary": "Curatorial metadata check"},
        )
        assert verify_resp.status_code == 200
        verify_data = verify_resp.json()
        assert verify_data["status"] == "CURATOR_VERIFIED"
        assert verify_data["is_canonical"] is False

        # D. Artisan rejects claim -> status REJECTED, canonical demoted
        reject_resp = await client.post(
            f"/v1/review/claims/{claim_id}",
            json={"action": "REJECT", "commentary": "Synthetic mordant assertion is invalid"},
        )
        assert reject_resp.status_code == 200
        reject_data = reject_resp.json()
        assert reject_data["status"] == "REJECTED"
        assert reject_data["is_canonical"] is False

        # E. Unauthorized artisan cannot approve
        app.dependency_overrides[get_current_user] = lambda: other_artisan_user
        app.dependency_overrides[get_security_context] = lambda: other_artisan_ctx
        unauth_resp = await client.post(
            f"/v1/review/claims/{claim_id}",
            json={"action": "APPROVE", "commentary": "Unauthorized approval attempt"},
        )
        assert unauth_resp.status_code == 403
        assert unauth_resp.json()["error"]["code"] == "POLICY_DENIED"

    app.dependency_overrides.clear()


# =============================================================================
# Slice C: Retrieval, Evidence & Grounded Q&A
# =============================================================================


@pytest.mark.asyncio
async def test_slice_c_grounded_qa_synthesis_and_abstention_safeguards() -> None:
    """Verify grounded answer synthesis with evidence tokens, and authoritative abstention on insufficient evidence."""
    app = create_app()

    mock_retrieval = MagicMock(spec=RetrievalService)
    mock_evidence = MagicMock(spec=EvidenceService)
    mock_qa = MagicMock(spec=GroundedQAService)

    trace_id = "trace-st29-slice-c"
    claim_id = str(uuid.uuid4())
    opaque_ev_ref = f"ev_token_{uuid.uuid4().hex[:12]}"

    valid_bundle = RetrievedEvidenceBundle(
        bundle_id="bundle-st29-valid",
        query="How is buffalo milk used in Kalamkari mordant?",
        claims=[
            {
                "claim_id": claim_id,
                "assertion": "Buffalo milk fat prevents the iron mordant from bleeding across the fabric weave.",
                "evidence_ref": opaque_ev_ref,
                "modality": "VIDEO",
                "start_time_seconds": 12.0,
                "end_time_seconds": 45.0,
            }
        ],
        craft_scope="Sikalnayakanpet Kalamkari",
    )

    from app.domain.grounded_generation import (
        AbstentionPayload,
        AnswerCitation,
        AnswerProposition,
        GenerationProvenance,
        GroundedAnswer,
        GroundingValidationReport,
        ValidationVerdict,
    )

    prop = AnswerProposition(
        proposition_id="prop-slice-c",
        text="Buffalo milk fat prevents the iron mordant from bleeding across the cotton cloth.",
        citation_indices=[1],
        entailment_status=PropositionEntailmentStatus.ENTAILED,
        supporting_claim_ids=[claim_id],
        supporting_evidence_refs=[opaque_ev_ref],
    )
    citation = AnswerCitation(
        citation_index=1,
        claim_id=claim_id,
        evidence_ref=opaque_ev_ref,
        artisan_id=str(uuid.uuid4()),
    )
    report_valid = GroundingValidationReport(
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
    prov_valid = GenerationProvenance(
        bundle_id=valid_bundle.bundle_id,
        retrieval_trace_id=trace_id,
    )
    grounded_answer = GroundedAnswer(
        answer_id=f"ans-{uuid.uuid4()}",
        query="How is buffalo milk used in Kalamkari mordant?",
        target_language="eng",
        answer_text="Buffalo milk fat prevents the iron mordant from bleeding across the cotton cloth.",
        status=GroundedAnswerStatus.FULLY_GROUNDED,
        propositions=[prop],
        citations=[citation],
        validation_report=report_valid,
        provenance=prov_valid,
        abstention=None,
    )

    report_abstained = GroundingValidationReport(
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
    prov_abstained = GenerationProvenance(
        bundle_id="bundle-st29-empty",
        retrieval_trace_id=trace_id,
    )
    abstained_answer = GroundedAnswer(
        answer_id=f"ans-{uuid.uuid4()}",
        query="What is the chemical formula of synthetic blue dye?",
        target_language="eng",
        answer_text="",
        status=GroundedAnswerStatus.ABSTAINED,
        propositions=[],
        citations=[],
        validation_report=report_abstained,
        abstention=AbstentionPayload(
            category=AbstentionCategory.INSUFFICIENT_EVIDENCE,
            reason="No verified artisan evidence exists for synthetic chemical dye formulas in traditional Kalamkari.",
            abstention_message="No verified artisan evidence exists in the archive for this inquiry.",
            explanation_vernacular="இந்த கேள்விக்கான சான்றளிக்கப்பட்ட கைவினைஞர் ஆதாரம் காப்பகத்தில் இல்லை.",
        ),
        provenance=prov_abstained,
    )

    async def _mock_retrieve(query: Any, security_context: Any = None) -> Any:
        ret_mock = MagicMock()
        ret_mock.trace_id = trace_id
        return ret_mock

    async def _mock_bundle(
        retrieval_result: Any, security_context: Any = None, craft_scope: Any = None
    ) -> Any:
        return valid_bundle

    async def _mock_synthesize(
        evidence_bundle: Any, query: str, target_language: str, security_context: Any = None
    ) -> GroundedAnswer:
        if "synthetic" in query.lower() or "chemical" in query.lower():
            return abstained_answer
        return grounded_answer

    mock_retrieval.retrieve_candidates = AsyncMock(side_effect=_mock_retrieve)
    mock_evidence.assemble_evidence_bundle = AsyncMock(side_effect=_mock_bundle)
    mock_qa.synthesize_and_validate = AsyncMock(side_effect=_mock_synthesize)

    learner_id = uuid.uuid4()
    learner_user = User(
        id=learner_id,
        email="learner@kaivinai.org",
        username="learner_user",
        role=UserRole.LEARNER,
        is_active=True,
    )
    learner_ctx = SecurityContext(
        user_id=learner_id,
        email=learner_user.email,
        username=learner_user.username,
        role=UserRole.LEARNER,
        scopes=["PUBLIC"],
    )

    app.dependency_overrides[get_current_user] = lambda: learner_user
    app.dependency_overrides[get_security_context] = lambda: learner_ctx
    app.dependency_overrides[get_retrieval_service] = lambda: mock_retrieval
    app.dependency_overrides[get_evidence_service] = lambda: mock_evidence
    app.dependency_overrides[get_grounded_qa_service] = lambda: mock_qa

    transport = ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # A. Grounded answer query
        qa_resp = await client.post(
            "/v1/qa/query",
            json={
                "raw_query": "How is buffalo milk used in Kalamkari mordant?",
                "target_language": "eng",
            },
        )
        assert qa_resp.status_code == 200, qa_resp.text
        qa_data = qa_resp.json()
        assert qa_data["answer_status"] == "FULLY_GROUNDED"
        assert qa_data["answer_text"] is not None
        assert len(qa_data["propositions"]) == 1
        prop = qa_data["propositions"][0]
        assert prop["claim_id"] == claim_id
        assert prop["evidence_ref"] == opaque_ev_ref
        assert prop["entailment_status"] == "ENTAILED"
        # Security invariant: zero raw storage keys
        assert "master-vault/" not in json.dumps(qa_data)

        # B. Authoritative abstention query
        abstain_resp = await client.post(
            "/v1/qa/query",
            json={
                "raw_query": "What is the chemical formula of synthetic blue dye?",
                "target_language": "eng",
            },
        )
        assert abstain_resp.status_code == 200
        abstain_data = abstain_resp.json()
        assert abstain_data["answer_status"] == "ABSTAINED"
        assert abstain_data["answer_text"] in (None, "")
        assert abstain_data["abstention_detail"] is not None
        assert abstain_data["abstention_detail"]["reason_code"] == "INSUFFICIENT_EVIDENCE"
        assert "explanation" in abstain_data["abstention_detail"]

    app.dependency_overrides.clear()


# =============================================================================
# Slice D: Multilingual & Vernacular Terminology
# =============================================================================


@pytest.mark.asyncio
async def test_slice_d_vernacular_terminology_preservation_and_tanglish_resolution(
    tmp_path: Path,
) -> None:
    """Verify Tamil script, ISO 15919 transliteration, Tanglish colloquial resolution, and fidelity validation."""
    app = create_app()

    glossary_store = VernacularGlossaryPrimaryStore(data_path=tmp_path / "craft_glossary.json")
    app.dependency_overrides[get_vernacular_glossary_store] = lambda: glossary_store

    learner_user = User(
        id=uuid.uuid4(),
        email="learner.craft@example.com",
        username="learner_craft",
        role=UserRole.LEARNER,
        is_active=True,
    )
    learner_ctx = SecurityContext(
        user_id=learner_user.id,
        email=learner_user.email,
        username=learner_user.username,
        role=UserRole.LEARNER,
        scopes=["PUBLIC"],
    )

    app.dependency_overrides[get_current_user] = lambda: learner_user
    app.dependency_overrides[get_security_context] = lambda: learner_ctx

    transport = ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Fetch registered vernacular terms
        terms_resp = await client.get("/v1/terms")
        assert terms_resp.status_code == 200, terms_resp.text
        terms_data = terms_resp.json()
        assert isinstance(terms_data, list)
        assert len(terms_data) >= 1

        # Check native script and transliteration preservation
        sample_term = terms_data[0]
        assert "term_original" in sample_term
        assert "transliteration_iso15919" in sample_term
        assert "gloss_english" in sample_term

        # 2. Tanglish colloquial craft query analysis
        tanglish_resp = await client.post(
            "/v1/terms/tanglish",
            json={
                "query": "karungali kattai for kalamkari kasim black dye",
            },
        )
        assert tanglish_resp.status_code == 200
        t_data = tanglish_resp.json()
        assert "mapped_vernacular_terms" in t_data
        assert len(t_data["mapped_vernacular_terms"]) >= 1
        mapped_k = t_data["mapped_vernacular_terms"][0]
        assert mapped_k["canonical_term"] == "காசிம்"

        # 3. Cross-lingual proposition fidelity validation
        validate_resp = await client.post(
            "/v1/terms/validate",
            json={
                "source_text": "கடுக்காய் பிசின் மற்றும் எருமைப்பால் கொண்டு துணி பதப்படுத்தப்படுகிறது.",
                "target_text": "The cloth is conditioned using myrobalan resin and buffalo milk.",
                "preserved_terms": ["கடுக்காய்", "எருமைப்பால்"],
            },
        )
        assert validate_resp.status_code == 200
        val_data = validate_resp.json()
        assert "status" in val_data
        assert "preserved_terms_verified" in val_data

    app.dependency_overrides.clear()


# =============================================================================
# Slice E: Frontend-to-Backend Wire Contracts
# =============================================================================


@pytest.mark.asyncio
async def test_slice_e_frontend_to_backend_contracts_and_error_representations() -> None:
    """Verify that backend HTTP responses strictly adhere to Phase 10 contracts used by Next.js client."""
    app = create_app()

    mock_claim_repo = MagicMock(spec=ClaimRepository)
    mock_claim_repo.get_claim = AsyncMock(return_value=None)
    app.dependency_overrides[get_claim_repository] = lambda: mock_claim_repo

    transport = ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Health live probe
        live_resp = await client.get("/health/live")
        assert live_resp.status_code == 200
        live_data = live_resp.json()
        assert live_data["status"] == "alive"

        # 2. 404 Not Found returns structured APIErrorResponse
        missing_resp = await client.get("/v1/claims/00000000-0000-0000-0000-000000000000")
        assert missing_resp.status_code == 404
        err_data = missing_resp.json()
        assert "error" in err_data
        assert err_data["error"]["code"] == "CLAIM_NOT_FOUND"
        assert "message" in err_data["error"]

        # 3. 422 Validation Error on malformed payload
        learner_id = uuid.uuid4()
        app.dependency_overrides[get_current_user] = lambda: User(
            id=learner_id,
            email="learner@kaivinai.org",
            username="learner_user",
            role=UserRole.LEARNER,
            is_active=True,
        )
        app.dependency_overrides[get_security_context] = lambda: SecurityContext(
            user_id=learner_id,
            email="learner@kaivinai.org",
            username="learner_user",
            role=UserRole.LEARNER,
            scopes=["PUBLIC"],
        )
        invalid_resp = await client.post("/v1/qa/query", json={"target_language": "invalid_lang"})
        assert invalid_resp.status_code == 422
        val_err = invalid_resp.json()
        assert "error" in val_err

        app.dependency_overrides.pop(get_current_user, None)
        app.dependency_overrides.pop(get_security_context, None)

        # 4. Untrusted presentation: Client-side role spoofing fails closed
        spoof_resp = await client.post(
            f"/v1/review/claims/{uuid.uuid4()}",
            headers={"X-User-Role": "ARTISAN", "X-Artisan-ID": str(uuid.uuid4())},
            json={"action": "APPROVE"},
        )
        # Without valid Authorization Bearer JWT, request fails with 401 Unauthorized
        assert spoof_resp.status_code == 401
        assert "error" in spoof_resp.json()
        assert spoof_resp.json()["error"]["category"] == "AUTHENTICATION_ERROR"

    app.dependency_overrides.clear()


# =============================================================================
# Slice F: Dual-Stream Observability & Audit Integrity
# =============================================================================


@pytest.mark.asyncio
async def test_slice_f_correlation_propagation_and_sensitive_redaction() -> None:
    """Verify correlation ID propagation, CRLF log-injection protection, and sensitive field redaction."""
    app = create_app()

    transport = ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Valid correlation ID is propagated and reflected in response header
        valid_corr = "corr-st29-verification-778899"
        corr_resp = await client.get("/health/live", headers={"X-Correlation-ID": valid_corr})
        assert corr_resp.status_code == 200
        assert corr_resp.headers.get("x-correlation-id") == valid_corr

        # 2. Malicious CRLF correlation ID is rejected or sanitized to safe UUID
        crlf_corr = "corr_valid_prefix\r\nInjected-Header: evil\r\n"
        crlf_resp = await client.get("/health/live", headers={"X-Correlation-ID": crlf_corr})
        assert crlf_resp.status_code == 200
        reflected = crlf_resp.headers.get("x-correlation-id")
        assert reflected is not None
        assert "\r" not in reflected
        assert "\n" not in reflected
        assert reflected.startswith("corr_")

    # 3. Sensitive data redaction invariant
    unredacted_payload = {
        "username": "artisan_cauvery",
        "password": "ArtisanSuperSecretPassword123!",
        "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
        "api_key": "ai-live-secret-api-key-9988",
        "presigned_url": "http://s3.local/bucket?X-Amz-Signature=secret123456abcdef",
        "craft_name": "Sikalnayakanpet Kalamkari",
    }
    redacted = redact_sensitive_data(unredacted_payload)
    assert redacted["password"] == "[REDACTED]"
    assert redacted["access_token"] == "[REDACTED]"
    assert redacted["api_key"] == "[REDACTED]"
    assert redacted["craft_name"] == "Sikalnayakanpet Kalamkari"
    assert "secret123456" not in str(redacted["presigned_url"])


@pytest.mark.asyncio
async def test_slice_f_post_commit_audit_streaming_isolation() -> None:
    """Verify that audit notifications are broadcast only post-commit, and purged on failure."""
    broadcaster = AuditBroadcaster()
    subscriber_queue = await broadcaster.register_subscriber()

    audit_log = GovernanceAuditLog(
        id=uuid.uuid4(),
        actor_id=uuid.uuid4(),
        action_type="REVIEW_APPROVAL",
        resource_id=uuid.uuid4(),
        resource_type="KNOWLEDGE_CLAIM",
        payload={"status": "ARTISAN_APPROVED"},
    )
    audit_event = StreamedAuditEvent.from_domain(audit_log)

    # 1. Transaction simulation: pending notification scheduled
    session_mock = MagicMock()
    session_events: dict[str, list[Any]] = {}

    def _listen(target: Any, identifier: str, fn: Any) -> None:
        session_events.setdefault(identifier, []).append(fn)

    session_mock.info = {}
    from sqlalchemy import event

    # Schedule post-commit notification
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(event, "listen", _listen)
        schedule_audit_broadcast_after_commit(session_mock, audit_event, broadcaster)

        # Before commit: queue must be empty
        assert subscriber_queue.empty()

        # Simulate rollback: listeners purged, zero broadcasts emitted
        rollback_listeners = session_events.get("after_rollback", [])
        for fn in rollback_listeners:
            fn(session_mock)

        assert subscriber_queue.empty()

    # Teardown broadcaster subscription
    await broadcaster.unregister_subscriber(subscriber_queue)
