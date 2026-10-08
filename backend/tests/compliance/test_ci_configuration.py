"""Architecture Compliance Verification Tests for Stage 03.

Validates that Early Minimal CI Quality Foundation is established per Phase 14:
1. GitHub Actions CI workflow exists and enforces Tier 01 quality gates:
   - Ruff linting
   - Ruff format checking
   - Mypy static type checking
   - Pytest execution
   - Frontend TypeScript type checking
2. Local check runner exists and provides local-to-CI parity.
"""

import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent.parent


def test_ci_workflow_manifest_exists_and_configured() -> None:
    """Verify that .github/workflows/ci.yml exists and defines automated quality gates."""
    ci_yml_path = REPO_ROOT / ".github" / "workflows" / "ci.yml"
    assert ci_yml_path.is_file(), "CI workflow .github/workflows/ci.yml must exist"

    content = ci_yml_path.read_text(encoding="utf-8")

    # Verify triggers
    assert "push:" in content, "CI workflow must trigger on push"
    assert "pull_request:" in content, "CI workflow must trigger on pull_request"

    # Verify jobs
    assert "backend-quality:" in content, "CI workflow must define backend-quality job"
    assert "frontend-quality:" in content, "CI workflow must define frontend-quality job"


def test_ci_workflow_enforces_tier_01_quality_gates() -> None:
    """Verify that CI workflow executes all required Tier 01 quality gates."""
    ci_yml_path = REPO_ROOT / ".github" / "workflows" / "ci.yml"
    content = ci_yml_path.read_text(encoding="utf-8")

    # Backend quality gates
    assert "ruff check backend" in content, "CI workflow must execute Ruff lint check"
    assert "ruff format --check backend" in content, "CI workflow must execute Ruff format check"
    assert "mypy" in content, "CI workflow must execute Mypy static type check"
    assert "pytest" in content, "CI workflow must execute Pytest suite"

    # Frontend quality gates
    assert "npm run type-check" in content, "CI workflow must execute Next.js TypeScript type check"


def test_local_runner_script_exists_and_functional() -> None:
    """Verify that scripts/run_checks.py exists and supports command line invocation."""
    script_path = REPO_ROOT / "scripts" / "run_checks.py"
    assert script_path.is_file(), "scripts/run_checks.py must exist"

    # Execute with --help to verify syntax and argument parsing
    result = subprocess.run(
        [sys.executable, str(script_path), "--help"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, f"run_checks.py --help failed with: {result.stderr}"
    assert "Kaivinai local quality and CI parity runner" in result.stdout
