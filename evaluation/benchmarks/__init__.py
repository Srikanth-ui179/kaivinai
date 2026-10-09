"""Evaluation benchmark datasets and loaders."""

from evaluation.benchmarks.loader import (
    BenchmarkError,
    BenchmarkFormatError,
    ConsentViolationError,
    DataLeakageError,
    load_benchmark_from_jsonl,
    save_benchmark_to_jsonl,
    validate_anti_leakage_split,
    verify_dataset_consent_compliance,
)
from evaluation.benchmarks.schemas import (
    BenchmarkDataset,
    BenchmarkSample,
    GoldEvidenceReference,
    GoldProposition,
)

__all__ = [
    "BenchmarkDataset",
    "BenchmarkError",
    "BenchmarkFormatError",
    "BenchmarkSample",
    "ConsentViolationError",
    "DataLeakageError",
    "GoldEvidenceReference",
    "GoldProposition",
    "load_benchmark_from_jsonl",
    "save_benchmark_to_jsonl",
    "validate_anti_leakage_split",
    "verify_dataset_consent_compliance",
]
