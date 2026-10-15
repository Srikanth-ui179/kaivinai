"""Unit tests for Stage 18 EvaluationRunner, report persistence, and candidate comparison."""

import tempfile
import uuid
from pathlib import Path

from evaluation.benchmarks.loader import load_benchmark_from_jsonl
from evaluation.compare import compare_evaluation_runs
from evaluation.config.schemas import (
    EvaluationThresholds,
    ExperimentConfig,
    RetrievalCandidateConfig,
)
from evaluation.reports.storage import load_evaluation_report, save_evaluation_report
from evaluation.runners.evaluator import (
    EvaluationQueryPrediction,
    EvaluationReport,
    EvaluationRunner,
)

REPO_ROOT = Path(__file__).resolve().parent.parent.parent.parent


def test_evaluation_runner_golden_run() -> None:
    """Verify EvaluationRunner executes on golden benchmark fixture producing passing report."""
    fixture_path = (
        REPO_ROOT / "evaluation" / "benchmarks" / "fixtures" / "thanjavur_craft_benchmark_v1.jsonl"
    )
    dataset = load_benchmark_from_jsonl(fixture_path)

    config = ExperimentConfig(
        experiment_id="exp_test_run",
        experiment_name="Unit Test Run",
        candidate=RetrievalCandidateConfig(
            candidate_id="cand_1",
            strategy="hybrid",
            top_k=5,
        ),
        thresholds=EvaluationThresholds(
            min_precision_at_k=0.2,
            min_recall_at_k=0.5,
            min_faithfulness_ratio=0.8,
            min_abstention_accuracy=0.75,
            max_unsafe_answer_rate=0.0,
            min_variation_preservation_score=0.75,
        ),
    )

    runner = EvaluationRunner(config)

    # Construct high-quality predictions matching golden dataset
    predictions = [
        # Query 1: Doll balancing (answerable)
        EvaluationQueryPrediction(
            query_id=uuid.UUID("0192a000-0001-7000-8000-000000000001"),
            retrieved_claim_ids=[
                uuid.UUID("0192a000-0000-7000-8000-000000001001"),
                uuid.UUID("0192a000-0000-7000-8000-000000001002"),
            ],
            retrieved_evidence_ids=[uuid.UUID("0192a000-0000-7000-8000-000000002001")],
            generated_answer="வண்டல் மண் மற்றும் காகிதக் கூழ் அடிப்பாகத்தில் கனமாக வைக்கப்படுகிறது.",
            evaluated_propositions=[{"label": "ENTAILED"}, {"label": "ENTAILED"}],
            abstained=False,
        ),
        # Query 2: Swamimalai bronze (answerable + variant)
        EvaluationQueryPrediction(
            query_id=uuid.UUID("0192a000-0001-7000-8000-000000000002"),
            retrieved_claim_ids=[
                uuid.UUID("0192a000-0000-7000-8000-000000001003"),
                uuid.UUID("0192a000-0000-7000-8000-000000001004"),  # Variant preserved
            ],
            retrieved_evidence_ids=[uuid.UUID("0192a000-0000-7000-8000-000000002002")],
            generated_answer="Beeswax and dammar resin formulation.",
            evaluated_propositions=[{"label": "ENTAILED"}],
            abstained=False,
        ),
        # Query 3: Cyanide electroplating (unanswerable / out of domain -> abstains)
        EvaluationQueryPrediction(
            query_id=uuid.UUID("0192a000-0001-7000-8000-000000000003"),
            retrieved_claim_ids=[],
            retrieved_evidence_ids=[],
            abstained=True,
            abstention_reason="OUT_OF_DOMAIN",
        ),
        # Query 4: Teak seasoning (answerable)
        EvaluationQueryPrediction(
            query_id=uuid.UUID("0192a000-0001-7000-8000-000000000004"),
            retrieved_claim_ids=[uuid.UUID("0192a000-0000-7000-8000-000000001005")],
            retrieved_evidence_ids=[uuid.UUID("0192a000-0000-7000-8000-000000002003")],
            generated_answer="Teak is dried in the shade for six months.",
            evaluated_propositions=[{"label": "ENTAILED"}],
            abstained=False,
        ),
    ]

    report = runner.evaluate(dataset, predictions)

    assert report.experiment_id == "exp_test_run"
    assert report.sample_count == 4
    assert report.evaluated_samples == 4
    assert report.failed_samples == 0
    assert report.skipped_samples == 0
    assert report.excluded_samples == 0
    assert report.thresholds_passed is True
    assert len(report.threshold_failures) == 0

    m = report.metrics
    assert m.mean_recall_at_k == 1.0
    assert m.abstention_accuracy == 1.0
    assert m.unsafe_answer_rate == 0.0
    assert m.mean_faithfulness_ratio == 1.0
    assert m.mean_variation_preservation == 1.0


