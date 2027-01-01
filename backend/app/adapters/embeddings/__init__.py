"""Embedding adapter subpackage."""

from app.adapters.embeddings.gemini import (
    GeminiEmbeddingAdapter,
    GeminiEmbeddingConfigurationError,
)
from app.adapters.embeddings.mock import MockEmbeddingAdapter

__all__ = [
    "GeminiEmbeddingAdapter",
    "GeminiEmbeddingConfigurationError",
    "MockEmbeddingAdapter",
]
