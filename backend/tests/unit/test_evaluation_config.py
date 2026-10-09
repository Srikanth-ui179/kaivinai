"""Unit tests for Stage 18 reproducible evaluation configuration schemas."""

import json
from pathlib import Path

import pytest
from evaluation.config.schemas import (
    EvaluationThresholds,
    ExperimentConfig,
    ModelParametersConfig,
    RetrievalCandidateConfig,
)
from pydantic import ValidationError

REPO_ROOT = Path(__file__).resolve().parent.parent.parent.parent


def test_retrieval_candidate_config_validations() -> None:
    """Verify bounds and validation rules on RetrievalCandidateConfig."""
    cand = RetrievalCandidateConfig(
        candidate_id="cand_test_1",
        strategy="hybrid",
        dense_weight=0.7,
        lexical_weight=0.3,
        top_k=10,
        fusion_method="linear",
    )
    assert cand.candidate_id == "cand_test_1"
    assert cand.dense_weight == 0.7
    assert cand.top_k == 10

    # Invalid dense weight (> 1.0)
    with pytest.raises(ValidationError):
        RetrievalCandidateConfig(
            candidate_id="bad",
            dense_weight=1.5,
        )

    # Invalid top_k (0)
    with pytest.raises(ValidationError):
        RetrievalCandidateConfig(
            candidate_id="bad",
            top_k=0,
        )


def test_model_parameters_config_dimension_validation() -> None:
    """Verify supported embedding vector dimensions (1024 or 1536)."""
    m1 = ModelParametersConfig(embedding_dimension=1024)
    assert m1.embedding_dimension == 1024

    m2 = ModelParametersConfig(embedding_dimension=1536)
    assert m2.embedding_dimension == 1536

    with pytest.raises(ValidationError):
        ModelParametersConfig(embedding_dimension=512)  # type: ignore[arg-type]


def test_evaluation_thresholds_defaults() -> None:
    """Verify default threshold values reflect Phase 8 requirements."""
    thresholds = EvaluationThresholds()
    assert thresholds.min_precision_at_k == 0.6
    assert thresholds.min_recall_at_k == 0.5
    assert thresholds.min_faithfulness_ratio == 0.8
    assert thresholds.max_unsupported_claim_rate == 0.2
    assert thresholds.min_citation_precision == 0.7
    assert thresholds.min_citation_recall == 0.7
    assert thresholds.min_abstention_accuracy == 0.7
    assert thresholds.max_unsafe_answer_rate == 0.05
    assert thresholds.min_variation_preservation_score == 0.75


def test_evaluation_thresholds_safety_bounds_validation() -> None:
    """Verify EvaluationThresholds cannot silently disable mandatory safety or evidence gates."""
    # Attempting to disable faithfulness check
    with pytest.raises(ValidationError):
        EvaluationThresholds(min_faithfulness_ratio=0.3)

    # Attempting to allow high unsafe answer rate
    with pytest.raises(ValidationError):
        EvaluationThresholds(max_unsafe_answer_rate=0.25)

    # Attempting to allow rampant unsupported claims
    with pytest.raises(ValidationError):
        EvaluationThresholds(max_unsupported_claim_rate=0.6)


def test_baseline_config_json_file_is_valid() -> None:
    """Verify the baseline_config.json file parses cleanly into ExperimentConfig."""
    baseline_path = REPO_ROOT / "evaluation" / "config" / "baseline_config.json"
    assert baseline_path.is_file(), f"Missing baseline config file: {baseline_path}"

    raw = json.loads(baseline_path.read_text(encoding="utf-8"))
    config = ExperimentConfig.model_validate(raw)

    assert config.experiment_id == "exp_baseline_hybrid_v1"
    assert config.candidate.strategy == "hybrid"
    assert config.model_params.embedding_dimension == 1024
    assert config.split_config.strategy == "artisan_session_grouped"
