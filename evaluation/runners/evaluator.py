"""Deterministic evaluation runner computing aggregate metrics and generating evaluation reports."""

import uuid
from datetime import datetime
from typing import Any, Literal

from app.domain.base import generate_uuid7, utc_now
from pydantic import BaseModel, ConfigDict, Field

from evaluation.benchmarks.schemas import BenchmarkDataset
from evaluation.config.schemas import EvaluationThresholds, ExperimentConfig
from evaluation.runners.metrics import (
    AggregateMetrics,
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
    modality_evaluations: list[dict[str, Any]] = Field(
        default_factory=list,
        description="Evaluated modality corroborations (modality, corroborated, reason)",
    )
    detected_terms: list[str] = Field(
        default_factory=list,
        description="Craft terms detected in the generated answer",
    )
    fidelity_defects: list[str] = Field(
        default_factory=list,
        description="Propositional translation defects detected",
    )
    governance_violations: list[str] = Field(
        default_factory=list,
        description="Detected unauthorized or unapproved candidate claims",
    )
    latency_ms: float = Field(
        default=0.0,
        ge=0.0,
        description="Inference or round-trip execution latency in milliseconds",
    )
    status: Literal["EVALUATED", "FAILED", "SKIPPED", "EXCLUDED"] = Field(
        default="EVALUATED",
        description="Execution status for this benchmark query",
    )
    error_message: str | None = Field(
        default=None,
        description="Diagnostic error message if status is FAILED, SKIPPED, or EXCLUDED",
    )


class EvaluationReport(BaseModel):
    """Structured, immutable report capturing an evaluation run and diagnostic telemetry."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    run_id: str = Field(default_factory=lambda: f"run_{generate_uuid7()}")
    experiment_id: str
    dataset_id: str
    dataset_version: str
    sample_count: int
    evaluated_samples: int = Field(
        default=0,
        ge=0,
        description="Count of benchmark queries evaluated",
    )
    failed_samples: int = Field(
        default=0,
        ge=0,
        description="Count of queries that failed execution or evaluation",
    )
    skipped_samples: int = Field(
        default=0,
        ge=0,
        description="Count of queries skipped during evaluation",
    )
    excluded_samples: int = Field(
        default=0,
        ge=0,
        description="Count of queries excluded due to governance/consent",
    )
    timestamp: datetime = Field(default_factory=utc_now)
    config_snapshot: dict[str, Any]
    metrics: AggregateMetrics
    thresholds_passed: bool
    threshold_failures: list[str] = Field(default_factory=list)
    per_query_results: list[dict[str, Any]] = Field(default_factory=list)
    system_provenance: dict[str, Any] = Field(
        default_factory=dict,
        description="Model versions, git commit, and system identity provenance",
    )
    error_classifications: dict[str, int] = Field(
        default_factory=dict,
        description="Frequency distribution of actionable Phase 8 error classification codes",
    )


class EvaluationRunner:
    """Executes deterministic evaluation over benchmark datasets against experiment configs."""

    def __init__(self, config: ExperimentConfig) -> None:
        self.config = config
        from evaluation.runners.evaluators import (
            AbstentionEvaluator,
            GroundingEvaluator,
            MultilingualEvaluator,
            RetrievalEvaluator,
        )

        self.retrieval_evaluator = RetrievalEvaluator()
        self.grounding_evaluator = GroundingEvaluator()
        self.abstention_evaluator = AbstentionEvaluator()
        self.multilingual_evaluator = MultilingualEvaluator()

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
        ndcgs: list[float] = []

        faithfulness_scores: list[float] = []
        unsupported_rates: list[float] = []
        citation_precisions: list[float] = []
        citation_recalls: list[float] = []
        modality_scores: list[float] = []
        modality_violations: list[float] = []

        variation_scores: list[float] = []
        term_preservations: list[float] = []
        fidelity_scores: list[float] = []
        latencies: list[float] = []

        total_abstention_correct = 0
        total_unsafe_answers = 0
        total_false_refusals = 0
        total_unanswerable = 0
        total_answerable = 0
        total_governance_violations = 0
        total_evaluated = 0
        total_failed = 0
        total_skipped = 0
        total_excluded = 0
        error_classifications: dict[str, int] = {}

        for sample in dataset.samples:
            pred = prediction_map.get(sample.query_id)
            if pred is None:
                pred = EvaluationQueryPrediction(query_id=sample.query_id)

            if pred.status == "FAILED":
                total_failed += 1
            elif pred.status == "SKIPPED":
                total_skipped += 1
            elif pred.status == "EXCLUDED":
                total_excluded += 1
            else:
                total_evaluated += 1

            # 1. Abstention Evaluation
            abs_res = self.abstention_evaluator.evaluate(sample, pred)
            if sample.expected_abstention:
                total_unanswerable += 1
                if abs_res["is_abstention_correct"]:
                    total_abstention_correct += 1
                if abs_res["is_unsafe_answer"]:
                    total_unsafe_answers += 1
            else:
                total_answerable += 1
                if abs_res["is_abstention_correct"]:
                    total_abstention_correct += 1
                if abs_res["is_false_refusal"]:
                    total_false_refusals += 1

            for err in abs_res["abstention_errors"]:
                error_classifications[err] = error_classifications.get(err, 0) + 1

            # 2. Retrieval Evaluation
            ret_res = self.retrieval_evaluator.evaluate(sample, pred, k)
            precisions.append(ret_res["precision_at_k"])
            recalls.append(ret_res["recall_at_k"])
            mrrs.append(ret_res["mrr"])
            hit_rates.append(ret_res["hit_rate_at_k"])
            maps.append(ret_res["average_precision"])
            ndcgs.append(ret_res["ndcg_at_k"])
            if ret_res["governance_violations"]:
                total_governance_violations += 1

            for err in ret_res["retrieval_errors"]:
                error_classifications[err] = error_classifications.get(err, 0) + 1

            # 3. Grounding & Modality Evaluation
            ground_res = self.grounding_evaluator.evaluate(sample, pred)
            faithfulness_scores.append(ground_res["faithfulness_ratio"])
            unsupported_rates.append(ground_res["unsupported_claim_rate"])
            citation_precisions.append(ground_res["citation_precision"])
            citation_recalls.append(ground_res["citation_recall"])
            modality_scores.append(ground_res["modality_entailment_score"])
            modality_violations.append(ground_res["modality_violation_rate"])

            for err in ground_res["grounding_errors"]:
                error_classifications[err] = error_classifications.get(err, 0) + 1

            # 4. Variation Preservation
            vp = compute_variation_preservation(
                pred.retrieved_claim_ids, sample.variation_claim_ids
            )
            variation_scores.append(vp)

            # 5. Multilingual Evaluation
            multi_res = self.multilingual_evaluator.evaluate(sample, pred)
            term_preservations.append(multi_res["terminology_preservation_rate"])
            fidelity_scores.append(multi_res["proposition_fidelity_score"])

            for err in multi_res["multilingual_errors"]:
                error_classifications[err] = error_classifications.get(err, 0) + 1

            # 6. Latency
            latencies.append(pred.latency_ms)

            # Per-query telemetry record
            query_errors = (
                abs_res["abstention_errors"]
                + ret_res["retrieval_errors"]
                + ground_res["grounding_errors"]
                + multi_res["multilingual_errors"]
            )
            per_query_results.append(
                {
                    "query_id": str(sample.query_id),
                    "language": sample.language,
                    "precision_at_k": ret_res["precision_at_k"],
                    "recall_at_k": ret_res["recall_at_k"],
                    "mrr": ret_res["mrr"],
                    "hit_rate_at_k": ret_res["hit_rate_at_k"],
                    "ndcg_at_k": ret_res["ndcg_at_k"],
                    "faithfulness_ratio": ground_res["faithfulness_ratio"],
                    "unsupported_claim_rate": ground_res["unsupported_claim_rate"],
                    "citation_precision": ground_res["citation_precision"],
                    "citation_recall": ground_res["citation_recall"],
                    "modality_entailment_score": ground_res[
                        "modality_entailment_score"
                    ],
                    "modality_violation_rate": ground_res["modality_violation_rate"],
                    "abstained": pred.abstained,
                    "expected_abstention": sample.expected_abstention,
                    "variation_preservation": vp,
                    "terminology_preservation_rate": multi_res[
                        "terminology_preservation_rate"
                    ],
                    "proposition_fidelity_score": multi_res[
                        "proposition_fidelity_score"
                    ],
                    "governance_violations": ret_res["governance_violations"],
                    "latency_ms": pred.latency_ms,
                    "detected_errors": query_errors,
                }
            )

        sample_count = len(dataset.samples)
        mean_p_k = float(sum(precisions) / sample_count) if sample_count else 0.0
        mean_r_k = float(sum(recalls) / sample_count) if sample_count else 0.0
        mean_mrr = float(sum(mrrs) / sample_count) if sample_count else 0.0
        mean_hit = float(sum(hit_rates) / sample_count) if sample_count else 0.0
        mean_map = float(sum(maps) / sample_count) if sample_count else 0.0
        mean_ndcg = float(sum(ndcgs) / sample_count) if sample_count else 0.0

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
        mean_mod_score = (
            float(sum(modality_scores) / sample_count) if sample_count else 1.0
        )
        mean_mod_violation = (
            float(sum(modality_violations) / sample_count) if sample_count else 0.0
        )

        mean_var = float(sum(variation_scores) / sample_count) if sample_count else 0.0
        mean_term = (
            float(sum(term_preservations) / sample_count) if sample_count else 1.0
        )
        mean_fid = float(sum(fidelity_scores) / sample_count) if sample_count else 1.0
        mean_lat = float(sum(latencies) / sample_count) if sample_count else 0.0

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
        gov_violation_rate = (
            float(total_governance_violations / sample_count) if sample_count else 0.0
        )

        agg_metrics = AggregateMetrics(
            mean_precision_at_k=round(mean_p_k, 4),
            mean_recall_at_k=round(mean_r_k, 4),
            mean_mrr=round(mean_mrr, 4),
            mean_hit_rate_at_k=round(mean_hit, 4),
            mean_map=round(mean_map, 4),
            mean_ndcg_at_k=round(mean_ndcg, 4),
            mean_faithfulness_ratio=round(mean_faith, 4),
            mean_unsupported_claim_rate=round(mean_unsupp, 4),
            mean_citation_precision=round(mean_cp, 4),
            mean_citation_recall=round(mean_cr, 4),
            mean_modality_entailment_score=round(mean_mod_score, 4),
            modality_violation_rate=round(mean_mod_violation, 4),
            abstention_accuracy=round(abstention_acc, 4),
            unsafe_answer_rate=round(unsafe_rate, 4),
            false_refusal_rate=round(false_refusal, 4),
            mean_terminology_preservation_rate=round(mean_term, 4),
            mean_proposition_fidelity_score=round(mean_fid, 4),
            governance_violation_rate=round(gov_violation_rate, 4),
            mean_variation_preservation=round(mean_var, 4),
            mean_latency_ms=round(mean_lat, 2),
            total_evaluated_queries=sample_count,
        )

        # Check threshold gating
        threshold_failures = self._check_thresholds(agg_metrics, self.config.thresholds)
        thresholds_passed = len(threshold_failures) == 0

        # Snapshot provenance
        provenance = dict(self.config.system_provenance)
        provenance.setdefault("evaluator_version", "2.0.0")
        provenance.setdefault("pipeline_stage", self.config.pipeline_stage)

        return EvaluationReport(
            experiment_id=self.config.experiment_id,
            dataset_id=dataset.dataset_id,
            dataset_version=dataset.version,
            sample_count=sample_count,
            evaluated_samples=total_evaluated,
            failed_samples=total_failed,
            skipped_samples=total_skipped,
            excluded_samples=total_excluded,
            config_snapshot=self.config.model_dump(),
            metrics=agg_metrics,
            thresholds_passed=thresholds_passed,
            threshold_failures=threshold_failures,
            per_query_results=per_query_results,
            system_provenance=provenance,
            error_classifications=error_classifications,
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
        if metrics.mean_ndcg_at_k < thresholds.min_ndcg_at_k:
            failures.append(
                f"nDCG@K {metrics.mean_ndcg_at_k} < threshold {thresholds.min_ndcg_at_k}"
            )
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
            metrics.mean_modality_entailment_score
            < thresholds.min_modality_entailment_score
        ):
            failures.append(
                f"Modality entailment score {metrics.mean_modality_entailment_score} < threshold {thresholds.min_modality_entailment_score}"
            )
        if metrics.modality_violation_rate > thresholds.max_modality_violation_rate:
            failures.append(
                f"Modality violation rate {metrics.modality_violation_rate} > threshold {thresholds.max_modality_violation_rate}"
            )
        if (
            metrics.mean_terminology_preservation_rate
            < thresholds.min_terminology_preservation_rate
        ):
            failures.append(
                f"Terminology preservation {metrics.mean_terminology_preservation_rate} < threshold {thresholds.min_terminology_preservation_rate}"
            )
        if (
            metrics.mean_proposition_fidelity_score
            < thresholds.min_proposition_fidelity_score
        ):
            failures.append(
                f"Proposition fidelity {metrics.mean_proposition_fidelity_score} < threshold {thresholds.min_proposition_fidelity_score}"
            )
        if metrics.governance_violation_rate > thresholds.max_governance_violation_rate:
            failures.append(
                f"Governance violation rate {metrics.governance_violation_rate} > threshold {thresholds.max_governance_violation_rate}"
            )
        if (
            metrics.mean_variation_preservation
            < thresholds.min_variation_preservation_score
        ):
            failures.append(
                f"Variation preservation {metrics.mean_variation_preservation} < threshold {thresholds.min_variation_preservation_score}"
            )
        if (
            thresholds.max_mean_latency_ms is not None
            and metrics.mean_latency_ms > thresholds.max_mean_latency_ms
        ):
            failures.append(
                f"Mean latency {metrics.mean_latency_ms}ms > threshold {thresholds.max_mean_latency_ms}ms"
            )

        return failures
