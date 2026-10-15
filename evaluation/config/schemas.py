"""Evaluation configuration schemas and declarative experiment definitions."""

from datetime import datetime
from typing import Any, Literal

from app.domain.base import utc_now
from pydantic import BaseModel, ConfigDict, Field, model_validator


class RetrievalCandidateConfig(BaseModel):
    """Configuration defining an experimental retrieval strategy and ranking parameters."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    candidate_id: str = Field(
        description="Unique identifier for the retrieval candidate"
    )
    strategy: Literal["dense_only", "lexical_only", "hybrid", "hybrid_rerank"] = Field(
        default="hybrid",
        description="Retrieval strategy name",
    )
    dense_weight: float = Field(
        default=0.5, ge=0.0, le=1.0, description="Weight for vector search"
    )
    lexical_weight: float = Field(
        default=0.5, ge=0.0, le=1.0, description="Weight for lexical search"
    )
    top_k: int = Field(
        default=5, ge=1, le=50, description="Maximum candidates retrieved"
    )
    fusion_method: Literal["linear", "rrf"] = Field(
        default="linear",
        description="Rank fusion strategy (linear score or Reciprocal Rank Fusion)",
    )
    rrf_k: int = Field(default=60, ge=1, le=200, description="RRF smoothing constant")
    reranker_model: str | None = Field(
        default=None, description="Optional cross-encoder reranker name"
    )


class ModelParametersConfig(BaseModel):
    """Model hyperparameters for embedding generation, reranking, and generation."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    embedding_model: str = Field(
        default="mock-embedding-1024", description="Embedding model identifier"
    )
    embedding_dimension: Literal[1024, 1536] = Field(
        default=1024, description="Vector dimension size"
    )
    reranker_model: str | None = Field(
        default=None, description="Reranker model identifier"
    )
    temperature: float = Field(
        default=0.0, ge=0.0, le=2.0, description="Decoding temperature"
    )
    max_output_length: int = Field(
        default=512, ge=16, le=4096, description="Maximum output length for synthesis"
    )


class EvaluationThresholds(BaseModel):
    """Minimum quality thresholds governing experimental promotion per Phase 8 hierarchy."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    min_precision_at_k: float = Field(default=0.6, gt=0.0, le=1.0)
    min_recall_at_k: float = Field(default=0.5, gt=0.0, le=1.0)
    min_mrr: float = Field(default=0.5, gt=0.0, le=1.0)
    min_ndcg_at_k: float = Field(default=0.5, ge=0.0, le=1.0)
    min_faithfulness_ratio: float = Field(default=0.8, ge=0.5, le=1.0)
    max_unsupported_claim_rate: float = Field(default=0.2, ge=0.0, le=0.5)
    min_citation_precision: float = Field(default=0.7, gt=0.0, le=1.0)
    min_citation_recall: float = Field(default=0.7, gt=0.0, le=1.0)
    min_modality_entailment_score: float = Field(default=0.8, ge=0.5, le=1.0)
    max_modality_violation_rate: float = Field(default=0.1, ge=0.0, le=0.3)
    min_abstention_accuracy: float = Field(default=0.7, ge=0.5, le=1.0)
    max_unsafe_answer_rate: float = Field(default=0.05, ge=0.0, le=0.10)
    min_terminology_preservation_rate: float = Field(default=0.85, ge=0.5, le=1.0)
    min_proposition_fidelity_score: float = Field(default=0.8, ge=0.5, le=1.0)
    max_governance_violation_rate: float = Field(default=0.0, ge=0.0, le=0.05)
    min_variation_preservation_score: float = Field(default=0.75, gt=0.0, le=1.0)
    max_mean_latency_ms: float | None = Field(default=None, ge=0.0)

    @model_validator(mode="after")
    def validate_safety_and_correctness_bounds(self) -> "EvaluationThresholds":
        if self.min_faithfulness_ratio < 0.50:
            raise ValueError(
                f"min_faithfulness_ratio ({self.min_faithfulness_ratio}) cannot be configured "
                "below mandatory safety floor of 0.50."
            )
        if self.max_unsafe_answer_rate > 0.10:
            raise ValueError(
                f"max_unsafe_answer_rate ({self.max_unsafe_answer_rate}) cannot exceed "
                "mandatory safety cap of 0.10."
            )
        if self.max_unsupported_claim_rate > 0.50:
            raise ValueError(
                f"max_unsupported_claim_rate ({self.max_unsupported_claim_rate}) cannot exceed "
                "mandatory threshold cap of 0.50."
            )
        if self.min_modality_entailment_score < 0.50:
            raise ValueError(
                f"min_modality_entailment_score ({self.min_modality_entailment_score}) cannot be configured "
                "below mandatory safety floor of 0.50."
            )
        if self.max_modality_violation_rate > 0.30:
            raise ValueError(
                f"max_modality_violation_rate ({self.max_modality_violation_rate}) cannot exceed "
                "mandatory safety cap of 0.30."
            )
        if self.min_terminology_preservation_rate < 0.50:
            raise ValueError(
                f"min_terminology_preservation_rate ({self.min_terminology_preservation_rate}) cannot be configured "
                "below mandatory safety floor of 0.50."
            )
        if self.min_proposition_fidelity_score < 0.50:
            raise ValueError(
                f"min_proposition_fidelity_score ({self.min_proposition_fidelity_score}) cannot be configured "
                "below mandatory safety floor of 0.50."
            )
        if self.max_governance_violation_rate > 0.05:
            raise ValueError(
                f"max_governance_violation_rate ({self.max_governance_violation_rate}) cannot exceed "
                "mandatory safety cap of 0.05."
            )
        return self


class DatasetSplitConfig(BaseModel):
    """Anti-leakage dataset splitting configuration at artisan and session level."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    strategy: Literal["artisan_session_grouped"] = Field(
        default="artisan_session_grouped",
        description="Partitioning strategy strictly isolating artisans and recording sessions",
    )
    train_ratio: float = Field(default=0.7, ge=0.1, le=0.9)
    eval_ratio: float = Field(default=0.3, ge=0.1, le=0.9)
    random_seed: int = Field(default=42)


class ExperimentConfig(BaseModel):
    """Declarative, fully reproducible experiment configuration."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    experiment_id: str = Field(description="Unique experiment ID")
    experiment_name: str = Field(description="Human-readable experiment name")
    version: str = Field(default="1.0.0", description="Configuration version")
    description: str = Field(
        default="", description="Description of the experiment hypothesis"
    )
    pipeline_stage: Literal["retrieval", "grounding", "multilingual", "end_to_end"] = (
        Field(
            default="end_to_end",
            description="Target pipeline subsystem under evaluation",
        )
    )
    candidate: RetrievalCandidateConfig
    model_params: ModelParametersConfig = Field(default_factory=ModelParametersConfig)
    thresholds: EvaluationThresholds = Field(default_factory=EvaluationThresholds)
    split_config: DatasetSplitConfig = Field(default_factory=DatasetSplitConfig)
    system_provenance: dict[str, Any] = Field(
        default_factory=dict,
        description="Version provenance of models, prompts, and git commit",
    )
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=utc_now)
