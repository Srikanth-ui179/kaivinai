"""Evaluation metric calculation and benchmark execution runners."""

from evaluation.runners.evaluator import (
    EvaluationQueryPrediction,
    EvaluationReport,
    EvaluationRunner,
)
from evaluation.runners.metrics import (
    AggregateMetrics,
    compute_average_precision,
    compute_citation_precision,
    compute_citation_recall,
    compute_faithfulness_ratio,
    compute_hit_rate_at_k,
    compute_mrr,
    compute_precision_at_k,
    compute_recall_at_k,
    compute_unsupported_claim_rate,
    compute_variation_preservation,
)

__all__ = [
    "AggregateMetrics",
    "EvaluationQueryPrediction",
    "EvaluationReport",
    "EvaluationRunner",
    "compute_average_precision",
    "compute_citation_precision",
    "compute_citation_recall",
    "compute_faithfulness_ratio",
    "compute_hit_rate_at_k",
    "compute_mrr",
    "compute_precision_at_k",
    "compute_recall_at_k",
    "compute_unsupported_claim_rate",
    "compute_variation_preservation",
]