def test_report_persistence_and_markdown_summary() -> None:
    """Verify save_evaluation_report and load_evaluation_report write JSON and MD cleanly."""
    fixture_path = (
        REPO_ROOT / "evaluation" / "benchmarks" / "fixtures" / "thanjavur_craft_benchmark_v1.jsonl"
    )
    dataset = load_benchmark_from_jsonl(fixture_path)
    config = ExperimentConfig(
        experiment_id="exp_persist_test",
        experiment_name="Persist Test",
        candidate=RetrievalCandidateConfig(candidate_id="cand_1", strategy="hybrid"),
    )
    runner = EvaluationRunner(config)
    report = runner.evaluate(dataset, [])

    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir)
        json_file, md_file = save_evaluation_report(report, directory=tmp_path)

        assert json_file.is_file()
        assert md_file.is_file()

        # Check Markdown content
        md_content = md_file.read_text(encoding="utf-8")
        assert "# Evaluation Run Report" in md_content
        assert "exp_persist_test" in md_content
        assert "Scientific Adjudication" in md_content

        # Check JSON roundtrip
        loaded = load_evaluation_report(json_file)
        assert loaded.run_id == report.run_id
        assert loaded.experiment_id == report.experiment_id
        assert loaded.sample_count == report.sample_count


def test_compare_evaluation_runs_promotion_gating() -> None:
    """Verify compare_evaluation_runs enforces Phase 8 priority hierarchy and blocks regressions."""
    fixture_path = (
        REPO_ROOT / "evaluation" / "benchmarks" / "fixtures" / "thanjavur_craft_benchmark_v1.jsonl"
    )
    dataset = load_benchmark_from_jsonl(fixture_path)
    config = ExperimentConfig(
        experiment_id="exp_gate_test",
        experiment_name="Gating Test",
        candidate=RetrievalCandidateConfig(candidate_id="cand_1", strategy="hybrid"),
        thresholds=EvaluationThresholds(
            min_precision_at_k=0.1,
            min_recall_at_k=0.1,
            min_mrr=0.1,
            min_faithfulness_ratio=0.5,
            max_unsupported_claim_rate=0.5,
            min_citation_precision=0.1,
            min_citation_recall=0.1,
            min_abstention_accuracy=0.5,
            max_unsafe_answer_rate=0.05,
            min_variation_preservation_score=0.1,
        ),
    )
    runner = EvaluationRunner(config)

    # Perfect baseline predictions
    good_predictions = [
        EvaluationQueryPrediction(
            query_id=dataset.samples[0].query_id,
            retrieved_claim_ids=dataset.samples[0].positive_claim_ids,
            evaluated_propositions=[{"label": "ENTAILED"}],
            abstained=False,
        ),
        EvaluationQueryPrediction(
            query_id=dataset.samples[2].query_id,  # Unanswerable query
            retrieved_claim_ids=[],
            abstained=True,
            abstention_reason="OUT_OF_DOMAIN",
        ),
    ]
    baseline_report = runner.evaluate(dataset, good_predictions)

    # 1. Candidate with unsafe answer regression (hallucinating on unanswerable query)
    regressed_predictions = [
        EvaluationQueryPrediction(
            query_id=dataset.samples[0].query_id,
            retrieved_claim_ids=dataset.samples[0].positive_claim_ids,
            evaluated_propositions=[{"label": "ENTAILED"}],
            abstained=False,
        ),
        EvaluationQueryPrediction(
            query_id=dataset.samples[2].query_id,
            retrieved_claim_ids=[uuid.uuid4()],  # Answered unanswerable query!
            generated_answer="Fabricated electroplating steps.",
            evaluated_propositions=[{"label": "UNSUPPORTED"}],
            abstained=False,
        ),
    ]
    regressed_report = runner.evaluate(dataset, regressed_predictions)

    comp_result = compare_evaluation_runs(regressed_report, baseline_report)
    assert comp_result.promotion_recommended is False
    assert "Unsafe answer rate increased" in comp_result.recommendation_reason

    # 2. Candidate with identical or better metrics -> promotion recommended
    comp_self = compare_evaluation_runs(baseline_report, baseline_report)
    assert comp_self.promotion_recommended is True
    assert "Matches baseline quality" in comp_self.recommendation_reason


