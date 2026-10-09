"""Mock Reranker Adapter for Stage 13.

Deterministic, pure-Python cross-encoder reranking adapter providing candidate
scoring and ordering based on token overlap and semantic heuristics without external SDKs.
"""

import re
from datetime import UTC, datetime

from app.adapters.interfaces import (
    CostTelemetry,
    ExecutionTraceMetadata,
    RankedCandidate,
    RerankerCandidate,
    RerankerResult,
)


class MockRerankerAdapter:
    """Deterministic mock reranker adapter implementing RerankerProvider."""

    def __init__(
        self,
        model_id: str = "mock-reranker-cross-encoder-v1",
        model_version: str = "1.0.0",
        provider_id: str = "mock-internal",
    ) -> None:
        self.model_id = model_id
        self.model_version = model_version
        self.provider_id = provider_id

    def _tokenize(self, text: str) -> set[str]:
        """Simple whitespace/punctuation tokenization lowercase."""
        return set(re.findall(r"\w+", text.lower()))

    def _score(self, query: str, text: str) -> float:
        """Calculate deterministic relevance score in [0.0, 1.0]."""
        q_tokens = self._tokenize(query)
        t_tokens = self._tokenize(text)
        if not q_tokens or not t_tokens:
            return 0.05

        intersection = q_tokens.intersection(t_tokens)
        union = q_tokens.union(t_tokens)
        jaccard = len(intersection) / len(union) if union else 0.0

        # Exact substring bonus
        substring_bonus = 0.3 if query.lower().strip() in text.lower() else 0.0

        # Overlap fraction of query
        q_coverage = len(intersection) / len(q_tokens) if q_tokens else 0.0

        score = 0.5 * q_coverage + 0.3 * jaccard + substring_bonus
        return min(1.0, max(0.01, round(score, 4)))

    async def rerank(
        self,
        query: str,
        candidate_texts: list[str],
    ) -> list[float]:
        """Score candidate texts against query returning list of relevance scores."""
        return [self._score(query, text) for text in candidate_texts]

    async def rerank_candidates(
        self,
        query: str,
        candidates: list[RerankerCandidate],
    ) -> RerankerResult:
        """Score and sort candidate objects with rank orders and execution trace."""
        start_time = datetime.now(UTC).isoformat()
        scores = await self.rerank(query, [c.text for c in candidates])

        # Pair candidates with score
        scored = list(zip(candidates, scores, strict=True))
        # Sort descending by score
        scored.sort(key=lambda x: x[1], reverse=True)

        ranked_results = [
            RankedCandidate(
                candidate_id=cand.candidate_id,
                score=score,
                rank=idx + 1,
            )
            for idx, (cand, score) in enumerate(scored)
        ]

        total_tokens = len(query.split()) + sum(len(c.text.split()) for c in candidates)
        trace = ExecutionTraceMetadata(
            capability="reranker",
            provider_id=self.provider_id,
            model_id=self.model_id,
            model_version=self.model_version,
            execution_start_time=start_time,
            execution_duration_ms=len(candidates) * 3,
            cost_telemetry=CostTelemetry(
                input_tokens=total_tokens,
                estimated_cost_usd=0.0,
            ),
        )

        return RerankerResult(
            ranked_results=ranked_results,
            trace=trace,
        )


__all__ = ["MockRerankerAdapter"]
