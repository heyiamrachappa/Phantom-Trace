#!/usr/bin/env python3
"""Run unit-corrected common-support feature ablation (Table 19)."""

import json
import sys
import time
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.features import FEATURES_5_CORE, FEATURES_7_COMMON, standardize_units
from src.loaders import load_mapped_ton_iot, load_split
from src.metrics import all_positive_reference, compute_classification_metrics
from src.models import FIXED_MODEL_CONFIGS, MODELS, SEEDS, fit_tuned_model, predict_scores, scale_split_features

ABLATION_DIR = ROOT / "results" / "ablation"


def _eval_pair(name: str, tr, va, te, features: list[str]) -> dict:
    print(f"\n--- {name} ({len(features)} features) ---")
    y_tr = tr["label"].values
    y_va = va["label"].values
    y_te = te["label"].values

    out = {"all_positive_reference": all_positive_reference(y_te), "features": features, "models": {}}
    for m in MODELS:
        needs_scaling = FIXED_MODEL_CONFIGS[m]["needs_scaling"]
        if needs_scaling:
            X_tr, X_va, X_te, _ = scale_split_features(tr, va, te, features)
        else:
            X_tr, X_va, X_te = tr[features], va[features], te[features]

        seed_runs = []
        for seed in SEEDS:
            clf, _, _, _ = fit_tuned_model(m, X_tr, y_tr, X_va, y_va, seed, use_grid_search=False, if_threshold_mode="val_best")
            preds, probs, raw = predict_scores(clf, m, X_te)
            seed_runs.append(compute_classification_metrics(y_te, preds, probs, raw))

        out["models"][m] = {}
        for k in ["f1", "mcc", "balanced_accuracy", "roc_auc", "pr_auc", "ppr"]:
            vals = [r[k] for r in seed_runs if r[k] is not None]
            out["models"][m][k] = {
                "mean": round(float(np.mean(vals)), 4),
                "std": round(float(np.std(vals, ddof=1)), 4) if len(vals) > 1 else 0.0,
            }
        rm = out["models"][m]
        print(f"  {m:<16}: F1={rm['f1']['mean']:.4f}±{rm['f1']['std']:.4f}, MCC={rm['mcc']['mean']:.4f}, BA={rm['balanced_accuracy']['mean']:.4f}, ROC={rm['roc_auc']['mean']:.4f}, PPR={rm['ppr']['mean']:.4f}")
    return out


def main() -> None:
    ABLATION_DIR.mkdir(parents=True, exist_ok=True)
    t0 = time.time()

    u2c_tr = standardize_units(load_split("unsw_to_cic", "train"), "unsw")
    u2c_va = standardize_units(load_split("unsw_to_cic", "val"), "unsw")
    u2c_te = standardize_units(load_split("unsw_to_cic", "test"), "cic")

    c2u_tr = standardize_units(load_split("cic_to_unsw", "train"), "cic")
    c2u_va = standardize_units(load_split("cic_to_unsw", "val"), "cic")
    c2u_te = standardize_units(load_split("cic_to_unsw", "test"), "unsw")

    ton_te = standardize_units(load_mapped_ton_iot(), "ton")

    summary = {
        "unsw_to_cic_7_common": _eval_pair("unsw_to_cic (7 common)", u2c_tr, u2c_va, u2c_te, FEATURES_7_COMMON),
        "unsw_to_cic_5_core": _eval_pair("unsw_to_cic (5 core)", u2c_tr, u2c_va, u2c_te, FEATURES_5_CORE),
        "cic_to_unsw_7_common": _eval_pair("cic_to_unsw (7 common)", c2u_tr, c2u_va, c2u_te, FEATURES_7_COMMON),
        "cic_to_unsw_5_core": _eval_pair("cic_to_unsw (5 core)", c2u_tr, c2u_va, c2u_te, FEATURES_5_CORE),
        "unsw_to_ton_5_core": _eval_pair("unsw_to_ton (5 core)", u2c_tr, u2c_va, ton_te, FEATURES_5_CORE),
        "cic_to_ton_5_core": _eval_pair("cic_to_ton (5 core)", c2u_tr, c2u_va, ton_te, FEATURES_5_CORE),
    }

    out_path = ABLATION_DIR / "common_support.json"
    with open(out_path, "w") as f:
        json.dump(summary, f, indent=2)
    print(f"\nSaved common-support ablation -> {out_path} ({time.time() - t0:.1f}s)")


if __name__ == "__main__":
    main()
