#!/usr/bin/env python3
"""Compatibility entry point for the setup wizard. Prefer `hayula setup`."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from hayula.setup_wizard import run_wizard  # noqa: E402

if __name__ == "__main__":
    sys.exit(run_wizard())
