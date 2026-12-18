#!/usr/bin/env python3
"""Compatibility entry point: `python hayula_agents.py "task"` still works from a clone.

The code now lives in the `hayula` package; after installing, use the `hayula` command.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from hayula.cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