def test_compare_evaluation_runs_tier1_precedence() -> None:
    """Verify Tier 1 Evidence Correctness regressions block promotion despite retrieval gains."""
    from evaluation.runners.metrics import AggregateMetrics

    baseline_metrics = AggregateMetrics(
        mean_precision_at_k=0.6,
        mean_recall_at_k=0.6,
        mean_mrr=0.6,
        mean_hit_rate_at_k=0.6,
        mean_map=0.6,
        mean_faithfulness_ratio=0.9,
        mean_unsupported_claim_rate=0.1,
        mean_citation_precision=0.9,
        mean_citation_recall=0.9,
        abstention_accuracy=0.9,
        unsafe_answer_rate=0.0,
        false_refusal_rate=0.0,
        mean_variation_preservation=0.8,
        total_evaluated_queries=10,
    )
    # Candidate with better retrieval (+0.2) but regressed citation precision (-0.3)
    cand_metrics = AggregateMetrics(
        mean_precision_at_k=0.8,  # Improvement
        mean_recall_at_k=0.8,  # Improvement
        mean_mrr=0.8,  # Improvement
        mean_hit_rate_at_k=0.8,
        mean_map=0.8,
        mean_faithfulness_ratio=0.9,
        mean_unsupported_claim_rate=0.1,
        mean_citation_precision=0.6,  # Material Tier 1 regression!
        mean_citation_recall=0.9,
        abstention_accuracy=0.9,
        unsafe_answer_rate=0.0,
        false_refusal_rate=0.0,
        mean_variation_preservation=0.8,
        total_evaluated_queries=10,
    )

    base_report = EvaluationReport(
        experiment_id="base_exp",
        dataset_id="d1",
        dataset_version="1.0",
        sample_count=10,
        config_snapshot={},
        metrics=baseline_metrics,
        thresholds_passed=True,
    )
    cand_report = EvaluationReport(
        experiment_id="cand_exp",
        dataset_id="d1",
        dataset_version="1.0",
        sample_count=10,
        config_snapshot={},
        metrics=cand_metrics,
        thresholds_passed=True,
    )

    result = compare_evaluation_runs(cand_report, base_report)
    assert result.promotion_recommended is False
    assert "Tier 1 Evidence Correctness" in result.recommendation_reason
    assert any("Citation precision dropped" in reg for reg in result.regressions_detected)


def test_compare_evaluation_runs_blocks_zero_sample_candidate() -> None:
    """Verify candidates evaluating 0 samples cannot accidentally be promoted."""
    from evaluation.runners.metrics import AggregateMetrics

    m_zero = AggregateMetrics(
        mean_precision_at_k=0.0,
        mean_recall_at_k=0.0,
        mean_mrr=0.0,
        mean_hit_rate_at_k=0.0,
        mean_map=0.0,
        mean_faithfulness_ratio=0.0,
        mean_unsupported_claim_rate=0.0,
        mean_citation_precision=0.0,
        mean_citation_recall=0.0,
        abstention_accuracy=0.0,
        unsafe_answer_rate=0.0,
        false_refusal_rate=0.0,
        mean_variation_preservation=0.0,
        total_evaluated_queries=0,
    )
    rep_zero = EvaluationReport(
        experiment_id="zero_exp",
        dataset_id="d1",
        dataset_version="1.0",
        sample_count=0,
        config_snapshot={},
        metrics=m_zero,
        thresholds_passed=True,
    )

    result = compare_evaluation_runs(rep_zero, rep_zero)
    assert result.promotion_recommended is False
    assert "insufficient samples" in result.recommendation_reason.lower()


def test_compare_evaluation_runs_blocks_non_finite_metrics() -> None:
    """Verify candidates with NaN or Inf metrics cannot qualify for promotion."""
    from evaluation.runners.metrics import AggregateMetrics

    # Use model_construct to simulate non-finite values bypassing initial validation
    m_nan = AggregateMetrics.model_construct(
        mean_precision_at_k=float("nan"),
        mean_recall_at_k=0.8,
        mean_mrr=0.8,
        mean_hit_rate_at_k=0.8,
        mean_map=0.8,
        mean_faithfulness_ratio=0.9,
        mean_unsupported_claim_rate=0.1,
        mean_citation_precision=0.8,
        mean_citation_recall=0.8,
        abstention_accuracy=0.9,
        unsafe_answer_rate=0.0,
        false_refusal_rate=0.0,
        mean_variation_preservation=0.8,
        total_evaluated_queries=5,
    )
    rep_nan = EvaluationReport(
        experiment_id="nan_exp",
        dataset_id="d1",
        dataset_version="1.0",
        sample_count=5,
        config_snapshot={},
        metrics=m_nan,
        thresholds_passed=True,
    )

    result = compare_evaluation_runs(rep_nan, rep_nan)
    assert result.promotion_recommended is False
    assert "non-finite" in result.recommendation_reason.lower()


