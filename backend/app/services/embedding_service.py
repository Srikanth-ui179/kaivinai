"""Vector Embedding and Retrieval Index Synchronization Service (Stage 19).

Fulfills Phase 5 Section 2, Phase 8 Evaluation, and Phase 14 Stage 19:
- Epistemic Priority: Only ARTISAN_APPROVED claims with is_current_approved_version = True
  and active, unrevoked consent enter the vector index.
- Candidate, rejected, or unconsented claims are strictly excluded.
- Ineligible claims that currently hold vector records are safely purged upon synchronization.
- Vector dimension integrity: Enforces exact configured dimensions (1024 or 1536) and finite values.
- Zero Vendor SDK Leakage: Consumes abstract EmbeddingProvider capability protocol.
- PostgreSQL + pgvector System of Record: Derived vector records stored in claim_embeddings_1024/1536.
"""

import logging
import math
import uuid

from app.adapters.interfaces import EmbeddingProvider
from app.domain.claims import ClaimStatus, KnowledgeClaim
from app.domain.consent import ConsentDeed
from app.domain.embeddings import (
    EmbeddingModel,
    EmbeddingSyncResult,
    IndexingEligibility,
    IndexingStatus,
)
from app.repositories.audit_repo import AuditRepository
from app.repositories.claim_repo import ClaimRepository
from app.repositories.consent_repo import ConsentRepository
from app.repositories.embedding_repo import EmbeddingRepository
from app.repositories.evidence_repo import EvidenceRepository

logger = logging.getLogger("kaivinai.services.embedding")

DEFAULT_EMBEDDING_MODEL_NAME = "mock-embedding-1024-v1"
DEFAULT_EMBEDDING_PROVIDER = "mock-internal"
DEFAULT_EMBEDDING_DIMENSION = 1024


