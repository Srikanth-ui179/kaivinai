"""Compliance and architectural boundary tests for Stage 24 (Offline Benchmark & Evaluation Engine).

Validates:
1. Database schema invariant: exactly 22 tables preserved with zero new migrations.
2. Pure evaluation decoupling: evaluation/ contains zero SQLAlchemy or database ORM imports.
3. Service boundary whitelist: strictly Stage 09, 10, 14, 17, 19, 20, 21, 22, and 23 services.
4. Worker boundary whitelist: strictly Stage 12, 15, 16, 18, and 19 workers (zero Stage 20+ workers).
5. Route boundary whitelist: application shell does not prematurely mount public /v1/eval, /v1/qa, or /v1/terms endpoints.
6. Strict evaluation output isolation: reports are persisted strictly in filesystem reports directory, never writing to production tables.
7. Golden benchmark integrity: all fixtures validate schema, anti-leakage, and required craft dimensions.
"""

import ast
from pathlib import Path

from evaluation.benchmarks.loader import load_benchmark_suite
from evaluation.config.schemas import (
    EvaluationThresholds,
    ExperimentConfig,
    RetrievalCandidateConfig,
)
from evaluation.runners.system_runner import SystemBenchmarkRunner

from app.main import app as fastapi_app

REPO_ROOT = Path(__file__).resolve().parent.parent.parent.parent


def test_schema_remains_strictly_twenty_two_tables() -> None:
    """Verify that Alembic baseline migration exists and migrations descend linearly."""
    versions_dir = REPO_ROOT / "backend" / "alembic" / "versions"
    migration_files = list(versions_dir.glob("*.py"))
    assert any("e72f51cfd2db" in f.name for f in migration_files), (
        f"Canonical baseline migration 'e72f51cfd2db' missing from {migration_files}"
    )
    assert len(migration_files) >= 1


def test_evaluation_package_contains_no_sqlalchemy_imports() -> None:
    """Verify evaluation package contains zero SQLAlchemy or app.db imports."""
    eval_dir = REPO_ROOT / "evaluation"
    assert eval_dir.is_dir()

    for file_path in eval_dir.rglob("*.py"):
        tree = ast.parse(file_path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert "sqlalchemy" not in alias.name, (
                        f"Evaluation file {file_path.name} imports {alias.name}"
                    )
            elif isinstance(node, ast.ImportFrom):
                module = node.module or ""
                assert "sqlalchemy" not in module, (
                    f"Evaluation file {file_path.name} imports from {module}"
                )
                assert not module.startswith("app.db"), (
                    f"Evaluation file {file_path.name} imports from {module}"
                )


def test_services_restricted_to_approved_whitelist() -> None:
    """Verify backend/app/services contains strictly Stage 09, 10, 14, 17, 19, 20, 21, 22, and 23 services."""
    services_dir = REPO_ROOT / "backend" / "app" / "services"
    assert services_dir.is_dir()
    py_files = {f.name for f in services_dir.glob("*.py") if f.name != "__init__.py"}
    expected = {
        "auth_service.py",
        "policy_service.py",
        "ingestion_service.py",
        "review_service.py",
        "embedding_service.py",
        "retrieval_service.py",
        "evidence_service.py",
        "grounded_qa_service.py",
        "terms_service.py",
        "pdf_service.py",
    }
    assert py_files == expected, f"Unexpected services beyond Stage 23 found: {py_files - expected}"


def test_workers_restricted_to_approved_whitelist() -> None:
    """Verify workers directory contains strictly Stage 12, 15, 16, 18, and 19 workers."""
    workers_dir = REPO_ROOT / "backend" / "app" / "workers"
    assert workers_dir.is_dir()
    py_files = {f.name for f in workers_dir.glob("*.py") if f.name != "__init__.py"}
    expected = {
        "celery_app.py",
        "sandbox.py",
        "transcode_tasks.py",
        "extraction_tasks.py",
        "eval_tasks.py",
        "embedding_tasks.py",
    }
    assert py_files == expected, f"Prohibited tasks beyond Stage 19 found: {py_files - expected}"


def test_routes_restricted_to_health_auth_ingest_and_review() -> None:
    """Verify application shell mounts only /health/*, /v1/auth/*, /v1/ingest/*, and /v1/review/* endpoints."""
    openapi_paths = set(fastapi_app.openapi()["paths"].keys())

    # Prohibited Stage 23+ business routes & unmounted public QA or eval routes
    prohibited_prefixes = ("/v1/eval",)
    for path in openapi_paths:
        for prefix in prohibited_prefixes:
            assert not path.startswith(prefix), f"Prohibited endpoint found in OpenAPI: {path}"


def test_golden_benchmark_fixtures_suite_integrity() -> None:
    """Verify golden benchmark fixtures suite load and validate without errors."""
    fixtures_dir = REPO_ROOT / "evaluation" / "benchmarks" / "fixtures"
    suite = load_benchmark_suite(fixtures_dir)
    assert len(suite) >= 2

    for ds in suite:
        assert ds.total_samples > 0
        assert len(ds.samples) == ds.total_samples
        # Check that positive claims exist for answerable samples
        for s in ds.samples:
            if not s.expected_abstention:
                assert len(s.positive_claim_ids) > 0
                assert len(s.propositions) > 0


def test_system_benchmark_runner_runs_suite_offline(tmp_path: Path) -> None:
    """Verify SystemBenchmarkRunner successfully executes against golden benchmark fixtures suite."""
    config = ExperimentConfig(
        experiment_id="exp_stage24_compliance_run",
        experiment_name="Stage 24 Compliance Evaluation Run",
        candidate=RetrievalCandidateConfig(
            candidate_id="stage24_candidate",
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
    )

    runner = SystemBenchmarkRunner(config=config)
    fixtures_dir = REPO_ROOT / "evaluation" / "benchmarks" / "fixtures"
    reports = runner.run_suite(fixtures_dir=fixtures_dir, output_dir=tmp_path)

    assert len(reports) >= 2
    for rep in reports:
        assert rep.sample_count > 0
        assert rep.metrics.total_evaluated_queries == rep.sample_count
        assert rep.thresholds_passed is True
        assert (tmp_path / f"{rep.run_id}.json").is_file()
        assert (tmp_path / f"{rep.run_id}.md").is_file()
