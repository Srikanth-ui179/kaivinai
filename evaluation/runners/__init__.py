"""Evaluation metric calculation and benchmark execution runners."""

from evaluation.runners.evaluator import (
    EvaluationQueryPrediction,
    EvaluationReport,
    EvaluationRunner,
)
from evaluation.runners.evaluators import (
    AbstentionEvaluator,
    GroundingEvaluator,
    MultilingualEvaluator,
    RetrievalEvaluator,
)
from evaluation.runners.metrics import (
    AggregateMetrics,
    compute_average_precision,
    compute_citation_precision,
    compute_citation_recall,
    compute_faithfulness_ratio,
    compute_governance_violation_rate,
    compute_hit_rate_at_k,
    compute_modality_entailment_score,
    compute_modality_violation_rate,
    compute_mrr,
    compute_ndcg_at_k,
    compute_precision_at_k,
    compute_proposition_fidelity_score,
    compute_recall_at_k,
    compute_terminology_preservation_rate,
    compute_unsupported_claim_rate,
    compute_variation_preservation,
)
from evaluation.runners.system_runner import SystemBenchmarkRunner

__all__ = [
    "AbstentionEvaluator",
    "AggregateMetrics",
    "EvaluationQueryPrediction",
    "EvaluationReport",
    "EvaluationRunner",
    "GroundingEvaluator",
    "MultilingualEvaluator",
    "RetrievalEvaluator",
    "SystemBenchmarkRunner",
    "compute_average_precision",
    "compute_citation_precision",
    "compute_citation_recall",
    "compute_faithfulness_ratio",
    "compute_governance_violation_rate",
    "compute_hit_rate_at_k",
    "compute_modality_entailment_score",
    "compute_modality_violation_rate",
    "compute_mrr",
    "compute_ndcg_at_k",
    "compute_precision_at_k",
    "compute_proposition_fidelity_score",
    "compute_recall_at_k",
    "compute_terminology_preservation_rate",
    "compute_unsupported_claim_rate",
    "compute_variation_preservation",
]
