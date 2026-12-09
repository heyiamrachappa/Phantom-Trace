#!/usr/bin/env python3
"""Q1 Statistics & Distribution Shift Diagnostics:
1. 1,000-resample stratified bootstrap 95% CIs over test predictions
2. Paired McNemar tests (Holm-Bonferroni corrected)
3. Per-feature Wasserstein-1 distance and two-sample KS statistics + logit/prob collapse diagnostics
"""

from itertools import combinations
import json
import sys
import time
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.features import FEATURES_11, FEATURES_5_CORE
from src.loaders import load_split
from src.metrics import bootstrap_metric_cis, feature_shift_diagnostics, mcnemar_test
from src.models import MODELS, fit_unified_model, predict_unified, scale_features

PRED_DIR = ROOT / "results" / "predictions"
OUT_PATH = ROOT / "results" / "metrics" / "q1_statistics_and_shift.json"
STRATEGIES = ["unsw_to_cic", "cic_to_unsw", "time_wise", "host_wise"]


def _holm_bonferroni(raw_p: dict[str, dict]) -> dict[str, dict]:
    items = sorted(raw_p.items(), key=lambda kv: kv[1]["p_value"])
    m = len(items)
    running_max = 0.0
    out = {}
    for rank, (k, d) in enumerate(items):
        p_adj = min(1.0, d["p_value"] * (m - rank))
        running_max = max(running_max, p_adj)
        out[k] = {**d, "p_holm": running_max, "significant_005": bool(running_max < 0.05)}
    return out


def main() -> None:
    t0 = time.time()
    out = {"bootstrap_cis_95": {}, "mcnemar_pairwise": {}, "feature_shift_wasserstein_ks": {}, "probability_collapse_diagnostics": {}}

    # 1 & 2. Bootstrap 95% CIs & Paired McNemar Tests on saved seed-42 predictions (5_core & 11_si)
    for strat in STRATEGIES:
        out["bootstrap_cis_95"][strat] = {}
        out["mcnemar_pairwise"][strat] = {}
        for sc in ["5_core", "11_si"]:
            preds_map = {}
            out["bootstrap_cis_95"][strat][sc] = {}
            for m in MODELS:
                df = pd.read_parquet(PRED_DIR / strat / sc / f"{m}_seed42.parquet")
                preds_map[m] = df
                out["bootstrap_cis_95"][strat][sc][m] = bootstrap_metric_cis(
                    df["y_true"].values, df["y_pred"].values, df["y_prob"].values, n_boot=1000, seed=42
                )
            y_true = preds_map[MODELS[0]]["y_true"].values
            raw_mc = {}
            for m1, m2 in combinations(MODELS, 2):
                raw_mc[f"{m1}_vs_{m2}"] = mcnemar_test(y_true, preds_map[m1]["y_pred"].values, preds_map[m2]["y_pred"].values)
            out["mcnemar_pairwise"][strat][sc] = _holm_bonferroni(raw_mc)
        print(f"Computed 1,000-resample CIs + Holm-McNemar for {strat}")

    # 3. Wasserstein-1 & KS-test distribution shift (CIC vs UNSW) + MLP/SVM logit extremes
    for direction in ["unsw_to_cic", "cic_to_unsw"]:
        tr, va, te = load_split(direction, "train"), load_split(direction, "val"), load_split(direction, "test")
        out["feature_shift_wasserstein_ks"][direction] = feature_shift_diagnostics(
            tr[FEATURES_11].values, te[FEATURES_11].values, FEATURES_11
        )
        # Quantify standardized feature z-score extremes & MLP probability percentiles
        X_tr_s, X_va_s, X_te_s, _ = scale_features(tr[FEATURES_5_CORE], va[FEATURES_5_CORE], te[FEATURES_5_CORE])
        mlp, _ = fit_unified_model("mlp", X_tr_s, tr["label"].values, X_va_s, va["label"].values, seed=42)
        _, probs, _ = predict_unified(mlp, "mlp", X_te_s)
        max_abs_z = np.max(np.abs(X_te_s), axis=0)
        out["probability_collapse_diagnostics"][direction] = {
            "feature_max_abs_target_zscore": {f: round(float(z), 2) for f, z in zip(FEATURES_5_CORE, max_abs_z)},
            "feature_mean_target_zscore": {f: round(float(z), 3) for f, z in zip(FEATURES_5_CORE, np.mean(X_te_s, axis=0))},
            "mlp_prob_quantiles": {
                "p05": float(np.percentile(probs, 5)),
                "p25": float(np.percentile(probs, 25)),
                "p50": float(np.percentile(probs, 50)),
                "p75": float(np.percentile(probs, 75)),
                "p95": float(np.percentile(probs, 95)),
                "frac_below_1e-6": float(np.mean(probs < 1e-6)),
            },
        }
        print(f"\nShift Diagnostics ({direction}): top W1 features = " +
              ", ".join(f"{x['feature']} (W1={x['wasserstein_standardized']}, KS={x['ks_statistic']})" for x in out["feature_shift_wasserstein_ks"][direction][:3]))
        print(f"  MLP prob quantiles: p50={out['probability_collapse_diagnostics'][direction]['mlp_prob_quantiles']['p50']:.2e}, frac<1e-6={out['probability_collapse_diagnostics'][direction]['mlp_prob_quantiles']['frac_below_1e-6']:.4f}")

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT_PATH, "w") as f:
        json.dump(out, f, indent=2)
    print(f"\nSaved statistics and shift diagnostics -> {OUT_PATH} ({time.time() - t0:.1f}s)")


if __name__ == "__main__":
    main()
