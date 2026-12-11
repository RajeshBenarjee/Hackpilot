"""Filesystem locations derived from this file, never hard-coded."""

from pathlib import Path

# src/hackpilot/core/paths.py -> parents[3] is the project root.
PROJECT_ROOT = Path(__file__).resolve().parents[3]
DATA_DIR = PROJECT_ROOT / "data"
# Written by ``python -m hackpilot.seed``; fake mode loads its tabs from here.
SYNTHETIC_DIR = DATA_DIR / "synthetic"
FONTS_DIR = DATA_DIR / "fonts"  # Noto Sans (+ Telugu, Devanagari), OFL licence
# Every generated output (posters, certificates, reports, demo run).
ARTIFACTS_DIR = PROJECT_ROOT / "artifacts"
