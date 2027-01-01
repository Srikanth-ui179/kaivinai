"""Mock Embedding Adapter for Stage 13.

Deterministic, pure-Python text embedding adapter producing normalized dense
vectors of specified dimension (default 1024) without external AI SDK dependencies.
"""

import hashlib
import math
import random
from datetime import UTC, datetime

from app.adapters.interfaces import (
    CostTelemetry,
    EmbeddingResult,
    ExecutionTraceMetadata,
)


class MockEmbeddingAdapter:
    """Deterministic mock embedding adapter implementing EmbeddingProvider."""

    def __init__(
        self,
        dimension: int = 1024,
        model_id: str = "mock-embedding-1024-v1",
        model_version: str = "1.0.0",
        provider_id: str = "mock-internal",
    ) -> None:
        self.dimension = dimension
        self.model_id = model_id
        self.model_version = model_version
        self.provider_id = provider_id

    def _generate_vector(self, text: str) -> list[float]:
        """Generate a deterministic, unit-normalized float32 vector for a string.

        Uses deterministic pseudo-random Gaussian projections per content token so that
        documents sharing vocabulary yield positive cosine similarity, enabling realistic
        local retrieval, citation binding, and fail-safe domain abstentions without external AI APIs.
        """
        import re

        stop_words = {
            "what",
            "is",
            "the",
            "of",
            "and",
            "in",
            "to",
            "for",
            "with",
            "this",
            "are",
            "a",
            "an",
            "on",
            "at",
            "by",
            "from",
            "it",
            "as",
            "be",
        }
        tokens = [
            t.lower()
            for t in re.findall(r"[a-zA-Z0-9]+", text)
            if len(t) > 2 and t.lower() not in stop_words
        ]

        raw = [0.0] * self.dimension

        if tokens:
            for tok in tokens:
                tok_hash = hashlib.sha256(tok.encode("utf-8")).digest()
                tok_seed = int.from_bytes(tok_hash[:8], byteorder="big")
                tok_rng = random.Random(tok_seed)
                for i in range(self.dimension):
                    raw[i] += tok_rng.gauss(0.0, 1.0)
        else:
            text_hash = hashlib.sha256(text.strip().lower().encode("utf-8")).digest()
            seed = int.from_bytes(text_hash[:8], byteorder="big")
            rng = random.Random(seed)
            for i in range(self.dimension):
                raw[i] += rng.gauss(0.0, 1.0)

        norm = math.sqrt(sum(x * x for x in raw))
        if norm == 0.0:
            return [1.0 / math.sqrt(self.dimension)] * self.dimension
        return [float(x / norm) for x in raw]

    async def embed_texts(
        self,
        texts: list[str],
        input_type: str = "DOCUMENT",
    ) -> list[list[float]]:
        """Generate dense vector embeddings for input text passages."""
        return [self._generate_vector(text) for text in texts]

    async def embed_result(
        self,
        texts: list[str],
        input_type: str = "DOCUMENT",
    ) -> EmbeddingResult:
        """Generate rich embedding result with dimension and execution trace."""
        start_time = datetime.now(UTC).isoformat()
        vectors = await self.embed_texts(texts, input_type=input_type)
        token_counts = [max(1, len(t.split())) for t in texts]
        total_tokens = sum(token_counts)

        trace = ExecutionTraceMetadata(
            capability="embedding",
            provider_id=self.provider_id,
            model_id=self.model_id,
            model_version=self.model_version,
            execution_start_time=start_time,
            execution_duration_ms=len(texts) * 2,
            cost_telemetry=CostTelemetry(
                input_tokens=total_tokens,
                estimated_cost_usd=0.0,
            ),
        )

        return EmbeddingResult(
            vectors=vectors,
            dimension=self.dimension,
            token_counts=token_counts,
            trace=trace,
        )


__all__ = ["MockEmbeddingAdapter"]
