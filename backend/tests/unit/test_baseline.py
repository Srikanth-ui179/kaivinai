"""Baseline test verifying backend testing harness and Python environment."""

import sys


def test_python_version_baseline() -> None:
    """Verify Python runtime meets minimum requirement (>=3.11)."""
    assert sys.version_info >= (3, 11)


def test_package_structure_importable() -> None:
    """Verify backend root package can be imported."""
    import app

    assert app is not None
