#!/usr/bin/env python3
"""Cross-platform local quality runner for Kaivinai.

Executes identical quality checks to the CI foundation:
- Ruff Linting
- Ruff Formatting Verification
- Mypy Strict Static Type Checking
- Pytest Suite (Unit + Architecture Compliance)
"""

import argparse
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


def run_command(command: list[str], description: str, cwd: Path = REPO_ROOT) -> bool:
    """Execute a quality command and report outcome."""
    print(f"\n==> [RUNNING] {description}...")
    print(f"    Command: {' '.join(command)}")
    try:
        result = subprocess.run(command, cwd=cwd, check=False)
        if result.returncode == 0:
            print(f"==> [PASS] {description}")
            return True
        else:
            print(f"==> [FAIL] {description} (exit code: {result.returncode})")
            return False
    except OSError as e:
        print(f"==> [ERROR] {description} could not be executed: {e}")
        return False


def main() -> int:
    """Parse CLI options and run requested checks."""
    parser = argparse.ArgumentParser(
        description="Kaivinai local quality and CI parity runner."
    )
    parser.add_argument(
        "--lint-only", action="store_true", help="Run only Ruff lint check."
    )
    parser.add_argument(
        "--format-only", action="store_true", help="Run only Ruff format check."
    )
    parser.add_argument(
        "--type-only", action="store_true", help="Run only Mypy type check."
    )
    parser.add_argument(
        "--test-only", action="store_true", help="Run only Pytest test suite."
    )
    parser.add_argument(
        "--backend-only", action="store_true", help="Run all backend checks."
    )
    parser.add_argument(
        "--frontend-only", action="store_true", help="Run frontend type check."
    )
    parser.add_argument(
        "--verify-stack",
        "--with-stack",
        action="store_true",
        dest="verify_stack",
        help="Run local Docker Compose stack runtime smoke verification.",
    )

    args = parser.parse_args()

    python_bin = sys.executable
    import shutil

    npm_bin = shutil.which("npm")

    checks: list[tuple[list[str], str, Path]] = []

    run_all = not (
        args.lint_only
        or args.format_only
        or args.type_only
        or args.test_only
        or args.backend_only
        or args.frontend_only
    )

    if run_all or args.lint_only or args.backend_only:
        checks.append(
            (
                [python_bin, "-m", "ruff", "check", "backend", "scripts"],
                "Ruff Lint Check",
                REPO_ROOT,
            )
        )

    if run_all or args.format_only or args.backend_only:
        checks.append(
            (
                [python_bin, "-m", "ruff", "format", "--check", "backend", "scripts"],
                "Ruff Format Check",
                REPO_ROOT,
            )
        )

    if run_all or args.type_only or args.backend_only:
        checks.append(
            (
                [
                    python_bin,
                    "-m",
                    "mypy",
                    "--config-file",
                    "backend/pyproject.toml",
                    "backend",
                ],
                "Mypy Static Type Check",
                REPO_ROOT,
            )
        )

    if run_all or args.test_only or args.backend_only:
        checks.append(
            (
                [
                    python_bin,
                    "-m",
                    "pytest",
                    "-c",
                    "backend/pyproject.toml",
                    "backend/tests",
                    "-v",
                ],
                "Pytest Test Suite",
                REPO_ROOT,
            )
        )

    if (run_all or args.frontend_only) and npm_bin:
        frontend_dir = REPO_ROOT / "frontend"
        if (frontend_dir / "node_modules").is_dir():
            checks.append(
                (
                    [npm_bin, "run", "type-check"],
                    "Frontend TypeScript Type Check",
                    frontend_dir,
                )
            )

    if args.verify_stack:
        checks.append(
            (
                [python_bin, str(REPO_ROOT / "scripts" / "verify_local_stack.py")],
                "Docker Compose Local Stack Smoke Verification",
                REPO_ROOT,
            )
        )

    print("==================================================")
    print("      KAIVINAI LOCAL QUALITY & CI RUNNER          ")
    print("==================================================")

    failed: list[str] = []
    for cmd, desc, cwd in checks:
        if not run_command(cmd, desc, cwd=cwd):
            failed.append(desc)

    print("\n--------------------------------------------------")
    if not failed:
        print("ALL QUALITY CHECKS PASSED SUCCESSFULLY.")
        print("--------------------------------------------------")
        return 0
    else:
        print(f"QUALITY CHECKS FAILED ({len(failed)} failure(s)):")
        for f in failed:
            print(f"  - {f}")
        print("--------------------------------------------------")
        return 1


if __name__ == "__main__":
    sys.exit(main())
