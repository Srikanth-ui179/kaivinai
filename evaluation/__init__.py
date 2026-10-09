"""Offline evaluation framework root package."""

from evaluation.benchmarks.loader import (
    load_benchmark_from_jsonl,
    save_benchmark_to_jsonl,
    validate_anti_leakage_split,
)
from evaluation.benchmarks.schemas import BenchmarkDataset, BenchmarkSample
from evaluation.compare import ComparisonResult, compare_evaluation_runs
from evaluation.config.schemas import EvaluationThresholds, ExperimentConfig
from evaluation.reports.storage import load_evaluation_report, save_evaluation_report
from evaluation.runners.evaluator import (
    EvaluationQueryPrediction,
    EvaluationReport,
    EvaluationRunner,
)
from evaluation.runners.metrics import AggregateMetrics

__all__ = [
    "AggregateMetrics",
    "BenchmarkDataset",
    "BenchmarkSample",
    "ComparisonResult",
    "EvaluationQueryPrediction",
    "EvaluationReport",
    "EvaluationRunner",
    "EvaluationThresholds",
    "ExperimentConfig",
    "compare_evaluation_runs",
    "load_benchmark_from_jsonl",
    "load_evaluation_report",
    "save_benchmark_to_jsonl",
    "save_evaluation_report",
    "validate_anti_leakage_split",
]
