"""Unit tests for Stage 20 Retrieval Domain Entities and Invariants."""

import uuid

import pytest
from pydantic import ValidationError

from app.domain.retrieval import (
    FusionStrategy,
    InvalidRetrievalQueryError,
    RetrievalQuery,
    RetrievalResult,
    ScoredClaimCandidate,
)


def test_retrieval_query_valid_construction() -> None:
    """Verify valid RetrievalQuery parameters and scope uppercase normalization."""
    tradition_id = uuid.uuid4()
    query = RetrievalQuery(
        query_text="wax mould proportion",
        tradition_id=tradition_id,
        caller_scopes=["public", "research_only"],
        top_k=20,
        fusion_strategy=FusionStrategy.RRF,
        rrf_k=60,
        vector_weight=1.5,
        lexical_weight=0.8,
    )
    assert query.query_text == "wax mould proportion"
    assert query.tradition_id == tradition_id
    assert query.caller_scopes == ["PUBLIC", "RESEARCH_ONLY"]
    assert query.top_k == 20
    assert query.fusion_strategy == FusionStrategy.RRF
    assert query.rrf_k == 60
    assert query.vector_weight == 1.5
    assert query.lexical_weight == 0.8


def test_retrieval_query_rejects_empty_or_whitespace_text() -> None:
    """Verify empty or whitespace-only query text is rejected with domain error."""
    with pytest.raises((ValidationError, InvalidRetrievalQueryError), match="empty or whitespace"):
        RetrievalQuery(query_text="")

    with pytest.raises((ValidationError, InvalidRetrievalQueryError), match="empty or whitespace"):
        RetrievalQuery(query_text="   \t\n  ")


def test_retrieval_query_rejects_excessive_length() -> None:
    """Verify query text exceeding 1000 characters is rejected."""
    long_text = "a" * 1001
    with pytest.raises(
        (ValidationError, InvalidRetrievalQueryError), match="must not exceed 1000 characters"
    ):
        RetrievalQuery(query_text=long_text)


def test_retrieval_query_bounds_top_k() -> None:
    """Verify top_k must be between 1 and 100."""
    with pytest.raises(ValidationError):
        RetrievalQuery(query_text="valid", top_k=0)

    with pytest.raises(ValidationError):
        RetrievalQuery(query_text="valid", top_k=101)


def test_retrieval_query_default_scopes_fallback() -> None:
    """Verify empty caller_scopes defaults to ['PUBLIC']."""
    query = RetrievalQuery(query_text="valid", caller_scopes=[])
    assert query.caller_scopes == ["PUBLIC"]


def test_fusion_strategy_enum_values() -> None:
    """Verify all 4 canonical fusion strategies are defined."""
    assert FusionStrategy.RRF == "RRF"
    assert FusionStrategy.LINEAR == "LINEAR"
    assert FusionStrategy.DENSE_ONLY == "DENSE_ONLY"
    assert FusionStrategy.LEXICAL_ONLY == "LEXICAL_ONLY"


def test_scored_claim_candidate_construction_and_immutability() -> None:
    """Verify ScoredClaimCandidate fields, default values, and frozen immutability."""
    claim_id = uuid.uuid4()
    candidate = ScoredClaimCandidate(
        claim_id=claim_id,
        lineage_id=uuid.uuid4(),
        artisan_id=uuid.uuid4(),
        tradition_id=uuid.uuid4(),
        assertion_original="மெழுகு விகிதம்",
        assertion_normalized_en="wax ratio formula",
        language_code="tam",
        lexical_rank=1,
        vector_rank=2,
        lexical_score=0.92,
        vector_score=0.85,
        fused_score=0.032,
        final_rank=1,
        match_channels=["lexical", "vector"],
    )
    assert candidate.claim_id == claim_id
    assert candidate.match_channels == ["lexical", "vector"]
    assert candidate.fused_score == 0.032

    # Verify frozen immutability
    with pytest.raises(ValidationError):
        candidate.fused_score = 0.5


def test_retrieval_result_construction() -> None:
    """Verify RetrievalResult contains query, candidates, trace_id, and total_candidates."""
    claim_id = uuid.uuid4()
    candidate = ScoredClaimCandidate(
        claim_id=claim_id,
        lineage_id=uuid.uuid4(),
        artisan_id=uuid.uuid4(),
        tradition_id=uuid.uuid4(),
        assertion_original="original",
        assertion_normalized_en="normalized",
        language_code="tam",
        fused_score=0.5,
    )
    res = RetrievalResult(
        query_text="test query",
        candidates=[candidate],
        total_candidates=1,
        fusion_strategy=FusionStrategy.RRF,
        trace_id="test-trace-123",
    )
    assert res.query_text == "test query"
    assert len(res.candidates) == 1
    assert res.total_candidates == 1
    assert res.trace_id == "test-trace-123"
    assert res.fusion_strategy == FusionStrategy.RRF
