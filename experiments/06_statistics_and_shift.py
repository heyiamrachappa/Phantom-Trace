#!/usr/bin/env python3
"""Statistics & Distribution Shift Diagnostics:
1. 1,000-resample 5-seed pooled bootstrap 95% CIs (IP-cluster bootstrap on host_wise across 110 IPs; stratified on others; plus deduplicated unique-flow CIs)
2. Paired McNemar tests on deduplicated unique test flows (Holm-Bonferroni corrected) + 110-IP paired Wilcoxon test on host_wise
3. Per-feature Wasserstein-1 (skipping undefined constant cols) and two-sample KS statistics + 5_core vs 11_si 5-seed MLP saturation audit
"""

from itertools import combinations
import json
import sys
import time
from pathlib import Path
import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.features import FEATURES_11, FEATURES_5_CORE
from src.loaders import load_split
from src.metrics import (
    feature_shift_diagnostics,
    mcnemar_test,
    pooled_multiseed_bootstrap_cis,
)
from src.models import MODELS, SEEDS

PRED_DIR = ROOT / "results" / "predictions"
SPLITS_DIR = ROOT / "splits"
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


def _ip_paired_wilcoxon(y_true: np.ndarray, ip_series: np.ndarray, preds_map: dict[str, list[np.ndarray]]) -> dict:
    """Compute Holm-corrected paired Wilcoxon signed-rank test across independent source IPs."""
    uniq_ips, inv = np.unique(ip_series, return_inverse=True)
    ip_acc = {}
    for m, plist in preds_map.items():
        # Average per-IP accuracy across all 5 seeds for each independent IP cluster
        accs = []
        P = np.stack(plist, axis=0)
        correct = (P == y_true[None, :]).astype(np.float64)
        for idx in range(len(uniq_ips)):
            mask = inv == idx
            accs.append(float(np.mean(correct[:, mask])))
        ip_acc[m] = np.array(accs)

    raw = {}
    for m1, m2 in combinations(MODELS, 2):
        diff = ip_acc[m1] - ip_acc[m2]
        if np.all(np.abs(diff) < 1e-12):
            stat_w, p_v = 0.0, 1.0
        else:
            res = stats.wilcoxon(ip_acc[m1], ip_acc[m2], zero_method="wilcox")
            stat_w, p_v = float(res.statistic), float(res.pvalue)
        raw[f"{m1}_vs_{m2}"] = {
            "n_ips": int(len(uniq_ips)),
            "mean_ip_acc_diff": round(float(np.mean(diff)), 4),
            "wilcoxon_stat": round(stat_w, 2),
            "p_value": p_v,
        }
    return _holm_bonferroni(raw)


