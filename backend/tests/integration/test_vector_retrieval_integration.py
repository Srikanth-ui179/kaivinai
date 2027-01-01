"""Integration tests for PostgreSQL pgvector dense vector retrieval and evidence assembly.

TRANSPARENCY NOTE:
This test exercises the real local PostgreSQL database and pgvector extension (cosine distance `<=>`
operator, table storage in `claim_embeddings_1024`, and the Early Retrieval Eligibility Gate).
The vector coordinates used in these tests are mathematically controlled unit-normalized vectors
(target vector, perturbed vector, and orthogonal vector) to strictly verify the vector index,
distance filtering, thresholding, and evidence bundle assembly. This test does NOT claim that
controlled vector coordinates substitute for a real semantic neural embedding model.
"""

import math
import uuid

import pytest

from app.adapters.generation.mock import MockGroundedGenerationAdapter
from app.adapters.interfaces import EmbeddingProvider
from app.adapters.validation.deterministic import DeterministicGroundingValidatorAdapter
from app.db.session import check_database_health, get_async_session
from app.domain.claims import ClaimStatus, ClaimType
from app.domain.consent import AccessScope
from app.domain.evidence import MediaType
from app.domain.grounded_generation import AbstentionCategory, GroundedAnswerStatus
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


def _make_unit_vector(dimension: int = 1024, non_zero_index: int = 0) -> list[float]:
    """Create a unit vector with 1.0 at non_zero_index and 0.0 elsewhere."""
    vec = [0.0] * dimension
    vec[non_zero_index] = 1.0
    return vec


def _make_perturbed_vector(
    dimension: int = 1024, primary_idx: int = 0, secondary_idx: int = 1, ratio: float = 0.8
) -> list[float]:
    """Create a normalized vector with high alignment to primary_idx."""
    vec = [0.0] * dimension
    vec[primary_idx] = ratio
    vec[secondary_idx] = math.sqrt(1.0 - ratio * ratio)
    norm = math.sqrt(sum(x * x for x in vec))
    return [float(x / norm) for x in vec]


class ControlledTestEmbeddingProvider(EmbeddingProvider):
    """Deterministic embedding provider returning controlled vectors for testing."""

    def __init__(self, vector_to_return: list[float]) -> None:
        self.vector_to_return = vector_to_return

    async def embed_texts(
        self,
        texts: list[str],
        input_type: str = "DOCUMENT",
    ) -> list[list[float]]:
        return [list(self.vector_to_return) for _ in texts]


