"""Pytest configuration and root path resolution for Kaivinai test suite."""

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent

# Ensure repository root is on sys.path for evaluation package imports
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

# Ensure backend directory is on sys.path for app package imports
backend_dir = REPO_ROOT / "backend"
if str(backend_dir) not in sys.path:
    sys.path.insert(0, str(backend_dir))
