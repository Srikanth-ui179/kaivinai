"""Offline evaluation framework root package."""

from evaluation.benchmarks.loader import (
    load_benchmark_from_jsonl,
    load_benchmark_suite,
    save_benchmark_to_jsonl,
    validate_anti_leakage_split,
    verify_dataset_consent_compliance,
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
from evaluation.runners.evaluators import (
    AbstentionEvaluator,
    GroundingEvaluator,
    MultilingualEvaluator,
    RetrievalEvaluator,
)
from evaluation.runners.metrics import AggregateMetrics
from evaluation.runners.system_runner import SystemBenchmarkRunner

__all__ = [
    "AbstentionEvaluator",
    "AggregateMetrics",
    "BenchmarkDataset",
    "BenchmarkSample",
    "ComparisonResult",
    "EvaluationQueryPrediction",
    "EvaluationReport",
    "EvaluationRunner",
    "EvaluationThresholds",
    "ExperimentConfig",
    "GroundingEvaluator",
    "MultilingualEvaluator",
    "RetrievalEvaluator",
    "SystemBenchmarkRunner",
    "compare_evaluation_runs",
    "load_benchmark_from_jsonl",
    "load_benchmark_suite",
    "load_evaluation_report",
    "save_benchmark_to_jsonl",
    "save_evaluation_report",
    "validate_anti_leakage_split",
    "verify_dataset_consent_compliance",
]
