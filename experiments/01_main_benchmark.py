#!/usr/bin/env python3
"""Run 250-run primary benchmark (5 strategies x 2 schemas x 5 models x 5 seeds)."""

from collections import defaultdict
import json
import platform
import sys
import time
from pathlib import Path
import numpy as np
import pandas as pd
import psutil

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.features import FEATURES_11, FEATURES_20
from src.loaders import load_split
from src.metrics import all_positive_reference, compute_classification_metrics
from src.models import MODELS, PRIMARY_GRID_CONFIGS, SEEDS, fit_tuned_model, predict_scores, scale_split_features

STRATEGIES = ["unsw_to_cic", "cic_to_unsw", "time_wise", "pcap_wise", "host_wise"]
SCHEMAS = ["11_features", "20_features"]

RESULTS_DIR = ROOT / "results"
PREDICTIONS_DIR = RESULTS_DIR / "predictions"
METRICS_DIR = RESULTS_DIR / "metrics" / "main"


def run_single(strategy: str, schema: str, model_name: str, seed: int) -> dict:
    features = FEATURES_11 if schema == "11_features" else FEATURES_20
    needs_scaling = PRIMARY_GRID_CONFIGS[model_name]["needs_scaling"]

    train_df = load_split(strategy, "train")
    val_df = load_split(strategy, "val")
    test_df = load_split(strategy, "test")

    y_train = train_df["label"].values
    y_val = val_df["label"].values
    y_test = test_df["label"].values

    if needs_scaling:
        X_train, X_val, X_test, _ = scale_split_features(train_df, val_df, test_df, features)
    else:
        X_train = train_df[features].copy()
        X_val = val_df[features].copy()
        X_test = test_df[features].copy()

    model, best_params, val_f1, train_time = fit_tuned_model(
        model_name, X_train, y_train, X_val, y_val, seed, use_grid_search=True, if_threshold_mode="val_best"
    )

    t1 = time.time()
    test_pred, test_prob, test_raw = predict_scores(model, model_name, X_test)
    predict_time = time.time() - t1

    metrics = compute_classification_metrics(y_test, test_pred, test_prob, test_raw)

    pred_dir = PREDICTIONS_DIR / strategy / schema
    pred_dir.mkdir(parents=True, exist_ok=True)
    pd.DataFrame({
        "y_true": y_test,
        "y_pred": test_pred,
        "y_prob": test_prob,
        "raw_score": test_raw,
    }).to_parquet(pred_dir / f"{model_name}_seed{seed}.parquet", index=False)

    meta = {
        "strategy": strategy,
        "schema": schema,
        "features_used": features,
        "features_count": len(features),
        "model": model_name,
        "seed": seed,
        "train_time_sec": round(train_time, 4),
        "predict_time_sec": round(predict_time, 4),
        "hyperparameters": {k: (list(v) if isinstance(v, tuple) else v) for k, v in best_params.items()},
        "validation_f1": float(val_f1),
        "test_metrics": metrics,
        "system_info": {
            "python_version": platform.python_version(),
            "cpu_count": psutil.cpu_count(logical=True),
            "ram_gb": round(psutil.virtual_memory().total / 1e9, 2),
        },
    }

    METRICS_DIR.mkdir(parents=True, exist_ok=True)
    with open(METRICS_DIR / f"{strategy}_{schema}_{model_name}_seed{seed}_metrics.json", "w") as f:
        json.dump(meta, f, indent=2)
    return meta


def main() -> None:
    total = len(STRATEGIES) * len(SCHEMAS) * len(MODELS) * len(SEEDS)
    print(f"=== Running Primary Benchmark ({total} runs) ===")
    t0 = time.time()
    all_runs = []
    agg = defaultdict(lambda: defaultdict(lambda: defaultdict(lambda: defaultdict(list))))
    all_pos_refs = {}

    for strat in STRATEGIES:
        test_df = load_split(strat, "test")
        all_pos_refs[strat] = all_positive_reference(test_df["label"].values)
        for schema in SCHEMAS:
            print(f"\n--- {strat} | {schema} ---")
            for model_name in MODELS:
                tm = time.time()
                f1s = []
                for seed in SEEDS:
                    res = run_single(strat, schema, model_name, seed)
                    all_runs.append(res)
                    mets = res["test_metrics"]
                    f1s.append(mets["f1"])
                    for k, v in mets.items():
                        if isinstance(v, (int, float)) and v is not None:
                            agg[strat][schema][model_name][k].append(v)
                std = float(np.std(f1s, ddof=1)) if len(f1s) > 1 else 0.0
                print(f"  {model_name:<16}: F1 = {np.mean(f1s):.4f} ± {std:.4f} ({time.time() - tm:.1f}s)")

    summary = {"all_positive_reference": all_pos_refs, "results": {}}
    for strat in STRATEGIES:
        summary["results"][strat] = {}
        for schema in SCHEMAS:
            summary["results"][strat][schema] = {}
            for model_name in MODELS:
                summary["results"][strat][schema][model_name] = {}
                for k, vals in agg[strat][schema][model_name].items():
                    summary["results"][strat][schema][model_name][k] = {
                        "mean": round(float(np.mean(vals)), 4),
                        "std": round(float(np.std(vals, ddof=1)), 4) if len(vals) > 1 else 0.0,
                        "n_seeds": len(vals),
                        "values": [round(float(x), 6) for x in vals],
                    }

    out_path = RESULTS_DIR / "metrics" / "main_summary.json"
    with open(out_path, "w") as f:
        json.dump(summary, f, indent=2)
    print(f"\nSaved primary summary -> {out_path} ({time.time() - t0:.1f}s)")


if __name__ == "__main__":
    main()
