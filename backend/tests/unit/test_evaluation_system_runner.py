"""Unit tests for SystemBenchmarkRunner orchestrator and golden benchmark suite."""

from pathlib import Path
from typing import Any

import pytest
from evaluation.benchmarks.loader import (
    ConsentViolationError,
    load_benchmark_from_jsonl,
    load_benchmark_suite,
)
from evaluation.config.schemas import (
    EvaluationThresholds,
    ExperimentConfig,
    RetrievalCandidateConfig,
)
from evaluation.reports.storage import load_evaluation_report
from evaluation.runners.system_runner import SystemBenchmarkRunner

from app.domain.consent import ConsentDeed

_BENCHMARKS_DIR = (
    Path(__file__).resolve().parent.parent.parent.parent / "evaluation" / "benchmarks" / "fixtures"
)


def test_load_kalamkari_craft_benchmark_v1() -> None:
    """Verify authoritative Sikalnayakanpet Kalamkari golden benchmark fixture."""
    kalamkari_file = _BENCHMARKS_DIR / "kalamkari_craft_benchmark_v1.jsonl"
    assert kalamkari_file.is_file(), f"Fixture missing: {kalamkari_file}"

    dataset = load_benchmark_from_jsonl(kalamkari_file)
    assert dataset.dataset_id == "bench_sikalnayakanpet_kalamkari_v1"
    assert dataset.version == "1.0.0"
    assert dataset.total_samples == 5
    assert len(dataset.artisan_ids) == 3
    assert len(dataset.session_ids) == 3

    # Check unanswerable probes
    unanswerable = [s for s in dataset.samples if s.expected_abstention]
    assert len(unanswerable) == 2
    categories = {s.abstention_category for s in unanswerable}
    assert "OUT_OF_DOMAIN" in categories
    assert "INSUFFICIENT_EVIDENCE" in categories

    # Check multi-artisan variation claims
    variation_samples = [s for s in dataset.samples if s.variation_claim_ids]
    assert len(variation_samples) >= 1

    # Check required modalities
    modal_samples = [s for s in dataset.samples if s.required_modalities]
    assert len(modal_samples) >= 2


def test_load_benchmark_suite() -> None:
    """Verify load_benchmark_suite discovers both Thanjavur and Kalamkari suites."""
    suite = load_benchmark_suite(_BENCHMARKS_DIR)
    assert len(suite) >= 2
    suite_ids = {ds.dataset_id for ds in suite}
    assert "bench_thanjavur_craft_v1" in suite_ids
    assert "bench_sikalnayakanpet_kalamkari_v1" in suite_ids


def test_system_benchmark_runner_offline_execution(tmp_path: Path) -> None:
    """Verify SystemBenchmarkRunner runs offline benchmark and emits dual reports."""
    config = ExperimentConfig(
        experiment_id="exp_system_kalamkari_test",
        experiment_name="Kalamkari System Test",
        pipeline_stage="end_to_end",
        candidate=RetrievalCandidateConfig(
            candidate_id="hybrid_kalamkari_v1",
            strategy="hybrid",
            top_k=5,
        ),
        thresholds=EvaluationThresholds(
            min_precision_at_k=0.15,
            min_recall_at_k=0.5,
            min_ndcg_at_k=0.5,
            min_faithfulness_ratio=0.8,
            min_abstention_accuracy=0.7,
            max_unsafe_answer_rate=0.0,
            min_terminology_preservation_rate=0.85,
            min_proposition_fidelity_score=0.8,
            min_variation_preservation_score=0.75,
        ),
        system_provenance={"commit_hash": "mock_stage24_hash", "model_version": "gemini-flash"},
    )

    kalamkari_file = _BENCHMARKS_DIR / "kalamkari_craft_benchmark_v1.jsonl"
    dataset = load_benchmark_from_jsonl(kalamkari_file)

    runner = SystemBenchmarkRunner(config=config)
    report, json_path, md_path = runner.run_benchmark(
        dataset=dataset,
        output_dir=tmp_path,
    )

    # Invariants
    assert report.experiment_id == "exp_system_kalamkari_test"
    assert report.dataset_id == "bench_sikalnayakanpet_kalamkari_v1"
    assert report.sample_count == 5
    assert report.thresholds_passed is True

    # Provenance
    assert report.system_provenance["commit_hash"] == "mock_stage24_hash"
    assert report.system_provenance["evaluator_version"] == "2.0.0"

    # Artifact persistence
    assert json_path.is_file()
    assert md_path.is_file()

    loaded_report = load_evaluation_report(json_path)
    assert loaded_report.run_id == report.run_id
    assert loaded_report.metrics.mean_ndcg_at_k >= 0.50

    md_content = md_path.read_text(encoding="utf-8")
    assert "Evaluation Run Report:" in md_content
    assert "Summary Metrics" in md_content
    assert "Phase 8 Scientific Adjudication" in md_content


