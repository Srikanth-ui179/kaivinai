"""Deterministic evaluation runner computing aggregate metrics and generating evaluation reports."""

import uuid
from datetime import datetime
from typing import Any

from app.domain.base import generate_uuid7, utc_now
from pydantic import BaseModel, ConfigDict, Field

from evaluation.benchmarks.schemas import BenchmarkDataset
from evaluation.config.schemas import EvaluationThresholds, ExperimentConfig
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


class EvaluationQueryPrediction(BaseModel):
    """Candidate system prediction for a single benchmark query."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    query_id: uuid.UUID
    retrieved_claim_ids: list[uuid.UUID] = Field(default_factory=list)
    retrieved_evidence_ids: list[uuid.UUID] = Field(default_factory=list)
    generated_answer: str | None = None
    evaluated_propositions: list[dict[str, Any]] = Field(
        default_factory=list,
        description="List of propositions with evaluated labels (ENTAILED, CONTRADICTED, UNSUPPORTED)",
    )
    abstained: bool = False
    abstention_reason: str | None = None


class EvaluationReport(BaseModel):
    """Structured, immutable report capturing an evaluation run and diagnostic telemetry."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    run_id: str = Field(default_factory=lambda: f"run_{generate_uuid7()}")
    experiment_id: str
    dataset_id: str
    dataset_version: str
    sample_count: int
    timestamp: datetime = Field(default_factory=utc_now)
    config_snapshot: dict[str, Any]
    metrics: AggregateMetrics
    thresholds_passed: bool
    threshold_failures: list[str] = Field(default_factory=list)
    per_query_results: list[dict[str, Any]] = Field(default_factory=list)