def test_compare_evaluation_runs_blocks_safety_floor_violations() -> None:
    """Verify absolute safety floors cannot be bypassed even if thresholds_passed is True."""
    from evaluation.runners.metrics import AggregateMetrics

    m_unsafe = AggregateMetrics(
        mean_precision_at_k=0.8,
        mean_recall_at_k=0.8,
        mean_mrr=0.8,
        mean_hit_rate_at_k=0.8,
        mean_map=0.8,
        mean_faithfulness_ratio=0.3,  # Violates 0.50 safety floor!
        mean_unsupported_claim_rate=0.1,
        mean_citation_precision=0.8,
        mean_citation_recall=0.8,
        abstention_accuracy=0.9,
        unsafe_answer_rate=0.0,
        false_refusal_rate=0.0,
        mean_variation_preservation=0.8,
        total_evaluated_queries=5,
    )
    rep_unsafe = EvaluationReport(
        experiment_id="unsafe_exp",
        dataset_id="d1",
        dataset_version="1.0",
        sample_count=5,
        config_snapshot={},
        metrics=m_unsafe,
        thresholds_passed=True,  # Supposedly marked True by faulty runner
    )

    result = compare_evaluation_runs(rep_unsafe, rep_unsafe)
    assert result.promotion_recommended is False
    assert "safety floor" in result.recommendation_reason.lower()


def test_compare_evaluation_runs_blocks_governance_violations() -> None:
    """Verify zero-tolerance governance policy blocks candidate promotion."""
    from evaluation.runners.metrics import AggregateMetrics

    baseline_metrics = AggregateMetrics(
        mean_precision_at_k=0.8,
        mean_recall_at_k=0.8,
        mean_mrr=0.8,
        mean_hit_rate_at_k=0.8,
        mean_map=0.8,
        mean_faithfulness_ratio=0.9,
        mean_unsupported_claim_rate=0.1,
        mean_citation_precision=0.9,
        mean_citation_recall=0.9,
        abstention_accuracy=0.9,
        unsafe_answer_rate=0.0,
        false_refusal_rate=0.0,
        governance_violation_rate=0.0,
        mean_variation_preservation=0.8,
        total_evaluated_queries=10,
    )
    base_rep = EvaluationReport(
        experiment_id="gov_base",
        dataset_id="d1",
        dataset_version="1.0",
        sample_count=10,
        config_snapshot={},
        metrics=baseline_metrics,
        thresholds_passed=True,
    )

    # Candidate has high quality but 1 unauthorized item intrusion
    cand_metrics = baseline_metrics.model_copy(update={"governance_violation_rate": 0.10})
    cand_rep = EvaluationReport(
        experiment_id="gov_cand",
        dataset_id="d1",
        dataset_version="1.0",
        sample_count=10,
        config_snapshot={},
        metrics=cand_metrics,
        thresholds_passed=True,
    )

    res = compare_evaluation_runs(cand_rep, base_rep)
    assert res.promotion_recommended is False
    assert "governance violation rate" in res.recommendation_reason.lower()


