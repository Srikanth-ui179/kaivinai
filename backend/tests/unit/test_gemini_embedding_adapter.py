from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app.adapters.embeddings.gemini import GeminiEmbeddingAdapter


@pytest.mark.asyncio
async def test_gemini_embedding_uses_configured_model_dimension_and_task_type() -> None:
    client = Mock()
    client.models.embed_content.return_value = SimpleNamespace(
        embeddings=[SimpleNamespace(values=[0.25] * 1536)]
    )
    adapter = GeminiEmbeddingAdapter(
        model_id="gemini-embedding-001",
        dimension=1536,
        client=client,
    )

    vectors = await adapter.embed_texts(["query"], input_type="QUERY")

    assert len(vectors) == 1
    assert len(vectors[0]) == 1536
    request = client.models.embed_content.call_args
    assert request.kwargs["model"] == "gemini-embedding-001"
    assert request.kwargs["config"].output_dimensionality == 1536
    assert request.kwargs["config"].task_type == "RETRIEVAL_QUERY"


def test_gemini_embedding_rejects_dimension_mismatch() -> None:
    with pytest.raises(ValueError, match="supported pgvector table"):
        GeminiEmbeddingAdapter(dimension=768, client=Mock())


@pytest.mark.asyncio
async def test_gemini_embedding_rejects_response_dimension_mismatch() -> None:
    client = Mock()
    client.models.embed_content.return_value = SimpleNamespace(
        embeddings=[SimpleNamespace(values=[0.25] * 1024)]
    )
    adapter = GeminiEmbeddingAdapter(dimension=1536, client=client)

    with pytest.raises(RuntimeError, match="configured pgvector dimension is 1536"):
        await adapter.embed_texts(["document"])
