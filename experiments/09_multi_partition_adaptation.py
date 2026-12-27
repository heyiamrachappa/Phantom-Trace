#!/usr/bin/env python3
"""Task 2: Multi-Partition Inductive Adaptation Benchmark (5 Target Partitions x 5 Model Seeds).

Note: The original experiments/09_multi_partition_adaptation.py from the external zip
was not present in the local repository; this clean implementation satisfies the full
Task 2 specification with CLI --model-seed and separate per-(partition_seed, model_seed)
caching under results/calibration/cache_multi_partition/.

Compares 5 policies on matched accepted cells with cohort-level bootstrap 95% CIs:
  - none
  - coral (alignment-only, default p >= 0.50)
  - mmd_gated (CORAL when MMD >= 0.35, else none)
  - psri_pf_coral (PSRI-PF 3-way gate with alignment-only CORAL)
  - psri_pf_abstain (PSRI-PF 2-action deploy/abstain)
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.adaptation import run_inductive_adaptor
from src.features import FEATURES_5_CORE
from src.loaders import load_split
from src.metrics import compute_classification_metrics
from src.models import DETERMINISTIC_MODELS
from src.psri import compute_psri_data_profile, compute_psri_model_score_shift, recommend_psri_action

RESULTS_DIR = ROOT / "results"
CACHE_DIR = RESULTS_DIR / "calibration" / "cache_multi_partition"

ADAPT_COHORTS = [
    "time_wise", "cic_to_unsw", "unsw_to_cic", "cic17_to_cic18",
    "unsw_to_ton", "cic_to_ton", "dos_cic_to_unsw",
    "cic17_to_hikari21", "unsw_to_hikari21", "hikari_21_to_22_longitudinal",
]
ADAPT_MODELS = ["random_forest", "xgboost", "lightgbm", "catboost", "svm", "mlp"]
DEFAULT_PARTITIONS = [42, 1, 2, 3, 4]
DEFAULT_MODEL_SEEDS = [42, 7, 13, 99, 2024]
POLICIES = ["none", "coral", "mmd_gated", "psri_pf_coral", "psri_pf_abstain"]


def _is_catastrophic(mcc: float, fpr: float) -> bool:
    return bool(mcc < -0.10 or fpr > 0.35)


def run_single_pair(partition_seed: int, model_seed: int, force: bool = False) -> dict:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cache_file = CACHE_DIR / f"part{partition_seed}_mseed{model_seed}.json"
    if cache_file.exists() and not force:
        with open(cache_file) as f:
            return json.load(f)

    t0 = time.time()
    cells = []
    for cohort in ADAPT_COHORTS:
        df_tr = load_split(cohort, "train")
        df_va = load_split(cohort, "val")
        df_te = load_split(cohort, "test")

        idx = np.arange(len(df_te))
        y_all = df_te["label"].to_numpy(dtype=int)
        a_idx, e_idx = train_test_split(idx, test_size=0.5, stratify=y_all, random_state=partition_seed)
        df_a = df_te.iloc[a_idx].reset_index(drop=True)
        df_e = df_te.iloc[e_idx].reset_index(drop=True)

        X_tr = df_tr[FEATURES_5_CORE].to_numpy(dtype=np.float64)
        y_tr = df_tr["label"].to_numpy(dtype=int)
        X_va = df_va[FEATURES_5_CORE].to_numpy(dtype=np.float64)
        y_va = df_va["label"].to_numpy(dtype=int)
        X_a = df_a[FEATURES_5_CORE].to_numpy(dtype=np.float64)
        X_e = df_e[FEATURES_5_CORE].to_numpy(dtype=np.float64)
        y_e = df_e["label"].to_numpy(dtype=int)

        psri_data = compute_psri_data_profile(df_tr, df_a, FEATURES_5_CORE, seed=partition_seed)
        r_pf = float(psri_data["r_data_nor_pf"])
        r_ood = float(psri_data["r_ood"])
        mmd = float(psri_data["baseline_mmd"])

        psri_pf_dict = {
            "r_schema": psri_data["r_schema"],
            "r_supp": 0.0,
            "r_w1": psri_data["r_w1"],
            "r_ood": r_ood,
            "r_data_nor": r_pf,
        }

        for mname in ADAPT_MODELS:
            eff_seed = 42 if mname in DETERMINISTIC_MODELS else model_seed
            yp_n, ypr_n, raw_n, ypr_v_n, yp_v_n, ypr_a_n = run_inductive_adaptor(
                "none", mname, X_tr, y_tr, X_va, y_va, X_a, X_e, seed=eff_seed
            )
            yp_c, ypr_c, raw_c, _, _, _ = run_inductive_adaptor(
                "coral", mname, X_tr, y_tr, X_va, y_va, X_a, X_e, seed=eff_seed
            )
            m_none = compute_classification_metrics(y_e, yp_n, ypr_n, raw_score=raw_n)
            m_coral = compute_classification_metrics(y_e, yp_c, ypr_c, raw_score=raw_c)

            psri_sc = compute_psri_model_score_shift(
                ypr_v_n, yp_v_n, ypr_a_n, (ypr_a_n >= 0.5).astype(int)
            )
            act_pf = recommend_psri_action(psri_pf_dict, psri_sc)

            none_rec = {
                "abstained": False,
                "mcc": round(float(m_none["mcc"]), 4),
                "fpr": round(float(m_none["fpr"]), 4),
                "alerts_10k": round(float(m_none["alerts_per_10k"]), 2),
                "cat_fail": _is_catastrophic(m_none["mcc"], m_none["fpr"]),
            }
            coral_rec = {
                "abstained": False,
                "mcc": round(float(m_coral["mcc"]), 4),
                "fpr": round(float(m_coral["fpr"]), 4),
                "alerts_10k": round(float(m_coral["alerts_per_10k"]), 2),
                "cat_fail": _is_catastrophic(m_coral["mcc"], m_coral["fpr"]),
            }
            abstain_rec = {"abstained": True, "mcc": None, "fpr": None, "alerts_10k": 0.0, "cat_fail": False}

            mmd_rec = coral_rec if mmd >= 0.35 else none_rec
            if act_pf == "abstain":
                pf_coral_rec = abstain_rec
            elif act_pf == "deploy_direct":
                pf_coral_rec = none_rec
            else:
                pf_coral_rec = coral_rec

            pf_abs_rec = abstain_rec if (r_pf >= 0.85 or r_ood >= 0.35) else none_rec

            cells.append({
                "partition_seed": partition_seed,
                "model_seed": model_seed,
                "cohort": cohort,
                "model": mname,
                "psri_pf": round(r_pf, 4),
                "r_ood": round(r_ood, 4),
                "mmd": round(mmd, 4),
                "psri_pf_action": act_pf,
                "policies": {
                    "none": none_rec,
                    "coral": coral_rec,
                    "mmd_gated": mmd_rec,
                    "psri_pf_coral": pf_coral_rec,
                    "psri_pf_abstain": pf_abs_rec,
                },
            })

    payload = {
        "partition_seed": partition_seed,
        "model_seed": model_seed,
        "n_cells": len(cells),
        "runtime_s": round(time.time() - t0, 1),
        "cells": cells,
    }
    with open(cache_file, "w") as f:
        json.dump(payload, f, indent=2)
    print(f"  Cached {cache_file.name} ({len(cells)} cells, {payload['runtime_s']:.1f}s)")
    return payload


def cohort_bootstrap_summary(all_cells: list[dict], n_boot: int = 2000, seed: int = 42) -> dict:
    df_meta = pd.DataFrame([
        {
            "partition_seed": c["partition_seed"],
            "model_seed": c["model_seed"],
            "cohort": c["cohort"],
            "model": c["model"],
            **{
                f"{p}_{k}": c["policies"][p][k]
                for p in POLICIES
                for k in ("abstained", "mcc", "fpr", "alerts_10k", "cat_fail")
            },
        }
        for c in all_cells
    ])

    summary = {}
    rng = np.random.default_rng(seed)
    cohorts = sorted(df_meta["cohort"].unique())

    for p in POLICIES:
        acc = df_meta[~df_meta[f"{p}_abstained"]]
        cov = 100.0 * len(acc) / max(1, len(df_meta))
        n_abs = int(df_meta[f"{p}_abstained"].sum())
        acc_mcc = float(acc[f"{p}_mcc"].mean()) if len(acc) else 0.0
        acc_fpr = float(acc[f"{p}_fpr"].mean()) if len(acc) else 0.0
        acc_al = float(acc[f"{p}_alerts_10k"].mean()) if len(acc) else 0.0
        adj_mcc = acc_mcc * (len(acc) / max(1, len(df_meta)))
        cat_n = int(acc[f"{p}_cat_fail"].sum()) if len(acc) else 0
        cat_pct = 100.0 * cat_n / max(1, len(acc))

        coh_means = {}
        for c in cohorts:
            sub = acc[acc["cohort"] == c]
            if len(sub):
                coh_means[c] = (
                    float(sub[f"{p}_mcc"].mean()),
                    float(sub[f"{p}_fpr"].mean()),
                    float(sub[f"{p}_cat_fail"].mean()) * 100.0,
                )
        acc_cohs = list(coh_means.keys())
        b_mcc, b_fpr, b_cat = [], [], []
        if acc_cohs:
            for _ in range(n_boot):
                pick = rng.choice(acc_cohs, size=len(acc_cohs), replace=True)
                b_mcc.append(np.mean([coh_means[k][0] for k in pick]))
                b_fpr.append(np.mean([coh_means[k][1] for k in pick]))
                b_cat.append(np.mean([coh_means[k][2] for k in pick]))

        summary[p] = {
            "n_total_cells": len(df_meta),
            "n_accepted_cells": len(acc),
            "n_abstained_cells": n_abs,
            "coverage_pct": round(cov, 2),
            "accepted_mean_mcc": round(acc_mcc, 4),
            "accepted_mcc_cohort_ci95": [round(float(np.percentile(b_mcc, 2.5)), 4), round(float(np.percentile(b_mcc, 97.5)), 4)] if b_mcc else [None, None],
            "risk_adjusted_mcc": round(adj_mcc, 4),
            "accepted_mean_fpr": round(acc_fpr, 4),
            "accepted_fpr_cohort_ci95": [round(float(np.percentile(b_fpr, 2.5)), 4), round(float(np.percentile(b_fpr, 97.5)), 4)] if b_fpr else [None, None],
            "accepted_mean_alerts_10k": round(acc_al, 1),
            "catastrophic_failures": cat_n,
            "catastrophic_failure_pct_accepted": round(cat_pct, 2),
            "cat_fail_pct_cohort_ci95": [round(float(np.percentile(b_cat, 2.5)), 2), round(float(np.percentile(b_cat, 97.5)), 2)] if b_cat else [None, None],
        }

    # Matched accepted-cell comparisons vs psri_pf_coral
    matched = {}
    pf_acc_mask = ~df_meta["psri_pf_coral_abstained"]
    sub_pf = df_meta[pf_acc_mask]
    for other in ("none", "coral", "mmd_gated"):
        diffs_mcc = (sub_pf["psri_pf_coral_mcc"] - sub_pf[f"{other}_mcc"]).to_numpy(dtype=np.float64)
        diffs_fpr = (sub_pf["psri_pf_coral_fpr"] - sub_pf[f"{other}_fpr"]).to_numpy(dtype=np.float64)
        diffs_cat = (sub_pf["psri_pf_coral_cat_fail"].astype(float) - sub_pf[f"{other}_cat_fail"].astype(float)).to_numpy()
        coh_d = {}
        for c in cohorts:
            m = sub_pf["cohort"] == c
            if m.any():
                coh_d[c] = (
                    float((sub_pf.loc[m, "psri_pf_coral_mcc"] - sub_pf.loc[m, f"{other}_mcc"]).mean()),
                    float((sub_pf.loc[m, "psri_pf_coral_fpr"] - sub_pf.loc[m, f"{other}_fpr"]).mean()),
                    float((sub_pf.loc[m, "psri_pf_coral_cat_fail"].astype(float) - sub_pf.loc[m, f"{other}_cat_fail"].astype(float)).mean()) * 100.0,
                )
        dcohs = list(coh_d.keys())
        bm, bf, bc = [], [], []
        for _ in range(n_boot):
            pick = rng.choice(dcohs, size=len(dcohs), replace=True)
            bm.append(np.mean([coh_d[k][0] for k in pick]))
            bf.append(np.mean([coh_d[k][1] for k in pick]))
            bc.append(np.mean([coh_d[k][2] for k in pick]))
        matched[f"psri_pf_coral_minus_{other}"] = {
            "n_matched_cells": int(len(sub_pf)),
            "delta_mcc": round(float(diffs_mcc.mean()), 4),
            "delta_mcc_cohort_ci95": [round(float(np.percentile(bm, 2.5)), 4), round(float(np.percentile(bm, 97.5)), 4)],
            "delta_fpr": round(float(diffs_fpr.mean()), 4),
            "delta_fpr_cohort_ci95": [round(float(np.percentile(bf, 2.5)), 4), round(float(np.percentile(bf, 97.5)), 4)],
            "delta_cat_fail_pp": round(float(diffs_cat.mean() * 100.0), 2),
            "delta_cat_fail_pp_cohort_ci95": [round(float(np.percentile(bc, 2.5)), 2), round(float(np.percentile(bc, 97.5)), 2)],
        }

    return {"policy_summary": summary, "matched_accepted_comparisons": matched}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--partitions", type=int, nargs="+", default=DEFAULT_PARTITIONS)
    parser.add_argument("--model-seed", type=int, nargs="+", default=DEFAULT_MODEL_SEEDS)
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--aggregate-only", action="store_true")
    args = parser.parse_args()

    t0 = time.time()
    all_cells = []
    for pseed in args.partitions:
        for mseed in args.model_seed:
            if args.aggregate_only:
                cf = CACHE_DIR / f"part{pseed}_mseed{mseed}.json"
                if cf.exists():
                    with open(cf) as f:
                        all_cells.extend(json.load(f)["cells"])
            else:
                res = run_single_pair(pseed, mseed, force=args.force)
                all_cells.extend(res["cells"])

    agg = cohort_bootstrap_summary(all_cells)
    out = {
        "task": "Task 2: Multi-partition inductive adaptation (5 partitions x 5 model seeds)",
        "note": "Clean re-implementation (09_multi_partition_adaptation.py from external zip was absent locally); cached per (partition_seed, model_seed).",
        "partitions": args.partitions,
        "model_seeds": args.model_seed,
        "n_total_cells": len(all_cells),
        "runtime_s": round(time.time() - t0, 1),
        **agg,
    }
    out_path = RESULTS_DIR / "calibration" / "v9_multi_partition_adaptation.json"
    with open(out_path, "w") as f:
        json.dump(out, f, indent=2)
    print(f"Saved {out_path} ({len(all_cells)} cells, {out['runtime_s']:.1f}s)")
    print(json.dumps(agg["policy_summary"], indent=2))
    print(json.dumps(agg["matched_accepted_comparisons"], indent=2))


if __name__ == "__main__":
    main()
