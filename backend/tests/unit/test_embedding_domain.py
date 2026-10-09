"""Unit tests for embedding domain entities and invariants."""

import uuid

import pytest
from pydantic import ValidationError

from app.domain.embeddings import (
    ClaimEmbedding,
    EmbeddingDimensionMismatchError,
    EmbeddingModel,
    EmbeddingSyncResult,
    IndexingEligibility,
    IndexingStatus,
    NonFiniteVectorError,
)


def test_embedding_model_valid_dimensions() -> None:
    """Verify EmbeddingModel accepts 1024 and 1536 dimensions."""
    model_1024 = EmbeddingModel(
        model_name="text-embedding-3-small",
        dimension=1024,
    )
    assert model_1024.dimension == 1024
    assert model_1024.is_active is True

    model_1536 = EmbeddingModel(
        model_name="text-embedding-ada-002",
        dimension=1536,
    )
    assert model_1536.dimension == 1536


def test_embedding_model_invalid_dimension_rejected() -> None:
    """Verify EmbeddingModel rejects dimensions other than 1024 or 1536."""
    for dim in [256, 512, 768, 2048]:
        with pytest.raises(
            (ValidationError, EmbeddingDimensionMismatchError),
            match="Configured dimension must be 1024 or 1536",
        ):
            EmbeddingModel(
                model_name=f"test-model-{dim}",
                dimension=dim,
            )


def test_claim_embedding_valid() -> None:
    """Verify ClaimEmbedding instantiates correctly with valid vectors."""
    claim_id = uuid.uuid4()
    version_id = uuid.uuid4()
    model_id = uuid.uuid4()
    vector = [0.01 * i for i in range(1024)]

    embedding = ClaimEmbedding(
        claim_id=claim_id,
        claim_version_id=version_id,
        model_id=model_id,
        embedding=vector,
        model_dimension=1024,
    )
    assert embedding.claim_id == claim_id
    assert embedding.claim_version_id == version_id
    assert embedding.model_id == model_id
    assert len(embedding.embedding) == 1024
    assert embedding.model_dimension == 1024


def test_claim_embedding_dimension_mismatch_rejected() -> None:
    """Verify ClaimEmbedding rejects vector length mismatch against model dimension."""
    claim_id = uuid.uuid4()
    version_id = uuid.uuid4()
    model_id = uuid.uuid4()
    vector = [0.1] * 500

    with pytest.raises(
        (ValidationError, EmbeddingDimensionMismatchError),
        match="Vector dimension 500 does not match model dimension 1024",
    ):
        ClaimEmbedding(
            claim_id=claim_id,
            claim_version_id=version_id,
            model_id=model_id,
            embedding=vector,
            model_dimension=1024,
        )


def test_claim_embedding_non_finite_values_rejected() -> None:
    """Verify ClaimEmbedding rejects NaN, +Inf, -Inf."""
    claim_id = uuid.uuid4()
    version_id = uuid.uuid4()
    model_id = uuid.uuid4()

    # NaN
    vec_nan = [0.1] * 1024
    vec_nan[42] = float("nan")
    with pytest.raises(
        (ValidationError, NonFiniteVectorError), match="Embedding vector contains non-finite values"
    ):
        ClaimEmbedding(
            claim_id=claim_id,
            claim_version_id=version_id,
            model_id=model_id,
            embedding=vec_nan,
            model_dimension=1024,
        )

    # +Inf
    vec_pos_inf = [0.1] * 1024
    vec_pos_inf[100] = float("inf")
    with pytest.raises(
        (ValidationError, NonFiniteVectorError), match="Embedding vector contains non-finite values"
    ):
        ClaimEmbedding(
            claim_id=claim_id,
            claim_version_id=version_id,
            model_id=model_id,
            embedding=vec_pos_inf,
            model_dimension=1024,
        )

    # -Inf
    vec_neg_inf = [0.1] * 1024
    vec_neg_inf[200] = float("-inf")
    with pytest.raises(
        (ValidationError, NonFiniteVectorError), match="Embedding vector contains non-finite values"
    ):
        ClaimEmbedding(
            claim_id=claim_id,
            claim_version_id=version_id,
            model_id=model_id,
            embedding=vec_neg_inf,
            model_dimension=1024,
        )


def test_indexing_eligibility_entity() -> None:
    """Verify IndexingEligibility entity default and properties."""
    claim_id = uuid.uuid4()
    eligibility = IndexingEligibility(
        claim_id=claim_id,
        is_eligible=False,
        reasons=["Claim status is CANDIDATE, requires ARTISAN_APPROVED"],
    )
    assert eligibility.is_eligible is False
    assert len(eligibility.reasons) == 1
    assert eligibility.claim_version_id is None


def test_embedding_sync_result_entity() -> None:
    """Verify EmbeddingSyncResult entity fields."""
    claim_id = uuid.uuid4()
    res = EmbeddingSyncResult(
        claim_id=claim_id,
        status=IndexingStatus.SUCCESS,
        purged=False,
        model_name="mock-embedding-1024",
        dimension=1024,
    )
    assert res.claim_id == claim_id
    assert res.status == IndexingStatus.SUCCESS
    assert res.purged is False
    assert res.dimension == 1024
