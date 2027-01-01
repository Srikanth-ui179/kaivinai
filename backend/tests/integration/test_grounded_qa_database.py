"""Database-backed retrieval and grounded QA integration coverage.

Uses only the configured local PostgreSQL database. All fixture rows are rolled
back at the end of the test and no external generation or validation service is
called.
"""

import uuid
from collections.abc import AsyncGenerator

import pytest

from app.adapters.generation.mock import MockGroundedGenerationAdapter
from app.adapters.validation import MockGroundingValidatorAdapter
from app.db.session import check_database_health, dispose_engine, get_async_session
from app.domain.claims import ClaimStatus, ClaimType
from app.domain.consent import AccessScope
from app.domain.evidence import MediaType
from app.domain.retrieval import FusionStrategy, RetrievalQuery
from app.repositories import (
    ClaimRepository,
    ConsentRepository,
    CraftRepository,
    EmbeddingRepository,
    EvidenceRepository,
)
from app.services.evidence_service import EvidenceService
from app.services.grounded_qa_service import GroundedQAService
from app.services.policy_service import PolicyService
from app.services.retrieval_service import RetrievalService


@pytest.mark.asyncio
async def test_database_claim_is_retrieved_assembled_and_grounded() -> None:
    """Real persisted records flow through retrieval, evidence assembly, and QA."""
    if not await check_database_health():
        pytest.skip("Local PostgreSQL is offline; skipping database-backed grounded QA test.")

    async for session in get_async_session():
        # Keep the outer session transaction uncommitted; session.rollback below
        # ensures the integration fixture never persists local test records.
        async with session.begin_nested():
            craft_repo = CraftRepository(session)
            claim_repo = ClaimRepository(session)
            consent_repo = ConsentRepository(session)
            evidence_repo = EvidenceRepository(session)
            policy_service = PolicyService(
                consent_repo=consent_repo,
                claim_repo=claim_repo,
                craft_repo=craft_repo,
            )

            suffix = uuid.uuid4().hex
            marker = f"kaivinai database grounding marker {suffix}"
            tradition = await craft_repo.create_tradition(
                name=f"Grounding integration {suffix}", code=f"GROUND_{suffix[:12]}"
            )
            artisan = await craft_repo.create_artisan(
                tradition_id=tradition.id,
                full_name=f"Integration artisan {suffix}",
            )
            lineage = await claim_repo.create_lineage(
                tradition_id=tradition.id,
                created_by_artisan_id=artisan.id,
                topic_code=f"grounding-{suffix}",
            )
            claim = await claim_repo.create_claim(
                lineage_id=lineage.id,
                artisan_id=artisan.id,
                tradition_id=tradition.id,
                claim_type=ClaimType.TECHNIQUE,
                assertion_original=f"{marker}: apply indigo dye after washing the cotton cloth",
                assertion_normalized_en=(
                    f"{marker}: apply indigo dye after washing the cotton cloth"
                ),
                status=ClaimStatus.ARTISAN_APPROVED,
            )
            await claim_repo.create_version(
                claim_id=claim.id,
                lineage_id=lineage.id,
                version_number=1,
                assertion_snapshot=claim.assertion_original,
                is_latest_version=True,
                is_current_approved_version=True,
            )
            media = await evidence_repo.create_master_media(
                artisan_id=artisan.id,
                tradition_id=tradition.id,
                sha256_checksum=suffix[:32] + "0" * 32,
                s3_key=f"integration-test/{suffix}.mp4",
                filename="integration-test.mp4",
                mime_type="video/mp4",
                file_size_bytes=1,
                media_type=MediaType.VIDEO,
                duration_ms=5000,
            )
            segment = await evidence_repo.create_segment(
                master_media_id=media.id,
                start_ms=0,
                end_ms=5000,
                segment_label="grounding test",
            )
            transcript = await evidence_repo.create_transcript(
                master_media_id=media.id,
                media_segment_id=segment.id,
                start_ms=0,
                end_ms=5000,
                text_vernacular="சோதனை பதிவு",
                text_english="Apply indigo dye after washing the cotton cloth",
                language_code="eng",
                is_verified=True,
            )
            await evidence_repo.create_evidence_anchor(
                claim_id=claim.id,
                master_media_id=media.id,
                media_segment_id=segment.id,
                transcript_id=transcript.id,
                confidence_score=1.0,
            )
            await consent_repo.create_deed(
                artisan_id=artisan.id,
                media_asset_id=media.id,
                access_scope=AccessScope.PUBLIC,
                allows_ai_processing=True,
            )

            retrieval = RetrievalService(
                claim_repo=claim_repo,
                embedding_repo=EmbeddingRepository(
                    session
                ),  # dense retrieval disabled via LEXICAL_ONLY
                consent_repo=consent_repo,
                evidence_repo=evidence_repo,
                policy_service=policy_service,
            )
            result = await retrieval.retrieve_candidates(
                RetrievalQuery(
                    query_text=marker,
                    tradition_id=tradition.id,
                    fusion_strategy=FusionStrategy.LEXICAL_ONLY,
                    top_k=5,
                )
            )
            assert [candidate.claim_id for candidate in result.candidates] == [claim.id]

            evidence_service = EvidenceService(
                claim_repo=claim_repo,
                evidence_repo=evidence_repo,
                consent_repo=consent_repo,
                policy_service=policy_service,
                craft_repo=craft_repo,
            )
            bundle = await evidence_service.assemble_evidence_bundle(
                retrieval_result=result,
                craft_scope=str(tradition.id),
            )
            assert len(bundle.claims) == 1
            assert bundle.claims[0]["claim_id"] == str(claim.id)
            assert len(bundle.evidence_anchors) == 1
            assert bundle.evidence_anchors[0]["transcript_excerpt"] == transcript.text_vernacular
            assert bundle.usage_rights[0]["allows_ai_processing"] is True

            qa_service = GroundedQAService(
                generation_provider=MockGroundedGenerationAdapter(),
                validation_provider=MockGroundingValidatorAdapter(),
                policy_service=policy_service,
            )
            answer = await qa_service.synthesize_and_validate(
                evidence_bundle=bundle,
                query=marker,
                target_language="eng",
            )

            assert answer.status.value == "FULLY_GROUNDED"
            assert marker in answer.answer_text
            assert len(answer.citations) == 1
            assert answer.citations[0].claim_id == str(claim.id)
            assert answer.citations[0].evidence_ref == bundle.evidence_anchors[0]["evidence_ref"]
            assert answer.validation_report.is_grounded is True
            assert answer.validation_report.verdict.value == "PASSED"
        # Roll back all fixture rows, including the savepoint released above.
        await session.rollback()
        break


@pytest.fixture(autouse=True)
async def dispose_database_engine() -> AsyncGenerator[None, None]:
    """Avoid retaining the integration-test connection pool between tests."""
    yield
    await dispose_engine()
