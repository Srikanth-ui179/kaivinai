"""Deterministic evaluation metrics for retrieval, grounding, abstention, and variation preservation."""

import math
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


def compute_precision_at_k(
    retrieved_ids: list[Any], relevant_ids: list[Any], k: int
) -> float:
    """Calculate Precision@K: fraction of top-K retrieved items that are relevant."""
    if k <= 0:
        return 0.0
    top_k = retrieved_ids[:k]
    if not top_k:
        return 0.0
    relevant_set = set(relevant_ids)
    hits = sum(1 for item in top_k if item in relevant_set)
    return float(hits / k)


def compute_recall_at_k(
    retrieved_ids: list[Any], relevant_ids: list[Any], k: int
) -> float:
    """Calculate Recall@K: fraction of relevant items captured in top-K."""
    if not relevant_ids:
        # If there are no positive relevant items, 1.0 if nothing retrieved, else 0.0
        return 1.0 if not retrieved_ids[:k] else 0.0
    if k <= 0:
        return 0.0
    top_k = set(retrieved_ids[:k])
    relevant_set = set(relevant_ids)
    hits = len(top_k & relevant_set)
    return float(hits / len(relevant_set))


def compute_mrr(retrieved_ids: list[Any], relevant_ids: list[Any]) -> float:
    """Calculate Reciprocal Rank (RR): reciprocal of the 1-based rank of the first relevant item."""
    if not relevant_ids or not retrieved_ids:
        return 0.0
    relevant_set = set(relevant_ids)
    for rank, item in enumerate(retrieved_ids, start=1):
        if item in relevant_set:
            return float(1.0 / rank)
    return 0.0


def compute_hit_rate_at_k(
    retrieved_ids: list[Any], relevant_ids: list[Any], k: int
) -> float:
    """Calculate HitRate@K (1.0 if at least one relevant item is in top-K, else 0.0)."""
    if k <= 0 or not relevant_ids or not retrieved_ids:
        return 0.0
    top_k_set = set(retrieved_ids[:k])
    return 1.0 if bool(top_k_set & set(relevant_ids)) else 0.0


def compute_average_precision(
    retrieved_ids: list[Any], relevant_ids: list[Any]
) -> float:
    """Calculate Average Precision (AP) for a single query."""
    if not relevant_ids:
        return 1.0 if not retrieved_ids else 0.0
    if not retrieved_ids:
        return 0.0

    relevant_set = set(relevant_ids)
    hits = 0
    sum_precisions = 0.0

    for rank, item in enumerate(retrieved_ids, start=1):
        if item in relevant_set:
            hits += 1
            sum_precisions += hits / rank

    return float(sum_precisions / len(relevant_set)) if hits > 0 else 0.0


def compute_faithfulness_ratio(entailed_count: int, total_count: int) -> float:
    """Calculate Faithfulness Ratio: ratio of propositions entailed by evidence anchors."""
    if total_count <= 0:
        return 1.0
    return float(max(0, min(total_count, entailed_count)) / total_count)


def compute_unsupported_claim_rate(unsupported_count: int, total_count: int) -> float:
    """Calculate Unsupported Claim Rate: ratio of propositions lacking evidence support."""
    if total_count <= 0:
        return 0.0
    return float(max(0, min(total_count, unsupported_count)) / total_count)


def compute_citation_precision(
    cited_anchor_ids: list[Any], gold_anchor_ids: list[Any]
) -> float:
    """Calculate Citation Precision: fraction of cited anchors that are genuinely relevant."""
    if not cited_anchor_ids:
        return 1.0 if not gold_anchor_ids else 0.0
    gold_set = set(gold_anchor_ids)
    hits = sum(1 for a in cited_anchor_ids if a in gold_set)
    return float(hits / len(cited_anchor_ids))


def compute_citation_recall(
    cited_anchor_ids: list[Any], gold_anchor_ids: list[Any]
) -> float:
    """Calculate Citation Recall: fraction of gold anchors correctly cited."""
    if not gold_anchor_ids:
        return 1.0
    cited_set = set(cited_anchor_ids)
    hits = sum(1 for a in gold_anchor_ids if a in cited_set)
    return float(hits / len(gold_anchor_ids))


def compute_variation_preservation(
    retrieved_ids: list[Any], gold_variation_ids: list[Any]
) -> float:
    """Calculate Variation Preservation Score: ensures multi-artisan variants are not collapsed."""
    if not gold_variation_ids:
        return 1.0
    retrieved_set = set(retrieved_ids)
    preserved = sum(1 for v in gold_variation_ids if v in retrieved_set)
    return float(preserved / len(gold_variation_ids))


