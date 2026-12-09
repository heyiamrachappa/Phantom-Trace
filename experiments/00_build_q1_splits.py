#!/usr/bin/env python3
"""Build all pure Q1 corpora (SI units) and non-leaking splits with exact row IDs."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.splitters import build_q1_corpora_and_splits

RESULTS_DIR = ROOT / "results"


def main() -> None:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    report = build_q1_corpora_and_splits()
    out_path = RESULTS_DIR / "q1_splits_report.json"
    with open(out_path, "w") as f:
        json.dump(report, f, indent=2)
    print(f"Saved Q1 split report -> {out_path}")
    for name, info in report.items():
        print(f"  {name:<16}: train={info['train']['total']:>6} (prev={info['train']['prevalence']:.3f}), "
              f"val={info['val']['total']:>5} (prev={info['val']['prevalence']:.3f}), "
              f"test={info['test']['total']:>6} (prev={info['test']['prevalence']:.3f}, dup={info['test']['dup_pct_11']}%)")


if __name__ == "__main__":
    main()