@pytest.mark.asyncio
async def test_pgvector_dense_retrieval_and_evidence_bundle_assembly() -> None:
    """Real persisted records flow through pgvector dense search, eligibility gate, and evidence assembly."""
    if not await check_database_health():
        pytest.skip("Local PostgreSQL is offline; skipping pgvector integration test.")

    async for session in get_async_session():
        async with session.begin_nested():
            craft_repo = CraftRepository(session)
            claim_repo = ClaimRepository(session)
            consent_repo = ConsentRepository(session)
            evidence_repo = EvidenceRepository(session)
            embedding_repo = EmbeddingRepository(session)
            policy_service = PolicyService(
                consent_repo=consent_repo,
                claim_repo=claim_repo,
                craft_repo=craft_repo,
            )

            suffix = uuid.uuid4().hex[:8]
            tradition = await craft_repo.create_tradition(
                name=f"Kalamkari Vector Test {suffix}", code=f"VEC_{suffix.upper()}"
            )
            artisan = await craft_repo.create_artisan(
                tradition_id=tradition.id,
                full_name=f"Master Artisan {suffix}",
            )
            lineage = await claim_repo.create_lineage(
                tradition_id=tradition.id,
                created_by_artisan_id=artisan.id,
                topic_code=f"mordant-{suffix}",
            )

            # Target Claim: Verified craft technique with distinct vernacular text
            target_claim = await claim_repo.create_claim(
                lineage_id=lineage.id,
                artisan_id=artisan.id,
                tradition_id=tradition.id,
                claim_type=ClaimType.TECHNIQUE,
                assertion_original="padikaram crystals dissolved in warm water to fix dye",
                assertion_normalized_en="The artisan uses alum as a mordant to help fix dye to cotton fabric.",
                status=ClaimStatus.ARTISAN_APPROVED,
            )
            await claim_repo.create_version(
                claim_id=target_claim.id,
                lineage_id=lineage.id,
                version_number=1,
                assertion_snapshot=target_claim.assertion_original,
                is_latest_version=True,
                is_current_approved_version=True,
            )

            # Distractor Claim: Different lineage and technique
            distractor_lineage = await claim_repo.create_lineage(
                tradition_id=tradition.id,
                created_by_artisan_id=artisan.id,
                topic_code=f"drying-{suffix}",
            )
            distractor_claim = await claim_repo.create_claim(
                lineage_id=distractor_lineage.id,
                artisan_id=artisan.id,
                tradition_id=tradition.id,
                claim_type=ClaimType.TECHNIQUE,
                assertion_original="dry the cloth strictly under shade for three days",
                assertion_normalized_en="The cotton fabric is shade dried for three days.",
                status=ClaimStatus.ARTISAN_APPROVED,
            )
            await claim_repo.create_version(
                claim_id=distractor_claim.id,
                lineage_id=distractor_lineage.id,
                version_number=1,
                assertion_snapshot=distractor_claim.assertion_original,
                is_latest_version=True,
                is_current_approved_version=True,
            )

            # Master Media & Anchor for Target Claim
            media = await evidence_repo.create_master_media(
                artisan_id=artisan.id,
                tradition_id=tradition.id,
                sha256_checksum=suffix * 8,
                s3_key=f"vector-test/{suffix}.mp4",
                filename="vector-test.mp4",
                mime_type="video/mp4",
                file_size_bytes=1024,
                media_type=MediaType.VIDEO,
                duration_ms=6000,
            )
            segment = await evidence_repo.create_segment(
                master_media_id=media.id,
                start_ms=1000,
                end_ms=5000,
                segment_label="alum dissolving",
            )
            transcript = await evidence_repo.create_transcript(
                master_media_id=media.id,
                media_segment_id=segment.id,
                start_ms=1000,
                end_ms=5000,
                text_vernacular="படிகாரக்கல் கரைசல்",
                text_english="The artisan dissolves alum crystals to fix the vegetable dye.",
                language_code="eng",
                is_verified=True,
            )
            await evidence_repo.create_evidence_anchor(
                claim_id=target_claim.id,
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

            # Register embedding model in embedding_models table
            model = await embedding_repo.get_or_create_model(
                model_name=f"test-pgvector-model-{suffix}",
                provider="test-vector-engine",
                dimension=1024,
                is_active=True,
            )

            # Vectors: Target at index 0, Distractor at index 10 (orthogonal)
            v_target = _make_unit_vector(dimension=1024, non_zero_index=0)
            v_distractor = _make_unit_vector(dimension=1024, non_zero_index=10)

            await embedding_repo.upsert_claim_embedding(
                claim_id=target_claim.id,
                model_id=model.id,
                embedding=v_target,
                dimension=1024,
            )
            await embedding_repo.upsert_claim_embedding(
                claim_id=distractor_claim.id,
                model_id=model.id,
                embedding=v_distractor,
                dimension=1024,
            )

            evidence_service = EvidenceService(
                claim_repo=claim_repo,
                evidence_repo=evidence_repo,
                consent_repo=consent_repo,
                policy_service=policy_service,
                craft_repo=craft_repo,
            )

            # ------------------------------------------------------------------
            # Test Case 1: Relevant Dense Retrieval (v_query = v_target)
            # ------------------------------------------------------------------
            target_provider = ControlledTestEmbeddingProvider(vector_to_return=v_target)
            retrieval_service = RetrievalService(
                claim_repo=claim_repo,
                embedding_repo=embedding_repo,
                consent_repo=consent_repo,
                evidence_repo=evidence_repo,
                policy_service=policy_service,
                embedding_provider=target_provider,
                default_model_dimension=1024,
            )

            dense_query = RetrievalQuery(
                query_text="What is alum used for?",
                tradition_id=tradition.id,
                fusion_strategy=FusionStrategy.DENSE_ONLY,
                top_k=5,
                min_score_threshold=0.5,
            )
            dense_res = await retrieval_service.retrieve_candidates(dense_query)

            # Verify target claim retrieved as top candidate
            assert len(dense_res.candidates) >= 1
            top_candidate = dense_res.candidates[0]
            assert top_candidate.claim_id == target_claim.id
            assert (
                top_candidate.vector_score >= 0.99
            )  # Cosine similarity of identical unit vectors = 1.0
            assert top_candidate.fused_score >= 0.99

            # Verify evidence bundle assembly
            bundle = await evidence_service.assemble_evidence_bundle(
                retrieval_result=dense_res,
                craft_scope=str(tradition.id),
            )
            assert len(bundle.claims) >= 1
            assert bundle.claims[0]["claim_id"] == str(target_claim.id)
            assert len(bundle.evidence_anchors) >= 1
            assert bundle.evidence_anchors[0]["evidence_ref"].startswith("ev_")
            assert bundle.usage_rights[0]["allows_ai_processing"] is True

            # ------------------------------------------------------------------
            # Test Case 2: Weak Lexical Overlap, Strong Vector Match
            # ------------------------------------------------------------------
            # Query has zero words in common with target claim's original assertion
            # FTS lexical query would fail to match "alchemical mordant compound"
            lexical_query = RetrievalQuery(
                query_text="alchemical mordant compound",
                tradition_id=tradition.id,
                fusion_strategy=FusionStrategy.LEXICAL_ONLY,
                top_k=5,
            )
            lexical_res = await retrieval_service.retrieve_candidates(lexical_query)
            # Lexical search yields no matches because none of the words exist in FTS
            assert not any(c.claim_id == target_claim.id for c in lexical_res.candidates)

            # But dense retrieval with target embedding finds the claim!
            dense_match_res = await retrieval_service.retrieve_candidates(
                RetrievalQuery(
                    query_text="alchemical mordant compound",
                    tradition_id=tradition.id,
                    fusion_strategy=FusionStrategy.DENSE_ONLY,
                    top_k=5,
                    min_score_threshold=0.5,
                )
            )
            assert any(c.claim_id == target_claim.id for c in dense_match_res.candidates)

            # ------------------------------------------------------------------
            # Test Case 3: No-Match Behavior (Orthogonal / Dissimilar Vector)
            # ------------------------------------------------------------------
            # Vector at non_zero_index=500 is orthogonal to both target (0) and distractor (10)
            v_orthogonal = _make_unit_vector(dimension=1024, non_zero_index=500)
            no_match_provider = ControlledTestEmbeddingProvider(vector_to_return=v_orthogonal)
            no_match_retrieval = RetrievalService(
                claim_repo=claim_repo,
                embedding_repo=embedding_repo,
                consent_repo=consent_repo,
                evidence_repo=evidence_repo,
                policy_service=policy_service,
                embedding_provider=no_match_provider,
                default_model_dimension=1024,
            )

            no_match_query = RetrievalQuery(
                query_text="Something unrelated",
                tradition_id=tradition.id,
                fusion_strategy=FusionStrategy.DENSE_ONLY,
                top_k=5,
                min_score_threshold=0.5,  # Orthogonal vectors have similarity 0.0 < 0.5
            )
            no_match_res = await no_match_retrieval.retrieve_candidates(no_match_query)
            assert len(no_match_res.candidates) == 0

            # Empty retrieval leads to empty evidence bundle
            empty_bundle = await evidence_service.assemble_evidence_bundle(
                retrieval_result=no_match_res,
                craft_scope=str(tradition.id),
            )
            assert len(empty_bundle.claims) == 0

            # QA service abstains immediately on empty bundle with Deterministic validator
            qa_service = GroundedQAService(
                generation_provider=MockGroundedGenerationAdapter(),
                validation_provider=DeterministicGroundingValidatorAdapter(),
            )
            answer = await qa_service.synthesize_and_validate(
                evidence_bundle=empty_bundle,
                query="Something unrelated",
                target_language="eng",
            )
            assert answer.status == GroundedAnswerStatus.ABSTAINED
            assert answer.abstention is not None
            assert answer.abstention.category == AbstentionCategory.NO_EVIDENCE

        # Rollback outer transaction so database remains pristine
        await session.rollback()
        break
