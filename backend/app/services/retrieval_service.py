"""Hybrid Retrieval Engine Service (Stage 20).

Fulfills Phase 5 Retrieval Architecture and Phase 14 Stage 20:
- Coordinates lexical search (PostgreSQL FTS) and semantic vector search (pgvector).
- Enforces the Phase 5 Early Retrieval Eligibility Gate:
  1. claim.status == ClaimStatus.ARTISAN_APPROVED
  2. is_current_approved_version == True
  3. active unrevoked consent deed (revoked_at IS NULL)
  4. consent.access_scope authorized in caller_scopes
  5. valid evidence anchor in claim_evidence_anchors
- Purges ineligible, revoked, superseded, or draft claims before candidate ranking.
- Supported Candidate Fusion Strategies:
  - RRF: Reciprocal Rank Fusion with configurable constant k (default 60).
  - LINEAR: Convex/normalized score combination.
  - DENSE_ONLY: Pure vector semantic search.
  - LEXICAL_ONLY: Pure PostgreSQL full-text search.
- Deterministic candidate ordering with tie-breaking: (fused_score DESC, claim_id ASC).
- Optional cross-encoder reranking via RerankerProvider.
- Strict Stage 20 boundary: Returns ScoredClaimCandidate results; does NOT assemble
  evidence bundles or generate answers (strictly reserved for Stage 21/22).
"""

import logging
import math
import uuid

from app.adapters.interfaces import EmbeddingProvider, RerankerProvider
from app.domain.claims import ClaimStatus, KnowledgeClaim
from app.domain.consent import ConsentDeed
from app.domain.identity import SecurityContext
from app.domain.retrieval import (
    FusionStrategy,
    RetrievalQuery,
    RetrievalResult,
    ScoredClaimCandidate,
)
from app.repositories.claim_repo import ClaimRepository
from app.repositories.consent_repo import ConsentRepository
from app.repositories.embedding_repo import EmbeddingRepository
from app.repositories.evidence_repo import EvidenceRepository
from app.services.policy_service import PolicyService

logger = logging.getLogger(__name__)


