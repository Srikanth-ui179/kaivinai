"""Gemini text embeddings with an explicit model and pgvector-compatible size."""

import asyncio
import importlib
import math
from typing import Any

from app.core.config import get_settings


class GeminiEmbeddingConfigurationError(RuntimeError):
    """Raised when Gemini embeddings are selected without credentials."""


class GeminiEmbeddingAdapter:
    """Generate retrieval embeddings using Google's Gemini Embedding API."""

    SUPPORTED_DIMENSIONS = {1024, 1536}

    def __init__(
        self,
        api_key: str | None = None,
        model_id: str | None = None,
        dimension: int | None = None,
        client: Any | None = None,
    ) -> None:
        settings = get_settings()
        self.model_id = model_id or settings.GEMINI_EMBEDDING_MODEL
        self.dimension = dimension or settings.EMBEDDING_DIMENSION
        if self.dimension not in self.SUPPORTED_DIMENSIONS:
            raise ValueError(
                f"Embedding dimension must match a supported pgvector table: {sorted(self.SUPPORTED_DIMENSIONS)}"
            )
        if client is None:
            resolved_key = api_key or settings.effective_gemini_api_key
            if not resolved_key:
                raise GeminiEmbeddingConfigurationError(
                    "Gemini embeddings are selected but GEMINI_API_KEY is not configured."
                )
            genai = importlib.import_module("google.genai")
            client = genai.Client(api_key=resolved_key)
        self._client = client

    async def embed_texts(
        self,
        texts: list[str],
        input_type: str = "DOCUMENT",
    ) -> list[list[float]]:
        """Embed a batch and reject model responses incompatible with configured storage."""
        if not texts:
            return []
        task_type = "RETRIEVAL_QUERY" if input_type.upper() == "QUERY" else "RETRIEVAL_DOCUMENT"
        types = importlib.import_module("google.genai.types")

        response = await asyncio.to_thread(
            self._client.models.embed_content,
            model=self.model_id,
            contents=texts,
            config=types.EmbedContentConfig(
                task_type=task_type,
                output_dimensionality=self.dimension,
            ),
        )
        embeddings = getattr(response, "embeddings", None) or []
        if len(embeddings) != len(texts):
            raise RuntimeError(
                f"Gemini returned {len(embeddings)} embeddings for {len(texts)} inputs."
            )
        vectors: list[list[float]] = []
        for embedding in embeddings:
            values = [float(value) for value in (getattr(embedding, "values", None) or [])]
            if len(values) != self.dimension:
                raise RuntimeError(
                    f"Gemini model {self.model_id} returned {len(values)} dimensions; "
                    f"configured pgvector dimension is {self.dimension}."
                )
            if not all(math.isfinite(value) for value in values):
                raise RuntimeError("Gemini returned an embedding with non-finite values.")
            vectors.append(values)
        return vectors


__all__ = ["GeminiEmbeddingAdapter", "GeminiEmbeddingConfigurationError"]