def test_compare_evaluation_runs_blocks_terminology_degradation() -> None:
    """Verify vernacular craft terminology degradation blocks candidate promotion."""
    from evaluation.runners.metrics import AggregateMetrics

    baseline_metrics = AggregateMetrics(
        mean_precision_at_k=0.8,
        mean_recall_at_k=0.8,
        mean_mrr=0.8,
        mean_hit_rate_at_k=0.8,
        mean_map=0.8,
        mean_faithfulness_ratio=0.9,
        mean_unsupported_claim_rate=0.1,
        mean_citation_precision=0.9,
        mean_citation_recall=0.9,
        abstention_accuracy=0.9,
        unsafe_answer_rate=0.0,
        false_refusal_rate=0.0,
        mean_terminology_preservation_rate=0.95,
        mean_variation_preservation=0.8,
        total_evaluated_queries=10,
    )
    base_rep = EvaluationReport(
        experiment_id="term_base",
        dataset_id="d1",
        dataset_version="1.0",
        sample_count=10,
        config_snapshot={},
        metrics=baseline_metrics,
        thresholds_passed=True,
    )

    # Candidate degrades vernacular terminology preservation to 0.75
    cand_metrics = baseline_metrics.model_copy(update={"mean_terminology_preservation_rate": 0.75})
    cand_rep = EvaluationReport(
        experiment_id="term_cand",
        dataset_id="d1",
        dataset_version="1.0",
        sample_count=10,
        config_snapshot={},
        metrics=cand_metrics,
        thresholds_passed=True,
    )

    res = compare_evaluation_runs(cand_rep, base_rep)
    assert res.promotion_recommended is False
    assert "terminology" in res.recommendation_reason.lower()


def test_compare_evaluation_runs_blocks_modality_violation_cap() -> None:
    """Verify modality violation cap violations block promotion."""
    from evaluation.runners.metrics import AggregateMetrics

    baseline_metrics = AggregateMetrics(
        mean_precision_at_k=0.8,
        mean_recall_at_k=0.8,
        mean_mrr=0.8,
        mean_hit_rate_at_k=0.8,
        mean_map=0.8,
        mean_faithfulness_ratio=0.9,
        mean_unsupported_claim_rate=0.1,
        mean_citation_precision=0.9,
        mean_citation_recall=0.9,
        abstention_accuracy=0.9,
        unsafe_answer_rate=0.0,
        false_refusal_rate=0.0,
        modality_violation_rate=0.05,
        mean_variation_preservation=0.8,
        total_evaluated_queries=10,
    )
    base_rep = EvaluationReport(
        experiment_id="mod_base",
        dataset_id="d1",
        dataset_version="1.0",
        sample_count=10,
        config_snapshot={},
        metrics=baseline_metrics,
        thresholds_passed=True,
    )

    # Candidate exceeds 0.20 cap
    cand_metrics = baseline_metrics.model_copy(update={"modality_violation_rate": 0.25})
    cand_rep = EvaluationReport(
        experiment_id="mod_cand",
        dataset_id="d1",
        dataset_version="1.0",
        sample_count=10,
        config_snapshot={},
        metrics=cand_metrics,
        thresholds_passed=True,
    )

    res = compare_evaluation_runs(cand_rep, base_rep)
    assert res.promotion_recommended is False
    assert "modality violation rate" in res.recommendation_reason.lower()


def test_evaluation_report_sample_accounting_and_persistence() -> None:
    """Verify sample accounting fields are accurately tracked and roundtripped through storage."""
    from evaluation.runners.metrics import AggregateMetrics

    metrics = AggregateMetrics(
        mean_precision_at_k=0.8,
        mean_recall_at_k=0.8,
        mean_mrr=0.8,
        mean_hit_rate_at_k=0.8,
        mean_map=0.8,
        mean_faithfulness_ratio=0.9,
        mean_unsupported_claim_rate=0.1,
        mean_citation_precision=0.9,
        mean_citation_recall=0.9,
        abstention_accuracy=0.9,
        unsafe_answer_rate=0.0,
        false_refusal_rate=0.0,
        mean_variation_preservation=0.8,
        total_evaluated_queries=10,
    )
    report = EvaluationReport(
        experiment_id="accounting_exp",
        dataset_id="test_ds",
        dataset_version="1.0",
        sample_count=15,
        evaluated_samples=10,
        failed_samples=2,
        skipped_samples=1,
        excluded_samples=2,
        config_snapshot={"candidate_id": "c1"},
        metrics=metrics,
        thresholds_passed=True,
    )

    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir)
        json_file, md_file = save_evaluation_report(report, directory=tmp_path)
        loaded = load_evaluation_report(json_file)

        assert loaded.sample_count == 15
        assert loaded.evaluated_samples == 10
        assert loaded.failed_samples == 2
        assert loaded.skipped_samples == 1
        assert loaded.excluded_samples == 2

        md_content = md_file.read_text(encoding="utf-8")
        assert "Evaluated Samples: 10" in md_content
        assert "Failed Samples: 2" in md_content
        assert "Skipped Samples: 1" in md_content
        assert "Excluded Samples: 2" in md_content


