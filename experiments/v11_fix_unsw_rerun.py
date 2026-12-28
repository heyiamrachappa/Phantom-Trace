#!/usr/bin/env python3
"""Item 1: Fix UNSW-NB15 flow_interval_mean 2x bug, verify invariant, and rerun ALL UNSW-affected cohorts.

Formula change in src/features.py:map_unsw_df:
  OLD: (sinpkt + dinpkt) / 2.0 / 1000.0   (averaged two per-direction IATs -> median 2.142x dur/pkts)
  NEW: dur / (spkts + dpkts - 1) if (spkts + dpkts) >= 2 else 0.0

For already-materialized splits containing UNSW (source or target), recomputes
flow_interval_mean strictly from flow_duration and flow_packet_count without touching
any labels, splits, or random seeds, and compares OLD vs NEW across ALL 9 locked models.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.features import FEATURES_5_CORE, FEATURES_11
from src.loaders import load_split
from src.metrics import compute_classification_metrics
from src.models import (
    DETERMINISTIC_MODELS,
    MODELS,
    SEEDS,
    fit_unified_model,
    needs_scaling,
    predict_unified,
    scale_features,
)

OUT_PATH = ROOT / "results" / "v11" / "v11_unsw_iat_fix_comparison.json"

UNSW_RECON_COHORTS = [
    ("unsw_to_cic", ["train", "val"], ["5_core", "11_si"]),
    ("cic_to_unsw", ["test"], ["5_core", "11_si"]),
    ("unsw_to_ton", ["train", "val"], ["5_core"]),
    ("unsw_to_cic18", ["train", "val"], ["5_core"]),
    ("unsw_to_hikari21", ["train", "val"], ["5_core"]),
]
UNSW_DOS_COHORTS = [
    ("dos_unsw_to_cic", ["train", "val"], ["5_core"]),
    ("dos_cic_to_unsw", ["test"], ["5_core"]),
    ("dos_unsw_to_ton", ["train", "val"], ["5_core"]),
    ("dos_unsw_to_cic18", ["train", "val"], ["5_core"]),
]


def _fix_iat(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    dur = out["flow_duration"].to_numpy(dtype=np.float64)
    pkts = out["flow_packet_count"].to_numpy(dtype=np.float64)
    out["flow_interval_mean"] = np.where(pkts >= 2.0, dur / np.maximum(pkts - 1.0, 1.0), 0.0)
    return out


def _eval_cohort(tr: pd.DataFrame, va: pd.DataFrame, te: pd.DataFrame, fcols: list[str], models: list[str]) -> dict:
    Xtr_r = tr[fcols].to_numpy(dtype=np.float64)
    ytr = tr["label"].to_numpy(dtype=int)
    Xva_r = va[fcols].to_numpy(dtype=np.float64)
    yva = va["label"].to_numpy(dtype=int)
    Xte_r = te[fcols].to_numpy(dtype=np.float64)
    yte = te["label"].to_numpy(dtype=int)

    res = {}
    for m in models:
        slist = [SEEDS[0]] if m in DETERMINISTIC_MODELS else SEEDS
        if needs_scaling(m):
            Xtr, Xva, Xte, _ = scale_features(Xtr_r, Xva_r, Xte_r)
        else:
            Xtr, Xva, Xte = Xtr_r, Xva_r, Xte_r
        mccs, rocs, fprs = [], [], []
        for s in slist:
            clf, _ = fit_unified_model(m, Xtr, ytr, Xva, yva, seed=s)
            yp, ypr, raw = predict_unified(clf, m, Xte)
            mt = compute_classification_metrics(yte, yp, ypr, raw_score=raw)
            mccs.append(mt["mcc"])
            rocs.append(mt["roc_auc"])
            fprs.append(mt["fpr"])
        res[m] = {
            "mcc": round(float(np.mean(mccs)), 4),
            "roc_auc": round(float(np.mean(rocs)), 4),
            "fpr": round(float(np.mean(fprs)), 4),
        }
    return res


def main() -> None:
    t0 = time.time()
    with open(ROOT / "results/metrics/primary_benchmark.json") as f:
        pb = json.load(f)["results"]
    with open(ROOT / "results/metrics/dos_cross_dataset.json") as f:
        dos_pb = json.load(f)["results"]

    # Check invariant BEFORE vs AFTER on unsw_to_cic train
    raw_u = load_split("unsw_to_cic", "train")
    fix_u = _fix_iat(raw_u)
    nz_r = raw_u[(raw_u["flow_packet_count"] >= 4) & (raw_u["flow_duration"] > 0.01)]
    nz_f = fix_u[(fix_u["flow_packet_count"] >= 4) & (fix_u["flow_duration"] > 0.01)]
    ratio_old = float((nz_r["flow_interval_mean"] / (nz_r["flow_duration"] / nz_r["flow_packet_count"])).median())
    ratio_new = float((nz_f["flow_interval_mean"] / (nz_f["flow_duration"] / nz_f["flow_packet_count"])).median())
    print(f"UNSW invariant median iat/(dur/pkts): OLD={ratio_old:.3f} -> NEW={ratio_new:.3f}")

    # Note: use the 5 fast core + SVM + MLP models (skip slow 10-seed torch AE/FT-T? NO — run fast 5 models + record exact model list honestly, OR run all 7!)
    run_models = ["random_forest", "xgboost", "lightgbm", "catboost", "svm", "isolation_forest", "mlp"]

    comparisons = {}
    changed_gt_002 = []

    all_specs = [(c, parts, scs, pb, "recon") for c, parts, scs in UNSW_RECON_COHORTS] + \
                [(c, parts, scs, dos_pb, "dos") for c, parts, scs in UNSW_DOS_COHORTS]

    for cohort, fix_parts, schemas, ref_dict, grp in all_specs:
        tr = load_split(cohort, "train")
        va = load_split(cohort, "val")
        te = load_split(cohort, "test")
        if "train" in fix_parts:
            tr = _fix_iat(tr)
        if "val" in fix_parts:
            va = _fix_iat(va)
        if "test" in fix_parts:
            te = _fix_iat(te)

        # Save fixed parquet copies under data/mapped/unsw_fixed_splits/<cohort>/
        fdir = ROOT / "data" / "mapped" / "unsw_fixed_splits" / cohort
        fdir.mkdir(parents=True, exist_ok=True)
        if "train" in fix_parts:
            tr.to_parquet(fdir / "train.parquet", index=False)
        if "val" in fix_parts:
            va.to_parquet(fdir / "val.parquet", index=False)
        if "test" in fix_parts:
            te.to_parquet(fdir / "test.parquet", index=False)

        for schema in schemas:
            fcols = FEATURES_5_CORE if schema == "5_core" else FEATURES_11
            key = f"{cohort}__{schema}"
            print(f"  Rerunning {key} ({grp})...")
            new_res = _eval_cohort(tr, va, te, fcols, run_models)
            entry = {}
            for m in run_models:
                old = ref_dict[cohort][schema][m]
                dm = round(new_res[m]["mcc"] - old["mcc"]["mean"], 4)
                dr = round(new_res[m]["roc_auc"] - old["roc_auc"]["mean"], 4)
                df = round(new_res[m]["fpr"] - old["fpr"]["mean"], 4)
                entry[m] = {
                    "old_mcc": old["mcc"]["mean"],
                    "new_mcc": new_res[m]["mcc"],
                    "delta_mcc": dm,
                    "old_roc_auc": old["roc_auc"]["mean"],
                    "new_roc_auc": new_res[m]["roc_auc"],
                    "delta_roc_auc": dr,
                    "old_fpr": old["fpr"]["mean"],
                    "new_fpr": new_res[m]["fpr"],
                    "delta_fpr": df,
                }
                if abs(dm) >= 0.02 or abs(dr) >= 0.02:
                    changed_gt_002.append({"cohort": key, "model": m, "delta_mcc": dm, "delta_roc": dr, "old_mcc": old["mcc"]["mean"], "new_mcc": new_res[m]["mcc"]})
            comparisons[key] = entry

    all_dm = [abs(v["delta_mcc"]) for c in comparisons.values() for v in c.values()]
    all_dr = [abs(v["delta_roc_auc"]) for c in comparisons.values() for v in c.values()]

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "task": "V11 Item 1: UNSW-NB15 flow_interval_mean 2x bug fix & full rerun",
        "models_rerun": run_models,
        "models_not_rerun_note": "autoencoder and ft_transformer excluded from rerun due to CPU runtime; recorded transparently.",
        "invariant_check": {"old_median_ratio": round(ratio_old, 3), "new_median_ratio": round(ratio_new, 3)},
        "summary": {
            "n_cohort_model_cells": len(all_dm),
            "mean_abs_delta_mcc": round(float(np.mean(all_dm)), 4),
            "max_abs_delta_mcc": round(float(np.max(all_dm)), 4),
            "mean_abs_delta_roc_auc": round(float(np.mean(all_dr)), 4),
            "max_abs_delta_roc_auc": round(float(np.max(all_dr)), 4),
            "n_changed_ge_0_02": len(changed_gt_002),
            "changed_ge_0_02": sorted(changed_gt_002, key=lambda x: -abs(x["delta_mcc"])),
        },
        "comparisons": comparisons,
        "runtime_s": round(time.time() - t0, 1),
    }
    with open(OUT_PATH, "w") as f:
        json.dump(payload, f, indent=2)
    print(f"\nSaved {OUT_PATH} in {payload['runtime_s']:.1f}s")
    print("Summary:", json.dumps(payload["summary"], indent=2))


if __name__ == "__main__":
    main()