class RetrievalService:
    """Authoritative service for hybrid lexical and vector candidate retrieval."""

    def __init__(
        self,
        claim_repo: ClaimRepository,
        embedding_repo: EmbeddingRepository,
        consent_repo: ConsentRepository,
        evidence_repo: EvidenceRepository,
        policy_service: PolicyService,
        embedding_provider: EmbeddingProvider | None = None,
        reranker_provider: RerankerProvider | None = None,
        default_model_dimension: int = 1024,
    ) -> None:
        self._claim_repo = claim_repo
        self._embedding_repo = embedding_repo
        self._consent_repo = consent_repo
        self._evidence_repo = evidence_repo
        self._policy_service = policy_service
        self._embedding_provider = embedding_provider
        self._reranker_provider = reranker_provider
        self._default_dimension = default_model_dimension

    async def _resolve_media_asset_consent(
        self,
        media_id: uuid.UUID,
        artisan_id: uuid.UUID,
        claim_id: uuid.UUID | None = None,
    ) -> ConsentDeed | None:
        """Resolve governing consent deed for a supporting master media asset.

        Authoritative hierarchy:
        1. Media-specific deeds take precedence over artisan profile deeds.
        2. If a media-specific deed is revoked, returns that revoked deed to fail closed
           (an active artisan deed can NEVER override an explicitly revoked media deed).
        3. If no media-specific deed exists, falls back to artisan-level deeds.
        4. If no media-specific or artisan-level deed exists, falls back to claim-level deeds.
        5. If all are missing or revoked, returns that deed (or None) to fail closed.
        """
        media_deeds = await self._consent_repo.list_deeds_for_media(media_id)
        if media_deeds:
            for d in media_deeds:
                if d.is_revoked or d.revoked_at is not None:
                    return d
            return media_deeds[0]

        if claim_id is not None:
            claim_deeds = await self._consent_repo.list_deeds_for_claim(claim_id)
            if claim_deeds:
                for d in claim_deeds:
                    if d.is_revoked or d.revoked_at is not None:
                        return d
                return claim_deeds[0]

        artisan_deeds = await self._consent_repo.list_all_deeds_for_artisan(artisan_id)
        if not artisan_deeds:
            active_artisan_deeds = await self._consent_repo.list_active_deeds_for_artisan(
                artisan_id
            )
            if active_artisan_deeds:
                return active_artisan_deeds[0]
            return None

        for d in artisan_deeds:
            if d.is_revoked or d.revoked_at is not None:
                return d
        return artisan_deeds[0]

    async def retrieve_candidates(
        self,
        query: RetrievalQuery,
        security_context: SecurityContext | None = None,
    ) -> RetrievalResult:
        """Execute hybrid retrieval returning ranked, eligible knowledge claim candidates.

        Enforces:
        1. Query validation and parameter sanitization.
        2. Channel execution (FTS lexical, pgvector dense).
        3. Early Eligibility Gate (status, version, consent, scope, evidence anchor).
        4. Channel rank assignment and score fusion (RRF or LINEAR).
        5. Optional cross-encoder reranking.
        6. Deterministic tie-breaking and candidate bounding to top_k.
        """
        trace_id = str(uuid.uuid4())
        logger.info(
            "Executing candidate retrieval trace_id=%s strategy=%s top_k=%d",
            trace_id,
            query.fusion_strategy.value,
            query.top_k,
        )

        # Merge scopes if caller provided via SecurityContext
        effective_scopes = list(query.caller_scopes)
        if security_context and security_context.scopes:
            effective_scopes = list(
                set(effective_scopes).union(
                    s.strip().upper() for s in security_context.scopes if s.strip()
                )
            )

        # ---------------------------------------------------------------------
        # 1. CHANNEL EXECUTION: Lexical Retrieval
        # ---------------------------------------------------------------------
        lexical_candidates: list[tuple[KnowledgeClaim, float]] = []
        if query.fusion_strategy != FusionStrategy.DENSE_ONLY:
            fetch_limit = max(query.top_k * 4, 30)
            lexical_candidates = await self._claim_repo.search_lexical_claims(
                query_text=query.query_text,
                tradition_id=query.tradition_id,
                limit=fetch_limit,
            )

        # ---------------------------------------------------------------------
        # 2. CHANNEL EXECUTION: Vector Retrieval
        # ---------------------------------------------------------------------
        vector_candidates: list[tuple[uuid.UUID, float]] = []
        if query.fusion_strategy != FusionStrategy.LEXICAL_ONLY:
            if self._embedding_provider is not None:
                try:
                    # Generate query embedding
                    query_vectors = await self._embedding_provider.embed_texts(
                        texts=[query.query_text],
                        input_type="QUERY",
                    )
                    if query_vectors and len(query_vectors[0]) > 0:
                        query_vector = query_vectors[0]
                        dim = len(query_vector)

                        if not all(math.isfinite(x) for x in query_vector):
                            logger.warning(
                                "Query vector contains non-finite values (NaN/Inf); skipping dense channel"
                            )
                        else:
                            # Resolve active embedding model matching query dimension
                            model = await self._embedding_repo.get_active_model(dimension=dim)
                            if model is not None:
                                fetch_limit = max(query.top_k * 4, 30)
                                vector_candidates = await self._embedding_repo.find_similar_claims(
                                    query_vector=query_vector,
                                    model_id=model.id,
                                    dimension=dim,
                                    limit=fetch_limit,
                                    min_similarity=query.min_score_threshold,
                                )
                            else:
                                logger.warning(
                                    "No active embedding model found for dimension %d; skipping dense channel",
                                    dim,
                                )
                except Exception as exc:
                    logger.error("Vector search failed during retrieval: %s", exc, exc_info=True)
                    # Dense channel failure degrades gracefully to lexical if hybrid
                    if query.fusion_strategy == FusionStrategy.DENSE_ONLY:
                        raise

        # ---------------------------------------------------------------------
        # 3. HYDRATE CANDIDATE CLAIMS & EARLY ELIGIBILITY GATING
        # ---------------------------------------------------------------------
        # Collect all candidate claim IDs
        lexical_map: dict[uuid.UUID, tuple[KnowledgeClaim, float]] = {
            c.id: (c, score) for c, score in lexical_candidates
        }
        vector_ids = [cid for cid, _ in vector_candidates]
        all_candidate_ids = set(lexical_map.keys()).union(vector_ids)

        # Fetch missing claims (from vector candidates not found in lexical results)
        missing_ids = [cid for cid in vector_ids if cid not in lexical_map]
        hydrated_claims: dict[uuid.UUID, KnowledgeClaim] = {}
        for cid, (c, _) in lexical_map.items():
            hydrated_claims[cid] = c
        if missing_ids:
            fetched_missing = await self._claim_repo.get_claims_by_ids(missing_ids)
            hydrated_claims.update(fetched_missing)

        # Filter candidates strictly through Early Retrieval Eligibility Gate
        eligible_claims: dict[uuid.UUID, KnowledgeClaim] = {}
        for claim_id in all_candidate_ids:
            try:
                claim = hydrated_claims.get(claim_id)
                if claim is None:
                    continue

                # Invariant 0: Respect explicit craft tradition filter across both lexical and vector channels
                if query.tradition_id is not None and claim.tradition_id != query.tradition_id:
                    logger.debug(
                        "Discarding claim %s: tradition_id %s != requested %s",
                        claim_id,
                        claim.tradition_id,
                        query.tradition_id,
                    )
                    continue

                # Invariant 1: Status must be ARTISAN_APPROVED
                if claim.status != ClaimStatus.ARTISAN_APPROVED:
                    logger.debug("Discarding claim %s: status is not ARTISAN_APPROVED", claim_id)
                    continue

                # Invariant 2: Must be current approved canonical version on lineage
                approved_version = await self._claim_repo.get_current_approved_version(
                    claim.lineage_id
                )
                is_current_approved = (
                    approved_version is not None
                    and approved_version.claim_id == claim.id
                    and approved_version.is_current_approved_version
                )
                if not is_current_approved:
                    logger.debug(
                        "Discarding claim %s: not the current approved version on lineage",
                        claim_id,
                    )
                    continue

                # Invariant 3: Evidence anchor link exists
                anchors = await self._evidence_repo.list_anchors_for_claim(claim.id)
                if not anchors:
                    logger.debug("Discarding claim %s: lacks evidence anchor binding", claim_id)
                    continue

                # Invariant 4: Explicit claim-level deeds must not be revoked
                claim_deeds = await self._consent_repo.list_deeds_for_claim(claim.id)
                if any(d.is_revoked or d.revoked_at is not None for d in claim_deeds):
                    logger.debug(
                        "Discarding claim %s: explicit claim-level consent is revoked", claim_id
                    )
                    continue

                # Invariant 5: Resolve governing consent deeds across all supporting media assets
                media_ids = {a.master_media_id for a in anchors if a.master_media_id is not None}
                governing_deeds: list[ConsentDeed | None] = []

                if media_ids:
                    for mid in media_ids:
                        m_deed = await self._resolve_media_asset_consent(
                            media_id=mid,
                            artisan_id=claim.artisan_id,
                            claim_id=claim.id,
                        )
                        governing_deeds.append(m_deed)
                else:
                    if claim_deeds:
                        governing_deeds.append(claim_deeds[0])
                    else:
                        artisan_deeds = await self._consent_repo.list_active_deeds_for_artisan(
                            claim.artisan_id
                        )
                        if artisan_deeds:
                            governing_deeds.append(artisan_deeds[0])
                        else:
                            all_a_deeds = await self._consent_repo.list_all_deeds_for_artisan(
                                claim.artisan_id
                            )
                            governing_deeds.append(all_a_deeds[0] if all_a_deeds else None)

                # Invariant 6: Evaluate authoritative policy service decision across every governing deed
                is_eligible = True
                for g_deed in governing_deeds:
                    decision = self._policy_service.evaluate_retrieval_eligibility(
                        claim=claim,
                        consent=g_deed,
                        caller_scopes=effective_scopes,
                        is_current_approved_version=is_current_approved,
                        has_evidence_anchor=True,
                    )
                    if not decision.allowed:
                        logger.debug(
                            "Discarding claim %s: policy denied on consent (%s: %s)",
                            claim_id,
                            decision.code,
                            decision.reason,
                        )
                        is_eligible = False
                        break

                if not is_eligible:
                    continue

                eligible_claims[claim_id] = claim

            except Exception as exc:
                logger.error(
                    "Error evaluating retrieval eligibility for claim %s: %s; failing closed",
                    claim_id,
                    exc,
                    exc_info=True,
                )
                continue

        # ---------------------------------------------------------------------
        # 4. CHANNEL RANKING & SCORE FUSION
        # ---------------------------------------------------------------------
        # Order eligible lexical candidates by score descending, tie-break by claim_id ascending
        eligible_lexical = [
            (c, score) for cid, (c, score) in lexical_map.items() if cid in eligible_claims
        ]
        eligible_lexical.sort(key=lambda x: (-x[1], x[0].id))

        # Map 1-based ranks and scores for lexical channel
        lexical_ranks: dict[uuid.UUID, int] = {}
        lexical_scores: dict[uuid.UUID, float] = {}
        for rank_idx, (c, score) in enumerate(eligible_lexical):
            lexical_ranks[c.id] = rank_idx + 1
            lexical_scores[c.id] = score

        # Order eligible vector candidates by similarity descending, tie-break by claim_id ascending
        eligible_vector = [(cid, sim) for cid, sim in vector_candidates if cid in eligible_claims]
        eligible_vector.sort(key=lambda x: (-x[1], x[0]))

        # Map 1-based ranks and scores for vector channel
        vector_ranks: dict[uuid.UUID, int] = {}
        vector_scores: dict[uuid.UUID, float] = {}
        for rank_idx, (cid, sim) in enumerate(eligible_vector):
            vector_ranks[cid] = rank_idx + 1
            vector_scores[cid] = sim

        # Max lexical score for linear normalization
        max_lex = max(lexical_scores.values()) if lexical_scores else 1.0
        if max_lex <= 0.0:
            max_lex = 1.0

        # Calculate fused scores across eligible claims
        scored_candidates: list[ScoredClaimCandidate] = []
        for claim_id, claim in eligible_claims.items():
            l_rank = lexical_ranks.get(claim_id)
            v_rank = vector_ranks.get(claim_id)
            l_score = lexical_scores.get(claim_id, 0.0)
            v_score = vector_scores.get(claim_id, 0.0)

            # Determine matching channels
            channels: list[str] = []
            if l_rank is not None:
                channels.append("lexical")
            if v_rank is not None:
                channels.append("vector")

            fused_score = 0.0
            if query.fusion_strategy == FusionStrategy.RRF:
                # Reciprocal Rank Fusion: w_m / (k + rank_m)
                rrf_score = 0.0
                if l_rank is not None:
                    rrf_score += query.lexical_weight / (query.rrf_k + l_rank)
                if v_rank is not None:
                    rrf_score += query.vector_weight / (query.rrf_k + v_rank)
                fused_score = rrf_score

            elif query.fusion_strategy == FusionStrategy.LINEAR:
                # Normalized convex combination
                norm_lex = l_score / max_lex if max_lex > 0 else 0.0
                norm_vec = max(0.0, min(1.0, v_score))
                total_weight = query.lexical_weight + query.vector_weight
                w_lex = query.lexical_weight / total_weight if total_weight > 0 else 0.5
                w_vec = query.vector_weight / total_weight if total_weight > 0 else 0.5
                fused_score = (w_lex * norm_lex) + (w_vec * norm_vec)

            elif query.fusion_strategy == FusionStrategy.DENSE_ONLY:
                fused_score = max(0.0, v_score)

            elif query.fusion_strategy == FusionStrategy.LEXICAL_ONLY:
                fused_score = max(0.0, l_score)

            # Score threshold filter
            if fused_score < query.min_score_threshold:
                continue

            scored_candidates.append(
                ScoredClaimCandidate(
                    claim_id=claim.id,
                    lineage_id=claim.lineage_id,
                    artisan_id=claim.artisan_id,
                    tradition_id=claim.tradition_id,
                    assertion_original=claim.assertion_original,
                    assertion_normalized_en=claim.assertion_normalized_en
                    or claim.assertion_original,
                    language_code=getattr(claim, "language_code", "tam") or "tam",
                    lexical_rank=l_rank,
                    vector_rank=v_rank,
                    lexical_score=round(l_score, 6),
                    vector_score=round(v_score, 6),
                    fused_score=round(fused_score, 6),
                    match_channels=channels,
                )
            )

        # ---------------------------------------------------------------------
        # 5. DETERMINISTIC SORTING & TIE-BREAKING
        # ---------------------------------------------------------------------
        # Primary: fused_score DESC; Secondary: claim_id ASC (deterministic tie-breaker)
        scored_candidates.sort(key=lambda c: (-c.fused_score, c.claim_id))

        # ---------------------------------------------------------------------
        # 6. OPTIONAL CROSS-ENCODER RERANKING
        # ---------------------------------------------------------------------
        if query.apply_reranker and self._reranker_provider is not None and scored_candidates:
            try:
                candidate_texts = [
                    f"{c.assertion_normalized_en or ''} {c.assertion_original}".strip()
                    for c in scored_candidates
                ]
                rerank_scores = await self._reranker_provider.rerank(
                    query=query.query_text,
                    candidate_texts=candidate_texts,
                )
                updated_candidates: list[ScoredClaimCandidate] = []
                for idx, candidate in enumerate(scored_candidates):
                    r_score = (
                        rerank_scores[idx] if idx < len(rerank_scores) else candidate.fused_score
                    )
                    updated_candidates.append(
                        candidate.model_copy(
                            update={
                                "reranker_score": round(r_score, 6),
                                "fused_score": round(r_score, 6),
                            }
                        )
                    )
                # Re-sort deterministically by reranker score
                updated_candidates.sort(key=lambda c: (-c.fused_score, c.claim_id))
                scored_candidates = updated_candidates
            except Exception as exc:
                logger.error("Reranking failed during candidate retrieval: %s", exc, exc_info=True)

        # ---------------------------------------------------------------------
        # 7. CANDIDATE BOUNDING TO TOP_K
        # ---------------------------------------------------------------------
        bounded_candidates = scored_candidates[: query.top_k]
        for rank_idx, candidate in enumerate(bounded_candidates):
            # Assign 1-based final_rank
            bounded_candidates[rank_idx] = candidate.model_copy(update={"final_rank": rank_idx + 1})

        return RetrievalResult(
            query_text=query.query_text,
            candidates=bounded_candidates,
            total_candidates=len(scored_candidates),
            fusion_strategy=query.fusion_strategy,
            trace_id=trace_id,
        )
