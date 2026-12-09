#!/usr/bin/env python3
"""Build all five canonical evaluation splits and export feature/split audit metadata."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.features import CIC_MAPPING, FEATURES_20, TON_MAPPING, UNSW_MAPPING
from src.loaders import SPLITS_DIR, load_mapped_cic, load_mapped_ton_iot, load_mapped_unsw
from src.splitters import build_all_splits

RESULTS_DIR = ROOT / "results"


def _fmt_mapping(mapping: dict) -> dict:
    return {k: {"source_col": v[0], "type": v[1], "note": v[2]} for k, v in mapping.items()}


def main() -> None:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    report = build_all_splits(out_dir=SPLITS_DIR)

    splits_path = RESULTS_DIR / "unified_splits_report.json"
    with open(splits_path, "w") as f:
        json.dump(report, f, indent=2)

    cic = load_mapped_cic()
    unsw = load_mapped_unsw()
    ton = load_mapped_ton_iot()
    mapping_report = {
        "canonical_schema": FEATURES_20,
        "schema_size": len(FEATURES_20),
        "cic_ids_2017_mapping": _fmt_mapping(CIC_MAPPING),
        "unsw_nb15_mapping": _fmt_mapping(UNSW_MAPPING),
        "ton_iot_mapping": _fmt_mapping(TON_MAPPING),
        "dataset_summaries": {
            "cic_mapped": {"rows": int(len(cic)), "label_counts": {str(k): int(v) for k, v in cic["label"].value_counts().items()}},
            "unsw_mapped": {"rows": int(len(unsw)), "label_counts": {str(k): int(v) for k, v in unsw["label"].value_counts().items()}},
            "ton_iot_mapped": {"rows": int(len(ton)), "label_counts": {str(k): int(v) for k, v in ton["label"].value_counts().items()}},
        },
    }
    map_path = RESULTS_DIR / "feature_mapping_report.json"
    with open(map_path, "w") as f:
        json.dump(mapping_report, f, indent=2)

    print(f"Saved split report -> {splits_path}")
    print(f"Saved mapping report -> {map_path}")
    for strat, info in report.items():
        te = info["test"]
        print(f"  {strat:<12}: train={info['train']['total']:>5}, val={info['val']['total']:>4}, test={te['total']:>6} (prev={te['prevalence']:.4f})")


if __name__ == "__main__":
    main()
