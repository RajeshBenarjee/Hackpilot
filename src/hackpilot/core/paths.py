"""Filesystem locations derived from this file, never hard-coded."""

from pathlib import Path

# src/hackpilot/core/paths.py -> parents[3] is the project root.
PROJECT_ROOT = Path(__file__).resolve().parents[3]