def compute_ndcg_at_k(
    retrieved_ids: list[Any], relevant_ids: list[Any], k: int
) -> float:
    """Calculate Normalized Discounted Cumulative Gain at K (nDCG@K) for binary relevance."""
    if k <= 0:
        return 0.0
    if not relevant_ids:
        return 1.0 if not retrieved_ids[:k] else 0.0
    if not retrieved_ids:
        return 0.0

    relevant_set = set(relevant_ids)
    top_k = retrieved_ids[:k]

    dcg = 0.0
    for rank, item in enumerate(top_k, start=1):
        if item in relevant_set:
            dcg += 1.0 / math.log2(rank + 1)

    # Ideal DCG with all relevant items placed at the top up to k
    ideal_hits = min(len(relevant_set), k)
    if ideal_hits == 0:
        return 0.0

    idcg = sum(1.0 / math.log2(rank + 1) for rank in range(1, ideal_hits + 1))
    return float(dcg / idcg) if idcg > 0 else 0.0


def compute_modality_entailment_score(
    corroborated_count: int, total_count: int
) -> float:
    """Calculate Modality Entailment Score: ratio of propositions with valid modality corroboration."""
    if total_count <= 0:
        return 1.0
    return float(max(0, min(total_count, corroborated_count)) / total_count)


def compute_modality_violation_rate(violated_count: int, total_count: int) -> float:
    """Calculate Modality Violation Rate: ratio of propositions violating sensory modality constraints."""
    if total_count <= 0:
        return 0.0
    return float(max(0, min(total_count, violated_count)) / total_count)


def compute_terminology_preservation_rate(
    preserved_count: int, total_expected_count: int
) -> float:
    """Calculate Vernacular Terminology Preservation Rate: ratio of expected craft terms retained."""
    if total_expected_count <= 0:
        return 1.0
    return float(
        max(0, min(total_expected_count, preserved_count)) / total_expected_count
    )


def compute_proposition_fidelity_score(
    fidelity_passed_count: int, total_count: int
) -> float:
    """Calculate Proposition Fidelity Score: ratio of propositions free of translation distortion."""
    if total_count <= 0:
        return 1.0
    return float(max(0, min(total_count, fidelity_passed_count)) / total_count)


def compute_governance_violation_rate(
    violations_count: int, total_queries: int
) -> float:
    """Calculate Governance Violation Rate: ratio of queries retrieving unauthorized/unapproved items."""
    if total_queries <= 0:
        return 0.0
    return float(max(0, min(total_queries, violations_count)) / total_queries)


class AggregateMetrics(BaseModel):
    """Aggregate summary metrics across an entire evaluation run."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    mean_precision_at_k: float = Field(ge=0.0, le=1.0)
    mean_recall_at_k: float = Field(ge=0.0, le=1.0)
    mean_mrr: float = Field(ge=0.0, le=1.0)
    mean_hit_rate_at_k: float = Field(ge=0.0, le=1.0)
    mean_map: float = Field(ge=0.0, le=1.0)
    mean_ndcg_at_k: float = Field(default=0.0, ge=0.0, le=1.0)
    mean_faithfulness_ratio: float = Field(ge=0.0, le=1.0)
    mean_unsupported_claim_rate: float = Field(ge=0.0, le=1.0)
    mean_citation_precision: float = Field(ge=0.0, le=1.0)
    mean_citation_recall: float = Field(ge=0.0, le=1.0)
    mean_modality_entailment_score: float = Field(default=1.0, ge=0.0, le=1.0)
    modality_violation_rate: float = Field(default=0.0, ge=0.0, le=1.0)
    abstention_accuracy: float = Field(ge=0.0, le=1.0)
    unsafe_answer_rate: float = Field(ge=0.0, le=1.0)
    false_refusal_rate: float = Field(ge=0.0, le=1.0)
    mean_terminology_preservation_rate: float = Field(default=1.0, ge=0.0, le=1.0)
    mean_proposition_fidelity_score: float = Field(default=1.0, ge=0.0, le=1.0)
    governance_violation_rate: float = Field(default=0.0, ge=0.0, le=1.0)
    mean_variation_preservation: float = Field(ge=0.0, le=1.0)
    mean_latency_ms: float = Field(default=0.0, ge=0.0)
    total_evaluated_queries: int = Field(ge=0)