def main() -> None:
    t0 = time.time()
    out = {
        "bootstrap_cis_95": {},
        "dedup_bootstrap_cis_95": {},
        "dedup_mcnemar_pairwise": {},
        "host_wise_ip_wilcoxon": {},
        "feature_shift_wasserstein_ks": {},
        "probability_collapse_diagnostics": {},
    }

    for strat in STRATEGIES:
        te_df = load_split(strat, "test")
        ids_path = SPLITS_DIR / strat / "test_ids.parquet"
        ids_df = pd.read_parquet(ids_path) if ids_path.exists() else None

        # Unique vector mask on 11 canonical features (keeps first copy of identical flows)
        uniq_mask = ~te_df[FEATURES_11].duplicated(keep="first").values
        n_total = len(te_df)
        n_uniq = int(np.sum(uniq_mask))

        # Cluster IDs on host_wise (110 unique IPV4_SRC_ADDR)
        cluster_ids = None
        if strat == "host_wise" and ids_df is not None and "IPV4_SRC_ADDR" in ids_df.columns:
            cluster_ids = ids_df["IPV4_SRC_ADDR"].values

        out["bootstrap_cis_95"][strat] = {}
        out["dedup_bootstrap_cis_95"][strat] = {}
        out["dedup_mcnemar_pairwise"][strat] = {}

        for sc in ["5_core", "11_si"]:
            preds_by_model = {}
            out["bootstrap_cis_95"][strat][sc] = {}
            out["dedup_bootstrap_cis_95"][strat][sc] = {}

            for m in MODELS:
                plist = [pd.read_parquet(PRED_DIR / strat / sc / f"{m}_seed{s}.parquet")["y_pred"].values for s in SEEDS]
                y_true = pd.read_parquet(PRED_DIR / strat / sc / f"{m}_seed{SEEDS[0]}.parquet")["y_true"].values
                preds_by_model[m] = plist

                out["bootstrap_cis_95"][strat][sc][m] = pooled_multiseed_bootstrap_cis(
                    y_true, plist, n_boot=1000, cluster_ids=cluster_ids, seed=42
                )
                out["dedup_bootstrap_cis_95"][strat][sc][m] = pooled_multiseed_bootstrap_cis(
                    y_true[uniq_mask], [p[uniq_mask] for p in plist], n_boot=1000, cluster_ids=None, seed=42
                )

            # Deduplicated majority/mode vote across 5 seeds per unique flow pattern for McNemar
            raw_mc = {}
            y_uniq = y_true[uniq_mask]
            for m1, m2 in combinations(MODELS, 2):
                p1_uniq = (np.mean(np.stack([p[uniq_mask] for p in preds_by_model[m1]]), axis=0) >= 0.5).astype(int)
                p2_uniq = (np.mean(np.stack([p[uniq_mask] for p in preds_by_model[m2]]), axis=0) >= 0.5).astype(int)
                raw_mc[f"{m1}_vs_{m2}"] = {
                    **mcnemar_test(y_uniq, p1_uniq, p2_uniq),
                    "n_unique": n_uniq,
                    "n_total": n_total,
                }
            out["dedup_mcnemar_pairwise"][strat][sc] = _holm_bonferroni(raw_mc)

            if cluster_ids is not None:
                out["host_wise_ip_wilcoxon"][sc] = _ip_paired_wilcoxon(y_true, cluster_ids, preds_by_model)

        print(f"Computed 5-seed pooled/cluster CIs + dedup McNemar (n_uniq={n_uniq:,}/{n_total:,}) for {strat}")

    # Distribution shift diagnostics (only non-constant features get standardized W1)
    for direction in ["unsw_to_cic", "cic_to_unsw"]:
        tr, te = load_split(direction, "train"), load_split(direction, "test")
        out["feature_shift_wasserstein_ks"][direction] = feature_shift_diagnostics(
            tr[FEATURES_11].values, te[FEATURES_11].values, FEATURES_11
        )

        # Evaluate saved 5-seed MLP probabilities on BOTH 5_core and 11_si
        out["probability_collapse_diagnostics"][direction] = {}
        for sc in ["5_core", "11_si"]:
            probs_all = np.concatenate([
                pd.read_parquet(PRED_DIR / direction / sc / f"mlp_seed{s}.parquet")["y_prob"].values
                for s in SEEDS
            ])
            out["probability_collapse_diagnostics"][direction][sc] = {
                "p05": float(np.percentile(probs_all, 5)),
                "p25": float(np.percentile(probs_all, 25)),
                "p50": float(np.percentile(probs_all, 50)),
                "p75": float(np.percentile(probs_all, 75)),
                "p95": float(np.percentile(probs_all, 95)),
                "frac_below_1e-6": float(np.mean(probs_all < 1e-6)),
                "frac_below_1e-12": float(np.mean(probs_all < 1e-12)),
            }

        # Standardized extreme target z-scores on 5_core
        mu = tr[FEATURES_5_CORE].mean()
        sd = tr[FEATURES_5_CORE].std(ddof=0).replace(0, 1.0)
        Z_te = ((te[FEATURES_5_CORE] - mu) / sd).values
        out["probability_collapse_diagnostics"][direction]["5_core_z_extremes"] = {
            "feature_mean_z": {f: round(float(v), 3) for f, v in zip(FEATURES_5_CORE, np.mean(Z_te, axis=0))},
            "feature_max_abs_z": {f: round(float(v), 2) for f, v in zip(FEATURES_5_CORE, np.max(np.abs(Z_te), axis=0))},
        }
        print(f"\nShift ({direction}):")
        print("  5_core MLP saturation:", out["probability_collapse_diagnostics"][direction]["5_core"])
        print("  11_si  MLP saturation:", out["probability_collapse_diagnostics"][direction]["11_si"])

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT_PATH, "w") as f:
        json.dump(out, f, indent=2)
    print(f"\nSaved revised statistics & shift diagnostics -> {OUT_PATH} ({time.time() - t0:.1f}s)")


if __name__ == "__main__":
    main()
