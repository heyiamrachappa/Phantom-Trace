#!/usr/bin/env python3
"""Master reproducible PhantomTrace V5 pipeline runner (E1-E8 + HIKARI + Tables + Figures)."""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PYTHON = sys.executable

STEPS = [
    "experiments/00_build_splits.py",
    "experiments/01_primary_and_lodo.py",
    "experiments/02_operational_and_calib.py",
    "experiments/03_ablations_unit_dedup.py",
    "experiments/07_v5_hikari_external.py",
    "experiments/04_adaptation_benchmark.py",
    "experiments/05_psri_validation.py",
    "experiments/06_attribution_and_stats.py",
    "experiments/08_v5_forensic_ablations.py",
    "scripts/make_tables.py",
    "scripts/make_figures.py",
]


def main() -> None:
    for rel in STEPS:
        print(f"\n{'=' * 72}\nRUNNING: {rel}\n{'=' * 72}", flush=True)
        subprocess.check_call([PYTHON, str(ROOT / rel)], cwd=str(ROOT))
    print("\nALL V5 PHANTOMTRACE EXPERIMENTS AND ARTIFACTS COMPLETED CLEANLY.")


if __name__ == "__main__":
    main()
