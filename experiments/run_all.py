#!/usr/bin/env python3
"""Run the entire PhantomTrace experimental suite sequentially."""

import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = [
    "experiments/00_build_splits.py",
    "experiments/01_main_benchmark.py",
    "experiments/02_statistics.py",
    "experiments/03_unit_ablation.py",
    "experiments/04_duplicate_audit.py",
    "experiments/05_calibration.py",
    "experiments/06_third_dataset.py",
    "experiments/07_common_support.py",
    "experiments/08_importance.py",
]


def main() -> None:
    t_start = time.time()
    for rel in SCRIPTS:
        script = ROOT / rel
        print(f"\n{'=' * 70}\nRUNNING {rel}\n{'=' * 70}", flush=True)
        subprocess.run([sys.executable, str(script)], check=True, cwd=str(ROOT))
    print(f"\nAll benchmark scripts finished in {time.time() - t_start:.1f}s")


if __name__ == "__main__":
    main()