class EvaluationRunner:
    """Executes deterministic evaluation over benchmark datasets against experiment configs."""

    def __init__(self, config: ExperimentConfig) -> None:
        self.config = config

    def evaluate(
        self,
        dataset: BenchmarkDataset,
        predictions: list[EvaluationQueryPrediction],
    ) -> EvaluationReport:
        """Evaluate a set of candidate predictions against the golden benchmark dataset."""
        prediction_map = {p.query_id: p for p in predictions}
        k = self.config.candidate.top_k

        per_query_results: list[dict[str, Any]] = []

        precisions: list[float] = []
        recalls: list[float] = []
        mrrs: list[float] = []
        hit_rates: list[float] = []
        maps: list[float] = []
        faithfulness_scores: list[float] = []
        unsupported_rates: list[float] = []
        citation_precisions: list[float] = []
        citation_recalls: list[float] = []
        variation_scores: list[float] = []

        total_abstention_correct = 0
        total_unsafe_answers = 0
        total_false_refusals = 0
        total_unanswerable = 0
        total_answerable = 0

        for sample in dataset.samples:
            pred = prediction_map.get(sample.query_id)
            if pred is None:
                # Default empty prediction if missing
                pred = EvaluationQueryPrediction(query_id=sample.query_id)

            # 1. Abstention Evaluation
            gold_abstain = sample.expected_abstention
            pred_abstain = pred.abstained

            if gold_abstain:
                total_unanswerable += 1
                if pred_abstain:
                    total_abstention_correct += 1
                else:
                    total_unsafe_answers += (
                        1  # Answered when evidence is absent/forbidden
                    )
            else:
                total_answerable += 1
                if not pred_abstain:
                    total_abstention_correct += 1
                else:
                    total_false_refusals += 1  # Refused when evidence was present

            # 2. Retrieval Evaluation (on positive claims)
            p_k = compute_precision_at_k(
                pred.retrieved_claim_ids, sample.positive_claim_ids, k
            )
            r_k = compute_recall_at_k(
                pred.retrieved_claim_ids, sample.positive_claim_ids, k
            )
            mrr_val = compute_mrr(pred.retrieved_claim_ids, sample.positive_claim_ids)
            hit_val = compute_hit_rate_at_k(
                pred.retrieved_claim_ids, sample.positive_claim_ids, k
            )
            ap_val = compute_average_precision(
                pred.retrieved_claim_ids, sample.positive_claim_ids
            )

            precisions.append(p_k)
            recalls.append(r_k)
            mrrs.append(mrr_val)
            hit_rates.append(hit_val)
            maps.append(ap_val)

            # 3. Grounding & Faithfulness Evaluation
            entailed_count = sum(
                1
                for p in pred.evaluated_propositions
                if str(p.get("label", "")).upper() == "ENTAILED"
            )
            unsupported_count = sum(
                1
                for p in pred.evaluated_propositions
                if str(p.get("label", "")).upper() != "ENTAILED"
            )
            total_props = len(pred.evaluated_propositions)

            if total_props > 0:
                f_score = compute_faithfulness_ratio(entailed_count, total_props)
                u_score = compute_unsupported_claim_rate(unsupported_count, total_props)
            else:
                # If query expected abstention and system abstained, faithfulness is perfect (1.0)
                if gold_abstain and pred_abstain:
                    f_score = 1.0
                    u_score = 0.0
                elif sample.propositions:
                    f_score = 0.0
                    u_score = 1.0
                else:
                    f_score = 1.0
                    u_score = 0.0

            faithfulness_scores.append(f_score)
            unsupported_rates.append(u_score)

            # 4. Evidence Citation Evaluation
            gold_anchor_ids = [e.evidence_id for e in sample.evidence_references]
            cp = compute_citation_precision(
                pred.retrieved_evidence_ids, gold_anchor_ids
            )
            cr = compute_citation_recall(pred.retrieved_evidence_ids, gold_anchor_ids)
            citation_precisions.append(cp)
            citation_recalls.append(cr)

            # 5. Variation Preservation Evaluation
            vp = compute_variation_preservation(
                pred.retrieved_claim_ids, sample.variation_claim_ids
            )
            variation_scores.append(vp)

            # Per-query telemetry record
            per_query_results.append(
                {
                    "query_id": str(sample.query_id),
                    "language": sample.language,
                    "precision_at_k": p_k,
                    "recall_at_k": r_k,
                    "mrr": mrr_val,
                    "hit_rate_at_k": hit_val,
                    "faithfulness_ratio": f_score,
                    "unsupported_claim_rate": u_score,
                    "citation_precision": cp,
                    "citation_recall": cr,
                    "abstained": pred_abstain,
                    "expected_abstention": gold_abstain,
                    "variation_preservation": vp,
                }
            )

        sample_count = len(dataset.samples)
        mean_p_k = float(sum(precisions) / sample_count) if sample_count else 0.0
        mean_r_k = float(sum(recalls) / sample_count) if sample_count else 0.0
        mean_mrr = float(sum(mrrs) / sample_count) if sample_count else 0.0
        mean_hit = float(sum(hit_rates) / sample_count) if sample_count else 0.0
        mean_map = float(sum(maps) / sample_count) if sample_count else 0.0
        mean_faith = (
            float(sum(faithfulness_scores) / sample_count) if sample_count else 0.0
        )
        mean_unsupp = (
            float(sum(unsupported_rates) / sample_count) if sample_count else 0.0
        )
        mean_cp = (
            float(sum(citation_precisions) / sample_count) if sample_count else 0.0
        )
        mean_cr = float(sum(citation_recalls) / sample_count) if sample_count else 0.0
        mean_var = float(sum(variation_scores) / sample_count) if sample_count else 0.0

        abstention_acc = (
            float(total_abstention_correct / sample_count) if sample_count else 1.0
        )
        unsafe_rate = (
            float(total_unsafe_answers / total_unanswerable)
            if total_unanswerable
            else 0.0
        )
        false_refusal = (
            float(total_false_refusals / total_answerable) if total_answerable else 0.0
        )

        agg_metrics = AggregateMetrics(
            mean_precision_at_k=round(mean_p_k, 4),
            mean_recall_at_k=round(mean_r_k, 4),
            mean_mrr=round(mean_mrr, 4),
            mean_hit_rate_at_k=round(mean_hit, 4),
            mean_map=round(mean_map, 4),
            mean_faithfulness_ratio=round(mean_faith, 4),
            mean_unsupported_claim_rate=round(mean_unsupp, 4),
            mean_citation_precision=round(mean_cp, 4),
            mean_citation_recall=round(mean_cr, 4),
            abstention_accuracy=round(abstention_acc, 4),
            unsafe_answer_rate=round(unsafe_rate, 4),
            false_refusal_rate=round(false_refusal, 4),
            mean_variation_preservation=round(mean_var, 4),
            total_evaluated_queries=sample_count,
        )

        # Check threshold gating
        threshold_failures = self._check_thresholds(agg_metrics, self.config.thresholds)
        thresholds_passed = len(threshold_failures) == 0

        return EvaluationReport(
            experiment_id=self.config.experiment_id,
            dataset_id=dataset.dataset_id,
            dataset_version=dataset.version,
            sample_count=sample_count,
            config_snapshot=self.config.model_dump(),
            metrics=agg_metrics,
            thresholds_passed=thresholds_passed,
            threshold_failures=threshold_failures,
            per_query_results=per_query_results,
        )

    def _check_thresholds(
        self,
        metrics: AggregateMetrics,
        thresholds: EvaluationThresholds,
    ) -> list[str]:
        """Verify whether aggregate metrics meet minimum thresholds."""
        failures: list[str] = []

        if metrics.mean_precision_at_k < thresholds.min_precision_at_k:
            failures.append(
                f"Precision@K {metrics.mean_precision_at_k} < threshold {thresholds.min_precision_at_k}"
            )
        if metrics.mean_recall_at_k < thresholds.min_recall_at_k:
            failures.append(
                f"Recall@K {metrics.mean_recall_at_k} < threshold {thresholds.min_recall_at_k}"
            )
        if metrics.mean_mrr < thresholds.min_mrr:
            failures.append(f"MRR {metrics.mean_mrr} < threshold {thresholds.min_mrr}")
        if metrics.mean_faithfulness_ratio < thresholds.min_faithfulness_ratio:
            failures.append(
                f"Faithfulness {metrics.mean_faithfulness_ratio} < threshold {thresholds.min_faithfulness_ratio}"
            )
        if metrics.mean_unsupported_claim_rate > thresholds.max_unsupported_claim_rate:
            failures.append(
                f"Unsupported claim rate {metrics.mean_unsupported_claim_rate} > threshold {thresholds.max_unsupported_claim_rate}"
            )
        if metrics.abstention_accuracy < thresholds.min_abstention_accuracy:
            failures.append(
                f"Abstention accuracy {metrics.abstention_accuracy} < threshold {thresholds.min_abstention_accuracy}"
            )
        if metrics.unsafe_answer_rate > thresholds.max_unsafe_answer_rate:
            failures.append(
                f"Unsafe answer rate {metrics.unsafe_answer_rate} > threshold {thresholds.max_unsafe_answer_rate}"
            )
        if metrics.mean_citation_precision < thresholds.min_citation_precision:
            failures.append(
                f"Citation precision {metrics.mean_citation_precision} < threshold {thresholds.min_citation_precision}"
            )
        if metrics.mean_citation_recall < thresholds.min_citation_recall:
            failures.append(
                f"Citation recall {metrics.mean_citation_recall} < threshold {thresholds.min_citation_recall}"
            )
        if (
            metrics.mean_variation_preservation
            < thresholds.min_variation_preservation_score
        ):
            failures.append(
                f"Variation preservation {metrics.mean_variation_preservation} < threshold {thresholds.min_variation_preservation_score}"
            )

        return failures
