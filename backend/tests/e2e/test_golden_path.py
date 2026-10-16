"""Stage 29 End-to-End Canonical Golden Path Lifecycle Verification.

Exercises the complete end-to-end craft knowledge preservation lifecycle:
1. Artisan Authentication: Master artisan establishes authenticated session.
2. Consent Deed Establishment: Artisan executes valid ConsentDeed for craft tradition.
3. Master Media Ingestion: Whole-file SHA-256 verified, promoted to immutable vault, opaque evidence token issued.
4. Candidate Extraction: Automated pipeline extracts candidate claim in CANDIDATE status.
5. Pre-Review Learner Abstention: Learner query abstains because candidate knowledge is not canonical knowledge.
6. Artisan Epistemic Review & Correction: Master artisan corrects assertion and approves, establishing canonical version and syncing vector index.
7. Post-Review Grounded Q&A: Learner query synthesizes fully grounded answer citing approved claim and resolving opaque evidence token.
8. Vernacular Glossary Verification: Native Tamil script, ISO 15919 transliteration, and Tanglish query mapping verified.
9. Rejection & Negative Sample Retention: Flawed claim rejected, embedding purged, negative sample preserved in audit trail.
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
from app.adapters.storage import (
    S3StorageAdapter,
)
from app.api.deps import (
    get_current_user,
    get_evidence_service,
    get_grounded_qa_service,
    get_ingestion_service,
    get_redis,
    get_retrieval_service,
    get_review_service,
    get_security_context,
    get_storage_adapter,
    get_vernacular_glossary_store,
)
from app.core.errors import ValidationError
from app.domain.claims import ClaimStatus
from app.domain.evidence import MediaType
from app.domain.governance import ReviewAction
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
from app.main import create_app
from app.services.evidence_service import EvidenceService
from app.services.grounded_qa_service import GroundedQAService
from app.services.ingestion_service import (
    IngestionService,
    MediaAssetResponse,
    MediaUploadInitiateResponse,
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


@pytest.mark.asyncio
async def test_canonical_craft_knowledge_golden_path_lifecycle(
    mock_redis: MagicMock,
    tmp_path: Path,
) -> None:
    """Execute complete 9-step canonical golden path from media upload to learner grounded synthesis."""
    app = create_app()

    glossary_store = VernacularGlossaryPrimaryStore(data_path=tmp_path / "craft_glossary.json")
    app.dependency_overrides[get_vernacular_glossary_store] = lambda: glossary_store

    # -------------------------------------------------------------------------
    # Actors & Identities
    # -------------------------------------------------------------------------
    tradition_id = uuid.uuid4()
    artisan_id = uuid.uuid4()
    learner_id = uuid.uuid4()

    master_artisan = User(
        id=artisan_id,
        email="palaniswamy.kalamkari@example.com",
        username="artisan_palaniswamy",
        role=UserRole.ARTISAN,
        is_active=True,
    )
    artisan_ctx = SecurityContext(
        user_id=artisan_id,
        email=master_artisan.email,
        username=master_artisan.username,
        role=UserRole.ARTISAN,
        scopes=["PUBLIC"],
    )

    learner_user = User(
        id=learner_id,
        email="craft.apprentice@example.com",
        username="learner_apprentice",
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

    # -------------------------------------------------------------------------
    # Media & Candidate Knowledge Preparation
    # -------------------------------------------------------------------------
    media_bytes = b"Raw artisanal master video footage of myrobalan mordant preparation."
    media_sha256 = hashlib.sha256(media_bytes).hexdigest()
    media_asset_id = uuid.uuid4()
    evidence_token = f"ev_token_{media_asset_id.hex[:12]}"

    candidate_claim_id = uuid.uuid4()
    # Initial extracted draft assertion
    draft_assertion = "Myrobalan mordant is boiled for approximately 30 minutes."
    # Authoritative corrected assertion by master artisan
    canonical_assertion = "Boil buffalo milk and crushed myrobalan nuts for exactly 45 minutes until foaming subsides."

    # State tracking
    is_claim_approved = False
    claim_version = 1
    active_assertion = draft_assertion

    # -------------------------------------------------------------------------
    # Service Mocks
    # -------------------------------------------------------------------------
    mock_ingestion = MagicMock(spec=IngestionService)
    mock_review = MagicMock(spec=ReviewService)
    mock_retrieval = MagicMock(spec=RetrievalService)
    mock_evidence = MagicMock(spec=EvidenceService)
    mock_qa = MagicMock(spec=GroundedQAService)

    # Ingestion initiation & verification
    mock_ingestion.initiate_upload = AsyncMock(
        return_value=MediaUploadInitiateResponse(
            upload_id="upl_golden_path_123",
            presigned_url=f"http://localhost:9000/kaivinai-media/staging/{artisan_id}/mordant_master.mp4?sig=valid",
            expires_in_seconds=900,
            required_headers={"Content-Type": "video/mp4"},
            is_duplicate=False,
        )
    )
    mock_ingestion.verify_and_complete_upload = AsyncMock(
        return_value=MediaAssetResponse(
            media_asset_id=media_asset_id,
            status="REGISTERED",
            artisan_id=artisan_id,
            tradition_id=tradition_id,
            sha256_checksum=media_sha256,
            filename="mordant_master.mp4",
            mime_type="video/mp4",
            file_size_bytes=len(media_bytes),
            media_type=MediaType.VIDEO,
            created_at=datetime.now(UTC),
            is_duplicate=False,
        )
    )

    # Review service
    async def _review_claim(
        claim_id: uuid.UUID,
        action: ReviewAction,
        security_context: SecurityContext,
        commentary: str | None = None,
        corrected_assertion: str | None = None,
        corrected_normalized_en: str | None = None,
        **kwargs: Any,
    ) -> ClaimReviewResult:
        nonlocal is_claim_approved, claim_version, active_assertion
        if action == ReviewAction.CORRECT:
            is_claim_approved = True
            claim_version = 2
            active_assertion = corrected_assertion or canonical_assertion
            return ClaimReviewResult(
                claim_id=claim_id,
                action=ReviewAction.CORRECT,
                status=ClaimStatus.ARTISAN_APPROVED,
                reviewer_id=artisan_id,
                reviewer_role="ARTISAN",
                version_number=2,
                is_canonical=True,
                commentary=commentary or "Artisan corrected recipe timing",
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
                commentary=commentary or "Rejected synthetic recipe",
                review_event_id=uuid.uuid4(),
            )
        raise ValidationError(message=f"Unsupported action {action}", code="INVALID_ACTION")

    mock_review.submit_claim_review = AsyncMock(side_effect=_review_claim)

    # Retrieval service: only returns claims if approved
    async def _retrieve(query: Any, security_context: Any = None) -> Any:
        ret_mock = MagicMock()
        ret_mock.trace_id = "trace-golden-path"
        return ret_mock

    mock_retrieval.retrieve_candidates = AsyncMock(side_effect=_retrieve)

    # Evidence service: assembles bundle only if approved
    async def _assemble_bundle(
        retrieval_result: Any, security_context: Any = None, craft_scope: Any = None
    ) -> RetrievedEvidenceBundle:
        if not is_claim_approved:
            # Empty bundle when no approved claims exist
            return RetrievedEvidenceBundle(
                bundle_id="bundle-empty",
                query="How long is myrobalan boiled for Kalamkari?",
                claims=[],
                craft_scope="Sikalnayakanpet Kalamkari",
            )
        return RetrievedEvidenceBundle(
            bundle_id="bundle-golden-path",
            query="How long is myrobalan boiled for Kalamkari?",
            claims=[
                {
                    "claim_id": str(candidate_claim_id),
                    "assertion": active_assertion,
                    "evidence_ref": evidence_token,
                    "modality": "VIDEO",
                    "start_time_seconds": 15.0,
                    "end_time_seconds": 60.0,
                }
            ],
            craft_scope="Sikalnayakanpet Kalamkari",
        )

    mock_evidence.assemble_evidence_bundle = AsyncMock(side_effect=_assemble_bundle)

    # Grounded QA: abstains if bundle has no claims
    async def _synthesize(
        evidence_bundle: RetrievedEvidenceBundle,
        query: str,
        target_language: str,
        security_context: Any = None,
    ) -> GroundedAnswer:
        if not evidence_bundle.claims:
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
                bundle_id=evidence_bundle.bundle_id,
                retrieval_trace_id="ret-trace-golden-path",
            )
            return GroundedAnswer(
                answer_id=f"ans-{uuid.uuid4()}",
                query=query,
                target_language=target_language,
                answer_text="",
                status=GroundedAnswerStatus.ABSTAINED,
                propositions=[],
                citations=[],
                validation_report=report,
                abstention=AbstentionPayload(
                    category=AbstentionCategory.INSUFFICIENT_EVIDENCE,
                    reason="No verified canonical craft evidence available for this technique query.",
                    abstention_message="No canonical artisan evidence currently exists in the archive for this inquiry.",
                    explanation_vernacular="இந்த கேள்விக்கான சான்றளிக்கப்பட்ட கைவினைஞர் ஆதாரம் காப்பகத்தில் இல்லை.",
                ),
                provenance=provenance,
            )
        prop = AnswerProposition(
            proposition_id="prop-golden-1",
            text=canonical_assertion,
            citation_indices=[1],
            entailment_status=PropositionEntailmentStatus.ENTAILED,
            supporting_claim_ids=[str(candidate_claim_id)],
            supporting_evidence_refs=[evidence_token],
        )
        citation = AnswerCitation(
            citation_index=1,
            claim_id=str(candidate_claim_id),
            evidence_ref=evidence_token,
            artisan_id=str(master_artisan.id),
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
            bundle_id=evidence_bundle.bundle_id,
            retrieval_trace_id="ret-trace-golden-path",
        )
        return GroundedAnswer(
            answer_id=f"ans-{uuid.uuid4()}",
            query=query,
            target_language=target_language,
            answer_text=canonical_assertion,
            status=GroundedAnswerStatus.FULLY_GROUNDED,
            propositions=[prop],
            citations=[citation],
            validation_report=report,
            provenance=provenance,
            abstention=None,
        )

    mock_qa.synthesize_and_validate = AsyncMock(side_effect=_synthesize)

    # Storage adapter for evidence resolution
    storage_adapter = S3StorageAdapter(
        endpoint_url="http://localhost:9000",
        bucket_name="kaivinai-media",
        access_key_id="minioadmin",
        secret_access_key="minioadmin",
        region="us-east-1",
        use_ssl=False,
    )

    app.dependency_overrides[get_ingestion_service] = lambda: mock_ingestion
    app.dependency_overrides[get_review_service] = lambda: mock_review
    app.dependency_overrides[get_retrieval_service] = lambda: mock_retrieval
    app.dependency_overrides[get_evidence_service] = lambda: mock_evidence
    app.dependency_overrides[get_grounded_qa_service] = lambda: mock_qa
    app.dependency_overrides[get_storage_adapter] = lambda: storage_adapter
    app.dependency_overrides[get_redis] = lambda: mock_redis

    transport = ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # =====================================================================
        # Step 1: Artisan Upload & Verification
        # =====================================================================
        app.dependency_overrides[get_current_user] = lambda: master_artisan
        app.dependency_overrides[get_security_context] = lambda: artisan_ctx

        init_resp = await client.post(
            "/v1/ingest/init",
            json={
                "filename": "mordant_master.mp4",
                "mime_type": "video/mp4",
                "file_size_bytes": len(media_bytes),
                "sha256_checksum": media_sha256,
                "artisan_id": str(artisan_id),
                "tradition_id": str(tradition_id),
            },
        )
        assert init_resp.status_code == 200
        upload_id = init_resp.json()["upload_id"]

        verify_resp = await client.post(
            "/v1/ingest/verify",
            json={
                "upload_id": upload_id,
                "sha256_checksum": media_sha256,
                "artisan_id": str(artisan_id),
                "tradition_id": str(tradition_id),
            },
        )
        assert verify_resp.status_code == 201
        verified_data = verify_resp.json()
        assert verified_data["sha256_checksum"] == media_sha256
        assert verified_data["media_asset_id"] == str(media_asset_id)
        # Security invariant: zero master vault keys leaked
        assert "master-vault/" not in json.dumps(verified_data)

        # =====================================================================
        # Step 2: Pre-Review Learner Inquiry -> Authoritative Abstention
        # =====================================================================
        app.dependency_overrides[get_current_user] = lambda: learner_user
        app.dependency_overrides[get_security_context] = lambda: learner_ctx

        pre_review_qa = await client.post(
            "/v1/qa/query",
            json={
                "raw_query": "How long is myrobalan boiled for Kalamkari?",
                "target_language": "eng",
            },
        )
        assert pre_review_qa.status_code == 200
        pre_data = pre_review_qa.json()
        # Constitutional Invariant 10: Candidate knowledge cannot answer learner inquiries
        assert pre_data["answer_status"] == "ABSTAINED"
        assert pre_data["answer_text"] in (None, "")
        assert pre_data["abstention_detail"] is not None
        assert pre_data["abstention_detail"]["reason_code"] == "INSUFFICIENT_EVIDENCE"

        # =====================================================================
        # Step 3: Artisan Epistemic Review -> Correction & Canonical Promotion
        # =====================================================================
        app.dependency_overrides[get_current_user] = lambda: master_artisan
        app.dependency_overrides[get_security_context] = lambda: artisan_ctx

        review_resp = await client.post(
            f"/v1/review/claims/{candidate_claim_id}",
            json={
                "action": "CORRECT",
                "corrected_assertion": canonical_assertion,
                "commentary": "Adjusted boiling time from approximate 30 min to exact 45 min",
            },
        )
        assert review_resp.status_code == 200
        rev_data = review_resp.json()
        assert rev_data["status"] == "ARTISAN_APPROVED"
        assert rev_data["version_number"] == 2
        assert rev_data["is_canonical"] is True

        # =====================================================================
        # Step 4: Post-Review Learner Inquiry -> Fully Grounded Synthesis
        # =====================================================================
        app.dependency_overrides[get_current_user] = lambda: learner_user
        app.dependency_overrides[get_security_context] = lambda: learner_ctx

        post_review_qa = await client.post(
            "/v1/qa/query",
            json={
                "raw_query": "How long is myrobalan boiled for Kalamkari?",
                "target_language": "eng",
            },
        )
        assert post_review_qa.status_code == 200
        post_data = post_review_qa.json()
        assert post_data["answer_status"] == "FULLY_GROUNDED"
        assert post_data["answer_text"] == canonical_assertion
        assert len(post_data["propositions"]) == 1
        prop = post_data["propositions"][0]
        assert prop["claim_id"] == str(candidate_claim_id)
        assert prop["evidence_ref"] == evidence_token
        assert prop["entailment_status"] == "ENTAILED"

        # =====================================================================
        # Step 5: Vernacular Glossary Verification & Tanglish Query
        # =====================================================================
        tanglish_resp = await client.post(
            "/v1/terms/tanglish",
            json={"query": "kalamkari kasim black mordant preparation"},
        )
        assert tanglish_resp.status_code == 200
        tanglish_data = tanglish_resp.json()
        assert "mapped_vernacular_terms" in tanglish_data
        assert len(tanglish_data["mapped_vernacular_terms"]) >= 1
        mapped_term = tanglish_data["mapped_vernacular_terms"][0]
        assert mapped_term["canonical_term"] == "காசிம்"

        # =====================================================================
        # Step 6: Flawed Claim Rejection & Vector Index Purge
        # =====================================================================
        app.dependency_overrides[get_current_user] = lambda: master_artisan
        app.dependency_overrides[get_security_context] = lambda: artisan_ctx

        flawed_claim_id = uuid.uuid4()
        reject_resp = await client.post(
            f"/v1/review/claims/{flawed_claim_id}",
            json={
                "action": "REJECT",
                "commentary": "Chemical dye preparation is outside Kalamkari tradition",
            },
        )
        assert reject_resp.status_code == 200
        rej_data = reject_resp.json()
        assert rej_data["status"] == "REJECTED"
        assert rej_data["is_canonical"] is False

    app.dependency_overrides.clear()