def test_system_benchmark_runner_with_retrieval_fn(tmp_path: Path) -> None:
    """Verify SystemBenchmarkRunner executes with a system callback function."""
    config = ExperimentConfig(
        experiment_id="exp_callback_test",
        experiment_name="Callback Pipeline Test",
        candidate=RetrievalCandidateConfig(
            candidate_id="callback_candidate",
            top_k=3,
        ),
    )

    kalamkari_file = _BENCHMARKS_DIR / "kalamkari_craft_benchmark_v1.jsonl"
    dataset = load_benchmark_from_jsonl(kalamkari_file)

    # Mock retrieval function returning top positive claims
    def mock_retrieval(query: str, k: int) -> list[Any]:
        for s in dataset.samples:
            if s.query_text == query:
                return s.positive_claim_ids[:k]
        return []

    runner = SystemBenchmarkRunner(config=config)
    report, _, _ = runner.run_benchmark(
        dataset=dataset,
        retrieval_fn=mock_retrieval,
        output_dir=tmp_path,
    )

    assert report.sample_count == 5
    assert report.metrics.mean_recall_at_k > 0.5
    assert report.metrics.mean_latency_ms >= 0.0


def test_system_benchmark_runner_suite_execution(tmp_path: Path) -> None:
    """Verify SystemBenchmarkRunner evaluates full multi-craft benchmark suite."""
    config = ExperimentConfig(
        experiment_id="exp_suite_run",
        experiment_name="Full Craft Suite Run",
        candidate=RetrievalCandidateConfig(
            candidate_id="suite_candidate",
            top_k=5,
        ),
    )

    runner = SystemBenchmarkRunner(config=config)
    reports = runner.run_suite(
        fixtures_dir=_BENCHMARKS_DIR,
        output_dir=tmp_path,
    )

    assert len(reports) >= 2
    report_datasets = {r.dataset_id for r in reports}
    assert "bench_thanjavur_craft_v1" in report_datasets
    assert "bench_sikalnayakanpet_kalamkari_v1" in report_datasets


def test_system_benchmark_runner_consent_compliance_enforcement(tmp_path: Path) -> None:
    """Verify SystemBenchmarkRunner enforces authoritative consent records and fails closed."""
    kalamkari_file = _BENCHMARKS_DIR / "kalamkari_craft_benchmark_v1.jsonl"
    dataset = load_benchmark_from_jsonl(kalamkari_file)

    config = ExperimentConfig(
        experiment_id="exp_consent_test",
        experiment_name="Consent Compliance Test",
        candidate=RetrievalCandidateConfig(candidate_id="c_consent"),
    )

    # 1. Active deeds for all artisans and media
    valid_deeds: list[ConsentDeed] = []
    for artisan_id in dataset.artisan_ids:
        valid_deeds.append(
            ConsentDeed(
                artisan_id=artisan_id,
                allows_evaluation_use=True,
                is_revoked=False,
            )
        )
    for sample in dataset.samples:
        for ref in sample.evidence_references:
            valid_deeds.append(
                ConsentDeed(
                    artisan_id=sample.artisan_id,
                    media_asset_id=ref.master_media_id,
                    allows_evaluation_use=True,
                    is_revoked=False,
                )
            )

    runner_valid = SystemBenchmarkRunner(config=config, consent_source=valid_deeds)
    report, _, _ = runner_valid.run_benchmark(dataset=dataset, output_dir=tmp_path)
    assert report.sample_count == len(dataset.samples)

    # 2. Incomplete deeds (missing one artisan) fails closed with ConsentViolationError
    incomplete_deeds = valid_deeds[1:]
    runner_missing = SystemBenchmarkRunner(config=config, consent_source=incomplete_deeds)
    with pytest.raises(ConsentViolationError, match="Consent policy violation"):
        runner_missing.run_benchmark(dataset=dataset, output_dir=tmp_path)

    # 3. Revoked deed fails closed
    revoked_deeds = [valid_deeds[0].revoke()] + valid_deeds[1:]
    runner_revoked = SystemBenchmarkRunner(config=config, consent_source=revoked_deeds)
    with pytest.raises(ConsentViolationError, match="Consent policy violation"):
        runner_revoked.run_benchmark(dataset=dataset, output_dir=tmp_path)
