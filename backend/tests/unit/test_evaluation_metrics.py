"""Unit tests for Stage 18 deterministic evaluation metrics."""

from evaluation.runners.metrics import (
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


def test_retrieval_precision_and_recall_at_k() -> None:
    """Verify precision@k and recall@k computation across standard rankings."""
    retrieved = ["c1", "c2", "c3", "c4", "c5"]
    relevant = ["c2", "c5", "c7"]

    # Top-3: c1(x), c2(hit), c3(x) -> 1 hit out of 3 = 1/3
    assert round(compute_precision_at_k(retrieved, relevant, k=3), 4) == round(1 / 3, 4)
    # Recall at 3: 1 hit out of 3 relevant = 1/3
    assert round(compute_recall_at_k(retrieved, relevant, k=3), 4) == round(1 / 3, 4)

    # Top-5: c1(x), c2(hit), c3(x), c4(x), c5(hit) -> 2 hits out of 5 = 2/5 = 0.4
    assert compute_precision_at_k(retrieved, relevant, k=5) == 0.4
    # Recall at 5: 2 hits out of 3 relevant = 2/3
    assert round(compute_recall_at_k(retrieved, relevant, k=5), 4) == round(2 / 3, 4)

    # Edge cases
    assert compute_precision_at_k([], relevant, k=5) == 0.0
    assert compute_recall_at_k([], relevant, k=5) == 0.0
    assert compute_precision_at_k(retrieved, [], k=5) == 0.0
    assert compute_recall_at_k(retrieved, [], k=5) == 0.0


def test_mrr_and_hit_rate() -> None:
    """Verify Mean Reciprocal Rank and Hit Rate calculations."""
    relevant = ["c3"]

    # First relevant item at rank 1 -> MRR = 1.0
    assert compute_mrr(["c3", "c1", "c2"], relevant) == 1.0
    # First relevant item at rank 2 -> MRR = 0.5
    assert compute_mrr(["c1", "c3", "c2"], relevant) == 0.5
    # First relevant item at rank 3 -> MRR = 1/3
    assert round(compute_mrr(["c1", "c2", "c3"], relevant), 4) == round(1 / 3, 4)
    # Not found -> MRR = 0.0
    assert compute_mrr(["c1", "c2", "c4"], relevant) == 0.0

    # Hit Rate at 2
    assert compute_hit_rate_at_k(["c1", "c3"], relevant, k=2) == 1.0
    assert compute_hit_rate_at_k(["c1", "c2"], relevant, k=2) == 0.0


def test_average_precision() -> None:
    """Verify average precision across ranked outputs."""
    retrieved = ["c1", "c2", "c3", "c4"]
    relevant = ["c1", "c3"]
    # Rank 1: c1 -> P=1/1=1.0
    # Rank 2: c2 -> x
    # Rank 3: c3 -> P=2/3=0.6667
    # AP = (1.0 + 2/3) / 2 = 1.6667 / 2 = 0.8333
    expected_ap = (1.0 + (2.0 / 3.0)) / 2.0
    assert round(compute_average_precision(retrieved, relevant), 4) == round(expected_ap, 4)


def test_faithfulness_and_unsupported_claim_rates() -> None:
    """Verify proposition-level faithfulness and unsupported claim ratios."""
    # 4 propositions: 3 entailed, 1 unsupported
    assert compute_faithfulness_ratio(3, 4) == 0.75
    assert compute_unsupported_claim_rate(1, 4) == 0.25

    # 0 propositions (empty/abstention) -> defaults to 1.0 faithfulness, 0.0 unsupported
    assert compute_faithfulness_ratio(0, 0) == 1.0
    assert compute_unsupported_claim_rate(0, 0) == 0.0


def test_citation_precision_and_recall() -> None:
    """Verify citation precision and recall for evidence anchors."""
    cited = ["a1", "a2"]
    gold = ["a1", "a3"]

    # Precision: 1 hit out of 2 cited = 0.5
    assert compute_citation_precision(cited, gold) == 0.5
    # Recall: 1 hit out of 2 gold = 0.5
    assert compute_citation_recall(cited, gold) == 0.5


def test_variation_preservation_score() -> None:
    """Verify variation preservation score detects multi-artisan consensus collapsing."""
    gold_variants = ["var_workshop_a", "var_workshop_b"]

    # Both preserved
    assert (
        compute_variation_preservation(["var_workshop_a", "var_workshop_b"], gold_variants) == 1.0
    )
    # Collapsed to only one workshop
    assert compute_variation_preservation(["var_workshop_a"], gold_variants) == 0.5
    # Neither preserved
    assert compute_variation_preservation(["unrelated_claim"], gold_variants) == 0.0
    # Empty gold variants -> 1.0 (no variations required)
    assert compute_variation_preservation(["claim1"], []) == 1.0


def test_ndcg_at_k_calculation() -> None:
    """Verify Normalized Discounted Cumulative Gain at K (nDCG@K)."""
    from evaluation.runners.metrics import compute_ndcg_at_k

    # Perfect ranking: [c1, c2] where both are relevant
    retrieved = ["c1", "c2", "c3"]
    relevant = ["c1", "c2"]
    assert compute_ndcg_at_k(retrieved, relevant, k=3) == 1.0

    # Inverted ranking: [c3, c2, c1]
    inverted = ["c3", "c2", "c1"]
    ndcg_inv = compute_ndcg_at_k(inverted, relevant, k=3)
    assert 0.68 < ndcg_inv < 0.71

    # Edge cases
    assert compute_ndcg_at_k([], ["c1"], k=5) == 0.0
    assert compute_ndcg_at_k(["c1"], [], k=5) == 0.0
    assert compute_ndcg_at_k([], [], k=5) == 1.0
    assert compute_ndcg_at_k(["c1"], ["c1"], k=0) == 0.0


def test_modality_entailment_and_violation_metrics() -> None:
    """Verify modality entailment score and violation rate computations."""
    from evaluation.runners.metrics import (
        compute_modality_entailment_score,
        compute_modality_violation_rate,
    )

    # 4 evaluated modalities: 3 corroborated, 1 violated
    assert compute_modality_entailment_score(3, 4) == 0.75
    assert compute_modality_violation_rate(1, 4) == 0.25

    # 0 evaluations (no modality constraints) -> 1.0 score, 0.0 violations
    assert compute_modality_entailment_score(0, 0) == 1.0
    assert compute_modality_violation_rate(0, 0) == 0.0


def test_terminology_preservation_and_proposition_fidelity() -> None:
    """Verify vernacular terminology preservation rate and proposition fidelity score."""
    from evaluation.runners.metrics import (
        compute_proposition_fidelity_score,
        compute_terminology_preservation_rate,
    )

    # Terminology preservation: 3 expected, 2 preserved
    assert round(compute_terminology_preservation_rate(2, 3), 4) == round(2.0 / 3.0, 4)
    # Zero expected terms -> 1.0
    assert compute_terminology_preservation_rate(0, 0) == 1.0

    # Proposition fidelity: 4 propositions, 3 pass without defects
    assert compute_proposition_fidelity_score(3, 4) == 0.75
    # Zero propositions -> 1.0
    assert compute_proposition_fidelity_score(0, 0) == 1.0


def test_governance_violation_rate() -> None:
    """Verify governance violation rate calculation."""
    from evaluation.runners.metrics import compute_governance_violation_rate

    # 10 queries, 1 violation
    assert compute_governance_violation_rate(1, 10) == 0.10
    # 10 queries, 0 violations
    assert compute_governance_violation_rate(0, 10) == 0.0
    # 0 queries
    assert compute_governance_violation_rate(0, 0) == 0.0