class EmbeddingServiceError(Exception):
    """Base exception for vector embedding and index synchronization errors."""

    def __init__(self, message: str, details: dict[str, str] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details or {}


class EmbeddingValidationError(EmbeddingServiceError):
    """Raised when an embedding vector fails dimension or numeric validity checks."""

    pass


class EmbeddingProviderError(EmbeddingServiceError):
    """Raised when the underlying embedding capability adapter fails during execution."""

    pass


class EmbeddingService:
    """Orchestrates vector embedding generation and retrieval index synchronization."""

    def __init__(
        self,
        embedding_repo: EmbeddingRepository,
        claim_repo: ClaimRepository,
        consent_repo: ConsentRepository,
        evidence_repo: EvidenceRepository,
        embedding_provider: EmbeddingProvider,
        audit_repo: AuditRepository | None = None,
        default_model_name: str = DEFAULT_EMBEDDING_MODEL_NAME,
        default_dimension: int = DEFAULT_EMBEDDING_DIMENSION,
        default_provider: str = DEFAULT_EMBEDDING_PROVIDER,
    ) -> None:
        self._embedding_repo = embedding_repo
        self._claim_repo = claim_repo
        self._consent_repo = consent_repo
        self._evidence_repo = evidence_repo
        self._embedding_provider = embedding_provider
        self._audit_repo = audit_repo
        self._default_model_name = default_model_name
        self._default_dimension = default_dimension
        self._default_provider = default_provider

    async def get_or_ensure_default_model(self) -> EmbeddingModel:
        """Retrieve or register the canonical active embedding model."""
        return await self._embedding_repo.get_or_create_model(
            model_name=self._default_model_name,
            provider=self._default_provider,
            dimension=self._default_dimension,
            is_active=True,
        )

    async def _resolve_media_asset_consent(
        self,
        media_id: uuid.UUID,
        artisan_id: uuid.UUID,
    ) -> ConsentDeed | None:
        """Resolve governing consent deed for a supporting master media asset.

        Authoritative hierarchy:
        1. Media-specific deeds take precedence over artisan profile deeds.
        2. If a media-specific deed is revoked, returns that revoked deed to fail closed
           (an active artisan deed can NEVER override an explicitly revoked media deed).
        3. If no media-specific deed exists, falls back to artisan-level deeds.
        4. If artisan-level deed is missing or revoked, returns that deed (or None)
           to fail closed.
        """
        media_deeds = await self._consent_repo.list_deeds_for_media(media_id)
        if media_deeds:
            for d in media_deeds:
                if d.is_revoked or d.revoked_at is not None:
                    return d
            return media_deeds[0]

        artisan_deeds = await self._consent_repo.list_all_deeds_for_artisan(artisan_id)
        if not artisan_deeds:
            active_deeds = await self._consent_repo.list_active_deeds_for_artisan(artisan_id)
            if active_deeds:
                return active_deeds[0]
            return None

        for d in artisan_deeds:
            if d.is_revoked or d.revoked_at is not None:
                return d
        return artisan_deeds[0]

    async def check_claim_indexing_eligibility(self, claim: KnowledgeClaim) -> IndexingEligibility:
        """Evaluate canonical Stage 19 criteria for admitting a claim into the vector index.

        Mandatory criteria:
        1. Claim status must be ARTISAN_APPROVED.
        2. Claim must have an active current approved version (is_current_approved_version = True).
        3. Claim must have at least one evidence anchor bound.
        4. Every supporting master media asset and artisan must possess active, unrevoked
           consent authorizing allows_ai_processing = True under authoritative hierarchy.
        """
        reasons: list[str] = []

        # 1. Epistemic lifecycle status gate
        if claim.status != ClaimStatus.ARTISAN_APPROVED:
            reasons.append(
                f"Claim status '{claim.status.value}' is not ARTISAN_APPROVED. Candidates and drafts cannot be indexed."
            )

        # 2. Approved version existence gate
        approved_version = await self._claim_repo.get_current_approved_version(claim.lineage_id)
        if approved_version is None:
            reasons.append(
                "Claim does not possess an active approved version snapshot (is_current_approved_version = True)."
            )

        # 3. Grounding evidence anchor gate
        anchors = await self._evidence_repo.list_anchors_for_claim(claim.id)
        if not anchors:
            reasons.append(
                "Claim has zero evidence anchors. Groundless assertions cannot enter the retrieval index."
            )

        # 4. Authoritative media-specific and artisan consent gate
        media_ids = {a.master_media_id for a in anchors if a.master_media_id is not None}
        if media_ids:
            for mid in media_ids:
                deed = await self._resolve_media_asset_consent(mid, claim.artisan_id)
                if deed is None:
                    reasons.append(
                        f"Supporting media asset '{mid}' lacks an active, unrevoked ConsentDeed authorizing allows_ai_processing = True."
                    )
                elif deed.is_revoked or deed.revoked_at is not None:
                    reasons.append(
                        f"Supporting media asset '{mid}' consent deed has been revoked (fail closed)."
                    )
                elif not deed.allows_ai_processing:
                    reasons.append(
                        f"Supporting media asset '{mid}' consent deed does not authorize allows_ai_processing = True."
                    )
        else:
            claim_deeds = await self._consent_repo.list_deeds_for_claim(claim.id)
            if claim_deeds:
                deed = claim_deeds[0]
            else:
                artisan_deeds = await self._consent_repo.list_all_deeds_for_artisan(
                    claim.artisan_id
                )
                if not artisan_deeds:
                    artisan_deeds = await self._consent_repo.list_active_deeds_for_artisan(
                        claim.artisan_id
                    )
                deed = artisan_deeds[0] if artisan_deeds else None

            if deed is None:
                reasons.append(
                    "Artisan lacks an active, unrevoked ConsentDeed authorizing allows_ai_processing = True."
                )
            elif deed.is_revoked or deed.revoked_at is not None:
                reasons.append("Governing consent deed has been revoked (fail closed).")
            elif not deed.allows_ai_processing:
                reasons.append(
                    "Governing consent deed does not authorize allows_ai_processing = True."
                )

        # Verify any explicit claim-specific consent deeds are not revoked
        claim_deeds = await self._consent_repo.list_deeds_for_claim(claim.id)
        if claim_deeds and any(d.is_revoked or d.revoked_at is not None for d in claim_deeds):
            reasons.append("Claim-specific consent deed has been revoked (fail closed).")

        if reasons:
            return IndexingEligibility(is_eligible=False, reasons=reasons)
        return IndexingEligibility(is_eligible=True, reasons=[])

    async def sync_claim_embedding(
        self,
        claim_id: uuid.UUID,
        model_name: str | None = None,
    ) -> EmbeddingSyncResult:
        """Synchronize a single knowledge claim with its vector index representation.

        Idempotent:
        - If eligible: Generates vector, validates dimensions, and upserts into database.
        - If ineligible: Purges any existing vector representation from index to prevent stale searchability.
        """
        claim = await self._claim_repo.get_claim(claim_id)
        if claim is None:
            return EmbeddingSyncResult(
                claim_id=claim_id,
                status=IndexingStatus.INELIGIBLE,
                details=[f"Claim {claim_id} not found in database."],
            )

        # Resolve target model
        target_model_name = model_name or self._default_model_name
        model = await self._embedding_repo.get_model_by_name(target_model_name)
        if model is None:
            model = await self.get_or_ensure_default_model()

        # Check eligibility
        eligibility = await self.check_claim_indexing_eligibility(claim)
        if not eligibility.is_eligible:
            # Purge existing index representation so ineligible claims never remain indexed
            deleted_count = await self._embedding_repo.delete_claim_embeddings(claim.id, model.id)
            status = IndexingStatus.PURGED if deleted_count > 0 else IndexingStatus.INELIGIBLE
            logger.info(
                "Claim %s is ineligible for vector indexing (%s). Purged %d existing records.",
                claim.id,
                "; ".join(eligibility.reasons),
                deleted_count,
            )
            return EmbeddingSyncResult(
                claim_id=claim.id,
                status=status,
                model_id=model.id,
                dimension=model.dimension,
                details=eligibility.reasons,
            )

        # Retrieve approved version snapshot for embedding text
        approved_version = await self._claim_repo.get_current_approved_version(claim.lineage_id)
        if approved_version is None:
            return EmbeddingSyncResult(
                claim_id=claim.id,
                status=IndexingStatus.INELIGIBLE,
                details=["Missing current approved version during extraction."],
            )

        # Prepare text representation (bilingual concatenation if English normalized is present)
        text_to_embed = approved_version.assertion_snapshot.strip()
        if (
            claim.assertion_normalized_en
            and claim.assertion_normalized_en.strip()
            and claim.assertion_normalized_en.strip() != text_to_embed
        ):
            text_to_embed = f"{text_to_embed}\n{claim.assertion_normalized_en.strip()}"

        # Generate dense vector via abstract capability adapter
        try:
            vectors = await self._embedding_provider.embed_texts([text_to_embed])
        except Exception as exc:
            logger.error("Embedding provider failed for claim %s: %s", claim.id, exc, exc_info=True)
            raise EmbeddingProviderError(
                f"EmbeddingProvider failed to generate vector for claim {claim.id}: {exc}"
            ) from exc

        if not vectors or not vectors[0]:
            raise EmbeddingProviderError(
                f"EmbeddingProvider returned empty vector response for claim {claim.id}"
            )

        vector = [float(x) for x in vectors[0]]

        # Validate dimensions and values
        if len(vector) != model.dimension:
            raise EmbeddingValidationError(
                f"Vector dimension mismatch: provider returned {len(vector)} dims, model expects {model.dimension}."
            )

        for idx, val in enumerate(vector):
            if math.isnan(val) or math.isinf(val):
                raise EmbeddingValidationError(
                    f"Vector contains non-finite float at index {idx}: {val}"
                )

        # Verify unit normalization or normalize
        norm = math.sqrt(sum(x * x for x in vector))
        if norm == 0.0 or math.isnan(norm) or math.isinf(norm):
            raise EmbeddingValidationError("Vector has invalid zero or non-finite L2 norm.")

        # Unit-normalize to satisfy cosine distance metric invariant
        if abs(norm - 1.0) > 1e-4:
            vector = [x / norm for x in vector]

        # Upsert embedding into dimension-constrained table
        claim_emb = await self._embedding_repo.upsert_claim_embedding(
            claim_id=claim.id,
            model_id=model.id,
            dimension=model.dimension,
            embedding=vector,
        )

        logger.info(
            "Synchronized vector embedding for claim %s with model %s (%d dims).",
            claim.id,
            model.model_name,
            model.dimension,
        )

        return EmbeddingSyncResult(
            claim_id=claim.id,
            status=IndexingStatus.INDEXED,
            embedding_id=claim_emb.id,
            model_id=model.id,
            dimension=model.dimension,
            details=["Successfully synchronized embedding into vector index."],
        )

    async def purge_claim_embedding(
        self,
        claim_id: uuid.UUID,
        model_id: uuid.UUID | None = None,
    ) -> int:
        """Purge vector embeddings for a claim across all or specific models."""
        deleted_count = await self._embedding_repo.delete_claim_embeddings(claim_id, model_id)
        logger.info("Purged %d vector embeddings for claim %s.", deleted_count, claim_id)
        return deleted_count

    async def purge_artisan_embeddings(self, artisan_id: uuid.UUID) -> int:
        """Purge all vector embeddings for an artisan when consent is revoked."""
        deleted_count = await self._embedding_repo.delete_artisan_embeddings(artisan_id)
        logger.info(
            "Purged %d vector embeddings for artisan %s due to consent revocation.",
            deleted_count,
            artisan_id,
        )
        return deleted_count

    async def sync_all_eligible_claims(
        self,
        tradition_id: uuid.UUID | None = None,
        model_name: str | None = None,
        batch_size: int = 100,
    ) -> list[EmbeddingSyncResult]:
        """Batch-synchronize approved claims for a craft tradition or across all traditions."""
        results: list[EmbeddingSyncResult] = []
        offset = 0

        while True:
            claims = await self._claim_repo.list_candidate_claims(
                tradition_id=tradition_id,
                status=ClaimStatus.ARTISAN_APPROVED,
                limit=batch_size,
                offset=offset,
            )
            if not claims:
                break

            for claim in claims:
                res = await self.sync_claim_embedding(claim.id, model_name=model_name)
                results.append(res)

            offset += len(claims)

        return results
