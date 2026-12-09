#!/usr/bin/env python3
"""Run the entire PhantomTrace Q1 experimental suite sequentially."""

import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = [
    "experiments/00_build_q1_splits.py",
    "experiments/01_primary_benchmark.py",
    "experiments/02_operational_prevalence.py",
    "experiments/03_ablation_and_cleaning.py",
    "experiments/04_calibration_and_adaptation.py",
    "experiments/05_second_attack_dos.py",
    "experiments/06_statistics_and_shift.py",
    "experiments/07_importance.py",
]


def main() -> None:
    t0 = time.time()
    for rel in SCRIPTS:
        print(f"\n{'=' * 72}\nRUNNING {rel}\n{'=' * 72}", flush=True)
        subprocess.run([sys.executable, str(ROOT / rel)], check=True, cwd=str(ROOT))
    print(f"\nAll Q1 experiments finished in {time.time() - t0:.1f}s")


if __name__ == "__main__":
    main()