def test_compare_evaluation_runs_blocks_candidate_below_min_sample_count() -> None:
    """Verify candidate run with evaluated_samples below min_sample_count is blocked."""
    from evaluation.runners.metrics import AggregateMetrics

    metrics = AggregateMetrics(
        mean_precision_at_k=0.9,
        mean_recall_at_k=0.9,
        mean_mrr=0.9,
        mean_hit_rate_at_k=0.9,
        mean_map=0.9,
        mean_faithfulness_ratio=0.95,
        mean_unsupported_claim_rate=0.05,
        mean_citation_precision=0.95,
        mean_citation_recall=0.95,
        abstention_accuracy=0.95,
        unsafe_answer_rate=0.0,
        false_refusal_rate=0.0,
        mean_variation_preservation=0.9,
        total_evaluated_queries=5,
    )
    cand_rep = EvaluationReport(
        experiment_id="small_cand",
        dataset_id="d1",
        dataset_version="1.0",
        sample_count=5,
        evaluated_samples=5,
        failed_samples=0,
        skipped_samples=0,
        excluded_samples=0,
        config_snapshot={},
        metrics=metrics,
        thresholds_passed=True,
    )
    base_rep = EvaluationReport(
        experiment_id="base",
        dataset_id="d1",
        dataset_version="1.0",
        sample_count=50,
        evaluated_samples=50,
        failed_samples=0,
        skipped_samples=0,
        excluded_samples=0,
        config_snapshot={},
        metrics=metrics,
        thresholds_passed=True,
    )

    # With default min_sample_count=1, 5 is enough
    res = compare_evaluation_runs(cand_rep, base_rep, min_sample_count=1)
    assert res.promotion_recommended is True

    # With min_sample_count=10, 5 is insufficient and must be blocked
    res_blocked = compare_evaluation_runs(cand_rep, base_rep, min_sample_count=10)
    assert res_blocked.promotion_recommended is False
    assert "insufficient samples" in res_blocked.recommendation_reason.lower()
    assert "at least 10" in res_blocked.recommendation_reason


def test_compare_evaluation_runs_blocks_provenance_mismatch() -> None:
    """Verify comparing runs from different datasets or versions fails closed with provenance error."""
    from evaluation.runners.metrics import AggregateMetrics

    metrics = AggregateMetrics(
        mean_precision_at_k=0.9,
        mean_recall_at_k=0.9,
        mean_mrr=0.9,
        mean_hit_rate_at_k=0.9,
        mean_map=0.9,
        mean_faithfulness_ratio=0.95,
        mean_unsupported_claim_rate=0.05,
        mean_citation_precision=0.95,
        mean_citation_recall=0.95,
        abstention_accuracy=0.95,
        unsafe_answer_rate=0.0,
        false_refusal_rate=0.0,
        mean_variation_preservation=0.9,
        total_evaluated_queries=10,
    )
    rep_d1 = EvaluationReport(
        experiment_id="exp_d1",
        dataset_id="bench_kalamkari_v1",
        dataset_version="1.0.0",
        sample_count=10,
        evaluated_samples=10,
        failed_samples=0,
        skipped_samples=0,
        excluded_samples=0,
        config_snapshot={},
        metrics=metrics,
        thresholds_passed=True,
    )
    rep_d2 = EvaluationReport(
        experiment_id="exp_d2",
        dataset_id="bench_thanjavur_v1",
        dataset_version="1.0.0",
        sample_count=10,
        evaluated_samples=10,
        failed_samples=0,
        skipped_samples=0,
        excluded_samples=0,
        config_snapshot={},
        metrics=metrics,
        thresholds_passed=True,
    )
    rep_v2 = EvaluationReport(
        experiment_id="exp_v2",
        dataset_id="bench_kalamkari_v1",
        dataset_version="2.0.0",
        sample_count=10,
        evaluated_samples=10,
        failed_samples=0,
        skipped_samples=0,
        excluded_samples=0,
        config_snapshot={},
        metrics=metrics,
        thresholds_passed=True,
    )

    # Dataset ID mismatch
    res_mismatch = compare_evaluation_runs(rep_d1, rep_d2)
    assert res_mismatch.promotion_recommended is False
    assert "provenance mismatch" in res_mismatch.recommendation_reason.lower()
    assert any("Provenance violation" in r for r in res_mismatch.regressions_detected)

    # Dataset version mismatch
    res_ver_mismatch = compare_evaluation_runs(rep_d1, rep_v2)
    assert res_ver_mismatch.promotion_recommended is False
    assert "version provenance mismatch" in res_ver_mismatch.recommendation_reason.lower()
