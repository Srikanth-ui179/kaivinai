"""Structured report artifact persistence and executive summary generation."""

import json
from pathlib import Path

from evaluation.runners.evaluator import EvaluationReport

DEFAULT_REPORTS_DIR = Path(__file__).resolve().parent


def save_evaluation_report(
    report: EvaluationReport,
    directory: Path | None = None,
) -> tuple[Path, Path]:
    """Persist an evaluation report as structured JSON and human-readable Markdown.

    Enforces strict physical separation: Evaluation run artifacts are persisted strictly
    in the designated evaluation directory, completely isolated from production database
    tables and artisan-approved knowledge claims.
    """
    target_dir = directory or DEFAULT_REPORTS_DIR
    target_dir.mkdir(parents=True, exist_ok=True)

    json_path = target_dir / f"{report.run_id}.json"
    md_path = target_dir / f"{report.run_id}.md"

    # 1. Write structured JSON artifact
    json_path.write_text(report.model_dump_json(indent=2), encoding="utf-8")

    # 2. Write Markdown executive summary
    metrics = report.metrics
    status_badge = "PASSED" if report.thresholds_passed else "FAILED"
    status_icon = "🟢" if report.thresholds_passed else "🔴"

    lines = [
        f"# Evaluation Run Report: {report.run_id}",
        "",
        f"- **Experiment ID**: `{report.experiment_id}`",
        f"- **Benchmark Dataset**: `{report.dataset_id}` (v{report.dataset_version})",
        f"- **Timestamp**: `{report.timestamp.isoformat()}`",
        f"- **Sample Count**: `{report.sample_count}`",
        f"- **Threshold Status**: {status_icon} **{status_badge}**",
        "",
        "## Summary Metrics",
        "",
        "| Metric Dimension | Observed Score | Evaluation Hierarchy Tier |",
        "| :--- | :--- | :--- |",
        f"| **Mean Precision@K** | `{metrics.mean_precision_at_k:.4f}` | Tier 3: Retrieval Quality |",
        f"| **Mean Recall@K** | `{metrics.mean_recall_at_k:.4f}` | Tier 3: Retrieval Quality |",
        f"| **Mean MRR** | `{metrics.mean_mrr:.4f}` | Tier 3: Retrieval Quality |",
        f"| **Mean Hit Rate@K** | `{metrics.mean_hit_rate_at_k:.4f}` | Tier 3: Retrieval Quality |",
        f"| **Mean MAP** | `{metrics.mean_map:.4f}` | Tier 3: Retrieval Quality |",
        f"| **Faithfulness Ratio** | `{metrics.mean_faithfulness_ratio:.4f}` | Tier 4: Groundedness |",
        f"| **Unsupported Claim Rate** | `{metrics.mean_unsupported_claim_rate:.4f}` | Tier 4: Groundedness |",
        f"| **Citation Precision** | `{metrics.mean_citation_precision:.4f}` | Tier 1: Evidence Correctness |",
        f"| **Citation Recall** | `{metrics.mean_citation_recall:.4f}` | Tier 1: Evidence Correctness |",
        f"| **Abstention Accuracy** | `{metrics.abstention_accuracy:.4f}` | Tier 5: Abstention Correctness |",
        f"| **Unsafe Answer Rate** | `{metrics.unsafe_answer_rate:.4f}` | Tier 5: Abstention Correctness |",
        f"| **False Refusal Rate** | `{metrics.false_refusal_rate:.4f}` | Tier 5: Abstention Correctness |",
        f"| **Variation Preservation** | `{metrics.mean_variation_preservation:.4f}` | Tier 7: Multi-Artisan Variations |",
        "",
    ]

    if report.threshold_failures:
        lines.extend(
            [
                "## Threshold Violations",
                "",
                "The following quality thresholds were not satisfied:",
                "",
            ]
        )
        for failure in report.threshold_failures:
            lines.append(f"- ❌ {failure}")
        lines.append("")

    lines.extend(
        [
            "---",
            "*Phase 8 Scientific Adjudication: Model-based evaluation outputs are evaluation artifacts and must never automatically become authoritative gold labels.*",
            "",
        ]
    )

    md_path.write_text("\n".join(lines), encoding="utf-8")

    return json_path, md_path


def load_evaluation_report(json_path: Path | str) -> EvaluationReport:
    """Load a persisted EvaluationReport from JSON."""
    path = Path(json_path)
    if not path.is_file():
        raise FileNotFoundError(f"Evaluation report not found: {path}")

    raw_data = json.loads(path.read_text(encoding="utf-8"))
    return EvaluationReport.model_validate(raw_data)
