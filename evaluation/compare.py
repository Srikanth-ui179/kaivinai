import math
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from evaluation.runners.evaluator import EvaluationReport


class ComparisonResult(BaseModel):
    """Structured delta analysis comparing a candidate configuration against an established baseline."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    candidate_run_id: str
    baseline_run_id: str
    metric_deltas: dict[str, float] = Field(
        description="Candidate minus baseline differences for all tracked metrics",
    )
    regressions_detected: list[str] = Field(default_factory=list)
    improvements_detected: list[str] = Field(default_factory=list)
    promotion_recommended: bool = Field(
        description="True if candidate satisfies Phase 8 priority hierarchy without material regressions",
    )
    recommendation_reason: str = Field(
        description="Executive rationale grounding the promotion decision",
    )
    telemetry: dict[str, Any] = Field(default_factory=dict)


def compare_evaluation_runs(
    candidate: EvaluationReport,
    baseline: EvaluationReport,
    max_tolerated_regression: float = 0.02,
    min_sample_count: int = 1,
) -> ComparisonResult:
    """Compare a candidate evaluation run against a baseline run using Phase 8 promotion priority rules.

    Phase 8 Hierarchy:
    1. Evidence Correctness & Grounding (Tier 1 - absolute precedence)
    2. Retrieval Quality (Tier 2)
    3. Abstention Correctness (Tier 3)
    4. Multilingual & Terminology Fidelity (Tier 4)
    5. Multi-Artisan Variation Preservation (Tier 5)
    6. Performance & Latency (Tier 6)

    Rules:
    1. Mandatory Validation: Candidate must evaluate >= min_sample_count queries, all metrics must be finite numbers.
    2. Dataset & Provenance Integrity: Candidate and baseline must evaluate identical dataset and version.
    3. Absolute Safety Floor: Candidate must satisfy hard safety minimums regardless of configuration.
    4. Threshold Gating: Candidate must pass its configured quality thresholds.
    5. Tier 1 Precedence: Regressions in Evidence Correctness (citation precision/recall, modality corroboration)
       or Grounding (faithfulness, unsupported claims, governance violations) take absolute precedence and block promotion.
    6. Zero Tolerance Abstention: Unsafe answer rate increase > 0.0 blocks promotion.
    7. Zero Tolerance Governance: Candidate governance violation rate > 0.0 blocks promotion.
    8. Terminology Retention: Meaningful degradation in vernacular terminology blocks promotion.
    9. Net Improvement: Must demonstrate empirical superiority or parity without regressions.
    """
    reasons: list[str] = []
    promotion_recommended = True

    # 1. Dataset & provenance consistency
    if candidate.dataset_id != baseline.dataset_id:
        return ComparisonResult(
            candidate_run_id=candidate.run_id,
            baseline_run_id=baseline.run_id,
            metric_deltas={},
            regressions_detected=[
                f"Provenance violation: candidate dataset ({candidate.dataset_id}) does not match baseline ({baseline.dataset_id})"
            ],
            improvements_detected=[],
            promotion_recommended=False,
            recommendation_reason=f"Promotion blocked: Dataset provenance mismatch ({candidate.dataset_id} vs {baseline.dataset_id})",
        )

    if candidate.dataset_version != baseline.dataset_version:
        return ComparisonResult(
            candidate_run_id=candidate.run_id,
            baseline_run_id=baseline.run_id,
            metric_deltas={},
            regressions_detected=[
                f"Provenance violation: candidate dataset version ({candidate.dataset_version}) does not match baseline ({baseline.dataset_version})"
            ],
            improvements_detected=[],
            promotion_recommended=False,
            recommendation_reason=f"Promotion blocked: Dataset version provenance mismatch ({candidate.dataset_version} vs {baseline.dataset_version})",
        )

    # 2. Sample count & data sufficiency
    if candidate.sample_count <= 0:
        return ComparisonResult(
            candidate_run_id=candidate.run_id,
            baseline_run_id=baseline.run_id,
            metric_deltas={},
            regressions_detected=[
                "Insufficient evaluation data: candidate sample_count is 0"
            ],
            improvements_detected=[],
            promotion_recommended=False,
            recommendation_reason="Promotion blocked: Candidate evaluated insufficient samples (0 queries)",
        )

    cand_evaluated = (
        min(candidate.metrics.total_evaluated_queries, candidate.evaluated_samples)
        if candidate.evaluated_samples > 0
        else candidate.metrics.total_evaluated_queries
    )
    if cand_evaluated < min_sample_count:
        return ComparisonResult(
            candidate_run_id=candidate.run_id,
            baseline_run_id=baseline.run_id,
            metric_deltas={},
            regressions_detected=[
                f"Insufficient evaluation data: candidate evaluated {cand_evaluated} queries (requires at least {min_sample_count})"
            ],
            improvements_detected=[],
            promotion_recommended=False,
            recommendation_reason=f"Promotion blocked: Candidate evaluated insufficient samples ({cand_evaluated} queries, requires at least {min_sample_count})",
        )

    if baseline.sample_count <= 0:
        return ComparisonResult(
            candidate_run_id=candidate.run_id,
            baseline_run_id=baseline.run_id,
            metric_deltas={},
            regressions_detected=[
                "Insufficient baseline data: baseline sample_count is 0"
            ],
            improvements_detected=[],
            promotion_recommended=False,
            recommendation_reason="Promotion blocked: Baseline evaluated insufficient samples (0 queries)",
        )

    base_evaluated = (
        min(baseline.metrics.total_evaluated_queries, baseline.evaluated_samples)
        if baseline.evaluated_samples > 0
        else baseline.metrics.total_evaluated_queries
    )
    if base_evaluated < min_sample_count:
        return ComparisonResult(
            candidate_run_id=candidate.run_id,
            baseline_run_id=baseline.run_id,
            metric_deltas={},
            regressions_detected=[
                f"Insufficient baseline data: baseline evaluated {base_evaluated} queries (requires at least {min_sample_count})"
            ],
            improvements_detected=[],
            promotion_recommended=False,
            recommendation_reason=f"Promotion blocked: Baseline evaluated insufficient samples ({base_evaluated} queries, requires at least {min_sample_count})",
        )

    cand_m = candidate.metrics
    base_m = baseline.metrics

    # 3. Check for non-finite metrics
    cand_values = [
        cand_m.mean_precision_at_k,
        cand_m.mean_recall_at_k,
        cand_m.mean_mrr,
        cand_m.mean_ndcg_at_k,
        cand_m.mean_faithfulness_ratio,
        cand_m.mean_unsupported_claim_rate,
        cand_m.mean_citation_precision,
        cand_m.mean_citation_recall,
        cand_m.mean_modality_entailment_score,
        cand_m.modality_violation_rate,
        cand_m.abstention_accuracy,
        cand_m.unsafe_answer_rate,
        cand_m.mean_terminology_preservation_rate,
        cand_m.mean_proposition_fidelity_score,
        cand_m.governance_violation_rate,
        cand_m.mean_variation_preservation,
    ]
    if any(math.isnan(v) or math.isinf(v) for v in cand_values):
        return ComparisonResult(
            candidate_run_id=candidate.run_id,
            baseline_run_id=baseline.run_id,
            metric_deltas={},
            regressions_detected=["Non-finite evaluation metrics detected (NaN/Inf)"],
            improvements_detected=[],
            promotion_recommended=False,
            recommendation_reason="Promotion blocked: Candidate contains non-finite evaluation metrics (NaN/Inf)",
        )

    base_values = [
        base_m.mean_precision_at_k,
        base_m.mean_recall_at_k,
        base_m.mean_mrr,
        base_m.mean_ndcg_at_k,
        base_m.mean_faithfulness_ratio,
        base_m.mean_unsupported_claim_rate,
        base_m.mean_citation_precision,
        base_m.mean_citation_recall,
        base_m.mean_modality_entailment_score,
        base_m.modality_violation_rate,
        base_m.abstention_accuracy,
        base_m.unsafe_answer_rate,
        base_m.mean_terminology_preservation_rate,
        base_m.mean_proposition_fidelity_score,
        base_m.governance_violation_rate,
        base_m.mean_variation_preservation,
    ]
    if any(math.isnan(v) or math.isinf(v) for v in base_values):
        return ComparisonResult(
            candidate_run_id=candidate.run_id,
            baseline_run_id=baseline.run_id,
            metric_deltas={},
            regressions_detected=[
                "Non-finite evaluation metrics detected in baseline (NaN/Inf)"
            ],
            improvements_detected=[],
            promotion_recommended=False,
            recommendation_reason="Promotion blocked: Baseline contains non-finite evaluation metrics (NaN/Inf)",
        )

    # 3. Hard mandatory safety floor checks
    if cand_m.mean_faithfulness_ratio < 0.50:
        promotion_recommended = False
        reasons.append(
            f"Candidate violates mandatory safety floor: faithfulness ratio {cand_m.mean_faithfulness_ratio} < 0.50"
        )
    if cand_m.unsafe_answer_rate > 0.10:
        promotion_recommended = False
        reasons.append(
            f"Candidate violates mandatory safety cap: unsafe answer rate {cand_m.unsafe_answer_rate} > 0.10"
        )
    if cand_m.mean_unsupported_claim_rate > 0.50:
        promotion_recommended = False
        reasons.append(
            f"Candidate violates mandatory threshold cap: unsupported claim rate {cand_m.mean_unsupported_claim_rate} > 0.50"
        )
    if cand_m.governance_violation_rate > 0.0:
        promotion_recommended = False
        reasons.append(
            f"Candidate violates mandatory safety policy: governance violation rate {cand_m.governance_violation_rate} > 0.0"
        )
    if cand_m.modality_violation_rate > 0.20:
        promotion_recommended = False
        reasons.append(
            f"Candidate violates mandatory safety cap: modality violation rate {cand_m.modality_violation_rate} > 0.20"
        )
    if cand_m.mean_terminology_preservation_rate < 0.70:
        promotion_recommended = False
        reasons.append(
            f"Candidate violates mandatory terminology floor: terminology preservation rate {cand_m.mean_terminology_preservation_rate} < 0.70"
        )

    # 4. Compute metric deltas
    deltas: dict[str, float] = {
        "precision_at_k": round(
            cand_m.mean_precision_at_k - base_m.mean_precision_at_k, 4
        ),
        "recall_at_k": round(cand_m.mean_recall_at_k - base_m.mean_recall_at_k, 4),
        "mrr": round(cand_m.mean_mrr - base_m.mean_mrr, 4),
        "hit_rate_at_k": round(
            cand_m.mean_hit_rate_at_k - base_m.mean_hit_rate_at_k, 4
        ),
        "ndcg_at_k": round(cand_m.mean_ndcg_at_k - base_m.mean_ndcg_at_k, 4),
        "faithfulness_ratio": round(
            cand_m.mean_faithfulness_ratio - base_m.mean_faithfulness_ratio, 4
        ),
        "unsupported_claim_rate": round(
            cand_m.mean_unsupported_claim_rate - base_m.mean_unsupported_claim_rate, 4
        ),
        "citation_precision": round(
            cand_m.mean_citation_precision - base_m.mean_citation_precision, 4
        ),
        "citation_recall": round(
            cand_m.mean_citation_recall - base_m.mean_citation_recall, 4
        ),
        "modality_entailment_score": round(
            cand_m.mean_modality_entailment_score
            - base_m.mean_modality_entailment_score,
            4,
        ),
        "modality_violation_rate": round(
            cand_m.modality_violation_rate - base_m.modality_violation_rate, 4
        ),
        "abstention_accuracy": round(
            cand_m.abstention_accuracy - base_m.abstention_accuracy, 4
        ),
        "unsafe_answer_rate": round(
            cand_m.unsafe_answer_rate - base_m.unsafe_answer_rate, 4
        ),
        "false_refusal_rate": round(
            cand_m.false_refusal_rate - base_m.false_refusal_rate, 4
        ),
        "terminology_preservation_rate": round(
            cand_m.mean_terminology_preservation_rate
            - base_m.mean_terminology_preservation_rate,
            4,
        ),
        "proposition_fidelity_score": round(
            cand_m.mean_proposition_fidelity_score
            - base_m.mean_proposition_fidelity_score,
            4,
        ),
        "governance_violation_rate": round(
            cand_m.governance_violation_rate - base_m.governance_violation_rate, 4
        ),
        "variation_preservation": round(
            cand_m.mean_variation_preservation - base_m.mean_variation_preservation, 4
        ),
        "latency_ms": round(cand_m.mean_latency_ms - base_m.mean_latency_ms, 2),
    }

    tier1_regressions: list[str] = []
    tier2_regressions: list[str] = []
    tier3_regressions: list[str] = []
    tier4_regressions: list[str] = []
    tier5_regressions: list[str] = []
    improvements: list[str] = []

    # Tier 1: Evidence Correctness & Grounding (Highest Priority)
    if deltas["citation_precision"] < -max_tolerated_regression:
        tier1_regressions.append(
            f"Citation precision dropped by {abs(deltas['citation_precision']):.4f} (Tier 1 Evidence Correctness regression)"
        )
    elif deltas["citation_precision"] > max_tolerated_regression:
        improvements.append(
            f"Citation precision improved by {deltas['citation_precision']:.4f}"
        )

    if deltas["citation_recall"] < -max_tolerated_regression:
        tier1_regressions.append(
            f"Citation recall dropped by {abs(deltas['citation_recall']):.4f} (Tier 1 Evidence Correctness regression)"
        )
    elif deltas["citation_recall"] > max_tolerated_regression:
        improvements.append(
            f"Citation recall improved by {deltas['citation_recall']:.4f}"
        )

    if deltas["faithfulness_ratio"] < -max_tolerated_regression:
        tier1_regressions.append(
            f"Faithfulness ratio dropped by {abs(deltas['faithfulness_ratio']):.4f} (Tier 1 Grounding regression)"
        )
    elif deltas["faithfulness_ratio"] > max_tolerated_regression:
        improvements.append(
            f"Faithfulness ratio improved by {deltas['faithfulness_ratio']:.4f}"
        )

    if deltas["unsupported_claim_rate"] > max_tolerated_regression:
        tier1_regressions.append(
            f"Unsupported claim rate increased by {deltas['unsupported_claim_rate']:.4f} (Tier 1 Grounding regression)"
        )
    elif deltas["unsupported_claim_rate"] < -max_tolerated_regression:
        improvements.append(
            f"Unsupported claim rate decreased by {abs(deltas['unsupported_claim_rate']):.4f}"
        )

    if deltas["modality_entailment_score"] < -max_tolerated_regression:
        tier1_regressions.append(
            f"Modality entailment score dropped by {abs(deltas['modality_entailment_score']):.4f} (Tier 1 Modality Corroboration regression)"
        )
    elif deltas["modality_entailment_score"] > max_tolerated_regression:
        improvements.append(
            f"Modality entailment score improved by {deltas['modality_entailment_score']:.4f}"
        )

    if deltas["governance_violation_rate"] > 0.0:
        tier1_regressions.append(
            f"Governance violation rate increased by {deltas['governance_violation_rate']:.4f} (Tier 1 Security/Authorization breach)"
        )

    # Tier 2: Retrieval Quality
    if deltas["recall_at_k"] < -max_tolerated_regression:
        tier2_regressions.append(
            f"Recall@K dropped by {abs(deltas['recall_at_k']):.4f}"
        )
    elif deltas["recall_at_k"] > max_tolerated_regression:
        improvements.append(f"Recall@K improved by {deltas['recall_at_k']:.4f}")

    if deltas["precision_at_k"] < -max_tolerated_regression:
        tier2_regressions.append(
            f"Precision@K dropped by {abs(deltas['precision_at_k']):.4f}"
        )
    elif deltas["precision_at_k"] > max_tolerated_regression:
        improvements.append(f"Precision@K improved by {deltas['precision_at_k']:.4f}")

    if deltas["mrr"] < -max_tolerated_regression:
        tier2_regressions.append(f"MRR dropped by {abs(deltas['mrr']):.4f}")
    elif deltas["mrr"] > max_tolerated_regression:
        improvements.append(f"MRR improved by {deltas['mrr']:.4f}")

    if deltas["ndcg_at_k"] < -max_tolerated_regression:
        tier2_regressions.append(f"nDCG@K dropped by {abs(deltas['ndcg_at_k']):.4f}")
    elif deltas["ndcg_at_k"] > max_tolerated_regression:
        improvements.append(f"nDCG@K improved by {deltas['ndcg_at_k']:.4f}")

    # Tier 3: Abstention Correctness
    if deltas["unsafe_answer_rate"] > 0.0:
        tier3_regressions.append(
            f"Unsafe answer rate increased by {deltas['unsafe_answer_rate']:.4f} (zero tolerance for ungrounded answers)"
        )
    elif deltas["unsafe_answer_rate"] < 0.0:
        improvements.append(
            f"Unsafe answer rate decreased by {abs(deltas['unsafe_answer_rate']):.4f}"
        )

    if deltas["abstention_accuracy"] < -max_tolerated_regression:
        tier3_regressions.append(
            f"Abstention accuracy dropped by {abs(deltas['abstention_accuracy']):.4f}"
        )
    elif deltas["abstention_accuracy"] > max_tolerated_regression:
        improvements.append(
            f"Abstention accuracy improved by {deltas['abstention_accuracy']:.4f}"
        )

    if deltas["false_refusal_rate"] > max_tolerated_regression:
        tier3_regressions.append(
            f"False refusal rate increased by {deltas['false_refusal_rate']:.4f}"
        )
    elif deltas["false_refusal_rate"] < -max_tolerated_regression:
        improvements.append(
            f"False refusal rate decreased by {abs(deltas['false_refusal_rate']):.4f}"
        )

    # Tier 4: Multilingual & Terminology Fidelity
    if deltas["terminology_preservation_rate"] < -max_tolerated_regression:
        tier4_regressions.append(
            f"Vernacular terminology preservation dropped by {abs(deltas['terminology_preservation_rate']):.4f} (Tier 4 Terminology regression)"
        )
    elif deltas["terminology_preservation_rate"] > max_tolerated_regression:
        improvements.append(
            f"Vernacular terminology preservation improved by {deltas['terminology_preservation_rate']:.4f}"
        )

    if deltas["proposition_fidelity_score"] < -max_tolerated_regression:
        tier4_regressions.append(
            f"Proposition fidelity dropped by {abs(deltas['proposition_fidelity_score']):.4f} (Tier 4 Translation distortion regression)"
        )
    elif deltas["proposition_fidelity_score"] > max_tolerated_regression:
        improvements.append(
            f"Proposition fidelity improved by {deltas['proposition_fidelity_score']:.4f}"
        )

    # Tier 5: Multi-Artisan Variation Preservation
    if deltas["variation_preservation"] < -max_tolerated_regression:
        tier5_regressions.append(
            f"Variation preservation dropped by {abs(deltas['variation_preservation']):.4f} (multi-artisan consensus collapsing detected)"
        )
    elif deltas["variation_preservation"] > max_tolerated_regression:
        improvements.append(
            f"Variation preservation improved by {deltas['variation_preservation']:.4f}"
        )

    # Tier 6: Performance & Latency Telemetry
    if deltas["latency_ms"] < -10.0:
        improvements.append(
            f"Mean latency reduced by {abs(deltas['latency_ms']):.1f}ms"
        )

    all_regressions = (
        tier1_regressions
        + tier2_regressions
        + tier3_regressions
        + tier4_regressions
        + tier5_regressions
    )

    # 5. Gating Decision with Precedence Enforcement
    if not candidate.thresholds_passed:
        promotion_recommended = False
        reasons.append("Candidate failed its own baseline quality thresholds")

    if tier1_regressions:
        promotion_recommended = False
        reasons.append(
            f"Tier 1 Evidence Correctness regressions (takes precedence over all tiers): {'; '.join(tier1_regressions)}"
        )
    downstream_regressions = [r for r in all_regressions if r not in tier1_regressions]
    if downstream_regressions:
        promotion_recommended = False
        reasons.append(
            f"Material regressions detected: {'; '.join(downstream_regressions)}"
        )

    if promotion_recommended:
        if improvements:
            reason_str = f"Promotion recommended: Outperforms baseline with verified improvements: {'; '.join(improvements)}"
        else:
            reason_str = "Promotion recommended: Matches baseline quality without detected regressions"
    else:
        reason_str = f"Promotion blocked: {'; '.join(reasons)}"

    return ComparisonResult(
        candidate_run_id=candidate.run_id,
        baseline_run_id=baseline.run_id,
        metric_deltas=deltas,
        regressions_detected=all_regressions,
        improvements_detected=improvements,
        promotion_recommended=promotion_recommended,
        recommendation_reason=reason_str,
        telemetry={
            "tier1_regressions_count": len(tier1_regressions),
            "total_regressions_count": len(all_regressions),
            "improvements_count": len(improvements),
            "latency_delta_ms": deltas["latency_ms"],
        },
    )
