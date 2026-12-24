#!/usr/bin/env python3
"""Build all 22 V4 leakage-free corpora and splits with Kish N_eff & IP isolation audits."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.splitters import build_v4_corpora_and_splits

RESULTS_DIR = ROOT / "results"


def main() -> None:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    report = build_v4_corpora_and_splits()
    out_path = RESULTS_DIR / "v4_splits_report.json"
    with open(out_path, "w") as f:
        json.dump(report, f, indent=2)
    print(f"Saved V4 split report ({len(report)} cohorts) -> {out_path}")
    for name, info in report.items():
        neff = info["test"].get("cluster_stats", {}).get("kish_n_eff", "—")
        print(
            f"  {name:<24} | tr={info['train']['total']:>6} (pi={info['train']['prevalence']:.3f}) "
            f"| te={info['test']['total']:>6} (pi={info['test']['prevalence']:.3f}, dup={info['test']['dup_pct_11']:>5.1f}%, N_eff={neff})"
        )


if __name__ == "__main__":
    main()
