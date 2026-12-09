#!/usr/bin/env python3
"""Run feature-unit mismatch ablation (Table 10) and complete SI-unit benchmark (Table 11)."""

import json
import sys
import time
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.features import FEATURES_11, harmonize_cic_first_pass, standardize_units
from src.loaders import load_split
from src.metrics import all_positive_reference, compute_classification_metrics
from src.models import FIXED_MODEL_CONFIGS, MODELS, SEEDS, fit_tuned_model, predict_scores, scale_split_features

ABLATION_DIR = ROOT / "results" / "ablation"
ABLAT_STRATS = ["unsw_to_cic", "cic_to_unsw"]
COMPLETE_STRATS = ["unsw_to_cic", "cic_to_unsw", "pcap_wise", "time_wise"]
REPRESENTATIONS = ["original_raw", "iat_only_first_pass", "iat_mean_removed", "complete_correction"]


def _transform_split(df: pd.DataFrame, rep: str) -> pd.DataFrame:
    if rep == "original_raw":
        return df.copy()
    if rep == "iat_only_first_pass":
        return harmonize_cic_first_pass(df)
    if rep == "iat_mean_removed":
        return df.copy()
    if rep == "complete_correction":
        return standardize_units(df)
    raise ValueError(f"Unknown representation: {rep}")


def _eval_condition(
    strategy: str,
    rep: str,
    model_name: str,
    if_threshold_mode: str = "val_best",
) -> dict:
    tr_raw = load_split(strategy, "train")
    va_raw = load_split(strategy, "val")
    te_raw = load_split(strategy, "test")

    tr = _transform_split(tr_raw, rep)
    va = _transform_split(va_raw, rep)
    te = _transform_split(te_raw, rep)

    feats = [f for f in FEATURES_11 if f != "flow_interval_mean"] if rep == "iat_mean_removed" else list(FEATURES_11)
    needs_scaling = FIXED_MODEL_CONFIGS[model_name]["needs_scaling"]

    y_tr = tr["label"].values
    y_va = va["label"].values
    y_te = te["label"].values

    if needs_scaling:
        X_tr, X_va, X_te, _ = scale_split_features(tr, va, te, feats)
    else:
        X_tr, X_va, X_te = tr[feats], va[feats], te[feats]

    seed_runs = []
    for seed in SEEDS:
        clf, _, _, _ = fit_tuned_model(
            model_name, X_tr, y_tr, X_va, y_va, seed, use_grid_search=False, if_threshold_mode=if_threshold_mode
        )
        preds, probs, raw = predict_scores(clf, model_name, X_te)
        seed_runs.append(compute_classification_metrics(y_te, preds, probs, raw))

    def _agg(key: str) -> dict:
        vals = [r[key] for r in seed_runs if r[key] is not None]
        return {
            "mean": round(float(np.mean(vals)), 4),
            "std": round(float(np.std(vals, ddof=1)), 4) if len(vals) > 1 else 0.0,
        }

    return {
        "f1": _agg("f1"),
        "mcc": _agg("mcc"),
        "balanced_accuracy": _agg("balanced_accuracy"),
        "roc_auc": _agg("roc_auc"),
        "pr_auc": _agg("pr_auc"),
        "ppr": _agg("ppr"),
        "per_seed": [{"seed": s, **{k: r[k] for k in ["f1", "mcc", "balanced_accuracy", "roc_auc", "pr_auc", "ppr"]}} for s, r in zip(SEEDS, seed_runs)],
    }


def main() -> None:
    ABLATION_DIR.mkdir(parents=True, exist_ok=True)
    t0 = time.time()

    # Table 10: Feature-unit ablation on unsw_to_cic and cic_to_unsw
    print("=== Running Unit Mismatch Ablation (Table 10) ===")
    ablation_summary = {}
    csv_rows = []
    for direction in ABLAT_STRATS:
        ablation_summary[direction] = {}
        for rep in REPRESENTATIONS:
            ablation_summary[direction][rep] = {}
            for m in MODELS:
                res = _eval_condition(direction, rep, m, if_threshold_mode="val_best")
                ablation_summary[direction][rep][m] = {k: v for k, v in res.items() if k != "per_seed"}
                for row in res["per_seed"]:
                    csv_rows.append({"direction": direction, "representation": rep, "model": m, **row})
                print(f"  [{direction} | {rep:<20}] {m:<16}: F1={res['f1']['mean']:.4f}±{res['f1']['std']:.4f}, MCC={res['mcc']['mean']:.4f}")

        # Condition (d'): Complete correction + IF default zero threshold
        if_zero = _eval_condition(direction, "complete_correction", "isolation_forest", if_threshold_mode="zero")
        ablation_summary[direction]["complete_correction_if_zero"] = {k: v for k, v in if_zero.items() if k != "per_seed"}
        for row in if_zero["per_seed"]:
            csv_rows.append({"direction": direction, "representation": "complete_correction_if_zero", "model": "isolation_forest", **row})
        print(f"  [{direction} | complete_if_zero    ] isolation_forest: F1={if_zero['f1']['mean']:.4f}±{if_zero['f1']['std']:.4f}, MCC={if_zero['mcc']['mean']:.4f}")

    # Table 11: Complete unit-corrected benchmark across unsw_to_cic, cic_to_unsw, pcap_wise, time_wise
    print("\n=== Running Complete Unit-Corrected Benchmark (Table 11) ===")
    complete_bench = {"all_positive_reference": {}, "results": {}}
    for strat in COMPLETE_STRATS:
        te_df = load_split(strat, "test")
        complete_bench["all_positive_reference"][strat] = all_positive_reference(te_df["label"].values)
        complete_bench["results"][strat] = {}
        for m in MODELS:
            if strat in ABLAT_STRATS:
                res_summary = ablation_summary[strat]["complete_correction"][m]
            else:
                res = _eval_condition(strat, "complete_correction", m, if_threshold_mode="val_best")
                res_summary = {k: v for k, v in res.items() if k != "per_seed"}
            complete_bench["results"][strat][m] = res_summary
            print(f"  [{strat:<12}] {m:<16}: F1={res_summary['f1']['mean']:.4f}±{res_summary['f1']['std']:.4f}, MCC={res_summary['mcc']['mean']:.4f}, BA={res_summary['balanced_accuracy']['mean']:.4f}, ROC={res_summary['roc_auc']['mean']:.4f}, PPR={res_summary['ppr']['mean']:.4f}")

    pd.DataFrame(csv_rows).to_csv(ABLATION_DIR / "unit_mismatch_ablation.csv", index=False)
    with open(ABLATION_DIR / "unit_mismatch_ablation.json", "w") as f:
        json.dump(ablation_summary, f, indent=2)
    with open(ABLATION_DIR / "complete_unit_benchmark.json", "w") as f:
        json.dump(complete_bench, f, indent=2)

    print(f"\nSaved unit ablation and complete benchmark in {time.time() - t0:.1f}s")


if __name__ == "__main__":
    main()
