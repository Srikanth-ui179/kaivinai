"""Unit tests for Stage 18 Celery evaluation worker task (eval_tasks.py)."""

import tempfile
from pathlib import Path

import pytest
from evaluation.config.schemas import ExperimentConfig, RetrievalCandidateConfig

from app.workers.celery_app import QUEUE_EVAL_OFFLINE, create_celery_app
from app.workers.eval_tasks import EvaluationWorkerError, run_benchmarks

REPO_ROOT = Path(__file__).resolve().parent.parent.parent.parent


def test_eval_task_queue_routing() -> None:
    """Verify run_benchmarks task is mapped to QUEUE_EVAL_OFFLINE queue."""
    app = create_celery_app()
    router = app.amqp.router
    route = router.route(options={}, name="app.workers.eval_tasks.run_benchmarks")
    queue_name = route["queue"].name if hasattr(route["queue"], "name") else str(route["queue"])
    assert queue_name == QUEUE_EVAL_OFFLINE


def test_run_benchmarks_eager_execution() -> None:
    """Verify run_benchmarks executes in Celery eager mode producing valid report."""
    create_celery_app(task_always_eager=True)

    fixture_path = (
        REPO_ROOT / "evaluation" / "benchmarks" / "fixtures" / "thanjavur_craft_benchmark_v1.jsonl"
    )
    from evaluation.config.schemas import EvaluationThresholds

    config = ExperimentConfig(
        experiment_id="exp_eager_test",
        experiment_name="Eager Test",
        candidate=RetrievalCandidateConfig(candidate_id="cand_eager", strategy="hybrid", top_k=2),
        thresholds=EvaluationThresholds(min_precision_at_k=0.2, min_recall_at_k=0.4),
    )

    with tempfile.TemporaryDirectory() as tmp_dir:
        result = run_benchmarks.apply(
            args=[config.model_dump(mode="json"), str(fixture_path), tmp_dir]
        ).get()

        assert result["experiment_id"] == "exp_eager_test"
        assert result["sample_count"] == 4
        assert result["thresholds_passed"] is True
        assert Path(result["report_json_path"]).is_file()
        assert Path(result["report_md_path"]).is_file()


def test_run_benchmarks_rejects_unsafe_payload() -> None:
    """Verify sandbox validator rejects payloads containing prohibited raw bytes or credentials."""
    fixture_path = (
        REPO_ROOT / "evaluation" / "benchmarks" / "fixtures" / "thanjavur_craft_benchmark_v1.jsonl"
    )

    # Prohibited credential in config
    unsafe_config = {
        "experiment_id": "unsafe",
        "api_key": "secret_key_leak",  # Prohibited key!
    }

    with pytest.raises(ValueError):
        run_benchmarks.apply(args=[unsafe_config, str(fixture_path)]).get()


def test_run_benchmarks_missing_benchmark_error() -> None:
    """Verify EvaluationWorkerError on missing benchmark path."""
    config = ExperimentConfig(
        experiment_id="exp_err",
        experiment_name="Error Test",
        candidate=RetrievalCandidateConfig(candidate_id="c1", strategy="hybrid"),
    )

    with pytest.raises(EvaluationWorkerError, match="not found"):
        run_benchmarks.apply(args=[config.model_dump(mode="json"), "nonexistent/bench.jsonl"]).get()


def test_compare_benchmarks_task_queue_routing() -> None:
    """Verify compare_benchmarks task is mapped to QUEUE_EVAL_OFFLINE."""

    app = create_celery_app()
    router = app.amqp.router
    route = router.route(options={}, name="app.workers.eval_tasks.compare_benchmarks")
    queue_name = route["queue"].name if hasattr(route["queue"], "name") else str(route["queue"])
    assert queue_name == QUEUE_EVAL_OFFLINE


def test_compare_benchmarks_task_eager_execution() -> None:
    """Verify compare_benchmarks executes in Celery eager mode returning ComparisonResult dict."""
    create_celery_app(task_always_eager=True)
    from evaluation.runners.evaluator import EvaluationReport
    from evaluation.runners.metrics import AggregateMetrics

    from app.workers.eval_tasks import compare_benchmarks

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
        total_evaluated_queries=5,
    )
    rep = EvaluationReport(
        experiment_id="exp_cmp",
        dataset_id="d1",
        dataset_version="1.0",
        sample_count=5,
        config_snapshot={},
        metrics=metrics,
        thresholds_passed=True,
    )

    res = compare_benchmarks.apply(
        args=[rep.model_dump(mode="json"), rep.model_dump(mode="json")]
    ).get()

    assert res["candidate_run_id"] == rep.run_id
    assert res["promotion_recommended"] is True
    assert "Matches baseline quality" in res["recommendation_reason"]


def test_compare_benchmarks_rejects_unsafe_payload() -> None:
    """Verify compare_benchmarks rejects payloads with credentials or raw bytes."""
    create_celery_app(task_always_eager=True)
    from app.workers.eval_tasks import compare_benchmarks

    unsafe_report = {"run_id": "test", "token": "secret_credentials"}
    with pytest.raises(ValueError):
        compare_benchmarks.apply(args=[unsafe_report, unsafe_report]).get()
